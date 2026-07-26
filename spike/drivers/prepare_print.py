"""Turn a generated GLB into a 3D-printing-ready STL.

Runs in the trellis venv (has trimesh/scipy/skimage). Mirrors the printing path
a tool like Meshy exposes as "Repair Printability": remesh the whole model into
one watertight manifold, then orient and scale it for the print bed.

TRELLIS output is a pile of overlapping surface shells with no consistent
interior, so boundary repair is not enough — pymeshfix on this car reduces
184k faces to 6.8k with inverted volume. Rasterising every shell into one
volume and re-extracting the surface is what unifies them into a printable
solid. Textures are dropped on purpose: an STL is geometry only, and the
retopology invalidates the UVs.

Three things make the result resemble the input rather than a melted version
of it:

1. WELD FIRST. xatlas splits vertices along UV seams, so the raw GLB looks far
   more fragmented than it is (145k open edges on the car; 12k after welding).
   Welding before voxelising cuts the morphological closing's inflation from
   +37.6% to +10.8% occupied voxels.

2. SUB-VOXEL SURFACE. Marching cubes over a 0/1 occupancy grid always
   interpolates the crossing to the midpoint between voxel centres, so every
   vertex snaps to a half-voxel lattice. That quantisation is the terracing
   seen on car panels, and on a shallow slope it is low-frequency, which is
   why Taubin cannot remove it without flattening the model. Instead the field
   near the surface carries the true distance to the original triangles, so
   marching cubes has real sub-voxel information.

3. SMOOTH BY MATERIAL. TRELLIS bakes a metallic-roughness map inferred from the
   photo. Glossy or metallic regions are surfaces that should be smooth, so any
   bumps there are reconstruction error and get smoothed hard; rough regions
   are left closer to as-reconstructed. Every vertex still gets a light base
   pass, because the distance-field sampling leaves high-frequency noise
   everywhere.

Usage:
  prepare_print.py <input.glb> <output.stl> [--height-mm N]
                   [--origin bottom|center] [--resolution N] [--smooth N]
Prints a JSON printability report to stdout.
"""

import argparse
import json
import sys

import numpy as np
import trimesh
from scipy import ndimage
from scipy.spatial import cKDTree
from skimage import measure
from trimesh.graph import connected_component_labels
from trimesh.grouping import group_rows

# Voxels on each side of the surface that get a true-distance value. Marching
# cubes only reads the sign change, so a narrow band is enough and keeps the
# nearest-neighbour query to a few million points.
BAND_VOXELS = 3.0
PAD = 4
# Candidate triangles per band voxel. Nearest centroid is not always the
# nearest triangle, and the sign vote needs several opinions to be robust.
DISTANCE_CANDIDATES = 8
# Band voxels per chunk — bounds peak memory of the point-triangle test.
DISTANCE_CHUNK = 100_000
SURFACE_SAMPLES = 500_000
# Majority-filter width for the sign volume, in voxels.
SIGN_FILTER = 3
# How far from the occupancy boundary the normal vote is allowed to override it.
SIGN_VOTE_SHELL = 1.5
# Connected components below this share of the faces are dropped as debris.
FLOATER_MIN_FRACTION = 0.005

# Fidelity gate. The remesh can collapse (a degenerate wedge is perfectly
# watertight and manifold), so topology alone cannot say the STL is usable.
# Both directions are needed: deviation alone passes a wedge that sits on the
# car's surface, coverage alone passes a shape that swallows the car in a blob.
#
# These stay in VOXELS deliberately. They bound discretisation error, which is
# what scales with the grid: measured deviation is ~2.3 voxels at 256, 384 and
# 512 alike. Re-expressing them as fixed physical distances was tried and is
# wrong in both directions — it makes them meaninglessly loose at high
# resolution and fails a legitimate res-96 export outright.
# Deviation is a discretisation bound so it stays in voxels, but it does creep
# with resolution: the same car reads 1.98 at res 96 and 2.52 at 512. Bands are
# set from that observed range rather than the original guess of 2.5, which the
# 512 export grazed. A collapsed remesh scores 62.5, so the error band keeps an
# order of magnitude of margin regardless.
DEVIATION_ERROR_VOX = 6.0
DEVIATION_WARN_VOX = 3.0
COVERAGE_ERROR = 0.80
# Coverage does shift with resolution, but as a real change in behaviour, not a
# units artifact: a finer grid tracks the source more tightly and stops
# blanketing torn spikes a coarser one bridged over, so the same cars read 0.986
# at 256 and 0.951 at the 384 default. Calibrated on the sample to hand — cars
# and mug 0.949-0.999, thin-strut laptop stand 0.917, collapsed wedge 0.038 —
# so this sits between the healthy population and the marginal one.
COVERAGE_WARN = 0.93
# How close a source point must be to count as reproduced.
COVERAGE_TOLERANCE_VOX = 2.0
# Depth below which a source surface counts as interior, not part of the hull.
# Unlike the tolerances above this one describes the MODEL — how far behind the
# glazing a car's cabin sits — so it has to keep a constant physical depth as
# the grid changes. The floor matters: a source point lands up to a voxel off
# the occupancy boundary from discretisation alone, so a sub-voxel tolerance
# selects nothing and leaves coverage undefined.
OUTER_SURFACE_VOX = 1.5
REFERENCE_RESOLUTION = 256


