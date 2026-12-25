"""US1 golden-path integration test (T015) — SC-001 / SC-003.

Drives the full async pipeline through the HTTP contract: a landscape photo becomes an
exact 4K master and a ~500-piece, gap-free puzzle payload. This exercises the Phase 2
worker running the Phase 3 stage handlers end to end.
"""

from __future__ import annotations

import io
import time
from collections import Counter
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from backend.api.app import Services, create_app
from backend.config import MASTER_LANDSCAPE


def _photo_bytes(size: tuple[int, int] = (640, 360)) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", size, "steelblue").save(buf, format="JPEG", quality=90)
    return buf.getvalue()


@pytest.fixture()
def client(tmp_path: Path) -> TestClient:
    services = Services(storage_root=tmp_path / "uploads")
    with TestClient(create_app(services)) as test_client:
        yield test_client


def _wait_done(client: TestClient, job_id: str, *, timeout: float = 15.0) -> dict:
    deadline = time.time() + timeout
    while time.time() < deadline:
        status = client.get(f"/v1/jobs/{job_id}").json()
        if status["status"] in ("done", "failed"):
            return status
        time.sleep(0.05)
    raise AssertionError(f"job {job_id} did not finish within {timeout}s")


def test_upload_to_playable_puzzle(client: TestClient) -> None:
    upload = client.post(
        "/v1/uploads",
        files={"file": ("photo.jpg", _photo_bytes(), "image/jpeg")},
    )
    assert upload.status_code == 201
    upload_id = upload.json()["upload_id"]

    created = client.post(
        "/v1/jobs", json={"upload_id": upload_id, "tier": 500, "mode": "balanced"}
    )
    assert created.status_code == 202
    job_id = created.json()["job_id"]

    result = _wait_done(client, job_id)
    assert result["status"] == "done", result
    assert result["progress"] == 1.0

    # ---- Master is an exact 4K landscape frame ----
    master = client.get(f"/v1/jobs/{job_id}/master")
    assert master.status_code == 200
    with Image.open(io.BytesIO(master.content)) as img:
        assert img.size == MASTER_LANDSCAPE

    # ---- Puzzle geometry is a valid, gap-free ~500-piece grid ----
    puzzle = client.get(f"/v1/jobs/{job_id}/puzzle")
    assert puzzle.status_code == 200
    payload = puzzle.json()

    assert payload["master"] == {
        "width": MASTER_LANDSCAPE[0],
        "height": MASTER_LANDSCAPE[1],
        "produced_by": payload["master"]["produced_by"],
    }
    assert 490 <= payload["piece_count"] <= 510  # within +/-2% of tier 500
    grid = payload["grid"]
    assert grid["rows"] * grid["cols"] == payload["piece_count"]

    pieces = payload["pieces"]
    assert len(pieces) == payload["piece_count"]

    # Exactly four corner pieces (FR-014).
    assert sum(1 for p in pieces if p["is_corner"]) == 4

    # Every interior edge is referenced by exactly two pieces, one of them mirrored.
    rows, cols = grid["rows"], grid["cols"]
    expected_edges = (rows - 1) * cols + (cols - 1) * rows
    assert len(payload["edges"]) == expected_edges

    refs = Counter(edge["edge_id"] for p in pieces for edge in p["edges"])
    assert len(refs) == expected_edges
    assert all(count == 2 for count in refs.values())

    # Border pieces have the correct flat outer edges.
    for p in pieces:
        r, c = p["grid"]["row"], p["grid"]["col"]
        assert p["border"]["top"] == (r == 0)
        assert p["border"]["bottom"] == (r == rows - 1)
        assert p["border"]["left"] == (c == 0)
        assert p["border"]["right"] == (c == cols - 1)

    # Atlas regions stay inside the master.
    for p in pieces:
        a = p["atlas_region"]
        assert 0.0 <= a["u0"] < a["u1"] <= 1.0
        assert 0.0 <= a["v0"] < a["v1"] <= 1.0
