"""Per-photo facts (standards section 2.2): hashes, pixels, EXIF time, GPS and camera."""

import hashlib
import shutil
import subprocess
import tempfile
from contextlib import contextmanager
from pathlib import Path

from PIL import Image, ImageOps

FORMATS = {".jpg": "jpeg", ".jpeg": "jpeg", ".png": "png", ".heic": "heic", ".heif": "heic"}
EXIF_IFD, GPS_IFD = 34665, 34853


def sha256(path):
    with Path(path).open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def photo_id(digest):
    return "photo-" + digest[:12]


@contextmanager
def readable(path):
    """Yield a path Pillow can open: the file itself, or a JPEG copy of a HEIC file."""
    path = Path(path)
    if FORMATS.get(path.suffix.lower()) != "heic":
        yield path
        return
    try:
        import pillow_heif

        pillow_heif.register_heif_opener()
        yield path
        return
    except ImportError:
        pass
    if not shutil.which("sips"):
        raise OSError("HEIC needs pillow-heif or macOS sips")
    with tempfile.TemporaryDirectory() as folder:
        target = Path(folder) / (path.stem + ".jpg")
        subprocess.run(
            ["sips", "-s", "format", "jpeg", str(path), "--out", str(target)],
            check=True,
            capture_output=True,
        )
        yield target


def _rational(value):
    try:
        return float(value)
    except (TypeError, ValueError, ZeroDivisionError):
        return None


def _degrees(dms, ref):
    parts = [_rational(v) for v in dms or ()]
    if len(parts) != 3 or None in parts:
        return None
    value = parts[0] + parts[1] / 60 + parts[2] / 3600
    return -value if str(ref).strip("\x00 ").upper() in ("S", "W") else value


def _text(value):
    if value is None:
        return None
    text = str(value).strip("\x00 ")
    return text or None


def read_photo(path):
    """Facts of one file. Raises ``OSError`` when the image cannot be read."""
    path = Path(path)
    fmt = FORMATS.get(path.suffix.lower(), "other")
    digest = sha256(path)
    with readable(path) as source, Image.open(source) as image:
        exif = image.getexif()
        try:
            detail = exif.get_ifd(EXIF_IFD)
        except (KeyError, TypeError, ValueError):
            detail = {}
        try:
            gps_ifd = exif.get_ifd(GPS_IFD)
        except (KeyError, TypeError, ValueError):
            gps_ifd = {}
        width, height = ImageOps.exif_transpose(image).size if exif.get(274) else image.size
    gps = None
    lat = _degrees(gps_ifd.get(2), gps_ifd.get(1))
    lon = _degrees(gps_ifd.get(4), gps_ifd.get(3))
    if lat is not None and lon is not None and not (lat == 0 and lon == 0):
        altitude = _rational(gps_ifd.get(6))
        if altitude is not None and gps_ifd.get(5) in (1, b"\x01"):
            altitude = -altitude
        gps = {
            "longitude": round(lon, 6),
            "latitude": round(lat, 6),
            "altitude_m": None if altitude is None else round(altitude, 1),
            "basis": "EXIF.GPS",
        }
    return {
        "id": photo_id(digest),
        "sha256": digest,
        "bytes": path.stat().st_size,
        "format": fmt,
        "width": width,
        "height": height,
        "orientation": "landscape" if width >= height else "portrait",
        "camera": {"make": _text(exif.get(271)), "model": _text(exif.get(272))},
        "exif_time": {
            "recorded_datetime": _text(detail.get(36867, exif.get(36867))),
            "offset_time_original": _text(detail.get(36881, exif.get(36881))),
        },
        "gps": gps,
    }


def preview(path, target, long_side=1024):
    """A small, upright JPEG without metadata, for the recognizer to look at."""
    target = Path(target)
    target.parent.mkdir(parents=True, exist_ok=True)
    with readable(path) as source, Image.open(source) as image:
        upright = ImageOps.exif_transpose(image).convert("RGB")
        upright.thumbnail((long_side, long_side))
        upright.save(target, "JPEG", quality=85)
    return target


def render_copy(path, target):
    """The file the film renders: the original, or a JPEG copy of a HEIC original."""
    path = Path(path)
    if FORMATS.get(path.suffix.lower()) != "heic":
        return path
    target = Path(target)
    if not target.exists():
        target.parent.mkdir(parents=True, exist_ok=True)
        with readable(path) as source, Image.open(source) as image:
            exif = image.getexif()
            if 274 in exif:
                exif[274] = 1  # pixels are upright after the transpose below
            ImageOps.exif_transpose(image).convert("RGB").save(
                target, "JPEG", quality=95, exif=exif.tobytes() if exif else b""
            )
    return target
