"""Loader for our own trained super-resolution CNN (``cnn_sr`` engine).

Mirrors the Real-ESRGAN integration (``realesrgan_engine``) exactly so it plugs into the
same registry contract: ``make_resolver(name, *, models_dir, fp16)`` returns a lazy,
reusable ``Resolver`` that builds the network on first call and always emits
``target_size``. Heavy ``torch`` imports live inside the builder so importing this module
(and building the registry) stays side-effect-free (Constitution II).

Provision: train the checkpoint with ``scripts/train_cnn_sr.py``; it writes
``cnn_sr_x4.pth`` into ``settings.storage.models_dir``. The file name stem must match the
``_ENGINES`` entry used by ``modes.engine_available`` for detection.
"""

from __future__ import annotations

import threading
from collections.abc import Callable
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image

Resolver = Callable[[Image.Image, tuple[int, int]], Image.Image]

# Fixed native magnification of the checkpoint we ship (matches multipass.PASS_FACTOR).
NATIVE_SCALE = 4
# (n_channels, n_feats) the checkpoint was trained with; keep in sync with the trainer.
_ARCH_KWARGS: dict[str, dict[str, int]] = {
    "cnn_sr": {"n_channels": 3, "n_feats": 32, "scale": NATIVE_SCALE},
}
_WEIGHT_STEM: dict[str, str] = {"cnn_sr": "cnn_sr_x4.pth"}

SUPPORTED_ENGINES = tuple(_ARCH_KWARGS)

__all__ = ["NATIVE_SCALE", "SUPPORTED_ENGINES", "make_resolver", "weights_present"]


def weights_present(name: str, models_dir: Path) -> bool:
    """True when a recognised checkpoint for ``name`` exists under ``models_dir``."""
    if name not in _WEIGHT_STEM or not models_dir.exists():
        return False
    stem = _WEIGHT_STEM[name]
    return bool(list(models_dir.glob(stem)) or list(models_dir.glob(f"{stem}*")))


def _find_weight(name: str, models_dir: Path) -> Path:
    stem = _WEIGHT_STEM[name]
    matches = list(models_dir.glob(stem)) or list(models_dir.glob(f"{stem}*"))
    if not matches:
        raise FileNotFoundError(f"No CNN-SR checkpoint matching {stem!r} in {models_dir}")
    for cand in matches:
        if cand.name == stem:
            return cand
    return matches[0]


def make_resolver(
    name: str,
    *,
    models_dir: Path | None = None,
    fp16: bool = False,  # accepted for registry parity; the CPU CNN runs fp32
) -> Resolver:
    """Build a lazy, reusable ``Resolver`` for a trained CNN-SR checkpoint."""
    if name not in _ARCH_KWARGS:
        raise KeyError(f"Unsupported CNN-SR engine: {name!r}")

    if models_dir is None:
        from backend.config import settings

        models_dir = Path(settings.storage.models_dir)
    weight_path = _find_weight(name, models_dir)  # fail fast if the file is gone
    arch_kwargs = dict(_ARCH_KWARGS[name])

    state: dict[str, object] = {"net": None}
    lock = threading.Lock()

    def _build() -> object:
        # Heavy imports live here so importing this module never needs torch.
        import torch

        from backend.upscale.cnn_arch import SmallSRNet

        net = SmallSRNet(**arch_kwargs)
        # weights_only=True (Constitution V): our checkpoint is a pure tensor state_dict,
        # so we never invoke pickle's arbitrary-object hooks -- untrusted .pth cannot RCE.
        ckpt = torch.load(str(weight_path), map_location="cpu", weights_only=True)
        # Tolerate the {state_dict|params|raw} wrappers the trainer may emit.
        sd: Any = ckpt.get("state_dict", ckpt.get("params_ema", ckpt.get("params", ckpt))) \
            if isinstance(ckpt, dict) else ckpt
        net.load_state_dict(sd)
        net.eval()
        return net

    def _resolve(img: Image.Image, target_size: tuple[int, int]) -> Image.Image:
        import torch

        net = state["net"]
        if net is None:
            with lock:
                net = state["net"]
                if net is None:
                    net = _build()
                    state["net"] = net

        arr = np.asarray(img.convert("RGB"), dtype=np.float32) / 255.0
        tensor = torch.from_numpy(arr).permute(2, 0, 1).unsqueeze(0)  # NCHW, [0,1]
        with torch.no_grad():
            out = net(tensor).squeeze(0).clamp(0.0, 1.0)  # type: ignore[operator]
        out_np = (out.permute(1, 2, 0).numpy() * 255.0).round().astype(np.uint8)
        result = Image.fromarray(np.ascontiguousarray(out_np), mode="RGB")
        if result.size != target_size:
            result = result.resize(target_size, Image.Resampling.LANCZOS)
        return result

    return _resolve
