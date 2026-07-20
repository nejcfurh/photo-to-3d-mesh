from pathlib import Path

from collections.abc import Callable

from fastapi import FastAPI, HTTPException, UploadFile
from fastapi.staticfiles import StaticFiles

from . import config
from .manager import BusyError, JobManager, Runner
from .models import (
    CreateResponse,
    JobDto,
    JobStatus,
    PrintReport,
    PrintRequest,
    PrintResponse,
)
from .pipeline import run_trellis_job
from .printing import prepare_print

ACCEPTED_TYPES = {"image/png", "image/jpeg"}

# A printer turns a job's GLB into a print-ready STL and returns its report.
Printer = Callable[..., dict]


def create_app(
    runner: Runner | None = None,
    printer: Printer | None = None,
    output_dir: Path | None = None,
) -> FastAPI:
    out_dir = output_dir or config.OUTPUT_DIR
    out_dir.mkdir(parents=True, exist_ok=True)
    manager = JobManager(runner or run_trellis_job, out_dir)
    make_stl = printer or prepare_print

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

    # Sync def → FastAPI runs it in a threadpool, so the ~30s mesh repair
    # subprocess doesn't block the event loop.
    @app.post("/generations/{job_id}/printable", response_model=PrintResponse)
    def make_printable(job_id: str, req: PrintRequest) -> PrintResponse:
        job = manager.get(job_id)
        if job is None:
            raise HTTPException(404, "No such generation.")
        glb = job.out_dir / "model.glb"
        if job.status is not JobStatus.done or not glb.exists():
            raise HTTPException(409, "Generation isn't finished yet.")
        stl = job.out_dir / "model.stl"
        try:
            report = make_stl(glb, stl, height_mm=req.target_height_mm, origin=req.origin)
        except RuntimeError as exc:
            raise HTTPException(500, str(exc))
        return PrintResponse(stl_url=f"/files/{job_id}/model.stl", report=PrintReport(**report))

    # Job artifacts (cutout.png, model.glb). Frontend reaches these via /api/files.
    app.mount("/files", StaticFiles(directory=out_dir), name="files")

    return app


app = create_app()
