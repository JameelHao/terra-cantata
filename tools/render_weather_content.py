"""Render the full calendar and six photo cards in one sequential Blender job."""

import argparse
import hashlib
import json
import runpy
import sys
from pathlib import Path

import bpy

ROOT = Path(__file__).resolve().parents[1]
p = argparse.ArgumentParser()
p.add_argument("--spec", type=Path, required=True)
args = p.parse_args(sys.argv[sys.argv.index("--") + 1 :])
spec = json.loads(args.spec.read_text())
for script, path in [("render_almanac_motion.py", spec["date_spec"])] + [
    ("render_photo_card.py", visit["card_spec"]) for visit in spec["visits"]
]:
    if script == "render_photo_card.py":

        def digest(file):
            with Path(file).open("rb") as stream:
                return hashlib.file_digest(stream, "sha256").hexdigest()

        latest = Path(path).parent / "card/latest.json"
        if latest.exists():
            cached = json.loads(Path(json.loads(latest.read_text())["manifest"]).read_text())
            expected = {
                "spec": digest(path),
                "renderer": digest(ROOT / "tools" / script),
                "blender": bpy.app.version_string,
                "motion": digest(ROOT / "src/terra_cantata/presentation/photos/card_motion.py"),
            }
            if cached["status"] == "complete" and cached["provenance"] == expected:
                folder = Path(cached["frames_directory"])
                if all(
                    (folder / name).exists()
                    and digest(folder / name)
                    == cached["rendered"][str(int(Path(name).stem.split("_")[-1]))]["sha256"]
                    for name in set(cached["frame_map"])
                ):
                    print("CARD_CACHE_VALID", path, flush=True)
                    continue
    sys.argv = ["blender", "--", "--spec", path]
    runpy.run_path(str(ROOT / "tools" / script), run_name="__main__")
print("ALL_CONTENT_READY", flush=True)
