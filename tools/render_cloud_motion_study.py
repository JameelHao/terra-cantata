"""Two native Cycles studies: overcast bank formation and cloud opening.

The two ground frames are relit in the original scene. Moving world clouds
then use the same camera and actual terrain holdout. No photographs are read.
"""

import argparse
import hashlib
import json
import sys
import time
from dataclasses import asdict
from pathlib import Path

import bpy

# Blender runs this script with its bundled Python, which cannot see the editable
# install, so the source tree is added to the import path explicitly.
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from terra_cantata.adapters.blender.weather import WorldWeatherRenderer
from terra_cantata.weather.cloud_choreography import CloudChoreography
from terra_cantata.weather.library import WeatherLibrary


def read(path):
    return json.loads(Path(path).read_text())


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def write(path, data):
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n")
    tmp.replace(path)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--output", type=Path, required=True)
    p.add_argument("--proof", action="store_true")
    args = p.parse_args(sys.argv[sys.argv.index("--") + 1 :])
    out = args.output
    out.mkdir(parents=True, exist_ok=True)
    base = read(ROOT / "artifacts/weather-complete-v1/spec.json")
    library = WeatherLibrary(read(base["library"]))
    plan = library.compile("overcast", "overcast", seed=2026)
    scenes = [{"anchor": "como", "kind": "gather"}, {"anchor": "salzburg", "kind": "part"}]
    for s in scenes:
        s["reference_frame"] = base["anchors"][s["anchor"]]["reference_frame"]
        s["motion"] = asdict(CloudChoreography(0.50, s["kind"], exit_at=6.3))
    provenance = {
        "blender": bpy.app.version_string,
        "source": sha(base["source_blend"]),
        "motion": sha(ROOT / "src/terra_cantata/weather/cloud_choreography.py"),
        "adapter": sha(ROOT / "src/terra_cantata/adapters/blender/weather.py"),
        "material": sha(ROOT / "src/terra_cantata/adapters/blender/cloud_geometry.py"),
        "tool": sha(__file__),
        "library": sha(base["library"]),
    }
    fingerprint = hashlib.sha256(json.dumps(provenance, sort_keys=True).encode()).hexdigest()
    cache = out / ("cycles-" + fingerprint[:12])
    cache.mkdir(exist_ok=True)
    path = cache / "manifest.json"
    previous = read(path) if path.exists() else {}
    report = {
        "status": "rendering",
        "fingerprint": fingerprint,
        "provenance": provenance,
        "fps": 24,
        "segment_seconds": 8,
        "resolution": [2560, 1440],
        "world_resolution": [1280, 720],
        "world_samples": 16,
        "scenes": scenes,
        "frames_directory": str(cache),
        "rendered": previous.get("rendered", {}),
        "ground": previous.get("ground", {}),
        "weather": "overcast",
        "no_sunbeams": True,
        "new_ground_light": "Original terrain relit with broad overcast key and soft ambient",
        "cloud_depth": "actual 3D volumes and sampled terrain holdout; screen banks are separate",
    }
    write(path, report)
    write(out / "world-latest.json", {"manifest": str(path)})
    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    scene.cycles.samples = 24
    scene.cycles.use_denoising = True
    scene.cycles.denoising_use_gpu = True
    scene.cycles.use_adaptive_sampling = True
    scene.cycles.adaptive_threshold = 0.025
    prefs = bpy.context.preferences.addons["cycles"].preferences
    prefs.compute_device_type = "METAL"
    prefs.get_devices()
    devices = [d for d in prefs.devices if d.type == "METAL"]
    if not devices:
        raise RuntimeError("Metal device unavailable")
    for d in prefs.devices:
        d.use = d.type == "METAL"
    scene.cycles.device = "GPU"
    scene.render.use_persistent_data = True
    scene.render.resolution_x, scene.render.resolution_y = report["resolution"]
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGBA"
    scene.render.image_settings.color_depth = "8"
    scene.render.film_transparent = False
    scene.use_nodes = False
    sun = bpy.data.objects["V9 / broad seasonal key sun"]
    sun.data.animation_data_clear()
    old_energy = sun.data.energy
    sun.data.energy = old_energy * 0.36
    sun.data.angle = 1.35
    # An overcast sky changes terrain illumination, not merely overlay colour.
    scene.world = bpy.data.worlds.new("Cloud study / overcast sky")
    scene.world.use_nodes = True
    sky = scene.world.node_tree.nodes["Background"]
    sky.inputs["Color"].default_value = (0.68, 0.74, 0.80, 1)
    sky.inputs["Strength"].default_value = 0.6
    for s in scenes:
        name = s["anchor"]
        target = cache / (name + "-ground.png")
        if (
            name in report["ground"]
            and target.exists()
            and sha(target) == report["ground"][name]["sha256"]
        ):
            continue
        scene.frame_set(s["reference_frame"])
        scene.render.filepath = str(target)
        bpy.ops.render.render(write_still=True)
        report["ground"][name] = {"path": str(target), "sha256": sha(target)}
        write(path, report)
        print("CLOUD_GROUND_READY", name, flush=True)
    anchors = {s["anchor"]: base["anchors"][s["anchor"]] for s in scenes}
    renderer = WorldWeatherRenderer(
        scene,
        library.registry,
        anchors,
        resolution=report["world_resolution"],
        samples=report["world_samples"],
    )
    wanted = [19, 31, 44, 58, 76, 106, 142, 162, 179] if args.proof else range(192)
    for s in scenes:
        cue = CloudChoreography(**s["motion"])
        for f in wanted:
            t = f / 24
            key = f"{s['anchor']}_{f:04d}"
            target = cache / (key + ".png")
            if (
                key in report["rendered"]
                and target.exists()
                and sha(target) == report["rendered"][key]["sha256"]
            ):
                continue
            renderer.begin(s["anchor"], s["reference_frame"])
            actors = renderer.apply(plan.evaluate(t), cloud_motion=cue)
            scene.render.filepath = str(target)
            begun = time.monotonic()
            bpy.ops.render.render(write_still=True)
            report["rendered"][key] = {
                "sha256": sha(target),
                "time": t,
                "actors": actors,
                "phase": cue.phase(t),
                "seconds": round(time.monotonic() - begun, 3),
            }
            write(path, report)
            if f % 24 == 0 or args.proof:
                print(
                    "CLOUD_MOTION_PROGRESS",
                    s["anchor"],
                    f,
                    192,
                    len(report["rendered"]),
                    flush=True,
                )
    report["status"] = (
        "complete"
        if all(f"{s['anchor']}_{f:04d}" in report["rendered"] for s in scenes for f in range(192))
        else "proofs"
    )
    write(path, report)
    print("CLOUD_MOTION_READY", path, report["status"], flush=True)


if __name__ == "__main__":
    main()
