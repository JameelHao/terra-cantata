"""Sequential native rendering and assembly of the two-layer cloud study."""

import argparse
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
from design_date_studies import sha256


def run(args):
    subprocess.run(args, cwd=ROOT, check=True)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--output", type=Path, default=ROOT / "artifacts/cloud-choreography-v2")
    args = p.parse_args()
    out = args.output.resolve()
    out.mkdir(parents=True, exist_ok=True)
    asset_manifest = out / "sprites/manifest.json"
    sprites = (
        json.loads(asset_manifest.read_text()).get("sprites", []) if asset_manifest.exists() else []
    )
    if len(sprites) != 4 or any(
        not Path(s["path"]).exists() or sha256(s["path"]) != s["sha256"] for s in sprites
    ):
        run(
            [
                "blender",
                "--background",
                "--factory-startup",
                "--python",
                str(ROOT / "tools/render_cloud_bank_assets.py"),
                "--",
                "--output",
                str(out / "sprites"),
            ]
        )
    host = json.loads((ROOT / "artifacts/weather-complete-v1/spec.json").read_text())
    latest = out / "world-latest.json"
    ready = False
    if latest.exists():
        manifest = json.loads(Path(json.loads(latest.read_text())["manifest"]).read_text())
        sources = {
            "source": Path(host["source_blend"]),
            "motion": ROOT / "src/terra_cantata/weather/cloud_choreography.py",
            "adapter": ROOT / "src/terra_cantata/adapters/blender/weather.py",
            "material": ROOT / "src/terra_cantata/adapters/blender/cloud_geometry.py",
            "tool": ROOT / "tools/render_cloud_motion_study.py",
            "library": Path(host["library"]),
        }
        ready = manifest["status"] == "complete" and all(
            manifest["provenance"].get(k) == sha256(v) for k, v in sources.items()
        )
        ready = (
            ready
            and len(manifest["rendered"]) == 384
            and all(
                (Path(manifest["frames_directory"]) / (key + ".png")).exists()
                and sha256(Path(manifest["frames_directory"]) / (key + ".png")) == value["sha256"]
                for key, value in manifest["rendered"].items()
            )
        )
        ready = ready and all(
            Path(g["path"]).exists() and sha256(g["path"]) == g["sha256"]
            for g in manifest["ground"].values()
        )
    if not ready:
        run(
            [
                "blender",
                "--background",
                "--factory-startup",
                host["source_blend"],
                "--python",
                str(ROOT / "tools/render_cloud_motion_study.py"),
                "--",
                "--output",
                str(out),
            ]
        )
    run([sys.executable, str(ROOT / "tools/assemble_cloud_motion_study.py"), "--output", str(out)])
    run([sys.executable, str(ROOT / "tools/review_cloud_motion_study.py"), "--output", str(out)])


if __name__ == "__main__":
    main()
