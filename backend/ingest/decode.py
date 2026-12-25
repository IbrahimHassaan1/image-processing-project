"""Safe image ingestion / decode validation (T008) — Constitution V, FR-001/002.

A file is trusted only if it *decodes* as an image — never by its extension. Enforces
byte-size and decoded-dimension limits (a decompression-bomb guard) and returns a clear,
friendly reason for every rejection. Pillow is the only heavy dependency here.
"""

from __future__ import annotations

import io
from dataclasses import dataclass, field

from PIL import Image, UnidentifiedImageError

from backend.config import IngestConfig
from backend.config import settings as _settings

# Allow very large masters but keep the bomb guard on (None disables PIL's own warning).
Image.MAX_IMAGE_PIXELS = None

# Formats PIL can open that we advertise support for (config maps to friendly names).
_FORMAT_ALIAS = {
    "JPEG": "jpg",
    "PNG": "png",
    "WEBP": "webp",
    "HEIC": "heic",
    "HEIF": "heic",
    "BMP": "bmp",
    "TIFF": "tiff",
}


class IngestError(Exception):
    """A user-facing ingestion failure with a machine code and friendly message."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


@dataclass
class DecodeResult:
    image: Image.Image
    fmt: str  # normalised friendly format (jpg/png/...)
    width: int
    height: int
    warnings: list[str] = field(default_factory=list)


def friendly_reject(code: str) -> str:
    """Map an internal rejection code to a clear, non-technical message (FR-003/BR-03)."""
    return {
        "empty": "The file appears to be empty. Please upload an image.",
        "too_large": "That file is too large. Please choose a smaller image.",
        "undecodable": "We couldn't read that file as an image. It may be corrupt or unsupported.",
        "unsupported_format": "That image format isn't supported yet. Try JPG, PNG, WebP, HEIC, BMP or TIFF.",
        "too_many_pixels": "That image has too many pixels to process safely. Please use a smaller file.",
    }.get(code, "The image could not be processed.")


def _check_size(raw: bytes, cfg: IngestConfig) -> None:
    if not raw:
        raise IngestError("empty", friendly_reject("empty"))
    if len(raw) > cfg.max_file_bytes:
        raise IngestError("too_large", friendly_reject("too_large"))


def decode_validate(
    raw: bytes,
    *,
    cfg: IngestConfig | None = None,
) -> DecodeResult:
    """Decode ``raw`` and validate it, returning a normalised :class:`DecodeResult`.

    Raises :class:`IngestError` for empty/oversize/undecodable/unsupported/too-large inputs.
    """
    cfg = cfg or _settings.ingest
    _check_size(raw, cfg)

    try:
        img = Image.open(io.BytesIO(raw))
        img.load()  # force full decode -> surfaces corruption now, not later
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError) as exc:
        code = "too_many_pixels" if isinstance(exc, Image.DecompressionBombError) else "undecodable"
        raise IngestError(code, friendly_reject(code)) from exc

    pil_format = (img.format or "").upper()
    fmt = _FORMAT_ALIAS.get(pil_format, pil_format.lower())
    if fmt not in cfg.supported_formats:
        raise IngestError("unsupported_format", friendly_reject("unsupported_format"))

    width, height = img.size
    if width > cfg.max_image_dimension or height > cfg.max_image_dimension:
        raise IngestError("too_many_pixels", friendly_reject("too_many_pixels"))
    if width * height > cfg.max_image_pixels:
        raise IngestError("too_many_pixels", friendly_reject("too_many_pixels"))

    return DecodeResult(image=img, fmt=fmt, width=width, height=height)
