"""Check that this machine can make a film, and say how to fix what is missing.

Prints one JSON object: ``ready`` plus a list of checks, each with ``ok`` and,
when it fails, the exact ``fix`` command. Exit code 0 when everything is ready.
Nothing is installed or downloaded by this script.
"""

import hashlib
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BLENDER_MINIMUM = (5, 2)


def run(command):
    try:
        return subprocess.run(command, capture_output=True, text=True, timeout=60).stdout
    except (OSError, subprocess.TimeoutExpired):
        return ""


def check(name, ok, detail="", fix=None):
    return {"name": name, "ok": bool(ok), "detail": detail, **({} if ok else {"fix": fix})}


def lfs_pointers():
    """Committed binaries that are still Git LFS pointer files."""
    pointers = 0
    for folder in ("data/alps/world", "data/clouds"):
        for path in (ROOT / folder).rglob("*"):
            if path.suffix in (".png", ".jpg") and path.stat().st_size < 200:
                if path.read_bytes().startswith(b"version https://git-lfs"):
                    pointers += 1
    return pointers


def main():
    checks = []
    checks.append(
        check(
            "python",
            sys.version_info >= (3, 11),
            sys.version.split()[0],
            "Install Python 3.11 or newer",
        )
    )
    try:
        import numpy  # noqa: F401
        import PIL  # noqa: F401
        import scipy  # noqa: F401
        import shapely  # noqa: F401

        import terra_cantata  # noqa: F401

        installed = True
    except ImportError:
        installed = False
    checks.append(
        check(
            "package",
            installed,
            sys.executable,
            "python3 -m venv .venv && .venv/bin/python -m pip install -e '.[dev]' "
            "(then run tools with .venv/bin/python)",
        )
    )
    version = run(["blender", "--version"])
    found = re.search(r"Blender (\d+)\.(\d+)\.?(\d*)", version)
    blender = tuple(int(v) for v in found.groups()[:2]) if found else None
    checks.append(
        check(
            "blender",
            blender and blender >= BLENDER_MINIMUM,
            version.splitlines()[0] if version else "not on PATH",
            "Install Blender 5.2 LTS and put `blender` on PATH "
            "(macOS: ln -s /Applications/Blender.app/Contents/MacOS/Blender /usr/local/bin/blender)",
        )
    )
    checks.append(
        check(
            "ffmpeg",
            shutil.which("ffmpeg") and shutil.which("ffprobe"),
            run(["ffmpeg", "-version"]).split("\n")[0],
            "Install FFmpeg (macOS: brew install ffmpeg)",
        )
    )
    lfs = run(["git", "lfs", "version"])
    checks.append(check("git-lfs", lfs, lfs.strip(), "Install Git LFS, then: git lfs install"))
    pointers = lfs_pointers()
    checks.append(
        check(
            "lfs-data",
            pointers == 0,
            f"{pointers} files are still LFS pointers",
            "git lfs pull",
        )
    )
    sources = json.loads((ROOT / "design/date-design-v3/font-sources.json").read_text())
    missing = []
    for item in sources["files"]:
        path = ROOT / sources["local_directory"] / item["file_name"]
        if item["role"] in ("bodoni", "bodoni-italic"):
            continue  # only the presentation studies use Bodoni Moda
        if not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest() != item["sha256"]:
            missing.append(item["file_name"])
    checks.append(
        check(
            "fonts",
            not missing,
            ", ".join(missing) or "Fraunces, Fraunces Italic, Space Grotesk",
            ".venv/bin/python tools/fetch_fonts.py",
        )
    )
    world = ROOT / ".local/world/assets/cinematic/lod-config.json"
    checks.append(
        check(
            "geography",
            world.is_file(),
            str(world.parent.parent.parent),
            ".venv/bin/python tools/prepare_world_data.py --project <project.json> --rebuild --download",
        )
    )
    free = shutil.disk_usage(ROOT).free / 2**30
    checks.append(
        check("disk", free >= 30, f"{free:.0f} GiB free", "Free at least 30 GiB for frame caches")
    )
    # Geography is built by the first film step, so it is advisory only.
    ready = all(c["ok"] for c in checks if c["name"] != "geography")
    print(json.dumps({"ready": ready, "checks": checks}, indent=2))
    return 0 if ready else 1


if __name__ == "__main__":
    sys.exit(main())
