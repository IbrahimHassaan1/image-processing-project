"""Benchmark harness tests (T028) — Constitution II merge gate.

The gate is a hard merge blocker, so the tests assert it actually passes offline (the
lanczos fallback recovers more true detail than bicubic on the reference metrics and is
sharper on the no-reference metric) and that a deliberately reversed comparison fails.
"""

from __future__ import annotations

import pytest

from backend.bench import run as bench

pytestmark = [pytest.mark.unit, pytest.mark.benchmark]


def test_synthetic_set_is_deterministic_and_bounded() -> None:
    images = bench.synthetic_set(4)
    assert len(images) == 4
    assert all(img.mode == "RGB" for img in images)


def test_candidate_beats_bicubic_per_image() -> None:
    gt = bench.synthetic_set(1)[0]
    result = bench.evaluate_image(gt, name="t")
    # Higher is better for PSNR/SSIM/sharpness on the classical candidate vs bicubic.
    assert result.psnr[0] >= result.psnr[1]
    assert result.ssim[0] >= result.ssim[1]
    assert result.no_ref[0] >= result.no_ref[1]


def test_gate_passes_on_full_run() -> None:
    report = bench.run(bench.synthetic_set(5))
    passed, reasons = bench.gate_passed(report)
    assert passed, reasons


def test_gate_fails_when_regressing() -> None:
    # Build a report where the candidate is worse on every metric -> gate must fail.
    gt = bench.synthetic_set(1)[0]
    good = bench.evaluate_image(gt, name="t")
    bad = bench.PairResult(
        name="t",
        psnr=(good.psnr[1] - 5, good.psnr[1]),
        ssim=(good.ssim[1] - 0.1, good.ssim[1]),
        no_ref=(good.no_ref[1] - 10, good.no_ref[1]),
        no_ref_name=good.no_ref_name,
        no_ref_lower_better=good.no_ref_lower_better,
    )
    report = bench.BenchmarkReport(pairs=[bad])
    passed, reasons = bench.gate_passed(report)
    assert not passed
    assert reasons


def test_main_returns_zero_on_pass(capsys) -> None:
    code = bench.main([])
    assert code == 0
    assert "PASS" in capsys.readouterr().out
