"""Super-resolution model-loader abstraction (T011) — research R3, Constitution II.

One interface for every upscale engine so the pipeline never depends on a concrete model.
A classical Lanczos resolver always works (no model/GPU) and is the guaranteed fallback;
AI resolvers are lazily constructed by their own integrations in the US1/US2 phases. The
mode->name map comes from ``backend.config`` so behaviour matches research R3.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from PIL import Image

from backend.config import settings

# A resolver takes an input image and returns the upscaled image at ``target_size``.
Resolver = Callable[[Image.Image, tuple[int, int]], Image.Image]


@dataclass(frozen=True)
class ModelSpec:
    """Metadata describing how to load a model; weights are fetched out-of-band (T006)."""

    mode: str
    name: str
    requires_gpu: bool = True
    is_fallback: bool = False


def spec_for_mode(mode: str) -> ModelSpec:
    """Resolve a quality mode to its model spec (falls back to classical if unknown)."""
    modes = settings.mode.modes
    name = modes.get(mode)
    if name is None:
        return ModelSpec(
            mode=settings.mode.default_mode,
            name=modes["fallback"],
            requires_gpu=False,
            is_fallback=True,
        )
    return ModelSpec(
        mode=mode, name=name, requires_gpu=name != "lanczos", is_fallback=name == "lanczos"
    )


def lanczos_resolver(img: Image.Image, target_size: tuple[int, int]) -> Image.Image:
    """Classical high-quality resample — the universal fallback (FR-019, Constitution II)."""
    return img.resize(target_size, Image.Resampling.LANCZOS)


class ModelRegistry:
    """Maps a mode name to a lazily-built resolver factory.

    AI models register a factory that constructs the heavy engine on first use, keeping
    import cheap and letting the classical path run with no model present.
    """

    def __init__(self) -> None:
        self._factories: dict[str, Callable[[], Resolver]] = {"lanczos": lambda: lanczos_resolver}

    def register(self, name: str, factory: Callable[[], Resolver]) -> None:
        self._factories[name] = factory

    def has(self, name: str) -> bool:
        return name in self._factories

    def get(self, name: str) -> Resolver:
        factory = self._factories.get(name)
        if factory is None:
            # Never fail the job for a missing model — degrade to the classical fallback.
            factory = self._factories["lanczos"]
        return factory()

    def resolve(self, mode: str) -> tuple[Resolver, str]:
        """Return (resolver, produced_by_label) for a mode; produced_by is 'lanczos' for fallback."""
        spec = spec_for_mode(mode)
        if not self.has(spec.name):
            return self.get("lanczos"), "lanczos"
        return self.get(spec.name), spec.name


registry = ModelRegistry()
