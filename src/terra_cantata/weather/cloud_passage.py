"""Deterministic camera-near cloud passage, independent of Blender."""

from dataclasses import dataclass
import math


def smooth(value):
    value = max(0.0, min(1.0, value))
    return value**3 * (value * (value * 6 - 15) + 10)


@dataclass(frozen=True)
class CloudPose:
    screen_x: float
    screen_y: float
    z: float
    strength: float
    evolution: float


def bank_pose(bank, time):
    """The two banks cross at different depths and keep moving past the lens."""
    if bank["end"] <= bank["start"] or bank["side"] not in (-1, 1):
        raise ValueError("Cloud bank needs a positive travel interval and a side")
    progress = max(0.0, min(1.0, (time - bank["start"]) / (bank["end"] - bank["start"])))
    travel = 0.8 * progress + 0.2 * smooth(progress)
    x = -0.6 + 2.2 * travel
    if bank["side"] > 0:
        x = 1 - x
    y = bank["y"] + 0.025 * math.sin(progress * math.pi) * bank["side"]
    if "screen_path" in bank:
        x0, y0, x1, y1 = bank["screen_path"]
        x, y = x0 + (x1 - x0) * travel, y0 + (y1 - y0) * travel
    strength = (
        0.0
        if progress <= 0 or progress >= 1
        else smooth(progress / 0.10) * (1 - smooth((progress - 0.90) / 0.10))
    )
    return CloudPose(
        x,
        y,
        bank["z"] + bank["approach"] * travel,
        strength,
        bank["seed"] * 0.17 + max(0, time) * 0.025,
    )


def snow_strength(config, time):
    if config["full"] <= config["start"]:
        raise ValueError("Snow needs a positive reveal interval")
    return smooth((time - config["start"]) / (config["full"] - config["start"]))


def screen_point(spec, x, y, z):
    """Pinhole projection with a fixed horizontal sensor fit."""
    width = (spec["camera_z"] - z) * spec["sensor_width_mm"] / spec["lens_mm"]
    aspect = spec["preview_resolution"][0] / spec["preview_resolution"][1]
    return ((x - 0.5) * width, (0.5 - y) * width / aspect, z)
