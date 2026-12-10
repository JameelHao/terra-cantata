"""Compose the short native journey with its existing weather, photos and date drums."""

import argparse
import json
import re
import subprocess
from fractions import Fraction
from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageFilter, ImageStat

ROOT = Path(__file__).resolve().parents[1]
from terra_cantata.adapters.preview.cloud_choreography import ScreenCloudRenderer
from terra_cantata.adapters.preview.weather import ScreenWeatherRenderer
from terra_cantata.geography.assets import digest
from terra_cantata.presentation.timeline.date_wheel import last_year_change, plan_from_spec
from terra_cantata.scene.preview import PreviewTimeline
from terra_cantata.weather.cloud_passage import smooth
from terra_cantata.weather.library import WeatherLibrary
from terra_cantata.weather.sequence import compile_journey


def read(p):
    return json.loads(Path(p).read_text())


def write(p, data):
    p.write_text(json.dumps(data, indent=2) + "\n")


def opacity(image, layer, amount):
    if amount <= 0:
        return
    if amount >= 1:
        image.alpha_composite(layer)
        return
    copy = layer.copy()
    copy.putalpha(copy.getchannel("A").point([round(v * amount) for v in range(256)]))
    image.alpha_composite(copy)


class PreviewComposition:
    def __init__(self, path, proofs=False):
        self.path = path
        self.spec = read(path)
        self.out = path.parent
        self.size = tuple(self.spec["resolution"])
        self.fps = self.spec["fps"]
        self.source = read(self.spec["journey_spec"])
        self.timeline = PreviewTimeline(self.spec["segments"])
        self.audit = []
        self.checked = set()
        if digest(self.spec["journey_spec"]) != self.spec["journey_sha256"]:
            raise ValueError("Journey specification changed")
        if (
            self.spec.get("weather_evidence")
            and digest(self.spec["weather_evidence"]["path"])
            != self.spec["weather_evidence"]["sha256"]
        ):
            raise ValueError("Weather evidence changed; prepare the preview again")
        self.native = read(read(self.out / "native-latest.json")["manifest"])
        self.native_dir = Path(self.native["frames_directory"])
        if self.native["provenance"]["spec"] != digest(path):
            raise ValueError("Native frames belong to another preview")
        if not proofs and self.native["status"] != "complete":
            raise ValueError("Preview native rendering is incomplete")
        library = WeatherLibrary(read(self.source["library"]))
        if digest(self.source["library"]) != self.source["library_sha256"]:
            raise ValueError("Weather library changed")
        self.journey = compile_journey(
            read(self.source["baseline"]),
            self.source["stops"],
            library,
            fps=self.source["fps"],
            cloud_choreography=True,
        )
        self.screen = ScreenWeatherRenderer(library.registry, self.size)
        sprites = read(self.source["cloud_sprites_manifest"])["sprites"]
        for sprite in sprites:
            if digest(sprite["path"]) != sprite["sha256"]:
                raise ValueError("Cloud bank changed")
        self.clouds = ScreenCloudRenderer(self.size, [s["path"] for s in sprites])
        self.date_spec = read(self.spec["date_spec"])
        self.date_plan = plan_from_spec(self.date_spec)
        self.dates = read(read(Path(self.spec["date_spec"]).parent / "latest.json")["manifest"])
        self.date_dir = Path(self.dates["scene"]).parent
        if self.dates["status"] != "complete" or self.dates["provenance"]["spec"] != digest(
            self.spec["date_spec"]
        ):
            raise ValueError("Date pass incomplete or stale")
        sx, sy = (a / b for a, b in zip(self.size, self.source["resolution"]))
        x, y, right, bottom = self.date_spec["crop"]
        self.date_position = (round(x * sx), round(y * sy))
        self.date_size = (round((right - x) * sx), round((bottom - y) * sy))
        self.cards = []
        self.art = []
        for visit in self.source["visits"][:3]:
            card = read(read(Path(visit["card_spec"]).parent / "card/latest.json")["manifest"])
            if card["status"] != "complete" or card["provenance"]["spec"] != digest(
                visit["card_spec"]
            ):
                raise ValueError("Photo card pass incomplete or stale")
            self.cards.append(card)
            for item in visit["art"].values():
                if digest(item["path"]) != item["sha256"]:
                    raise ValueError("Photo artwork changed")
            self.art.append(
                {
                    key: self.load(item["path"], self.size)
                    for key, item in visit["art"].items()
                    if key != "photo"
                }
            )
        self.wash = Image.new("RGBA", self.size, (246, 242, 233, 24))

    @lru_cache(maxsize=32)
    def load(self, path, size=None):
        with Image.open(path) as im:
            result = im.convert("RGBA")
        return (
            result.resize(size, Image.Resampling.LANCZOS)
            if size and result.size != size
            else result
        )

    def checked_image(self, path, expected, size=None):
        path = Path(path)
        if str(path) not in self.checked:
            if digest(path) != expected:
                raise ValueError("Rendered input changed: " + str(path))
            self.checked.add(str(path))
        return self.load(str(path), size)

    def frame(self, f):
        time = Fraction(f, self.fps)
        clock = self.timeline.source_time(time)
        visit = self.journey.active(clock)
        record = {
            "frame": f,
            "time": float(time),
            "journey_time": float(clock),
            "source_frame": self.native["base"][str(f)]["source_frame"],
            "visit": visit.id,
            "kind": self.timeline.segment(time).kind,
            "phase": self.timeline.segment(time).phase,
            "photo_opacity": 0,
            "world_roles": [],
            "cloud_banks_2d": 0,
        }
        image = self.checked_image(
            self.native_dir / f"base_{f:04d}.png", self.native["base"][str(f)]["sha256"]
        ).copy()
        if image.size != self.size:
            raise ValueError("Native world has incorrect resolution")
        base_luma = ImageStat.Stat(image.resize((160, 90)).convert("L")).mean[0]
        if base_luma < 40:
            raise ValueError("Dark or missing world surface before overlays at frame " + str(f))
        record["base_mean_luma"] = base_luma
        if clock >= visit.arrival:
            index = self.journey.visits.index(visit)
            weather = visit.weather_frame(clock)
            if f in self.native["required_weather"]:
                native = self.checked_image(
                    self.native_dir / f"weather_{f:04d}.png",
                    self.native["weather"][str(f)]["sha256"],
                )
                raw = native.convert("RGBa")
                premult = Image.merge("RGBA", raw.split())
                blurred = premult.filter(ImageFilter.GaussianBlur(1.05))
                mask = (
                    native.getchannel("A")
                    .filter(ImageFilter.GaussianBlur(4))
                    .point([round(255 * max(0, min(1, (a - 3) / 9))) for a in range(256)])
                )
                clean = Image.composite(blurred, premult, mask)
                image.alpha_composite(
                    Image.merge("RGBa", clean.split())
                    .convert("RGBA")
                    .resize(self.size, Image.Resampling.LANCZOS)
                )
                record["world_roles"] = self.native["weather"][str(f)]["world_roles"]
                record["native_weather_mean_alpha"] = (
                    ImageStat.Stat(native.getchannel("A")).mean[0] / 255
                )
            layers = self.screen.render(
                weather, visit.plan, protected_regions=((0.59, 0.22, 0.94, 0.78),)
            )
            image.alpha_composite(layers["behind_content"])
            image.alpha_composite(self.wash)
            amount = visit.photo_opacity(clock)
            card = self.cards[index]
            if amount > 0:
                local = max(
                    0,
                    min(
                        card["frame_count"] - 1,
                        int((clock - visit.photo_open) * self.source["fps"]),
                    ),
                )
                name = card["frame_map"][local]
                key = str(int(Path(name).stem.split("_")[-1]))
                layer = self.checked_image(
                    Path(card["frames_directory"]) / name,
                    card["rendered"][key]["sha256"],
                    self.size,
                )
                fade = 1 - smooth(
                    float((clock - visit.photo_fade) / (visit.photo_end - visit.photo_fade))
                )
                opacity(image, layer, fade)
            caption = smooth(float((clock - visit.arrival) / Fraction(2, 5))) * (
                1 - smooth(float((clock - visit.photo_fade) / (visit.photo_end - visit.photo_fade)))
            )
            opacity(image, self.art[index]["caption"], caption)
            image.alpha_composite(layers["in_front_of_content"])
            motion = visit.cloud_motion
            if motion is not None:
                image.alpha_composite(self.clouds.render(motion, float(clock)))
            record.update(
                photo_opacity=amount,
                cloud_banks_2d=len(motion.screen(float(clock))) if motion else 0,
                cloud_phase=motion.phase(float(clock)) if motion else None,
                content_ready=weather.content_ready,
            )
        else:
            image.alpha_composite(self.wash)
        image.alpha_composite(self.art[0]["chrome"])
        name = self.dates["frame_map"][f]
        key = str(int(Path(name).stem.split("_")[-1]))
        date = self.checked_image(
            self.date_dir / name, self.dates["rendered"][key]["sha256"], self.date_size
        )
        image.alpha_composite(date, self.date_position)
        self.audit.append(record)
        return image.convert("RGB")

    def encode(self):
        target = self.out / self.spec.get("video_name", "terra-cantata-three-cities-10s-1080p.mp4")
        temporary = target.with_name(target.stem + ".encoding.mp4")
        command = [
            "ffmpeg",
            "-v",
            "error",
            "-y",
            "-f",
            "rawvideo",
            "-pixel_format",
            "rgb24",
            "-video_size",
            f"{self.size[0]}x{self.size[1]}",
            "-framerate",
            str(self.fps),
            "-i",
            "-",
            "-an",
            "-vf",
            "scale=out_color_matrix=bt709:out_range=tv,format=yuv420p",
            "-c:v",
            "libx264",
            "-preset",
            "medium",
            "-crf",
            "15",
            "-color_primaries",
            "bt709",
            "-color_trc",
            "bt709",
            "-colorspace",
            "bt709",
            "-color_range",
            "tv",
            "-movflags",
            "+faststart",
            "-frames:v",
            str(self.spec["frame_count"]),
            str(temporary),
        ]
        proc = subprocess.Popen(command, stdin=subprocess.PIPE)
        self.audit = []
        try:
            for f in range(self.spec["frame_count"]):
                im = self.frame(f)
                proc.stdin.write(im.tobytes())
                if f % 48 == 0:
                    print("PREVIEW_ASSEMBLY", f, self.spec["frame_count"], flush=True)
            proc.stdin.close()
            if proc.wait() != 0:
                raise RuntimeError("Preview encoding failed")
        except BaseException:
            proc.kill()
            proc.wait()
            raise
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
                    str(temporary),
                ],
                text=True,
            )
        )
        stream = probe["streams"][0]
        count = self.spec["frame_count"]
        assert (
            (stream["width"], stream["height"]) == self.size
            and Fraction(stream["r_frame_rate"]) == self.fps
            and int(stream["nb_read_frames"]) == count
        )
        assert abs(float(probe["format"]["duration"]) - self.spec["duration"]) < 0.001
        stats = self.out / "signalstats.txt"
        subprocess.run(
            [
                "ffmpeg",
                "-v",
                "error",
                "-i",
                str(temporary),
                "-vf",
                f"scale=160:90,signalstats,metadata=print:file={stats}",
                "-f",
                "null",
                "-",
            ],
            check=True,
        )
        luma = [float(v) for v in re.findall(r"lavfi.signalstats.YAVG=([\d.]+)", stats.read_text())]
        assert len(luma) == count and min(luma) > 18
        holds = {}
        clear_holds = {}
        previous = set()
        for r in self.audit:
            flags = set(self.native["base"][str(r["frame"])]["visible_flags"])
            assert previous <= flags, "An arrived flag disappeared"
            previous = flags
            if r["kind"] == "flight":
                assert not r["world_roles"] and r["photo_opacity"] == 0 and r["cloud_banks_2d"] == 0
            if r["photo_opacity"] > 0.99:
                assert r["content_ready"] and "terrain_clouds" in r["world_roles"]
                holds[r["visit"]] = holds.get(r["visit"], 0) + 1
            if r["phase"] == "photo":
                assert r["photo_opacity"] > 0.99 and r["cloud_banks_2d"] == 0, (
                    "Foreground transition obstructs the reserved photo hold"
                )
                clear_holds[r["visit"]] = clear_holds.get(r["visit"], 0) + 1
            if (
                self.spec.get("ground_weather_lighting")
                and r["frame"] in self.native["required_weather"]
            ):
                assert (
                    self.native["base"][str(r["frame"])]["lighting"]
                    == self.native["weather"][str(r["frame"])]["lighting"]
                ), "Ground and native clouds use different light"
        visits = len(self.date_spec["cues"])
        assert len(holds) == visits and min(holds.values()) >= 18
        assert len(previous) == len(set(self.spec["places"]))
        minimum = self.spec.get("minimum_clear_photo_frames", 0)
        if minimum:
            assert len(clear_holds) == visits and min(clear_holds.values()) >= minimum
        year_settled = round(last_year_change(self.date_spec["cues"]) * self.fps) + 1
        assert all(
            not digit.moving
            for f in range(year_settled, count)
            for digit in self.date_plan.evaluate_frame(f)[:4]
        )
        temporary.replace(target)
        report = {
            "status": "passed",
            "video": str(target.resolve()),
            "sha256": digest(target),
            "duration_seconds": self.spec["duration"],
            "fps": self.fps,
            "frame_count": count,
            "resolution": list(self.size),
            "places": self.spec["places"],
            "silent": True,
            "minimum_luma": min(luma),
            "minimum_base_luma": min(r["base_mean_luma"] for r in self.audit),
            "full_decode": "passed",
            "readable_photo_frames": holds,
            "unobscured_photo_frames": clear_holds,
            "ending_flags": sorted(previous),
            "year_2026_fixed": True,
            "weather_evidence": self.spec.get("weather_evidence"),
            "shared_weather_lighting": self.spec.get("ground_weather_lighting", False),
            "source_blend_sha256": self.spec["source_blend_sha256"],
            "preview_spec_sha256": digest(self.path),
            "native_fingerprint": self.native["fingerprint"],
            "frames": self.audit,
        }
        write(self.out / "verification.json", report)
        print("PREVIEW_VIDEO_READY", target, flush=True)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--spec", type=Path, required=True)
    p.add_argument(
        "--proof-frames", help="Compose selected zero-based PNG proofs, without making a video"
    )
    a = p.parse_args()
    composition = PreviewComposition(a.spec, proofs=bool(a.proof_frames))
    if a.proof_frames:
        for f in map(int, a.proof_frames.split(",")):
            target = a.spec.parent / f"preview-{f:04d}.png"
            composition.frame(f).save(target)
            print("PREVIEW_PROOF", target)
    else:
        composition.encode()


if __name__ == "__main__":
    main()
