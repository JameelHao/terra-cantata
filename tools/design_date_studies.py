"""Read actual photo dates and draw three editorial presentation studies.

These are design proofs over cached Blender world frames, not a new movie render.
Original photographs, the project contract and Blender scenes stay read-only.
"""

import argparse
from datetime import datetime
from fractions import Fraction
from functools import lru_cache
import hashlib
import json
import math
from pathlib import Path
import sys

from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageFont, ImageOps

ROOT = Path(__file__).resolve().parents[1]
from terra_cantata.presentation.timeline.quarter_wheel import compile_wheel
from terra_cantata.presentation.photos.metadata import photo_date

SCALE = 2
SIZE = (2560, 1440)
COUNTRIES = {
    "IT": "ITALY",
    "AT": "AUSTRIA",
    "DE": "GERMANY",
    "CH": "SWITZERLAND",
    "FR": "FRANCE",
    "SI": "SLOVENIA",
}
FONT_FILES = {
    "fraunces": "Fraunces.ttf",
    "fraunces-italic": "Fraunces-Italic.ttf",
    "bodoni": "BodoniModa.ttf",
    "bodoni-italic": "BodoniModa-Italic.ttf",
    "grotesk": "SpaceGrotesk.ttf",
}
STYLES = [
    {
        "id": "almanac",
        "letter": "A",
        "name": "The Traveller's Almanac",
        "subtitle": "THE TRAVELLER’S ALMANAC",
        "font": "Fraunces + Space Grotesk",
        "description": "Expressive serif dates, light italic place names and ivory photo borders, composed like a travel journal.",
        "motion": "Year, month and day move independently. Only changed digits roll through a narrow mask and settle in 0.45 seconds.",
        "recommended": True,
    },
    {
        "id": "swiss",
        "letter": "B",
        "name": "Swiss Field Index",
        "subtitle": "SWISS FIELD INDEX",
        "font": "Space Grotesk",
        "description": "A single-line date, geometric type and a vermilion marker, with crisp rectangular photographs.",
        "motion": "Each digit turns within its own slot. Baselines and separators stay fixed; the year remains still within the same year.",
        "recommended": False,
    },
    {
        "id": "cinema",
        "letter": "C",
        "name": "A Photographic Journal",
        "subtitle": "A PHOTOGRAPHIC JOURNAL",
        "font": "Bodoni Moda + Space Grotesk",
        "description": "High-contrast italic place names, warm white type, a dark map and restrained photographic notes.",
        "motion": "Dates move over a short vertical arc. Photographs appear before place names; year digits remain independent.",
        "recommended": False,
    },
]


def read(path):
    return json.loads(Path(path).read_text())


