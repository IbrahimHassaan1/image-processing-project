"""Pre-clean pass tests (T034) — FR-010, stage D.

Verifies the analyser-gated behaviour: a clean source is a true no-op, and when noise or
blockiness is flagged the corrections run but never change the image size (so the later
crop/geometry bookkeeping stays valid).
"""

from __future__ import annotations

from types import SimpleNamespace

import numpy as np
from PIL import Image

from backend.ingest.analyse import noise_sigma_estimate
from backend.upscale.preclean import deblock, denoise, preclean, should_preclean


def _img(size=(48, 48)) -> Image.Image:
    return Image.fromarray(np.full((size[1], size[0], 3), 128, dtype=np.uint8))


def test_clean_source_is_noop() -> None:
    report = SimpleNamespace(noise=0.0, blockiness=0.0)
    assert should_preclean(report) is False
    img = _img()
    assert preclean(img, report) is img  # identical object, untouched


def test_flagged_noise_and_block_trigger_and_preserve_size() -> None:
    report = SimpleNamespace(noise=12.0, blockiness=10.0)
    assert should_preclean(report) is True
    out = preclean(_img(), report)
    assert out.size == (48, 48)


def test_denoise_zero_strength_returns_input() -> None:
    img = _img()
    assert denoise(img, strength=0.0) is img


def test_deblock_and_denoise_preserve_size() -> None:
    img = _img((40, 30))
    assert deblock(img).size == img.size
    assert denoise(img, strength=5.0).size == img.size


def _gray(a: np.ndarray) -> np.ndarray:
    return np.asarray(Image.fromarray(a).convert("L"), dtype=np.float64)


def _mean_abs_laplacian(img: Image.Image) -> float:
    from backend.ingest.analyse import noise_score

    return noise_score(_gray(np.asarray(img.convert("RGB"))))


def test_sigma_estimator_ignores_sharp_edges() -> None:
    rng = np.random.default_rng(7)
    # A clean image full of hard edges (vertical bars) -> low robust sigma, high mean score.
    bars = np.tile((np.arange(64) % 8 < 4) * 255, (64, 1)).astype(np.uint8)
    bars_rgb = np.stack([bars] * 3, axis=-1)
    assert noise_sigma_estimate(_gray(bars_rgb)) < 2.0
    # Same edges plus real grain -> sigma rises sharply while the mean score conflates both.
    noisy = np.clip(bars.astype(np.int16) + rng.normal(0, 12, bars.shape), 0, 255).astype(np.uint8)
    noisy_rgb = np.stack([noisy] * 3, axis=-1)
    assert noise_sigma_estimate(_gray(noisy_rgb)) > 6.0


def test_preclean_noop_for_detailed_but_clean_source() -> None:
    # High mean 'noise' (lots of detail) but LOW robust sigma -> must not be smoothed.
    report = SimpleNamespace(noise=40.0, noise_sigma=0.4, blockiness=0.0)
    assert should_preclean(report) is False
    img = _img()
    assert preclean(img, report) is img


def test_preclean_actually_smooths_real_grain() -> None:
    rng = np.random.default_rng(3)
    base = np.full((80, 80, 3), 120, dtype=np.uint8)
    grain = rng.normal(0, 15, (80, 80, 1)).astype(np.int16)
    noisy = np.clip(base.astype(np.int16) + grain, 0, 255).astype(np.uint8)
    img = Image.fromarray(noisy)
    sigma = noise_sigma_estimate(_gray(noisy))
    report = SimpleNamespace(noise=sigma * 3.57, noise_sigma=sigma, blockiness=0.0)
    cleaned = preclean(img, report)
    assert cleaned.size == img.size
    assert _mean_abs_laplacian(cleaned) < _mean_abs_laplacian(img)
