import select
import subprocess
import time
from collections import deque

from . import config
from .manager import Job, JobManager
from .models import JobStatus

# Background removal in the trellis venv (has rembg). Mirrors the spike's
# preprocess step: resize-validate, then cut out the subject.
_REMBG_SNIPPET = """
import sys
from rembg import remove, new_session
from PIL import Image
src, dst = sys.argv[1], sys.argv[2]
img = Image.open(src)
img.thumbnail((2048, 2048))
remove(img, session=new_session()).save(dst)
"""


def _file_url(job: Job, name: str) -> str:
    """Path the frontend requests (through its /api proxy) for a job artifact."""
    return f"/files/{job.id}/{name}"


def run_trellis_job(job: Job, mgr: JobManager) -> None:
    """Full pipeline for one job: rembg → generate.py → GLB alpha fix.

    Runs generate.py as a child process (the exact path the spike proved), so a
    GPU-watchdog crash or a cancel kills only this job, never the server.
    """
    cutout = job.out_dir / "cutout.png"
    glb = job.out_dir / "model.glb"

    # --- preprocessing -----------------------------------------------------
    mgr.update(job, status=JobStatus.preprocessing, progress=0.05)
    rembg = subprocess.run(
        [str(config.TRELLIS_PY), "-c", _REMBG_SNIPPET, str(job.input_path), str(cutout)],
        capture_output=True,
        text=True,
    )
    if job.cancel_requested:
        mgr.update(job, status=JobStatus.cancelled)
        return
    if rembg.returncode != 0 or not cutout.exists():
        mgr.update(
            job,
            status=JobStatus.failed,
            error=f"Background removal failed: {rembg.stderr.strip()[-300:]}",
        )
        return
    mgr.update(job, progress=0.12, cutout_url=_file_url(job, "cutout.png"))

    # --- generating + baking ----------------------------------------------
    mgr.update(job, status=JobStatus.generating, progress=0.15)
    proc = subprocess.Popen(
        [
            str(config.TRELLIS_PY),
            str(config.TRELLIS_GEN),
            str(cutout),
            "--output",
            str(job.out_dir / "model"),
        ],
        cwd=str(config.TRELLIS_DIR),
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        bufsize=1,
    )
    assert proc.stdout is not None
    tail: deque[str] = deque(maxlen=15)
    started = time.monotonic()

    while True:
        if job.cancel_requested:
            proc.terminate()
            try:
                proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                proc.kill()
            mgr.update(job, status=JobStatus.cancelled)
            return

        ready, _, _ = select.select([proc.stdout], [], [], 0.5)
        if ready:
            line = proc.stdout.readline()
            if line:
                tail.append(line.rstrip())
                if "Baking" in line:
                    mgr.update(job, status=JobStatus.baking, progress=0.85)
            elif proc.poll() is not None:
                break

        elapsed = time.monotonic() - started
        if job.status is JobStatus.generating:
            mgr.update(job, progress=min(0.8, 0.15 + 0.65 * elapsed / config.GEN_ESTIMATE_S))
        elif job.status is JobStatus.baking:
            mgr.update(job, progress=min(0.92, job.progress + 0.005))

    code = proc.wait()
    if code != 0 or not glb.exists():
        detail = "\n".join(tail)[-400:]
        message = (
            "Generation hit the macOS GPU watchdog — try again with the lid open "
            "and external displays disconnected."
            if code == 2
            else f"Generation failed (exit {code}). {detail}"
        )
        mgr.update(job, status=JobStatus.failed, error=message)
        return

    # --- post-process: force GLB opaque (TRELLIS exports alphaMode BLEND) ---
    mgr.update(job, progress=0.95)
    subprocess.run(
        [str(config.TRELLIS_PY), str(config.DRIVERS_DIR / "fix_glb_alpha.py"), str(glb)],
        capture_output=True,
        text=True,
    )

    mgr.update(job, status=JobStatus.done, progress=1.0, glb_url=_file_url(job, "model.glb"))
