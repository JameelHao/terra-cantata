"""Geometry cache identity excludes editorial timing, seasons and lighting."""


def geometry_input(plan):
    return {
        "vertical_exaggeration": plan["vertical_exaggeration"],
        "stops": [{k: s[k] for k in ("id", "name", "lon", "lat")} for s in plan["stops"]],
        "focus_regions": [
            {k: r[k] for k in ("id", "name", "bounds", "place_ids", "stops")}
            for r in plan["focus_regions"]
        ],
    }


def validate_prepared_geometry(plan, prepared, reference=None):
    """An imported historical cache must have an independently pinned identity."""
    recorded = prepared.get("scene_geometry_input") or reference
    if recorded is None or geometry_input(recorded) != geometry_input(plan):
        raise ValueError(
            "Prepared geometry does not match coordinates, stop order or focus regions; rebuild geography"
        )


def validate_route_sources(plan, sources):
    """Do not silently attach old road geometry to new itinerary endpoints."""
    pairs = list(zip(plan["stops"][:-1], plan["stops"][1:]))
    if len(pairs) != len(sources):
        raise ValueError("Route source count differs from itinerary; provide matching road sources")
    for (a, b), source in zip(pairs, sources):
        query = source["url"].split("/driving/", 1)[1].split("?", 1)[0]
        endpoints = [[float(v) for v in part.split(",")] for part in query.split(";")]
        expected = [[a["lon"], a["lat"]], [b["lon"], b["lat"]]]
        if endpoints != expected:
            raise ValueError(
                "Road source endpoints differ from itinerary; provide matching road sources"
            )
