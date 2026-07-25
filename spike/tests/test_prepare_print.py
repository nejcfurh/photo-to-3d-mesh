"""Tests for the print-prep driver.

Runs in the trellis venv, which has trimesh/scipy/skimage but no pytest, so
this doubles as a plain script:

    spike/vendor/trellis-mac/.venv/bin/python spike/tests/test_prepare_print.py

Everything is built from primitives — no dependency on generated artifacts,
which are gitignored and absent on a fresh clone.
"""

import importlib.util
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np
import trimesh
from skimage import measure
from trimesh.graph import connected_component_labels

DRIVER = Path(__file__).resolve().parents[1] / "drivers" / "prepare_print.py"
_spec = importlib.util.spec_from_file_location("prepare_print", DRIVER)
pp = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(pp)


def _remesh(mesh, resolution, use_sdf, taubin):
    m0 = pp.weld(mesh)
    pitch = float(m0.extents.max()) / resolution
    solid, origin = pp.solid_volume(m0, pitch)
    if use_sdf:
        field = pp.narrowband_field(m0, solid, pp.coarse_field(solid), origin, pitch)
        level = 0.0
    else:
        field, level = solid.astype(np.float32), 0.5
    v, f, _, _ = measure.marching_cubes(field, level=level, spacing=(pitch,) * 3)
    out = trimesh.Trimesh(vertices=v + origin, faces=f, process=False)
    if taubin:
        trimesh.smoothing.filter_taubin(out, iterations=taubin)
    pp.cleanup(out)
    return out, pitch


def _radial_error(mesh, radius):
    pts, _ = trimesh.sample.sample_surface(mesh, 100_000)
    return np.abs(np.linalg.norm(pts - mesh.bounds.mean(axis=0), axis=1) - radius)


def test_weld_recovers_connectivity_split_by_uv_seams():
    """xatlas splits vertices along UV seams; welding must undo that."""
    box = trimesh.creation.box()
    split = trimesh.Trimesh(
        vertices=box.vertices[box.faces].reshape(-1, 3),
        faces=np.arange(len(box.faces) * 3).reshape(-1, 3),
        process=False,
    )
    _, split_boundary = pp.edge_counts(split)
    _, welded_boundary = pp.edge_counts(pp.weld(split))

    assert split_boundary > 0, "unwelded mesh should look full of holes"
    assert welded_boundary == 0, f"welded box should be closed, got {welded_boundary}"


def test_sdf_beats_binary_marching_cubes_on_a_known_sphere():
    """The core claim: a binary occupancy grid quantises the surface to a
    half-voxel lattice, and no amount of Taubin removes that.

    Measured ~0.45 voxels for binary vs ~0.016 for the signed field, so the
    bound here is loose enough to survive tuning and tight enough that losing
    the sub-voxel sign would trip it."""
    sphere = trimesh.creation.icosphere(subdivisions=5, radius=0.4)

    binary, pitch = _remesh(sphere, 128, use_sdf=False, taubin=12)
    sdf, _ = _remesh(sphere, 128, use_sdf=True, taubin=4)

    binary_err = _radial_error(binary, 0.4).mean() / pitch
    sdf_err = _radial_error(sdf, 0.4).mean() / pitch
    assert sdf_err < 0.10, f"expected sub-0.1-voxel accuracy, got {sdf_err:.4f}"
    assert sdf_err < binary_err * 0.2, (
        f"SDF should be far closer to the true sphere: {sdf_err:.4f} vs {binary_err:.4f} voxels"
    )


def _lattice_snap(mesh, pitch, axis=2, horiz_cos=0.80):
    """How strongly near-horizontal vertices pile up on the voxel lattice.

    0 = free-floating (smooth), 1 = fully snapped (terraced). Wide terraces are
    invisible to curvature metrics but show up sharply here, which is what the
    roof of a car suffers from.
    """
    n = np.asarray(mesh.vertex_normals)
    flat = np.abs(n[:, axis]) > horiz_cos
    assert flat.sum() > 100, "fixture has too little near-horizontal surface"
    phase = 2 * np.pi * (np.asarray(mesh.vertices)[flat, axis] / pitch % 1.0)
    return float(np.hypot(np.cos(phase).mean(), np.sin(phase).mean()))


