import threading
import time

from fastapi.testclient import TestClient

from app.main import create_app
from app.manager import Job, JobManager
from app.models import JobStatus

PNG = ("photo.png", b"\x89PNG\r\n\x1a\n fake", "image/png")


def wait_for(client: TestClient, job_id: str, status: str, timeout: float = 2.0) -> dict:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        body = client.get(f"/generations/{job_id}").json()
        if body["status"] == status:
            return body
        time.sleep(0.02)
    raise AssertionError(f"job {job_id} never reached {status}: {body}")


def make_client(runner, tmp_path) -> TestClient:
    return TestClient(create_app(runner=runner, output_dir=tmp_path))


def instant_success(job: Job, mgr: JobManager) -> None:
    (job.out_dir / "cutout.png").write_bytes(b"cut")
    (job.out_dir / "model.glb").write_bytes(b"glb")
    mgr.update(job, status=JobStatus.preprocessing, progress=0.1, cutout_url=f"/files/{job.id}/cutout.png")
    mgr.update(job, status=JobStatus.generating, progress=0.5)
    mgr.update(job, status=JobStatus.done, progress=1.0, glb_url=f"/files/{job.id}/model.glb")


def test_create_returns_id_and_progresses_to_done(tmp_path):
    client = make_client(instant_success, tmp_path)
    res = client.post("/generations", files={"photo": PNG})
    assert res.status_code == 201
    job_id = res.json()["id"]

    body = wait_for(client, job_id, "done")
    assert body["progress"] == 1.0
    assert body["glb_url"] == f"/files/{job_id}/model.glb"
    assert body["cutout_url"] == f"/files/{job_id}/cutout.png"


def test_rejects_non_image(tmp_path):
    client = make_client(instant_success, tmp_path)
    res = client.post("/generations", files={"photo": ("notes.txt", b"hi", "text/plain")})
    assert res.status_code == 415


def test_second_job_while_active_is_busy(tmp_path):
    gate = threading.Event()

    def blocking(job: Job, mgr: JobManager) -> None:
        mgr.update(job, status=JobStatus.generating, progress=0.3)
        gate.wait(timeout=2)
        mgr.update(job, status=JobStatus.done, progress=1.0)

    client = make_client(blocking, tmp_path)
    first = client.post("/generations", files={"photo": PNG})
    assert first.status_code == 201
    wait_for(client, first.json()["id"], "generating")

    second = client.post("/generations", files={"photo": PNG})
    assert second.status_code == 409

    gate.set()
    wait_for(client, first.json()["id"], "done")
    # slot freed → a new job is accepted
    assert client.post("/generations", files={"photo": PNG}).status_code == 201


def test_cancel_moves_job_to_cancelled(tmp_path):
    def cancellable(job: Job, mgr: JobManager) -> None:
        mgr.update(job, status=JobStatus.generating, progress=0.3)
        for _ in range(100):
            if job.cancel_requested:
                mgr.update(job, status=JobStatus.cancelled)
                return
            time.sleep(0.01)

    client = make_client(cancellable, tmp_path)
    job_id = client.post("/generations", files={"photo": PNG}).json()["id"]
    wait_for(client, job_id, "generating")

    assert client.delete(f"/generations/{job_id}").status_code == 202
    wait_for(client, job_id, "cancelled")


def test_runner_crash_surfaces_as_failed(tmp_path):
    def crashing(job: Job, mgr: JobManager) -> None:
        raise RuntimeError("boom")

    client = make_client(crashing, tmp_path)
    job_id = client.post("/generations", files={"photo": PNG}).json()["id"]
    body = wait_for(client, job_id, "failed")
    assert "boom" in body["error"]


def test_unknown_job_is_404(tmp_path):
    client = make_client(instant_success, tmp_path)
    assert client.get("/generations/nope").status_code == 404
    assert client.delete("/generations/nope").status_code == 404


def test_runner_returning_without_terminal_status_fails_safe(tmp_path):
    def forgetful(job: Job, mgr: JobManager) -> None:
        mgr.update(job, status=JobStatus.generating, progress=0.4)

    client = make_client(forgetful, tmp_path)
    job_id = client.post("/generations", files={"photo": PNG}).json()["id"]
    body = wait_for(client, job_id, "failed")
    assert body["error"]
