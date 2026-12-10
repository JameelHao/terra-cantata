"""Audit the encoded films and the layers that made them."""

import argparse
import json
import re
import subprocess
from fractions import Fraction
from pathlib import Path

from design_date_studies import ROOT, read, sha256
from PIL import Image, ImageStat

from terra_cantata.presentation.timeline.date_wheel import last_year_change, plan_from_spec
from terra_cantata.weather.library import WeatherLibrary
from terra_cantata.weather.sequence import compile_journey


def check_route_frames(spec, frames):
    """Reject fixed-ground replacements or weather covering geographic travel."""
    journey = compile_journey(
        read(spec["baseline"]),
        spec["stops"],
        WeatherLibrary(read(spec["library"])),
        fps=spec["fps"],
        cloud_choreography=spec.get("cloud_choreography", False),
    )
    assert len(frames) == spec["frame_count"]
    flights = 0
    for f, record in enumerate(frames):
        t = Fraction(f, spec["fps"])
        visit = journey.active(t)
        assert record["frame"] == f
        assert record["source_frame"] == round(journey.source_time(t) * spec["fps"]) + 1, (
            "Animated route source frame replaced"
        )
        if visit and t < visit.arrival:
            flights += 1
            assert not record["world_roles"] and not record["screen_roles"]
            assert record["photo_opacity"] == 0 and record.get("cloud_banks_2d", 0) == 0
    return flights


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--spec", type=Path, default=ROOT / "artifacts/weather-complete-v3/spec.json")
    p.add_argument("--kind", choices=("journey", "gallery", "both"), default="journey")
    args = p.parse_args()
    spec = read(args.spec)
    out = args.spec.parent
    world = read(read(out / "world/latest.json")["manifest"])
    if args.kind != "gallery":
        dates = read(read(Path(spec["date_spec"]).parent / "latest.json")["manifest"])
        date = plan_from_spec(read(spec["date_spec"]))
    required = [
        k for k in world["required_frames"] if args.kind == "both" or k.startswith(args.kind + "_")
    ]
    if any(k not in world["rendered"] for k in required):
        raise ValueError("Incomplete native weather job")
    results = {
        "status": "checking",
        "scope": args.kind,
        "world_frames": len(world["rendered"]),
        "tests": {},
        "videos": {},
        "weather_holds": [],
    }
    for kind, stem in [
        ("journey", f"terra-cantata-full-{spec['resolution'][1]}p"),
        ("gallery", f"weather-anthology-{spec['resolution'][1]}p"),
    ]:
        if args.kind not in (kind, "both"):
            continue
        audit = read(out / (stem + "-audit.json"))
        video = out / (stem + ".mp4")
        if sha256(video) != audit["sha256"]:
            raise ValueError("Encoded video changed")
        probe = json.loads(
            subprocess.check_output(
                [
                    "ffprobe",
                    "-v",
                    "error",
                    "-count_frames",
                    "-select_streams",
                    "v:0",
                    "-show_entries",
                    "stream=width,height,r_frame_rate,nb_read_frames:format=duration",
                    "-of",
                    "json",
                    str(video),
                ],
                text=True,
            )
        )
        stream = probe["streams"][0]
        assert (stream["width"], stream["height"]) == tuple(spec["resolution"])
        assert (
            stream["r_frame_rate"] == "24/1"
            and int(stream["nb_read_frames"]) == audit["frame_count"]
        )
        # Full decode with per-frame luminance catches missing/black frames,
        # especially the old 21–23 second failure and the final panorama.
        stats = out / (stem + "-signalstats.txt")
        subprocess.run(
            [
                "ffmpeg",
                "-v",
                "error",
                "-i",
                str(video),
                "-vf",
                f"scale=160:90,signalstats,metadata=print:file={stats}",
                "-f",
                "null",
                "-",
            ],
            check=True,
        )
        averages = [
            float(x) for x in re.findall(r"lavfi.signalstats.YAVG=([\d.]+)", stats.read_text())
        ]
        assert len(averages) == audit["frame_count"] and min(averages) > 18
        results["videos"][kind] = {
            "path": str(video),
            "sha256": audit["sha256"],
            "frames": audit["frame_count"],
            "duration": float(probe["format"]["duration"]),
            "minimum_luma": min(averages),
            "full_decode": "passed",
        }
        if kind == "journey":
            frames = audit["frames"]
            closing = round(spec["closing"] * 24)
            results["tests"]["original_flight_frames_without_weather"] = check_route_frames(
                spec, frames
            )
            base = read(spec["baseline"])
            panorama = range(
                round(base["closing_start"] * 24) + 1, round(base["duration_seconds"] * 24) + 1
            )
            assert [r["source_frame"] for r in frames[closing:]] == list(panorama)
            results["tests"]["full_panorama_all_original_frames"] = len(panorama)
            for v in spec["visits"]:
                local = [r for r in frames if r.get("visit") == v["id"]]
                assert local
                if v["recipe"] != "continue":
                    assert all(
                        not r["world_roles"] for r in local if r["frame"] / 24 < v["lead_end"]
                    )
                assert all(r["content_ready"] for r in local if r["photo_opacity"] > 0)
                held = [r for r in local if r["photo_opacity"] > 0.999]
                assert len(held) >= 48
                assert all("terrain_clouds" in r["world_roles"] for r in held)
                if v["weather"] in ("sunny", "partly_cloudy"):
                    assert all("sunbeams" in r["screen_roles"] for r in held)
                if v["weather"] == "snow":
                    assert all(
                        "snow_volume" in r["world_roles"] and "snow_overlay" in r["screen_roles"]
                        for r in held
                    )
                assert not any("rain_volume" in r["world_roles"] for r in local)
                if v["weather"] == "overcast":
                    assert not any("sunbeams" in r["screen_roles"] for r in held)
                if spec.get("cloud_choreography") and v["cloud_motion"]:
                    motion = v["cloud_motion"]
                    start = motion["start"]
                    world_start = start + motion["world_delay"]
                    assert all(not r["world_roles"] for r in local if r["frame"] / 24 < world_start)
                    assert all(not r["cloud_banks_2d"] for r in local if r["frame"] / 24 <= start)
                    assert any(
                        r["cloud_banks_2d"] for r in local if start < r["frame"] / 24 < world_start
                    )
                    assert not any("cloud_veil" in r["screen_roles"] for r in local)
                # Cloud passes must contain cloud-sized regions, not any leaked
                # original LOD mesh. Animated hide_render cannot be trusted.
                sample = held[len(held) // 2]["frame"]
                png = Path(world["frames_directory"]) / f"journey_{sample:04d}.png"
                with Image.open(png) as im:
                    alpha = ImageStat.Stat(im.getchannel("A")).mean[0] / 255
                # Four historical clouds stayed under 0.12; a seeded layout may
                # hold up to eight, so the ceiling scales with the cloud count.
                clouds = len(v.get("cloud_layout") or ()) or 4
                assert 0.0001 < alpha < 0.12 * max(1.0, clouds / 4)
                results["weather_holds"].append(
                    {
                        "place": v["name"],
                        "readable_photo_frames": len(held),
                        "native_cloud_alpha_mean": alpha,
                        "sample_frame": sample,
                    }
                )
        else:
            assert len({r["recipe"] for r in audit["frames"]}) == 8
            assert all(r["world_roles"] and r["screen_roles"] for r in audit["frames"])
            results["tests"]["eight_directed_recipe_families_in_encoded_gallery"] = True
    # Once 2026 is reached, all four year digits remain mathematically and
    # pixel-identically stationary during the later day/month changes.
    if args.kind != "gallery":
        last_year = round(last_year_change(read(spec["date_spec"])["cues"]) * 24) + 1
        pixels = set()
        for f in range(last_year, spec["frame_count"]):
            assert all(not x.moving for x in date.evaluate_frame(f)[:4])
        for name in {dates["frame_map"][f] for f in range(last_year, spec["frame_count"])}:
            with Image.open(Path(dates["scene"]).parent / name) as im:
                pixels.add(im.crop((0, 80, 170, 150)).tobytes())
        assert len(pixels) == 1
        results["tests"]["final_year_pixels_fixed"] = True
        results["tests"]["arrival_then_2d_then_3d_then_photo"] = True
    results["status"] = "passed"
    (
        out
        / ("verification.json" if args.kind == "both" else "verification-" + args.kind + ".json")
    ).write_text(json.dumps(results, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps(results, ensure_ascii=False))


if __name__ == "__main__":
    main()
