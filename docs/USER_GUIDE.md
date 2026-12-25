# Image-to-Puzzle Generator — User Guide

Turn **any image** into a high-resolution jigsaw puzzle: it is upscaled to a crisp 4K
master, then cut into a **500 / 1,000 / 10,000-piece** puzzle you can play in the browser
or export for physical printing.

> Quality note: the AI super-resolution modes (`fast` / `balanced` / `best`) reconstruct
> detail — they do not recover detail that was never in the photo. On a machine without a
> GPU or model weights the app still works, using a guaranteed classical (Lanczos)
> upscale, and honestly labels the master `produced_by = "lanczos"`. Any claim that a
> mode "beats bicubic" is gated by the benchmark + human A/B review
> ([docs/ab_review.md](ab_review.md)); until that verdict is recorded, treat it as
> pending, not proven.

---

## 1. Quick start (local, CPU, no external services)

```bash
# 1. Backend (Python 3.11)
pip install -r backend/requirements.txt
uvicorn backend.api.app:app --reload           # http://localhost:8000  (docs at /docs)

# 2. Client (Node 20) — from another terminal
cd client
npm install
npm run dev                                     # opens the Vite dev server
```

The MVP runs the whole pipeline **in-process**: uploads, the job queue, and the A–H
processing stages all live in the single `uvicorn` process, so a laptop with no GPU and no
Redis gives you the full golden path. Redis and separate GPU workers are for scaling out
(see [infra/README.md](../infra/README.md)).

## 2. The five-step flow

1. **Upload** any JPG/PNG/TIFF/WebP (≤ 50 MB). The image is validated by actually decoding
   it (never by file extension), orientation is corrected, and all EXIF/GPS metadata is
   stripped. A very small or low-quality image produces a clear warning rather than a
   silent poor result.
2. **Fit** the photo to the puzzle frame — choose:
   - **Crop-to-fill** — centred (or face/subject-aware) crop that fills the frame exactly;
   - **Pad** — letterbox with a solid or blurred border;
   - **Extend** — keep every pixel and paint the border outward to the frame aspect.
3. **Upscale** to the 4K master (`3840×2160` landscape or `2160×3840` portrait) using the
   selected mode. The result is shown side-by-side with the original for an honest compare.
4. **Cut** — pick a tier (500 / 1,000 / 10,000), a cut style (**classic** tabs, or
   **straight-grid** rectangles) and a **seed**. The same settings always reproduce the
   exact same puzzle.
5. **Play or export** — solve it in the browser, or export print-ready artefacts.

## 3. Playing

Drag pieces onto the board; a piece **snaps** when it is close to its correct neighbour.
Useful tools: an **edge-only filter** (find the border first), a **tray/box** to hold pieces
aside, optional **rotation**, plus **zoom/pan** and a reference preview.

**Keyboard & accessibility** (PRD §11):
- `Tab` cycles which piece has focus; arrow keys nudge the focused piece into place.
- `[` `]` rotate the focused piece (when rotation is enabled); `+` `-` zoom; `r` toggles
  the reference; `e` toggles the edge filter.
- `PageUp` / `PageDown` widen/narrow the **snap tolerance** — loosen it for large pieces,
  tighten it for the 10,000-piece puzzle.
- Piece outlines can be drawn with a **high-contrast** stroke chosen to stand out against
  the board background.

## 4. Exporting for print

From a finished job, `POST /v1/jobs/{id}/export` produces, at your chosen physical size:

| Kind | Format | What you get |
| --- | --- | --- |
| `master` | PNG / JPG | The full-resolution 4K image |
| `cutlines` | SVG / PDF | Vector cut template, one line per edge |
| `print` | PDF | Print-ready sheet with DPI + optional bleed and crop marks |
| `pieces` | ZIP | Every piece as an individual transparent PNG |

Cut lines, the print sheet, and the exported pieces are all derived from **one shared
geometry module**, so a printed cut line always aligns with the image at 100% — there is
no drift between the artefacts.

## 5. Privacy & retention

Every upload, master, tile pyramid and export is **private by default** and lives under a
per-job sandbox. Files are automatically deleted after the retention window (default 30
days, `PUZZLE_RETENTION_DAYS`), and you can delete an upload or a single export
immediately at any time. Metadata (including GPS) is stripped on ingest and never appears
in exported files.

## 6. Common questions

- **"Why does my tiny photo look soft?"** — Upscaling invents plausible detail; the app
  warns you and keeps the honest `produced_by` label rather than pretending recovery happened.
- **"No GPU — is it broken?"** — No. The classical Lanczos fallback always completes and
  produces a valid 4K master; it is simply labelled as the fallback.
- **"I changed the piece count — will it re-upscale?"** — No. Changing tier/cut style/seed
  **reuses the cached master** and only re-runs the cheap geometry step.

## Related

- API surface: [specs/…/contracts/api.md](../specs/001-image-to-puzzle-generator/contracts/api.md)
- Validation evidence: [validation-report.md](validation-report.md)
- Deployment: [../infra/README.md](../infra/README.md) · Model licences: [../models/LICENSES.md](../models/LICENSES.md)
