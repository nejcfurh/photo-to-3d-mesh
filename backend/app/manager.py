import threading
import uuid
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

from .models import TERMINAL_STATUSES, JobDto, JobStatus


class BusyError(Exception):
    """A generation is already running — the single worker is occupied."""


@dataclass
class Job:
    id: str
    input_path: Path
    out_dir: Path
    status: JobStatus = JobStatus.queued
    progress: float = 0.0
    cutout_url: str | None = None
    glb_url: str | None = None
    error: str | None = None
    _cancel: threading.Event = field(default_factory=threading.Event)

    @property
    def terminal(self) -> bool:
        return self.status in TERMINAL_STATUSES

    @property
    def cancel_requested(self) -> bool:
        return self._cancel.is_set()

    def to_dto(self) -> JobDto:
        return JobDto(
            id=self.id,
            status=self.status,
            progress=round(self.progress, 3),
            cutout_url=self.cutout_url,
            glb_url=self.glb_url,
            error=self.error,
        )


# A runner performs the actual generation for one job. It reports progress by
# mutating the job through `update` and honors `job.cancel_requested`.
Runner = Callable[[Job, "JobManager"], None]


class JobManager:
    """Single-worker job store: one generation at a time, one process per job."""

    def __init__(self, runner: Runner, output_dir: Path):
        self._runner = runner
        self._output_dir = output_dir
        self._jobs: dict[str, Job] = {}
        self._active_id: str | None = None
        self._lock = threading.Lock()

    def create(self, photo_bytes: bytes, filename: str) -> str:
        with self._lock:
            active = self._active_id and self._jobs[self._active_id]
            if active and not active.terminal:
                raise BusyError()

            job_id = uuid.uuid4().hex
            out_dir = self._output_dir / job_id
            out_dir.mkdir(parents=True, exist_ok=True)
            suffix = Path(filename).suffix or ".png"
            input_path = out_dir / f"input{suffix}"
            input_path.write_bytes(photo_bytes)

            job = Job(id=job_id, input_path=input_path, out_dir=out_dir)
            self._jobs[job_id] = job
            self._active_id = job_id

        threading.Thread(target=self._run, args=(job,), daemon=True).start()
        return job_id

    def get(self, job_id: str) -> Job | None:
        return self._jobs.get(job_id)

    def cancel(self, job_id: str) -> None:
        job = self._jobs.get(job_id)
        if job and not job.terminal:
            job._cancel.set()

    def update(
        self,
        job: Job,
        *,
        status: JobStatus | None = None,
        progress: float | None = None,
        cutout_url: str | None = None,
        glb_url: str | None = None,
        error: str | None = None,
    ) -> None:
        with self._lock:
            if status is not None:
                job.status = status
            if progress is not None:
                # never let the ramp run backwards
                job.progress = max(job.progress, progress)
            if cutout_url is not None:
                job.cutout_url = cutout_url
            if glb_url is not None:
                job.glb_url = glb_url
            if error is not None:
                job.error = error

    def _run(self, job: Job) -> None:
        try:
            self._runner(job, self)
        except Exception as exc:  # a runner bug must not wedge the worker slot
            self.update(job, status=JobStatus.failed, error=str(exc))
        finally:
            if not job.terminal:
                # runner returned without a terminal status — treat as cancelled
                # if that was requested, otherwise a failure we can't describe.
                if job.cancel_requested:
                    self.update(job, status=JobStatus.cancelled)
                else:
                    self.update(
                        job, status=JobStatus.failed, error="Generation ended unexpectedly"
                    )
            with self._lock:
                if self._active_id == job.id:
                    self._active_id = None
