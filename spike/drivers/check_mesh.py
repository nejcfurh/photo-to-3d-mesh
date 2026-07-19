"""Mesh QA for spike outputs. Runs inside spike/venvs/triposr (has trimesh).

For each GLB: does it parse, vertex/face counts, texture presence,
watertightness, and whether trimesh hole-filling gets it watertight
(the 3D-printing half of the kill criterion).

Usage: python check_mesh.py mesh1.glb [mesh2.glb ...]  → JSON on stdout
"""

import json
import sys

import trimesh


def check(path: str) -> dict:
    r = {"path": path, "parses": False}
    try:
        scene = trimesh.load(path)
        meshes = (
            list(scene.geometry.values()) if isinstance(scene, trimesh.Scene) else [scene]
        )
        if not meshes:
            r["error"] = "no geometry in file"
            return r
        mesh = max(meshes, key=lambda m: len(m.faces))
        r["parses"] = True
        r["vertices"] = int(len(mesh.vertices))
        r["faces"] = int(len(mesh.faces))
        visual = mesh.visual
        r["has_uv_texture"] = bool(
            getattr(visual, "uv", None) is not None
            and getattr(getattr(visual, "material", None), "baseColorTexture", None)
            is not None
        )
        r["has_vertex_colors"] = bool(
            getattr(visual, "kind", None) == "vertex"
            or getattr(getattr(visual, "vertex_colors", None), "size", 0)
        )
        r["watertight"] = bool(mesh.is_watertight)
        if not mesh.is_watertight:
            repaired = mesh.copy()
            trimesh.repair.fill_holes(repaired)
            trimesh.repair.fix_normals(repaired)
            watertight = bool(repaired.is_watertight)
            if not watertight:
                # trimesh fill_holes only closes simple holes; pymeshfix does a
                # full manifold reconstruction (what the app's print-export
                # path would use). Loses vertex colors/UVs — geometry check only.
                import pymeshfix

                import numpy as np

                vclean, fclean = pymeshfix.clean_from_arrays(
                    np.ascontiguousarray(mesh.vertices, dtype=np.float64),
                    np.ascontiguousarray(mesh.faces, dtype=np.int32),
                )
                fixed = trimesh.Trimesh(vertices=vclean, faces=fclean)
                watertight = bool(fixed.is_watertight)
                r["repair_tool"] = "pymeshfix"
            r["watertight_after_repair"] = watertight
        else:
            r["watertight_after_repair"] = True
    except Exception as e:
        r["error"] = f"{type(e).__name__}: {e}"
    return r


if __name__ == "__main__":
    print(json.dumps([check(p) for p in sys.argv[1:]], indent=2))
