"""Travel lines between consecutive stops.

Each leg is taken from the first source available:

1. ``osrm_bundled`` – a committed OpenStreetMap road route with exactly these endpoints;
2. ``osrm`` – a road route fetched from the public OSRM server, only when the
   caller allows it (it sends the two stop coordinates to that server);
3. ``direct`` – a great-circle line, computed offline.

Every result records its source, so a film never presents an invented line as a road.
"""

import json
import math
import shutil
from pathlib import Path
from urllib.request import Request, urlopen

BUNDLED = "assets/production-v11/route-sources.json"
OSRM = "https://router.project-osrm.org/route/v1/driving/{a};{b}?overview=full&geometries=geojson"
EARTH_METRES = 6371008.8


def _endpoints(url):
    query = url.split("/driving/", 1)[1].split("?", 1)[0]
    return tuple(tuple(float(v) for v in part.split(",")) for part in query.split(";"))


def _key(a, b):
    return ((a["lon"], a["lat"]), (b["lon"], b["lat"]))


def bundled_roads(root):
    """Committed road routes by endpoint pair."""
    path = Path(root) / BUNDLED
    if not path.is_file():
        return {}
    sources = json.loads(path.read_text())["sources"]
    roads = {}
    for index, source in enumerate(sources):
        file = path.parent / f"road-{index}.json"
        if file.is_file():
            roads[_endpoints(source["url"])] = file
    return roads


def great_circle(a, b, step_metres=500):
    lon1, lat1, lon2, lat2 = map(math.radians, (a["lon"], a["lat"], b["lon"], b["lat"]))
    p1 = (math.cos(lat1) * math.cos(lon1), math.cos(lat1) * math.sin(lon1), math.sin(lat1))
    p2 = (math.cos(lat2) * math.cos(lon2), math.cos(lat2) * math.sin(lon2), math.sin(lat2))
    angle = math.acos(max(-1.0, min(1.0, sum(x * y for x, y in zip(p1, p2)))))
    distance = angle * EARTH_METRES
    count = max(2, int(distance / step_metres) + 1)
    coordinates = []
    for k in range(count):
        t = k / (count - 1)
        if angle < 1e-12:
            v = p1
        else:
            f1 = math.sin((1 - t) * angle) / math.sin(angle)
            f2 = math.sin(t * angle) / math.sin(angle)
            v = tuple(f1 * x + f2 * y for x, y in zip(p1, p2))
        coordinates.append(
            [
                round(math.degrees(math.atan2(v[1], v[0])), 6),
                round(math.degrees(math.atan2(v[2], math.hypot(v[0], v[1]))), 6),
            ]
        )
    return coordinates, distance


def fetch_osrm(a, b, timeout=60):
    url = OSRM.format(a=f"{a['lon']},{a['lat']}", b=f"{b['lon']},{b['lat']}")
    request = Request(url, headers={"User-Agent": "TerraCantata/0.1"})
    with urlopen(request, timeout=timeout) as response:
        data = json.loads(response.read())
    if data.get("code") != "Ok":
        raise ValueError(f"OSRM found no road between {a['name']} and {b['name']}")
    return url, data


def resolve_routes(root, stops, cache_dir, *, fetch_roads=False):
    """Write ``road-<i>.json`` for every leg into ``cache_dir`` and describe their sources."""
    cache_dir = Path(cache_dir)
    cache_dir.mkdir(parents=True, exist_ok=True)
    roads = bundled_roads(root)
    legs = []
    for index, (a, b) in enumerate(zip(stops[:-1], stops[1:])):
        target = cache_dir / f"road-{index}.json"
        key = _key(a, b)
        if key in roads:
            data, source, url = json.loads(roads[key].read_text()), "osrm_bundled", None
            if roads[key].resolve() != target.resolve():
                shutil.copyfile(roads[key], target)
        elif fetch_roads:
            url, data = fetch_osrm(a, b)
            source = "osrm"
        else:
            coordinates, distance = great_circle(a, b)
            data = {
                "code": "Ok",
                "routes": [
                    {
                        "distance": distance,
                        "geometry": {"type": "LineString", "coordinates": coordinates},
                    }
                ],
            }
            source, url = "direct", None
        if source != "osrm_bundled":
            target.write_text(json.dumps(data) + "\n")
        legs.append(
            {
                "file": target.name,
                "from": a["id"],
                "to": b["id"],
                "source": source,
                "url": url,
                "distance_metres": data["routes"][0]["distance"],
            }
        )
    (cache_dir / "routes.json").write_text(json.dumps({"legs": legs}, indent=2) + "\n")
    return legs