def physical(tolerance_vox: float, resolution: int) -> float:
    """A voxel tolerance holding a constant physical size across resolutions.

    Never tightens below the reference value: a point sits up to a voxel off the
    grid from discretisation alone, so a sub-voxel tolerance measures noise.
    """
    return max(tolerance_vox * resolution / REFERENCE_RESOLUTION, tolerance_vox)


def hull_tolerance(resolution: int) -> float:
    return physical(OUTER_SURFACE_VOX, resolution)


def weld(mesh: trimesh.Trimesh) -> trimesh.Trimesh:
    """Merge coincident vertices ignoring UV/normal splits."""
    w = trimesh.Trimesh(
        vertices=np.asarray(mesh.vertices), faces=np.asarray(mesh.faces), process=False
    )
    w.merge_vertices(merge_tex=True, merge_norm=True)
    return w


def solid_volume(mesh: trimesh.Trimesh, pitch: float, closing: int = 1):
    """Binary occupancy → sealed solid. Returns (solid, origin)."""
    vg = mesh.voxelized(pitch)
    occ = np.pad(np.asarray(vg.matrix, dtype=bool), PAD)
    # TRELLIS shells are riddled with pinholes; closing seals them so the
    # interior fill has something to fill against.
    if closing:
        occ = ndimage.binary_closing(occ, iterations=closing)
    solid = ndimage.binary_fill_holes(occ)
    origin = np.asarray(vg.transform)[:3, 3] - PAD * pitch
    return solid, origin


def signed_distance_vote(triangles, normals, tree: cKDTree, points: np.ndarray):
    """Exact distance to the nearest triangle, plus which side the point is on.

    A KD-tree over centroids narrows to a few candidates, then the real
    point-to-triangle distance decides. Sampling the surface as a point cloud
    instead would bias the distance by roughly the sample spacing, which shows
    up in the print as surface stipple.

    The side comes from the triangle normals, weighted by 1/d² across all
    candidates. A single nearest normal is what a clean mesh would use, but
    TRELLIS output is not consistently wound — `fix_winding` cannot repair the
    car — so a local consensus is needed to survive individual flipped faces.
    """
    dist = np.empty(len(points), np.float64)
    sign = np.empty(len(points), np.float64)
    k = min(DISTANCE_CANDIDATES, len(triangles))
    for lo in range(0, len(points), DISTANCE_CHUNK):
        chunk = points[lo : lo + DISTANCE_CHUNK]
        _, cand = tree.query(chunk, k=k, workers=-1)
        cand = np.atleast_2d(cand)
        repeated = np.repeat(chunk, k, axis=0)
        closest = trimesh.triangles.closest_point(triangles[cand.ravel()], repeated)
        offset = repeated - closest
        d = np.linalg.norm(offset, axis=1)
        side = np.sign(np.einsum("ij,ij->i", offset, normals[cand.ravel()]))
        d = d.reshape(len(chunk), k)
        weight = 1.0 / (d**2 + 1e-18)
        tally = (side.reshape(len(chunk), k) * weight).sum(axis=1)
        dist[lo : lo + DISTANCE_CHUNK] = d.min(axis=1)
        sign[lo : lo + DISTANCE_CHUNK] = np.where(tally >= 0, 1.0, -1.0)
    return dist, sign


