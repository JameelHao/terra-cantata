"""Assemble two eight-second studies from actual native Cycles passes."""

import argparse
import json
import subprocess
from dataclasses import replace
from functools import lru_cache
from pathlib import Path

from design_date_studies import ROOT, Studies, read, sha256
from PIL import Image, ImageFilter

from terra_cantata.adapters.preview.cloud_choreography import ScreenCloudRenderer
from terra_cantata.adapters.preview.weather import ScreenWeatherRenderer
from terra_cantata.weather.cloud_choreography import CloudChoreography
from terra_cantata.weather.cloud_passage import smooth
from terra_cantata.weather.library import WeatherLibrary


class CloudStudy:
    def __init__(self, output, *, proof=False):
        self.out = output
        self.world = read(read(output / "world-latest.json")["manifest"])
        self.directory = Path(self.world["frames_directory"])
        self.size = tuple(self.world["resolution"])
        self.fps = self.world["fps"]
        if not proof and self.world["status"] != "complete":
            raise ValueError("Native cloud motion render incomplete")
        sprites = read(output / "sprites/manifest.json")
        for s in sprites["sprites"]:
            if sha256(s["path"]) != s["sha256"]:
                raise ValueError("Cloud bank asset changed")
        self.screen = ScreenCloudRenderer(self.size, [s["path"] for s in sprites["sprites"]])
        self.host = read(ROOT / "artifacts/weather-complete-v1/spec.json")
        library = WeatherLibrary(read(self.host["library"]))
        self.weather = library.compile("overcast", "overcast", seed=2026)
        self.atmosphere = ScreenWeatherRenderer(library.registry, self.size)
        self.type = Studies(ROOT / ".local/date-design/fonts")
        self.photos = {}
        self.labels = {}
        self.dates = {}
        self.audit = []
        dates = read(read(Path(self.host["date_spec"]).parent / "latest.json")["manifest"])
        date_dir = Path(dates["scene"]).parent
        for scene in self.world["scenes"]:
            key = scene["anchor"]
            visit = next(v for v in self.host["visits"] if v["anchor"] == key)
            card = read(read(Path(visit["card_spec"]).parent / "card/latest.json")["manifest"])
            self.photos[key] = card
            label = Image.new("RGBA", self.size)
            self.type.text(label, "ALPS / CLOUD STUDIES", 53, 38, 10, color="#4c6267", tracking=2)
            self.type.text(label, "/", 137, 99, 31, "fraunces-italic", "#996447")
            self.type.text(label, "/", 219, 99, 31, "fraunces-italic", "#996447")
            self.type.line(label, [(53, 156), (360, 156)], "#738379", 0.5)
            self.type.text(label, visit["name"], 50, 182, 57, "fraunces-italic", "#263d40")
            self.type.text(label, "OVERCAST", 55, 252, 22, "grotesk", "#3c5358", tracking=2)
            self.type.text(
                label,
                "Clouds gather" if scene["kind"] == "gather" else "Clouds part",
                55,
                301,
                15,
                "grotesk",
                "#3c5358",
            )
            self.type.text(
                label,
                "TERRA CANTATA / CLOUD MOTION STUDY",
                57,
                688,
                9,
                "grotesk",
                "#4c6267",
                tracking=1,
            )
            self.type.text(
                label,
                "EARTH: NASA / TERRAIN: MAPZEN · AWS / © OPENSTREETMAP CONTRIBUTORS",
                1224,
                694,
                6,
                color="#4c6267",
                align="right",
            )
            self.labels[key] = label
            name = dates["frame_map"][round((visit["arrival"] + 1.1) * 24)]
            self.dates[key] = (
                self.load(str(date_dir / name)),
                tuple(read(self.host["date_spec"])["crop"][:2]),
            )
        self.inputs = {}
        for ground in self.world["ground"].values():
            if sha256(ground["path"]) != ground["sha256"]:
                raise ValueError("Ground frame changed")

    @lru_cache(maxsize=20)
    def load(self, path):
        with Image.open(path) as im:
            return im.convert("RGBA")

    def native(self, key):
        path = self.directory / (key + ".png")
        if key not in self.world["rendered"]:
            raise ValueError("Missing cloud frame " + key)
        if key not in self.inputs:
            if sha256(path) != self.world["rendered"][key]["sha256"]:
                raise ValueError("Native cloud frame changed")
            self.inputs[key] = self.world["rendered"][key]["sha256"]
        raw = self.load(str(path)).convert("RGBa")
        soft = Image.merge("RGBA", raw.split()).filter(ImageFilter.GaussianBlur(0.85))
        return (
            Image.merge("RGBa", soft.split())
            .convert("RGBA")
            .resize(self.size, Image.Resampling.LANCZOS)
        )

    def frame(self, index, f):
        scene = self.world["scenes"][index]
        key = scene["anchor"]
        cue = CloudChoreography(**scene["motion"])
        t = f / self.fps
        ground = self.world["ground"][key]
        image = self.load(ground["path"]).copy()
        image.alpha_composite(self.native(f"{key}_{f:04d}"))
        weather = self.weather.evaluate(t)
        weather = replace(
            weather,
            effects=tuple(
                replace(e, strength=e.strength * 0.38 * smooth((t - cue.start) / 0.7))
                for e in weather.effects
            ),
        )
        image.alpha_composite(self.atmosphere.render(weather, self.weather)["behind_content"])
        # Clouds reveal the photograph; the photograph does not fade over them.
        card = self.photos[key]
        photo = 0
        if t > cue.reveal_at:
            frame = min(card["frame_count"] - 1, int((t - cue.reveal_at) * self.fps))
            layer = self.load(str(Path(card["frames_directory"]) / card["frame_map"][frame])).copy()
            photo = 1 - smooth((t - 5.85) / 0.45)
            layer.putalpha(layer.getchannel("A").point([round(a * photo) for a in range(256)]))
            image.alpha_composite(layer)
        image.alpha_composite(self.screen.render(cue, t))
        image.alpha_composite(self.labels[key])
        date, xy = self.dates[key]
        image.alpha_composite(date, xy)
        self.audit.append(
            {
                "segment": key,
                "frame": f,
                "time": t,
                "phase": cue.phase(t),
                "screen_banks": len(cue.screen(t)),
                "world_banks": len(self.world["rendered"][f"{key}_{f:04d}"]["actors"]),
                "photo": photo,
                "weather": "overcast",
                "sunbeams": False,
            }
        )
        return image.convert("RGB")

    def render(self):
        target = self.out / "cloud-motion-como-salzburg-16s-1440p.mp4"
        temp = target.with_name(target.stem + ".encoding.mp4")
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
            "2560x1440",
            "-framerate",
            "24",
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
            "16",
            "-color_primaries",
            "bt709",
            "-color_trc",
            "bt709",
            "-colorspace",
            "bt709",
            "-movflags",
            "+faststart",
            str(temp),
        ]
        proc = subprocess.Popen(command, stdin=subprocess.PIPE)
        try:
            for index in range(2):
                for f in range(192):
                    proc.stdin.write(self.frame(index, f).tobytes())
                    if f % 48 == 0:
                        print("CLOUD_ASSEMBLY", index, f, flush=True)
            proc.stdin.close()
            if proc.wait():
                raise RuntimeError("Cloud study encoding failed")
        except BaseException:
            proc.kill()
            proc.wait()
            raise
        subprocess.run(["ffmpeg", "-v", "error", "-i", str(temp), "-f", "null", "-"], check=True)
        temp.replace(target)
        (self.out / "video-audit.json").write_text(
            json.dumps(
                {
                    "status": "complete",
                    "video": str(target),
                    "sha256": sha256(target),
                    "frames": 384,
                    "fps": 24,
                    "resolution": list(self.size),
                    "full_decode": "passed",
                    "world_fingerprint": self.world["fingerprint"],
                    "frame_audit": self.audit,
                },
                ensure_ascii=False,
                indent=2,
            )
            + "\n"
        )
        print("CLOUD_VIDEO_READY", target, flush=True)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--output", type=Path, default=ROOT / "artifacts/cloud-choreography-v2")
    p.add_argument("--proof", action="store_true")
    args = p.parse_args()
    study = CloudStudy(args.output, proof=args.proof)
    if args.proof:
        for i in range(2):
            for f in (19, 31, 44, 58, 76, 106, 142, 162, 179):
                study.frame(i, f).save(args.output / f"proof-{i}-{f:03d}.jpg", quality=94)
        print("CLOUD_PROOFS_READY")
        return
    study.render()


if __name__ == "__main__":
    main()
