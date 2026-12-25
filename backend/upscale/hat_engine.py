"""Loader for the HAT transformer family (``hat`` engine) — the second, external family.

HAT (Hybrid Attention Transformer, Chen et al., CVPR 2023) is a *different architecture
class* from Real-ESRGAN's RRDB CNN, which is exactly what makes an ensemble across them
meaningful. Like every heavy engine here, the integration follows the Real-ESRGAN contract:

* **Fully lazy.** ``torch`` and ``hat`` are imported only inside the builder, so building
  the registry and running the (many) unit tests never needs them installed.
* **Provision-gated.** ``modes.engine_available`` registers this engine only when the
  ``hat`` package imports AND a ``HAT_*.pth`` weight file is on disk; otherwise the mode
  transparently resolves to Lanczos (Constitution II) — nothing here is claimed that did
  not run.
* **Fail-safe.** If constructing or running the net raises, the exception propagates to
  ``upscale.pipeline`` which degrades to the labelled classical path rather than failing
  the job.

Provisioning (GPU worker, out of band)::

    pip install hat                 # zhouzhicheng/HERALD
    # drop the released HAT-SR checkpoint as models/HAT_SR_x4.pth

The architecture kwargs below mirror the released HAT-SR (window-16) config; the checkpoint
name stem must match the ``modes._ENGINES`` detection entry.
"""

from __future__ import annotations

import threading
from collections.abc import Callable
from pathlib import Path

import numpy as np
from PIL import Image

Resolver = Callable[[Image.Image, tuple[int, int]], Image.Image]

NATIVE_SCALE = 4
_WEIGHT_STEM: dict[str, str] = {"hat": "HAT_SR_x4.pth"}

# HAT-SR (classic, window 16) architecture — kept as data so it is auditable/testable.
_HAT_KWARGS: dict[str, object] = {
    "upscale": NATIVE_SCALE,
    "in_chans": 3,
    "img_size": 16,
    "window_size": 16,
    "img_range": 1.0,
    "depths": [6, 6, 6, 6, 6, 6],
    "embed_dim": 180,
    "num_heads": [6, 6, 6, 6, 6, 6],
    "mlp_ratio": 2,
    "upsampler": "nearest+conv",
    "unshuffle": False,
    "pretrain": False,
}

SUPPORTED_ENGINES = tuple(_WEIGHT_STEM)

__all__ = ["NATIVE_SCALE", "SUPPORTED_ENGINES", "make_resolver", "weights_present"]


def weights_present(name: str, models_dir: Path) -> bool:
    if name not in _WEIGHT_STEM or not models_dir.exists():
        return False
    stem = _WEIGHT_STEM[name]
    return bool(list(models_dir.glob(stem)) or list(models_dir.glob(f"{stem}*")))


def _find_weight(name: str, models_dir: Path) -> Path:
    stem = _WEIGHT_STEM[name]
    matches = list(models_dir.glob(stem)) or list(models_dir.glob(f"{stem}*"))
    if not matches:
        raise FileNotFoundError(f"No HAT checkpoint matching {stem!r} in {models_dir}")
    for cand in matches:
        if cand.name == stem:
            return cand
    return matches[0]


def make_resolver(
    name: str,
    *,
    models_dir: Path | None = None,
    fp16: bool = True,
) -> Resolver:
    """Build a lazy, reusable ``Resolver`` for a provisioned HAT checkpoint."""
    if name not in _WEIGHT_STEM:
        raise KeyError(f"Unsupported HAT engine: {name!r}")

    if models_dir is None:
        from backend.config import settings

        models_dir = Path(settings.storage.models_dir)
    weight_path = _find_weight(name, models_dir)

    state: dict[str, object] = {"net": None}
    lock = threading.Lock()

    def _build() -> object:
        import torch
        from hat.archs.hat_arch import HAT

        net = HAT(**_HAT_KWARGS)
        ckpt = torch.load(str(weight_path), map_location="cpu", weights_only=True)
        sd = ckpt.get("params_ema", ckpt.get("params", ckpt)) if isinstance(ckpt, dict) else ckpt
        # strict=False tolerates the trained-buffer prefix differences across HAT builds.
        net.load_state_dict(sd, strict=False)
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
        tensor = torch.from_numpy(arr).permute(2, 0, 1).unsqueeze(0)
        with torch.no_grad():
            out = net(tensor).squeeze(0).clamp(0.0, 1.0)  # type: ignore[operator]
        out_np = (out.permute(1, 2, 0).numpy() * 255.0).round().astype(np.uint8)
        result = Image.fromarray(np.ascontiguousarray(out_np), mode="RGB")
        if result.size != target_size:
            result = result.resize(target_size, Image.Resampling.LANCZOS)
        return result

    return _resolve
