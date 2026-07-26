from enum import Enum
from typing import Literal

from pydantic import BaseModel, Field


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


class PrintRequest(BaseModel):
    target_height_mm: float = Field(default=50.0, gt=0, le=1000)
    origin: Literal["bottom", "center"] = "bottom"


class PrintReport(BaseModel):
    status: Literal["healthy", "warning", "error"]
    triangles: int
    watertight: bool
    volume_mm3: float
    non_manifold_edges: int
    boundary_edges: int
    dimensions_mm: list[float]
    components_removed: int
    # Fidelity of the remesh against the generated mesh. Topology alone cannot
    # tell a good STL from a collapsed one — a degenerate wedge is watertight.
    surface_coverage: float
    surface_deviation_vox: float
    volume_ratio: float
    # Whether the baked metallic-roughness map was available to steer smoothing.
    material_guided: bool


class PrintResponse(BaseModel):
    stl_url: str
    report: PrintReport
