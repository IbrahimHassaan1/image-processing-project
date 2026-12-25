"""A tiny super-resolution CNN we train ourselves (hybrid-model work) — second family.

This is a compact SRCNN-style residual network (Dong et al., 2016 lineage, but not the
original layer counts): a 5x5 feature projection, a 3x3 refinement, a 5x5 reconstruction,
with a global skip onto the bicubic-upscaled input. It is deliberately *small* so it can
be trained to a usable checkpoint in seconds on a CPU-only box (the current worker has no
``realesrgan``/``basicsr``/``hat`` installed — see ``scripts/check_upscale.py``).

Why a plain conv net and not a GAN: it is a *PSNR-oriented* family, i.e. faithful rather
than hallucinating, which makes it the ideal blend partner for a perceptual GAN model in
``backend.upscale.hybrid`` (perceptual detail + reconstruction fidelity).

The module imports ``torch`` at module load, so it must only be imported lazily (inside a
function) by the engine loader, or directly by ``scripts/train_cnn_sr.py``. Registry
construction never imports it. Input is a ``[0, 1]`` float NCHW low-res batch; output is
the same batch upscaled by ``scale`` and clamped to ``[0, 1]``.
"""

from __future__ import annotations

import torch
from torch import nn


class SmallSRNet(nn.Module):
    """Bicubic-upscale-then-refine residual CNN with a fixed integer ``scale``."""

    def __init__(self, n_channels: int = 3, n_feats: int = 32, scale: int = 4) -> None:
        super().__init__()
        self.scale = scale
        self.conv1 = nn.Conv2d(n_channels, n_feats, kernel_size=5, padding=2)
        self.conv2 = nn.Conv2d(n_feats, n_feats, kernel_size=3, padding=1)
        self.conv3 = nn.Conv2d(n_feats, n_channels, kernel_size=5, padding=2)
        self.act = nn.ReLU(inplace=True)

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        # Match Real-ESRGAN/HAT convention: bring the LR up to target size first.
        up = torch.nn.functional.interpolate(
            x, scale_factor=self.scale, mode="bicubic", align_corners=False
        ).clamp(0.0, 1.0)
        feat = self.act(self.conv1(up))
        feat = self.act(self.conv2(feat))
        residual = self.conv3(feat)
        return (up + residual).clamp(0.0, 1.0)