def test_shallow_surfaces_do_not_terrace():
    """A near-horizontal surface is the worst case: its steps are widest and a
    low-pass filter cannot touch them. The signed field must place those
    vertices off-lattice."""
    # Very oblate: a broad shallow top, the same geometry as a car's roof and
    # windscreen, where the terraces are widest. Measured 0.695 binary vs 0.113
    # signed, so the bound below catches a regression toward the grid long
    # before it gets back to binary behaviour.
    dome = trimesh.creation.icosphere(subdivisions=5, radius=0.5)
    dome.apply_scale([1.0, 1.0, 0.12])

    binary, pitch = _remesh(dome, 128, use_sdf=False, taubin=12)
    sdf, _ = _remesh(dome, 128, use_sdf=True, taubin=4)

    binary_snap = _lattice_snap(binary, pitch)
    sdf_snap = _lattice_snap(sdf, pitch)
    assert sdf_snap < 0.35, f"shallow surface snapped to the grid: {sdf_snap:.3f}"
    assert sdf_snap < binary_snap * 0.35, (
        f"terracing not removed: {sdf_snap:.3f} vs binary {binary_snap:.3f}"
    )


def test_occupancy_clamp_is_one_sided():
    """Occupancy OVER-covers, so it can veto the vote claiming outside voxels
    (which is what stopped the 8% inflation) but must not veto the vote carving
    inside ones — clamping both ways handed the glass back to the grid."""
    from scipy.spatial import cKDTree

    dome = trimesh.creation.icosphere(subdivisions=4, radius=0.5)
    dome.apply_scale([1.0, 1.0, 0.35])
    m0 = pp.weld(dome)
    pitch = float(m0.extents.max()) / 96
    solid, origin = pp.solid_volume(m0, pitch)
    coarse = pp.coarse_field(solid)
    band = np.abs(coarse) <= pp.BAND_VOXELS
    centers = np.array(np.nonzero(band)).T * pitch + origin
    tris = np.asarray(m0.triangles)
    keep = pp.on_outer_surface(tris.mean(1), coarse, solid.shape, origin, pitch)
    _, sign = pp.signed_distance_vote(
        tris[keep], np.asarray(m0.face_normals)[keep],
        cKDTree(tris[keep].mean(1)), centers,
    )
    occupancy = np.where(solid[band], -1.0, 1.0)
    field = pp.narrowband_field(m0, solid, coarse, origin, pitch)

    # deep inside the occupancy solid, the field must be free to disagree
    deep_inside = coarse[band] < -pp.SIGN_VOTE_SHELL
    carving = deep_inside & (sign > 0) & (occupancy < 0)
    if carving.sum():
        got = np.sign(field[band][carving])
        assert (got > 0).mean() > 0.9, "the clamp is blocking the vote from carving inward"

    # well outside it, the vote must never be allowed to claim the voxel
    far_outside = coarse[band] > pp.SIGN_VOTE_SHELL
    assert (field[band][far_outside] > 0).all(), "hull expanded beyond the occupancy bound"


def test_sign_vote_does_not_inflate_the_hull():
    """The normal vote alone inflated the car ~8% in one axis: where winding
    flips, points outside read as inside and drag the surface out. Occupancy
    bounds the vote to a shell, which is what keeps the size honest."""
    box = trimesh.creation.box(extents=[0.6, 0.4, 1.0])
    # flip a third of the faces to imitate TRELLIS's inconsistent winding
    broken = box.copy()
    faces = np.asarray(broken.faces).copy()
    faces[::3] = faces[::3][:, ::-1]
    broken = trimesh.Trimesh(vertices=broken.vertices, faces=faces, process=False)

    out, _ = _remesh(broken, 96, use_sdf=True, taubin=2)
    ratio = out.extents / box.extents
    assert np.all(ratio < 1.08), f"hull inflated beyond tolerance: {ratio.round(4)}"
    assert np.all(ratio > 0.92), f"hull shrank beyond tolerance: {ratio.round(4)}"