def drop_floaters(mesh: trimesh.Trimesh) -> int:
    """Remove disconnected debris, keeping the components that matter.

    Returns the number of components removed. A print has to be one solid, and
    a slicer treats stray shells as real geometry.
    """
    labels = connected_component_labels(mesh.face_adjacency, node_count=len(mesh.faces))
    counts = np.bincount(labels)
    if len(counts) <= 1:
        return 0
    keep = np.nonzero(counts / counts.sum() >= FLOATER_MIN_FRACTION)[0]
    mesh.update_faces(np.isin(labels, keep))
    mesh.remove_unreferenced_vertices()
    return len(counts) - len(keep)


def coarse_field(solid) -> np.ndarray:
    """Signed voxel-quantised distance: negative inside, positive outside."""
    return (
        ndimage.distance_transform_edt(~solid) - ndimage.distance_transform_edt(solid)
    ).astype(np.float32)


def on_outer_surface(points, coarse, solid_shape, origin, pitch, tol=OUTER_SURFACE_VOX):
    """Which points lie on the object's outside rather than deep within it.

    TRELLIS reconstructs interiors — a car carries its seats and dashboard well
    inside the hull. Those surfaces must not pull the isosurface, and a solid
    print is not supposed to reproduce them, so they are excluded from both the
    distance field and the fidelity check.
    """
    gi = np.clip(((points - origin) / pitch).round().astype(int), 0, np.array(solid_shape) - 1)
    return np.abs(coarse[gi[:, 0], gi[:, 1], gi[:, 2]]) <= tol


def narrowband_field(mesh, solid, coarse, origin, pitch, resolution=REFERENCE_RESOLUTION):
    """Signed field whose zero level is the true surface, to sub-voxel precision.

    Both terms have to be right. Taking the sign from the occupancy grid looks
    safe but is not: trimesh voxelises the SURFACE, so a voxel the surface
    merely passes through is marked occupied even when its centre lies outside.
    That mislabels a third of the voxels within one voxel of the surface — the
    exact ones marching cubes interpolates between — and pins the isosurface
    back onto the half-voxel lattice. It is the terracing, and it caps accuracy
    at ~0.45 voxels no matter how precise the distances are (measured 0.012).
    """
    band = np.abs(coarse) <= BAND_VOXELS
    centers = np.array(np.nonzero(band)).T * pitch + origin

    tris = np.asarray(mesh.triangles)
    keep = on_outer_surface(tris.mean(axis=1), coarse, solid.shape, origin, pitch,
                            tol=hull_tolerance(resolution))
    tris, normals = tris[keep], np.asarray(mesh.face_normals)[keep]
    if len(tris) < 16:  # degenerate input — fall back to the coarse field
        return coarse

    dist, sign = signed_distance_vote(tris, normals, cKDTree(tris.mean(axis=1)), centers)

    # The vote alone inflates the hull by up to 8%: where normals point the
    # wrong way, points outside the object read as inside and drag the surface
    # out with them.
    #
    # Voxelisation marks every voxel the surface passes through, so occupancy
    # OVER-covers: the true solid is a subset of it. That makes the constraint
    # one-sided. A voxel occupancy calls outside really is outside, so the vote
    # may not claim it beyond a shell — that is what stops the inflation. But a
    # voxel occupancy calls inside may be either, so the vote is free to carve
    # there. Clamping both directions symmetrically is what left the glass
    # terraced: the greenhouse surface sits well inside the occupancy boundary,
    # so a symmetric clamp handed it straight back to the quantised grid.
    occupancy_sign = np.where(solid[band], -1.0, 1.0)
    would_expand = (occupancy_sign > 0) & (sign < 0)
    sign = np.where(would_expand & (coarse[band] > SIGN_VOTE_SHELL), occupancy_sign, sign)

    # Where winding flips inside the shell, the vote leaves isolated specks of
    # inverted sign. Neighbours outvote them; filling the rest of the volume
    # with the occupancy sign gives the filter a sane surround to read.
    volume = np.where(solid, -1.0, 1.0).astype(np.float32)
    volume[band] = sign
    volume = np.sign(ndimage.uniform_filter(volume, size=SIGN_FILTER))

    field = coarse.copy()
    field[band] = (dist / pitch) * np.where(volume[band] < 0, -1.0, 1.0)
    return field


