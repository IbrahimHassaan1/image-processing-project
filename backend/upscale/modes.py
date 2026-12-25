"""Quality-mode selection (T033) — research R3, PRD §8.2, FR-008.

Wires the ``fast | balanced | best | illustration | fallback`` modes onto their model
specs through the shared ``ModelRegistry``. An AI engine is registered (and therefore
``available``) only when BOTH its python package imports AND its weights file is present
under the models dir; otherwise the mode transparently resolves to the classical Lanczos
fallback so a job never fails for a missing model (Constitution II).

Keeping the availability check side-effect-free (no weight loading) means the registry is
cheap to build at import time and safe to query from tests and the API.
"""

from __future__ import annotations

import importlib.util
from collections.abc import Callable
from pathlib import Path

from backend.config import settings
from backend.upscale import cnn_engine, hat_engine, hybrid
from backend.upscale.loader import ModelRegistry, Resolver, lanczos_resolver, spec_for_mode
from backend.upscale.realesrgan_engine import make_resolver as _realesrgan_make_resolver

# model-name -> (importable package, weights filename stem) for each single-model AI engine
# (R3). The Real-ESRGAN family is the perceptual GAN class; ``cnn_sr`` is our own trained
# faithful conv net; ``hat`` is the external transformer family (provision-gated).
_ENGINES: dict[str, tuple[str, str]] = {
    "realesrgan_compact": ("realesrgan", "RealESRGAN_x4plus_compact"),
    "realesrgan_x4plus": ("realesrgan", "RealESRGAN_x4plus"),
    "realesrgan_anime": ("realesrgan", "RealESRGAN_x4plus_anime"),
    "cnn_sr": ("torch", "cnn_sr_x4"),
    "hat": ("hat", "HAT_SR_x4"),
    "supir": ("torch", "SUPIR"),
}

# engine-name -> the loader that actually builds its Resolver (single-model engines only).
_BUILDERS: dict[str, Callable[..., Resolver]] = {
    "realesrgan_compact": _realesrgan_make_resolver,
    "realesrgan_x4plus": _realesrgan_make_resolver,
    "realesrgan_anime": _realesrgan_make_resolver,
    "cnn_sr": cnn_engine.make_resolver,
    "hat": hat_engine.make_resolver,
}

# ensemble engine-name -> ordered (member, weight) recipe. Members may be any single engine
# OR the always-available ``lanczos`` base, so a hybrid still runs on a CPU-only worker.
# A member with two families is where a perceptual GAN and a faithful CNN/classical blend
# meet; availability requires ALL members (so it never half-runs).
_ENSEMBLES: dict[str, tuple[tuple[str, float], ...]] = {
    "hybrid(cnn_sr+realesrgan_x4plus)": (("realesrgan_x4plus", 1.0), ("cnn_sr", 1.0)),
    "hybrid(cnn_sr+lanczos)": (("cnn_sr", 1.0), ("lanczos", 1.0)),
}


def _weights_present(name: str, models_dir: Path) -> bool:
    stem = _ENGINES[name][1]
    return any(models_dir.glob(f"{stem}*")) if models_dir.exists() else False


def engine_available(name: str, *, models_dir: Path | None = None) -> bool:
    """True when an engine can actually run: single model provisioned, or all ensemble members.

    ``lanczos`` is always available (pure Pillow). An ensemble is available only when every
    member is, so ``resolve_mode`` can never advertise a hybrid it cannot fully execute
    (Constitution II).
    """
    if name == "lanczos":
        return True
    if name in _ENSEMBLES:
        return all(engine_available(m, models_dir=models_dir) for m, _w in _ENSEMBLES[name])
    if name not in _ENGINES:
        return False
    models_dir = models_dir or Path(settings.storage.models_dir)
    package = _ENGINES[name][0]
    if importlib.util.find_spec(package) is None:
        return False
    return _weights_present(name, models_dir)


def _build_single(name: str, models_dir: Path, fp16: bool) -> Resolver:
    """Construct one member resolver (lanczos base, or a builder-backed AI engine)."""
    if name == "lanczos":
        return lanczos_resolver
    builder = _BUILDERS.get(name)
    if builder is None:
        raise RuntimeError(f"AI engine '{name}' has no loader on this worker")
    return builder(name, models_dir=models_dir, fp16=fp16)


def _unloaded_factory(name: str) -> Callable[[], Resolver]:
    """A deferred factory for an available engine, resolved only on first use.

    Ensembles compose their members through :func:`_build_single` and blend via
    ``hybrid.ensemble_resolver``; single models defer to their module loader. Any
    available-but-unbuildable engine keeps the raise-on-use stub so the pipeline degrades
    to a truthful ``lanczos`` label rather than claiming a pass that never ran.
    """
    if name in _ENSEMBLES:
        members = _ENSEMBLES[name]

        def _build_ensemble() -> Resolver:
            models_dir = Path(settings.storage.models_dir)
            fp16 = settings.upscale.use_fp16
            parts = [(_build_single(m, models_dir, fp16), w) for m, w in members]
            return hybrid.ensemble_resolver(parts)

        return _build_ensemble

    if name in _BUILDERS:
        return lambda: _BUILDERS[name](
            name,
            models_dir=Path(settings.storage.models_dir),
            fp16=settings.upscale.use_fp16,
        )

    def _build() -> Resolver:
        raise RuntimeError(f"AI engine '{name}' resolver not configured for this worker")

    return _build


def build_registry(*, models_dir: Path | None = None) -> ModelRegistry:
    """Return a registry with the fallback always present and any available AI engines.

    ``lanczos`` is pre-registered by ``ModelRegistry``. Each single engine and each ensemble
    is added only if ``engine_available`` reports it usable, so offline/GPU-less workers keep
    the fallback mapping while a fully provisioned worker gains the real AI and hybrid paths.
    """
    registry = ModelRegistry()
    for name in (*_ENGINES, *_ENSEMBLES):
        if engine_available(name, models_dir=models_dir):
            registry.register(name, _unloaded_factory(name))
    return registry


def resolve_mode(mode: str, registry: ModelRegistry | None = None) -> tuple[Resolver, str]:
    """Resolve a user mode to ``(resolver, produced_by)``; fallback labels ``lanczos``."""
    reg = registry or _default_registry
    return reg.resolve(mode)


def model_available(mode: str) -> bool:
    """True when ``mode`` maps to a real, provisioned engine (never the fallback).

    Uses the same ``engine_available`` signal that decides what ``build_registry``
    registers, so this check and ``resolve_mode`` can never disagree (Constitution II).
    """
    spec = spec_for_mode(mode)
    if spec.is_fallback:
        return False
    return engine_available(spec.name)


def list_modes() -> dict[str, dict[str, object]]:
    """Map each configured mode to its model name and current availability (for UI)."""
    out: dict[str, dict[str, object]] = {}
    for mode, name in settings.mode.modes.items():
        available = name == "lanczos" or engine_available(name)
        out[mode] = {
            "model": name,
            "available": available,
            "default": mode == settings.mode.default_mode,
        }
    return out


def spec(mode: str):  # re-export for callers wanting the typed spec
    return spec_for_mode(mode)


_default_registry = build_registry()