def test_drop_floaters_leaves_one_solid():
    """A print has to be a single body; a slicer treats debris as real."""
    body = trimesh.creation.icosphere(subdivisions=4, radius=1.0)
    speck = trimesh.creation.icosphere(subdivisions=0, radius=0.02)
    speck.apply_translation([3.0, 0, 0])
    combined = trimesh.util.concatenate([body, speck])
    share = len(speck.faces) / len(combined.faces)
    assert share < pp.FLOATER_MIN_FRACTION, f"fixture speck is not debris ({share:.4f})"

    removed = pp.drop_floaters(combined)
    labels = connected_component_labels(
        combined.face_adjacency, node_count=len(combined.faces)
    )
    assert removed == 1, f"expected 1 component removed, got {removed}"
    assert len(np.bincount(labels)) == 1, "the body should be all that is left"
    assert len(combined.faces) == len(body.faces)
    assert combined.is_watertight


def test_taubin_cannot_fix_binary_quantisation():
    """Smoothing harder is not a substitute for the SDF — it barely moves the
    mean error, which is why the terracing survived 12 iterations in the field."""
    sphere = trimesh.creation.icosphere(subdivisions=5, radius=0.4)
    errs = []
    for iterations in (0, 24):
        m, pitch = _remesh(sphere, 128, use_sdf=False, taubin=iterations)
        errs.append(_radial_error(m, 0.4).mean() / pitch)
    assert abs(errs[0] - errs[1]) < 0.05 * errs[0], (
        f"expected Taubin to leave binary error ~unchanged, got {errs[0]:.3f} -> {errs[1]:.3f}"
    )


def test_grade_rejects_a_collapsed_mesh_that_is_topologically_perfect():
    """A degenerate wedge is watertight and manifold; only fidelity catches it."""
    assert pp.grade(True, 0, 1.0, coverage=0.04, deviation=62.5) == "error"


def test_grade_flags_partial_coverage_as_warning():
    """The old status logic could never return 'warning' — boundary edges imply
    not-watertight, so that branch was unreachable and the amber UI state dead."""
    assert pp.grade(True, 0, 1.0, coverage=0.90, deviation=1.0) == "warning"
    # between the warn and error deviation bands
    assert pp.grade(True, 0, 1.0, coverage=1.0, deviation=4.0) == "warning"
    assert pp.grade(True, 0, 1.0, coverage=1.0, deviation=1.0) == "healthy"
    # the healthy population measures 1.98-2.52 voxels, so it must clear the band
    assert pp.grade(True, 0, 1.0, coverage=1.0, deviation=2.52) == "healthy"


def test_fidelity_gate_does_not_flip_with_resolution():
    """Coverage and hull depth are physical distances expressed in voxels, so
    left unscaled they drift with the grid and fail a mesh for being finer —
    the same car swung 0.99 to 0.85 across resolutions before this was fixed.
    A model that passes at one resolution must pass at all of them."""
    import json

    sphere = trimesh.creation.icosphere(subdivisions=4, radius=0.4)
    with tempfile.TemporaryDirectory() as tmp:
        glb = Path(tmp) / "in.glb"
        glb.write_bytes(trimesh.Scene(sphere).export(file_type="glb"))
        seen = {}
        for res in (96, 192, 256, 384):
            proc = subprocess.run(
                [sys.executable, str(DRIVER), str(glb), str(Path(tmp) / f"{res}.stl"),
                 "--resolution", str(res)],
                capture_output=True, text=True,
            )
            assert proc.returncode == 0, f"res {res}: {proc.stderr[-400:]}"
            report = json.loads(proc.stdout)
            seen[res] = report["status"]
            assert 0.0 <= report["surface_coverage"] <= 1.0, f"res {res}: coverage out of range"
        assert set(seen.values()) == {"healthy"}, f"gate flipped with resolution: {seen}"


