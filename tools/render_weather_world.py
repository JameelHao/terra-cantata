"""Render deterministic Cycles weather passes, sequentially and resumably."""

import argparse
import hashlib
import json
import math
import os
import sys
import time
from fractions import Fraction
from pathlib import Path

# Blender runs this script with its bundled Python, which cannot see the editable
# install, so the source tree is added to the import path explicitly.
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from terra_cantata.weather.library import WeatherLibrary
from terra_cantata.weather.sequence import compile_journey, gallery_anchor


def read(path):
    return json.loads(Path(path).read_text())


def digest(path):
    with Path(path).open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def write(path, value):
    temp = path.with_suffix(".tmp")
    temp.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n")
    temp.replace(path)


def requests(spec, library):
    journey = compile_journey(
        read(spec["baseline"]),
        spec["stops"],
        library,
        fps=spec["fps"],
        cloud_choreography=spec.get("cloud_choreography", False),
    )
    for f in range(spec["frame_count"]):
        t = Fraction(f, spec["fps"])
        v = journey.active(t)
        if not v or t < v.arrival:
            continue
        frame = v.weather_frame(t)
        if not any(
            e.space == "world_3d" and e.role != "sunlight" and e.strength > 0.0001
            for e in frame.effects
        ):
            continue
        yield (
            f"journey_{f:04d}",
            v.id.removeprefix("clip-"),
            round(journey.source_time(t) * spec["fps"]) + 1,
            frame,
            v.cloud_motion,
            t,
            v.cloud_layout,
        )
    g = spec["gallery"]
    n = round(g["segment_seconds"] * g["native_fps"])
    for index, (old, new) in enumerate(g["pairs"]):
        start = Fraction(index) * Fraction(str(g["segment_seconds"]))
        plan = library.compile(old, new, at=start + Fraction(str(g["trigger_seconds"])), seed=2026)
        for f in range(n + 1):
            t = start + Fraction(f, g["native_fps"])
            yield (
                f"gallery_{index:02d}_{f:03d}",
                gallery_anchor(spec),
                spec["anchors"][gallery_anchor(spec)]["reference_frame"],
                plan.evaluate(t),
                None,
                t,
                None,
            )


