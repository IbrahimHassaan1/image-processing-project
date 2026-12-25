# Implementation Plan: Image-to-Puzzle Generator

**Branch**: `001-image-to-puzzle-generator` | **Date**: 2026-10-15 | **Spec**: [spec.md](./spec.md)

**Input**: Feature specification from `/specs/001-image-to-puzzle-generator/spec.md`

## Summary

Accept any user image, normalise and fit it to a 4K frame, upscale it to a 3840×2160
master with AI super-resolution (classical fallback), then cut it into a 500 / 1,000 /
10,000-piece jigsaw that is playable in an interactive client and exportable as a master
image, cut-line template, and print PDF. The pipeline runs as a queue-backed job service;
heavy GPU stages are tiled and cached so a tier change reuses the master. The approach
follows the PRD's recommended stack (Python/PyTorch + ONNX, FastAPI, a job queue, libvips
image I/O) and a single MVP client.

## Technical Context

**Language/Version**: Python 3.11 (model runtime + API); TypeScript for the web MVP client

**Primary Dependencies**: PyTorch (FP16) + ONNX Runtime; FastAPI; Celery/RQ + Redis (job
queue); Pillow, OpenCV, pyvips (libvips); Real-ESRGAN (x4plus + compact) for Balanced/Fast,
HAT/SwinIR for Best; GFPGAN/CodeFormer face pass; RetinaFace/YuNet face detection;
Faster R-CNN/Mask R-CNN or YOLO + U²-Net for smart crop; LaMa for smart extend (R3);
pyiqa (NIQE/MUSIQ/CLIP-IQA), LPIPS for evaluation

**Storage**: Local disk for MVP (uploads, masters, tile pyramids, exports); S3-compatible later

**Testing**: pytest for pipeline/geometry unit + integration tests; automated reassembly and
edge-match tests; benchmark harness (PSNR/SSIM/LPIPS/NIQE); device FPS/memory profiling

**Target Platform**: GPU worker (Linux) for enhancement; modern desktop + mobile browsers for
the web client; mid-range hardware must hold ≥30 FPS at 10,000 pieces

**Project Type**: Queue-backed processing service (web-service) with a rich-interactive client

**Performance Goals**: Master <30 s GPU / <3 min CPU fallback; puzzle gen <10 s (500/1,000),
<60 s (10,000); 60/60/≥30 FPS at 500/1,000/10,000; piece count within ±2% of tier

**Constraints**: Tiled inference 256–512 px with 16–32 px overlap; no OOM on a 6 GB GPU; hard
per-job time limits; CPU fallback path; result cache by hash(image, crop, mode); decompression-
bomb and size/dimension guards; private-by-default with retention deletion; metadata stripped

**Scale/Scope**: Single-image jobs (no batch in v1); three tiers; two cut styles; MVP + R2
feature set defined in the PRD release plan (~95 person-days for R1+R2, ~25 for R3)

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

- **I. Puzzle geometry correctness** — PASS. Grid selection targets ±2% with near-square
  cells; edges stored once and mirrored; reassembly + edge-match automated tests are planned
  (T4.5). Gate holds.
- **II. Quality-first upscaling** — PASS. Multi-pass rule ends with Lanczos to exact 4K;
  conservative default strength, face strength slider, and classical fallback are required;
  benchmark must beat bicubic on LPIPS + a no-reference metric with human A/B.
- **III. Determinism & reproducibility** — PASS. Seeded edge generator, byte-identical
  reassembly for a seed, cache by hash(image, crop, mode), resumable stages.
- **IV. Performance budgets** — PASS (risk R4/R5 tracked). Tiled inference + OOM reduction,
  atlas/LOD/culling rendering, queue + caching. Early 10,000-piece render prototype required.
- **V. Safe & private ingestion** — PASS. Decode-based validation, size/dimension limits,
  EXIF applied + metadata stripped, retention deletion, honest low-quality warnings.

**Technology baseline (Constitution "Constraints")**: matches PRD recommended stack; MVP picks
one client. No unjustified complexity → Complexity Tracking not required.

**Post-Phase-1 re-check**: PASS. Design artifacts (data-model, contracts, quickstart) preserve
all five gates; no new principle violations introduced.

## Project Structure

### Documentation (this feature)

```text
specs/001-image-to-puzzle-generator/
├── plan.md              # This file
├── research.md          # Phase 0 output
├── data-model.md        # Phase 1 output
├── quickstart.md        # Phase 1 output
├── contracts/           # Phase 1 output (job API + puzzle geometry schema)
│   ├── api.md
│   └── puzzle-schema.md
└── tasks.md             # Phase 2 output (/speckit-tasks - NOT created here)
```

### Source Code (repository root)

```text
backend/
├── api/                 # FastAPI app: uploads, jobs, status, master, puzzle, export
├── ingest/              # Decode, EXIF, colour/alpha normalise, validation, analyser
├── fit/                 # Crop-to-fill, padding, smart-crop (faces/subjects), extend
├── upscale/             # Model loader abstraction, multi-pass, tiled inference,
│                        #   pre-clean, face/detail pass, classical fallback
├── puzzle/              # Grid selection, seeded Bezier edges, masks/slicing,
│                        #   straight-grid, face-aware cut costs, difficulty
├── export/              # Master PNG/JPG, SVG/PDF cut lines, print PDF, piece zip
├── jobs/                # Job model, queue workers, progress, caching, retention
└── tests/               # unit / integration / reassembly / benchmarks

client/                  # MVP web client (React + PixiJS) — or Flutter (decision D1)
├── flow/                # 5-step wizard: upload, fit, enhance, cut, play/export
├── player/              # Canvas/WebGL renderer, drag/snap, union-find groups, LOD
└── tests/

models/                  # Weights + licence notes (tracked, not committed binaries)
infra/                   # GPU worker, Redis, storage config
```

**Structure Decision**: A backend processing service (Python) plus one interactive client.
Client defaults to web (React + PixiJS) for the strongest 10,000-piece WebGL rendering; the
Flutter alternative stays open as decision D1. The puzzle engine and model layer are shared
and independent of the chosen client, per the PRD.

## Complexity Tracking

> No constitution violations requiring justification — section intentionally left empty.