def test_physical_tolerance_never_goes_sub_voxel():
    """Scaling down is what emptied the hull selection and made coverage nan."""
    for res in (32, 96, 256, 384, 512):
        assert pp.physical(pp.OUTER_SURFACE_VOX, res) >= pp.OUTER_SURFACE_VOX
        assert pp.physical(pp.COVERAGE_TOLERANCE_VOX, res) >= pp.COVERAGE_TOLERANCE_VOX
    # above the reference it must actually track the grid
    assert pp.physical(2.0, 512) == 4.0


def test_grade_still_rejects_broken_topology():
    assert pp.grade(False, 0, 1.0, coverage=1.0, deviation=1.0) == "error"
    assert pp.grade(True, 5, 1.0, coverage=1.0, deviation=1.0) == "error"
    assert pp.grade(True, 0, 0.0, coverage=1.0, deviation=1.0) == "error"


def test_material_smoothness_is_none_without_a_texture():
    """Untextured input must degrade to uniform smoothing, not crash."""
    box = trimesh.creation.box()
    assert pp.material_smoothness(box, np.asarray(box.vertices)) is None


def test_material_smoothness_tracks_the_roughness_channel():
    """Glossy (low roughness) should read as 'this surface wants to be smooth'."""
    from PIL import Image

    sphere = trimesh.creation.icosphere(subdivisions=3, radius=0.4)
    uv = np.zeros((len(sphere.vertices), 2))
    uv[:, 0] = np.linspace(0, 1, len(sphere.vertices))
    # left half glossy (roughness 0.1), right half rough (roughness 0.9)
    mr = np.zeros((8, 8, 3), np.uint8)
    mr[:, :4, 1] = 26
    mr[:, 4:, 1] = 230
    sphere.visual = trimesh.visual.TextureVisuals(
        uv=uv, material=trimesh.visual.material.PBRMaterial(
            metallicRoughnessTexture=Image.fromarray(mr)
        )
    )
    got = pp.material_smoothness(sphere, np.asarray(sphere.vertices))
    assert got is not None
    glossy, rough = got[uv[:, 0] < 0.4].mean(), got[uv[:, 0] > 0.6].mean()
    assert glossy > rough + 0.4, f"glossy {glossy:.2f} should far exceed rough {rough:.2f}"


def test_driver_end_to_end_produces_a_watertight_stl_and_report():
    import json

    sphere = trimesh.creation.icosphere(subdivisions=4, radius=0.4)
    with tempfile.TemporaryDirectory() as tmp:
        glb, stl = Path(tmp) / "in.glb", Path(tmp) / "out.stl"
        glb.write_bytes(trimesh.Scene(sphere).export(file_type="glb"))
        proc = subprocess.run(
            [sys.executable, str(DRIVER), str(glb), str(stl),
             "--height-mm", "40", "--resolution", "96"],
            capture_output=True, text=True,
        )
        assert proc.returncode == 0, proc.stderr[-500:]
        report = json.loads(proc.stdout)
        assert stl.exists()
        assert report["watertight"] is True
        assert report["non_manifold_edges"] == 0
        assert report["status"] == "healthy", report
        # scaled to 40mm tall and sitting on the bed
        assert abs(report["dimensions_mm"][2] - 40.0) < 0.01
        assert abs(trimesh.load(stl, force="mesh").bounds[0][2]) < 1e-6


if __name__ == "__main__":
    tests = [v for k, v in sorted(globals().items()) if k.startswith("test_")]
    failed = 0
    for fn in tests:
        try:
            fn()
            print(f"  PASS  {fn.__name__}")
        except AssertionError as exc:
            failed += 1
            print(f"  FAIL  {fn.__name__}: {exc}")
        except Exception as exc:  # noqa: BLE001 - report, don't mask
            failed += 1
            print(f"  ERROR {fn.__name__}: {type(exc).__name__}: {exc}")
    print(f"\n{len(tests) - failed}/{len(tests)} passed")
    sys.exit(1 if failed else 0)
