"""Prepare the full journey host and album-free weather anthology for any project."""

import argparse
import json
from dataclasses import asdict
from pathlib import Path

import numpy as np
from design_date_studies import ROOT, Studies, compile_wheel, photo_date, read, sha256

from terra_cantata.media.resolve import asset_path, load_bindings
from terra_cantata.presentation.timeline.glyph_assets import calendar_art
from terra_cantata.scene.plan import compile_scene
from terra_cantata.scene.render_size import parse_resolution, with_render
from terra_cantata.weather.library import WeatherLibrary
from terra_cantata.weather.sequence import compile_journey, gallery_anchor
from terra_cantata.weather.visibility import haze_score, visibility_km, with_weather

PAIRS = [
    ("overcast", "sunny"),
    ("sunny", "overcast"),
    ("sunny", "rain"),
    ("sunny", "snow"),
    ("rain", "sunny"),
    ("snow", "partly_cloudy"),
    ("rain", "snow"),
    ("snow", "rain"),
]


def write(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2, default=str) + "\n")


def photo_visibility(clip, project, bindings, weather):
    """Visibility for a stop: the project's value, else estimated from its photo.

    The photograph stays local; only the resulting number enters the spec.
    """
    given = clip["weather"].get("visibility_km")
    if given is not None:
        return {"visibility_km": float(given), "visibility_basis": "project"}
    from PIL import Image, ImageOps

    path = asset_path(clip["photo_asset_ids"][0], project, bindings)
    with Image.open(path) as image:
        image = ImageOps.exif_transpose(image).convert("RGB")
        image.thumbnail((960, 960))
        score = haze_score(np.asarray(image))
    estimate = visibility_km(score)
    km = with_weather(estimate, weather)
    basis = f"photo haze estimate {estimate} km (score {score})"
    if km != estimate:
        basis += f", raised to the {weather} floor"
    return {"visibility_km": km, "visibility_basis": basis}


