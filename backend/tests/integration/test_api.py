"""Integration tests for the /v1 endpoint contract (T013) — contracts/api.md.

These exercise the stable HTTP surface wired to the foundational services. Features
delivered by later story phases (master, puzzle, export) must return 501 here.
"""

from __future__ import annotations

import io
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from backend.api.app import Services, create_app


def _png_upload_bytes(size: tuple[int, int] = (64, 48)) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", size, "green").save(buf, format="PNG")
    return buf.getvalue()


@pytest.fixture()
def client(tmp_path: Path) -> TestClient:
    services = Services(storage_root=tmp_path / "uploads")
    app = create_app(services)
    with TestClient(app) as test_client:
        yield test_client


def _upload(client: TestClient) -> str:
    resp = client.post(
        "/v1/uploads",
        files={"file": ("pic.png", _png_upload_bytes(), "image/png")},
    )
    assert resp.status_code == 201
    body = resp.json()
    assert body["format"] == "png"
    assert body["metadata_stripped"] is True
    return body["upload_id"]


def test_upload_returns_normalised_metadata(client: TestClient) -> None:
    upload_id = _upload(client)
    assert upload_id


def test_upload_rejects_non_image(client: TestClient) -> None:
    resp = client.post(
        "/v1/uploads",
        files={"file": ("bad.bin", b"not an image", "application/octet-stream")},
    )
    assert resp.status_code == 422
    assert resp.json()["detail"]["code"] == "undecodable"


def test_create_job_accepts_valid_upload(client: TestClient) -> None:
    upload_id = _upload(client)
    resp = client.post("/v1/jobs", json={"upload_id": upload_id, "tier": 500})
    assert resp.status_code == 202
    body = resp.json()
    assert body["status"] == "queued"
    status = client.get(f"/v1/jobs/{body['job_id']}")
    assert status.status_code == 200
    assert status.json()["job_id"] == body["job_id"]


def test_create_job_rejects_unknown_upload(client: TestClient) -> None:
    resp = client.post("/v1/jobs", json={"upload_id": "missing", "tier": 500})
    assert resp.status_code == 404


def test_create_job_rejects_bad_tier(client: TestClient) -> None:
    upload_id = _upload(client)
    resp = client.post("/v1/jobs", json={"upload_id": upload_id, "tier": 700})
    assert resp.status_code == 422
    assert resp.json()["detail"]["code"] == "bad_tier"


def test_status_for_unknown_job_is_404(client: TestClient) -> None:
    assert client.get("/v1/jobs/does-not-exist").status_code == 404


def test_export_contract_is_live(client: TestClient) -> None:
    # US5 replaced the 501 stub: routing + coded validation are live (full artifact
    # behaviour is covered by test_exports.py).
    res = client.post("/v1/jobs/does-not-exist/export", json={"kind": "master"})
    assert res.status_code == 404
    assert res.json()["detail"]["code"] == "not_found"


def test_regenerate_requeues_and_validates_tier(client: TestClient) -> None:
    upload_id = _upload(client)
    job_id = client.post("/v1/jobs", json={"upload_id": upload_id, "tier": 500}).json()["job_id"]
    ok = client.post(f"/v1/jobs/{job_id}/regenerate", json={"tier": 10000, "seed": 7})
    assert ok.status_code == 202
    # US3 semantics: a pending job reports its live status (settings applied in place);
    # a finished job is requeued. Either way the request is accepted and the master kept.
    assert ok.json()["status"] in ("queued", "running", "done")
    assert ok.json()["reused_master"] is True
    bad = client.post(f"/v1/jobs/{job_id}/regenerate", json={"tier": 123})
    assert bad.status_code == 422


def test_delete_upload_removes_it(client: TestClient) -> None:
    upload_id = _upload(client)
    assert client.delete(f"/v1/uploads/{upload_id}").status_code == 204
    # After deletion a new job on that upload can no longer be created.
    assert client.post("/v1/jobs", json={"upload_id": upload_id, "tier": 500}).status_code == 404
