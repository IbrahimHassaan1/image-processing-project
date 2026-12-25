"""Unit tests for the result cache (T012) — Constitution III, FR-016."""

from __future__ import annotations

import hashlib
from pathlib import Path

from backend.jobs.cache import FileCache, InMemoryCache, cache_key, digest_bytes


def test_digest_bytes_matches_sha256() -> None:
    raw = b"puzzle-bytes"
    assert digest_bytes(raw) == hashlib.sha256(raw).hexdigest()


def test_cache_key_is_deterministic() -> None:
    k1 = cache_key(image_digest="abc", crop={"x": 0, "y": 1, "w": 2, "h": 3}, mode="balanced")
    k2 = cache_key(image_digest="abc", crop={"h": 3, "w": 2, "y": 1, "x": 0}, mode="balanced")
    # Crop key ORDER must not change the key (canonicalised / sorted).
    assert k1 == k2


def test_cache_key_changes_with_each_component() -> None:
    base = cache_key(image_digest="abc", crop={"x": 0}, mode="balanced")
    assert base != cache_key(image_digest="zzz", crop={"x": 0}, mode="balanced")
    assert base != cache_key(image_digest="abc", crop={"x": 9}, mode="balanced")
    assert base != cache_key(image_digest="abc", crop={"x": 0}, mode="fast")


def test_in_memory_cache_calls_producer_once() -> None:
    cache = InMemoryCache()
    calls = {"n": 0}

    def producer() -> Path:
        calls["n"] += 1
        return Path("/tmp/master.png")

    first = cache.put("k", producer)
    second = cache.put("k", producer)
    assert first == second == Path("/tmp/master.png")
    assert calls["n"] == 1  # expensive work is not repeated
    assert cache.get("k") == Path("/tmp/master.png")
    assert cache.get("missing") is None


def test_file_cache_persists_and_reuses(tmp_path: Path) -> None:
    cache = FileCache(tmp_path / "cache", suffix=".png")
    src = tmp_path / "produced.png"
    src.write_bytes(b"IMAGE")

    calls = {"n": 0}

    def producer() -> Path:
        calls["n"] += 1
        return src

    dest = cache.put("key1", producer)
    assert dest.exists()
    assert dest.read_bytes() == b"IMAGE"
    # Second put for the same key must not re-run the producer.
    cache.put("key1", producer)
    assert calls["n"] == 1
    assert cache.get("key1") == dest
    assert cache.get("nope") is None
