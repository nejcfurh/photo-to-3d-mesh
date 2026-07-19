"""CLI pipeline: photo → rembg → trellis-mac → GLB + mesh QA.

Runs on system python3 (stdlib only); model work happens in the trellis venv.

  python3 run_spike.py [--photos-dir test-photos] [--out-dir outputs/run]

Outputs per photo under <out-dir>/<stem>/:
  cutout.png    rembg result (the app's before/after preview asset)
  model.glb     trellis-mac result (PBR textures, alphaMode patched OPAQUE)
Plus <out-dir>/results.json with timings and QA (watertight/repair) per mesh.
"""

import argparse
import json
import os
import re
import subprocess
import sys
import time

SPIKE = os.path.dirname(os.path.abspath(__file__))
TRELLIS_PY = os.path.join(SPIKE, "vendor", "trellis-mac", ".venv", "bin", "python")
TRELLIS_GEN = os.path.join(SPIKE, "vendor", "trellis-mac", "generate.py")

REMBG_SNIPPET = """
import sys
from rembg import remove, new_session
from PIL import Image
session = new_session()
for src, dst in zip(sys.argv[1::2], sys.argv[2::2]):
    img = Image.open(src)
    img.thumbnail((2048, 2048))  # validate/resize step from the pipeline
    remove(img, session=session).save(dst)
    print(f"[rembg] {src} -> {dst}", flush=True)
"""


def find_photos(photos_dir: str) -> list[str]:
    exts = (".png", ".jpg", ".jpeg", ".webp")
    return sorted(
        os.path.join(photos_dir, f)
        for f in os.listdir(photos_dir)
        if f.lower().endswith(exts)
    )


def run_rembg(photos: list[str], out_root: str) -> dict[str, str]:
    pairs, cutouts = [], {}
    for p in photos:
        stem = os.path.splitext(os.path.basename(p))[0]
        photo_out = os.path.join(out_root, stem)
        os.makedirs(photo_out, exist_ok=True)
        dst = os.path.join(photo_out, "cutout.png")
        cutouts[stem] = dst
        if not os.path.exists(dst):
            pairs += [p, dst]
    if pairs:
        subprocess.run([TRELLIS_PY, "-c", REMBG_SNIPPET, *pairs], check=True)
    return cutouts


def run_trellis(cutouts: dict[str, str], out_root: str) -> dict:
    results = {"photos": {}}
    for stem, cutout in cutouts.items():
        out_base = os.path.join(out_root, stem, "model")
        entry: dict = {"ok": False}
        t0 = time.time()
        proc = subprocess.run(
            [TRELLIS_PY, TRELLIS_GEN, cutout, "--output", out_base],
            cwd=os.path.join(SPIKE, "vendor", "trellis-mac"),
            capture_output=True, text=True,
        )
        entry["wall_s"] = time.time() - t0
        tail = "\n".join(proc.stdout.splitlines()[-15:])
        # generate.py prints "Loaded in Xs", "Generation time: Xs", "Bake time: Xs";
        # generation+bake is the per-photo cost — pipeline load happens once in the app
        load = re.search(r"Loaded in (\d+)s", proc.stdout)
        gen = re.search(r"Generation time: ([\d.]+)s", proc.stdout)
        bake = re.search(r"Bake time: ([\d.]+)s", proc.stdout)
        if load:
            entry["load_s"] = float(load.group(1))
        if gen:
            entry["generate_s"] = float(gen.group(1)) + (float(bake.group(1)) if bake else 0.0)
        if proc.returncode == 0 and os.path.exists(out_base + ".glb"):
            entry["ok"] = True
            entry["glb"] = out_base + ".glb"
            print(f"[trellis] {stem}: gen+bake {entry.get('generate_s', '?')}s", flush=True)
        else:
            entry["error"] = f"exit {proc.returncode}: {tail[-500:]}"
            print(f"[trellis] {stem}: FAILED (exit {proc.returncode})", flush=True)
        results["photos"][stem] = entry
    return results


def fix_alpha(results: dict) -> None:
    globs = [e["glb"] for e in results["photos"].values() if e.get("ok")]
    if globs:
        subprocess.run(
            [TRELLIS_PY, os.path.join(SPIKE, "drivers", "fix_glb_alpha.py"), *globs],
            check=True,
        )


def qa_meshes(results: dict) -> None:
    globs = [e["glb"] for e in results["photos"].values() if e.get("ok")]
    if not globs:
        return
    proc = subprocess.run(
        [TRELLIS_PY, os.path.join(SPIKE, "drivers", "check_mesh.py"), *globs],
        capture_output=True, text=True, check=True,
    )
    # pymeshfix's C++ layer prints warnings to stdout ahead of the JSON
    payload = proc.stdout[proc.stdout.index("[") :]
    for check in json.loads(payload):
        for entry in results["photos"].values():
            if entry.get("glb") == check["path"]:
                entry["qa"] = check


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--photos-dir", default=os.path.join(SPIKE, "test-photos"))
    ap.add_argument("--out-dir", default=os.path.join(SPIKE, "outputs", "run"))
    args = ap.parse_args()

    photos = find_photos(args.photos_dir)
    if not photos:
        sys.exit(f"No photos in {args.photos_dir}")
    print(f"{len(photos)} photos", flush=True)

    os.makedirs(args.out_dir, exist_ok=True)
    cutouts = run_rembg(photos, args.out_dir)
    results = run_trellis(cutouts, args.out_dir)
    fix_alpha(results)
    qa_meshes(results)

    with open(os.path.join(args.out_dir, "results.json"), "w") as f:
        json.dump(results, f, indent=2)
    print(f"\nWrote {args.out_dir}/results.json", flush=True)


if __name__ == "__main__":
    main()
