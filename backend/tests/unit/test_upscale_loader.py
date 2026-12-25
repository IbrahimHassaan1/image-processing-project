"""Unit tests for the model-loader abstraction (T011) — research R3, Constitution II."""

from __future__ import annotations

from PIL import Image

from backend.upscale.loader import (
    ModelRegistry,
    lanczos_resolver,
    registry,
    spec_for_mode,
)


def test_lanczos_resolver_resizes_to_target() -> None:
    img = Image.new("RGB", (10, 10), "blue")
    out = lanczos_resolver(img, (40, 30))
    assert out.size == (40, 30)
    assert out.mode == "RGB"


def test_spec_for_known_ai_mode() -> None:
    spec = spec_for_mode("balanced")
    assert spec.name == "realesrgan_x4plus"
    assert spec.requires_gpu is True
    assert spec.is_fallback is False


def test_spec_for_fallback_mode_is_classical() -> None:
    spec = spec_for_mode("fallback")
    assert spec.name == "lanczos"
    assert spec.requires_gpu is False
    assert spec.is_fallback is True


def test_spec_for_unknown_mode_degrades_to_default_fallback() -> None:
    spec = spec_for_mode("does-not-exist")
    assert spec.is_fallback is True
    assert spec.name == "lanczos"
    # Mode reported is the configured default, not the bogus input.
    assert spec.mode == registry_spec_default()


def registry_spec_default() -> str:
    from backend.config import settings

    return settings.mode.default_mode


def test_registry_resolve_unknown_model_falls_back_to_lanczos() -> None:
    reg = ModelRegistry()
    # 'balanced' maps to realesrgan_x4plus which is NOT registered -> classical fallback.
    resolver, produced_by = reg.resolve("balanced")
    assert produced_by == "lanczos"
    img = Image.new("RGB", (8, 8))
    assert resolver(img, (16, 16)).size == (16, 16)


def test_registry_uses_registered_custom_resolver() -> None:
    reg = ModelRegistry()

    def fake_resolver(img: Image.Image, target: tuple[int, int]) -> Image.Image:
        return img.resize(target, Image.Resampling.NEAREST)

    reg.register("realesrgan_x4plus", lambda: fake_resolver)
    resolver, produced_by = reg.resolve("balanced")
    assert produced_by == "realesrgan_x4plus"
    assert resolver(Image.new("RGB", (4, 4)), (12, 12)).size == (12, 12)


def test_global_registry_has_lanczos_builtin() -> None:
    assert registry.has("lanczos")
    resolver, produced_by = registry.resolve("fallback")
    assert produced_by == "lanczos"
