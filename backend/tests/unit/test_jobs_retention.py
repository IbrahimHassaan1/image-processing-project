"""Unit tests for retention & private-data deletion (T014) — Constitution V, FR-024, SC-008."""

from __future__ import annotations

import os
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from backend.jobs.retention import RetentionPolicy, delete_upload, enforce, upload_dir


def _touch_dir_mtime(path: Path, when: datetime) -> None:
    path.mkdir(parents=True, exist_ok=True)
    ts = when.timestamp()
    os.utime(path, (ts, ts))


def test_policy_expiry_window() -> None:
    policy = RetentionPolicy(retention_days=30)
    created = datetime(2026, 1, 1, tzinfo=UTC)
    assert policy.expires_at(created) == created + timedelta(days=30)
    assert policy.is_expired(created, now=created + timedelta(days=31)) is True
    assert policy.is_expired(created, now=created + timedelta(days=1)) is False


def test_upload_dir_rejects_traversal() -> None:
    root = Path("/tmp/storage")
    ok = upload_dir(root, "abc123")
    assert ok.name == "abc123"
    with pytest.raises(ValueError):
        upload_dir(root, "../escape")


def test_delete_upload_removes_dir(tmp_path: Path) -> None:
    target = tmp_path / "up1"
    (target).mkdir()
    (target / "original.png").write_bytes(b"x")
    assert delete_upload(tmp_path, "up1") is True
    assert not target.exists()
    # Deleting a non-existent upload is a no-op reported as False.
    assert delete_upload(tmp_path, "up1") is False


def test_enforce_removes_only_expired(tmp_path: Path) -> None:
    now = datetime(2026, 6, 1, tzinfo=UTC)
    _touch_dir_mtime(tmp_path / "old", now - timedelta(days=40))
    _touch_dir_mtime(tmp_path / "fresh", now - timedelta(days=2))

    removed = enforce(tmp_path, now=now, policy=RetentionPolicy(retention_days=30))
    assert removed == ["old"]
    assert not (tmp_path / "old").exists()
    assert (tmp_path / "fresh").exists()


def test_enforce_missing_root_is_noop(tmp_path: Path) -> None:
    assert enforce(tmp_path / "does-not-exist") == []
