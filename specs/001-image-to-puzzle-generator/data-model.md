# Phase 1 Data Model: Image-to-Puzzle Generator

**Date**: 2026-10-15 | **Spec**: [spec.md](./spec.md) §Key Entities

Entities, key fields, relationships, and validation rules derived from the functional
requirements. Field types are descriptive, not a schema binding.

## Upload

Represents a single accepted image before processing.

| Field | Description | Rules |
| --- | --- | --- |
| id | Unique upload id | Required |
| original_ref | Pointer to stored original bytes | Private; deleted at retention end |
| format | Detected real format | One of JPG/PNG/WebP/HEIC/BMP/TIFF (FR-001) |
| decoded_ok | Whether it decodes as an image | MUST be true; reject otherwise (FR-002) |
| width/height | Pixel dimensions after decode | Any size; guards on max (FR-001, NFR) |
| orientation | EXIF orientation applied | Applied then metadata stripped (FR-003) |
| colour_profile | Normalised working form | sRGB, 8-bit, 3 channels, alpha flattened (FR-004) |
| quality_report | Blur/noise/blockiness/scale estimate | Drives warnings + auto decisions (FR-005) |
| warnings | Low-quality / tiny-input notes | Shown to user (FR-005) |
| created_at | Timestamp | Drives retention timer (FR-024) |

**Validation**: A renamed non-image is rejected (FR-002). Shortest side < 512 px or needed
scale > 8× produces a warning (FR-005).

## Job

A processing request bundling settings and staged progress.

| Field | Description | Rules |
| --- | --- | --- |
| id | Unique job id | Required |
| upload_id | Source upload | References Upload (FR-006) |
| fit_option | crop-fill / pad / extend + params | crop box locked to frame ratio (FR-007) |
| mode | Fast / Balanced / Best (Ultra later) | Selectable, benchmarked (FR-008) |
| face_strength | Face/detail enhancement 0..1 | 0 returns base upscale (FR-011) |
| tier | 500 / 1000 / 10000 | Actual within ±2% (FR-012) |
| cut_style | classic / straight-grid | Both supported (FR-013) |
| seed | Edge randomness seed | Same seed → same puzzle (FR-015) |
| stage | A–H pipeline stage name | Progress reported (FR-023) |
| status | queued/running/done/failed | Failed stage retryable, resumable (FR-023) |
| cache_key | hash(image, crop, mode) | Reused on tier change (FR-016) |
| created_at | Timestamp | Drives retention (FR-024) |

**State transitions**: `queued → running(stage A..H) → done`, `running → failed → running`
(retry without re-upload). Master is produced once; tier/seed regenerate reuses it (FR-016).

## MasterImage

The high-resolution image from which the puzzle is cut and which is exported.

| Field | Description | Rules |
| --- | --- | --- |
| job_id | Owner job | Required |
| width/height | 3840×2160 / 2160×3840 / nearest 4K-area | Exact frame (FR-006) |
| produced_by | ai-model name OR classical-fallback | Fallback labelled (FR-008) |
| tile_pyramid_ref | Deep-zoom tiles for viewing | For fast compare/player (FR-011) |
| before_after_ref | Paired original for compare | Comparison view (FR-011) |

**Validation**: Larger-than-4K inputs downscaled only, no AI (FR-009). No visible tile seams
(FR-008/Constitution IV).

## Puzzle

A master cut into pieces at a tier and style.

| Field | Description | Rules |
| --- | --- | --- |
| job_id | Owner job | Required |
| rows/cols | Grid selection result | Product within ±2% of tier (FR-012) |
| piece_count | Actual pieces | Within ±2% (FR-012) |
| style | classic / straight-grid | FR-013 |
| seed | Reproducibility seed | Deterministic geometry (FR-015) |
| edges[] | One definition per interior edge | Mirrored to neighbour (FR-014) |
| border_flags | Flat outer edges, 4 corners | Exactly four corners (FR-014) |

**Validation**: Full reassembly reproduces the master with zero gaps/overlaps (FR-014,
Constitution I). Same seed → byte-identical geometry (FR-015).

## Piece

A single cut element and its play state.

| Field | Description | Rules |
| --- | --- | --- |
| id | Piece id within puzzle | Required |
| grid_row/col | Home position | Required |
| shape_ref | Mask / atlas region | Clipped from master (FR-018) |
| current_x/y | Live position in player | Draggable (FR-017) |
| rotation | Optional rotate setting | FR-017 |
| group_id | Union-find joined group | Joined pieces move together (FR-017) |
| solved | Placed correctly | Completion at 100% (FR-019) |

## ProgressState

Saved play state for resume.

| Field | Description | Rules |
| --- | --- | --- |
| job_id | Owner puzzle | Required |
| piece_positions | Position + group per piece | Restores exactly (FR-019) |
| elapsed | Timer | Restored (FR-019) |
| saved_at | Timestamp | FR-019 |

## Export

A produced deliverable.

| Field | Description | Rules |
| --- | --- | --- |
| id | Export id | Required |
| kind | master-image / cut-lines / print-pdf / pieces | FR-020/021/022 |
| format | PNG/JPG/SVG/PDF/ZIP | Determined by kind |
| physical_size/DPI | For print layouts | User-chosen size (FR-021) |
| artifact_ref | Stored output file | Private; retention-deleted (FR-024) |

## Relationships

- Upload `1 ─ < N` Job (a re-run creates a new job reusing the upload).
- Job `1 ─ 1` MasterImage; Job `1 ─ < N` Puzzle (one per tier/seed regeneration).
- Puzzle `1 ─ N` Piece; Piece `N ─ 1` group via ProgressState union-find.
- Job `1 ─ N` Export.
