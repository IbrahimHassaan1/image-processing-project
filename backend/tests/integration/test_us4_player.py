"""US4 integration tests (T048 + T051 + Constitution IV) — FR-019, FR-011, PRD §9.4.

Drives the real HTTP contract for save/resume and the pipeline for the face pass:

* ``/v1/jobs/{id}/progress`` round-trips exact play state (positions, groups,
  rotation, solved flags, timer) — close/reopen restores precisely (SC-006);
* the DETAIL stage is a byte-exact passthrough at strength 0 and warns (never
  silently claims enhancement) when an engine is requested but unavailable;
* the 10,000-piece geometry build stays inside its 60 s budget (marked slow).
"""

from __future__ import annotations

import io
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from backend.api.app import Services, create_app
from backend.jobs import pipeline as pipeline_module
from backend.jobs.models import Job, JobSettings
from backend.jobs.pipeline import stage_detail
from backend.jobs.worker import JobContext
from backend.puzzle.slice import build_puzzle_payload
from backend.upscale import face as face_module

pytestmark = [pytest.mark.integration]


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


def _done_job(client: TestClient) -> str:
    upload_id = client.post(
        "/v1/uploads", files={"file": ("pic.jpg", _jpeg(), "image/jpeg")}
    ).json()["upload_id"]
    job_id = client.post("/v1/jobs", json={"upload_id": upload_id, "tier": 500}).json()["job_id"]
    deadline = time.time() + 30
    while time.time() < deadline:
        status = client.get(f"/v1/jobs/{job_id}").json()
        if status["status"] in ("done", "failed"):
            assert status["status"] == "done", status
            return job_id
        time.sleep(0.05)
    raise AssertionError("job did not finish")


# ---------------------------------------------------------------------------
# Save/resume over HTTP (FR-019 / SC-006)
# ---------------------------------------------------------------------------
class TestProgressApi:
    def test_empty_baseline_until_first_save(self, client: TestClient) -> None:
        job_id = _done_job(client)
        body = client.get(f"/v1/jobs/{job_id}/progress").json()
        assert body == {"job_id": job_id, "pieces": [], "elapsed": 0.0, "updated_at": None}

    def test_exact_round_trip_of_full_state(self, client: TestClient) -> None:
        job_id = _done_job(client)
        save = {
            "elapsed": 310.5,
            "pieces": [
                {
                    "piece_id": "p0",
                    "x": 12.5,
                    "y": -7.25,
                    "group_id": "g1",
                    "rotation": 2,
                    "solved": True,
                },
                {"piece_id": "p1", "x": 88.0, "y": 9.0, "group_id": "g1"},
                {"piece_id": "p2", "x": 0.0, "y": 0.0},
            ],
        }
        put = client.put(f"/v1/jobs/{job_id}/progress", json=save)
        assert put.status_code == 200
        assert put.json()["updated_at"] is not None

        restored = client.get(f"/v1/jobs/{job_id}/progress").json()
        assert restored["elapsed"] == 310.5
        by_id = {p["piece_id"]: p for p in restored["pieces"]}
        assert by_id["p0"] == {
            "piece_id": "p0",
            "x": 12.5,
            "y": -7.25,
            "group_id": "g1",
            "rotation": 2,
            "solved": True,
        }
        assert by_id["p1"]["solved"] is False and by_id["p1"]["group_id"] == "g1"
        assert by_id["p2"]["group_id"] is None

    def test_overwrite_then_delete_clears(self, client: TestClient) -> None:
        job_id = _done_job(client)
        client.put(f"/v1/jobs/{job_id}/progress", json={"elapsed": 5, "pieces": []})
        client.put(f"/v1/jobs/{job_id}/progress", json={"elapsed": 9, "pieces": []})
        assert client.get(f"/v1/jobs/{job_id}/progress").json()["elapsed"] == 9
        assert client.delete(f"/v1/jobs/{job_id}/progress").status_code == 204
        assert client.get(f"/v1/jobs/{job_id}/progress").json()["elapsed"] == 0.0

    def test_malformed_payload_rejected_422(self, client: TestClient) -> None:
        job_id = _done_job(client)
        bad = {"elapsed": 1, "pieces": [{"piece_id": "a", "x": 0}]}  # missing y
        res = client.put(f"/v1/jobs/{job_id}/progress", json=bad)
        assert res.status_code == 422
        assert res.json()["detail"]["code"] == "bad_progress"
        # The rejected save left nothing behind — a later resume still sees the baseline.
        assert client.get(f"/v1/jobs/{job_id}/progress").json()["pieces"] == []

    def test_unknown_job_404(self, client: TestClient) -> None:
        res = client.get("/v1/jobs/does-not-exist/progress")
        assert res.status_code == 404
        assert res.json()["detail"]["code"] == "not_found"


