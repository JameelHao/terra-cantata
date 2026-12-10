"""Text content for the approved wheel layout; no fonts or Blender dependencies."""

from dataclasses import dataclass

COUNTRIES = {
    "IT": "ITALY",
    "AT": "AUSTRIA",
    "DE": "GERMANY",
    "FR": "FRANCE",
    "CH": "SWITZERLAND",
    "SI": "SLOVENIA",
    "LI": "LIECHTENSTEIN",
    "MC": "MONACO",
    "HR": "CROATIA",
    "CZ": "CZECHIA",
    "HU": "HUNGARY",
    "SK": "SLOVAKIA",
    "BA": "BOSNIA AND HERZEGOVINA",
    "SM": "SAN MARINO",
    "VA": "VATICAN CITY",
}


@dataclass(frozen=True)
class PlaceCaption:
    title: str
    subtitle: str
    metadata: str


def caption_for_stop(stop):
    return PlaceCaption(
        stop.name,
        COUNTRIES.get(stop.country, stop.country),
        stop.season.upper(),
    )
