from enum import Enum

from pydantic import BaseModel


class JobStatus(str, Enum):
    queued = "queued"
    preprocessing = "preprocessing"
    generating = "generating"
    baking = "baking"
    done = "done"
    failed = "failed"
    cancelled = "cancelled"


TERMINAL_STATUSES = frozenset(
    {JobStatus.done, JobStatus.failed, JobStatus.cancelled}
)


class JobDto(BaseModel):
    id: str
    status: JobStatus
    progress: float
    cutout_url: str | None = None
    glb_url: str | None = None
    error: str | None = None


class CreateResponse(BaseModel):
    id: str
