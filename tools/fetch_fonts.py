"""Download the open-licence fonts the film uses and verify them by SHA-256.

Sources, licences and checksums are pinned in design/date-design-v3/font-sources.json.
Existing verified files are kept; a file that differs from its pin is never overwritten.
"""

import hashlib
import json
import sys
from pathlib import Path
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
SOURCES = ROOT / "design/date-design-v3/font-sources.json"


def digest(data):
    return hashlib.sha256(data).hexdigest()


def main():
    sources = json.loads(SOURCES.read_text())
    folder = ROOT / sources["local_directory"]
    folder.mkdir(parents=True, exist_ok=True)
    failed = False
    for item in sources["files"]:
        target = folder / item["file_name"]
        if target.exists():
            ok = digest(target.read_bytes()) == item["sha256"]
            print(("FONT_OK " if ok else "FONT_DIFFERS ") + item["file_name"])
            failed |= not ok
            continue
        request = Request(item["download_url"], headers={"User-Agent": "TerraCantata/0.1"})
        with urlopen(request, timeout=120) as response:
            data = response.read()
        if digest(data) != item["sha256"]:
            print(f"FONT_CHECKSUM_MISMATCH {item['file_name']}: upstream changed; not installed")
            failed = True
            continue
        temporary = target.with_name(target.name + ".partial")
        temporary.write_bytes(data)
        temporary.replace(target)
        print("FONT_INSTALLED " + item["file_name"])
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
