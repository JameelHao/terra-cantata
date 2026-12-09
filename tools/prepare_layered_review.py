"""Reuse approved cloud forms and place the photo between native volume passes."""

import argparse
import copy
import json
import subprocess
import sys
from pathlib import Path

from design_date_studies import ROOT, Studies, compile_wheel, read, sha256

from terra_cantata.weather.world import validate_world_clouds


def write(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, default=ROOT / "artifacts/terrain-weather-v2")
    parser.add_argument("--design", type=Path, default=ROOT / "presets/layered-arrival.v2.json")
    args = parser.parse_args()
    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=True)
    design_path = args.design.resolve()
    design = read(design_path)
    base_version = design.get("world_base_version", "production-v12")
    reference = ROOT / "presets" / design["reference_cloud_preset"]
    full = read(reference)
    full.update(
        id=design["id"],
        duration=design["duration"],
        trigger=design["trigger"],
        daylight=design["daylight"],
    )
    full["snow"].update(count=0, basis="Sunbreak design; no precipitation")
    for bank in full["banks"]:
        for key in ("start", "end"):
            bank[key] *= design["cloud_time_scale"]
    full["coverage"] = {"peak_min": 0.85, "peak_max": 1, "end_max": 0.01, "center_max": 1}
    full_path = out / "weather-spec.json"
    write(full_path, full)
    layers = {}
    assigned = []
    for layer in ("background", "foreground"):
        spec = copy.deepcopy(full)
        spec["banks"] = [b for b in full["banks"] if b["id"] in design[layer + "_banks"]]
        assigned += [b["id"] for b in spec["banks"]]
        path = out / (layer + "-spec.json")
        write(path, spec)
        layers[layer] = {"preset": str(path), "latest": str(out / layer / "latest.json")}
    if sorted(assigned) != sorted(b["id"] for b in full["banks"]):
        raise ValueError("Every approved cloud bank must appear in exactly one layer")
    subprocess.run(
        [
            sys.executable,
            str(ROOT / "tools/prepare_arrival_review.py"),
            "--preset",
            str(full_path),
            "--clip-id",
            "clip-lake-maggiore",
            "--source-start",
            "34",
            "--base-version",
            base_version,
            "--out",
            str(out),
        ],
        check=True,
        stdout=subprocess.DEVNULL,
    )
    project, bindings = (
        read(ROOT / "examples/alps-six-stops/project.json"),
        read(ROOT / ".local/asset-bindings.json"),
    )
    stop = compile_wheel(project, read(ROOT / "presets/combination-wheel.v2.json")).stops[5]
    place = next(p for p in project["places"] if p["id"] == stop.place_id)
    renderer = Studies(ROOT / ".local/date-design/fonts")
    art = renderer.almanac_layers(bindings["assets"]["photo-lake-maggiore"], stop, 5, 6, place)[
        "photo"
    ]
    crop = art.getbbox()
    texture = out / "photo-card.png"
    art.crop(crop).save(texture)
    card = {
        "duration": full["duration"],
        "fps": full["fps"],
        "resolution": full["output_resolution"],
        "camera_z": full["camera_z"],
        "lens_mm": full["lens_mm"],
        "sensor_width_mm": full["sensor_width_mm"],
        "texture": str(texture),
        "texture_sha256": sha256(texture),
        "crop": list(crop),
        "reveal": design["trigger"]["photo_reveal"],
        "motion": design["card"],
    }
    card_path = out / "card-spec.json"
    write(card_path, card)
    review = read(out / "review-spec.json")
    audit_path = Path(bindings["legacy_root"]) / "renders" / base_version / "base-scene-audit.json"
    audit = read(audit_path)
    world_objects = validate_world_clouds(read(review["base_manifest"]), audit, place["name"])
    review["world_weather"] = {
        "required": True,
        "audit": str(audit_path),
        "audit_sha256": sha256(audit_path),
        "base_manifest_sha256": sha256(review["base_manifest"]),
        "place_name": place["name"],
        "cloud_objects": world_objects,
        "blend_sha256": audit["blend_sha256"],
        "role": "Native clouds in the terrain scene, independent of camera-space photo clouds",
    }
    review["layers"] = layers | {
        "card": {"spec": str(card_path), "latest": str(out / "card/latest.json")}
    }
    review["layer_design"] = {
        "preset": str(design_path),
        "sha256": sha256(design_path),
        "reference_preset": str(reference),
        "reference_sha256": sha256(reference),
        "composition_order": design["composition_order"],
    }
    write(out / "review-spec.json", review)
    print(
        json.dumps(
            {"review": str(out / "review-spec.json"), "clouds": assigned, "card": str(card_path)},
            ensure_ascii=False,
        )
    )


if __name__ == "__main__":
    main()
