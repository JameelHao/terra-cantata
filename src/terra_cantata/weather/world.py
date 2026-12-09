"""Prevent a cloudless world cache from replacing native terrain weather."""


def validate_world_clouds(manifest, audit, place_name, expected_objects=None):
    """Bind rendered world pixels to the audited scene containing local clouds.

    This is a provenance check; actual visibility still needs composite review.
    Camera-space cloud passes do not satisfy this world-space requirement.
    """
    if manifest.get("status") != "complete" or manifest.get("engine") != "CYCLES":
        raise ValueError("Native terrain weather needs a completed Cycles world render")
    if audit.get("status") != "base_scene_ready" or not audit.get(
        "original_camera_geometry_flags_unchanged"
    ):
        raise ValueError(
            "Native terrain weather needs an audited scene preserving the original route"
        )
    if not audit.get("blend_sha256") or manifest.get("blend_sha256") != audit["blend_sha256"]:
        raise ValueError("World cache does not match the scene with native terrain clouds")
    clouds = [c for c in audit.get("clouds", []) if c.get("stop") == place_name]
    if not clouds or any(
        c.get("density", 0) <= 0
        or len(c.get("scale", [])) != 3
        or min(c["scale"]) <= 0
        or not c.get("object")
        for c in clouds
    ):
        raise ValueError(f"No valid native terrain clouds for {place_name}")
    objects = sorted(c["object"] for c in clouds)
    if len(objects) != len(set(objects)):
        raise ValueError("Duplicate native terrain cloud objects")
    if expected_objects is not None and objects != sorted(expected_objects):
        raise ValueError("Native terrain cloud objects changed after review preparation")
    return objects
