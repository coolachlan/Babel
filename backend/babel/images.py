"""Image handling: lightweight copies, perceptual hashes, EXIF dates."""

from __future__ import annotations

import hashlib
import io
from datetime import datetime
from pathlib import Path

from PIL import ExifTags, Image, ImageOps

THUMB_MAX = 480       # library grid
READING_MAX = 1600    # detail view; originals are not kept

Image.MAX_IMAGE_PIXELS = 80_000_000

try:  # iPhone photos are HEIC; Babel still works without this, minus those
    from pillow_heif import register_heif_opener

    register_heif_opener()
except ImportError:
    pass


def open_image(data: bytes) -> Image.Image:
    im = Image.open(io.BytesIO(data))
    im = ImageOps.exif_transpose(im)
    if im.mode not in ("RGB", "RGBA"):
        im = im.convert("RGBA" if "transparency" in im.info else "RGB")
    return im


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def dhash(im: Image.Image, size: int = 8) -> str:
    """64-bit difference hash: near-identical images have a small Hamming distance."""
    g = im.convert("L").resize((size + 1, size), Image.Resampling.LANCZOS)
    px = list(g.tobytes())  # mode "L": one byte per pixel, row-major
    bits = 0
    for row in range(size):
        for col in range(size):
            left = px[row * (size + 1) + col]
            right = px[row * (size + 1) + col + 1]
            bits = (bits << 1) | (1 if left > right else 0)
    return f"{bits:016x}"


def hamming(a: str, b: str) -> int:
    return bin(int(a, 16) ^ int(b, 16)).count("1")


def save_webp(im: Image.Image, max_side: int, path: Path, quality: int) -> tuple[int, int]:
    copy = im.copy()
    copy.thumbnail((max_side, max_side), Image.Resampling.LANCZOS)
    if copy.mode == "RGBA":
        bg = Image.new("RGB", copy.size, (246, 239, 226))
        bg.paste(copy, mask=copy.split()[3])
        copy = bg
    path.parent.mkdir(parents=True, exist_ok=True)
    copy.save(path, "WEBP", quality=quality, method=5)
    return copy.size


def exif_datetime(data: bytes) -> float | None:
    try:
        exif = Image.open(io.BytesIO(data)).getexif()
        sub = exif.get_ifd(ExifTags.IFD.Exif)
        raw = sub.get(ExifTags.Base.DateTimeOriginal) or exif.get(ExifTags.Base.DateTime)
        if raw:
            return datetime.strptime(str(raw).strip(), "%Y:%m:%d %H:%M:%S").timestamp()
    except Exception:
        pass
    return None
