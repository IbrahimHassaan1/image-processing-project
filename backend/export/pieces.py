"""Individual piece export (T055) — FR-022 / PRD FR-36 (R3).

Rasterises every piece of the payload as a transparent RGBA PNG cut from the master
and packs them into a ZIP. The piece count in the archive equals the payload's
``piece_count`` (the tier within the FR-014 tolerance), which is the FR-36 acceptance
criterion.

The alpha mask comes from the same shared export geometry the SVG/PDF templates draw
(``backend/export/geometry.py``), so a printed cut line and its exported PNG are the
same outline. Masks are rendered at 2x and downscaled (supersampled AA) for clean
edges at print resolution.
"""

from __future__ import annotations

import io
import zipfile
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw

from backend.export.geometry import piece_outline_in_piece_space

SUPERSAMPLE = 2  # mask render scale for antialiased piece edges


def _piece_png(master: Image.Image, payload: Mapping[str, Any], piece: Mapping[str, Any]) -> bytes:
    """Cut one piece from ``master`` as a transparent RGBA PNG (bbox-sized)."""
    bbox = piece["bbox"]
    x, y, w, h = int(bbox["x"]), int(bbox["y"]), int(bbox["w"]), int(bbox["h"])
    crop = master.crop((x, y, x + w, y + h)).convert("RGBA")

    mask = Image.new("L", (w * SUPERSAMPLE, h * SUPERSAMPLE), 0)
    outline = piece_outline_in_piece_space(payload, piece)
    ImageDraw.Draw(mask).polygon(
        [(px * SUPERSAMPLE, py * SUPERSAMPLE) for px, py in outline], fill=255
    )
    mask = mask.resize((w, h), Image.Resampling.LANCZOS)

    crop.putalpha(mask)
    buf = io.BytesIO()
    crop.save(buf, format="PNG")
    return buf.getvalue()


def export_pieces_zip(
    master: Image.Image | str | Path,
    payload: Mapping[str, Any],
    dest: str | Path,
) -> Path:
    """Write every piece as a transparent PNG into a ZIP; returns the written path.

    The master is addressable by path or by an already-loaded PIL image (the API
    streams it from ``job.master_ref``).
    """
    image = Image.open(master) if isinstance(master, str | Path) else master
    image.load()

    dest_path = Path(dest)
    dest_path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(dest_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for piece in payload["pieces"]:
            zf.writestr(f"pieces/{piece['id']}.png", _piece_png(image, payload, piece))
    return dest_path
