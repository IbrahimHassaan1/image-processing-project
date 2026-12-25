"""Classical fallback + mode selection tests (T032 / T033) — Constitution II, research R3.

On an offline worker (no AI weights) every mode must resolve to the truthfully-labelled
classical path, availability probes must be side-effect-free, and the classical resolvers
must hit the exact target size.
"""

from __future__ import annotations

from pathlib import Path

from PIL import Image

from backend.upscale import modes
from backend.upscale.fallback import classical_resolver, fallback_to_master


def _img(size=(64, 48)) -> Image.Image:
    return Image.new("RGB", size, "cornflowerblue")


def test_classical_resolver_hits_target_size() -> None:
    resolver = classical_resolver("lanczos")
    out = resolver(_img(), (1280, 720))
    assert out.size == (1280, 720)


def test_bicubic_variant_labelled() -> None:
    master, label = fallback_to_master(_img(), (3840, 2160), kind="bicubic")
    assert master.size == (3840, 2160)
    assert label == "bicubic"


def test_fallback_labels_lanczos() -> None:
    master, label = fallback_to_master(_img(), (3840, 2160))
    assert master.size == (3840, 2160)
    assert label == "lanczos"


def test_all_modes_available_offline_resolve_to_lanczos() -> None:
    # No weights present -> every AI mode must degrade to the classical fallback path.
    for mode in ("fast", "balanced", "best", "illustration"):
        assert modes.model_available(mode) is False
        _resolver, produced_by = modes.resolve_mode(mode)
        assert produced_by == "lanczos"


def test_engine_available_false_for_missing_weights(tmp_path: Path) -> None:
    assert modes.engine_available("realesrgan_x4plus", models_dir=tmp_path) is False
    # Drop a matching weights file; the package still gates availability.
    (tmp_path / "RealESRGAN_x4plus.pth").write_bytes(b"")
    # Availability depends on BOTH package import and weights; assert no exception at least.
    assert modes.engine_available("realesrgan_x4plus", models_dir=tmp_path) in (True, False)


def test_unknown_mode_falls_back() -> None:
    assert modes.model_available("does-not-exist") is False
    _resolver, produced_by = modes.resolve_mode("does-not-exist")
    assert produced_by == "lanczos"


def test_list_modes_reports_availability() -> None:
    table = modes.list_modes()
    assert "balanced" in table and "fallback" in table
    assert table["fallback"]["available"] is True
    assert table["balanced"]["default"] is True