def sha256(path):
    with Path(path).open("rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()


class Studies:
    def __init__(self, font_directory):
        self.font_directory = font_directory
        self.bounds = []

    @lru_cache(maxsize=256)
    def font(self, role, size, weight=400):
        font = ImageFont.truetype(str(self.font_directory / FONT_FILES[role]), round(size * SCALE))
        if role.startswith("fraunces"):
            font.set_variation_by_axes([72, weight, 25, 1])
        elif role.startswith("bodoni"):
            font.set_variation_by_axes([max(400, weight), 48])
        elif role == "grotesk":
            font.set_variation_by_axes([weight])
        return font

    def text(
        self,
        image,
        content,
        x,
        y,
        size,
        role="grotesk",
        color="#253532",
        weight=400,
        tracking=0,
        max_width=None,
        align="left",
    ):
        font = self.font(role, size, weight)
        if tracking:
            widths = [font.getlength(character) for character in content]
            length = sum(widths) + max(0, len(content) - 1) * tracking * SCALE
        else:
            length = font.getlength(content)
        if max_width and length > max_width * SCALE:
            return self.text(
                image,
                content,
                x,
                y,
                size * max_width * SCALE / length,
                role,
                color,
                weight,
                tracking,
                None,
                align,
            )
        draw = ImageDraw.Draw(image)
        xx, yy = x * SCALE, y * SCALE
        if align == "right":
            xx -= length
        if tracking:
            for character, advance in zip(content, widths):
                draw.text((xx, yy), character, font=font, fill=color, anchor="lt")
                xx += advance + tracking * SCALE
        else:
            draw.text((xx, yy), content, font=font, fill=color, anchor="lt")
        height = font.getbbox(content)[3] - font.getbbox(content)[1]
        left = x * SCALE - (length if align == "right" else 0)
        self.bounds.append((content, left, y * SCALE, left + length, y * SCALE + height))
        return length / SCALE

    @staticmethod
    def line(image, points, color, width=1):
        ImageDraw.Draw(image).line(
            [(round(x * SCALE), round(y * SCALE)) for x, y in points],
            fill=color,
            width=max(1, round(width * SCALE)),
        )

    @staticmethod
    def rectangle(image, box, color):
        ImageDraw.Draw(image).rectangle(tuple(round(v * SCALE) for v in box), fill=color)

    def photograph(self, image, path, style, stop, index, total, place):
        with Image.open(path) as source:
            photo = ImageOps.exif_transpose(source).convert("RGBA")
        box_width, box_height = 520, 470
        photo.thumbnail((box_width * SCALE, box_height * SCALE), Image.Resampling.LANCZOS)
        width, height = photo.width / SCALE, photo.height / SCALE
        x, y = 956 - width / 2, 365 - height / 2
        if style == "almanac":
            mat, foreground = "#f6f2e9", "#3c4640"
            padding, footer = 9, 29
        elif style == "cinema":
            mat, foreground = "#172020", "#d9ccac"
            padding, footer = 7, 25
        else:
            mat, foreground = None, "#263936"
            padding, footer = 0, 24
        if mat:
            shadow = Image.new("RGBA", image.size)
            self.rectangle(
                shadow,
                (
                    x - padding + 3,
                    y - padding + 5,
                    x + width + padding + 3,
                    y + height + footer + 5,
                ),
                (15, 25, 24, 35),
            )
            image.alpha_composite(shadow.filter(ImageFilter.GaussianBlur(8 * SCALE)))
            self.rectangle(
                image, (x - padding, y - padding, x + width + padding, y + height + footer), mat
            )
        image.alpha_composite(photo, (round(x * SCALE), round(y * SCALE)))
        self.text(
            image,
            f"{index + 1:02d} / {total:02d}",
            x + (3 if mat else 0),
            y + height + 11,
            9,
            color=foreground,
            weight=500,
            tracking=1,
        )
        coordinates = f"{place['latitude']:.3f}° N  {place['longitude']:.3f}° E"
        self.text(
            image,
            coordinates,
            x + width - (3 if mat else 0),
            y + height + 11,
            9,
            color=foreground,
            align="right",
            tracking=0.5,
        )
        if style == "swiss":
            for xx, yy, direction_x, direction_y in (
                (x - 6, y - 6, 1, 1),
                (x + width + 6, y - 6, -1, 1),
                (x - 6, y + height + 6, 1, -1),
                (x + width + 6, y + height + 6, -1, -1),
            ):
                self.line(
                    image,
                    [(xx + direction_x * 13, yy), (xx, yy), (xx, yy + direction_y * 13)],
                    "#b4472d",
                    0.8,
                )

    def almanac_layers(self, photo, stop, index, total, place):
        """Transparent presentation only: the moving world stays a separate input."""
        layers = {key: Image.new("RGBA", SIZE) for key in ("chrome", "caption", "photo")}
        ink, muted, accent = "#253531", "#4b5a53", "#996447"
        chrome, caption = layers["chrome"], layers["caption"]
        self.text(chrome, "ALPS / A TRAVEL ALMANAC", 53, 38, 10, color=muted, tracking=2)
        self.text(chrome, "/", 137, 99, 31, "fraunces-italic", accent)
        self.text(chrome, "/", 219, 99, 31, "fraunces-italic", accent)
        self.line(chrome, [(53, 156), (360, 156)], "#738379", 0.5)
        self.text(chrome, "TERRA CANTATA", 54, 680, 9, color=muted, tracking=2)
        self.text(
            chrome,
            "EARTH: NASA / TERRAIN: MAPZEN · AWS / © OPENSTREETMAP CONTRIBUTORS",
            1230,
            694,
            6,
            color=muted,
            align="right",
        )
        self.text(caption, stop.name, 50, 182, 57, "fraunces-italic", ink, max_width=560)
        self.text(
            caption,
            f"{COUNTRIES.get(stop.country, stop.country)}  /  {stop.season.upper()}",
            54,
            259,
            11,
            color=muted,
            tracking=1.6,
        )
        self.line(caption, [(54, 293), (77, 293)], accent, 1)
        self.photograph(layers["photo"], photo, "almanac", stop, index, total, place)
        return layers

    def render(self, background, photo, style, stop, recorded, index, total, place, draw_date=True):
        self.bounds = []
        image = Image.open(background).convert("RGBA").resize(SIZE, Image.Resampling.LANCZOS)
        if style == "almanac":
            image.alpha_composite(Image.new("RGBA", SIZE, (246, 242, 233, 34)))
        elif style == "cinema":
            image = ImageEnhance.Brightness(image).enhance(0.53)
            image.alpha_composite(Image.new("RGBA", SIZE, (20, 30, 28, 28)))
        self.photograph(image, photo, style, stop, index, total, place)
        year, month, day = recorded["date"].split("-")
        country = COUNTRIES.get(stop.country, stop.country)
        if style == "almanac":
            ink, muted, accent = "#253531", "#4b5a53", "#996447"
            self.text(image, "ALPS / A TRAVEL ALMANAC", 53, 38, 10, color=muted, tracking=2)
            if draw_date:
                self.text(image, year, 52, 101, 29, "fraunces", ink)
            self.text(image, "/", 137, 99, 31, "fraunces-italic", accent)
            if draw_date:
                self.text(image, month, 165, 101, 29, "fraunces", ink)
            self.text(image, "/", 219, 99, 31, "fraunces-italic", accent)
            if draw_date:
                self.text(image, day, 250, 65, 92, "fraunces", ink)
            self.line(image, [(53, 156), (360, 156)], "#738379", 0.5)
            self.text(image, stop.name, 50, 182, 57, "fraunces-italic", ink, max_width=560)
            self.text(
                image,
                f"{country}  /  {stop.season.upper()}",
                54,
                259,
                11,
                color=muted,
                tracking=1.6,
            )
            self.line(image, [(54, 293), (77, 293)], accent, 1)
        elif style == "swiss":
            ink, muted, accent = "#233733", "#435751", "#b33d27"
            self.rectangle(image, (54, 38, 63, 47), accent)
            self.text(image, "ALPS — FIELD INDEX", 77, 37, 10, color=ink, weight=600, tracking=1.2)
            self.text(image, f"{year}.{month}.{day}", 50, 82, 57, "grotesk", ink, 500)
            self.line(image, [(54, 154), (438, 154)], ink, 0.7)
            self.rectangle(image, (54, 153, 92, 155), accent)
            self.text(image, stop.name.upper(), 52, 186, 38, "grotesk", ink, 500, max_width=580)
            self.text(image, country, 54, 246, 11, color=ink, weight=500, tracking=2)
            self.text(
                image,
                f"{place['latitude']:.3f}° N / {place['longitude']:.3f}° E",
                54,
                277,
                10,
                color=muted,
                tracking=0.8,
            )
        else:
            ink, muted, accent = "#f3eee1", "#dedbcf", "#d6b17e"
            self.text(image, "ALPS / A PHOTOGRAPHIC JOURNAL", 54, 39, 10, color=muted, tracking=1.7)
            self.text(image, f"{year} / {month} / {day}", 52, 88, 37, "bodoni", ink)
            self.line(image, [(55, 145), (91, 145)], accent, 0.8)
            self.text(image, stop.name, 48, 177, 76, "bodoni-italic", ink, max_width=590)
            self.text(
                image,
                f"{country}  ·  {stop.season.upper()}",
                56,
                281,
                11,
                color=muted,
                tracking=1.8,
            )
        self.text(image, "TERRA CANTATA", 54, 680, 9, color=muted, tracking=2)
        self.text(
            image,
            "EARTH: NASA / TERRAIN: MAPZEN · AWS / © OPENSTREETMAP CONTRIBUTORS",
            1230,
            694,
            6,
            color=muted,
            align="right",
        )
        for text, x0, y0, x1, y1 in self.bounds:
            if not 0 <= x0 < x1 <= SIZE[0] or not 0 <= y0 < y1 <= SIZE[1]:
                raise ValueError(f"Text outside canvas: {text}")
        return image.convert("RGB")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--bindings", type=Path, default=ROOT / ".local/asset-bindings.json")
    parser.add_argument("--fonts", type=Path, default=ROOT / ".local/date-design/fonts")
    parser.add_argument("--out", type=Path, default=ROOT / "artifacts/date-design-v3")
    args = parser.parse_args()
    project = read(ROOT / "examples/alps-six-stops/project.json")
    bindings = read(args.bindings)
    plan = compile_wheel(project, read(ROOT / "presets/combination-wheel.v2.json"))
    base = Path(
        read(Path(bindings["legacy_root"]) / "renders/production-v12/base-render-status.json")[
            "frames_directory"
        ]
    )
    places = {place["id"]: place for place in project["places"]}
    visits = {visit["id"]: visit for visit in project["visits"]}
    assets = {asset["id"]: asset for asset in project["assets"]}
    args.out.mkdir(parents=True, exist_ok=True)
    renderer = Studies(args.fonts)
    records = []
    for index, (stop, clip) in enumerate(zip(plan.stops, project["sequence"]["clips"])):
        asset_id = clip["photo_asset_ids"][0]
        photo = Path(bindings["assets"][asset_id])
        digest = sha256(photo)
        if digest != assets[asset_id]["sha256"]:
            raise ValueError(f"Photo differs from the registered asset: {asset_id}")
        capture = photo_date(photo)
        if not capture["date"]:
            raise ValueError(f"No trustworthy recorded date for study: {asset_id}")
        actual = datetime.fromisoformat(capture["date"])
        quarter = f"{actual.year} Q{(actual.month - 1) // 3 + 1}"
        period = visits[stop.visit_id]["when"]["value"]
        record = {
            "asset_id": asset_id,
            "place_id": stop.place_id,
            "place_name": stop.name,
            "file_name": photo.name,
            "sha256": digest,
            **capture,
            "user_quarter": period,
            "matches_user_quarter": quarter == period,
            "studies": {},
        }
        frame = math.ceil((stop.photo_start + Fraction(4, 5)) * plan.fps) + 1
        for style in STYLES:
            path = args.out / f"{style['id']}-{stop.place_id}.jpg"
            image = renderer.render(
                base / f"frame_{frame:04d}.png",
                photo,
                style["id"],
                stop,
                capture,
                index,
                len(plan.stops),
                places[stop.place_id],
            )
            image.save(path, quality=94, subsampling=0)
            record["studies"][style["id"]] = path.name
        records.append(record)
    report = {
        "status": "design-studies-generated",
        "basis": "Original EXIF capture date; no timezone conversion, no filesystem timestamps",
        "timezone_note": "OffsetTimeOriginal is absent in these six photographs; dates are camera-recorded calendar dates.",
        "records": records,
    }
    evidence = ROOT / "design/date-design-v3"
    evidence.mkdir(parents=True, exist_ok=True)
    (evidence / "photo-dates.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n"
    )
    manifest = {
        "kind": "static design proofs, not a new Blender movie render",
        "resolution": SIZE,
        "styles": STYLES,
        "photos": records,
        "font_sha256": {name: sha256(args.fonts / file) for name, file in FONT_FILES.items()},
    }
    (args.out / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n"
    )
    template = (evidence / "review.html.in").read_text()
    data = json.dumps(manifest, ensure_ascii=False).replace("<", "\\u003c")
    (args.out / "date-design-v3.html").write_text(template.replace("__STUDY_DATA__", data))
    board = Image.new("RGB", (1600, 3 * 980), "#f3f0e8")
    for index, style in enumerate(STYLES):
        top = index * 980
        renderer.text(
            board, f"{style['letter']}  /  {style['name']}", 30, top / SCALE + 18, 19, "grotesk"
        )
        renderer.text(board, style["font"], 770, top / SCALE + 25, 10, "grotesk", align="right")
        image = Image.open(args.out / f"{style['id']}-hallstatt.jpg").resize(
            (1600, 900), Image.Resampling.LANCZOS
        )
        board.paste(image, (0, top + 80))
    board.save(args.out / "three-directions.jpg", quality=93, subsampling=0)
    print(
        json.dumps(
            {
                "photos": len(records),
                "dates_verified": sum(r["matches_user_quarter"] for r in records),
                "design_stills": len(records) * len(STYLES),
                "output": str(args.out),
            },
            ensure_ascii=False,
        )
    )


if __name__ == "__main__":
    main()
