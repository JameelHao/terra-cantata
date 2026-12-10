"""Cloud movement shared by screen and world renderers, independent of albums.

Positions, not an opacity envelope, perform the entrance and exit. Screen
coordinates describe composition; the Blender adapter projects world poses
onto actual elevated Earth coordinates and uses terrain depth occlusion.
"""

import math
from dataclasses import dataclass

from .cloud_passage import smooth


def mix(a, b, t):
    return a + (b - a) * t


@dataclass(frozen=True)
class ScreenCloudPose:
    index: int
    x: float
    y: float
    width: float
    height: float
    angle: float
    opacity: float
    blur: float
    depth: str


@dataclass(frozen=True)
class WorldCloudPose:
    index: int
    x: float
    y: float
    altitude: float
    scale: float
    evolution: float
    active: bool


DEFAULT_RESTS = ((0.24, 0.28, 0.23), (0.53, 0.19, 0.31), (0.16, 0.52, 0.17), (0.41, 0.65, 0.21))


@dataclass(frozen=True)
class CloudChoreography:
    """Two authored motions: bank formation and a slower, asymmetric opening.

    ``start`` follows arrival. ``exit_at`` is an optional host departure cue;
    without one, the native low clouds continue to drift indefinitely.
    """

    start: float
    kind: str = "gather"
    exit_at: float | None = None
    seed: int = 2026
    world_delay: float = 0.72
    # Final (x, y, altitude) of each world cloud; a stop's layout replaces
    # the four historical rests, so stops no longer share one arrangement.
    rests: tuple = DEFAULT_RESTS

    def __post_init__(self):
        if self.kind not in ("gather", "part"):
            raise ValueError("Cloud motion must be gather or part")
        if self.start < 0 or self.world_delay <= 0:
            raise ValueError("Cloud motion needs a nonnegative start and 2D lead")
        if not self.rests:
            raise ValueError("Cloud motion needs at least one world cloud")
        if self.exit_at is not None and self.exit_at < self.start + 3.1:
            raise ValueError("Departure must leave time for formation and reveal")

    @property
    def reveal_at(self):
        return self.start + (2.25 if self.kind == "gather" else 2.05)

    @property
    def world_start(self):
        return self.start + self.world_delay

    def phase(self, time):
        t = time - self.start
        if t < 0:
            return "before"
        if self.exit_at is not None and time >= self.exit_at:
            return "departure"
        if t < self.world_delay:
            return "screen_entry"
        if t < 1.55:
            return "world_formation"
        if t < 3.1:
            return "parting"
        return "hold"

    def screen(self, time):
        t = time - self.start
        if t < 0:
            return ()
        # Each bank has its own depth, silhouette, arrival and vertical arc.
        banks = (
            (-1, 0.30, 0.99, 0.70, 0.00, 0.80, "far"),
            (1, 0.65, 0.94, 0.64, 0.13, 0.79, "far"),
            (-1, 0.64, 0.91, 0.70, 0.20, 0.98, "middle"),
            (1, 0.34, 0.90, 0.74, 0.34, 0.96, "middle"),
            (-1, 0.02, 0.82, 0.62, 0.38, 0.94, "near"),
            (1, 0.96, 0.86, 0.62, 0.48, 0.97, "near"),
        )
        result = []
        for i, (side, y, width, height, lag, alpha, depth) in enumerate(banks):
            duration = 0.94 if self.kind == "gather" else 0.63
            inward = smooth((t - lag) / duration)
            opening_at = (1.12 if self.kind == "gather" else 0.73) + lag * 0.45
            opening = smooth((t - opening_at) / (1.68 if self.kind == "gather" else 2.0))
            outside = -0.68 if side < 0 else 1.68
            center = (0.22 if side < 0 else 0.78) + (i % 3 - 1) * 0.025
            x = mix(outside, center, inward)
            x = mix(x, outside + side * 0.14, opening)
            # A curved departure, not the entrance sequence played backwards.
            arc = (0.15 if i % 2 == 0 else -0.13) * math.sin(opening * math.pi)
            yy = y + arc + (0.014 if side < 0 else -0.014) * math.sin(inward * math.pi)
            scale = mix(0.78, 1.04, inward) * (
                1 + 0.14 * opening if depth == "near" else 1 - 0.06 * opening
            )
            opacity = alpha if t > lag else 0
            if t > 3.35:
                opacity = 0  # all banks already lie outside the frame
            if opacity:
                result.append(
                    ScreenCloudPose(
                        i,
                        x,
                        yy,
                        width * scale,
                        height * scale,
                        side * (4 * math.sin(inward * math.pi) + 7 * math.sin(opening * math.pi)),
                        opacity,
                        2.2 if depth == "far" else 0.75 if depth == "near" else 0,
                        depth,
                    )
                )
        if self.exit_at is not None:
            q = (time - self.exit_at) / 1.35
            if 0 < q < 1:
                # A wind-driven foreground tail sweeps across and leaves the
                # opposite edge. It does not replay the bilateral entrance.
                for i, y in enumerate((0.10, 0.83)):
                    p = smooth((q - i * 0.10) / 0.84)
                    result.append(
                        ScreenCloudPose(
                            4 + i,
                            mix(-0.8, 1.85, p),
                            y - 0.08 * math.sin(p * math.pi),
                            0.95,
                            0.51,
                            -5 + 11 * p,
                            0.80,
                            1.3,
                            "near",
                        )
                    )
        return tuple(result)

    def world(self, time):
        t = time - self.world_start
        rests = self.rests
        if t < 0:
            return tuple(WorldCloudPose(i, 0, 0, 0.2, 0, 0, False) for i in range(len(rests)))
        # Distinct final positions leave the landmark and photograph legible.
        result = []
        for i, (rx, ry, rh) in enumerate(rests):
            side = -1 if i % 2 == 0 else 1
            lag = i * 0.09
            born = smooth((t - lag) / 0.68)
            if self.kind == "gather":
                approach = smooth((t - lag) / 1.12)
                sx = -0.16 if side < 0 else 1.13
                sy = ry + (0.14 if i % 2 == 0 else -0.15)
                cx = 0.36 + side * 0.075
                cy = ry + (0.04 if i % 4 < 2 else -0.04)
                x = mix(sx, cx, approach)
                y = mix(sy, cy, approach)
                split = smooth((t - 1.05 - i * 0.07) / 1.0)
                x = mix(x, rx, split)
                y = mix(y, ry, split)
            else:
                # Several billows form one bank, then open at different depths.
                split = smooth((t - lag) / 1.9)
                x = mix(0.365 + side * 0.025, rx, split)
                y = mix(0.40 + (i % 4 - 1.5) * 0.035, ry, split)
            drift = max(0, t - 2.2)
            x += 0.014 * math.sin(drift * 0.52 + i) * smooth(drift / 0.7)
            y += 0.009 * math.sin(drift * 0.38 + i * 1.7) * smooth(drift / 0.7)
            altitude = mix(rh + 0.13, rh, born)
            scale = mix(0.40, 1, born)
            evolution = self.seed * 0.001 + i * 0.51 + t * 0.10 + 0.24 * math.sin(born * math.pi)
            active = t > lag
            if self.exit_at is not None:
                out = smooth((time - self.exit_at - i * 0.07) / 1.25)
                x += out * 1.35
                y -= out * (0.08 + 0.025 * i)
                altitude += out * 0.10
                active = active and time < self.exit_at + 1.7
            result.append(WorldCloudPose(i, x, y, altitude, scale, evolution, active))
        return tuple(result)
