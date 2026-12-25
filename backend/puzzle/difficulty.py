"""Difficulty rating (T060) — PRD §8.4.

Estimates how hard a finished puzzle will be from the master image alone, so the
studio can label a job easy/medium/hard before a single piece is cut. Three orthogonal,
cheap signals — all derived from the pixels, no model required:

* ``colour_variance`` — how many distinct colour regions exist (more regions, more
  candidate pieces that look alike yet belong apart);
* ``edge_density``    — how much high-contrast structure the eye latches onto;
* ``texture``         --high-frequency detail (a Laplacian response) that makes flat
  swaps indistinguishable.

The score is a stable 0..100 composite; the band thresholds are fixed so the same
image always yields the same label (Constitution III).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

import numpy as np
from PIL import Image

Band = Literal["easy", "medium", "hard"]

#: Composite-score cut-offs for the three bands (inclusive lower bound of each band).
MEDIUM_MIN_SCORE = 10.0
HARD_MIN_SCORE = 20.0


@dataclass(frozen=True)
class DifficultyRating:
    """A difficulty verdict: composite score, discrete band, and the raw components."""

    score: float
    band: Band
    components: dict[str, float]

    def as_dict(self) -> dict[str, object]:
        return {"score": self.score, "band": self.band, "components": self.components}


def _band(score: float) -> Band:
    if score >= HARD_MIN_SCORE:
        return "hard"
    if score >= MEDIUM_MIN_SCORE:
        return "medium"
    return "easy"


def _luminance(img: Image.Image) -> np.ndarray:
    return np.asarray(img.convert("L"), dtype=np.float64)


def rate_difficulty(img: Image.Image) -> DifficultyRating:
    """Rate a master image's jigsaw difficulty from colour/edge/texture signals."""
    rgb = np.asarray(img.convert("RGB"), dtype=np.float64)
    gray = _luminance(img)

    # Colour variance: mean per-channel std across the frame (0 for a flat image,
    # ~73.9 for full-range white noise) mapped onto a 0..10 component scale.
    colour_std = float(rgb.std(axis=(0, 1)).mean())
    colour_variance = min(10.0, colour_std / 74.0 * 10.0)

    # Edge density: fraction of pixels whose local gradient is strong. A monotone ramp
    # has near-zero horizontal gradient, so it reads as flat; noise lights up everywhere.
    gy, gx = np.gradient(gray)
    magnitude = np.hypot(gx, gy)
    if magnitude.max(initial=0.0) > 0:
        edge_density = float(np.mean(magnitude > (0.25 * magnitude.max()))) * 10.0
    else:
        edge_density = 0.0

    # Texture: high-frequency energy via the 2-D Laplacian's RMS. A smooth ramp has a
    # near-zero interior response (its single edge discontinuity is one column, diluted
    # across the frame); noise lights up everywhere. Sqrt-scale keeps both bands usable.
    laplacian = (
        4.0 * gray[1:-1, 1:-1]
        - gray[:-2, 1:-1]
        - gray[2:, 1:-1]
        - gray[1:-1, :-2]
        - gray[1:-1, 2:]
    )
    rms = float(np.sqrt(np.mean(laplacian * laplacian))) if laplacian.size else 0.0
    texture = min(10.0, np.sqrt(max(rms, 0.0)))

    components = {
        "colour_variance": round(colour_variance, 3),
        "edge_density": round(edge_density, 3),
        "texture": round(texture, 3),
    }
    score = round(sum(components.values()) / 3.0 * 10.0, 2)  # 0..100 composite
    return DifficultyRating(score=score, band=_band(score), components=components)
