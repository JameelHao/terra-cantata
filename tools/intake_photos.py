"""Photos folder → intake report → project, with recognition by the driving agent.

    python tools/intake_photos.py PHOTOS --workspace .local/projects/<id> --recognizer-consent

Exit codes: 0 project written; 3 the agent must answer recognition requests
(see docs/agent-recognition.md), then rerun the same command; 2 usage or
validation error. The workspace is private: it holds previews of the photos.
"""

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from PIL import Image, ImageOps

from terra_cantata.intake import recognition
from terra_cantata.intake.direct import make_project
from terra_cantata.intake.photos import render_copy, sha256
from terra_cantata.intake.report import build, slug
from terra_cantata.standards import StandardViolation, check_intake, validate_shape

NEEDS_RECOGNITION = 3
BINDINGS = ROOT / ".local/asset-bindings.json"


def write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n")


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    p.add_argument("photos", type=Path, help="Folder of photos (searched recursively)")
    p.add_argument("--workspace", type=Path, required=True)
    p.add_argument("--project-id", help="Default: the workspace folder name")
    p.add_argument("--title", default="Alps journey")
    p.add_argument("--camera-timezone", help="IANA zone the camera clock was set to")
    p.add_argument("--transit-gap-hours", type=float, default=2)
    p.add_argument("--recognizer", choices=("agent", "none"), default="agent")
    p.add_argument(
        "--recognizer-consent",
        action="store_true",
        help="The photos' owner allows previews to be shown to the agent's hosted model",
    )
    args = p.parse_args()
    workspace = args.workspace.resolve()
    files = sorted(f for f in args.photos.rglob("*") if f.is_file() and not f.name.startswith("."))
    if not files:
        p.error("No photos found")
    options = {
        "camera_timezone": args.camera_timezone,
        "transit_gap_hours": args.transit_gap_hours,
        "recognizer": args.recognizer,
        "recognizer_consent": args.recognizer_consent,
    }
    try:
        report, requests, skipped, paths = build(files, workspace, options)
        by_id = {p["id"]: p for p in report["photos"]}
        if recognition.absorb_answers(workspace, by_id):
            report, requests, skipped, paths = build(files, workspace, options)
    except (ValueError, recognition.AnswerError) as exc:
        print(f"INTAKE_ERROR {exc}", file=sys.stderr)
        return 2
    write(workspace / "intake/report.json", report)
    write(workspace / "intake/skipped.json", skipped)
    if requests:
        path = recognition.write_requests(workspace, requests)
        print(
            json.dumps(
                {
                    "status": "needs_recognition",
                    "requests": str(path),
                    "photos": len(requests),
                    "next": "Open every preview listed in requests.json, write answers.json "
                    "next to it as docs/agent-recognition.md describes, then rerun this command.",
                },
                ensure_ascii=False,
            )
        )
        return NEEDS_RECOGNITION
    try:
        check_intake(report)
    except StandardViolation as exc:
        print("INTAKE_INVALID " + str(exc), file=sys.stderr)
        return 2
    renders = {}
    for visit in report["visits"]:
        pid = visit["representative_photo_id"]
        source = render_copy(paths[pid], workspace / "photos" / f"{pid}.jpg")
        with Image.open(source) as im:
            width, height = ImageOps.exif_transpose(im).size
        renders[pid] = (source, sha256(source), width, height)
    project_id = args.project_id or slug(workspace.name)
    project, applied = make_project(
        report, recognition.load_cache(workspace), renders, project_id=project_id, title=args.title
    )
    validate_shape(project, "project")
    # Asset ids are content hashes, so several projects share one bindings file safely.
    bindings = json.loads(BINDINGS.read_text()) if BINDINGS.is_file() else {"assets": {}}
    bindings.setdefault("schema_version", "0.1")
    bindings.setdefault("scope", "Local read-only asset bindings; excluded from Git.")
    for asset in project["assets"]:
        bindings["assets"][asset["id"]] = str(renders[asset["id"]][0])
    write(BINDINGS, bindings)
    write(workspace / "project.json", project)
    review = [i for i in report["issues"] if i["severity"] != "info"]
    print(
        json.dumps(
            {
                "status": "project_ready",
                "project": str(workspace / "project.json"),
                "visits": [
                    {
                        "id": v["id"],
                        "place": next(
                            p["name"] for p in project["places"] if p["id"] == v["place_id"]
                        ),
                        "date": v["when"]["value"],
                    }
                    for v in project["visits"]
                ],
                "defaults_applied": applied,
                "needs_review": review,
                "skipped_files": len(skipped),
                "next": f"python tools/prepare_world_data.py --project {workspace / 'project.json'} "
                "--download, then python tools/build_weather_film.py --project "
                f"{workspace / 'project.json'}",
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
