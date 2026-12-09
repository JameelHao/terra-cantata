"""Check encoded frames and both independent cloud movement layers."""

import argparse
import json
import re
import subprocess
from pathlib import Path

from design_date_studies import ROOT, read, sha256
from PIL import Image, ImageStat

from terra_cantata.weather.cloud_choreography import CloudChoreography


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--output", type=Path, default=ROOT / "artifacts/cloud-choreography-v2")
    args = p.parse_args()
    out = args.output
    world = read(read(out / "world-latest.json")["manifest"])
    audit = read(out / "video-audit.json")
    video = Path(audit["video"])
    assert world["status"] == "complete" and len(world["rendered"]) == 384
    assert sha256(video) == audit["sha256"]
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
    assert (
        stream["width"],
        stream["height"],
        stream["r_frame_rate"],
        int(stream["nb_read_frames"]),
    ) == (2560, 1440, "24/1", 384)
    stats = out / "signalstats.txt"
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
    luma = [float(v) for v in re.findall(r"lavfi.signalstats.YAVG=([\d.]+)", stats.read_text())]
    assert len(luma) == 384 and min(luma) > 18
    checks = []
    for scene in world["scenes"]:
        name = scene["anchor"]
        cue = CloudChoreography(**scene["motion"])
        assert all(
            not r["sunbeams"] and r["weather"] == "overcast"
            for r in audit["frame_audit"]
            if r["segment"] == name
        )
        rows = [world["rendered"][f"{name}_{f:04d}"] for f in range(192)]
        assert all(not r["actors"] for r in rows if r["time"] <= cue.world_start)
        # Ground, not just the cloud overlay, was rendered in this lighting job.
        assert sha256(world["ground"][name]["path"]) == world["ground"][name]["sha256"]
        held = rows[106]
        assert len(held["actors"]) == 4
        assert all(a["kind"] == "volume" for a in held["actors"])
        enter = next(r for r in rows if r["actors"])
        first = enter["actors"][0]["location"]
        later = held["actors"][0]["location"]
        distance = sum((a - b) ** 2 for a, b in zip(first, later)) ** 0.5
        assert distance > 0.02
        leaving = rows[164]["actors"]
        assert leaving and leaving[0]["location"] != held["actors"][0]["location"]
        assert rows[191]["actors"] == []
        assert cue.screen(4.5) == () and all(p.active for p in cue.world(4.5))
        native = Path(world["frames_directory"]) / f"{name}_0106.png"
        with Image.open(native) as image:
            alpha = ImageStat.Stat(image.getchannel("A")).mean[0] / 255
        assert 0.0005 < alpha < 0.25
        checks.append(
            {
                "place": name,
                "native_translation_distance": distance,
                "hold_volume_count": 4,
                "hold_alpha": alpha,
                "first_world_time": enter["time"],
                "screen_lead_until": cue.world_start,
                "no_sunbeams": True,
                "spatial_exit": True,
            }
        )
    result = {
        "status": "passed",
        "video": str(video),
        "sha256": audit["sha256"],
        "seconds": float(probe["format"]["duration"]),
        "frames": 384,
        "resolution": [2560, 1440],
        "full_decode": "passed",
        "minimum_luma": min(luma),
        "checks": checks,
        "scope": "two eight-second cloud motion studies, not a replacement full film",
        "visual_approval": False,
    }
    (out / "verification.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps(result, ensure_ascii=False))


if __name__ == "__main__":
    main()
