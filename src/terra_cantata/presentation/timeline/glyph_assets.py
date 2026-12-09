"""Generate reusable date glyphs without loading album studies or world frames."""

import hashlib
import math

from PIL import Image, ImageDraw


def sha256(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def calendar_art(out, renderer):
    (out / "glyphs").mkdir(parents=True, exist_ok=True)
    # Fixed slots avoid shifting the retained digits when a narrow 1 appears.
    slots = []
    sprites = {}
    for role, size, x, top, count, advance in (
        ("year", 29, 104, 202, 4, 37),
        ("month", 29, 330, 202, 2, 37),
        ("day", 92, 500, 130, 2, 114),
    ):
        texture_scale = 2
        font = renderer.font("fraunces", size * texture_scale)
        bounds = font.getbbox("0123456789")
        ink_height = (bounds[3] - bounds[1]) / texture_scale
        width = math.ceil(max(font.getlength(c) for c in "0123456789") / texture_scale) + 16
        height = math.ceil(ink_height) + 16
        key = "small" if size == 29 else "large"
        if key not in sprites:
            sprites[key] = {}
            for char in "0123456789":
                image = Image.new("RGBA", (width * texture_scale, height * texture_scale))
                left = (width * texture_scale - font.getlength(char)) / 2
                ImageDraw.Draw(image).text(
                    (left, 8 * texture_scale - bounds[1]), char, font=font, fill="white"
                )
                path = out / "glyphs" / f"{key}-{char}.png"
                image.save(path)
                sprites[key][char] = {"path": str(path), "sha256": sha256(path)}
        for column in range(count):
            slots.append(
                {
                    "slot": len(slots),
                    "group": role,
                    "glyph_set": key,
                    "center": [x + advance * (column + 0.5), top + ink_height / 2],
                    "width": width,
                    "height": height,
                    "ink_height": ink_height,
                }
            )
    return {
        "schema_version": 1,
        "style": "almanac",
        "kind": "independent calendar art",
        "duration": 1,
        "fps": 24,
        "resolution": [2560, 1440],
        "crop": [92, 108, 748, 286],
        "turn_seconds": 0.8,
        "stagger_seconds": 0.025,
        "step_degrees": 60,
        "radius_factor": 0.95,
        "ink": "#253531",
        "receding_ink": "#7e877e",
        "cues": [],
        "slots": slots,
        "sprites": sprites,
    }
