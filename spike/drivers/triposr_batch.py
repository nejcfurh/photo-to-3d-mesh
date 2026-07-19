"""TripoSR batch driver for the spike. Runs inside spike/venvs/triposr.

Loads TSR once, then processes every cutout image passed on argv.
TripoSR's own run.py forces CPU when CUDA is absent; this driver targets MPS
and falls back to CPU only if the MPS run raises.

Usage: python triposr_batch.py OUT_DIR cutout1.png [cutout2.png ...]
Writes OUT_DIR/<stem>/mesh.glb and OUT_DIR/timings.json.
"""

import json
import os
import resource
import sys
import time

os.environ.setdefault("PYTORCH_ENABLE_MPS_FALLBACK", "1")

VENDOR = os.path.join(os.path.dirname(__file__), "..", "vendor", "TripoSR")
sys.path.insert(0, VENDOR)

import numpy as np
import torch
from PIL import Image

from tsr.system import TSR
from tsr.utils import resize_foreground

# torchmcubes only accepts CPU tensors; upstream avoids this by forcing the
# whole model to CPU when CUDA is absent. Keep inference on MPS and hop to
# CPU just for marching cubes.
import tsr.models.isosurface as _iso

_orig_mc = _iso.marching_cubes


def _mc_on_cpu(vol, threshold):
    return _orig_mc(vol.detach().cpu(), threshold)


_iso.marching_cubes = _mc_on_cpu


def load_model(device: str) -> TSR:
    model = TSR.from_pretrained(
        "stabilityai/TripoSR", config_name="config.yaml", weight_name="model.ckpt"
    )
    model.renderer.set_chunk_size(8192)
    model.to(device)
    return model


def prepare(cutout_path: str) -> Image.Image:
    # Mirrors run.py's preprocessing: foreground resize, composite on 50% gray.
    image = Image.open(cutout_path).convert("RGBA")
    image = resize_foreground(image, 0.85)
    arr = np.array(image).astype(np.float32) / 255.0
    arr = arr[:, :, :3] * arr[:, :, 3:4] + (1 - arr[:, :, 3:4]) * 0.5
    return Image.fromarray((arr * 255.0).astype(np.uint8))


def main() -> None:
    out_dir = sys.argv[1]
    photos = sys.argv[2:]
    os.makedirs(out_dir, exist_ok=True)

    device = "mps" if torch.backends.mps.is_available() else "cpu"
    t0 = time.time()
    model = load_model(device)
    load_s = time.time() - t0
    print(f"[triposr] model loaded on {device} in {load_s:.1f}s", flush=True)

    results = {"device": device, "load_s": load_s, "photos": {}}
    for path in photos:
        # cutouts are all named cutout.png; the photo's identity is its dir
        stem = os.path.basename(os.path.dirname(path)) or os.path.splitext(
            os.path.basename(path)
        )[0]
        photo_out = os.path.join(out_dir, stem)
        os.makedirs(photo_out, exist_ok=True)
        entry = {"ok": False}
        try:
            image = prepare(path)
            t0 = time.time()
            with torch.no_grad():
                scene_codes = model([image], device=device)
            meshes = model.extract_mesh(scene_codes, True, resolution=256)
            entry["generate_s"] = time.time() - t0
            glb_path = os.path.join(photo_out, "mesh.glb")
            meshes[0].export(glb_path)
            entry["glb"] = glb_path
            entry["ok"] = True
            print(f"[triposr] {stem}: {entry['generate_s']:.1f}s", flush=True)
        except Exception as e:  # record and continue — crashes are spike data
            entry["error"] = f"{type(e).__name__}: {e}"
            print(f"[triposr] {stem}: FAILED {entry['error']}", flush=True)
        results["photos"][stem] = entry

    results["peak_rss_gb"] = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1e9
    with open(os.path.join(out_dir, "timings.json"), "w") as f:
        json.dump(results, f, indent=2)
    print(f"[triposr] done, peak RSS {results['peak_rss_gb']:.1f}GB", flush=True)


if __name__ == "__main__":
    main()
