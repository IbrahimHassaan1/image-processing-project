"""Smoke tests for Phase 1 setup: configuration wiring and constitution constants.

These assert the scaffold is importable and that key constitution/plan limits are
encoded (±2% tier tolerance, three tiers, 4K frame, 50 MB upload default). They do
not require heavy model deps — stdlib + config only.
"""

from __future__ import annotations

import pytest

from backend import config


def test_piece_tiers_match_assumption_a1() -> None:
    assert config.PIECE_TIERS == (500, 1000, 10000)


def test_tier_tolerance_is_two_percent() -> None:
    assert pytest.approx(0.02) == config.TIER_TOLERANCE


def test_master_frame_is_4k() -> None:
    assert config.MASTER_LANDSCAPE == (3840, 2160)
    assert config.MASTER_PORTRAIT == (2160, 3840)


@pytest.mark.unit
def test_upload_default_size_50mb() -> None:
    assert config.settings.ingest.max_file_bytes == 50 * 1024 * 1024


@pytest.mark.unit
def test_default_mode_is_balanced() -> None:
    assert config.settings.mode.default_mode == "balanced"
    assert config.settings.mode.modes["fallback"] == "lanczos"