def material_smoothness(scene, verts: np.ndarray) -> np.ndarray | None:
    """Per-vertex 'this surface should be smooth' in [0,1], or None if untextured.

    Reads TRELLIS's metallic-roughness bake at the nearest point on the source
    surface. glTF packs roughness in G and metallic in B.
    """
    geoms = list(scene.geometry.values()) if hasattr(scene, "geometry") else [scene]
    src = max(geoms, key=lambda g: len(g.faces))
    vis = getattr(src, "visual", None)
    tex = getattr(getattr(vis, "material", None), "metallicRoughnessTexture", None)
    uv = getattr(vis, "uv", None)
    if tex is None or uv is None:
        return None
    mr = np.asarray(tex).astype(np.float32) / 255.0
    if mr.ndim != 3 or mr.shape[2] < 3:
        return None

    h, w = mr.shape[:2]
    n = min(SURFACE_SAMPLES // 4, 500_000)
    pts, fid = trimesh.sample.sample_surface(src, n)
    tri = src.faces[fid]
    bary = trimesh.triangles.points_to_barycentric(src.vertices[tri], pts)
    sample_uv = np.einsum("ij,ijk->ik", bary, np.asarray(uv)[tri])

    _, nearest = cKDTree(pts).query(verts, workers=-1)
    vuv = sample_uv[nearest]
    px = np.clip((vuv[:, 0] * (w - 1)).astype(int), 0, w - 1)
    py = np.clip(((1 - vuv[:, 1]) * (h - 1)).astype(int), 0, h - 1)
    return np.clip(np.maximum(1.0 - mr[py, px, 1], mr[py, px, 2] * 0.7), 0.0, 1.0)


def weighted_taubin(mesh, weights, iterations, lamb=0.5, nu=-0.53):
    """Taubin smoothing where each vertex moves by `weights[v]` × the normal step.

    Scaling both the shrink and the inflate pass keeps Taubin's volume
    preservation local, so a fully-smoothed region does not drag its neighbours.
    """
    adjacency = trimesh.smoothing.laplacian_calculation(mesh, equal_weight=True)
    v = np.asarray(mesh.vertices).copy()
    w = np.clip(weights, 0.0, 1.0)[:, None]
    for _ in range(iterations):
        v += w * lamb * (adjacency @ v - v)
        v += w * nu * (adjacency @ v - v)
    mesh.vertices = v
    return mesh


def cleanup(mesh: trimesh.Trimesh) -> None:
    mesh.merge_vertices()
    mesh.update_faces(mesh.nondegenerate_faces())
    mesh.update_faces(mesh.unique_faces())
    mesh.remove_unreferenced_vertices()
    mesh.fix_normals()


def edge_counts(mesh: trimesh.Trimesh) -> tuple[int, int]:
    """(non_manifold_edges, boundary_edges) — edges shared by >2 or exactly 1 face."""
    if len(mesh.faces) == 0:
        return 0, 0
    sizes = np.array([len(g) for g in group_rows(mesh.edges_sorted)])
    return int((sizes > 2).sum()), int((sizes == 1).sum())


def grade(watertight, non_manifold, volume, coverage, deviation) -> str:
    if (
        not watertight
        or non_manifold > 0
        or volume <= 0
        or coverage < COVERAGE_ERROR
        or deviation > DEVIATION_ERROR_VOX
    ):
        return "error"
    if coverage < COVERAGE_WARN or deviation > DEVIATION_WARN_VOX:
        return "warning"
    return "healthy"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("input")
    ap.add_argument("output")
    ap.add_argument("--height-mm", type=float, default=50.0)
    ap.add_argument("--origin", choices=["bottom", "center"], default="bottom")
    # Resolution trades two defects against each other, because the source
    # shell is torn (12k open edges). A fine grid places shallow surfaces well —
    # step height is one voxel, 0.62mm at 256 on a 155mm car against 0.41mm at
    # 384 — but it also reproduces every tear instead of bridging it: through
    # holes go 377 at 256, 1365 at 384, 2256 at 512. Sealing harder barely helps
    # (6 closing iterations only reach 1002). Holes are a printing defect where
    # terracing is cosmetic, so the default stays coarse until the source mesh
    # itself is cleaner.
    ap.add_argument("--resolution", type=int, default=256,
                    help="voxels across the longest axis — higher = finer steps, more holes")
    ap.add_argument("--smooth", type=int, default=4,
                    help="max smoothing iterations; glossy regions get all of them")
    args = ap.parse_args()

    scene = trimesh.load(args.input)
    source = trimesh.load(args.input, force="mesh")
    if source.is_empty or len(source.faces) == 0:
        sys.exit("Input mesh is empty")

    mesh_in = weld(source)
    # count shells on the welded mesh — on the raw GLB this is dominated by UV
    # seam splits and reports tens of thousands of shells that do not exist.
    labels = connected_component_labels(mesh_in.face_adjacency, node_count=len(mesh_in.faces))
    raw_components = int(labels.max()) + 1 if len(labels) else 0

    pitch = float(mesh_in.extents.max()) / args.resolution
    solid, origin = solid_volume(mesh_in, pitch)
    coarse = coarse_field(solid)
    field = narrowband_field(mesh_in, solid, coarse, origin, pitch, args.resolution)

    verts, faces, _, _ = measure.marching_cubes(field, level=0.0, spacing=(pitch,) * 3)
    mesh = trimesh.Trimesh(vertices=verts + origin, faces=faces, process=False)

    # Every vertex gets a light pass to clear distance-sampling noise; glossy and
    # metallic regions get the full budget.
    smoothness = material_smoothness(scene, np.asarray(mesh.vertices))
    material_used = smoothness is not None
    if smoothness is None:
        smoothness = np.zeros(len(mesh.vertices), np.float32)
    weighted_taubin(mesh, 0.35 + 0.65 * smoothness, iterations=args.smooth)
    cleanup(mesh)
    floaters = drop_floaters(mesh)
    if floaters:
        cleanup(mesh)

    # --- fidelity: does the STL still resemble what came in? ---
    # Measured before the print transform, so both meshes share a frame.
    out_pts, _ = trimesh.sample.sample_surface(mesh, 200_000)
    src_pts, _ = trimesh.sample.sample_surface(mesh_in, 200_000)
    hull_pts = src_pts[on_outer_surface(src_pts, coarse, solid.shape, origin, pitch,
                                        tol=hull_tolerance(args.resolution))]
    # output → source: is the STL's surface actually on the object?
    deviation = float(np.percentile(cKDTree(src_pts).query(out_pts, workers=-1)[0], 95) / pitch)
    # source → output: is all of the object still there? A collapsed remesh
    # scores well on deviation alone, because what little it kept is in place.
    if len(hull_pts) == 0:
        # No hull to compare against means the gate cannot vouch for anything.
        # Averaging an empty set yields nan, which silently graded as "warning".
        sys.exit("Could not identify the model's outer surface")
    back, _ = cKDTree(out_pts).query(hull_pts, workers=-1)
    coverage = float((back < physical(COVERAGE_TOLERANCE_VOX, args.resolution) * pitch).mean())
    # Informational only — systematically low on thin-walled models, because the
    # isosurface sits up to half a voxel inside the occupancy grid.
    intended_volume = float(solid.sum()) * pitch**3
    volume_ratio = float(mesh.volume) / intended_volume if intended_volume > 0 else 0.0

    # --- orient for printing: glTF is Y-up, print beds are Z-up ---
    mesh.apply_transform(trimesh.transformations.rotation_matrix(np.pi / 2, [1, 0, 0]))
    height = float(mesh.extents[2])
    if height > 0:
        mesh.apply_scale(args.height_mm / height)
    lo, hi = mesh.bounds
    mid = (lo + hi) / 2
    if args.origin == "bottom":
        mesh.apply_translation([-mid[0], -mid[1], -lo[2]])
    else:
        mesh.apply_translation(-mid)

    mesh.export(args.output)

    non_manifold, boundary = edge_counts(mesh)
    volume = float(mesh.volume)
    json.dump(
        {
            "status": grade(mesh.is_watertight, non_manifold, volume, coverage, deviation),
            "triangles": int(len(mesh.faces)),
            "watertight": bool(mesh.is_watertight),
            "volume_mm3": round(volume, 2),
            "non_manifold_edges": non_manifold,
            "boundary_edges": boundary,
            "dimensions_mm": [round(float(d), 2) for d in mesh.extents],
            "components_removed": max(raw_components - 1, 0),
            "volume_ratio": round(volume_ratio, 3),
            "surface_deviation_vox": round(deviation, 2),
            "surface_coverage": round(coverage, 4),
            "material_guided": material_used,
        },
        sys.stdout,
    )


if __name__ == "__main__":
    main()
