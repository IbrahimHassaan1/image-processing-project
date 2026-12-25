"""Tiled inference & seam control (T031) — research R5, FR-019, Risk R7.

Run any per-tile super-resolution function over an image larger than the GPU can hold:
split into overlapping tiles, upscale each tile with the supplied ``sr`` callable, then
recombine with a feathered (linear-ramp) weight map across the overlap so no seam is
visible (Constitution I/IV). On ``MemoryError`` the tile size is halved and the pass is
retried, so a single 6 GB worker can still finish any image.

The module is deliberately model-agnostic: ``sr(tile) -> tile`` can be a torch/AI engine
(passing ``fp16`` through) or, in tests/offline, a plain PIL resize — the tiling,
feathering and OOM-reduction logic is identical either way.
"""

from __future__ import annotations

from collections.abc import Callable

import numpy as np
from PIL import Image

from backend.config import settings

# A tile super-resolver: takes a source tile and returns it upscaled by ``scale``.
TileSR = Callable[[Image.Image], Image.Image]

_EPS = 1e-6


def _feather_weight(h: int, w: int, margins: tuple[int, int, int, int]) -> np.ndarray:
    """Separable linear ramp: 0 at a shared edge, 1 by the time the overlap is crossed.

    ``margins`` are (left, right, top, bottom) blend widths in *output* pixels; a margin
    of 0 means that side touches the image border and must stay fully weighted.
    """
    left, right, top, bottom = margins

    def axis(n: int, m0: int, m1: int) -> np.ndarray:
        ramp = np.ones(n, dtype=np.float32)
        if m0 > 0:
            k = min(m0, n)
            ramp[:k] *= np.linspace(0.0, 1.0, k, dtype=np.float32)
        if m1 > 0:
            k = min(m1, n)
            ramp[-k:] *= np.linspace(1.0, 0.0, k, dtype=np.float32)
        return ramp

    wr = axis(w, left, right)
    wc = axis(h, top, bottom)
    return (wc[:, None] * wr[None, :])[:, :, None]


def tiled_upscale(
    img: Image.Image,
    sr: TileSR,
    scale: int,
    *,
    tile_size: int | None = None,
    overlap: int | None = None,
    fp16: bool = False,
    min_tile: int = 64,
    max_reductions: int = 6,
) -> Image.Image:
    """Upscale ``img`` by integer ``scale`` using overlapping feathered tiles.

    ``fp16`` is forwarded to ``sr`` context by the caller's closure; it also lets a
    torch-based resolver halve its activations. Kept explicit so the OOM budget is
    auditable. Returns an image of size ``(W*scale, H*scale)``.
    """
    cfg = settings.upscale
    size = tile_size if tile_size is not None else cfg.tile_size
    ov = overlap if overlap is not None else cfg.tile_overlap

    last_error: MemoryError | None = None
    for _ in range(max_reductions + 1):
        try:
            return _run(img, sr, scale, size, ov, fp16)
        except MemoryError as exc:  # auto-shrink the tile and retry (Risk R7)
            last_error = exc
            if size <= min_tile:
                raise
            size = max(min_tile, size // 2)
    assert last_error is not None
    raise last_error


def _run(img: Image.Image, sr: TileSR, scale: int, size: int, ov: int, fp16: bool) -> Image.Image:
    src_w, src_h = img.size
    out_w, out_h = src_w * scale, src_h * scale
    accum = np.zeros((out_h, out_w, 3), dtype=np.float32)
    weights = np.zeros((out_h, out_w, 1), dtype=np.float32)

    stride = max(1, size - ov)
    margin_out = ov * scale

    rgb = img.convert("RGB")
    y0 = 0
    while y0 < src_h:
        x0 = 0
        y1 = min(src_h, y0 + size)
        while x0 < src_w:
            x1 = min(src_w, x0 + size)
            tile = rgb.crop((x0, y0, x1, y1))
            up = sr(tile)
            if up.size != (tile.width * scale, tile.height * scale):
                up = up.resize((tile.width * scale, tile.height * scale), Image.Resampling.LANCZOS)
            arr = np.asarray(up.convert("RGB"), dtype=np.float32)
            if fp16:  # quantise activations to cut peak memory on huge masters
                arr = arr.astype(np.float16).astype(np.float32)

            ox0, oy0 = x0 * scale, y0 * scale
            ox1, oy1 = ox0 + arr.shape[1], oy0 + arr.shape[0]
            margins = (
                margin_out if x0 > 0 else 0,
                margin_out if x1 < src_w else 0,
                margin_out if y0 > 0 else 0,
                margin_out if y1 < src_h else 0,
            )
            wmap = _feather_weight(arr.shape[0], arr.shape[1], margins)
            accum[oy0:oy1, ox0:ox1] += arr * wmap
            weights[oy0:oy1, ox0:ox1] += wmap

            if x1 >= src_w:
                break
            x0 += stride
        if y1 >= src_h:
            break
        y0 += stride

    blended = accum / np.maximum(weights, _EPS)
    return Image.fromarray(np.uint8(np.clip(blended, 0, 255)))
