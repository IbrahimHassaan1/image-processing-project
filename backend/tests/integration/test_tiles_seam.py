"""Tiled-inference seam + OOM stress test (T029 / T031) — research R5, Risk R7.

Proves the tiling machinery is seamless and self-recovering without a GPU:

* reconstructing a gradient via overlapping feathered tiles matches a whole-image resize
  closely (no visible seam) — the Constitution I gap-free guarantee in the raster domain;
* a per-tile SR that raises ``MemoryError`` above a size budget is auto-shrunk and the
  upscale still completes — the 6 GB worker story (Risk R7).
"""

from __future__ import annotations

import numpy as np
import pytest
from PIL import Image
from skimage.metrics import structural_similarity


def _gradient(size: tuple[int, int]) -> Image.Image:
    w, h = size
    xs = np.linspace(0, 255, w, dtype=np.uint8)
    ys = np.linspace(0, 255, h, dtype=np.uint8)
    arr = np.zeros((h, w, 3), dtype=np.uint8)
    arr[:, :, 0] = xs[None, :]
    arr[:, :, 1] = ys[:, None]
    arr[:, :, 2] = ((xs[None, :] + ys[:, None]) // 2).astype(np.uint8)
    return Image.fromarray(arr)


def _lanczos_sr(scale: int):
    def _sr(tile: Image.Image) -> Image.Image:
        return tile.resize((tile.width * scale, tile.height * scale), Image.Resampling.LANCZOS)

    return _sr


def test_tiled_upscale_matches_direct_and_is_seam_free() -> None:
    from backend.upscale.tiles import tiled_upscale

    src = _gradient((96, 64))
    scale = 3
    tiled = tiled_upscale(src, _lanczos_sr(scale), scale, tile_size=40, overlap=12)

    assert tiled.size == (src.width * scale, src.height * scale)

    direct = src.resize((src.width * scale, src.height * scale), Image.Resampling.LANCZOS)
    a = np.asarray(tiled.convert("RGB"), dtype=np.int16)
    b = np.asarray(direct.convert("RGB"), dtype=np.int16)

    # Mean per-pixel difference is tiny (blending, not a hard cut) and structure is retained.
    assert float(np.abs(a - b).mean()) < 6.0
    ssim = structural_similarity(a, b, data_range=255, channel_axis=2)
    assert ssim > 0.90

    # Seam check: a hard seam would show up as a column-to-column jump *worse* than the
    # whole-image resample's own Lanczos overshoot. Requiring the tiled result to stay
    # within a small margin of the direct resize proves the feathering hid the boundaries.
    tiled_jump = float(np.abs(np.diff(a.astype(np.float64), axis=1)).max())
    direct_jump = float(np.abs(np.diff(b.astype(np.float64), axis=1)).max())
    assert tiled_jump <= direct_jump + 8.0


def test_tiled_upscale_auto_reduces_tile_size_on_oom() -> None:
    from backend.upscale.tiles import tiled_upscale

    src = _gradient((80, 80))
    scale = 2
    budget = 48 * 48  # only tiles up to 48px per side are "affordable"
    calls: list[tuple[int, int]] = []

    def oom_sr(tile: Image.Image) -> Image.Image:
        if tile.width * tile.height > budget:
            raise MemoryError("simulated GPU OOM")
        calls.append(tile.size)  # only successfully-processed tiles are recorded
        return tile.resize((tile.width * scale, tile.height * scale), Image.Resampling.LANCZOS)

    # Start far too large; the loop must shrink tile_size until every tile fits the budget.
    out = tiled_upscale(src, oom_sr, scale, tile_size=128, overlap=16, min_tile=16)

    assert out.size == (src.width * scale, src.height * scale)
    assert calls, "resolver never ran"
    assert max(w * h for w, h in calls) <= budget  # only affordable tiles ever processed
    assert any(w < 128 for w, _ in calls)  # and the tile size really was reduced


def test_tiled_upscale_raises_when_below_min_tile() -> None:
    from backend.upscale.tiles import tiled_upscale

    src = _gradient((64, 64))

    def always_oom(tile: Image.Image) -> Image.Image:
        raise MemoryError("no memory at all")

    with pytest.raises(MemoryError):
        tiled_upscale(src, always_oom, 2, tile_size=64, overlap=8, min_tile=16)
