"""Result cache keyed by hash(image, crop, mode) (T012) — Constitution III.

Because the master is cached independently of the tier, switching tier/seed or
re-exporting is served instantly and the upscale is never repeated (FR-016). Keys are
stable canonical hashes so identical inputs map to the same entry (determinism).
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Callable, Mapping
from pathlib import Path


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def cache_key(
    *,
    image_digest: str,
    crop: Mapping[str, object],
    mode: str,
) -> str:
    """Build a deterministic key from (image, crop, mode).

    ``image_digest`` should be the SHA-256 of the source image bytes. The crop dict is
    canonicalised (sorted keys, compact separators) so ordering never changes the key.
    ``tier``/``seed``/``cut_style`` are intentionally EXCLUDED — they must not invalidate
    the expensive upscale result (that is the whole point of tier reuse).
    """
    payload = json.dumps(
        {"image": image_digest, "crop": dict(crop), "mode": mode},
        sort_keys=True,
        separators=(",", ":"),
        default=str,
    )
    return _sha256(payload.encode("utf-8"))


def digest_bytes(raw: bytes) -> str:
    """SHA-256 hex digest of raw image bytes (for use as ``image_digest``)."""
    return _sha256(raw)


class CacheStore:
    """Abstract key -> artifact store."""

    def get(self, key: str) -> Path | None:
        raise NotImplementedError

    def put(self, key: str, producer: Callable[[], Path]) -> Path:
        raise NotImplementedError


class InMemoryCache(CacheStore):
    """Process-local cache for tests and single-worker MVP runs."""

    def __init__(self) -> None:
        self._entries: dict[str, Path] = {}

    def get(self, key: str) -> Path | None:
        return self._entries.get(key)

    def put(self, key: str, producer: Callable[[], Path]) -> Path:
        if key not in self._entries:
            self._entries[key] = producer()
        return self._entries[key]


class FileCache(CacheStore):
    """Disk cache under ``root``; the artifact for a key is ``root/<key><suffix>``.

    ``suffix`` ties the stored file extension to the artifact type (e.g. ``".png"``).
    """

    def __init__(self, root: Path | str, *, suffix: str = ".bin") -> None:
        self.root = Path(root)
        self.suffix = suffix
        self.root.mkdir(parents=True, exist_ok=True)

    def _path(self, key: str) -> Path:
        return self.root / f"{key}{self.suffix}"

    def get(self, key: str) -> Path | None:
        path = self._path(key)
        return path if path.exists() else None

    def put(self, key: str, producer: Callable[[], Path]) -> Path:
        dest = self._path(key)
        if dest.exists():
            return dest
        produced = producer()
        if produced.resolve() != dest.resolve():
            dest.write_bytes(Path(produced).read_bytes())
        return dest
