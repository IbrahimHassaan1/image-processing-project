"""Multi-pass scaling rule (T030) — research R4, FR-006/008/009, Constitution II.

Given the scale needed to reach the 4K master frame, decide *how* to get there:

* ``scale <= 1.0`` -> downscale only, **no AI** (FR-009: larger-than-4K inputs are
  reduced, never reconstructed);
* ``1 < scale <= 4`` -> a single 4x pass;
* ``4 < scale <= 16`` -> two passes;
* ``scale > 16`` -> three passes **max** plus a strong warning (heavy upscaling invents
  detail).

Every plan finishes with a Lanczos snap to the exact frame so the master is always
3840x2160 / 2160x3840 regardless of the model's integer scale factors (Constitution II).

The planner is pure (no image work) so the thresholds are unit-testable in isolation and
the classical fallback short-circuits multi-pass entirely (one resize is optimal).
"""

from __future__ import annotations

from dataclasses import dataclass

from backend.config import MASTER_LANDSCAPE, settings

# Fixed per-pass magnification used by the SR models (Real-ESRGAN/HAT are 4x-native).
PASS_FACTOR = 4


@dataclass(frozen=True)
class PassPlan:
    """A concrete instruction set for reaching the master frame from a source size."""

    scale: float
    passes: tuple[int, ...]
    use_ai: bool
    warn: bool

    @property
    def pass_count(self) -> int:
        return len(self.passes)


def needed_scale(width: int, height: int, frame: tuple[int, int] = MASTER_LANDSCAPE) -> float:
    """Linear factor required to cover ``frame`` from a ``width x height`` source (R4)."""
    if width <= 0 or height <= 0:
        raise ValueError("source dimensions must be positive")
    frame_w, frame_h = frame
    return max(frame_w / width, frame_h / height)


def plan(scale: float, *, cfg=settings.upscale) -> PassPlan:
    """Map a needed ``scale`` onto the multi-pass rule (research R4)."""
    if scale <= 1.0:
        # Already covers the frame: downscale only, no reconstruction.
        return PassPlan(scale=scale, passes=(), use_ai=False, warn=False)

    max_count = cfg.pass_max_count
    if scale <= cfg.pass_max_scale_single:
        count = 1
    elif scale <= cfg.pass_max_scale_double:
        count = 2
    else:
        count = max_count
    passes = tuple([PASS_FACTOR] * count)
    # Beyond the double-pass ceiling we are heavily inventing detail -> warn the user.
    warn = scale > cfg.pass_max_scale_double
    return PassPlan(scale=scale, passes=passes, use_ai=True, warn=warn)


def plan_for_source(width: int, height: int, frame: tuple[int, int] = MASTER_LANDSCAPE) -> PassPlan:
    """Convenience: compute the scale from a source size, then plan the passes."""
    return plan(needed_scale(width, height, frame))