def weather_basis(project, stops):
    """Where each rendered condition came from, per stop, from the project's own records."""
    clips = {c["id"]: c for c in project["sequence"]["clips"]}
    result = {}
    for stop in stops:
        basis = clips[stop["clip_id"]]["weather"]["basis"].replace("_", " ")
        result.setdefault(stop["weather"], []).append(f"{stop['place']}: {basis}")
    return {k: "; ".join(v) for k, v in result.items()}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument(
        "--reuse-content",
        type=Path,
        help="An earlier spec whose unchanged artwork is reused; default the output's own spec",
    )
    parser.add_argument(
        "--cloud-sprites",
        type=Path,
        default=ROOT / "artifacts/cloud-choreography-v2/sprites/manifest.json",
    )
    parser.add_argument(
        "--project", type=Path, default=ROOT / "examples/alps-six-stops/project.json"
    )
    parser.add_argument("--base-manifest", type=Path, required=True)
    parser.add_argument(
        "--source-blend", type=Path, help="Explicit compatibility scene for an older base manifest"
    )
    parser.add_argument(
        "--allow-partial-base",
        action="store_true",
        help="Prepare only for native scene checks before the full base render is available",
    )
    parser.add_argument(
        "--resolution", type=parse_resolution, help="Render size WxH instead of the project's"
    )
    parser.add_argument(
        "--samples", type=int, help="Cycles samples instead of the preset's, e.g. 8 for a test"
    )
    args = parser.parse_args()
    OUT = args.output.resolve()
    if (OUT / "spec.json").exists() and read(OUT / "spec.json").get("version") == 1:
        raise ValueError(
            "Keep the historical v1 composition intact; choose another output directory"
        )
    sprites = args.cloud_sprites.resolve()
    if not sprites.exists():
        raise ValueError(
            "Cloud sprites are missing; run build_weather_film.py to render assets before preparing"
        )
    if any(sha256(s["path"]) != s["sha256"] for s in read(sprites)["sprites"]):
        raise ValueError("Cloud sprite asset checksum mismatch")
    OUT.mkdir(parents=True, exist_ok=True)
    library_path = ROOT / "presets/weather-library.v1.json"
    library = WeatherLibrary(read(library_path))
    project = read(args.project)
    bindings = load_bindings(ROOT / ".local/asset-bindings.json")
    plan = with_render(
        compile_scene(project, read(ROOT / "presets/world/alps-world.v1.json")),
        args.resolution,
        args.samples,
    )
    baseline = {
        "clips": {
            s["clip_id"]: {
                k: s[k]
                for k in (
                    "travel_start",
                    "arrival",
                    "photo_start",
                    "photo_end",
                    "photo_exit",
                    "clip_end",
                )
            }
            for s in plan["stops"]
        },
        "closing_start": plan["closing_start"],
        "duration_seconds": plan["duration_seconds"],
    }
    baseline_path = OUT / "baseline.json"
    write(baseline_path, baseline)
    base_path = args.base_manifest.resolve()
    base = read(base_path)
    if base["status"] != "complete" and not args.allow_partial_base:
        raise ValueError("Approved Cycles world render is incomplete")
    source_blend = str(args.source_blend.resolve()) if args.source_blend else base["source_blend"]
    if sha256(source_blend) != base["blend_sha256"]:
        raise ValueError("Base scene checksum mismatch")
    if base.get("scene_manifest") and read(base["scene_manifest"])["plan"] != plan:
        raise ValueError("World base belongs to a different scene plan")
    profiles = read(ROOT / "presets/alps-relief.v1.json")["weather_profiles"]
    stops = []
    for clip, stop in zip(project["sequence"]["clips"], plan["stops"]):
        profile = profiles[clip["weather"]["profile_id"]]
        weather = profile["condition"]
        motion = clip.get(
            "cloud_motion",
            profile.get(
                "cloud_motion", "part" if weather in ("sunny", "partly_cloudy") else "gather"
            ),
        )
        stops.append(
            dict(
                clip_id=clip["id"],
                place=stop["name"],
                weather=weather,
                cloud_motion=motion,
                **photo_visibility(clip, project, bindings, weather),
            )
        )
    journey = compile_journey(baseline, stops, library, fps=plan["fps"], cloud_choreography=True)
    reuse = args.reuse_content or OUT / "spec.json"
    previous = read(reuse) if reuse.exists() else None
    spec = {
        "version": 2,
        "cloud_choreography": True,
        "cloud_sprites_manifest": str(sprites),
        "cloud_sprites_sha256": sha256(sprites),
        "fps": plan["fps"],
        "resolution": plan["resolution"],
        "world_pass_resolution": [v // 2 for v in plan["resolution"]],
        "world_pass_samples": min(16, args.samples or 16),
        "library": str(library_path),
        "library_sha256": sha256(library_path),
        "baseline": str(baseline_path),
        "source_blend": source_blend,
        "source_blend_sha256": base["blend_sha256"],
        "base_manifest": str(base_path),
        "base_manifest_sha256": sha256(base_path),
        "base_complete": base["status"] == "complete",
        "stops": stops,
        "duration": float(journey.duration),
        "frame_count": round(journey.duration * plan["fps"]),
        "anchors": {},
        "visits": [],
        "weather_basis": weather_basis(project, stops),
        "gallery": {
            "fps": 24,
            "native_fps": 12,
            "segment_seconds": 5.5,
            "trigger_seconds": 0.75,
            "pairs": PAIRS,
            "duration": len(PAIRS) * 5.5,
        },
    }
    renderer = Studies(ROOT / ".local/date-design/fonts")
    wheel = compile_wheel(project, read(ROOT / "presets/combination-wheel.v2.json"))
    date = calendar_art(OUT / "date", renderer)
    date.update(
        duration=spec["duration"],
        frame_count=spec["frame_count"],
        fps=spec["fps"],
        cues=[],
        kind="Full journey: actual EXIF dates; turn only changed digits",
    )
    date.pop("unique_date_states", None)
    for i, (visit, stop) in enumerate(zip(journey.visits, wheel.stops)):
        cue = baseline["clips"][visit.id]
        key = visit.id.removeprefix("clip-")
        reference = round((cue["photo_start"] + 0.9) * spec["fps"]) + 1
        spec["anchors"][key] = {
            "flag": visit.place,
            "place_id": stop.place_id,
            "reference_frame": reference,
        }
        asset = project["sequence"]["clips"][i]["photo_asset_ids"][0]
        path = asset_path(asset, project, bindings)
        capture = photo_date(path)
        clip = project["sequence"]["clips"][i]
        when = next(v["when"] for v in project["visits"] if v["id"] == clip["visit_id"])
        expected = next(a["sha256"] for a in project["assets"] if a["id"] == asset)
        if sha256(path) != expected:
            raise ValueError("Photo changed: " + asset)
        place = next(p for p in project["places"] if p["id"] == stop.place_id)
        layers = renderer.almanac_layers(path, stop, i, len(stops), place)
        art = {}
        for name, im in layers.items():
            target = OUT / "artwork" / f"{key}-{name}.png"
            target.parent.mkdir(exist_ok=True)
            im.save(target)
            art[name] = {"path": str(target), "sha256": sha256(target)}
        crop = layers["photo"].getbbox()
        texture = OUT / "artwork" / f"{key}-card.png"
        layers["photo"].crop(crop).save(texture)
        card = {
            "duration": 1,
            "fps": 24,
            "resolution": spec["resolution"],
            "camera_z": 20,
            "lens_mm": 50,
            "sensor_width_mm": 36,
            "texture": str(texture),
            "texture_sha256": sha256(texture),
            # Placement in the rendered frame; the layers are drawn on a design canvas.
            "crop": [round(v * spec["resolution"][0] / layers["photo"].width) for v in crop],
            "reveal": [0, 0.5],
            "motion": {
                "start_z": 8.25,
                "settled_z": 8.8,
                "start_yaw": -10,
                "settled_yaw": -2.4,
                "start_scale": 0.96,
                "start_drop": 0.018,
            },
        }
        card_path = OUT / "cards" / key / "spec.json"
        write(card_path, card)
        # Reuse unchanged layers independently: translating a caption does not
        # invalidate a photo-only native card pass.
        if previous:
            old = next((v for v in previous["visits"] if v["id"] == visit.id), None)
        else:
            old = None
        if old:
            for name, layer in art.items():
                cached = old["art"].get(name)
                if (
                    cached
                    and cached["sha256"] == layer["sha256"]
                    and sha256(cached["path"]) == layer["sha256"]
                ):
                    art[name] = cached
            old_card = read(old["card_spec"])
            comparable = dict(card, texture=old_card["texture"])
            if comparable == old_card and sha256(old_card["texture"]) == old_card["texture_sha256"]:
                card_path = Path(old["card_spec"])
        spec["visits"].append(
            {
                "id": visit.id,
                "anchor": key,
                "name": visit.place,
                "label": place["name"],
                "travel": float(visit.travel),
                "arrival": float(visit.arrival),
                "departure": float(visit.departure),
                "source_arrival": float(visit.source_arrival),
                "source_departure": float(visit.source_departure),
                "weather": visit.weather,
                "recipe": visit.plan.recipe_id,
                "weather_start": float(visit.plan.start),
                "lead_end": float(visit.plan.start + visit.plan.lead_end),
                "photo_open": float(visit.photo_open),
                "photo_full": float(visit.photo_full),
                "photo_fade": float(visit.photo_fade),
                "photo_end": float(visit.photo_end),
                "art": art,
                "card_spec": str(card_path),
                "capture": capture,
                "cloud_motion": asdict(visit.cloud_motion) if visit.cloud_motion else None,
                "cloud_layout": [asdict(c) for c in visit.cloud_layout or ()],
                "visibility_km": visit.visibility_km,
                "visibility_basis": stops[i].get("visibility_basis"),
            }
        )
        date["cues"].append(
            {
                "asset_id": asset,
                # The reviewed visit date: EXIF wall time can be in the camera's home zone.
                "date": when["value"] if when["precision"] == "date" else capture["date"],
                "settled_at": 0 if i == 0 else float(visit.arrival) + date["turn_seconds"],
                "place": visit.place,
                "photo_sha256": sha256(path),
                "capture": capture,
            }
        )
    spec["gallery"]["anchor"] = gallery_anchor(spec)
    spec["closing"] = float(journey.closing)
    # Only the optional historical anthology uses the old whole-frame veils.
    # The full v2 journey uses independently moving cloud banks exclusively.
    spec["screen_cloud_source"] = {}
    for layer in ("background", "foreground"):
        latest = ROOT / "artifacts/terrain-weather-v2" / layer / "latest.json"
        if latest.exists():
            spec["screen_cloud_source"][layer] = read(latest)["manifest"]
    date_path = OUT / "date/spec.json"
    write(date_path, date)
    if previous and read(previous["date_spec"]) == date:
        date_path = Path(previous["date_spec"])
    spec["date_spec"] = str(date_path)
    spec["route_contract"] = {
        "base": "original animated Cycles beauty, never fixed study frames",
        "flights": "every original source frame, unchanged speed",
        "trail": "original terrain-following moving tail, fades behind the leading point",
        "closing": "all original 96 panorama frames with all visited flags",
        "weather": "arrival only; clear before the next geographic flight",
    }
    write(OUT / "spec.json", spec)
    print(
        json.dumps(
            {
                "spec": str(OUT / "spec.json"),
                "seconds": spec["duration"],
                "frames": spec["frame_count"],
                "gallery_seconds": spec["gallery"]["duration"],
                "visits": [
                    {k: v[k] for k in ("name", "arrival", "photo_open", "departure", "recipe")}
                    for v in spec["visits"]
                ],
            },
            ensure_ascii=False,
        )
    )


if __name__ == "__main__":
    main()
