"""Cut-line template export (T053) — FR-021, PRD FR-34.

One piece outline per path, drawn from the shared export geometry so the vector
template and the rasterised pieces can never drift apart. The template is pure
cut lines (no image) at a user-chosen physical size:

* SVG — master pixel coordinate space via ``viewBox``; the physical size only sets the
  ``width``/``height`` attributes, so scaling the SVG to 100 % prints exactly right;
* PDF — one page at the chosen physical size (points), Bézier paths, y-axis flipped.

``straight-grid`` payloads have ``curve = null`` edges and therefore produce pure
line-only paths / line-only page content (FR-013 honoured end to end).
"""

from __future__ import annotations

from collections.abc import Mapping
from pathlib import Path
from typing import Any

from backend.export.geometry import Point, piece_outline_segments

CM_PER_INCH = 2.54
PT_PER_INCH = 72.0
NATURAL_DPI = 150.0  # physical size when the user expresses no choice


def _num(value: float) -> str:
    """Compact fixed-point formatting so SVG paths stay small and deterministic."""
    text = f"{value:.3f}".rstrip("0").rstrip(".")
    return text if text not in ("", "-0") else "0"


def _physical_size_in(
    payload: Mapping[str, Any],
    size_in: tuple[float, float] | None,
    size_cm: tuple[float, float] | None,
) -> tuple[float, float]:
    if size_cm is not None:
        return (size_cm[0] / CM_PER_INCH, size_cm[1] / CM_PER_INCH)
    if size_in is not None:
        return size_in
    master = payload["master"]
    # No choice given: pieces stay their natural size at the print master DPI.
    return (float(master["width"]) / NATURAL_DPI, float(master["height"]) / NATURAL_DPI)


def _paths(payload: Mapping[str, Any]) -> list[list[Any]]:
    return [piece_outline_segments(payload, piece) for piece in payload["pieces"]]


def export_cutlines_svg(
    payload: Mapping[str, Any],
    dest: str | Path,
    *,
    physical_size_in: tuple[float, float] | None = None,
    physical_size_cm: tuple[float, float] | None = None,
) -> Path:
    """Write the cut-line template as SVG; returns the written path."""
    master = payload["master"]
    w, h = int(master["width"]), int(master["height"])
    size = _physical_size_in(payload, physical_size_in, physical_size_cm)

    parts: list[str] = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        (
            f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" '
            f'width="{_num(size[0])}in" height="{_num(size[1])}in">'
        ),
        f'<rect x="0" y="0" width="{w}" height="{h}" fill="none" stroke="none"/>',
        '<g fill="none" stroke="#d43a3a" stroke-width="1" vector-effect="non-scaling-stroke">',
    ]
    for piece, segments in zip(payload["pieces"], _paths(payload), strict=True):
        parts.append(f'<path id="{piece["id"]}" d="{_svg_d(segments)}"/>')
    parts.append("</g></svg>")

    dest_path = Path(dest)
    dest_path.parent.mkdir(parents=True, exist_ok=True)
    dest_path.write_text("\n".join(parts), encoding="utf-8")
    return dest_path


def _svg_d(segments: list[Any]) -> str:
    """Absolute SVG path: M/L/C commands straight from the exact cubic segments."""
    first = segments[0]
    start = first[1]
    tokens = [f"M {_num(start[0])} {_num(start[1])}"]
    for seg in segments:
        if seg[0] == "line":
            tokens.append(f"L {_num(seg[2][0])} {_num(seg[2][1])}")
        else:
            _, _p0, c1, c2, p1 = seg
            tokens.append(
                f"C {_num(c1[0])} {_num(c1[1])} {_num(c2[0])} {_num(c2[1])} "
                f"{_num(p1[0])} {_num(p1[1])}"
            )
    tokens.append("Z")
    return " ".join(tokens)


def export_cutlines_pdf(
    payload: Mapping[str, Any],
    dest: str | Path,
    *,
    physical_size_in: tuple[float, float] | None = None,
    physical_size_cm: tuple[float, float] | None = None,
) -> Path:
    """Write the cut-line template as a one-page PDF at the chosen physical size."""
    from reportlab.pdfgen import canvas  # imported here: keeps module import cheap

    master = payload["master"]
    w, h = int(master["width"]), int(master["height"])
    size_in = _physical_size_in(payload, physical_size_in, physical_size_cm)
    page_w, page_h = size_in[0] * PT_PER_INCH, size_in[1] * PT_PER_INCH
    sx, sy = page_w / w, page_h / h

    dest_path = Path(dest)
    dest_path.parent.mkdir(parents=True, exist_ok=True)
    c = canvas.Canvas(str(dest_path), pagesize=(page_w, page_h))
    c.setStrokeColorRGB(0.83, 0.23, 0.23)
    c.setLineWidth(0.5)
    for segments in _paths(payload):
        _pdf_path(c, segments, sx, sy, page_h)
    c.showPage()
    c.save()
    return dest_path


def _pdf_path(c: Any, segments: list[Any], sx: float, sy: float, page_h: float) -> None:  # noqa: B905 - reportlab canvas
    """Map master-pixel segments onto the PDF page (top-left origin → PDF bottom-left)."""

    def xy(p: Point) -> tuple[float, float]:
        return (p[0] * sx, page_h - p[1] * sy)

    path = c.beginPath()
    x, y = xy(segments[0][1])
    path.moveTo(x, y)
    for seg in segments:
        if seg[0] == "line":
            x, y = xy(seg[2])
            path.lineTo(x, y)
        else:
            _, _p0, c1, c2, p1 = seg
            a = xy(c1)
            b = xy(c2)
            e = xy(p1)
            path.curveTo(a[0], a[1], b[0], b[1], e[0], e[1])
    path.close()
    c.drawPath(path, stroke=1, fill=0)
