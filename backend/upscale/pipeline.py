"""Upscale-to-master pipeline (T019, extended by US2 T030/T031/T032/T033).

Turns a fitted image into the exact 4K master frame. The path taken depends on what is
actually available on the worker:

* **No AI engine / GPU (offline, the guaranteed path)** — a single classical Lanczos resize
  straight to the frame, labelled ``produced_by="lanczos"`` (Constitution II, FR-019). One
  resize is optimal for a classical resample, so multi-pass/tiling are skipped here.
* **AI engine present** — apply the R4 multi-pass plan (1/2/3 4x passes, none if the source
  already covers the frame), each pass run through the R5 tiled, feathered, OOM-shrinking
  inference so any image fits the GPU budget, then a final Lanczos snap to the exact frame.

``on_warning`` lets the caller surface the R4 "heavy upscaling invents detail" warning onto
the job. Signature is unchanged from US1 so the stage wiring is stable.
"""

from __future__ import annotations

from collections.abc import Callable

from PIL import Image

from backend.upscale import multipass
from backend.upscale.fallback import fallback_to_master
from backend.upscale.modes import model_available, resolve_mode
from backend.upscale.tiles import tiled_upscale

# Final resample used to snap the master to the exact frame (Constitution II fallback).
_FINAL_RESAMPLE = Image.Resampling.LANCZOS


def upscale_to_master(
    img: Image.Image,
    frame: tuple[int, int],
    mode: str = "balanced",
    *,
    on_warning: Callable[[str], None] | None = None,
    fp16: bool | None = None,
) -> tuple[Image.Image, str]:
    """Return (master at exact ``frame`` size, produced_by label).

    ``produced_by`` is the model name when an AI engine ran, else ``"lanczos"``.
    """
    # Resolve the plan once — it drives both the classical and AI branches.
    plan = multipass.plan_for_source(img.width, img.height, frame)
    if plan.warn and on_warning is not None:
        on_warning(
            f"Source must be enlarged about {plan.scale:.1f}x; heavy upscaling reconstructs "
            "detail and may look soft."
        )

    if not model_available(mode):
        # Guaranteed classical fallback — always produces an exact master.
        return fallback_to_master(img, frame, kind="lanczos")

    resolver, produced_by = resolve_mode(mode)
    # Already covers the frame: downscale only, no reconstruction (FR-009).
    if not plan.use_ai:
        return img.resize(frame, _FINAL_RESAMPLE), produced_by

    from backend.config import settings

    use_fp16 = settings.upscale.use_fp16 if fp16 is None else fp16
    current = img
    try:
        for factor in plan.passes:

            def _tile_sr(tile: Image.Image, _f: int = factor) -> Image.Image:
                return resolver(tile, (tile.width * _f, tile.height * _f))

            current = tiled_upscale(
                current,
                _tile_sr,
                factor,
                fp16=use_fp16,
            )
    except Exception as exc:  # noqa: BLE001 - model load/VRAM/runtime failure must never fail the job
        # Constitution II: a detection said the engine was available, but building or
        # running it failed. Degrade to the truthful classical path and say so, rather
        # than crashing the job or mislabelling the result as an AI upscale.
        if on_warning is not None:
            on_warning(
                f"AI engine '{produced_by}' was unavailable at run time ({exc.__class__.__name__}); "
                "fell back to classical Lanczos."
            )
        return fallback_to_master(img, frame, kind="lanczos")
    if current.size != frame:
        current = current.resize(frame, _FINAL_RESAMPLE)
    return current, produced_by
