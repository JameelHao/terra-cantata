"""Seeded, per-stop layouts for the native world clouds.

Each stop gets its own cloud count, positions, sizes and heights, derived from
a stable seed and the weather's cloud coverage. The same stop always produces
the same layout, so renders stay reproducible and cacheable, but no two stops
repeat one arrangement. Positions are normalized screen coordinates of the
arrival view; the Blender adapter projects them onto the elevated Earth.
"""

import hashlib
import math
import random
from dataclasses import dataclass

MIN_CLOUDS = 1
MAX_CLOUDS = 8
# Smallest centre distance between two clouds (16:9 screen units).
MIN_GAP = 0.14

# Normalized screen rectangles kept clear: the date and title block, and the
# photograph card. The landmark flag sits near the frame's optical centre.
TITLE = (0.0, 0.0, 0.36, 0.32)
PHOTO_CARD = (0.56, 0.14, 1.0, 0.86)
LANDMARK = (0.37, 0.47, 0.085)  # centre x, centre y, clear radius


@dataclass(frozen=True)
class CloudSlot:
    x: float
    y: float
    altitude: float
    size: float  # multiplier of the base cumulus size


def stable_seed(*parts):
    """A process-independent integer seed (Python's hash() is salted)."""
    text = "\x1f".join(str(p) for p in parts)
    return int.from_bytes(hashlib.sha256(text.encode()).digest()[:8], "big")


def cloud_count(coverage, rng):
    """Clear skies get one to three clouds; overcast skies five to eight."""
    if not 0 <= coverage <= 1:
        raise ValueError("Coverage must lie in [0, 1]")
    n = round(0.6 + coverage * 7.4 + rng.uniform(-1.2, 1.2))
    return max(MIN_CLOUDS, min(MAX_CLOUDS, n))


def _blocked(x, y):
    for x0, y0, x1, y1 in (TITLE, PHOTO_CARD):
        if x0 <= x <= x1 and y0 <= y <= y1:
            return True
    cx, cy, r = LANDMARK
    return math.hypot((x - cx) * 1.78, y - cy) < r * 1.78


def layout(seed, coverage):
    """Place clouds by best-candidate sampling: spread out, never in a grid."""
    rng = random.Random(seed)
    count = cloud_count(coverage, rng)
    slots = []
    for _ in range(count):
        best, best_score = None, -1.0
        # Few candidates keep it loose; pure farthest-point sampling would
        # push every cloud into the corners, where the frame cuts them off.
        candidates = 0
        for _ in range(200):
            # Round first, so the stored slot is exactly the one checked.
            x, y = round(rng.uniform(0.06, 0.94), 4), round(rng.uniform(0.10, 0.90), 4)
            # Distance in screen aspect (16:9) to the nearest placed cloud.
            gap = min(
                (math.hypot((x - s.x) * 1.78, y - s.y) for s in slots),
                default=0.5,
            )
            if _blocked(x, y) or gap < MIN_GAP:
                continue
            edge = min(x, 1 - x, y, 1 - y)
            score = min(gap, 0.45) - 1.5 * max(0.0, 0.16 - edge)
            if score > best_score:
                best, best_score = (x, y), score
            candidates += 1
            if candidates == 8:
                break
        if best is None:
            continue
        # Denser skies sit lower and heavier; sparse ones higher and smaller.
        altitude = rng.uniform(0.15, 0.30) + (1 - coverage) * 0.04
        size = rng.uniform(0.70, 1.30) * (0.88 + coverage * 0.22)
        slots.append(CloudSlot(best[0], best[1], round(altitude, 4), round(size, 4)))
    return tuple(slots)
