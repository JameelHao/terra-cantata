"""Construct and animate the complete base world from an empty Blender scene."""

import json
import math

import bpy
import numpy as np
from mathutils import Matrix, Vector

from terra_cantata.atmosphere.seasons import evaluate_season
from terra_cantata.geography.cache import validate_prepared_geometry
from terra_cantata.geography.surface import lod_state, smooth

from .cloud_geometry import linear
from .world_camera import JourneyCamera
from .world_flags import build_flag
from .world_lighting import build_lights, configure_cycles
from .world_routes import build_routes
from .world_terrain import build_terrain
from .world_water import build_water


def value_key(socket, value, frame):
    socket.default_value = value
    socket.keyframe_insert("default_value", frame=frame)


def hidden(obj, value, frame):
    obj.hide_render = value
    obj.hide_viewport = value
    obj.keyframe_insert("hide_render", frame=frame)
    obj.keyframe_insert("hide_viewport", frame=frame)


def flag_overview(
    scene, flag, position, rotation, size, turn, grow, width_px, projection, camera_matrix, center
):
    """Preserve the approved readable pennants as the camera pulls away."""
    up = (position - center).normalized()
    toward = camera_matrix.translation - position
    toward -= up * toward.dot(up)
    toward.normalize()
    wind = (up.cross(toward) + toward * 0.16).normalized()
    target = Matrix((wind, up.cross(wind), up)).transposed().to_quaternion()
    rotation = rotation.slerp(target, turn)
    vertices = flag["rest_vertices"]

    def projected(scale):
        transform = (
            Matrix.Translation(position)
            @ rotation.to_matrix().to_4x4()
            @ Matrix.Diagonal((scale, scale, scale, 1))
        )
        points = (
            np.column_stack((vertices, np.ones(len(vertices))))
            @ np.asarray(projection @ camera_matrix.inverted() @ transform).T
        )
        x = points[:, 0] / points[:, 3]
        return float((x.max() - x.min()) * 0.5 * scene.render.resolution_x)

    desired = size
    for _ in range(3):
        desired = max(0.35, min(18.0, desired * width_px / max(0.01, projected(desired))))
    return rotation, math.exp(math.log(size) * (1 - grow) + math.log(desired) * grow)


