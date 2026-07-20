"""Turn a generated GLB into a 3D-printing-ready STL.

Runs in the trellis venv (has trimesh). Mirrors the printing path a tool like
Meshy exposes as "Repair Printability": voxel-remesh the whole model into one
watertight manifold, then orient and scale it for the print bed.

TRELLIS output is many overlapping, disconnected surface shells — keeping the
largest connected component or feeding it to a boundary-repair tool discards
most of the object. Voxelising every shell into a single volume, filling the
interior, and re-extracting the surface unifies them into a solid that
resembles the whole model and is guaranteed manifold. Textures are dropped on
purpose — an STL is geometry only, and the retopology invalidates the UVs.

Usage:
  prepare_print.py <input.glb> <output.stl> [--height-mm N]
                   [--origin bottom|center] [--resolution N]
Prints a JSON printability report to stdout.
"""

import argparse
import json
import sys

import numpy as np
import trimesh
from scipy import ndimage
from trimesh.graph import connected_component_labels
from trimesh.grouping import group_rows


def _edge_counts(mesh: trimesh.Trimesh) -> tuple[int, int]:
    """(non_manifold_edges, boundary_edges) — edges shared by >2 or exactly 1 face."""
    if len(mesh.faces) == 0:
        return 0, 0
    sizes = [len(g) for g in group_rows(mesh.edges_sorted)]
    non_manifold = sum(1 for c in sizes if c > 2)
    boundary = sum(1 for c in sizes if c == 1)
    return non_manifold, boundary


def _status(watertight: bool, non_manifold: int, boundary: int, volume: float) -> str:
    if not watertight or non_manifold > 0 or volume <= 0:
        return "error"
    if boundary > 0:
        return "warning"
    return "healthy"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("input")
    ap.add_argument("output")
    ap.add_argument("--height-mm", type=float, default=50.0)
    ap.add_argument("--origin", choices=["bottom", "center"], default="bottom")
    ap.add_argument("--resolution", type=int, default=256,
                    help="voxels across the longest axis — higher = more detail, bigger STL")
    args = ap.parse_args()

    # force='mesh' concatenates a multi-geometry GLB scene into one Trimesh.
    source = trimesh.load(args.input, force="mesh")
    if source.is_empty or len(source.faces) == 0:
        sys.exit("Input mesh is empty")
    # count shells via face labels — split() would materialise thousands of
    # submeshes and blow up memory on fragmented TRELLIS output.
    labels = connected_component_labels(source.face_adjacency, node_count=len(source.faces))
    raw_components = int(labels.max()) + 1 if len(labels) else 0

    # --- voxel remesh: rasterise every shell into one volume, make it a solid,
    #     and re-extract a single watertight surface ---
    pitch = float(source.extents.max()) / args.resolution
    # pad for morphology headroom; the mesh is re-centred later so the absolute
    # voxel origin doesn't matter.
    occupied = np.pad(np.asarray(source.voxelized(pitch).matrix, dtype=bool), 3)
    # TRELLIS surfaces are thin shells riddled with pinholes — voxelising them
    # alone leaves a holey double-walled skin (not watertight). Closing seals
    # the pinholes; filling the enclosed interior makes it a printable solid.
    occupied = ndimage.binary_closing(occupied, iterations=2)
    occupied = ndimage.binary_fill_holes(occupied)
    # matrix_to_marching_cubes pads the volume, so the surface closes at the
    # boundary → watertight manifold.
    mesh = trimesh.voxel.ops.matrix_to_marching_cubes(occupied, pitch=pitch)

    # marching cubes leaves voxel stair-stepping; Taubin smoothing removes it
    # without the shrinkage a plain Laplacian would cause.
    trimesh.smoothing.filter_taubin(mesh, iterations=12)

    # clear the few degenerate/duplicate faces smoothing can leave behind,
    # which otherwise show up as non-manifold edges.
    mesh.merge_vertices()
    mesh.update_faces(mesh.nondegenerate_faces())
    mesh.update_faces(mesh.unique_faces())
    mesh.remove_unreferenced_vertices()
    mesh.fix_normals()

    # --- orient for printing: glTF is Y-up, print beds are Z-up ---
    mesh.apply_transform(trimesh.transformations.rotation_matrix(np.pi / 2, [1, 0, 0]))

    # --- scale so the model stands `height_mm` tall in Z ---
    height = float(mesh.extents[2])
    if height > 0:
        mesh.apply_scale(args.height_mm / height)

    # --- place on the origin ---
    lo, hi = mesh.bounds
    mid = (lo + hi) / 2
    if args.origin == "bottom":
        mesh.apply_translation([-mid[0], -mid[1], -lo[2]])
    else:
        mesh.apply_translation(-mid)

    mesh.export(args.output)

    non_manifold, boundary = _edge_counts(mesh)
    volume = float(mesh.volume)
    report = {
        "status": _status(mesh.is_watertight, non_manifold, boundary, volume),
        "triangles": int(len(mesh.faces)),
        "watertight": bool(mesh.is_watertight),
        "volume_mm3": round(volume, 2),
        "non_manifold_edges": non_manifold,
        "boundary_edges": boundary,
        "dimensions_mm": [round(float(d), 2) for d in mesh.extents],
        "components_removed": raw_components - 1,
    }
    json.dump(report, sys.stdout)


if __name__ == "__main__":
    main()
