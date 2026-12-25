"""Classical upscale fallback path (T032) — Constitution II, FR-019.

The guaranteed-safe route to a master when no AI model or GPU is available: a classical
Lanczos (default) or bicubic resample straight to the exact frame. Jobs MUST complete on
this path and the result is truthfully labelled ``produced_by="lanczos"`` so the UI never
claims AI enhancement that did not happen (Constitution II).

This module also exposes ``model_available`` — a cheap, non-loading probe the pipeline
uses to decide whether to attempt an AI pass at all, keeping import/inference side effects
out of the availability check.
"""

from __future__ import annotations

from PIL import Image

from backend.upscale.loader import Resolver
from backend.upscale.modes import model_available

# Classical resamplers. Lanczos is the default fallback (sharper than bicubic).
LANCZOS = Image.Resampling.LANCZOS
BICUBIC = Image.Resampling.BICUBIC


__all__ = ["classical_resolver", "fallback_to_master", "model_available", "LANCZOS", "BICUBIC"]


def classical_resolver(kind: str = "lanczos") -> Resolver:
    """Return a resize resolver named ``kind`` ("lanczos" | "bicubic")."""

    resample = BICUBIC if kind.lower() == "bicubic" else LANCZOS

    def _resolve(img: Image.Image, target_size: tuple[int, int]) -> Image.Image:
        return img.resize(target_size, resample)

    return _resolve


def fallback_to_master(
    img: Image.Image, frame: tuple[int, int], *, kind: str = "lanczos"
) -> tuple[Image.Image, str]:
    """Upscale ``img`` to the exact ``frame`` classically, returning (master, label)."""
    resolver = classical_resolver(kind)
    return resolver(img, frame), kind.lower()
