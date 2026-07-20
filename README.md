# photo-to-3d-mesh

Turn a single photo of an object into a textured, 3D-printable mesh — running
entirely on your Mac, no cloud. Upload a photo, watch it generate, orbit the
model in the browser, and download a `.glb` (for viewing) or a watertight
`.stl` (for printing).

> Status: **v0.5 walking skeleton.** One object per photo, one generation at a
> time, single local user. See [`CONTEXT.md`](CONTEXT.md) for scope and decisions.

## How it works

```
photo ─▶ background removal ─▶ TRELLIS image-to-3D ─▶ textured GLB ─▶ viewer
                                                          └▶ voxel remesh ─▶ printable STL
```

Three pieces:

| Directory  | What it is |
| ---------- | ---------- |
| `spike/`   | The ML pipeline: `rembg` background removal → TRELLIS.2 generation → mesh QA / print prep. The model environment is vendored under `spike/vendor/trellis-mac/` (not committed — see setup). |
| `backend/` | FastAPI job API (port **8137**) that drives the pipeline as subprocesses. One generation at a time; polling-based status. |
| `frontend/`| React 19 + Vite + Tailwind + React Three Fiber UI. Talks to the backend through a `/api` dev proxy. |

## Prerequisites

- **Apple Silicon Mac**, macOS 26+ recommended (the Metal texture-baking fast
  path needs it; older macOS falls back to a slower CPU baker).
- [`uv`](https://docs.astral.sh/uv/) for Python, and **Node.js 20+** with `npm`.
- A **Hugging Face account** with approved access to the gated models the
  pipeline uses ([`facebook/dinov3-vitl16-pretrain-lvd1689m`](https://huggingface.co/facebook/dinov3-vitl16-pretrain-lvd1689m)
  and [`briaai/RMBG-2.0`](https://huggingface.co/briaai/RMBG-2.0)). Run
  `hf auth login` before setup.
- **~21 GB** free disk for model weights (cached in `~/.cache/huggingface`).

## Setup

Run these once, from the repo root.

**1. Build the model environment** (clones TRELLIS.2 + Metal backends, creates
its venv, installs deps, applies MPS patches):

```sh
cd spike/vendor/trellis-mac
./setup.sh
cd ../../..
```

This is the heavy step and is **not** committed to git — it must exist at
`spike/vendor/trellis-mac/.venv` before the backend can generate anything.

**2. Frontend dependencies:**

```sh
cd frontend && npm install && cd ..
```

The backend's Python deps are installed automatically by `uv` on first run.

## Running

Two terminals from the repo root:

```sh
# Terminal 1 — backend API on :8137
cd backend && uv run uvicorn app.main:app --port 8137
```

```sh
# Terminal 2 — frontend on :5173 (proxies /api to the backend)
cd frontend && npm run dev
```

Then open **http://localhost:5173**.

> **UI without the model?** `cd frontend && npm run dev:mock` runs the frontend
> against a simulated backend — the full flow works with a placeholder mesh, no
> model or GPU needed. Useful for UI work.

## Using it

1. Drop a photo (PNG/JPEG) on the upload area — one object, filling the frame, even lighting works best.
2. Click **Generate**. Progress runs through background removal → generation → texture baking (~1–4 min on an M-series Mac).
3. Orbit the result. Toggle **Textured / Geometry** to inspect the bare mesh.
4. **Download GLB** for viewing, or **Prepare for 3D printing** → **Download STL** for a watertight, print-ready solid (with a printability report).

## Testing

```sh
cd backend && uv run pytest        # API + job-manager tests (no model load)
cd frontend && npm test            # component/state tests
cd frontend && npm run typecheck && npm run lint && npm run build
```

## Notes

- **Fully local, single user.** State is in memory; each job's artifacts live in `backend/outputs/<id>/` (gitignored) — that folder is the history.
- **Printing meshes are geometry-only.** The STL path voxel-remeshes the model into one watertight solid and drops textures (an STL has no color); the GLB keeps them.
- Backend port is **8137** (chosen to avoid Gradio's 7860). Change it in `backend/app/config.py` and the frontend proxy in `frontend/vite.config.ts` together.
