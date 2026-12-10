"""Offline locality lookup: GeoNames populated places inside the terrain coverage."""

import gzip
import math
import unicodedata
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
DEFAULT = ROOT / "data/alps/gazetteer/localities-alps.tsv.gz"
EARTH_KM = 6371.0088


@dataclass(frozen=True)
class Locality:
    geonameid: int
    name: str
    country: str
    latitude: float
    longitude: float
    population: int
    timezone: str
    names: frozenset


def normalize(name):
    text = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode()
    text = text.casefold().replace("-", " ").replace("'", " ")
    return " ".join(text.split())


def distance_km(lon1, lat1, lon2, lat2):
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lon2 - lon1)
    h = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * EARTH_KM * math.asin(math.sqrt(h))


class Gazetteer:
    def __init__(self, path=DEFAULT):
        self.path = Path(path)
        self.localities = []
        with gzip.open(self.path, "rt", encoding="utf-8") as stream:
            lines = stream.read().splitlines()
        header = lines[0].split("\t")
        for line in lines[1:]:
            row = dict(zip(header, line.split("\t")))
            names = {row["name"], row["asciiname"], *filter(None, row["alternatenames"].split(","))}
            self.localities.append(
                Locality(
                    int(row["geonameid"]),
                    row["name"],
                    row["country"],
                    float(row["latitude"]),
                    float(row["longitude"]),
                    int(row["population"] or 0),
                    row["timezone"],
                    frozenset(normalize(n) for n in names),
                )
            )

    def nearby(self, lon, lat, radius_km):
        """Localities within ``radius_km``, nearest first."""
        pad = radius_km / 111.0
        found = []
        for loc in self.localities:
            if abs(loc.latitude - lat) > pad or abs(loc.longitude - lon) > pad * 2:
                continue
            d = distance_km(lon, lat, loc.longitude, loc.latitude)
            if d <= radius_km:
                found.append((d, -loc.population, loc.geonameid, loc))
        return [(d, loc) for d, _, _, loc in sorted(found)]

    def nearest(self, lon, lat, radius_km):
        """The locality a point belongs to.

        Distance is weighed by size, so a viewpoint above a village belongs to the
        village rather than to an unpopulated hamlet a few hundred metres closer.
        """
        found = self.nearby(lon, lat, radius_km)
        if not found:
            return None
        return min(
            found,
            key=lambda item: (
                item[0] / (1 + math.log10(1 + item[1].population)),
                item[1].geonameid,
            ),
        )[1]

    def match(self, name, lon, lat, radius_km=25):
        """The locality called ``name`` within ``radius_km`` of a candidate's coordinates."""
        key = normalize(name)
        for _, loc in self.nearby(lon, lat, radius_km):
            if key in loc.names:
                return loc
        return None


@lru_cache(maxsize=2)
def load(path=DEFAULT):
    return Gazetteer(path)
