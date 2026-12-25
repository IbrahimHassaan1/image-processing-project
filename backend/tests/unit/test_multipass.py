"""Multi-pass scaling rule tests (T030) — research R4, FR-006/008/009.

Covers the four scale bands and the "downscale-only, no AI" rule for large sources, plus
the strong warning beyond the double-pass ceiling.
"""

from __future__ import annotations

import pytest

from backend.config import MASTER_LANDSCAPE
from backend.upscale.multipass import PASS_FACTOR, needed_scale, plan, plan_for_source


def test_needed_scale_is_the_cover_factor() -> None:
    # A 960x540 source needs exactly 4x to cover 3840x2160.
    assert needed_scale(960, 540) == pytest.approx(4.0)


def test_downscale_only_disables_ai() -> None:
    # A 4K-and-above source covers the frame: reduce, reconstruct nothing (FR-009).
    p = plan(0.5)
    assert p.use_ai is False
    assert p.passes == ()
    assert p.warn is False


def test_single_band_one_pass() -> None:
    p = plan(2.0)
    assert p.use_ai is True
    assert p.passes == (PASS_FACTOR,)
    assert p.warn is False


def test_double_band_two_passes() -> None:
    p = plan(8.0)
    assert p.passes == (PASS_FACTOR, PASS_FACTOR)
    assert p.warn is False


def test_triple_band_three_passes_with_warning() -> None:
    p = plan(40.0)
    assert p.passes == (PASS_FACTOR, PASS_FACTOR, PASS_FACTOR)
    assert p.warn is True  # >16x must warn the user


def test_band_boundaries_are_inclusive_lower() -> None:
    assert len(plan(4.0).passes) == 1
    assert len(plan(4.0001).passes) == 2
    assert len(plan(16.0).passes) == 2
    assert len(plan(16.0001).passes) == 3
    assert plan(16.0001).warn is True


def test_plan_for_source_uses_frame() -> None:
    p = plan_for_source(480, 270, MASTER_LANDSCAPE)
    assert p.scale == pytest.approx(8.0)
    assert p.pass_count == 2


def test_needed_scale_rejects_bad_dims() -> None:
    with pytest.raises(ValueError):
        needed_scale(0, 100)
