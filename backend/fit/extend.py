"""Smart extend / outpainting (T061) — FR-007 'extend', research R10.

Keeps every source pixel and grows the CANVAS to the master frame aspect, painting the
new border so it continues the image instead of letterboxing it. Two engines:

* LaMa / Stable-Diffusion outpainting when their weights are installed — the probe is
  honest (weights are not pip dependencies, R3);
* the guaranteed local path: cv2 inpainting (NS) over an edge-replicated margin, which
  produces image-like, low-continuity-error borders with no model at all.

``stage_fit`` routes ``fit_option="extend"`` here, so "extend" finally means extend —
previously it silently fell through to crop-fill.
"""

from __future__ import annotations

import os
from collections.abc import Callable
from pathlib import Path

import numpy as np
from PIL import Image

from backend.config import settings

OutpaintEngine = Callable[[Image.Image, tuple[int, int, int, int]], Image.Image]
DEFAULT_MODEL_ENV = "PUZZLE_LAMA_MODEL"


def outpaint_engine_available(model_path: str | None = None) -> bool:
    """True only when a LaMa/SD checkpoint is actually on disk (Constitution II)."""
    path = Path(
        model_path
        if model_path is not None
        else os.getenv(DEFAULT_MODEL_ENV, str(Path(settings.storage.models_dir) / "big-lama.pt"))
    )
    return path.is_file()


def _margins(canvas: tuple[int, int], img: tuple[int, int]) -> tuple[int, int, int, int]:
    iw, ih = img
    cw, ch = canvas
    left = (cw - iw) // 2
    top = (ch - ih) // 2
    return left, top, cw - iw - left, ch - ih - top


def _cv2_inpaint(arr: np.ndarray, mask: np.ndarray) -> np.ndarray:
    import cv2

    bgr = arr[:, :, ::-1].copy()  # RGB -> BGR for cv2
    return cv2.inpaint(bgr, mask, 3, cv2.INPAINT_NS)[:, :, ::-1].copy()


def _classic_extension(base: Image.Image, margin: tuple[int, int, int, int]) -> Image.Image:
    """Edge-replicate the border band, then inpaint it (guaranteed local path)."""
    left, top, right, bottom = margin
    arr = np.asarray(base.convert("RGB")).copy()
    h, w = arr.shape[:2]
    mask = np.zeros((h, w), dtype=np.uint8)

    if top:
        arr[:top] = arr[top : top + 1]
        mask[:top] = 255
    if bottom:
        arr[h - bottom :] = arr[h - bottom - 1 : h - bottom]
        mask[h - bottom :] = 255
    if left:
        arr[:, :left] = arr[:, left : left + 1]
        mask[:, :left] = 255
    if right:
        arr[:, w - right :] = arr[:, w - right - 1 : w - right]
        mask[:, w - right :] = 255

    if mask.any():
        arr = _cv2_inpaint(arr, mask)
    return Image.fromarray(arr)


def extend_to_frame(
    img: Image.Image,
    frame: tuple[int, int],
    *,
    engine: OutpaintEngine | None = None,
) -> Image.Image:
    """Return an image at ``frame``'s aspect containing the WHOLE source, borders painted.

    The canvas keeps the source resolution on its dominant axis (no scaling — the
    later upscale finishes the frame), so source pixels survive untouched in the centre.
    """
    ratio = frame[0] / frame[1]
    iw, ih = img.size
    if abs(iw / ih - ratio) < 1e-6:  # already the frame aspect: nothing to add
        return img.copy()
    if iw / ih > ratio:
        canvas = (iw, max(ih, round(iw / ratio)))
    else:
        canvas = (max(iw, round(ih * ratio)), ih)

    cw, ch = canvas
    base = Image.new("RGB", (cw, ch), (0, 0, 0))
    left, top, right, bottom = _margins(canvas, (iw, ih))
    base.paste(img.convert("RGB"), (left, top))

    if engine is not None:
        return engine(base, (left, top, right, bottom))
    return _classic_extension(base, (left, top, right, bottom))
