# Spike state — paused 2026-07-19

## Where things stand

- Both model environments are built, smoke-tested, and committed. Lockfile for TripoSR at `triposr.lock.txt`; trellis-mac env lives in `vendor/trellis-mac/.venv` (full Metal stack, macOS 26 fast path).
- HF auth done; DINOv3 + RMBG-2.0 gated access approved. All weights cached (~21GB total).
- **TripoSR: complete 10/10** — ~4s/photo, all QA'd. User's early verdict: quality "not great" (expected for the control).
- **trellis: 2/10 done** (car 131.6s, coca-cola 93.9s gen+bake) before the run was stopped on user request. GLBs at `outputs/eval/<photo>/trellis/model.glb`.
- Trellis GLBs export with `alphaMode: BLEND` → look transparent in viewers. `drivers/fix_glb_alpha.py` sets them OPAQUE; **car is already patched, coca-cola is NOT yet**.
- Trellis meshes are not watertight (holes; upstream limitation) but pymeshfix repairs them → printing path viable. QA handles this (`drivers/check_mesh.py`).
- User verdict so far: trellis car "much better" than TripoSR.

## To resume

1. `cd spike && nohup python3 run_spike.py --skip-triposr > outputs/eval/run2.log 2>&1 &`
   — reruns trellis on ALL photos including the 2 done (no resume logic; ~85–130s each, ~20 min total). TripoSR results live in `outputs/eval/results.json` only after a full run writes the report — the stopped run never wrote it, so a full `run_spike.py` (no skip) is simplest if in doubt. rembg cutouts are cached either way.
2. After the report: run `drivers/fix_glb_alpha.py` over all `outputs/eval/*/trellis/model.glb`.
3. Hand the user `outputs/eval/results.md` for keep/toss verdicts vs the kill criterion (≥8/10 keepable, <3 min, no crashes — see CONTEXT.md).
4. Timing so far is comfortably inside the bar (78–132s vs 180s limit).

## Known wrinkles

- Bash sandbox blocks `.git` writes, `kill`, PyPI/HF network — model/git commands need unsandboxed runs.
- `outputs/eval/cutout/` is stale junk from a fixed harness bug; safe to delete manually.
- Monitor `kill -0` probes don't work in the sandbox — watch `run.log` content instead.
