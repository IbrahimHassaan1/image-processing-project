"""Image normalisation (T009) — Constitution V, FR-003/004.

Applies EXIF orientation so rotated phone photos are never sideways, strips ALL metadata
(incl. GPS) for privacy, and converts to a consistent working form: sRGB, 8-bit, 3 channels
with any alpha flattened onto a chosen background. Operates on an already-decoded PIL image.
"""

from __future__ import annotations

from PIL import Image, ImageOps

# EXIF orientation tag values that PIL's transpose() understands, exposed for testing.
_VALID_ORIENTATIONS = frozenset({1, 2, 3, 4, 5, 6, 7, 8})


def orientation_of(img: Image.Image) -> int:
    """Return the EXIF orientation value (1..8), defaulting to 1 (normal)."""
    exif = img.getexif()
    # 0x0112 == 274 == Orientation
    value = exif.get(274, 1) if exif else 1
    return int(value) if int(value) in _VALID_ORIENTATIONS else 1


def apply_orientation(img: Image.Image) -> tuple[Image.Image, int]:
    """Transpose the image per its EXIF orientation and remove the now-redundant tag.

    Returns the corrected image and the orientation value that was applied.
    """
    orientation = orientation_of(img)
    corrected = ImageOps.exif_transpose(img)
    if corrected is not img:
        # exif_transpose bakes rotation into pixels and strips the tag.
        corrected.info.pop("exif", None)
    return corrected, orientation


def _to_rgb(img: Image.Image, background: int) -> Image.Image:
    """Flatten alpha / palette / CMYK onto an opaque RGB base (FR-004)."""
    if img.mode in ("RGBA", "LA") or (img.mode == "P" and "transparency" in img.info):
        rgba = img.convert("RGBA")
        base = Image.new("RGBA", rgba.size, (background, background, background, 255))
        return Image.alpha_composite(base, rgba).convert("RGB")
    if img.mode != "RGB":
        return img.convert("RGB")
    return img


def normalise(img: Image.Image, *, background: int = 255, target_mode: str = "RGB") -> Image.Image:
    """Full normalisation pipeline: orientation, colour space, bit depth, metadata strip.

    Guarantees an 8-bit, 3-channel RGB image with no embedded EXIF/metadata. ``target_mode``
    is reserved for future non-RGB working spaces; only RGB is supported now.
    """
    if target_mode != "RGB":
        raise ValueError(f"unsupported target working mode: {target_mode!r}")

    oriented, _ = apply_orientation(img)
    rgb = _to_rgb(oriented, background)
    # Drop every info/exif entry so no GPS/metadata survives into storage (FR-003).
    rgb.info = {}
    # _to_rgb guarantees an 8-bit, 3-channel RGB image; nothing else to normalise.
    return rgb


def strip_metadata(raw_bytes: bytes) -> bytes:
    """Re-encode an image without EXIF/XMP/ICC metadata (used when writing the original)."""
    import io

    img = Image.open(io.BytesIO(raw_bytes))
    oriented, _ = apply_orientation(img)
    out = io.BytesIO()
    fmt = (img.format or "PNG").upper()
    clean = oriented.convert("RGB") if oriented.mode != "RGB" else oriented
    clean.save(out, format=fmt if fmt in {"JPEG", "PNG", "WEBP", "BMP", "TIFF"} else "PNG")
    return out.getvalue()