def build_world(
    cfg, data_root, *, device=None, prepared_geometry=None, prepared_cache="assets/production-v11"
):
    scene = bpy.context.scene
    for obj in list(scene.objects):
        bpy.data.objects.remove(obj, do_unlink=True)
    scene.animation_data_clear()
    geo = json.loads((data_root / "assets/cinematic/lod-config.json").read_text())
    prepared_dir = data_root / prepared_cache
    prepared = json.loads((prepared_dir / "preparation.json").read_text())
    validate_prepared_geometry(cfg, prepared, prepared_geometry)
    if [s["name"] for s in prepared["stops"]] != [s["name"] for s in cfg["stops"]]:
        raise ValueError("Prepared geography belongs to a different itinerary; rebuild it")
    if prepared["vertical_exaggeration"] != cfg["vertical_exaggeration"]:
        raise ValueError("Prepared focus exaggeration differs from the world preset")
    scene["tc.earth_radius"] = geo["radius"]
    scene["tc.earth_center"] = [0, 0, -geo["radius"]]
    scene["tc.scene_version"] = 1
    fps = cfg["fps"]
    end = cfg["frame_count"]
    scene.frame_start = 1
    scene.frame_end = end
    scene.render.fps = round(fps)
    scene.render.fps_base = round(fps) / fps
    scene.render.resolution_x, scene.render.resolution_y = cfg["resolution"]
    scene.render.resolution_percentage = 100
    chosen = configure_cycles(scene, cfg["render"], device)
    terrain = build_terrain(scene, data_root, geo, prepared, cfg, prepared_dir)
    waters = build_water(scene, data_root, geo, cfg["vertical_exaggeration"])
    sun = build_lights(scene)
    sun["tc.role"] = "key_light"
    director = JourneyCamera(cfg, geo, prepared, prepared_dir)
    bpy.ops.object.camera_add()
    camera = bpy.context.object
    camera.name = "TC / journey camera"
    scene.camera = camera
    camera["tc.role"] = "camera"
    camera.data.sensor_width = 36
    camera.data.clip_start = 0.001
    camera.data.clip_end = 2000
    camera.data.dof.use_dof = False
    flags = []
    seen = set()
    for index, stop in enumerate(cfg["stops"]):
        if stop["id"] in seen:
            continue
        seen.add(stop["id"])
        flag = build_flag(scene, stop["id"])
        flag["index"] = index
        point = Vector(prepared["stops"][index]["fine"])
        east, north, up = director.axes(point)
        wind = (up.cross(east) + east * 0.16).normalized()
        flag["rotation"] = Matrix((wind, up.cross(wind), up)).transposed().to_quaternion()
        flag["rest_vertices"] = np.array(
            [tuple(v.co) for v in flag["cloth"].data.shape_keys.key_blocks[0].data]
        )
        flags.append(flag)
    head = build_routes(scene, cfg, geo, director.routes, terrain["focuses"])
    rows = []
    life = cfg["trail"]["lifetime_seconds"]
    center = director.center
    print("WORLD_ANIMATION_BEGIN", end, flush=True)
    for frame in range(1, end + 1):
        t = (frame - 1) / fps
        region, blend = director.focus(t)
        region = region if blend > 1e-8 else 0
        location, target = director.evaluate(t)
        rotation = (target - location).to_track_quat("-Z", "Y")
        camera.location = location
        camera.rotation_euler = rotation.to_euler()
        camera.keyframe_insert("location", frame=frame)
        camera.keyframe_insert("rotation_euler", frame=frame)
        start_lens, end_lens = cfg["camera"]["lens_mm"]
        camera.data.lens = start_lens + (end_lens - start_lens) * float(
            smooth((t - director.start) / (cfg["stops"][0]["arrival"] - director.start))
        )
        camera.data.keyframe_insert("lens", frame=frame)
        altitude = (location - center).length - geo["radius"]
        active, morph = lod_state(geo["levels"][:6], altitude)
        if region and active != 5:
            raise ValueError("Focus geometry requires its fully detailed parent")
        for i, obj in enumerate(terrain["levels"]):
            hidden(obj, i != active, frame)
            if obj.data.shape_keys:
                key = obj.data.shape_keys.key_blocks["Added terrain detail"]
                key.value = morph if i == active else 1 if i < active else 0
                key.keyframe_insert("value", frame=frame)
        value_key(terrain["active_region"], region, frame)
        for focus in terrain["focuses"]:
            shown = focus["id"] == region
            hidden(focus["object"], not shown, frame)
            focus["key"].value = blend if shown else 0
            focus["key"].keyframe_insert("value", frame=frame)
            value_key(focus["blend"], blend if shown else 0, frame)
        season = evaluate_season(cfg["season_track"], t)
        for mat in terrain["materials"]:
            nodes = mat.node_tree.nodes
            for name, value in [
                ("Shared winter to spring progress", season.atlas_mix),
                ("Shared seasonal snowline metres", season.snowline),
                (
                    "Relief normal strength",
                    float(smooth(math.log(250 / max(altitude, 1)) / math.log(250 / 40))),
                ),
                ("Shared lowland clay", season.clay),
            ]:
                value_key(nodes[name].outputs[0], value, frame)
        sun.data.energy = season.energy
        sun.data.color = season.sunlight
        sun.data.keyframe_insert("energy", frame=frame)
        sun.data.keyframe_insert("color", frame=frame)
        for obj in waters:
            hidden(obj, active < 5, frame)
        visible = []
        for flag in flags:
            i = flag["index"]
            stop = cfg["stops"][i]
            root, cloth = flag["root"], flag["cloth"]
            point = director.stop(i, t)
            up = (point - center).normalized()
            root.location = point + up * 0.0002
            root.keyframe_insert("location", frame=frame)
            reveal = float(smooth((t - stop["arrival"]) / 0.35))
            size = 1 + 3.5 * float(smooth((altitude - 2) / 18))
            orientation = flag["rotation"]
            if t >= cfg["closing_start"]:
                elapsed = t - cfg["closing_start"]
                camera_matrix = Matrix.Translation(location) @ rotation.to_matrix().to_4x4()
                # Baking does not evaluate the scene every frame. Read current
                # camera intrinsics directly instead of a stale evaluated lens.
                sx = 2 * camera.data.lens / camera.data.sensor_width
                sy = sx * scene.render.resolution_x / scene.render.resolution_y
                near, far = camera.data.clip_start, camera.data.clip_end
                projection = Matrix(
                    (
                        (sx, 0, 0, 0),
                        (0, sy, 0, 0),
                        (0, 0, -(far + near) / (far - near), -2 * far * near / (far - near)),
                        (0, 0, -1, 0),
                    )
                )
                orientation, size = flag_overview(
                    scene,
                    flag,
                    root.location,
                    orientation,
                    size,
                    float(smooth(elapsed / cfg["flag"]["orientation_blend_seconds"])),
                    float(smooth(elapsed / cfg["flag"]["scale_blend_seconds"])),
                    cfg["flag"]["overview_width_px"] * scene.render.resolution_x / 2560,
                    projection,
                    camera_matrix,
                    center,
                )
            root.rotation_euler = orientation.to_euler("XYZ", root.rotation_euler)
            root.keyframe_insert("rotation_euler", frame=frame)
            root.scale = (
                (0.82 + 0.18 * reveal) * size,
                (0.82 + 0.18 * reveal) * size,
                reveal * size,
            )
            root.keyframe_insert("scale", frame=frame)
            for obj in flag["children"]:
                hidden(obj, t < stop["arrival"], frame)
            cloth.scale = (0.08 + 0.92 * float(smooth((t - stop["arrival"] - 0.08) / 0.35)), 1, 1)
            cloth.keyframe_insert("scale", frame=frame)
            for k, key in enumerate(flag["waves"]):
                omega = 2 * math.pi * (1 if k < 2 else 2)
                phase = 0.3 + i * 0.57
                cycle = t / 1.25
                key.value = (
                    math.cos(omega * cycle + phase)
                    if k % 2 == 0
                    else -math.sin(omega * cycle + phase)
                )
                key.keyframe_insert("value", frame=frame)
            if t >= stop["arrival"]:
                visible.append(stop["id"])
        head_visible = False
        active_routes = []
        for i, route in enumerate(director.routes):
            showing = route["start"] <= t < route["arrival"] + life
            hidden(route["object"], not showing, frame)
            clock = min(max(t, route["start"]), route["arrival"] + life)
            value_key(route["clock"], clock, frame)
            value_key(route["geometry_clock"], clock, frame)
            for ident, key in route["keys"].items():
                key.value = blend if ident == region else 0
                key.keyframe_insert("value", frame=frame)
            progress = float(smooth((t - route["start"]) / (route["arrival"] - route["start"])))
            distance = float(
                np.interp(progress, np.linspace(0, 1, len(route["arc"])), route["arc"])
            )
            value_key(route["distance_clock"], distance, frame)
            value_key(route["distance_geometry_clock"], distance, frame)
            if showing:
                active_routes.append(i)
            if route["start"] <= t < route["arrival"] + 0.1:
                head.location = director.route(i, progress, t)
                scale = max(1, (location - head.location).length / 1.85)
                head.scale = (scale,) * 3
                head_visible = True
        hidden(head, not head_visible, frame)
        head.keyframe_insert("location", frame=frame)
        head.keyframe_insert("scale", frame=frame)
        rows.append(
            {
                "frame": frame,
                "time": t,
                "lod": active,
                "focus_region": region,
                "focus_blend": blend,
                "visited": visible,
                "routes": active_routes,
                "season_mix": season.atlas_mix,
                "snowline": season.snowline,
            }
        )
        if frame % 120 == 0:
            print("WORLD_ANIMATION", frame, end, flush=True)
    owners = [scene, *scene.objects]
    for obj in scene.objects:
        if obj.data:
            owners.append(obj.data)
        if obj.type == "MESH" and obj.data.shape_keys:
            owners.append(obj.data.shape_keys)
        for modifier in obj.modifiers:
            if modifier.type == "NODES":
                owners.append(modifier.node_group)
    owners.extend(m.node_tree for m in bpy.data.materials if m.node_tree)
    for owner in owners:
        linear(owner)
    scene.frame_set(1)
    bpy.context.view_layer.update()
    return {
        "scene": scene,
        "director": director,
        "terrain": terrain,
        "flags": flags,
        "head": head,
        "timeline": rows,
        "device": chosen,
    }
