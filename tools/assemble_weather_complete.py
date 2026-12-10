"""Compose a full journey and album-free directed weather anthology."""

import argparse
import json
import subprocess
from fractions import Fraction
from functools import lru_cache
from pathlib import Path

from design_date_studies import ROOT, Studies, read, sha256
from PIL import Image, ImageFilter

from terra_cantata.adapters.preview.cloud_choreography import ScreenCloudRenderer
from terra_cantata.adapters.preview.weather import ScreenWeatherRenderer
from terra_cantata.weather.cloud_passage import smooth
from terra_cantata.weather.library import WeatherLibrary
from terra_cantata.weather.sequence import compile_journey, gallery_anchor

LABELS = {
    "sunny": "Sunny",
    "partly_cloudy": "Partly cloudy",
    "overcast": "Overcast",
    "rain": "Rain",
    "snow": "Snow",
}


def write(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n")


def opacity(base, layer, amount):
    if amount <= 0:
        return
    if amount >= 1:
        base.alpha_composite(layer)
        return
    copy = layer.copy()
    copy.putalpha(copy.getchannel("A").point([round(x * amount) for x in range(256)]))
    base.alpha_composite(copy)


NUMBER_WORDS = "zero one two three four five six seven eight nine ten eleven twelve".split()


def count_words(n):
    return NUMBER_WORDS[n] if n < len(NUMBER_WORDS) else str(n)


def year_span(visits):
    """ "2025 — 2026" from the photographs' own capture dates."""
    years = sorted({v["capture"]["date"][:4] for v in visits})
    return years[0] if len(years) == 1 else f"{years[0]} — {years[-1]}"


class Composition:
    def __init__(self, spec_path, *, proofs=False, group="both"):
        self.spec_path = spec_path
        self.spec = read(spec_path)
        self.out = spec_path.parent
        self.proofs = proofs
        self.size = tuple(self.spec["resolution"])
        self.fps = self.spec["fps"]
        self.library = WeatherLibrary(read(self.spec["library"]))
        if (
            sha256(self.spec["library"]) != self.spec["library_sha256"]
            or sha256(self.spec["base_manifest"]) != self.spec["base_manifest_sha256"]
        ):
            raise ValueError("Composition inputs changed")
        self.journey = (
            compile_journey(
                read(self.spec["baseline"]),
                self.spec["stops"],
                self.library,
                fps=self.fps,
                cloud_choreography=self.spec.get("cloud_choreography", False),
            )
            if group != "gallery"
            else None
        )
        self.base = read(self.spec["base_manifest"])
        self.world = read(read(self.out / "world/latest.json")["manifest"])
        if self.base["status"] != "complete" and not proofs:
            raise ValueError("Complete world base required before assembling a film")
        if self.world["provenance"]["spec"] != sha256(spec_path):
            raise ValueError("Weather pass belongs to another composition")
        required = [
            key
            for key in self.world["required_frames"]
            if group == "both" or key.startswith(group + "_")
        ]
        if not proofs and any(key not in self.world["rendered"] for key in required):
            raise ValueError("Weather world render incomplete for " + group)
        self.cards = []
        if group != "gallery":
            self.dates = read(read(Path(self.spec["date_spec"]).parent / "latest.json")["manifest"])
            self.date_dir = Path(self.dates["scene"]).parent
            if (
                self.dates["provenance"]["spec"] != sha256(self.spec["date_spec"])
                or self.dates["status"] != "complete"
            ):
                raise ValueError("Date rendering is stale or incomplete")
            for name in set(self.dates["frame_map"]):
                key = str(int(Path(name).stem.split("_")[-1]))
                if sha256(self.date_dir / name) != self.dates["rendered"][key]["sha256"]:
                    raise ValueError("Date frame changed")
            for visit in self.spec["visits"]:
                card = read(read(Path(visit["card_spec"]).parent / "card/latest.json")["manifest"])
                if card["status"] != "complete" or card["provenance"]["spec"] != sha256(
                    visit["card_spec"]
                ):
                    raise ValueError("Photo card rendering is stale or incomplete")
                for name in set(card["frame_map"]):
                    key = str(int(Path(name).stem.split("_")[-1]))
                    if (
                        sha256(Path(card["frames_directory"]) / name)
                        != card["rendered"][key]["sha256"]
                    ):
                        raise ValueError("Photo card frame changed")
                for item in visit["art"].values():
                    if sha256(item["path"]) != item["sha256"]:
                        raise ValueError("Photo artwork changed")
                self.cards.append(card)
        legacy_veils = group != "journey" or not self.spec.get("cloud_choreography")
        parts = (
            [read(path) for path in self.spec.get("screen_cloud_source", {}).values()]
            if legacy_veils
            else []
        )
        if legacy_veils and len(parts) != 2:
            raise ValueError(
                "The optional legacy anthology requires both terrain-weather-v2 cloud layers"
            )
        if any(
            m["status"] != "complete" or m["frame_count"] != parts[0]["frame_count"] for m in parts
        ):
            raise ValueError("Incomplete 2D cloud texture sequence")
        clouds = []
        for f in range(parts[0]["frame_count"] if parts else 0):
            paths = []
            for part in parts:
                path = Path(part["frames_directory"]) / f"cloud_{f:04d}.png"
                if sha256(path) != part["rendered"][str(f)]["sha256"]:
                    raise ValueError("Cloud texture changed")
                paths.append(str(path))
            clouds.append(tuple(paths))
        self.screen = ScreenWeatherRenderer(self.library.registry, self.size, cloud_frames=clouds)
        self.cloud_screen = None
        if self.spec.get("cloud_choreography"):
            path = self.spec["cloud_sprites_manifest"]
            if sha256(path) != self.spec["cloud_sprites_sha256"]:
                raise ValueError("Cloud bank manifest changed")
            sprites = read(path)["sprites"]
            if any(sha256(s["path"]) != s["sha256"] for s in sprites):
                raise ValueError("Cloud bank asset changed")
            self.cloud_screen = ScreenCloudRenderer(self.size, [s["path"] for s in sprites])
        self.type = Studies(ROOT / ".local/date-design/fonts")
        self.audit = []
        self.input_hashes = {}
        self.art = (
            [
                {key: self.load(item["path"], self.size) for key, item in v["art"].items()}
                for v in self.spec["visits"]
            ]
            if group != "gallery"
            else []
        )
        self.wash = Image.new("RGBA", self.size, (246, 242, 233, 24))
        self.opening = Image.new("RGBA", self.size)
        self.type.text(self.opening, "Alps", 54, 497, 76, "fraunces-italic", "#f3eee2")
        self.type.text(
            self.opening, "A TRAVEL ALMANAC", 59, 591, 14, "grotesk", "#e0e6df", tracking=2
        )
        self.type.text(
            self.opening,
            f"{year_span(self.spec['visits'])}  /  TERRA CANTATA",
            60,
            635,
            10,
            color="#c3d2ce",
            tracking=2,
        )
        self.closing = Image.new("RGBA", self.size)
        self.type.text(self.closing, "Terra Cantata", 53, 47, 42, "fraunces-italic", "#253531")
        self.type.text(
            self.closing,
            f"{count_words(len(self.spec['visits'])).capitalize()} "
            f"stop{'s' if len(self.spec['visits']) != 1 else ''} through the Alps.",
            57,
            105,
            17,
            "grotesk",
            "#34463e",
            tracking=0.4,
        )
        self.gallery_labels = []
        for i, (a, b) in enumerate(self.spec["gallery"]["pairs"]):
            layer = Image.new("RGBA", self.size)
            self.type.text(
                layer, "WEATHER STUDIES / TERRA CANTATA", 53, 37, 10, color="#35473d", tracking=2
            )
            self.type.text(layer, f"{i + 1:02d}", 52, 72, 66, "fraunces", "#34443c")
            self.type.text(
                layer,
                LABELS[a] + "  →  " + LABELS[b],
                55,
                159,
                27,
                "grotesk",
                "#253531",
                tracking=1,
            )
            recipe = self.library.compile(a, b).recipe_id
            self.type.text(
                layer,
                read(self.spec["library"])["recipes"][recipe]["label"],
                57,
                204,
                17,
                "grotesk",
                "#506357",
                tracking=2,
            )
            self.type.text(
                layer, "Weather transitions", 55, 680, 10, "grotesk", "#4b5a53", tracking=1
            )
            self.type.text(
                layer,
                "EARTH: NASA / TERRAIN: MAPZEN · AWS / © OPENSTREETMAP CONTRIBUTORS",
                1230,
                694,
                6,
                color="#4b5a53",
                align="right",
            )
            self.gallery_labels.append(layer)

    def date_layer(self, f):
        """The date wheel for frame f, scaled from its design canvas to the frame size."""
        date_spec = read(self.spec["date_spec"])
        crop = date_spec["crop"]
        scale = self.size[0] / date_spec["resolution"][0]
        layer = self.load(str(self.date_dir / self.dates["frame_map"][f]))
        if scale == 1:
            return layer, tuple(crop[:2])
        size = (round(layer.width * scale), round(layer.height * scale))
        position = (round(crop[0] * scale), round(crop[1] * scale))
        return self.load(str(self.date_dir / self.dates["frame_map"][f]), size), position

    @lru_cache(maxsize=24)
    def load(self, path, size=None):
        with Image.open(path) as source:
            im = source.convert("RGBA")
        return im.resize(size, Image.Resampling.LANCZOS) if size and im.size != size else im

    @lru_cache(maxsize=8)
    def world_image(self, key):
        if key not in self.world["rendered"]:
            raise ValueError("Missing native weather frame: " + key)
        path = Path(self.world["frames_directory"]) / (key + ".png")
        if str(path) not in self.input_hashes:
            actual = sha256(path)
            if actual != self.world["rendered"][key]["sha256"]:
                raise ValueError("Changed native weather frame")
            self.input_hashes[str(path)] = actual
        native = self.load(str(path))
        # Cycles denoises RGB but stochastic volume alpha still contains edge
        # speckle. Filter premultiplied RGBA at pass resolution, never the world
        # beauty, typography or photograph. Straight-alpha filtering halos.
        raw = native.convert("RGBa")
        filtered = Image.merge("RGBA", raw.split()).filter(ImageFilter.GaussianBlur(1.05))
        cloud_mask = (
            native.getchannel("A")
            .filter(ImageFilter.GaussianBlur(4))
            .point([round(255 * max(0, min(1, (a - 3) / 9))) for a in range(256)])
        )
        # Isolated small flakes and fine rain are left sharp. Only broad cloud
        # regions need the alpha cleanup.
        clean = Image.composite(filtered, Image.merge("RGBA", raw.split()), cloud_mask)
        return (
            Image.merge("RGBa", clean.split())
            .convert("RGBA")
            .resize(self.size, Image.Resampling.LANCZOS)
        )

    def base_image(self, frame):
        path = Path(self.base["frames_directory"]) / f"frame_{frame:04d}.png"
        if str(path) not in self.input_hashes:
            self.input_hashes[str(path)] = sha256(path)
        im = self.load(str(path))
        if im.size != self.size:
            raise ValueError("World beauty dimensions mismatch")
        return im.copy()

    def journey_frame(self, f):
        t = Fraction(f, self.fps)
        visit = self.journey.active(t)
        source = round(self.journey.source_time(t) * self.fps) + 1
        image = self.base_image(source)
        record = {
            "frame": f,
            "source_frame": source,
            "weather": None,
            "photo_opacity": 0,
            "world_roles": [],
            "screen_roles": [],
            "geographic_flight": bool(visit and t < visit.arrival),
            "cloud_banks_2d": 0,
        }
        if visit and t >= visit.arrival:
            index = self.journey.visits.index(visit)
            frame = visit.weather_frame(t)
            layers = self.screen.render(
                frame, visit.plan, protected_regions=((0.59, 0.22, 0.94, 0.78),)
            )
            key = f"journey_{f:04d}"
            if any(
                e.space == "world_3d" and e.role != "sunlight" and e.strength > 0.0001
                for e in frame.effects
            ):
                image.alpha_composite(self.world_image(key))
                record["world_roles"] = sorted(
                    {e.role for e in frame.active_effects if e.space == "world_3d"}
                )
            image.alpha_composite(layers["behind_content"])
            image.alpha_composite(self.wash)
            card = self.cards[index]
            photo_opacity = visit.photo_opacity(t)
            if photo_opacity > 0:
                local = max(0, min(card["frame_count"] - 1, int((t - visit.photo_open) * self.fps)))
                path = Path(card["frames_directory"]) / card["frame_map"][local]
                # The native card owns reveal opacity; the host owns departure.
                exit_amount = 1 - smooth(
                    float((t - visit.photo_fade) / (visit.photo_end - visit.photo_fade))
                )
                opacity(image, self.load(str(path)), exit_amount)
            caption = smooth(float((t - visit.arrival) / Fraction(2, 5))) * (
                1 - smooth(float((t - visit.photo_fade) / (visit.photo_end - visit.photo_fade)))
            )
            opacity(image, self.art[index]["caption"], caption)
            image.alpha_composite(layers["in_front_of_content"])
            if visit.cloud_motion is not None:
                image.alpha_composite(self.cloud_screen.render(visit.cloud_motion, float(t)))
                record.update(
                    cloud_banks_2d=len(visit.cloud_motion.screen(float(t))),
                    cloud_phase=visit.cloud_motion.phase(float(t)),
                )
            record.update(
                weather=visit.weather,
                phase=frame.phase,
                content_ready=frame.content_ready,
                photo_opacity=photo_opacity,
                screen_roles=sorted(
                    {e.role for e in frame.active_effects if e.space == "screen_2d"}
                ),
                visit=visit.id,
            )
        elif t >= self.journey.visits[0].travel:
            image.alpha_composite(self.wash)
        if t < self.journey.visits[0].travel:
            opacity(
                image,
                self.opening,
                smooth(float((t - Fraction(1, 4)) / Fraction(4, 5)))
                * (1 - smooth(float((t - Fraction(16, 5)) / Fraction(6, 5)))),
            )
        elif t < self.journey.closing:
            image.alpha_composite(self.art[0]["chrome"])
            image.alpha_composite(*self.date_layer(f))
        else:
            opacity(
                image,
                self.closing,
                smooth(float((t - self.journey.closing - Fraction(2, 5)) / Fraction(4, 5))),
            )
            # Preserve full-frame panorama and all visited flags, with just the footer.
            footer = self.art[0]["chrome"].crop((0, self.size[1] - 100, self.size[0], self.size[1]))
            image.alpha_composite(footer, (0, self.size[1] - 100))
        self.audit.append(record)
        return image.convert("RGB")

    def gallery_frame(self, f):
        g = self.spec["gallery"]
        segment = round(g["segment_seconds"] * g["fps"])
        i = f // segment
        local = f % segment
        old, new = g["pairs"][i]
        start = Fraction(i) * Fraction(str(g["segment_seconds"]))
        t = start + Fraction(local, g["fps"])
        plan = self.library.compile(
            old, new, at=start + Fraction(str(g["trigger_seconds"])), seed=2026
        )
        frame = plan.evaluate(t)
        image = self.base_image(self.spec["anchors"][gallery_anchor(self.spec)]["reference_frame"])
        native = Fraction(local * g["native_fps"], g["fps"])
        a = native.numerator // native.denominator
        blend = float(native - a)
        world = self.world_image(f"gallery_{i:02d}_{a:03d}")
        if blend:
            following = self.world_image(f"gallery_{i:02d}_{a + 1:03d}")
            world = Image.blend(world.convert("RGBa"), following.convert("RGBa"), blend).convert(
                "RGBA"
            )
        image.alpha_composite(world)
        layers = self.screen.render(frame, plan)
        image.alpha_composite(layers["behind_content"])
        image.alpha_composite(layers["in_front_of_content"])
        image.alpha_composite(self.gallery_labels[i])
        phase = (
            "Previous weather"
            if frame.phase == "before"
            else "2D atmosphere"
            if frame.phase == "lead_2d"
            else "3D transition"
            if frame.phase == "handoff"
            else "Weather hold"
        )
        self.type.text(image, phase, 56, 249, 12, "grotesk", "#4b5a53", tracking=1)
        self.type.line(
            image, [(56, 282), (56 + 225 * (local / (segment - 1)), 282)], "#8f674e", 1.2
        )
        self.audit.append(
            {
                "frame": f,
                "pair": [old, new],
                "recipe": plan.recipe_id,
                "phase": frame.phase,
                "world_roles": sorted(
                    {e.role for e in frame.active_effects if e.space == "world_3d"}
                ),
                "screen_roles": sorted(
                    {e.role for e in frame.active_effects if e.space == "screen_2d"}
                ),
            }
        )
        return image.convert("RGB")

    def encode(self, kind):
        count = (
            self.spec["frame_count"]
            if kind == "journey"
            else round(self.spec["gallery"]["duration"] * self.fps)
        )
        height = self.size[1]
        stem = (
            f"terra-cantata-full-{height}p" if kind == "journey" else f"weather-anthology-{height}p"
        )
        output = self.out / (stem + ".mp4")
        temporary = self.out / (stem + ".encoding.mp4")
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
            str(count),
            str(temporary),
        ]
        proc = subprocess.Popen(command, stdin=subprocess.PIPE)
        self.audit = []
        try:
            for f in range(count):
                image = self.journey_frame(f) if kind == "journey" else self.gallery_frame(f)
                proc.stdin.write(image.tobytes())
                if f % 48 == 0:
                    print("ASSEMBLY_PROGRESS", kind, f, count, flush=True)
            proc.stdin.close()
            if proc.wait() != 0:
                raise RuntimeError("Encoding failed")
        except BaseException:
            proc.kill()
            proc.wait()
            raise
        subprocess.run(
            ["ffmpeg", "-v", "error", "-i", str(temporary), "-f", "null", "-"], check=True
        )
        temporary.replace(output)
        audit = {
            "status": "complete",
            "video": str(output),
            "sha256": sha256(output),
            "frame_count": count,
            "fps": self.fps,
            "resolution": list(self.size),
            "spec_sha256": sha256(self.spec_path),
            "world_fingerprint": self.world["fingerprint"],
            "silent": True,
            "composition": "cached Cycles terrain -> native Cycles depth weather -> 2D atmosphere -> native photo card -> foreground weather -> calendar",
            "route_contract": self.spec.get("route_contract"),
            "source_inputs": self.input_hashes,
            "frames": self.audit,
        }
        write(self.out / (stem + "-audit.json"), audit)
        print("VIDEO_READY", output, flush=True)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--spec", type=Path, default=ROOT / "artifacts/weather-complete-v3/spec.json")
    p.add_argument("--kind", choices=("journey", "gallery", "both"), default="journey")
    p.add_argument("--proof", action="store_true")
    args = p.parse_args()
    composition = Composition(args.spec, proofs=args.proof, group=args.kind)
    if args.proof:
        if args.kind in ("journey", "both"):
            for f in (216, 838, 1284):
                composition.journey_frame(f).save(
                    composition.out / f"journey-proof-{f:04d}.jpg", quality=95
                )
        if args.kind in ("gallery", "both"):
            for i in (0, 2, 3):
                composition.gallery_frame(i * 132 + 100).save(
                    composition.out / f"gallery-proof-{i:02d}.jpg", quality=95
                )
        print("COMPOSITION_PROOFS_READY")
        return
    for kind in ("journey", "gallery") if args.kind == "both" else (args.kind,):
        composition.encode(kind)


if __name__ == "__main__":
    main()
