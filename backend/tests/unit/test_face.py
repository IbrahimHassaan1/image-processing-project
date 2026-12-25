"""Unit tests for the optional face pass (T051, US4) — FR-011, Constitution II.

The blending maths runs against an injected fake engine/detector, so the guarantees
are testable offline exactly as production enforces them:

* strength 0 returns the base upscale byte-for-byte unchanged (FR-011 acceptance);
* an unavailable engine leaves the image unchanged (the caller keeps its truthful
  ``produced_by`` label and warns — never claims a pass that did not run);
* a real pass only ever modifies pixels inside (or feathered near) a detected face box.
"""

from __future__ import annotations

import io

import numpy as np
import pytest
from PIL import Image

from backend.upscale import face as face_module
from backend.upscale.face import enhance_faces

pytestmark = [pytest.mark.unit]


def _black(size: tuple[int, int] = (100, 100)) -> Image.Image:
    return Image.new("RGB", size, (0, 0, 0))


def _png_bytes(img: Image.Image) -> bytes:
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def _white_engine(img: Image.Image, _name: str) -> Image.Image:
    return Image.new("RGB", img.size, (255, 255, 255))


def _centre_detector(img: Image.Image) -> list[tuple[int, int, int, int]]:
    return [(40, 40, 60, 60)]


class TestStrengthZero:
    def test_returns_identical_bytes(self) -> None:
        master = _black()
        out, applied = enhance_faces(master, 0.0)
        assert applied is False
        assert out is master
        assert _png_bytes(out) == _png_bytes(master)

    def test_zero_short_circuits_even_with_engine_and_faces(self) -> None:
        out, applied = enhance_faces(_black(), 0.0, engine=_white_engine, detector=_centre_detector)
        assert applied is False
        assert np.asarray(out).max() == 0  # untouched


class TestUnavailableEngine:
    def test_unchanged_when_probe_fails(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setattr(face_module, "engine_available", lambda: False)
        out, applied = enhance_faces(_black(), 0.8, detector=_centre_detector)
        assert applied is False
        assert _png_bytes(out) == _png_bytes(_black())

    def test_no_faces_means_no_change_even_with_engine(self) -> None:
        out, applied = enhance_faces(_black(), 1.0, engine=_white_engine, detector=lambda img: [])
        assert applied is False
        assert np.asarray(out).max() == 0


class TestBlending:
    def test_full_strength_whitens_face_region_only(self) -> None:
        out, applied = enhance_faces(_black(), 1.0, engine=_white_engine, detector=_centre_detector)
        assert applied is True
        arr = np.asarray(out)
        assert arr[50, 50].min() >= 250  # inside the box: (near-)fully enhanced
        assert arr[2, 2].max() <= 8  # far outside: untouched (feather edge tolerance)

    def test_half_strength_blends_proportionally(self) -> None:
        out, _ = enhance_faces(_black(), 0.5, engine=_white_engine, detector=_centre_detector)
        centre = int(np.asarray(out)[50, 50][0])
        assert 100 <= centre <= 160  # ~0.5 * 255 through the feathered mask

    def test_strength_out_of_range_rejected(self) -> None:
        for bad in (-0.1, 1.5):
            with pytest.raises(ValueError, match="strength"):
                enhance_faces(_black(), bad)

    def test_engine_output_resized_to_master(self) -> None:
        def _big_engine(img: Image.Image, _name: str) -> Image.Image:
            return Image.new("RGB", (img.width * 2, img.height * 2), (255, 255, 255))

        out, applied = enhance_faces(_black(), 1.0, engine=_big_engine, detector=_centre_detector)
        assert out.size == (100, 100)
        assert applied is True


class TestProbe:
    def test_engine_available_matches_installed_packages(self) -> None:
        # Offline CI has neither GFPGAN nor CodeFormer installed.
        assert face_module.engine_available() is False
