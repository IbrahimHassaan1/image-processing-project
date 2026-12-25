"""Crop-to-fill fit engine (T018) — FR-007.

Crops the source to *exactly* fill the master frame aspect ratio (centre crop by
default), so the later upscale produces a frame with no letterboxing. The crop box is
returned alongside the cropped image because it is part of the result cache key
(``hash(image, crop, mode)``) — Constitution III.
"""

from __future__ import annotations

from dataclasses import dataclass

from PIL import Image

from backend.config import MASTER_LANDSCAPE, MASTER_PORTRAIT


@dataclass(frozen=True)
class CropBox:
    left: int
    top: int
    right: int
    bottom: int

    def as_dict(self) -> dict[str, int]:
        return {"left": self.left, "top": self.top, "right": self.right, "bottom": self.bottom}

    @property
    def width(self) -> int:
        return self.right - self.left

    @property
    def height(self) -> int:
        return self.bottom - self.top


def target_frame(width: int, height: int) -> tuple[int, int]:
    """Landscape 4K for landscape inputs, portrait 4K otherwise (Assumption A2)."""
    return MASTER_LANDSCAPE if width >= height else MASTER_PORTRAIT


def crop_box_for_fill(img: Image.Image, frame: tuple[int, int]) -> CropBox:
    """Centered crop box covering ``frame`` aspect at the source's resolution."""
    frame_ratio = frame[0] / frame[1]
    iw, ih = img.size
    img_ratio = iw / ih
    if img_ratio > frame_ratio:
        # Source wider than frame -> crop the width, keep full height.
        new_w = ih * frame_ratio
        left = (iw - new_w) / 2.0
        return CropBox(int(round(left)), 0, int(round(left + new_w)), ih)
    # Source taller/narrower -> crop the height, keep full width.
    new_h = iw / frame_ratio
    top = (ih - new_h) / 2.0
    return CropBox(0, int(round(top)), iw, int(round(top + new_h)))


def crop_to_fill(
    img: Image.Image, frame: tuple[int, int] | None = None
) -> tuple[Image.Image, CropBox]:
    """Return (cropped image at frame ratio, crop box). No scaling — upscale happens later."""
    frame = frame or target_frame(*img.size)
    box = crop_box_for_fill(img, frame)
    return img.crop((box.left, box.top, box.right, box.bottom)), box
