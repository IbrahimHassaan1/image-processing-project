"""Hybrid ensemble resolver — fuse several super-resolution families into one mode.

An *ensemble* runs two or more already-built ``Resolver``\\ s over the same tile and blends
their outputs with fixed weights. This is where the project's model families meet:

* a **perceptual GAN** family (Real-ESRGAN) supplies crisp, plausible texture;
* a **faithful CNN** family (our trained ``cnn_sr``) keeps edges true and tames GAN
  hallucination;
* optionally the classical **lanczos** base as a third stabiliser (the only family that
  is always available, so a hybrid still runs on a CPU-only worker).

The blend is done in float32 per pixel and re-quantised once, so ``w1*I1 + w2*I2`` stays
gap-free and deterministic (Constitution I/II). Weights are normalised, so callers may pass
any relative preference. ``produced_by`` stays truthful: it names the members actually
combined, never a single model.

Kept dependency-light (numpy + PIL only) so it is unit-testable with injected resolvers on
a box that has no torch/AI weights — the same methodology as the Real-ESRGAN tests.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence

import numpy as np
from PIL import Image

Resolver = Callable[[Image.Image, tuple[int, int]], Image.Image]

_FINAL_RESAMPLE = Image.Resampling.LANCZOS


def _normalise(weights: Sequence[float]) -> list[float]:
    total = float(sum(weights))
    if total <= 0:
        raise ValueError("ensemble weights must sum to a positive value")
    return [w / total for w in weights]


def ensemble_resolver(
    parts: Sequence[tuple[Resolver, float]],
) -> Resolver:
    """Return a ``Resolver`` that blends ``parts`` (resolver, relative weight) per tile.

    Every member is asked for the *same* ``target_size``; results are snapped to that size
    (Lanczos) before the weighted sum so a member that returns an odd scale cannot corrupt
    the accumulator. A member raising an exception propagates to the caller so the job
    degrades honestly rather than emitting a half-blended master. The human-readable
    ``produced_by`` label comes from the descriptive engine name the registry resolves to
    (see ``modes``), so this callable stays pure.
    """
    if len(parts) < 2:
        raise ValueError("an ensemble needs at least two members to blend")
    resolvers = [p[0] for p in parts]
    weights = _normalise([p[1] for p in parts])

    def _resolve(img: Image.Image, target_size: tuple[int, int]) -> Image.Image:
        acc: np.ndarray | None = None
        for resolver, w in zip(resolvers, weights, strict=True):
            out = resolver(img, target_size).convert("RGB")
            if out.size != target_size:
                out = out.resize(target_size, _FINAL_RESAMPLE)
            contrib = np.asarray(out, dtype=np.float32) * w
            acc = contrib if acc is None else acc + contrib
        assert acc is not None
        return Image.fromarray(np.uint8(np.clip(acc, 0.0, 255.0)))

    return _resolve
