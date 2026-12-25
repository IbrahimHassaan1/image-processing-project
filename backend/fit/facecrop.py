"""Face-aware smart crop (T057) — research R9 (R2), FR-007.

YuNet/RetinaFace detections feed a crop-window suggestion that keeps faces inside the
master frame (PRD acceptance: >= 95% of the test-set faces survive the crop). Like the
US4 face pass the detector is **pluggable and honest**: without model weights the
probe reports unavailable, detection returns no faces, and the suggestion degrades to
the existing centre crop — never a silent failure, never a claimed pass that ran.

Model weights are not pip dependencies (research R3): ``PUZZLE_YUNET_MODEL`` points at
``face_detection_yunet_2023mar.onnx`` when it has been placed under ``models/``.
"""

from __future__ import annotations

import os
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
from PIL import Image

from backend.config import MASTER_LANDSCAPE, settings
from backend.fit.crop import CropBox, crop_box_for_fill

#: Detections below this confidence are ignored (YuNet default guidance is 0.6).
MIN_FACE_SCORE = 0.6
DEFAULT_MODEL_ENV = "PUZZLE_YUNET_MODEL"

FaceEngine = Callable[[Image.Image], list[tuple[float, float, float, float, float]]]


@dataclass(frozen=True)
class Face:
    """Detected face rectangle in source pixels."""

    x: float
    y: float
    w: float
    h: float
    score: float = 1.0

    @property
    def area(self) -> float:
        return max(0.0, self.w) * max(0.0, self.h)

    def inside(self, box: CropBox) -> bool:
        return box.left <= self.x and box.top <= self.y and box.right >= self.x + self.w and (
            box.bottom >= self.y + self.h
        )


@dataclass
class CropSuggestion:
    """What the suggester decided — kept testable and API-visible without a detector."""

    box: CropBox
    faces: list[Face] = field(default_factory=list)
    face_count: int = 0
    kept_faces: int = 0
    used_detector: bool = False


def default_model_path() -> str:
    return os.getenv(DEFAULT_MODEL_ENV, str(Path(settings.storage.models_dir) / "face_detection_yunet_2023mar.onnx"))


def detector_available(model_path: str | None = None) -> bool:
    """True only when OpenCV exposes YuNet AND the weight file exists (Constitution II)."""
    path = Path(model_path if model_path is not None else default_model_path())
    if not path.is_file():
        return False
    try:
        import cv2

        return hasattr(cv2, "FaceDetectorYN")
    except ImportError:  # pragma: no cover - cv2 is a pinned dependency
        return False


def _yunet_engine(model_path: str, min_score: float) -> FaceEngine:
    import cv2

    # cv2's bundled stubs overload ``create`` to ``None``, so mypy rejects every
    # well-typed call; the runtime signature below matches the real FaceDetectorYN.
    detector = cv2.FaceDetectorYN.create(  # type: ignore[call-overload]
        model_path, "", [0, 0], float(min_score), 0.3, 0.2
    )

    def _detect(img: Image.Image) -> list[tuple[float, float, float, float, float]]:
        arr = np.asarray(img.convert("RGB"))[:, :, ::-1]  # RGB -> BGR
        h, w = arr.shape[:2]
        detector.setInputSize((w, h))
        _found, faces = detector.detect(arr)
        if faces is None:
            return []
        # cv2 rows: x, y, w, h, five landmarks..., score
        return [(float(f[0]), float(f[1]), float(f[2]), float(f[3]), float(f[-1])) for f in faces]

    return _detect


def detect_faces(
    img: Image.Image,
    *,
    engine: FaceEngine | None = None,
    min_score: float = MIN_FACE_SCORE,
) -> list[Face]:
    """Detect faces with an injected engine, or the local YuNet engine when available.

    Offline (no weights, no engine) this returns ``[]`` — an honest zero, not an error.
    """
    if engine is None:
        if not detector_available():
            return []
        engine = _yunet_engine(default_model_path(), min_score)

    faces: list[Face] = []
    for x, y, w, h, score in engine(img):
        if score >= min_score and w > 0 and h > 0:
            faces.append(Face(x=x, y=y, w=w, h=h, score=score))
    return faces


def kept_face_area(box: CropBox, faces: Sequence[Face]) -> float:
    """Total face area (px^2) that falls inside ``box`` — the 95% acceptance metric."""
    total = 0.0
    for f in faces:
        iw = max(0.0, min(box.right, f.x + f.w) - max(box.left, f.x))
        ih = max(0.0, min(box.bottom, f.y + f.h) - max(box.top, f.y))
        total += iw * ih
    return total


def smart_crop_box(
    width: int, height: int, faces: Sequence[Face], frame: tuple[int, int] | None = None
) -> CropBox:
    """Best fixed-size crop window for ``frame``'s aspect that keeps the most face area.

    The window size is forced by the aspect rule (exactly one dimension is fully used,
    same as the centre crop); placement maximises kept face area, tie-broken by
    nearness to the centre crop so faceless behaviour is byte-identical to T018.
    """
    frame = frame or MASTER_LANDSCAPE
    base = crop_box_for_fill(Image.new("RGB", (width, height)), frame)
    if not faces:
        return base

    win_w, win_h = base.width, base.height
    xs = _candidate_positions([f.x for f in faces], [f.x + f.w for f in faces], width, win_w, base.left)
    ys = _candidate_positions([f.y for f in faces], [f.y + f.h for f in faces], height, win_h, base.top)

    best, best_key = base, (-1.0, -1.0)
    for left in xs:
        for top in ys:
            cand = CropBox(left, top, left + win_w, top + win_h)
            kept = kept_face_area(cand, faces)
            # Tie-break: distance to the centre crop, smaller is better -> negate.
            centre_bonus = -abs(cand.left - base.left) - abs(cand.top - base.top)
            key = (kept, centre_bonus)
            if key > best_key:
                best, best_key = cand, key
    return best


def _candidate_positions(
    starts: list[float], ends: list[float], extent: int, win: int, fallback: int
) -> list[int]:
    """Face-anchored window starts clamped into [0, extent - win], plus the centre."""
    lo, hi = 0, max(0, extent - win)
    raw = [s for s, _e in zip(starts, ends, strict=True)]
    raw += [e - win for _s, e in zip(starts, ends, strict=True)]
    raw += [((s + e) / 2.0) - win / 2.0 for s, e in zip(starts, ends, strict=True)]
    cand = {int(round(min(max(v, lo), hi))) for v in raw}
    cand.add(int(round(min(max(fallback, lo), hi))))
    return sorted(cand)


def suggest_crop(
    img: Image.Image,
    frame: tuple[int, int] | None = None,
    *,
    engine: FaceEngine | None = None,
) -> CropSuggestion:
    """Full suggestion flow: detect -> place window -> report what it keeps."""
    frame = frame or target_for(img)
    faces = detect_faces(img, engine=engine)
    box = smart_crop_box(img.width, img.height, faces, frame)
    kept = sum(1 for f in faces if f.inside(box))
    return CropSuggestion(
        box=box,
        faces=list(faces),
        face_count=len(faces),
        kept_faces=kept,
        used_detector=engine is not None or detector_available(),
    )


def target_for(img: Image.Image) -> tuple[int, int]:
    from backend.fit.crop import target_frame

    return target_frame(img.width, img.height)
