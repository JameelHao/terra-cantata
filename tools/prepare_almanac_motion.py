"""Prepare read-only photo inputs and high-resolution glyphs for Blender."""

from dataclasses import asdict
from fractions import Fraction
import argparse
import json
import math
from pathlib import Path

from PIL import Image, ImageDraw

from design_date_studies import ROOT, Studies, compile_wheel, read, sha256, photo_date
from terra_cantata.presentation.timeline.date_wheel import plan_from_spec


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, default=ROOT / "artifacts/almanac-motion-v1")
    args = parser.parse_args()
    out = args.out.resolve()
    (out / "glyphs").mkdir(parents=True, exist_ok=True)
    (out / "plates").mkdir(exist_ok=True)
    project = read(ROOT / "examples/alps-six-stops/project.json")
    bindings = read(ROOT / ".local/asset-bindings.json")
    font_directory = ROOT / ".local/date-design/fonts"
    renderer = Studies(font_directory)
    legacy_plan = compile_wheel(project, read(ROOT / "presets/combination-wheel.v2.json"))
    base = Path(
        read(Path(bindings["legacy_root"]) / "renders/production-v12/base-render-status.json")[
            "frames_directory"
        ]
    )
    places = {p["id"]: p for p in project["places"]}
    registered = {a["id"]: a for a in project["assets"]}
    cues = []
    for index, settled in ((1, 0), (2, 3), (3, 6)):
        stop = legacy_plan.stops[index]
        asset_id = project["sequence"]["clips"][index]["photo_asset_ids"][0]
        photo = Path(bindings["assets"][asset_id])
        if sha256(photo) != registered[asset_id]["sha256"]:
            raise ValueError(f"Source photograph has changed: {asset_id}")
        capture = photo_date(photo)
        if not capture["date"]:
            raise ValueError(f"No recorded photo date: {asset_id}")
        frame = math.ceil((stop.photo_start + Fraction(4, 5)) * legacy_plan.fps) + 1
        background = base / f"frame_{frame:04d}.png"
        plate = out / "plates" / f"{stop.place_id}.png"
        renderer.render(
            background,
            photo,
            "almanac",
            stop,
            capture,
            index,
            len(legacy_plan.stops),
            places[stop.place_id],
            draw_date=False,
        ).save(plate)
        cues.append(
            {
                "asset_id": asset_id,
                "date": capture["date"],
                "settled_at": settled,
                "place": stop.name,
                "plate": str(plate),
                "plate_sha256": sha256(plate),
                "photo_sha256": sha256(photo),
                "capture": capture,
                "world_frame": str(background),
                "world_frame_sha256": sha256(background),
            }
        )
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
    spec = {
        "schema_version": 1,
        "style": "almanac",
        "kind": "date rotation study; three cached world stills",
        "duration": 8,
        "fps": 24,
        "resolution": [2560, 1440],
        "crop": [92, 108, 748, 286],
        "turn_seconds": 0.8,
        "stagger_seconds": 0.025,
        "step_degrees": 60,
        "radius_factor": 0.95,
        "ink": "#253531",
        "receding_ink": "#7e877e",
        "cues": cues,
        "slots": slots,
        "sprites": sprites,
        "font_sha256": {p.name: sha256(p) for p in font_directory.glob("*.ttf")},
    }
    plan = plan_from_spec(spec)
    states = [
        tuple(asdict(g).items() for g in plan.evaluate_frame(f)) for f in range(plan.frame_count)
    ]
    spec["frame_count"] = plan.frame_count
    spec["unique_date_states"] = len({repr(s) for s in states})
    (out / "spec.json").write_text(json.dumps(spec, ensure_ascii=False, indent=2) + "\n")
    print(
        json.dumps(
            {
                "spec": str(out / "spec.json"),
                "frames": plan.frame_count,
                "unique_date_states": spec["unique_date_states"],
                "dates": [c["date"] for c in cues],
            }
        )
    )


if __name__ == "__main__":
    main()
