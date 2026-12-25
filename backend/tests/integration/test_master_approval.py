"""Master-approval gate — generate the 4K picture, review it, THEN cut.

Covers the two halves of the feature:

* the staged runner stops after STORE (stage G) into ``awaiting_approval`` when a job
  requests approval, leaving the cut (stage H) pending, and resumes at exactly that stage
  once the master is approved (Constitution III — the expensive stages never re-run); and
* the HTTP contract end to end: a job with ``require_approval`` reaches ``awaiting_approval``
  with a downloadable master, then ``/confirm`` applies the chosen tier/style/seed and cuts.
"""

from __future__ import annotations

import io
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from backend.api.app import Services, create_app
from backend.jobs.models import Job, JobSettings, JobStage, JobStatus
from backend.jobs.worker import JobStore, PipelineRunner, StageRegistry


def _registry(visited: list[JobStage]) -> StageRegistry:
    reg = StageRegistry()
    for stage in JobStage.ordered():
        reg.register(stage, lambda job_, ctx_, s=stage: visited.append(s))
    return reg


def test_runner_pauses_after_master_and_resumes_at_the_cut() -> None:
    store = JobStore()
    job = Job.new(JobSettings(upload_id="u1", require_approval=True))
    store.add(job)

    visited: list[JobStage] = []
    paused = PipelineRunner(store, _registry(visited)).run(job.id)

    assert paused.status is JobStatus.AWAITING_APPROVAL
    assert JobStage.STORE in paused.completed_stages
    assert JobStage.GEOMETRY not in paused.completed_stages
    assert JobStage.GEOMETRY not in visited  # the cut has NOT run yet

    # Approving resumes at exactly the first incomplete stage (the cut), reusing the master.
    paused.approve()
    visited2: list[JobStage] = []
    done = PipelineRunner(store, _registry(visited2)).run(job.id)
    assert done.status is JobStatus.DONE
    assert visited2 == [JobStage.GEOMETRY]


def test_runner_without_approval_runs_straight_through() -> None:
    store = JobStore()
    job = Job.new(JobSettings(upload_id="u1"))  # require_approval defaults to False
    store.add(job)
    visited: list[JobStage] = []
    done = PipelineRunner(store, _registry(visited)).run(job.id)
    assert done.status is JobStatus.DONE
    assert visited == JobStage.ordered()


# --------------------------------------------------------------------------
# HTTP contract
# --------------------------------------------------------------------------
def _photo_bytes(size: tuple[int, int] = (640, 360)) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", size, "steelblue").save(buf, format="JPEG", quality=90)
    return buf.getvalue()


@pytest.fixture()
def client(tmp_path: Path) -> TestClient:
    services = Services(storage_root=tmp_path / "uploads")
    with TestClient(create_app(services)) as test_client:
        yield test_client


def _wait_for(client: TestClient, job_id: str, targets: set[str], *, timeout: float = 15.0) -> dict:
    deadline = time.time() + timeout
    while time.time() < deadline:
        status = client.get(f"/v1/jobs/{job_id}").json()
        if status["status"] in targets:
            return status
        time.sleep(0.05)
    raise AssertionError(f"job {job_id} never reached {targets} within {timeout}s")


def test_preview_master_then_confirm_cuts_it(client: TestClient) -> None:
    upload_id = client.post(
        "/v1/uploads", files={"file": ("photo.jpg", _photo_bytes(), "image/jpeg")}
    ).json()["upload_id"]

    job_id = client.post(
        "/v1/jobs", json={"upload_id": upload_id, "tier": 500, "require_approval": True}
    ).json()["job_id"]

    # Stops at the approval gate with a full-resolution master, but no puzzle yet.
    paused = _wait_for(client, job_id, {"awaiting_approval", "failed"})
    assert paused["status"] == "awaiting_approval", paused
    assert client.get(f"/v1/jobs/{job_id}/master").status_code == 200
    assert client.get(f"/v1/jobs/{job_id}/puzzle").status_code == 501  # not cut yet

    # Confirming applies the chosen cut settings and runs only the geometry stage.
    confirmed = client.post(
        f"/v1/jobs/{job_id}/confirm", json={"tier": 1000, "cut_style": "double-knob", "seed": 4}
    )
    assert confirmed.status_code == 202
    assert confirmed.json()["reused_master"] is True

    done = _wait_for(client, job_id, {"done", "failed"})
    assert done["status"] == "done", done

    payload = client.get(f"/v1/jobs/{job_id}/puzzle").json()
    assert payload["style"] == "double-knob"
    assert 980 <= payload["piece_count"] <= 1020  # ~1000 tier


def test_confirm_requires_the_awaiting_state(client: TestClient) -> None:
    upload_id = client.post(
        "/v1/uploads", files={"file": ("photo.jpg", _photo_bytes(), "image/jpeg")}
    ).json()["upload_id"]
    job_id = client.post("/v1/jobs", json={"upload_id": upload_id, "tier": 500}).json()["job_id"]
    # A normal (non-approval) job is never awaiting, so confirm is a conflict.
    _wait_for(client, job_id, {"done", "failed"})
    assert client.post(f"/v1/jobs/{job_id}/confirm", json={}).status_code == 409


def test_create_job_rejects_unknown_cut_style(client: TestClient) -> None:
    upload_id = client.post(
        "/v1/uploads", files={"file": ("photo.jpg", _photo_bytes(), "image/jpeg")}
    ).json()["upload_id"]
    resp = client.post(
        "/v1/jobs", json={"upload_id": upload_id, "tier": 500, "cut_style": "zigzag"}
    )
    assert resp.status_code == 422
    assert resp.json()["detail"]["code"] == "bad_style"
