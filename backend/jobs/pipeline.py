"""Pipeline stage wiring (T024) — registers concrete handlers on the Phase 2 ``StageRegistry``.

A job runs end-to-end: decode/normalise (A) -> analyse + classify (B) -> fit (C) -> optional
pre-clean (D) -> upscale-to-master with the guaranteed fallback (E) -> optional face
enhancement (F) -> store master + tile
pyramid (G) -> cut geometry (H). Intermediate images live in a per-job working dict on the
shared ``JobContext`` (``extras['working']``); the finished puzzle payload is published to
``extras['puzzles']`` for the ``/puzzle`` endpoint. DETAIL (F) is the US4 face pass (T051):
strength 0 keeps the base upscale byte-unchanged; CLEAN (D) is delivered by US2 and only
mutates flagged sources.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from backend.fit.crop import crop_to_fill, target_frame
from backend.fit.extend import extend_to_frame
from backend.fit.pad import pad_to_frame
from backend.ingest.analyse import analyse
from backend.ingest.classify import classify
from backend.ingest.decode import decode_validate
from backend.ingest.normalise import normalise
from backend.jobs.cache import cache_key, digest_bytes
from backend.jobs.models import Job, JobStage
from backend.jobs.tilepyramid import build_tile_pyramid
from backend.jobs.worker import JobContext, StageRegistry
from backend.puzzle.slice import build_puzzle_payload
from backend.upscale.face import enhance_faces
from backend.upscale.pipeline import upscale_to_master
from backend.upscale.preclean import preclean


def _work(ctx: JobContext, job: Job) -> dict[str, Any]:
    working: dict[str, Any] = ctx.extras.setdefault("working", {})
    return working.setdefault(job.id, {})


def stage_decode(job: Job, ctx: JobContext) -> None:
    raw = ctx.extras["raw"][job.settings.upload_id]
    decoded = decode_validate(raw)
    w = _work(ctx, job)
    w["image"] = normalise(decoded.image)


def stage_analyse(job: Job, ctx: JobContext) -> None:
    w = _work(ctx, job)
    report = analyse(w["image"])
    classification = classify(w["image"])
    w["report"] = report
    w["classification"] = classification
    for msg in report.warnings:
        if msg not in job.warnings:
            job.warnings.append(msg)


def stage_fit(job: Job, ctx: JobContext) -> None:
    w = _work(ctx, job)
    img = w["image"]
    frame = target_frame(img.width, img.height)
    if job.settings.fit_option == "pad":
        fit = pad_to_frame(img, frame)
        crop = {"left": 0, "top": 0, "right": fit.width, "bottom": fit.height}
    elif job.settings.fit_option == "extend":
        # FR-007 "extend": keep EVERY source pixel and paint the border out to the
        # frame aspect (previously this silently fell through to crop-fill).
        fit = extend_to_frame(img, frame)
        crop = {"left": 0, "top": 0, "right": fit.width, "bottom": fit.height}
    else:
        fit, box = crop_to_fill(img, frame)
        crop = box.as_dict()
    w["fit"] = fit
    w["frame"] = frame
    w["crop"] = crop


def stage_clean(job: Job, ctx: JobContext) -> None:
    # Optional denoise/deblock (FR-010); a size-preserving no-op on a clean source.
    w = _work(ctx, job)
    w["fit"] = preclean(w["fit"], w["report"])


def stage_upscale(job: Job, ctx: JobContext) -> None:
    w = _work(ctx, job)
    # FR-016 hard guarantee: once a master exists it is never re-produced, even if
    # this stage is somehow re-entered — regeneration only ever resumes at GEOMETRY.
    if "master" in w:
        return

    def _warn(msg: str) -> None:
        if msg not in job.warnings:
            job.warnings.append(msg)

    master, produced_by = upscale_to_master(
        w["fit"], w["frame"], job.settings.mode, on_warning=_warn
    )
    w["master"] = master
    w["produced_by"] = produced_by


def stage_detail(job: Job, ctx: JobContext) -> None:
    """Optional face enhancement (FR-011, T051). Runs AFTER the master exists but
    BEFORE it is stored/labelled, so ``produced_by`` truthfully records the pass.
    strength 0 → exact passthrough; unavailable engine → unchanged + warning."""
    strength = job.settings.face_strength
    if strength <= 0.0:
        return  # cheap, byte-exact no-op — the default path never touches the master
    w = _work(ctx, job)
    if "master" not in w:
        return
    enhanced, applied = enhance_faces(w["master"], strength)
    if applied:
        w["master"] = enhanced
        w["produced_by"] = f"{w['produced_by']}+face"
    else:
        job.warnings.append(
            "Face enhancement was skipped (engine unavailable or no faces detected); "
            "the master is the base upscale."
        )


def stage_store(job: Job, ctx: JobContext) -> None:
    w = _work(ctx, job)
    master = w["master"]
    root = Path(ctx.extras["storage_root"])
    dest_dir = root / "jobs" / job.id
    dest_dir.mkdir(parents=True, exist_ok=True)
    path = dest_dir / "master.png"
    master.save(path, format="PNG")
    job.master_ref = str(path)

    # Best-effort Deep-Zoom pyramid for fast compare/player streaming (FR-011); never fatal.
    pyramid = build_tile_pyramid(path)
    if pyramid is not None:
        w["tile_pyramid_ref"] = str(pyramid)

    raw = ctx.extras["raw"][job.settings.upload_id]
    key = cache_key(image_digest=digest_bytes(raw), crop=w["crop"], mode=job.settings.mode)
    if ctx.cache is not None:
        ctx.cache.put(key, lambda: path)


def stage_geometry(job: Job, ctx: JobContext) -> None:
    w = _work(ctx, job)
    master = w["master"]
    payload = build_puzzle_payload(
        job.id,
        master.width,
        master.height,
        tier=job.settings.tier,
        seed=job.settings.seed,
        style=job.settings.cut_style,
        produced_by=str(w["produced_by"]),
    )
    ctx.extras.setdefault("puzzles", {})[job.id] = payload


def build_stage_registry() -> StageRegistry:
    """Return a registry with the US1 + US2 stage handlers installed."""
    registry = StageRegistry()
    registry.register(JobStage.DECODE, stage_decode)
    registry.register(JobStage.ANALYSE, stage_analyse)
    registry.register(JobStage.FIT, stage_fit)
    registry.register(JobStage.CLEAN, stage_clean)
    registry.register(JobStage.UPSCALE, stage_upscale)
    registry.register(JobStage.DETAIL, stage_detail)
    registry.register(JobStage.STORE, stage_store)
    registry.register(JobStage.GEOMETRY, stage_geometry)
    return registry