def main():
    import bpy

    from terra_cantata.adapters.blender.weather import WorldWeatherRenderer

    p = argparse.ArgumentParser()
    p.add_argument("--spec", type=Path, required=True)
    p.add_argument("--proof", action="store_true")
    p.add_argument("--group", choices=("all", "journey", "gallery"), default="all")
    p.add_argument(
        "--check-only",
        action="store_true",
        help="Exercise native scene setup and actors without rendering images",
    )
    args = p.parse_args(sys.argv[sys.argv.index("--") + 1 :])
    spec = read(args.spec)
    library = WeatherLibrary(read(spec["library"]))
    if (
        digest(spec["library"]) != spec["library_sha256"]
        or digest(spec["source_blend"]) != spec["source_blend_sha256"]
    ):
        raise ValueError("Weather/source scene changed")
    if Path(bpy.data.filepath).resolve() != Path(spec["source_blend"]).resolve():
        raise ValueError("Load the spec source_blend before running the world renderer")
    files = [
        Path(__file__),
        ROOT / "src/terra_cantata/adapters/blender/weather.py",
        ROOT / "src/terra_cantata/adapters/blender/cloud_geometry.py",
        ROOT / "src/terra_cantata/weather/sequence.py",
        ROOT / "src/terra_cantata/weather/cloud_choreography.py",
        ROOT / "src/terra_cantata/weather/composition.py",
        ROOT / "src/terra_cantata/weather/library.py",
    ]
    provenance = {
        "spec": digest(args.spec),
        "blender": bpy.app.version_string,
        **{str(f.relative_to(ROOT)): digest(f) for f in files},
    }
    fingerprint = hashlib.sha256(json.dumps(provenance, sort_keys=True).encode()).hexdigest()
    if args.check_only:
        jobs = list(requests(spec, library))
        renderer = WorldWeatherRenderer(
            bpy.context.scene,
            library.registry,
            spec["anchors"],
            resolution=spec["world_pass_resolution"],
            samples=spec["world_pass_samples"],
        )
        checks = []
        for visit in spec["visits"]:
            local = [j for j in jobs if j[0].startswith("journey_") and j[1] == visit["anchor"]]
            held = min(local, key=lambda j: abs(float(j[5]) - visit["photo_full"] - 0.25))
            for key, anchor, source_frame, frame, motion, clock, clouds in (
                local[0],
                held,
                local[-1],
            ):
                renderer.begin(anchor, source_frame)
                actors = renderer.apply(frame, cloud_motion=motion, cloud_layout=clouds)
                assert all(math.isfinite(v) for actor in actors for v in actor.get("location", []))
                if key == held[0]:
                    volumes = [actor for actor in actors if actor["kind"] == "volume"]
                    assert volumes, "No native cloud actors during the photo hold"
                    # Moving the camera must not drag the world clouds with it.
                    renderer.begin(anchor, local[-1][2])
                    again = renderer.apply(frame, cloud_motion=motion, cloud_layout=clouds)
                    assert [a["location"] for a in again if a["kind"] == "volume"] == [
                        a["location"] for a in volumes
                    ]
                checks.append(
                    {
                        "key": key,
                        "anchor": anchor,
                        "source_frame": source_frame,
                        "actors": len(actors),
                        "cloud_phase": motion.phase(float(clock)) if motion else None,
                    }
                )
        report = {
            "status": "passed",
            "provenance": provenance,
            "render_invocations": 0,
            "source_file_written": False,
            "checks": checks,
            "world_clouds_fixed_in_earth_coordinates": True,
        }
        write(args.spec.parent / "scene-check.json", report)
        print("WEATHER_SCENE_CHECK_READY", json.dumps(report), flush=True)
        return
    out = args.spec.parent / "world" / ("cycles-" + fingerprint[:12])
    out.mkdir(parents=True, exist_ok=True)
    manifest = out / "manifest.json"
    previous = read(manifest) if manifest.exists() else {}
    jobs = list(requests(spec, library))
    keys = [j[0] for j in jobs]
    report = {
        "status": "rendering",
        "fingerprint": fingerprint,
        "provenance": provenance,
        "source_blend_sha256": spec["source_blend_sha256"],
        "engine": "CYCLES",
        "device": "METAL",
        "resolution": spec["world_pass_resolution"],
        "samples": spec["world_pass_samples"],
        "occlusion": "64 x 64 local terrain heightfield, sampled from the original Blender geometry; holdout",
        "ground_light": "Approved cached Cycles world pass; weather light affects native volumes/particles",
        "cloud_space": "Arrival-camera reference projected onto elevated Earth; held camera remains animated with native parallax",
        "gallery_native_fps": spec["gallery"]["native_fps"],
        "journey_native_fps": spec["fps"],
        "required_frames": keys,
        "frames_directory": str(out),
        "rendered": previous.get("rendered", {}),
    }
    write(manifest, report)
    write(out.parent / "latest.json", {"manifest": str(manifest)})
    selected = jobs
    if args.group != "all":
        selected = [j for j in selected if j[0].startswith(args.group)]
    if args.proof:
        chosen = {
            "journey_0216",
            "journey_0838",
            "journey_1284",
            "gallery_00_050",
            "gallery_02_050",
            "gallery_03_050",
            "gallery_06_025",
        }
        selected = [j for j in selected if j[0] in chosen]
    renderer = WorldWeatherRenderer(
        bpy.context.scene,
        library.registry,
        spec["anchors"],
        resolution=spec["world_pass_resolution"],
        samples=spec["world_pass_samples"],
    )
    # Frames are also stored by what Blender is asked to draw, so a changed
    # choreography only re-renders the frames whose native scene changed.
    store = args.spec.parent / "world" / "frame-store"
    store.mkdir(parents=True, exist_ok=True)
    scene_inputs = {
        "blender": bpy.app.version_string,
        "source_blend_sha256": spec["source_blend_sha256"],
        "resolution": spec["world_pass_resolution"],
        "samples": spec["world_pass_samples"],
        **{
            str(f.relative_to(ROOT)): digest(f)
            for f in (
                Path(__file__),
                ROOT / "src/terra_cantata/adapters/blender/weather.py",
                ROOT / "src/terra_cantata/adapters/blender/cloud_geometry.py",
            )
        },
    }
    begun = time.monotonic()
    done = 0
    reused = 0
    for key, anchor, source_frame, frame, motion, clock, clouds in selected:
        path = out / (key + ".png")
        cached = report["rendered"].get(key)
        if cached and path.exists() and digest(path) == cached["sha256"]:
            continue
        renderer.begin(anchor, source_frame)
        actors = renderer.apply(frame, cloud_motion=motion, cloud_layout=clouds)
        content_key = hashlib.sha256(
            json.dumps(
                {
                    **scene_inputs,
                    "anchor": anchor,
                    "source_frame": source_frame,
                    "actors": actors,
                    "sun": [renderer.sun.data.energy, renderer.sun.data.angle],
                },
                sort_keys=True,
                default=repr,
            ).encode()
        ).hexdigest()
        stored = store / (content_key + ".png")
        start = time.monotonic()
        hit = stored.exists()
        if hit:
            path.unlink(missing_ok=True)
            os.link(stored, path)
            reused += 1
        else:
            bpy.context.scene.render.filepath = str(path)
            bpy.ops.render.render(write_still=True)
            stored.unlink(missing_ok=True)
            os.link(path, stored)
        report["rendered"][key] = {
            "sha256": digest(path),
            "content_key": content_key,
            "reused": hit,
            "seconds": round(time.monotonic() - start, 3),
            "source_frame": source_frame,
            "anchor": anchor,
            "phase": frame.phase,
            "cloud_phase": motion.phase(float(clock)) if motion else None,
            "actors": actors,
            "world_roles": sorted({e.role for e in frame.active_effects if e.space == "world_3d"}),
        }
        write(manifest, report)
        done += 1
        if done % 24 == 0 or args.proof:
            print(
                "WEATHER_PROGRESS",
                len(report["rendered"]),
                len(keys),
                "reused",
                reused,
                "elapsed",
                round(time.monotonic() - begun),
                key,
                flush=True,
            )
    report["status"] = "complete" if all(k in report["rendered"] for k in keys) else "partial"
    report["completed_groups"] = [
        group
        for group in ("journey", "gallery")
        if all(k in report["rendered"] for k in keys if k.startswith(group + "_"))
    ]
    write(manifest, report)
    print("WEATHER_READY", str(manifest), report["status"], flush=True)


if __name__ == "__main__":
    main()
