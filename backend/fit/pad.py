"""Fit-with-padding engine (T018) — FR-007.

The alternative to cropping: keep the whole image and pad the master frame with either a
solid colour or a blurred, stretched copy of the image itself. The canvas is built at the
frame aspect ratio (resolution inherited from the source) so the later upscale finishes it
to the exact 4K frame.
"""

from __future__ import annotations

from PIL import Image, ImageFilter

from backend.fit.crop import target_frame

SOLID = "solid"
BLUR = "blur"


def _canvas_size(img_size: tuple[int, int], frame: tuple[int, int]) -> tuple[int, int]:
    ratio = frame[0] / frame[1]
    iw, ih = img_size
    if iw / ih < ratio:
        return iw, max(1, round(iw / ratio))
    return max(1, round(ih * ratio)), ih


def pad_to_frame(
    img: Image.Image,
    frame: tuple[int, int] | None = None,
    *,
    background: str = SOLID,
    color: int = 255,
    blur_radius: int = 40,
) -> Image.Image:
    """Return an RGB image at the frame aspect ratio with the source letterboxed in."""
    frame = frame or target_frame(*img.size)
    canvas_w, canvas_h = _canvas_size(img.size, frame)

    if background == BLUR:
        # Stretch the whole image to the canvas and blur it as a soft backdrop.
        cover = img.resize((canvas_w, canvas_h), Image.Resampling.LANCZOS)
        canvas = cover.filter(ImageFilter.GaussianBlur(blur_radius)).convert("RGB")
    elif background == SOLID:
        canvas = Image.new("RGB", (canvas_w, canvas_h), (color, color, color))
    else:  # pragma: no cover - defensive
        raise ValueError(f"unknown padding background: {background!r}")

    # Scale the source to fit (contain) and center it.
    fitted = img.copy()
    fitted.thumbnail((canvas_w, canvas_h), Image.Resampling.LANCZOS)
    offset = ((canvas_w - fitted.width) // 2, (canvas_h - fitted.height) // 2)
    canvas.paste(fitted, offset)
    return canvas
