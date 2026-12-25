"""Real-ESRGAN super-resolution engine (T011 integration, research R3, PRD §8.2).

The registry in ``backend.upscale.modes`` only ever *detects* an engine; this module is
the concrete loader that actually builds a working ``Resolver`` from official pretrained
weights so Fast / Balanced / Illustration run real AI super-resolution instead of the
classical Lanczos fallback.

Design constraints (Constitution II — truthfulness):

* **Heavy imports are lazy.** ``torch`` / ``realesrgan`` / ``basicsr`` are imported only
  inside :func:`make_resolver` when an engine is genuinely available, so importing this
  module (and building the registry) stays side-effect-free on CPU-only/GPU-less workers.
* **Never claim a pass that did not run.** If the model cannot be loaded or inference
  fails, the caller (``upscale.pipeline``) degrades to the labelled classical path.
* The network is built once and reused; each call upscales one tile that the R5 tiler has
  already extracted, returning exactly ``target_size``.

Supported official weights (drop the ``.pth`` into ``settings.storage.models_dir``)::

    realesrgan_x4plus   -> RealESRGAN_x4plus.pth        (RRDBNet, 23 dense blocks)
    realesrgan_anime    -> RealESRGAN_x4plus_anime_6B.pth (RRDBNet, 5 dense blocks)
    realesrgan_compact  -> RealESRGAN_x4plus_compact.pth  (SRVGGNetCompact, 16 conv)
"""

from __future__ import annotations

import threading
from collections.abc import Callable
from pathlib import Path

import numpy as np
from PIL import Image

Resolver = Callable[[Image.Image, tuple[int, int]], Image.Image]

# Fixed native magnification of every Real-ESRGAN general/anime/compact checkpoint.
NATIVE_SCALE = 4

# RRDBNet variants share everything but the number of dense blocks.
_RRDB: dict[str, object] = {
    "num_in_ch": 3,
    "num_out_ch": 3,
    "num_feat": 64,
    "num_gn_ch": 32,
    "scale": NATIVE_SCALE,
}
# SRVGGNetCompact (the "general x4v3" tiny model) is a plain conv stack, not RRDB.
_SRVGG: dict[str, object] = {
    "num_in_ch": 3,
    "num_out_ch": 3,
    "num_feat": 64,
    "num_conv": 16,
    "upscale": NATIVE_SCALE,
    "act_type": "prelu",
}

# engine name -> (arch kind, arch kwargs, weight-filename stem glob).
_ENGINES: dict[str, tuple[str, dict[str, object], str]] = {
    "realesrgan_x4plus": ("rrdb", {**_RRDB, "num_dense_block": 23}, "RealESRGAN_x4plus.pth"),
    "realesrgan_anime": ("rrdb", {**_RRDB, "num_dense_block": 5}, "RealESRGAN_x4plus_anime_6B.pth"),
    "realesrgan_compact": ("srvvgg", dict(_SRVGG), "RealESRGAN_x4plus_compact.pth"),
}

SUPPORTED_ENGINES = tuple(_ENGINES)

__all__ = ["NATIVE_SCALE", "SUPPORTED_ENGINES", "make_resolver", "weights_present"]


def weights_present(name: str, models_dir: Path) -> bool:
    """True when a recognised checkpoint file for ``name`` exists under ``models_dir``.

    Tolerates the common ``.pth`` suffixes (``.pth``, ``.pkl``) and the ``params``/
    ``params_ema`` wrappers handled internally by ``RealESRGANer``.
    """
    if name not in _ENGINES or not models_dir.exists():
        return False
    stem = _ENGINES[name][2]
    return bool(list(models_dir.glob(stem)) or list(models_dir.glob(f"{stem}*")))


def _find_weight(name: str, models_dir: Path) -> Path:
    stem = _ENGINES[name][2]
    matches = list(models_dir.glob(stem)) or list(models_dir.glob(f"{stem}*"))
    if not matches:
        raise FileNotFoundError(f"No Real-ESRGAN checkpoint matching {stem!r} in {models_dir}")
    # Prefer an exact filename match when several candidates exist.
    for cand in matches:
        if cand.name == stem:
            return cand
    return matches[0]


def make_resolver(
    name: str,
    *,
    models_dir: Path | None = None,
    tile: int = 0,
    fp16: bool = True,
) -> Resolver:
    """Build a lazy, reusable ``Resolver`` for a Real-ESRGAN checkpoint.

    The network is constructed on the **first** call (not now) so registry build stays
    cheap; ``tile=0`` disables RealESRGANer's own tiling because ``upscale.tiles`` already
    feeds this resolver pre-tiled, feather-blended chunks.
    """
    if name not in _ENGINES:
        raise KeyError(f"Unsupported Real-ESRGAN engine: {name!r}")

    models_dir = models_dir or Path(__settings_models_dir())
    weight_path = _find_weight(name, models_dir)  # fail fast if the file is gone
    arch_kind, arch_kwargs, _ = _ENGINES[name]

    state: dict[str, object] = {"net": None}
    lock = threading.Lock()

    def _build() -> object:
        # Heavy imports live here so importing this module never needs torch/GPU.
        import torch
        from basicsr.archs.rrdbnet_arch import RRDBNet
        from realesrgan import RealESRGANer

        use_cuda = torch.cuda.is_available()
        device = torch.device("cuda" if use_cuda else "cpu")
        half = bool(fp16 and use_cuda)  # fp16 autocast only valid on CUDA

        if arch_kind == "rrdb":
            model = RRDBNet(**arch_kwargs)
        else:
            from basicsr.archs.srvgg_arch import SRVGGNetCompact

            model = SRVGGNetCompact(**arch_kwargs)

        return RealESRGANer(
            scale=NATIVE_SCALE,
            model_path=str(weight_path),
            model=model,
            tile=tile,
            tile_pad=10,
            pre_pad=0,
            half=half,
            device=device,
        )

    def _resolve(img: Image.Image, target_size: tuple[int, int]) -> Image.Image:
        net = state["net"]
        if net is None:
            with lock:
                net = state["net"]
                if net is None:
                    net = _build()
                    state["net"] = net

        # RealESRGANer expects BGR uint8 (OpenCV convention); we hold RGB PIL.
        arr = np.asarray(img.convert("RGB"), dtype=np.uint8)[:, :, ::-1]
        out_bgr, _ = net.enhance(arr, outscale=NATIVE_SCALE)  # type: ignore[attr-defined]
        out = Image.fromarray(np.ascontiguousarray(out_bgr[:, :, ::-1]), mode="RGB")
        if out.size != target_size:
            out = out.resize(target_size, Image.Resampling.LANCZOS)
        return out

    return _resolve


def __settings_models_dir() -> str:
    from backend.config import settings

    return settings.storage.models_dir
