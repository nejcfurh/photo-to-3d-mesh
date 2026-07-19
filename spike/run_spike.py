"""Spike orchestrator: photo → rembg → {trellis-mac, TripoSR} → GLB + metrics.

Runs on system python3 (stdlib only); model work happens in the two venvs.

  python3 run_spike.py [--photos-dir test-photos] [--skip-trellis] [--skip-triposr]

Outputs per photo under outputs/eval/<stem>/:
  cutout.png            rembg result (the app's before/after preview asset)
  triposr/mesh.glb      TripoSR result (vertex colors)
  trellis/model.glb     trellis-mac result (PBR textures)
Plus outputs/eval/results.json and results.md with the kill-criterion table.

Kill criterion (CONTEXT.md): >=8/10 keepable, each <3 min generation
(one-time pipeline load excluded — the app loads once per server process),
no crashes. Keep/toss quality judgments are made by a human afterwards.
"""

import argparse
import json
import os
import re
import subprocess
import sys
import time

SPIKE = os.path.dirname(os.path.abspath(__file__))
TRIPOSR_PY = os.path.join(SPIKE, "venvs", "triposr", "bin", "python")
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
        subprocess.run([TRIPOSR_PY, "-c", REMBG_SNIPPET, *pairs], check=True)
    return cutouts


def run_triposr(cutouts: dict[str, str], out_root: str) -> dict:
    out_dir = os.path.join(out_root, "_triposr_batch")
    subprocess.run(
        [TRIPOSR_PY, os.path.join(SPIKE, "drivers", "triposr_batch.py"), out_dir,
         *cutouts.values()],
        check=False,
    )
    timings_path = os.path.join(out_dir, "timings.json")
    with open(timings_path) as f:
        timings = json.load(f)
    # move each mesh next to its photo's other artifacts
    for stem, entry in timings["photos"].items():
        if entry.get("ok"):
            dst_dir = os.path.join(out_root, stem, "triposr")
            os.makedirs(dst_dir, exist_ok=True)
            dst = os.path.join(dst_dir, "mesh.glb")
            os.replace(entry["glb"], dst)
            entry["glb"] = dst
    return timings


def run_trellis(cutouts: dict[str, str], out_root: str) -> dict:
    results = {"photos": {}}
    for stem, cutout in cutouts.items():
        dst_dir = os.path.join(out_root, stem, "trellis")
        os.makedirs(dst_dir, exist_ok=True)
        out_base = os.path.join(dst_dir, "model")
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


def qa_meshes(results: dict) -> None:
    for model_results in results.values():
        globs = [e["glb"] for e in model_results["photos"].values() if e.get("ok")]
        if not globs:
            continue
        proc = subprocess.run(
            [TRIPOSR_PY, os.path.join(SPIKE, "drivers", "check_mesh.py"), *globs],
            capture_output=True, text=True, check=True,
        )
        # pymeshfix's C++ layer prints warnings to stdout ahead of the JSON
        payload = proc.stdout[proc.stdout.index("[") :]
        for check in json.loads(payload):
            for entry in model_results["photos"].values():
                if entry.get("glb") == check["path"]:
                    entry["qa"] = check


def write_report(results: dict, out_root: str) -> None:
    with open(os.path.join(out_root, "results.json"), "w") as f:
        json.dump(results, f, indent=2)
    lines = [
        "# Spike results",
        "",
        "Kill criterion: >=8/10 keepable, each <3 min generation (load excluded), no crashes.",
        "Keep/toss judgment per mesh is human — fill in the last column.",
        "",
    ]
    for model, model_results in results.items():
        lines += [f"## {model}", "",
                  "| photo | ok | gen (s) | <3min | verts | faces | textured | watertight(repaired) | keep? |",
                  "|---|---|---|---|---|---|---|---|---|"]
        for stem, e in sorted(model_results["photos"].items()):
            qa = e.get("qa", {})
            gen = e.get("generate_s")
            textured = "UV" if qa.get("has_uv_texture") else ("vtx" if qa.get("has_vertex_colors") else "none")
            lines.append(
                f"| {stem} | {'Y' if e.get('ok') else 'CRASH'} "
                f"| {gen:.0f} | {'Y' if gen and gen < 180 else 'N'} "
                f"| {qa.get('vertices', '-')} | {qa.get('faces', '-')} | {textured} "
                f"| {qa.get('watertight', '-')}({qa.get('watertight_after_repair', '-')}) |  |"
                if gen is not None else
                f"| {stem} | {'Y' if e.get('ok') else 'CRASH'} | - | - | - | - | - | - |  |"
            )
        lines.append("")
    with open(os.path.join(out_root, "results.md"), "w") as f:
        f.write("\n".join(lines))
    print(f"\nWrote {out_root}/results.md and results.json", flush=True)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--photos-dir", default=os.path.join(SPIKE, "test-photos"))
    ap.add_argument("--skip-trellis", action="store_true")
    ap.add_argument("--skip-triposr", action="store_true")
    args = ap.parse_args()

    photos = find_photos(args.photos_dir)
    if not photos:
        sys.exit(f"No photos in {args.photos_dir}")
    print(f"{len(photos)} photos", flush=True)

    out_root = os.path.join(SPIKE, "outputs", "eval")
    os.makedirs(out_root, exist_ok=True)
    cutouts = run_rembg(photos, out_root)

    results = {}
    if not args.skip_triposr:
        results["triposr"] = run_triposr(cutouts, out_root)
    if not args.skip_trellis:
        results["trellis"] = run_trellis(cutouts, out_root)
    qa_meshes(results)
    write_report(results, out_root)


if __name__ == "__main__":
    main()
