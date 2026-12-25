"""Deep-Zoom tile pyramid (T036, backend half) — FR-011, data-model MasterImage.tile_pyramid_ref.

Emit pyramid tiles for the master so the compare view and player can stream just the
region/resolution they need (research R7) instead of a single huge image. Prefers libvips
``dzsave`` (fast, memory-efficient); when ``pyvips``/libvips is not installed it falls back
to a correct pure-PIL Deep Zoom pyramid so the feature degrades rather than disappears.

The whole thing is best-effort and returns ``None`` on failure: the master PNG alone is
already enough to play (US1), the pyramid only accelerates large-tier interaction.
"""

from __future__ import annotations

import shutil
import xml.etree.ElementTree as ET
from pathlib import Path

from PIL import Image

TILE_SIZE = 256


def _try_pyvips(master_path: Path, out_dir: Path) -> Path | None:
    try:
        import pyvips
    except Exception:  # noqa: BLE001 - libvips binding or shared library missing
        return None
    out_base = out_dir / "pyramid"
    image = pyvips.Image.new_from_file(str(master_path), access="sequential")
    image.dzsave(str(out_base), tile_size=TILE_SIZE)
    return out_base.with_suffix(".dzi")


def _write_dzi(dzi_path: Path, width: int, height: int) -> None:
    root = ET.Element(
        "Image",
        xmlns="http://schemas.microsoft.com/deepzoom/2008",
        Format="jpg",
        Overlap="0",
        TileSize=str(TILE_SIZE),
    )
    size = ET.SubElement(root, "Size", Width=str(width), Height=str(height))
    ET.ElementTree(root).write(dzi_path, encoding="utf-8", xml_declaration=True)
    _ = size  # documented for clarity; SubElement returns the node


def _build_pil(master_path: Path, out_dir: Path) -> Path:
    """Pure-PIL Deep Zoom pyramid: halve to the max level, tile each level at 256px."""
    img = Image.open(master_path).convert("RGB")
    width, height = img.size
    tiles_dir = out_dir / "pyramid_files"
    tiles_dir.mkdir(parents=True, exist_ok=True)

    max_level = 0
    while (width >> max_level) > 1 or (height >> max_level) > 1:
        max_level += 1

    for level in range(max_level + 1):
        divisor = 1 << (max_level - level)
        lw, lh = -(-width // divisor), -(-height // divisor)  # ceil division
        level_img = img.resize((lw, lh), Image.Resampling.BOX) if divisor > 1 else img
        level_dir = tiles_dir / str(level)
        level_dir.mkdir(parents=True, exist_ok=True)
        cols = -(-lw // TILE_SIZE)
        rows = -(-lh // TILE_SIZE)
        for r in range(rows):
            for c in range(cols):
                box = (
                    c * TILE_SIZE,
                    r * TILE_SIZE,
                    min(lw, (c + 1) * TILE_SIZE),
                    min(lh, (r + 1) * TILE_SIZE),
                )
                level_img.crop(box).save(level_dir / f"{c}_{r}.jpg", format="JPEG", quality=90)

    dzi_path = out_dir / "pyramid.dzi"
    _write_dzi(dzi_path, width, height)
    return dzi_path


def build_tile_pyramid(master_path: Path, out_dir: Path | None = None) -> Path | None:
    """Create the pyramid next to ``master_path``; return the ``.dzi`` descriptor path.

    Never raises for a missing pyramid — the caller (STORE stage) treats ``None`` as
    "pyramid unavailable, master-only playback" (Constitution IV graceful degradation).
    """
    master_path = Path(master_path)
    if not master_path.exists():
        return None
    out_dir = Path(out_dir) if out_dir is not None else master_path.parent
    out_dir.mkdir(parents=True, exist_ok=True)
    try:
        return _try_pyvips(master_path, out_dir) or _build_pil(master_path, out_dir)
    except Exception:  # noqa: BLE001 - best-effort acceleration only
        shutil.rmtree(out_dir / "pyramid_files", ignore_errors=True)
        return None
