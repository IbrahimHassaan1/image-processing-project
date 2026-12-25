"""Upscale engine integration tests — research R3, Constitution II.

These prove the *wiring* around the real Real-ESRGAN loader without needing a GPU or
weights on the CI box:

* the pipeline's AI branch is genuinely consumed (a non-lanczos ``produced_by`` reaches
  the caller and the master hits the exact frame);
* a model that fails to load/run degrades to the truthful classical path instead of
  crashing the job or mislabelling the result (Constitution II);
* the engine loader exposes the supported checkpoints and fails fast when weights are
  absent, while keeping heavy imports lazy (registry build stays side-effect-free).
"""

from __future__ import annotations

from pathlib import Path

import pytest
from PIL import Image

from backend.upscale import modes, pipeline
from backend.upscale.realesrgan_engine import SUPPORTED_ENGINES, make_resolver, weights_present


def _img(size=(100, 100)) -> Image.Image:
    return Image.new("RGB", size, "darkred")


def test_ai_branch_is_consumed_and_labelled(monkeypatch: pytest.MonkeyPatch) -> None:
    def fake_resolver(img: Image.Image, target: tuple[int, int]) -> Image.Image:
        return img.resize(target, Image.Resampling.NEAREST)

    monkeypatch.setattr(pipeline, "model_available", lambda _mode: True)
    monkeypatch.setattr(pipeline, "resolve_mode", lambda _mode: (fake_resolver, "realesrgan_x4plus"))

    master, produced_by = pipeline.upscale_to_master(_img(), (400, 400), mode="balanced")

    assert produced_by == "realesrgan_x4plus"  # NOT mislabelled as lanczos
    assert master.size == (400, 400)


def test_model_runtime_error_degrades_to_lanczos(monkeypatch: pytest.MonkeyPatch) -> None:
    def boom(_img: Image.Image, _target: tuple[int, int]) -> Image.Image:
        raise RuntimeError("CUDA out of memory")

    warnings: list[str] = []
    monkeypatch.setattr(pipeline, "model_available", lambda _mode: True)
    monkeypatch.setattr(pipeline, "resolve_mode", lambda _mode: (boom, "realesrgan_x4plus"))

    master, produced_by = pipeline.upscale_to_master(
        _img(), (400, 400), mode="balanced", on_warning=warnings.append
    )

    assert produced_by == "lanczos"  # honest fallback label, never claims the failed AI pass
    assert master.size == (400, 400)
    assert any("Lanczos" in w for w in warnings)


def test_supported_engines_cover_the_realesrgan_family() -> None:
    assert set(SUPPORTED_ENGINES) == {"realesrgan_x4plus", "realesrgan_anime", "realesrgan_compact"}


def test_weights_present_and_make_resolver_fail_fast_without_files(tmp_path: Path) -> None:
    assert weights_present("realesrgan_x4plus", tmp_path) is False
    with pytest.raises(FileNotFoundError):
        make_resolver("realesrgan_x4plus", models_dir=tmp_path)
    # Dropping the checkpoint makes the pure (no-import) detection flip true.
    (tmp_path / "RealESRGAN_x4plus.pth").write_bytes(b"x")
    assert weights_present("realesrgan_x4plus", tmp_path) is True


def test_make_resolver_rejects_unknown_engine() -> None:
    with pytest.raises(KeyError):
        make_resolver("not-a-real-engine")


def test_registry_registers_real_factory_for_supported_engine(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # When an engine is available, build_registry must register a factory (not the stub)
    # for the Real-ESRGAN family, without importing torch at registry-build time.
    monkeypatch.setattr(modes, "engine_available", lambda name, **_kw: name == "realesrgan_x4plus")
    reg = modes.build_registry()
    assert reg.has("realesrgan_x4plus")
    assert not reg.has("realesrgan_anime")  # unavailable -> left unregistered -> falls back
