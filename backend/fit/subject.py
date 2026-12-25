"""Subject detection feeding smart crop (T058) — research R9 (R3).

Same pluggable-engine discipline as the face detector: a Mask R-CNN/SAM/U²-Net engine
is injected when weights are present; offline a classical frequency-tuned saliency
fallback finds the dominant region, and the honest probe reports that no learned
engine ran. The subject box is fed through the face-crop window placer, which already
maximises "kept area" for any protected rectangle.
"""

from __future__ import annotations

import os
from collections.abc import Callable
from pathlib import Path

import numpy as np
from PIL import Image

from backend.config import settings
from backend.fit.crop import CropBox, target_frame
from backend.fit.facecrop import Face, smart_crop_box

SubjectEngine = Callable[[Image.Image], dict[str, float] | None]
DEFAULT_MODEL_ENV = "PUZZLE_U2NET_MODEL"

SubjectBox = dict[str, float]  # {"left", "top", "width", "height"} in source pixels


def subject_engine_available(model_path: str | None = None) -> bool:
    """True only when a learned subject engine's weights are actually present.

    R3 engines (U²-Net / SAM / Mask R-CNN) are not pip dependencies; without their
    weight files this reports False and callers use the classical fallback — the
    module never claims a learned pass that did not run (Constitution II).
    """
    path = Path(
        model_path
        if model_path is not None
        else os.getenv(DEFAULT_MODEL_ENV, str(Path(settings.storage.models_dir) / "u2net.onnx"))
    )
    return path.is_file()


def _classical_box(img: Image.Image) -> SubjectBox | None:
    """Frequency-tuned saliency without contrib builds: mean-vs-gaussian difference."""
    gray = np.asarray(img.convert("L"), dtype=np.float64) / 255.0
    import scipy.ndimage as ndi

    saliency = np.abs(ndi.gaussian_filter(gray, 1.0) - ndi.gaussian_filter(gray, 15.0))
    thr = saliency.max() * 0.5
    ys, xs = np.nonzero(saliency >= thr)
    if xs.size == 0:
        return None
    return {
        "left": float(xs.min()),
        "top": float(ys.min()),
        "width": float(xs.max() - xs.min() + 1),
        "height": float(ys.max() - ys.min() + 1),
    }


def detect_subject(img: Image.Image, *, engine: SubjectEngine | None = None) -> SubjectBox | None:
    """Dominant-subject box: injected engine first, classical saliency offline."""
    if engine is not None:
        return engine(img)
    return _classical_box(img)


def smart_crop_for_subject(
    img: Image.Image,
    frame: tuple[int, int] | None = None,
    *,
    detector: SubjectEngine | None = None,
) -> CropBox:
    """Crop window that keeps the subject in frame (same placer as the face crop)."""
    frame = frame or target_frame(img.width, img.height)
    box = detect_subject(img, engine=detector)
    if box is None:
        from backend.fit.crop import crop_box_for_fill

        return crop_box_for_fill(img, frame)
    region = Face(x=box["left"], y=box["top"], w=box["width"], h=box["height"])
    return smart_crop_box(img.width, img.height, [region], frame)
