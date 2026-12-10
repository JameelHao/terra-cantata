"""Build the full animated journey, with one Blender worker at a time."""

import argparse
import hashlib
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from terra_cantata.scene.render_size import parse_resolution, with_render  # noqa: E402

DEFAULT_PROJECT = ROOT / "examples/alps-six-stops/project.json"
DEFAULT_SPRITES = ROOT / "artifacts/cloud-choreography-v2/sprites/manifest.json"
BUNDLED_SPRITES = ROOT / "data/clouds/cloud-banks-v2/bundle.json"


def install_bundled_sprites(manifest, bundle_path=BUNDLED_SPRITES):
    """Place the committed cloud banks where render_cloud_bank_assets.py would write them.

    Writes the same files and manifest format as that renderer. Never replaces an
    existing file, and does nothing if the committed copies are LFS pointers or
    otherwise fail their digests. Returns True when the sprites were installed.
    """
    bundle = json.loads(bundle_path.read_text())
    output = manifest.resolve().parent
    targets = [output / item["file"] for item in bundle["sprites"]]
    if manifest.exists() or any(target.exists() for target in targets):
        return False
    payloads = []
    for item in bundle["sprites"]:
        data = (bundle_path.parent / item["file"]).read_bytes()
        if hashlib.sha256(data).hexdigest() != item["sha256"]:
            return False
        payloads.append(data)
    output.mkdir(parents=True, exist_ok=True)
    for target, data in zip(targets, payloads, strict=True):
        temporary = target.with_name(target.name + ".partial")
        temporary.write_bytes(data)
        temporary.replace(target)
    rendered = {
        "engine": bundle["engine"],
        "purpose": bundle["purpose"],
        "sprites": [
            {"path": str(target), "sha256": item["sha256"]}
            for target, item in zip(targets, bundle["sprites"], strict=True)
        ],
    }
    manifest.write_text(json.dumps(rendered, indent=2) + "\n")
    return True


def cloud_assets_ready(manifest):
    if not manifest.exists():
        return False
    try:
        sprites = json.loads(manifest.read_text())["sprites"]
        if len(sprites) != 4:
            return False
        for item in sprites:
            with Path(item["path"]).open("rb") as stream:
                if hashlib.file_digest(stream, "sha256").hexdigest() != item["sha256"]:
                    return False
        return True
    except (OSError, KeyError, ValueError):
        return False


def render_commands(spec_path, spec, kind):
    """Keep Blender source loading and the requested output group consistent."""
    commands = []
    if kind != "gallery":
        commands.append(
            [
                "blender",
                "--background",
                "--factory-startup",
                "--python-exit-code",
                "1",
                "--python",
                str(ROOT / "tools/render_weather_content.py"),
                "--",
                "--spec",
                str(spec_path),
            ]
        )
    commands.append(
        [
            "blender",
            "--background",
            "--factory-startup",
            spec["source_blend"],
            "--python-exit-code",
            "1",
            "--python",
            str(ROOT / "tools/render_weather_world.py"),
            "--",
            "--spec",
            str(spec_path),
            "--group",
            "all" if kind == "both" else kind,
        ]
    )
    for script in ("assemble_weather_complete.py", "review_weather_complete.py"):
        commands.append(
            [sys.executable, str(ROOT / "tools" / script), "--spec", str(spec_path), "--kind", kind]
        )
    return commands


def world_commands(inputs, output):
    return [
        [
            "blender",
            "--background",
            "--factory-startup",
            "--python-exit-code",
            "1",
            "--python",
            str(ROOT / "tools/build_world.py"),
            "--",
            "--inputs",
            str(inputs),
            "--output",
            str(output),
        ],
        [
            "blender",
            "--background",
            "--factory-startup",
            str(output / "world.blend"),
            "--python-exit-code",
            "1",
            "--python",
            str(ROOT / "tools/render_world_base.py"),
            "--",
            "--manifest",
            str(output / "scene-manifest.json"),
        ],
    ]


def test_render_inputs(inputs, output, resolution, samples):
    """World inputs for a quick test cut: the same geography at another size or sample count."""
    data = json.loads(inputs.read_text())
    data["scene_plan"] = with_render(data["scene_plan"], resolution, samples)
    output.mkdir(parents=True, exist_ok=True)
    path = output / "inputs.json"
    text = json.dumps(data, indent=2, sort_keys=True) + "\n"
    if not path.exists() or path.read_text() != text:
        path.write_text(text)
    return path


def scene_ready(path, inputs):
    try:
        receipt = json.loads(path.read_text())

        def digest(file):
            with Path(file).open("rb") as stream:
                return hashlib.file_digest(stream, "sha256").hexdigest()

        return (
            receipt["provenance"]["inputs"] == digest(inputs)
            and receipt["blend_sha256"] == digest(receipt["source_blend"])
            and all(
                digest(ROOT / name) == value
                for name, value in receipt["provenance"]["code"].items()
            )
        )
    except (OSError, KeyError, ValueError):
        return False


