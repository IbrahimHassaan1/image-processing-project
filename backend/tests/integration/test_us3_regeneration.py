"""US3 regeneration integration test (T041/SC-003) — FR-016, Constitution III.

Drives the real HTTP contract: generate a puzzle, then switch tier/style/seed through
``/regenerate`` and prove the guarantees that make regeneration cheap and safe:

* the SAME cached master is reused (``master_ref`` unchanged, upscale stage is never
  re-entered — completed stages A..G survive);
* the new puzzle honours the requested tier (+/-2%) and cut style;
* re-applying identical settings yields a byte-identical payload (determinism);
* input validation (bad tier, bad style, unknown job) keeps its contract codes.
"""

from __future__ import annotations

import io
import json
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from backend.api.app import Services, create_app
from backend.jobs.models import JobStage, JobStatus


def _jpeg(size: tuple[int, int] = (400, 300)) -> bytes:
    img = Image.new("RGB", size, "peru")
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=70)
    return buf.getvalue()


@pytest.fixture()
def services(tmp_path: Path) -> Services:
    return Services(storage_root=tmp_path / "uploads")


@pytest.fixture()
def client(services: Services) -> TestClient:
    with TestClient(create_app(services)) as test_client:
        yield test_client


def _wait_done(client: TestClient, job_id: str, *, timeout: float = 30.0) -> dict:
    deadline = time.time() + timeout
    while time.time() < deadline:
        status = client.get(f"/v1/jobs/{job_id}").json()
        if status["status"] in ("done", "failed"):
            return status
        time.sleep(0.05)
    raise AssertionError(f"job {job_id} did not finish within {timeout}s")


def _new_done_job(client: TestClient, tier: int = 500) -> str:
    upload_id = client.post(
        "/v1/uploads", files={"file": ("pic.jpg", _jpeg(), "image/jpeg")}
    ).json()["upload_id"]
    job_id = client.post("/v1/jobs", json={"upload_id": upload_id, "tier": tier}).json()["job_id"]
    result = _wait_done(client, job_id)
    assert result["status"] == "done", result
    return job_id


def test_regenerate_switches_tier_reusing_master(client: TestClient) -> None:
    job_id = _new_done_job(client, tier=500)
    before = client.get(f"/v1/jobs/{job_id}/puzzle").json()

    ok = client.post(f"/v1/jobs/{job_id}/regenerate", json={"tier": 1000})
    assert ok.status_code == 202
    assert ok.json()["reused_master"] is True
    assert _wait_done(client, job_id)["status"] == "done"

    after = client.get(f"/v1/jobs/{job_id}/puzzle").json()
    assert after["tier"] == 1000
    assert abs(after["piece_count"] - 1000) / 1000 <= after["tolerance"]
    # Same master frame from the cached master — never re-upscaled (see stage test below).
    assert after["master"] == before["master"]


def test_regenerate_keeps_upscale_stage_completed(client: TestClient, services: Services) -> None:
    """Stage-level proof: after regeneration only H was re-run; A..G stayed done."""
    job_id = _new_done_job(client, tier=1000)
    client.post(f"/v1/jobs/{job_id}/regenerate", json={"tier": 500, "seed": 9})
    assert _wait_done(client, job_id)["status"] == "done"

    job = services.store.get(job_id)
    assert JobStage.UPSCALE in job.completed_stages  # never dropped, never re-run
    assert job.completed_stages.count(JobStage.UPSCALE) == 1
    assert job.status is JobStatus.DONE


def test_regenerate_is_deterministic_for_same_settings(client: TestClient) -> None:
    job_id = _new_done_job(client, tier=500)
    first = json.dumps(client.get(f"/v1/jobs/{job_id}/puzzle").json(), sort_keys=True)

    # Nudge to another setting, then back to the original -> byte-identical geometry.
    client.post(f"/v1/jobs/{job_id}/regenerate", json={"seed": 77})
    _wait_done(client, job_id)
    client.post(f"/v1/jobs/{job_id}/regenerate", json={"seed": 0})
    _wait_done(client, job_id)
    back = json.dumps(client.get(f"/v1/jobs/{job_id}/puzzle").json(), sort_keys=True)
    assert back == first


def test_regenerate_applies_straight_grid_style(client: TestClient) -> None:
    job_id = _new_done_job(client, tier=500)
    client.post(f"/v1/jobs/{job_id}/regenerate", json={"cut_style": "straight-grid"})
    assert _wait_done(client, job_id)["status"] == "done"
    puzzle = client.get(f"/v1/jobs/{job_id}/puzzle").json()
    assert puzzle["style"] == "straight-grid"
    assert all(edge["curve"] is None for edge in puzzle["edges"])


def test_regenerate_validation_codes(client: TestClient) -> None:
    job_id = _new_done_job(client, tier=500)
    bad_tier = client.post(f"/v1/jobs/{job_id}/regenerate", json={"tier": 123})
    assert bad_tier.status_code == 422
    assert bad_tier.json()["detail"]["code"] == "bad_tier"
    bad_style = client.post(f"/v1/jobs/{job_id}/regenerate", json={"cut_style": "zigzag"})
    assert bad_style.status_code == 422
    assert bad_style.json()["detail"]["code"] == "bad_style"
    unknown = client.post("/v1/jobs/nope/regenerate", json={"tier": 1000})
    assert unknown.status_code == 404


def test_done_job_stage_bookkeeping_round_trip() -> None:
    """Unit-level check of the requeue primitive the endpoint relies on (FR-016)."""
    from backend.jobs.models import Job, JobSettings

    job = Job.new(JobSettings(upload_id="u1"))
    job.transition(JobStatus.RUNNING)
    for stage in JobStage.ordered():
        job.complete_stage(stage)
    job.finish()
    assert job.status is JobStatus.DONE

    job.requeue_from(JobStage.GEOMETRY)
    assert job.status is JobStatus.QUEUED
    assert job.completed_stages == [s for s in JobStage.ordered() if s is not JobStage.GEOMETRY]
    assert job.next_incomplete_stage() is JobStage.GEOMETRY
