"""Render the preview's fresh world and 3D weather in one sequential Blender job."""

import argparse
import hashlib
import json
import math
import sys
import time
from fractions import Fraction
from pathlib import Path

# Blender runs this script with its bundled Python, which cannot see the editable
# install, so the source tree is added to the import path explicitly.
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from terra_cantata.geography.assets import digest
from terra_cantata.scene.preview import PreviewTimeline
from terra_cantata.weather.library import WeatherLibrary
from terra_cantata.weather.lighting import weather_light
from terra_cantata.weather.sequence import compile_journey


def read(p):
    return json.loads(Path(p).read_text())


def write(p, value):
    temp = p.with_suffix(".tmp")
    temp.write_text(json.dumps(value, indent=2) + "\n")
    temp.replace(p)


def main():
    import bpy

    from terra_cantata.adapters.blender.weather import WorldWeatherRenderer
    from terra_cantata.adapters.blender.world_lighting import apply_weather_light, configure_cycles

    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--spec", type=Path, required=True)
    p.add_argument(
        "--frames", help="Optional zero-based proof frames; omit for the complete preview"
    )
    p.add_argument(
        "--cold",
        action="store_true",
        help="Disable stable-hold geometry reuse for comparison checks",
    )
    a = p.parse_args(sys.argv[sys.argv.index("--") + 1 :])
    spec = read(a.spec)
    if (
        Path(bpy.data.filepath).resolve() != Path(spec["source_blend"]).resolve()
        or digest(spec["source_blend"]) != spec["source_blend_sha256"]
    ):
        raise ValueError("Load the exact repository-built source scene")
    if digest(spec["journey_spec"]) != spec["journey_sha256"]:
        raise ValueError("Journey specification changed")
    if (
        spec.get("weather_evidence")
        and digest(spec["weather_evidence"]["path"]) != spec["weather_evidence"]["sha256"]
    ):
        raise ValueError("Weather evidence changed; prepare the preview again")
    source = read(spec["journey_spec"])
    timeline = PreviewTimeline(spec["segments"])
    library = WeatherLibrary(read(source["library"]))
    journey = compile_journey(
        read(source["baseline"]),
        source["stops"],
        library,
        fps=source["fps"],
        cloud_choreography=True,
    )
    modules = [
        Path(__file__),
        ROOT / "src/terra_cantata/scene/preview.py",
        ROOT / "src/terra_cantata/adapters/blender/weather.py",
        ROOT / "src/terra_cantata/adapters/blender/cloud_geometry.py",
        ROOT / "src/terra_cantata/adapters/blender/world_lighting.py",
        ROOT / "src/terra_cantata/weather/sequence.py",
        ROOT / "src/terra_cantata/weather/cloud_choreography.py",
        ROOT / "src/terra_cantata/weather/composition.py",
        ROOT / "src/terra_cantata/weather/library.py",
        ROOT / "src/terra_cantata/weather/lighting.py",
    ]
    provenance = {
        "spec": digest(a.spec),
        "blender": bpy.app.version_string,
        "cache_policy": "cold" if a.cold else "freeze-static-terrain-holds",
        "code": {str(f.relative_to(ROOT)): digest(f) for f in modules},
    }
    fingerprint = hashlib.sha256(json.dumps(provenance, sort_keys=True).encode()).hexdigest()
    out = a.spec.parent / ("native-" + fingerprint[:12])
    out.mkdir(parents=True, exist_ok=True)
    mp = out / "manifest.json"
    old = read(mp) if mp.exists() else {}
    manifest = {
        "status": "partial",
        "provenance": provenance,
        "fingerprint": fingerprint,
        "frames_directory": str(out.resolve()),
        "resolution": spec["resolution"],
        "weather_resolution": spec["weather_resolution"],
        "samples": spec["samples"],
        "frame_count": spec["frame_count"],
        "base": old.get("base", {}),
        "weather": old.get("weather", {}),
    }
    selected = (
        list(range(spec["frame_count"]))
        if not a.frames
        else sorted(set(map(int, a.frames.split(","))))
    )
    if any(f < 0 or f >= spec["frame_count"] for f in selected):
        raise ValueError("Frame outside preview")
    jobs = []
    for f in range(spec["frame_count"]):
        clock = timeline.source_time(Fraction(f, spec["fps"]))
        v = journey.active(clock)
        position = float(journey.source_time(clock) * source["fps"]) + 1
        frame = v.weather_frame(clock) if v and clock >= v.arrival else None
        native = frame is not None and any(
            e.space == "world_3d" and e.role != "sunlight" and e.strength > 0.0001
            for e in frame.effects
        )
        jobs.append((f, clock, v, position, frame, native))
    manifest["required_weather"] = [f for f, _, _, _, _, native in jobs if native]
    write(mp, manifest)
    write(a.spec.parent / "native-latest.json", {"manifest": str(mp.resolve())})
    scene = bpy.context.scene
    manifest["device"] = configure_cycles(
        scene, {"samples": spec["samples"], "exposure": scene.view_settings.exposure}
    )
    scene.render.resolution_x, scene.render.resolution_y = spec["resolution"]
    scene.render.resolution_percentage = 100
    scene.render.use_persistent_data = False
    begun = time.monotonic()
    done = 0
    weather_sun = next((o for o in scene.objects if o.get("tc.role") == "key_light"), None)
    sun_animation = weather_sun.data.animation_data if weather_sun else None
    sun_action = sun_animation.action if sun_animation else None
    sun_slot = sun_animation.action_slot if sun_animation else None
    initial_sun_energy = weather_sun.data.energy if weather_sun else None

    def restore_sun_animation():
        if sun_action:
            sun_animation.action = sun_action
            if sun_slot is not None:
                sun_animation.action_slot = sun_slot

    def valid(kind, f):
        cached = manifest[kind].get(str(f))
        path = out / f"{kind}_{f:04d}.png"
        return cached and path.exists() and digest(path) == cached["sha256"]

    def render(kind, f, position, extra=None):
        nonlocal done
        target = out / f"{kind}_{f:04d}.png"
        temp = out / f"{kind}_{f:04d}.partial.png"
        scene.render.filepath = str(temp)
        start = time.monotonic()
        bpy.ops.render.render(write_still=True)
        temp.replace(target)
        record = {
            "sha256": digest(target),
            "source_frame": position,
            "seconds": round(time.monotonic() - start, 3),
        }
        if extra:
            record.update(extra)
        manifest[kind][str(f)] = record
        write(mp, manifest)
        done += 1
        if done % 12 == 0 or a.frames:
            print(
                "PREVIEW_PROGRESS",
                kind,
                len(manifest[kind]),
                "elapsed",
                round(time.monotonic() - begun),
                "frame",
                f,
                flush=True,
            )

    previous_surface = None
    frozen_actions = []
    frozen_visit = None

    def restore_terrain():
        nonlocal frozen_visit
        for owner, action, slot in frozen_actions:
            owner.animation_data.action = action
            if slot is not None:
                owner.animation_data.action_slot = slot
        frozen_actions.clear()
        frozen_visit = None

    def freeze_terrain(visit_id):
        nonlocal frozen_visit
        owners = []
        for obj in scene.objects:
            if obj.get("tc.role") not in ("terrain", "terrain_focus"):
                continue
            owners.append(obj)
            if obj.data.shape_keys:
                owners.append(obj.data.shape_keys)
            owners.extend(m.node_group for m in obj.modifiers if m.type == "NODES")
        for owner in owners:
            animation = owner.animation_data
            if animation and animation.action:
                frozen_actions.append((owner, animation.action, animation.action_slot))
                animation.action = None
        frozen_visit = visit_id

    for f, clock, v, position, _frame, _native in jobs:
        if f not in selected or valid("base", f):
            continue
        held = timeline.segment(Fraction(f, spec["fps"])).kind == "hold"
        if frozen_actions and (not held or frozen_visit != v.id):
            scene.render.use_persistent_data = False
            restore_terrain()
            previous_surface = None
        if spec.get("ground_weather_lighting"):
            restore_sun_animation()
        whole = math.floor(position)
        scene.frame_set(whole, subframe=position - whole)
        bpy.context.view_layer.update()
        lighting = None
        if spec.get("ground_weather_lighting"):
            if weather_sun is None:
                raise ValueError("Repository-built seasonal key light is missing")
            seasonal_energy = weather_sun.data.energy if sun_action else initial_sun_energy
            # A render reevaluates animation. Temporarily detach the key-light
            # action after sampling it, or it would overwrite this weather.
            if sun_action:
                sun_animation.action = None
            lighting = apply_weather_light(
                scene, weather_light(journey, clock), seasonal_energy=seasonal_energy
            )
        # Reuse acceleration structures only during unchanged, fully refined
        # held shots. Flights, moving terrain seams and live route geometry use
        # cold renders, retaining the source world's LOD/black-frame repair.
        shown = [o for o in scene.objects if o.type in ("MESH", "CURVE") and not o.hide_render]
        relief = [o for o in shown if o.get("tc.role") in ("terrain", "terrain_focus")]
        morphs = tuple(
            (o.name, tuple(round(k.value, 7) for k in o.data.shape_keys.key_blocks[1:]))
            for o in relief
            if o.data.shape_keys
        )
        surface = (tuple(o.name for o in shown), morphs)
        settled = all(
            abs(value) < 1e-6 or abs(value - 1) < 1e-6 for _, values in morphs for value in values
        )
        static = held and settled and not any(o.get("tc.role") == "route" for o in shown)
        if not a.cold and static and not frozen_actions:
            freeze_terrain(v.id)
        reusable = not a.cold and surface == previous_surface and static
        scene.render.use_persistent_data = reusable
        previous_surface = surface
        visible = sorted(
            o["tc.place_id"]
            for o in scene.objects
            if o.get("tc.role") == "flag" and not all(c.hide_render for c in o.children)
        )
        render(
            "base",
            f,
            position,
            {"visible_flags": visible, "stable_hold_cache": reusable, "lighting": lighting},
        )
    print("PREVIEW_BASE_READY", len(manifest["base"]), spec["frame_count"], flush=True)
    restore_terrain()
    restore_sun_animation()
    selected_weather = [
        j for j in jobs if j[0] in selected and j[-1] and not valid("weather", j[0])
    ]
    if selected_weather:
        scene.render.use_persistent_data = False
        anchors = {v["anchor"]: source["anchors"][v["anchor"]] for v in source["visits"][:3]}
        renderer = WorldWeatherRenderer(
            scene,
            library.registry,
            anchors,
            resolution=spec["weather_resolution"],
            samples=spec["weather_samples"],
        )
        for f, _clock, v, position, frame, _native in selected_weather:
            whole = math.floor(position)
            renderer.begin(v.id.removeprefix("clip-"), whole)
            scene.frame_set(whole, subframe=position - whole)
            bpy.context.view_layer.update()
            actors = renderer.apply(frame, cloud_motion=v.cloud_motion)
            lighting = manifest["base"][str(f)].get("lighting")
            if lighting:
                apply_weather_light(scene, lighting)
            render(
                "weather",
                f,
                position,
                {
                    "visit": v.id,
                    "actors": actors,
                    "world_roles": sorted(
                        {e.role for e in frame.active_effects if e.space == "world_3d"}
                    ),
                    "lighting": lighting,
                },
            )
    complete = all(valid("base", f) for f in range(spec["frame_count"])) and all(
        valid("weather", f) for f in manifest["required_weather"]
    )
    manifest["status"] = "complete" if complete else "partial"
    write(mp, manifest)
    print("PREVIEW_NATIVE_READY", manifest["status"], str(mp), flush=True)


if __name__ == "__main__":
    main()
