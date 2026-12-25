"""Tests for the hybrid ensemble (multi-family blend) and its registry wiring.

Two layers, following the project's "prove wiring with injected resolvers" methodology:

1. the pure :func:`ensemble_resolver` maths — weighted averaging, normalisation, the
   minimum-members rule and defensive size-snapping — are checked with solid-colour fake
   resolvers, so they need no torch/AI weights at all; and
2. the ``modes`` registry actually composes an available ensemble into a runnable resolver
   and labels it truthfully with the descriptive engine name (Constitution II), verified by
   monkeypatching availability and the per-member builder.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from PIL import Image

from backend.upscale import modes
from backend.upscale.hybrid import ensemble_resolver

pytestmark = pytest.mark.unit


def _solid(color: tuple[int, int, int]):
    def _r(_img: Image.Image, target: tuple[int, int]) -> Image.Image:
        return Image.new("RGB", target, color)

    return _r


def _src(size: tuple[int, int] = (4, 4)) -> Image.Image:
    return Image.new("RGB", size, (10, 20, 30))


def test_equal_weights_average() -> None:
    ens = ensemble_resolver([(_solid((200, 0, 0)), 1.0), (_solid((0, 0, 200)), 1.0)])
    out = ens(_src(), (4, 4))
    assert out.getpixel((1, 1)) == (100, 0, 100)


def test_unequal_weights_are_normalised() -> None:
    # (3,1) normalises to 0.75/0.25, so red 150 / blue 50.
    ens = ensemble_resolver([(_solid((200, 0, 0)), 3.0), (_solid((0, 0, 200)), 1.0)])
    assert ens(_src(), (4, 4)).getpixel((0, 0)) == (150, 0, 50)


def test_requires_at_least_two_members() -> None:
    with pytest.raises(ValueError):
        ensemble_resolver([(_solid((0, 0, 0)), 1.0)])


def test_member_ignoring_target_size_is_snapped() -> None:
    # A member that returns the wrong size must be resized before the weighted sum.
    def small(_img: Image.Image, _t: tuple[int, int]) -> Image.Image:
        return Image.new("RGB", (2, 2), (200, 0, 0))

    ens = ensemble_resolver([(small, 1.0), (_solid((0, 0, 200)), 1.0)])
    out = ens(_src(), (4, 4))
    assert out.size == (4, 4)
    assert out.getpixel((0, 0)) == (100, 0, 100)


def test_ensemble_requires_all_members_available(monkeypatch: pytest.MonkeyPatch) -> None:
    # One member package is not importable -> the whole hybrid is reported unavailable.
    monkeypatch.setitem(modes._ENGINES, "fake_missing", ("no_such_pkg_xyz", "NoSuch_weights"))  # noqa: E501
    monkeypatch.setitem(modes._ENSEMBLES, "ens", (("fake_missing", 1.0), ("lanczos", 1.0)))
    assert modes.engine_available("ens") is False


def test_lanczos_is_always_available() -> None:
    assert modes.engine_available("lanczos") is True


def test_registry_composes_available_ensemble(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        modes,
        "engine_available",
        lambda name, *, models_dir=None: name in {"cnn_sr", "lanczos", "hybrid(cnn_sr+lanczos)"},
    )
    # Inject solid-colour member builders so no torch weights are needed to run the blend.
    monkeypatch.setattr(
        modes,
        "_build_single",
        lambda name, models_dir, fp16: _solid((200, 0, 0)) if name == "cnn_sr" else _solid((0, 0, 200)),
    )

    reg = modes.build_registry()
    assert reg.has("hybrid(cnn_sr+lanczos)")

    resolver, produced_by = modes.resolve_mode("hybrid", registry=reg)
    assert produced_by == "hybrid(cnn_sr+lanczos)"  # truthful, names both members
    assert resolver(_src(), (4, 4)).getpixel((0, 0)) == (100, 0, 100)


def test_unavailable_ensemble_is_not_registered(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(modes, "engine_available", lambda name, *, models_dir=None: False)
    reg = modes.build_registry()
    assert not reg.has("hybrid(cnn_sr+realesrgan_x4plus)")


def test_pathlib_import_used_for_availability_dir(tmp_path: Path) -> None:
    # engine_available accepts an explicit models_dir (used by tests/provisioning checks).
    assert modes.engine_available("lanczos", models_dir=tmp_path) is True
