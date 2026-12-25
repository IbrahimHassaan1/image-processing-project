"""Privacy retention & deletion (T014) — Constitution V, FR-024, SC-008.

Uploads are private-by-default and every derivative (original, master, tiles, exports)
must be removed once the retention window elapses. Deletion is confined to the storage
root so a bad id can never escape the sandbox (path-traversal guard).
"""

from __future__ import annotations

import shutil
from datetime import UTC, datetime, timedelta
from pathlib import Path

from backend.config import settings


class RetentionPolicy:
    def __init__(self, retention_days: int | None = None) -> None:
        self.retention_days = (
            settings.retention.retention_days if retention_days is None else retention_days
        )
        self.private_by_default = settings.retention.private_by_default

    def expires_at(self, created_at: datetime) -> datetime:
        return created_at + timedelta(days=self.retention_days)

    def is_expired(self, created_at: datetime, *, now: datetime | None = None) -> bool:
        now = now or datetime.now(UTC)
        return now >= self.expires_at(created_at)


def upload_dir(root: Path | str, upload_id: str) -> Path:
    """Return the sandboxed directory for an upload, rejecting ids that escape root."""
    root = Path(root).resolve()
    candidate = (root / upload_id).resolve()
    if candidate != root and root not in candidate.parents:
        raise ValueError(f"unsafe upload id would escape storage root: {upload_id!r}")
    return candidate


def delete_upload(root: Path | str, upload_id: str) -> bool:
    """Delete an upload and all derivatives. Returns True if something was removed."""
    target = upload_dir(root, upload_id)
    if target.exists() and target.is_dir():
        shutil.rmtree(target)
        return True
    return False


def enforce(
    root: Path | str, *, now: datetime | None = None, policy: RetentionPolicy | None = None
) -> list[str]:
    """Delete every expired upload dir; return the ids removed.

    A directory is expired when its modification time is older than the retention window.
    Real deployments stamp ``created_at`` in metadata; mtime is the MVP proxy.
    """
    policy = policy or RetentionPolicy()
    now = now or datetime.now(UTC)
    cutoff = now - timedelta(days=policy.retention_days)
    root = Path(root)
    removed: list[str] = []
    if not root.exists():
        return removed
    for entry in root.iterdir():
        if not entry.is_dir():
            continue
        mtime = datetime.fromtimestamp(entry.stat().st_mtime, tz=UTC)
        if mtime <= cutoff and delete_upload(root, entry.name):
            removed.append(entry.name)
    return removed
