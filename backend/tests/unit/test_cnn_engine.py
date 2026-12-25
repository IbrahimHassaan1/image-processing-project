"""Tests for our own trained super-resolution CNN (``cnn_sr`` family).

``torch`` is CPU-installed on this box, so — unlike the Real-ESRGAN family — the CNN's real
inference path is exercised for genuine (not mocked): a random-initialised net is saved as a
checkpoint and run through the loader. This proves the whole wiring — architecture forward,
lazy build, ``weights_only`` load, tensor<->PIL roundtrip and the exact-size snap — without
needing training to have converged. The ensemble that blends this family is tested separately
in ``test_hybrid_upscale.py``.

Marked ``unit`` (fast, isolated): each net is tiny and images are a few pixels.
"""

from __future__ import annotations

from pathlib import Path

import pytest
import torch
from PIL import Image

from backend.upscale import cnn_engine
from backend.upscale.cnn_arch import SmallSRNet

pytestmark = pytest.mark.unit


def _write_checkpoint(models_dir: Path, *, n_feats: int = 32) -> None:
    net = SmallSRNet(n_channels=3, n_feats=n_feats, scale=cnn_engine.NATIVE_SCALE)
    torch.save({"state_dict": net.state_dict(), "arch": {"n_feats": n_feats}, "scale": 4},
               str(models_dir / "cnn_sr_x4.pth"))


def test_arch_forward_is_x4_and_bounded() -> None:
    net = SmallSRNet(n_channels=3, n_feats=16, scale=4)
    net.eval()
    x = torch.rand(1, 3, 8, 10)  # NCHW in [0,1]
    with torch.no_grad():
        out = net(x)
    assert out.shape == (1, 3, 32, 40)  # bicubic-upscale-then-refine at native x4
    assert float(out.min()) >= 0.0 and float(out.max()) <= 1.0


def test_weights_present_flips_when_file_exists(tmp_path: Path) -> None:
    assert cnn_engine.weights_present("cnn_sr", tmp_path) is False
    _write_checkpoint(tmp_path)
    assert cnn_engine.weights_present("cnn_sr", tmp_path) is True


def test_make_resolver_fails_fast_without_checkpoint(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError):
        cnn_engine.make_resolver("cnn_sr", models_dir=tmp_path)


def test_make_resolver_rejects_unknown_engine() -> None:
    with pytest.raises(KeyError):
        cnn_engine.make_resolver("not-a-cnn-engine")


def test_real_inference_returns_exact_target(tmp_path: Path) -> None:
    _write_checkpoint(tmp_path)
    resolver = cnn_engine.make_resolver("cnn_sr", models_dir=tmp_path)
    src = Image.new("RGB", (12, 16), (180, 40, 90))

    out = resolver(src, (48, 64))  # native x4 of 12x16 == 48x64 exactly

    assert out.mode == "RGB"
    assert out.size == (48, 64)


def test_real_inference_snaps_non_multiple_target(tmp_path: Path) -> None:
    # The pipeline may request a target that is not the native x4 (final Lanczos snap).
    _write_checkpoint(tmp_path)
    resolver = cnn_engine.make_resolver("cnn_sr", models_dir=tmp_path)
    src = Image.new("RGB", (10, 10), (30, 120, 200))

    out = resolver(src, (37, 41))

    assert out.size == (37, 41)
