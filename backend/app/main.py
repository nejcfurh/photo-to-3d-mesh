from pathlib import Path

from fastapi import FastAPI, HTTPException, UploadFile
from fastapi.staticfiles import StaticFiles

from . import config
from .manager import BusyError, JobManager, Runner
from .models import CreateResponse, JobDto
from .pipeline import run_trellis_job

ACCEPTED_TYPES = {"image/png", "image/jpeg"}


def create_app(runner: Runner | None = None, output_dir: Path | None = None) -> FastAPI:
    out_dir = output_dir or config.OUTPUT_DIR
    out_dir.mkdir(parents=True, exist_ok=True)
    manager = JobManager(runner or run_trellis_job, out_dir)

    app = FastAPI(title="photo → 3D mesh")
    app.state.manager = manager

    @app.post("/generations", response_model=CreateResponse, status_code=201)
    async def create_generation(photo: UploadFile) -> CreateResponse:
        if photo.content_type not in ACCEPTED_TYPES:
            raise HTTPException(415, "Upload a PNG or JPEG photo.")
        data = await photo.read()
        try:
            job_id = manager.create(data, photo.filename or "photo.png")
        except BusyError:
            raise HTTPException(409, "A generation is already running.")
        return CreateResponse(id=job_id)

    @app.get("/generations/{job_id}", response_model=JobDto)
    async def get_generation(job_id: str) -> JobDto:
        job = manager.get(job_id)
        if job is None:
            raise HTTPException(404, "No such generation.")
        return job.to_dto()

    @app.delete("/generations/{job_id}", status_code=202)
    async def cancel_generation(job_id: str) -> dict[str, str]:
        if manager.get(job_id) is None:
            raise HTTPException(404, "No such generation.")
        manager.cancel(job_id)
        return {"status": "cancelling"}

    # Job artifacts (cutout.png, model.glb). Frontend reaches these via /api/files.
    app.mount("/files", StaticFiles(directory=out_dir), name="files")

    return app


app = create_app()
