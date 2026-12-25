<!--
Sync Impact Report
Version change: (unratified template) -> 1.0.0 (initial ratification)
Modified principles: n/a (first concrete version)
Added sections: Core Principles I-V, Constraints & Technology Baseline,
  Development Workflow & Quality Gates, Governance
Removed sections: none
Follow-up TODOs: none - all placeholders resolved from BRD v1.0 / PRD v1.0
Note: this report is scratch material for review and may be deleted before commit.
-->

# Image-to-Puzzle Generator Constitution

## Core Principles

### I. Correctness of Puzzle Geometry (NON-NEGOTIABLE)
Every generated puzzle MUST satisfy exact geometric guarantees: piece count
within ±2% of the chosen tier (500 / 1,000 / 10,000), border pieces flat on the
outer edge with exactly four corners, and neighbouring edges that interlock with
zero gaps or overlaps. A cut is defined once and mirrored to its neighbour so a
full reassembly is pixel-identical to the master. Reassembly and edge-match tests
MUST pass before any geometry change is merged.

### II. Quality-First Upscaling
The 4K master MUST be perceptibly better than a plain bicubic/Lanczos resize on
the agreed benchmark set (LPIPS plus a no-reference metric). Super-resolution MUST
default to conservative behaviour that avoids hallucinated faces or text; a user
strength control and a classical (Lanczos/bicubic) fallback are mandatory. When the
model or GPU is unavailable, the job MUST still complete and label itself as fallback.

### III. Determinism and Reproducibility
Puzzle generation MUST be reproducible from a seed: the same (image, crop, tier,
style, seed) MUST yield byte-identical geometry. Results MUST be cacheable by hash of
(image, crop, mode) so a tier change or re-export never repeats the upscale. Any
user-facing pipeline step MUST be resumable so a failed stage does not discard
earlier work.

### IV. Performance Budgets (Test-Enforced)
Long-running work MUST meet documented budgets: 4K upscale under 30 s on GPU
(under 3 min CPU fallback); puzzle generation under 10 s at 500/1,000 pieces and
under 60 s at 10,000; the player at 60 FPS for 500/1,000 and ≥30 FPS at 10,000 on
mid-range hardware. Inference MUST be tiled with overlap blending to bound memory,
and rendering MUST use level-of-detail plus culling for large tiers.

### V. Safe and Private Ingestion by Default
Uploads MUST be validated by decoding, never by file extension, with enforced size
and dimension limits (decompression-bomb guard). EXIF orientation MUST be applied
and metadata (including GPS) MUST be stripped. Images are private by default and
MUST be deleted after a defined retention period. Extremely small or low-quality
inputs MUST produce a clear, honest warning rather than a silent poor result.

## Constraints & Technology Baseline

The pipeline is model-driven image processing; the following baseline MUST be
respected unless a plan justifies a change:

- Runtime: Python with PyTorch (FP16); ONNX Runtime for lightweight models.
- API/jobs: FastAPI; queue-based long-running GPU work (Celery/RQ + Redis, or an
  in-process queue for MVP) so concurrent users do not block each other.
- Image I/O: Pillow, OpenCV, and pyvips (libvips) for very large images.
- Client: one chosen MVP surface (Flutter or web + PixiJS); the model layer and
  puzzle engine are shared regardless of client.
- Every model MUST pass a licence review before use, and any model with a
  commercial-use restriction MUST NOT be shipped without explicit sign-off.
- 4K means 3840×2160 (landscape) or 2160×3840 (portrait); square/odd ratios use the
  closest 4K-area frame. Super-resolution reconstructs plausible detail and MUST
  never be described as recovering information that was never captured.

## Development Workflow & Quality Gates

- Test-first: benchmark harness (PSNR/SSIM/LPIPS/NIQE) and automated puzzle tests
  (piece-count accuracy, edge-match, reassembly) are established in setup before
  feature work and MUST run in CI.
- Every change touching upscaling quality, geometry, or the player MUST include a
  corresponding test or benchmark result; quality regressions block merge.
- Human A/B review against bicubic is required for GAN-based output because PSNR
  alone favours smooth results.
- Dependencies are pinned; model weights and licences are tracked; each release
  (R1 MVP, R2, R3) maps to an explicit, reviewable scope.

## Governance

This constitution supersedes ad-hoc practices. Amendments require: (1) a proposed
diff to this file, (2) review by the product owner (Ibrahim), (3) a semantic version
bump per the policy below, and (4) a migration/verification note for any principle
that changes enforcement. Version policy: MAJOR for backward-incompatible removal or
redefinition of a principle; MINOR for adding or materially expanding guidance; PATCH
for clarifications and non-semantic edits. Compliance is reviewed at each PR and
release gate; unjustified complexity MUST be reduced or removed.

**Version**: 1.0.0 | **Ratified**: 2026-10-15 | **Last Amended**: 2026-10-15
