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
- **Model choice**: trellis-mac (primary) + TripoSR (control), compared side by side in the spike. SF3D dropped — see [ADR 0001](docs/adr/0001-trellis-mac-over-stable-fast-3d.md).

- **Spike kill criterion**: on 10 diverse test photos, **≥8 must produce a keepable mesh, each in under 3 minutes wall time, with no crash/OOM**. Keepable = presentable in a web viewer AND watertight-repairable (trimesh) without visibly destroying the shape. If neither model clears the bar, the local-inference concept is killed — no app build; pivot options are cloud inference or waiting for better models.

- **v0.5 scope (confirmed)**: upload → automatic background removal → before/after preview → Generate button → live progress with cancellation → interactive 3D viewer → GLB download. Everything else deferred: in-app gallery/SQLite history (the output folder is the history), presets, wireframe mode, mesh reduction, OBJ/ZIP export, WebP input, compat checks, memory/disk warnings, diagnostic export, Tauri packaging. Deferred features return only on observed usage pain.

- **Backend job model (v0.5)**: job-based API with polling. `POST /generations` returns a job ID immediately; `GET /generations/{id}` polled (~1s) for status/progress/result; `DELETE /generations/{id}` cancels. Single in-process worker, one job at a time; concurrent submissions get an explicit "busy" response. No SSE/WebSockets — localhost, single user.

## Working conventions

- Python env managed with `uv`, Python version pinned to whatever trellis-mac requires (not the system 3.14), all dependencies frozen in a lockfile.
- Model weights live in the default Hugging Face cache (`~/.cache/huggingface`), not in the project.
- Backend port: 8137 (avoiding 7860, Gradio's default, to prevent collisions with other local ML tools).
- Frontend (v0.5): React + TypeScript + Vite + React Three Fiber.
