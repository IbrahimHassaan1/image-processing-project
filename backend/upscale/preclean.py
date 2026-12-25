"""Optional pre-clean pass (T034) — FR-010, pipeline stage D (CLEAN).

When the analyser (T017) flags real sensor noise or JPEG blockiness, run a light classical
restoration *before* upscaling so the SR model is not asked to amplify artifacts:

* deblocking — a bilateral filter that smooths the 8-px block grid while keeping edges;
* denoising — ``cv2.fastNlMeansDenoisingColored`` scaled to the measured noise *sigma*.

Both are CPU/OpenCV (no model), preserve the image size exactly, and are skipped entirely
when the report shows a clean source, so the golden path is untouched.

The strength is driven by the analyser's robust ``noise_sigma`` (median-based, so sharp
detail is not mistaken for grain) rather than the old mean-based ``noise`` score, and the
``cv2`` ``h`` parameter is scaled from it into the 6..30 range that actually removes grain
instead of the previous over-conservative ceiling of 12.
"""

from __future__ import annotations

import math

import numpy as np
from PIL import Image

# Converting the legacy mean|Laplacian| 'noise' score to a sigma (gain*sqrt(2/pi)).
_LAP_MEAN_TO_SIGMA = math.sqrt(20.0) * math.sqrt(2.0 / math.pi)

# A robust grain sigma (0..255) at/above which a denoise pass is worth running.
# ~1.7 maps to the old noise>=6 trigger on the legacy score, so behaviour is unchanged
# for sources that only carry the mean score, but genuinely noisy images now correct.
NOISE_SIGMA_TRIGGER = 1.7
BLOCK_TRIGGER = 6.0

# fastNlMeans 'h' bounds. h scales with the estimated noise sigma; the ceiling is high
# enough to actually clear heavy grain (h≈30) while the floor avoids invisible passes.
_MIN_DENOISE_H = 6.0
_MAX_DENOISE_H = 30.0
_SIGMA_TO_H = 3.0


def _noise_sigma(report: object) -> float:
    """Read the robust sigma from the report, deriving it from the legacy mean score if
    the analyser did not supply ``noise_sigma`` (keeps older callers working)."""
    sigma = getattr(report, "noise_sigma", None)
    if sigma is not None and float(sigma) > 0.0:
        return float(sigma)
    noise = float(getattr(report, "noise", 0.0) or 0.0)
    return noise / _LAP_MEAN_TO_SIGMA


def should_preclean(report: object) -> bool:
    """True when the quality report shows real noise or blockiness worth correcting."""
    return _noise_sigma(report) >= NOISE_SIGMA_TRIGGER or _blockiness(report) >= BLOCK_TRIGGER


def _blockiness(report: object) -> float:
    return float(getattr(report, "blockiness", 0.0) or 0.0)


def deblock(img: Image.Image) -> Image.Image:
    """Soften JPEG 8-px blocking with an edge-preserving bilateral filter."""
    import cv2

    arr = np.asarray(img.convert("RGB"))
    filtered = cv2.bilateralFilter(arr, d=5, sigmaColor=25, sigmaSpace=5)
    return Image.fromarray(filtered)


def denoise(img: Image.Image, *, strength: float) -> Image.Image:
    """Non-local-means colour denoise at ``strength`` (0 disables)."""
    if strength <= 0:
        return img
    import cv2

    arr = np.asarray(img.convert("RGB"))
    h = float(np.clip(strength, 0.0, _MAX_DENOISE_H))
    out = cv2.fastNlMeansDenoisingColored(arr, None, h, h, 7, 21)
    return Image.fromarray(out)


def preclean(img: Image.Image, report: object) -> Image.Image:
    """Apply the flagged corrections (deblock and/or denoise); a no-op on clean input."""
    if not should_preclean(report):
        return img
    out = img
    if _blockiness(report) >= BLOCK_TRIGGER:
        out = deblock(out)
    sigma = _noise_sigma(report)
    if sigma >= NOISE_SIGMA_TRIGGER:
        # Scale the measured grain into a cv2 'h' that meaningfully removes it.
        out = denoise(out, strength=min(_MAX_DENOISE_H, max(_MIN_DENOISE_H, sigma * _SIGMA_TO_H)))
    return out
