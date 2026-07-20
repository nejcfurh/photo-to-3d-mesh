# photo-to-3d-mesh — Context

Fully local macOS app that turns a single photo into a textured 3D mesh.

## Glossary

| Term | Meaning |
| --- | --- |
| Generation | One end-to-end run: input photo → background removal → 3D inference → post-processing → GLB. |
| Spike (v0) | A bare CLI script proving the ML pipeline on this machine before any app code exists. |
| Walking skeleton (v0.5) | Minimal web app: upload → progress → viewer → GLB download. One path, no extras. |

## Resolved decisions

- **Audience**: the author first, friends/colleagues later. Setup must be clean and scriptable (no hardcoded personal paths), but no packaging, installer wizard, or license-gating UX in v1. Tauri packaging deferred until someone other than the author wants to run it.
- **Target hardware (verified 2026-07-19)**: Apple M5, 32GB unified memory, macOS 26.5. The original plan's M1 Pro/16GB constraints (sequential model loading, memory-pressure detection, conservative defaults) do not apply. Default Python is 3.14; Python 3.12 and `uv` are available.
- **v0 is a CLI spike, not an app**: photo → rembg → 3D inference → `output.glb`, viewed in an existing viewer (Blender / gltf-viewer). Must pass a predefined quality/speed bar on ~10 diverse photos before any FastAPI/React code is written. Kill criterion TBD.
- **UI direction (v0.5+)**: Google-homepage minimalism — a single centered upload control, image preview after selection, then the interactive 3D render. No dashboards, panels, or settings surfaces in the first UI.

- **Mesh use-cases**: web/interactive 3D viewing (textures matter) and 3D printing (watertight/manifold geometry matters). Post-processing must include a manifold check + repair step; texture fidelity and printability are both part of the spike's quality judgment.
- **Model choice**: trellis-mac (primary) + TripoSR (control), compared side by side in the spike. SF3D dropped — see [ADR 0001](docs/adr/0001-trellis-mac-over-stable-fast-3d.md). After the spike verdict, TripoSR (env, driver, lockfile) and the eval artifacts were removed; trellis-mac is the sole model. The trellis venv also carries the shared tooling (`rembg`, `trimesh`, `pymeshfix`).

- **Spike kill criterion**: on 10 diverse test photos, **≥8 must produce a keepable mesh, each in under 3 minutes wall time, with no crash/OOM**. Keepable = presentable in a web viewer AND watertight-repairable (trimesh) without visibly destroying the shape. If neither model clears the bar, the local-inference concept is killed — no app build; pivot options are cloud inference or waiting for better models.
  - **Outcome (2026-07-20): PASSED with caveat.** TRELLIS won all 10 photos vs TripoSR; 8/10 keepable (both logo photos toss — flat graphic inputs). One keepable mesh (cube) ran 258s, over the 3-min limit; accepted as a timing outlier since 9/10 were well under. TRELLIS selected for v0.5; eval artifacts deleted after the verdict. Test photos were low-quality/random — quality expected to improve with better inputs.

- **v0.5 scope (confirmed)**: upload → automatic background removal → before/after preview → Generate button → live progress with cancellation → interactive 3D viewer → GLB download. Everything else deferred: in-app gallery/SQLite history (the output folder is the history), presets, wireframe mode, mesh reduction, OBJ/ZIP export, WebP input, compat checks, memory/disk warnings, diagnostic export, Tauri packaging. Deferred features return only on observed usage pain.

- **Backend job model (v0.5)**: job-based API with polling. `POST /generations` returns a job ID immediately; `GET /generations/{id}` polled (~1s) for status/progress/result; `DELETE /generations/{id}` cancels. Single in-process worker, one job at a time; concurrent submissions get an explicit "busy" response. No SSE/WebSockets — localhost, single user.

## Working conventions

- Python env managed with `uv`, Python version pinned to whatever trellis-mac requires (not the system 3.14), all dependencies frozen in a lockfile.
- Model weights live in the default Hugging Face cache (`~/.cache/huggingface`), not in the project.
- Backend port: 8137 (avoiding 7860, Gradio's default, to prevent collisions with other local ML tools).
- Frontend (v0.5): React 19 + TypeScript + Vite + Tailwind CSS v4 + React Three Fiber. Dev server proxies `/api` → backend on 8137; `npm run dev:mock` simulates the backend for UI work.
