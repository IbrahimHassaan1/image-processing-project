"""US2 golden-path integration test — any quality input becomes a master (SC-002/SC-004).

Provides a deliberately tiny 200 px image and asserts the Constitution II guarantees hold
through the real HTTP contract with no AI engine available:

* the job still COMPLETES on the classical fallback and is truthfully labelled ``lanczos``;
* the user is warned (tiny input + heavy upscaling);
* the master is still an exact 4K frame.
"""

from __future__ import annotations

import io
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from backend.api.app import Services, create_app
from backend.config import MASTER_LANDSCAPE


def _tiny_jpeg(size: tuple[int, int] = (200, 200)) -> bytes:
    rng_img = Image.new("RGB", size, "gray")
    buf = io.BytesIO()
    rng_img.save(buf, format="JPEG", quality=60)
    return buf.getvalue()


@pytest.fixture()
def client(tmp_path: Path) -> TestClient:
    services = Services(storage_root=tmp_path / "uploads")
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


def test_tiny_image_completes_via_labelled_fallback(client: TestClient) -> None:
    upload = client.post("/v1/uploads", files={"file": ("tiny.jpg", _tiny_jpeg(), "image/jpeg")})
    assert upload.status_code == 201
    upload_id = upload.json()["upload_id"]

    created = client.post("/v1/jobs", json={"upload_id": upload_id, "tier": 500, "mode": "best"})
    job_id = created.json()["job_id"]

    result = _wait_done(client, job_id)
    assert result["status"] == "done", result

    # Warned about the tiny source and/or the heavy enlargement (FR-005 / R4).
    assert result["warnings"], "expected a quality warning for a 200px input"

    master = client.get(f"/v1/jobs/{job_id}/master")
    assert master.status_code == 200
    with Image.open(io.BytesIO(master.content)) as img:
        assert img.size == MASTER_LANDSCAPE

    # The puzzle still cuts, and produced_by honestly reports the classical fallback.
    puzzle = client.get(f"/v1/jobs/{job_id}/puzzle").json()
    assert puzzle["master"]["produced_by"] == "lanczos"
    assert 490 <= puzzle["piece_count"] <= 510
