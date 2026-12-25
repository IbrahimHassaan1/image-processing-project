# Phase 0 Research: Image-to-Puzzle Generator

**Date**: 2026-10-15 | **Plan**: [plan.md](./plan.md)

All Technical Context unknowns from the PRD "Open Decisions" (D1–D6) are resolved here with a
decision, rationale, and alternatives. Remaining genuinely open product choices are flagged for
the owner but carry a working default so planning proceeds.

## R1. MVP client surface (Decision D1 / Q4)

- **Decision**: Web client (React + PixiJS, WebGL) is the MVP default.
- **Rationale**: Strongest option for 10,000-piece rendering (Constitution IV), broadest device
  reach without app-store lead time, and shared backend regardless of client.
- **Alternatives considered**: Flutter (Flame/CustomPainter) — good canvas app, chosen later if
  mobile/desktop-first is preferred; desktop-only — rejected, slower to distribute.
- **Owner follow-up**: Confirm web-first vs mobile-first. Puzzle engine and model layer are
  unaffected, so this can be deferred without blocking backend tasks.

## R2. Enhancement compute location (Decision D2 / Q5)

- **Decision**: Server-side GPU with a CPU classical fallback path.
- **Rationale**: Meets <30 s GPU master budget (Constitution IV); on-device GPU is not
  guaranteed on user hardware. Fallback keeps jobs completing (Principle II).
- **Alternatives**: On-device (privacy/no-server benefit) — rejected for MVP due to inconsistent
  hardware; hybrid — deferred to a later release.

## R3. Super-resolution model per mode (PRD §8.2)

- **Decision**: Fast = Real-ESRGAN compact; Balanced (default) = Real-ESRGAN x4plus; Best =
  HAT/SwinIR real-world weights; Illustration = Real-ESRGAN anime/waifu2x; Ultra (R3) =
  SUPIR/DiffBIR server-only. Classical Lanczos/bicubic is the universal fallback.
- **Rationale**: Matches perceptual-vs-speed targets; GAN degradation pipeline suits real-world
  photos; transformer models give faithful structure for quality-focused mode.
- **Alternatives**: Single model for all modes — rejected (fails Fast vs Best budgets).
- **Constraint**: Every model passes licence review (task T0.3) before use; commercial-use
  restrictions block shipping without sign-off.

## R4. Multi-pass scaling rule (PRD §7.2)

- **Decision**: Compute `scale = max(3840/w, 2160/h)` after crop; ≤1.0 → downscale only (no AI);
  (1,4] → one 4× pass; (4,16] → two passes; (16,∞] → three passes max + strong warning; always
  finish with Lanczos to the exact frame.
- **Rationale**: Bounds compute and quality; guarantees exact 4K output (FR-006/BR-12).
- **Alternatives**: Single arbitrary-scale pass — rejected for memory/quality on extreme ratios.

## R5. Tiled inference & seam control (PRD §6.2)

- **Decision**: 256–512 px tiles, 16–32 px overlap, feathered blending, FP16, auto tile-size
  reduction on OOM.
- **Rationale**: Fits any image in a 6 GB GPU and prevents visible seams (FR-15, Risk R7).
- **Alternatives**: Whole-image inference — rejected (OOM on large masters).

## R6. Grid selection & edge geometry (PRD §9.1–9.3)

- **Decision**: `cols = round(sqrt(N·W/H))`, `rows = round(N/cols)`; search nearby pairs to
  minimise |cols·rows − N|/N plus cell-aspect error; reject beyond ±2%. Interior edges are cubic
  Bézier tab/blank from a seeded RNG; each edge stored once and mirrored to its neighbour;
  border flat with four corners; straight-grid supported.
- **Rationale**: Guarantees ±2% count and gap-free, deterministic reassembly (Constitution I/III).
- **Alternatives**: Independent per-edge curves — rejected (produces gaps/overlaps).
- **Reference**: Draradech/jigsaw edge approach.

## R7. 10,000-piece performance (PRD §9.3–9.4, Risk R4)

- **Decision**: Render pieces as clipped regions of the master via a texture atlas / tile pyramid
  (Deep Zoom) rather than thousands of textures; LOD + culling; union-find groups; spatial hashing
  for snap checks. An early render prototype is scheduled in Sprint 4.
- **Rationale**: Meets ≥30 FPS on mid-range hardware (Constitution IV).
- **Alternatives**: One texture per piece — rejected (memory/draw-call blowup at 10,000).

## R8. The 10,000-at-4K caveat (Decision D4 / Q3, Risk R3)

- **Decision**: Baseline uses the 4K master for all tiers; an optional higher-resolution master
  for the 10,000 tier is deferred to R3.
- **Rationale**: ~29 px pieces are fine on screen; print softness is a known, mitigated risk.
- **Alternatives**: Always 8K master — rejected for MVP (cost, out-of-scope above-4K).

## R9. Smart crop & piece-aware cuts (PRD §8.3–8.4)

- **Decision**: MVP crop is manual crop-to-fill + padding. R2 adds face detection (RetinaFace/
  YuNet) for smart-crop suggestions; R3 adds subject masks (Mask R-CNN/SAM or U²-Net) and
  face-aware cut costs (avoid cutting through faces).
- **Rationale**: Detection/segmentation models (R-CNN family) are for cropping/cut intelligence,
  not resolution; staged to protect the MVP timeline.
- **Alternatives**: Detection in MVP — rejected (scope/risk); none — rejected (weakens US flow).

## R10. Open decisions carried forward

- **D3 (print core vs add-on)**: Default — export MVP = master PNG/JPG; SVG/PDF cut lines and
  print PDF in R2. Owner to confirm if print must be in MVP.
- **D5 (accounts/monetization)**: Out of scope for this feature; anonymous jobs with retention.
- **D6 (tier meaning)**: Confirmed as 500 / 1,000 / 10,000 (Assumption A1).
