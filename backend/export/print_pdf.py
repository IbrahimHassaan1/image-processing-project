"""Print-ready PDF export (T054) — FR-021, PRD FR-35.

One page carrying the master image plus the cut guides over it, at the chosen
resolution and physical size:

* page size = master pixels at ``dpi`` (px / dpi = inches) + ``bleed_in`` on every
  side; the image is placed inside the bleed line and the cut guides are drawn over
  the exact same rect, so lines align with the printed image at 100 %;
* ``bleed_in`` > 0 additionally prints the bleed area fill and corner crop marks —
  what a print shop trims to;
* the vector cut lines stay vectors (not rasterised), so they print crisp at any
  printer resolution.
"""

from __future__ import annotations

from collections.abc import Mapping
from pathlib import Path
from typing import Any

from PIL import Image

from backend.export.cutlines import PT_PER_INCH, _paths, _pdf_path

NATURAL_DPI = 300.0  # print-ready default resolution when the caller expresses no choice


def export_print_pdf(
    master: Image.Image | str | Path,
    payload: Mapping[str, Any],
    dest: str | Path,
    *,
    dpi: float = NATURAL_DPI,
    bleed_in: float = 0.0,
    cut_guides: bool = True,
) -> Path:
    """Write the print-ready PDF (image + cut guides) and return the written path."""
    from reportlab.lib.utils import ImageReader
    from reportlab.pdfgen import canvas

    if dpi <= 0:
        raise ValueError(f"dpi must be positive, got {dpi}")
    if bleed_in < 0:
        raise ValueError(f"bleed_in must be >= 0, got {bleed_in}")

    image = Image.open(master) if isinstance(master, str | Path) else master
    image = image.convert("RGB")
    w_px, h_px = image.size
    img_w = w_px / dpi * PT_PER_INCH
    img_h = h_px / dpi * PT_PER_INCH
    page_w, page_h = img_w + 2 * bleed_in * PT_PER_INCH, img_h + 2 * bleed_in * PT_PER_INCH

    dest_path = Path(dest)
    dest_path.parent.mkdir(parents=True, exist_ok=True)
    c = canvas.Canvas(str(dest_path), pagesize=(page_w, page_h))

    # Full-bleed background so trimming never shows white edges.
    if bleed_in > 0:
        c.setFillColorRGB(0.92, 0.92, 0.92)
        c.rect(0, 0, page_w, page_h, stroke=0, fill=1)

    c.drawImage(
        ImageReader(image),
        bleed_in * PT_PER_INCH,
        bleed_in * PT_PER_INCH,
        width=img_w,
        height=img_h,
        preserveAspectRatio=False,
        mask=None,
    )

    if cut_guides:
        _draw_cut_guides(c, payload, img_w, img_h, bleed_in * PT_PER_INCH)

    if bleed_in > 0:
        _crop_marks(c, page_w, page_h, bleed_in * PT_PER_INCH)

    c.showPage()
    c.save()
    return dest_path


def _draw_cut_guides(
    c: Any, payload: Mapping[str, Any], img_w: float, img_h: float, off: float
) -> None:
    """Overlay the piece outlines on the placed image rect (master px -> page pt)."""
    master = payload["master"]
    sx, sy = img_w / int(master["width"]), img_h / int(master["height"])
    c.setStrokeColorRGB(0.83, 0.23, 0.23)
    c.setLineWidth(0.3)
    c.setDash(2, 2)
    for segments in _paths(payload):
        _pdf_path(c, segments, sx, sy, img_h + off * 2)  # page_h maps top-left to bottom-left
    c.setDash()


def _crop_marks(c: Any, page_w: float, page_h: float, bleed: float) -> None:
    """Corner crop marks: two ticks at each corner of the trim (image) rectangle."""
    c.setStrokeColorRGB(0, 0, 0)
    c.setLineWidth(0.5)
    left, right = bleed, page_w - bleed
    bottom, top = bleed, page_h - bleed
    for x_in, x_dir in ((left, -1.0), (right, 1.0)):
        for y_in, y_dir in ((bottom, -1.0), (top, 1.0)):
            c.line(x_in, y_in, x_in + x_dir * bleed * 0.6, y_in)
            c.line(x_in, y_in, x_in, y_in + y_dir * bleed * 0.6)
