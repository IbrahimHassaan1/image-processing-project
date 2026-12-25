"""Deep-Zoom tile pyramid tests (T036) — FR-011, data-model tile_pyramid_ref.

Covers the graceful-degradation contract: the pyramid is best-effort, produces a parseable
``.dzi`` descriptor with the true master size, and lays down level tile directories — and a
missing master simply yields ``None`` rather than failing the job.
"""

from __future__ import annotations

import xml.etree.ElementTree as ET
from pathlib import Path

from PIL import Image

from backend.jobs.tilepyramid import build_tile_pyramid


def _write_master(path: Path, size=(600, 400)) -> None:
    Image.new("RGB", size, "sienna").save(path, format="PNG")


def test_builds_dzi_and_tiles(tmp_path: Path) -> None:
    master = tmp_path / "master.png"
    _write_master(master)

    dzi = build_tile_pyramid(master)
    assert dzi is not None and dzi.exists()
    assert dzi.suffix == ".dzi"

    root = ET.parse(dzi).getroot()
    # The descriptor declares a default namespace; match the Size child by local-name.
    size_el = next((el for el in root if el.tag.split("}")[-1] == "Size"), None)
    assert size_el is not None
    assert size_el.get("Width") == "600"
    assert size_el.get("Height") == "400"

    tiles_dir = tmp_path / "pyramid_files"
    assert tiles_dir.exists()
    assert any(tiles_dir.glob("**/*.jpg")), "no tiles were emitted"


def test_missing_master_returns_none(tmp_path: Path) -> None:
    assert build_tile_pyramid(tmp_path / "nope.png") is None
