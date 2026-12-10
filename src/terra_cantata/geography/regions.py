"""Focus regions derived from an itinerary's own coordinates.

A focus region is a rectangle of native DEM detail around one or more stops.
Nearby stops share a region; regions never overlap, because each one replaces
the faces of the coarse regional surface underneath it.
"""

import math

MARGIN = 0.45  # degrees of terrain kept around the outermost stop
MIN_SIZE = (1.2, 1.0)  # longitude, latitude span of a single-stop region
MAX_SIZE = (2.0, 1.3)  # stops are grouped only while their region stays this small
GRID = 0.05


def _snap(value, up):
    steps = value / GRID
    steps = math.ceil(steps - 1e-9) if up else math.floor(steps + 1e-9)
    return round(steps * GRID, 2)


def _bounds(points):
    lons = [p[0] for p in points]
    lats = [p[1] for p in points]
    w, e = min(lons) - MARGIN, max(lons) + MARGIN
    s, n = min(lats) - MARGIN, max(lats) + MARGIN
    for axis, size in enumerate(MIN_SIZE):
        low, high = (w, e) if axis == 0 else (s, n)
        if high - low < size:
            middle = (low + high) / 2
            low, high = middle - size / 2, middle + size / 2
        if axis == 0:
            w, e = low, high
        else:
            s, n = low, high
    return [w, s, e, n]


def _fits(points):
    w, s, e, n = _bounds(points)
    return e - w <= MAX_SIZE[0] + 1e-9 and n - s <= MAX_SIZE[1] + 1e-9


def _overlap(a, b):
    return a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3]


def _clamp(bounds, coverage):
    w, s, e, n = bounds
    cw, cs, ce, cn = coverage
    return [
        _snap(max(w, cw), False),
        _snap(max(s, cs), False),
        _snap(min(e, ce), True),
        _snap(min(n, cn), True),
    ]


def auto_focus_regions(stops, coverage):
    """Group stops into non-overlapping focus regions.

    ``stops`` are dicts with ``id``, ``name``, ``lon`` and ``lat``;
    ``coverage`` is ``[west, south, east, north]`` of the prepared terrain.
    """
    unique = {}
    for stop in stops:
        unique.setdefault(stop["id"], stop)
    clusters = [[s] for s in unique.values()]
    while True:
        best = None
        for i in range(len(clusters)):
            for j in range(i + 1, len(clusters)):
                merged = clusters[i] + clusters[j]
                points = [(s["lon"], s["lat"]) for s in merged]
                if not _fits(points):
                    continue
                w, s, e, n = _bounds(points)
                area = (e - w) * (n - s)
                if best is None or area < best[0]:
                    best = (area, i, j)
        if best is None:
            break
        _, i, j = best
        clusters[i] = clusters[i] + clusters.pop(j)
    order = {s["id"]: k for k, s in enumerate(stops)}
    clusters.sort(key=lambda c: min(order[s["id"]] for s in c))
    for cluster in clusters:
        cluster.sort(key=lambda s: order[s["id"]])
    boxes = [_bounds([(s["lon"], s["lat"]) for s in c]) for c in clusters]
    # Two meshes may never cover the same ground. Neighbouring regions give up
    # margin at the middle of the gap between their stops; only stops whose
    # extents interleave on both axes share one region.
    changed = True
    while changed:
        changed = False
        for i in range(len(clusters)):
            for j in range(i + 1, len(clusters)):
                if not _overlap(boxes[i], boxes[j]):
                    continue
                cut = _separation(clusters[i], clusters[j])
                if cut is None:
                    clusters[i] = sorted(
                        clusters[i] + clusters.pop(j), key=lambda s: order[s["id"]]
                    )
                    boxes.pop(j)
                    boxes[i] = _bounds([(s["lon"], s["lat"]) for s in clusters[i]])
                else:
                    axis, value, i_low = cut
                    value = round(round(value / GRID) * GRID, 2)
                    low, high = (i, j) if i_low else (j, i)
                    boxes[low][axis + 2] = min(boxes[low][axis + 2], value)
                    boxes[high][axis] = max(boxes[high][axis], value)
                changed = True
                break
            if changed:
                break
    regions = []
    for index, (cluster, box) in enumerate(zip(clusters, boxes), start=1):
        regions.append(
            {
                "id": index,
                "name": " + ".join(s["name"] for s in cluster),
                "bounds": _clamp(box, coverage),
                "place_ids": [s["id"] for s in cluster],
            }
        )
    return regions


def _separation(a, b):
    """The axis with the widest gap between two groups of stops, and its midpoint."""
    best = None
    for axis, key in enumerate(("lon", "lat")):
        a_low, a_high = min(s[key] for s in a), max(s[key] for s in a)
        b_low, b_high = min(s[key] for s in b), max(s[key] for s in b)
        if a_high < b_low:
            gap, value, a_is_low = b_low - a_high, (a_high + b_low) / 2, True
        elif b_high < a_low:
            gap, value, a_is_low = a_low - b_high, (b_high + a_low) / 2, False
        else:
            continue
        if best is None or gap > best[0]:
            best = (gap, axis, value, a_is_low)
    return None if best is None else best[1:]


def check_regions(regions, stops, coverage):
    """Every stop lies inside exactly one region, and every region inside the coverage.

    Hand-placed regions may overlap slightly (the six-stop example does); the
    automatic ones never do.
    """
    cw, cs, ce, cn = coverage
    for stop in stops:
        if not (cw <= stop["lon"] <= ce and cs <= stop["lat"] <= cn):
            raise ValueError(f"{stop['id']} is outside the prepared terrain coverage")
    for a in regions:
        w, s, e, n = a["bounds"]
        if not (cw <= w < e <= ce and cs <= s < n <= cn):
            raise ValueError(f"Focus region {a['id']} leaves the terrain coverage")
    for stop in stops:
        owners = [r for r in regions if stop["id"] in r["place_ids"]]
        if len(owners) != 1:
            raise ValueError("Every scene stop needs exactly one prepared focus region")
        w, s, e, n = owners[0]["bounds"]
        if not (w <= stop["lon"] <= e and s <= stop["lat"] <= n):
            raise ValueError(f"{stop['id']} lies outside its focus region")
