"""Content-classifier tests (T035) — research R3.

The classifier is heuristic, so the tests assert behaviour at the extremes that the modes
depend on: photographic (dense, high-entropy) input must read as ``photo`` -> ``balanced``,
while a flat, axis-aligned graphic must NOT read as a photo and must map to a lighter mode.
"""

from __future__ import annotations

import numpy as np
from PIL import Image

from backend.ingest.classify import (
    ILLUSTRATION,
    PHOTO,
    SCREENSHOT,
    Classification,
    classify,
    suggested_mode,
)


def test_random_noise_reads_as_photo() -> None:
    rng = np.random.default_rng(7)
    arr = rng.integers(0, 256, size=(120, 120, 3), dtype=np.uint8)
    result = classify(Image.fromarray(arr))
    assert result.content_type == PHOTO
    assert result.suggested_mode == "balanced"


def test_flat_graphic_is_not_photo() -> None:
    # Two-tone horizontal bands: huge flat ratio, purely axis-aligned edges.
    arr = np.full((120, 120, 3), 255, dtype=np.uint8)
    arr[::12, :] = 0
    result = classify(Image.fromarray(arr))
    assert result.content_type in {SCREENSHOT, ILLUSTRATION}
    assert result.suggested_mode in {"fast", "illustration"}


def test_mode_mapping_is_stable() -> None:
    assert suggested_mode(PHOTO) == "balanced"
    assert suggested_mode(ILLUSTRATION) == "illustration"
    assert suggested_mode(SCREENSHOT) == "fast"
    assert suggested_mode("unknown") == "balanced"  # sensible default


def test_result_is_dataclass_with_features() -> None:
    result = classify(Image.new("RGB", (50, 50), "black"))
    assert isinstance(result, Classification)
    assert isinstance(result.unique_colors, int)
    assert 0.0 <= result.flat_ratio <= 1.0
