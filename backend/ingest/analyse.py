"""Image analyser (T017) — Constitution V, FR-005.

Estimates the source quality so the pipeline can warn the user and pick sensible
auto-decisions: blur (variance of Laplacian), noise (high-frequency residual),
JPEG blockiness (energy on the 8-px grid), and the scale needed to reach a 4K master.

Only the shortest side and the needed scale feed the user-facing warnings, per
``config.IngestConfig`` (short side < 512 px or scale > 8x).
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
from PIL import Image

from backend.config import MASTER_LANDSCAPE, settings


@dataclass(frozen=True)
class QualityReport:
    """Snapshot of an image's measurable quality (data-model.md Upload.quality_report)."""

    width: int
    height: int
    short_side: int
    blur: float  # variance of Laplacian (lower = blurrier)
    noise: float  # mean |high-pass| residual (detail + noise energy)
    noise_sigma: float = 0.0  # robust grain sigma (0..255), insensitive to edges/detail
    blockiness: float = 0.0  # mean |difference| across 8-px boundaries
    needed_scale: float = 1.0  # linear factor to reach the 4K master
    content_type: str = "photo"  # classifier lands in US2 (T035); neutral default now
    warnings: list[str] = field(default_factory=list)

    def as_dict(self) -> dict[str, float]:
        return {
            "blur": round(self.blur, 3),
            "noise": round(self.noise, 3),
            "noise_sigma": round(self.noise_sigma, 3),
            "blockiness": round(self.blockiness, 3),
            "needed_scale": round(self.needed_scale, 3),
            "short_side": float(self.short_side),
        }


def _gray(img: Image.Image) -> np.ndarray:
    return np.asarray(img.convert("L"), dtype=np.float64)


def _laplacian(g: np.ndarray) -> np.ndarray:
    """4-neighbour Laplacian via slicing (no scipy/cv2 dependency)."""
    return g[:-2, 1:-1] + g[2:, 1:-1] + g[1:-1, :-2] + g[1:-1, 2:] - 4.0 * g[1:-1, 1:-1]


def blur_score(g: np.ndarray) -> float:
    if g.size == 0:
        return 0.0
    return float(np.var(_laplacian(g)))


def noise_score(g: np.ndarray) -> float:
    if g.size == 0:
        return 0.0
    return float(np.mean(np.abs(_laplacian(g))))


def noise_sigma_estimate(g: np.ndarray) -> float:
    """Robust Gaussian-grain sigma (0..255 scale) from the Laplacian's *median* absolute
    deviation.

    ``noise_score`` above is the **mean** |Laplacian|, so a sharp, detailed but *clean*
    photo reads as high "noise" — it cannot separate grain from edges. The median ignores
    the sparse high-|Laplacian| pixels that edges/detail produce, so this estimates the
    actual sensor/codec noise level and lets the denoise pass trigger (and scale) correctly.
    """
    if g.size == 0:
        return 0.0
    lap = np.abs(_laplacian(g))
    # Our 4-neighbour Laplacian has noise gain sqrt(20); for a zero-mean Gaussian
    # median|X| = 0.6745 * std, so sigma = median|lap| / (0.6745 * sqrt(20)).
    return float(np.median(lap) / (0.6745 * np.sqrt(20.0)))


def blockiness_score(g: np.ndarray) -> float:
    """Mean absolute jump across 8-px column/row boundaries (JPEG artifact cue)."""
    h, w = g.shape
    if w < 16 or h < 16:
        return 0.0
    # Compare each pixel just right of an 8-px boundary against the one just left of
    # it. Using matched index arrays avoids the ragged-slice broadcast the strided
    # form (g[:, 8::8] - g[:, 7::8]) hits when the side is not a multiple of 8.
    cols = np.arange(8, w, 8)
    rows = np.arange(8, h, 8)
    vertical = float(np.abs(g[:, cols] - g[:, cols - 1]).mean())
    horizontal = float(np.abs(g[rows, :] - g[rows - 1, :]).mean())
    return float((vertical + horizontal) / 2.0)


def needed_scale(width: int, height: int) -> float:
    """Linear factor required to cover a landscape 4K master frame (R4)."""
    master_w, master_h = MASTER_LANDSCAPE
    return float(max(master_w / width, master_h / height))


def build_warnings(short_side: int, scale: float) -> list[str]:
    """FR-005 friendly warnings for tiny inputs and heavy enlargement."""
    ingest = settings.ingest
    warnings: list[str] = []
    if short_side < ingest.warn_short_side_px:
        warnings.append(
            "This image is small; the result will be reconstructed detail, not recovered detail."
        )
    if scale > ingest.warn_max_scale:
        warnings.append(
            f"This image must be enlarged about {scale:.1f}x; heavy upscaling invents detail and may look soft."
        )
    return warnings


def analyse(img: Image.Image) -> QualityReport:
    """Measure an (already decoded/normalised) image and produce a QualityReport."""
    width, height = img.size
    g = _gray(img)
    scale = needed_scale(width, height)
    short = min(width, height)
    report = QualityReport(
        width=width,
        height=height,
        short_side=short,
        blur=blur_score(g),
        noise=noise_score(g),
        noise_sigma=noise_sigma_estimate(g),
        blockiness=blockiness_score(g),
        needed_scale=scale,
        warnings=build_warnings(short, scale),
    )
    return report