# ---------------------------------------------------------------------------
# DETAIL stage semantics (FR-011 / Constitution II)
# ---------------------------------------------------------------------------
def _job_with_master(strength: float) -> tuple[Job, JobContext]:
    job = Job.new(JobSettings(upload_id="u1", face_strength=strength))
    ctx = JobContext(extras={"working": {job.id: {}}})
    working = ctx.extras["working"][job.id]
    working["master"] = Image.new("RGB", (64, 48), (10, 20, 30))
    working["produced_by"] = "lanczos"
    return job, ctx


def _png(img: Image.Image) -> bytes:
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


class TestDetailStage:
    def test_strength_zero_is_byte_exact_passthrough(self) -> None:
        job, ctx = _job_with_master(0.0)
        before = _png(ctx.extras["working"][job.id]["master"])
        stage_detail(job, ctx)
        w = ctx.extras["working"][job.id]
        assert _png(w["master"]) == before
        assert w["produced_by"] == "lanczos"
        assert job.warnings == []

    def test_unavailable_engine_warns_and_keeps_master(self, monkeypatch) -> None:
        monkeypatch.setattr(face_module, "engine_available", lambda: False)
        job, ctx = _job_with_master(0.7)
        before = _png(ctx.extras["working"][job.id]["master"])
        stage_detail(job, ctx)
        w = ctx.extras["working"][job.id]
        assert _png(w["master"]) == before
        assert w["produced_by"] == "lanczos"  # never claims a pass that did not run
        assert any("Face enhancement" in msg for msg in job.warnings)

    def test_applied_pass_extends_label(self, monkeypatch) -> None:
        # Fake the pass itself (pipeline holds a direct reference) to check label bookkeeping.
        monkeypatch.setattr(
            pipeline_module,
            "enhance_faces",
            lambda master, strength, **kw: (Image.new("RGB", master.size, (1, 2, 3)), True),
        )
        job, ctx = _job_with_master(0.5)
        stage_detail(job, ctx)
        w = ctx.extras["working"][job.id]
        assert w["produced_by"] == "lanczos+face"
        assert job.warnings == []


# ---------------------------------------------------------------------------
# Constitution IV / PRD §9.4 budgets (marked slow; excluded from default CI runs)
# ---------------------------------------------------------------------------
@pytest.mark.slow
@pytest.mark.perf
def test_10k_geometry_build_within_budget() -> None:
    start = time.perf_counter()
    payload = build_puzzle_payload(
        "perf-10k", 3840, 2160, tier=10000, seed=7, style="classic", produced_by="lanczos"
    )
    elapsed = time.perf_counter() - start
    assert abs(payload["piece_count"] - 10000) / 10000 <= payload["tolerance"]
    assert elapsed <= 60.0, f"10k geometry took {elapsed:.1f}s — over the 60s budget"
    # Atlas regions are fractions of ONE master texture (R7): no per-piece textures.
    region = payload["pieces"][0]["atlas_region"]
    assert 0.0 <= region["u0"] < region["u1"] <= 1.0
