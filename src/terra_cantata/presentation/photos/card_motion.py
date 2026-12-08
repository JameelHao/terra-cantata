"""A photograph remains a 2D design element, positioned on a 3D card."""
from dataclasses import dataclass

from terra_cantata.weather.cloud_passage import smooth


@dataclass(frozen=True)
class CardPose:
    opacity: float
    z: float
    yaw: float
    scale: float
    drop: float


def card_pose(spec, time):
    start, end = spec["reveal"]
    if end <= start:
        raise ValueError("Photo reveal needs a positive interval")
    p = smooth((time - start) / (end - start))
    motion = spec["motion"]
    return CardPose(p, motion["start_z"] + p * (motion["settled_z"] - motion["start_z"]),
                    motion["start_yaw"] + p * (motion["settled_yaw"] - motion["start_yaw"]),
                    motion["start_scale"] + p * (1 - motion["start_scale"]),
                    motion["start_drop"] * (1 - p))