def main():
    p = argparse.ArgumentParser()
    p.add_argument(
        "--output", type=Path, help="Film workspace; default artifacts/<project id>/film"
    )
    p.add_argument("--cloud-sprites", type=Path, default=DEFAULT_SPRITES)
    p.add_argument("--kind", choices=("journey", "gallery", "both"), default="journey")
    p.add_argument("--project", type=Path, default=DEFAULT_PROJECT)
    p.add_argument(
        "--world-inputs", type=Path, help="Default .local/world/inputs/<project id>.json"
    )
    p.add_argument("--world-output", type=Path, help="Default artifacts/<project id>/world")
    p.add_argument(
        "--base-manifest",
        type=Path,
        help="Explicit existing complete base; otherwise build the repository world",
    )
    p.add_argument(
        "--source-blend",
        type=Path,
        help="Compatibility override for an older explicit base manifest",
    )
    p.add_argument(
        "--prepare-only",
        action="store_true",
        help="Write the composition spec without starting Blender",
    )
    p.add_argument(
        "--skip-prepare",
        action="store_true",
        help="Resume the existing spec without modifying its inputs",
    )
    p.add_argument(
        "--resolution",
        type=parse_resolution,
        help="Quick test cut: render WxH (e.g. 960x540) instead of the project's size",
    )
    p.add_argument(
        "--samples",
        type=int,
        help="Quick test cut: Cycles samples (e.g. 8) instead of the preset's",
    )
    p.add_argument(
        "--dry-run",
        action="store_true",
        help="Print build, preparation and render commands; run nothing",
    )
    args = p.parse_args()
    project_id = json.loads(args.project.read_text())["id"]
    test = args.resolution or args.samples
    home = ROOT / "artifacts" / project_id
    if test:
        size = "x".join(map(str, args.resolution)) if args.resolution else "project-size"
        home = home / f"test-{size}-s{args.samples or 'preset'}"
    args.output = args.output or home / "film"
    args.world_inputs = args.world_inputs or ROOT / ".local/world/inputs" / f"{project_id}.json"
    args.world_output = args.world_output or home / "world"
    spec_path = args.output.resolve() / "spec.json"
    world_output = args.world_output.resolve()
    base_path = args.base_manifest or world_output / "base-render-status.json"
    preparation = [
        sys.executable,
        str(ROOT / "tools/prepare_weather_complete.py"),
        "--output",
        str(spec_path.parent),
        "--cloud-sprites",
        str(args.cloud_sprites.resolve()),
        "--project",
        str(args.project.resolve()),
        "--base-manifest",
        str(base_path.resolve()),
    ]
    if args.source_blend:
        preparation += ["--source-blend", str(args.source_blend.resolve())]
    if args.resolution:
        preparation += ["--resolution", "x".join(map(str, args.resolution))]
    if args.samples:
        preparation += ["--samples", str(args.samples)]
    if args.dry_run:
        spec = (
            json.loads(spec_path.read_text())
            if spec_path.exists()
            else {"source_blend": str(world_output / "world.blend")}
        )
        print(
            json.dumps(
                {
                    "spec": str(spec_path),
                    "world_commands": world_commands(args.world_inputs.resolve(), world_output),
                    "prepare_command": preparation,
                    "commands": render_commands(spec_path, spec, args.kind),
                },
                ensure_ascii=False,
                indent=2,
            )
        )
        return
    if not args.skip_prepare:
        base = json.loads(base_path.read_text()) if base_path.exists() else {}
        ready = base.get("status") == "complete"
        if args.base_manifest is None and not args.prepare_only:
            if not args.world_inputs.exists():
                p.error("Prepare geographic inputs first with tools/prepare_world_data.py")
            if test:
                args.world_inputs = test_render_inputs(
                    args.world_inputs, world_output, args.resolution, args.samples
                )
            commands = world_commands(args.world_inputs.resolve(), world_output)
            if not scene_ready(world_output / "scene-manifest.json", args.world_inputs):
                subprocess.run(commands[0], cwd=ROOT, check=True)
                ready = False
            scene = json.loads((world_output / "scene-manifest.json").read_text())
            if not ready or base.get("blend_sha256") != scene["blend_sha256"]:
                subprocess.run(commands[1], cwd=ROOT, check=True)
        elif not ready:
            p.error("A complete base is required; --prepare-only never starts Blender")
        if not cloud_assets_ready(args.cloud_sprites) and install_bundled_sprites(
            args.cloud_sprites
        ):
            print("CLOUD_SPRITES_INSTALLED", args.cloud_sprites.resolve(), flush=True)
        if not cloud_assets_ready(args.cloud_sprites):
            if args.prepare_only:
                p.error("--prepare-only requires existing cloud sprites; it never starts Blender")
            subprocess.run(
                [
                    "blender",
                    "--background",
                    "--factory-startup",
                    "--python-exit-code",
                    "1",
                    "--python",
                    str(ROOT / "tools/render_cloud_bank_assets.py"),
                    "--",
                    "--output",
                    str(args.cloud_sprites.resolve().parent),
                ],
                cwd=ROOT,
                check=True,
            )
        subprocess.run(preparation, cwd=ROOT, check=True)
    spec = json.loads(spec_path.read_text())
    if args.kind != "journey" and len(spec.get("screen_cloud_source", {})) != 2:
        p.error("The optional legacy anthology requires its two terrain-weather-v2 cloud layers")
    if args.prepare_only:
        return
    for command in render_commands(spec_path, spec, args.kind):
        subprocess.run(command, cwd=ROOT, check=True)


if __name__ == "__main__":
    main()
