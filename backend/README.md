# backend

FastAPI job API that turns an uploaded photo into a textured GLB by driving the
TRELLIS pipeline in `../spike` (see the repo `CONTEXT.md`).

## Run

```sh
uv run uvicorn app.main:app --port 8137
```

The frontend dev server proxies `/api` here. Requires the trellis venv at
`../spike/vendor/trellis-mac/.venv` (built by that project's `setup.sh`).

## API

Single worker, one generation at a time. All generation state is in memory —
job outputs land in `outputs/<id>/` and are the only persistence.

| Method | Path | Purpose |
| --- | --- | --- |
| `POST` | `/generations` | Upload a PNG/JPEG (`photo` field). Returns `{id}`; `409` if a job is already running. |
| `GET` | `/generations/{id}` | Poll status: `queued`/`preprocessing`/`generating`/`baking`/`done`/`failed`/`cancelled`, plus `progress` and artifact URLs. |
| `DELETE` | `/generations/{id}` | Request cancellation (kills the generation subprocess). |
| `GET` | `/files/{id}/…` | Job artifacts: `cutout.png`, `model.glb`. |

## Test

```sh
uv run pytest
```

Tests inject a fake runner, so they never load the model.
