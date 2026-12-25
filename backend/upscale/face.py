"""Face enhancement pass (T051, US4) — FR-011, Constitution II.

Optional post-upscale refinement (GFPGAN / CodeFormer) with a user strength slider.
Two hard guarantees shape this module:

* **strength 0 ⇒ exact passthrough** — the base upscale comes back byte-unchanged and
  the ``produced_by`` label is preserved, so a default job never pays for or is
  altered by a face pass (FR-011 acceptance);
* **engine missing ⇒ unchanged + warning** — like the upscale fallback (Constitution II)
  the job still completes, truthfully labelled, and the UI is told the pass was skipped.

Region blending follows the StandardUpscale ``FaceEnhanceLayer`` approach: detected face
boxes are expanded, the enhanced full-frame is composited into those boxes with feathered
edges, and the ``strength`` slider controls the blend weight (1.0 = full enhancement).

``engine`` is injectable so the blending maths is unit-testable without GFPGAN weights;
the real engines are probed lazily and are absent in offline CI.
"""

from __future__ import annotations

from collections.abc import Callable
from importlib.util import find_spec

import numpy as np
from PIL import Image, ImageFilter

FACE_ENGINES = ("gfpgan", "codeformer")

# An engine maps (image, engine-name) -> an enhanced full-frame image.
FaceEngine = Callable[[Image.Image, str], Image.Image]

# Detection is itself pluggable: box finder over a full-frame image.
FaceDetector = Callable[[Image.Image], list[tuple[int, int, int, int]]]


def engine_available() -> bool:
    """Cheap, non-loading probe: are GFPGAN/CodeFormer packages importable?"""
    return any(find_spec(name) is not None for name in FACE_ENGINES)


def _default_detector(_img: Image.Image) -> list[tuple[int, int, int, int]]:
    """OpenCV YuNet/HAAR-style detector slot. Offline there is no detector model,
    so nothing is found and the pass is a documented no-op."""
    # No bundled frontal-face cascade ships with this project; the R9 RetinaFace/YuNet
    # model file arrives with the smart-crop work (T057). Until then: no boxes.
    return []


def _feathered_mask(shape: tuple[int, int], boxes, pad_ratio: float = 0.25) -> np.ndarray:
    """Union of padded face boxes, blurred into a soft 0..1 alpha mask.

    The feather radius adapts to the smaller box size (clamped to 6..24 px) so a
    small face still gets a solid interior core rather than an all-edge blur.
    """
    h, w = shape
    mask = np.zeros((h, w), dtype=np.float32)
    for x0, y0, x1, y1 in boxes:
        bw, bh = x1 - x0, y1 - y0
        ex0 = max(0, int(x0 - bw * pad_ratio))
        ey0 = max(0, int(y0 - bh * pad_ratio))
        ex1 = min(w, int(x1 + bw * pad_ratio))
        ey1 = min(h, int(y1 + bh * pad_ratio))
        mask[ey0:ey1, ex0:ex1] = 1.0
    if not mask.any():
        return mask
    shortest = min((y1 - y0) for _x0, y0, _x1, y1 in boxes)
    radius = int(np.clip(shortest * 0.3, 6, 24))
    im = Image.fromarray((mask * 255).astype(np.uint8), mode="L")
    im = im.filter(ImageFilter.GaussianBlur(radius=radius))
    return np.asarray(im, dtype=np.float32) / 255.0


def enhance_faces(
    master: Image.Image,
    strength: float,
    *,
    engine: FaceEngine | None = None,
    engine_name: str = FACE_ENGINES[0],
    detector: FaceDetector | None = None,
) -> tuple[Image.Image, bool]:
    """Return (image, applied) for the optional face pass.

    * ``applied=False`` + the input image when strength is 0, no engine is available
      (the caller warns and keeps its own ``produced_by`` label truthfully —
      Constitution II), or no faces are detected ("no faces" is a normal outcome).
    * ``applied=True`` when a feathered, strength-blended region of the enhanced
      frame replaced the base upscale inside detected face boxes; the caller then
      extends its label (e.g. ``"lanczos+gfpgan"``).
    """
    if not 0.0 <= strength <= 1.0:
        raise ValueError(f"strength must be in [0, 1], got {strength}")

    # FR-011 acceptance: strength 0 MUST return the base upscale unchanged.
    if strength == 0.0:
        return master, False

    if engine is None:
        engine = _resolve_engine()
    if engine is None:
        return master, False

    find = detector or _default_detector
    boxes = find(master)
    if not boxes:
        return master, False

    enhanced = engine(master, engine_name)
    if enhanced.size != master.size:
        enhanced = enhanced.resize(master.size, Image.Resampling.LANCZOS)

    alpha = _feathered_mask((master.height, master.width), boxes) * float(strength)
    base = np.asarray(master, dtype=np.float32)
    fore = np.asarray(enhanced.convert(master.mode), dtype=np.float32)
    if base.ndim == 2:
        out = base * (1.0 - alpha) + fore * alpha
    else:
        a = alpha[..., None]
        out = base * (1.0 - a) + fore * a
    result = Image.fromarray(np.clip(out, 0, 255).astype(np.uint8), mode=master.mode)
    return result, bool(alpha.max() > 0)


def _resolve_engine() -> FaceEngine | None:
    """Production engine selection: probe availability, then lazy-load, else skip."""
    if not engine_available():
        return None
    return _load_default_engine()  # pragma: no cover - only with GFPGAN/CodeFormer installed


def _load_default_engine() -> FaceEngine | None:
    """Lazily construct the real GFPGAN/CodeFormer engine, or None if it fails.

    Kept tiny and import-guarded: weights are downloaded on first use in production
    workers only, never in CI (Constitution II offline guarantee).
    """
    try:  # pragma: no cover - exercised only where the package is installed
        from gfpgan import GFPGANer  # optional dependency; absent in offline CI

        def _engine(img: Image.Image, _name: str) -> Image.Image:
            nerf = GFPGANer(model_root="checkpoints", upscale=1, face_enhance=True)
            _, _, bgr = nerf.enhance(np.asarray(img.convert("RGB"))[:, :, ::-1], outsize=None)
            return Image.fromarray(bgr[:, :, ::-1], mode="RGB")

        return _engine
    except Exception:
        return None
