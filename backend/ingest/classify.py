"""Content classifier (T035) — research R3, feeds the ANALYSE stage's starting mode.

A fast, model-free guess of the image class so the pipeline can *default* to a sensible
enhancement mode before the user overrides it:

* ``photo``        -> ``balanced`` (Real-ESRGAN x4plus, general real-world degradation);
* ``illustration`` -> ``illustration`` (anime/waifu2x — flat colour, hard edges);
* ``screenshot``   -> ``fast`` (UI/graphics: sharp text, huge flat areas, no SR needed).

Signals: unique-colour count on a thumbnail (palette size), the fraction of "flat" pixels
(a pixel identical to its neighbours), and how axis-aligned the gradients are (screens and
graphics are dominated by long horizontal/vertical edges; photos are not). Heuristics are
deterministic and cheap — a learned classifier is intentionally out of scope here.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from PIL import Image

PHOTO = "photo"
ILLUSTRATION = "illustration"
SCREENSHOT = "screenshot"

# content_type -> default enhancement mode (R3 map).
_MODE_FOR_TYPE = {PHOTO: "balanced", ILLUSTRATION: "illustration", SCREENSHOT: "fast"}

_THUMB = 96  # analysis thumbnail edge length


@dataclass(frozen=True)
class Classification:
    content_type: str
    suggested_mode: str
    unique_colors: int
    flat_ratio: float


def suggested_mode(content_type: str) -> str:
    return _MODE_FOR_TYPE.get(content_type, _MODE_FOR_TYPE[PHOTO])


def _features(img: Image.Image) -> tuple[int, float, float]:
    thumb = np.asarray(img.convert("RGB").resize((_THUMB, _THUMB), Image.Resampling.BILINEAR))
    # Palette size: unique colours in the thumbnail.
    packed = (thumb[:, :, 0].astype(np.uint32) << 16) | (thumb[:, :, 1] << 8) | thumb[:, :, 2]
    unique_colors = int(np.unique(packed).size)

    # Flat ratio: pixels equal to their right/down neighbour.
    same_right = np.all(thumb[:, :-1] == thumb[:, 1:], axis=2)
    same_down = np.all(thumb[:-1, :] == thumb[1:, :], axis=2)
    flat_ratio = float((same_right.mean() + same_down.mean()) / 2.0)

    # Axis-alignment: share of strong gradients that are near-purely horizontal or vertical.
    g = thumb.astype(np.float64).mean(axis=2)
    gx = np.abs(np.diff(g, axis=1))
    gy = np.abs(np.diff(g, axis=0))
    h = min(gx.shape[0], gy.shape[0])
    w = min(gx.shape[1], gy.shape[1])
    gx, gy = gx[:h, :w], gy[:h, :w]
    magnitude = gx + gy
    strong = magnitude > 20
    if strong.sum() == 0:
        axis_ratio = 1.0  # essentially flat graphic
    else:
        one_axis = ((gx > 20) & (gy <= 20)) | ((gy > 20) & (gx <= 20))
        axis_ratio = float(one_axis.sum() / strong.sum())

    return unique_colors, flat_ratio, axis_ratio


def classify(img: Image.Image) -> Classification:
    """Return the detected content type and its default starting mode."""
    unique_colors, flat_ratio, axis_ratio = _features(img)

    if unique_colors <= 24 and flat_ratio >= 0.35:
        content = SCREENSHOT if axis_ratio >= 0.55 else ILLUSTRATION
    elif unique_colors <= 64 and flat_ratio >= 0.6 and axis_ratio >= 0.5:
        content = ILLUSTRATION
    else:
        content = PHOTO

    return Classification(
        content_type=content,
        suggested_mode=suggested_mode(content),
        unique_colors=unique_colors,
        flat_ratio=round(flat_ratio, 4),
    )
