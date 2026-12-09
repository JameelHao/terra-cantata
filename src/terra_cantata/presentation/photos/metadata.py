"""Read camera-recorded dates without inventing a timezone or a missing day."""

from datetime import datetime

from PIL import Image


def photo_date(path):
    with Image.open(path) as image:
        exif = image.getexif()
        try:
            detail = exif.get_ifd(34665)
        except (KeyError, TypeError, ValueError):
            detail = {}
        raw = detail.get(36867, exif.get(36867))
        offset = detail.get(36881, exif.get(36881))
        result = {
            "date": None,
            "recorded_datetime": str(raw) if raw else None,
            "offset_time_original": str(offset) if offset else None,
            "basis": "missing",
            "camera_make": exif.get(271),
            "camera_model": exif.get(272),
        }
        if raw:
            try:
                result["date"] = (
                    datetime.strptime(str(raw).strip("\x00 "), "%Y:%m:%d %H:%M:%S")
                    .date()
                    .isoformat()
                )
                result["basis"] = "EXIF.DateTimeOriginal"
            except ValueError:
                result["basis"] = "unparseable_EXIF.DateTimeOriginal"
        return result
