"""Cycles world-space weather. No photographs, titles or calendar dependencies.

The transparent pass uses a sampled terrain holdout for true depth occlusion.
Terrain beauty/lighting remains in its approved cached Cycles pass; the holdout
is not a second shaded terrain, and cannot darken the cached ground twice.
"""

import math
import random

import bpy
from mathutils import Vector

from terra_cantata.weather.cloud_layout import MAX_CLOUDS
from terra_cantata.weather.composition import RendererBindings

from .cloud_geometry import cloud_material, point_at_screen, tangent_basis

WORLD_CAPABILITIES = ("world.volumes", "world.depth", "world.particles", "world.lighting")


class WorldWeatherRenderer:
    def __init__(self, scene, registry, anchors, *, resolution=(1280, 720), samples=16):
        self.scene = scene
        self.original_geometry = [o for o in scene.objects if o.type in ("MESH", "CURVE", "FONT")]
        self.anchors = {}
        self.cloud_views = {}
        # Sample the original terrain BEFORE hiding it. Subsequent weather
        # renders use these local depth surfaces, not millions of triangles.
        for name, definition in anchors.items():
            scene.frame_set(definition["reference_frame"])
            bpy.context.view_layer.update()
            self.cloud_views[name] = (
                scene.camera.matrix_world.copy(),
                tuple(v.copy() for v in scene.camera.data.view_frame(scene=scene)),
            )
            flag = next(
                (
                    o
                    for o in scene.objects
                    if o.get("tc.role") == "flag"
                    and o.get("tc.place_id") == definition.get("place_id")
                ),
                None,
            )
            if flag is None:
                flag = bpy.data.objects["V11 arrived flag / " + definition["flag"]]
            origin = flag.matrix_world.translation.copy()
            wind = flag.matrix_world.to_quaternion() @ Vector((1, 0, 0))
            right, forward, up, basis = tangent_basis(scene, origin, wind)
            dg = bpy.context.evaluated_depsgraph_get()
            vertices = []
            faces = []
            n = 64
            for y in range(n + 1):
                for x in range(n + 1):
                    top = (
                        origin
                        + right * (x / n - 0.5) * 3.5
                        + forward * (y / n - 0.5) * 3.5
                        + up * 3
                    )
                    hit, loc, *_ = scene.ray_cast(dg, top, -up, distance=6)
                    vertices.append(tuple(loc if hit else top - up * 3))
            for y in range(n):
                for x in range(n):
                    a = y * (n + 1) + x
                    faces.append((a, a + 1, a + n + 2, a + n + 1))
            mesh = bpy.data.meshes.new("Weather depth / " + name)
            mesh.from_pydata(vertices, [], faces)
            proxy = bpy.data.objects.new("Weather depth / " + name, mesh)
            scene.collection.objects.link(proxy)
            proxy.is_holdout = True
            proxy.hide_render = True
            proxy.hide_viewport = True
            points = [
                point_at_screen(scene, x, y, h)
                for x, y, h in (
                    (0.35, 0.27, 0.25),
                    (0.55, 0.16, 0.30),
                    (0.20, 0.46, 0.20),
                    (0.45, 0.60, 0.20),
                )
            ]
            self.anchors[name] = (origin, right, forward, up, basis, points, proxy)
        # Original LOD visibility is animated and Blender evaluates it again
        # during render. Removing geometry from this in-memory pass scene is
        # essential: hide_render alone would be overwritten by its F-curves.
        for obj in self.original_geometry:
            bpy.data.objects.remove(obj, do_unlink=True)
        self.original_geometry = []
        self.sun = next((o for o in scene.objects if o.get("tc.role") == "key_light"), None)
        if self.sun is None:
            self.sun = bpy.data.objects["V9 / broad seasonal key sun"]
        self.original_sun = (self.sun.data.energy, self.sun.data.angle)
        self.sun.data.animation_data_clear()
        self.owned = {}
        self.cloud_motion = None
        self.cloud_layout = None
        self.live = set()
        self.anchor = None
        self.current = []
        self.bindings = RendererBindings(WORLD_CAPABILITIES)
        for effect, handler in [
            ("world.cloud_volume", self.clouds),
            ("world.sunlight", self.sunlight),
            ("world.rain", self.precipitation),
            ("world.snow", self.precipitation),
        ]:
            self.bindings.bind(registry.get(effect), handler)
        scene.render.engine = "CYCLES"
        scene.render.film_transparent = True
        scene.use_nodes = False
        scene.render.resolution_x, scene.render.resolution_y = resolution
        scene.render.resolution_percentage = 100
        scene.render.image_settings.file_format = "PNG"
        scene.render.image_settings.color_mode = "RGBA"
        scene.render.image_settings.color_depth = "8"
        scene.render.image_settings.compression = 30
        scene.render.dither_intensity = 0
        scene.cycles.samples = samples
        scene.cycles.use_adaptive_sampling = True
        scene.cycles.adaptive_threshold = 0.035
        scene.cycles.use_denoising = True
        scene.cycles.denoising_use_gpu = True
        scene.cycles.volume_bounces = 2
        scene.cycles.volume_step_rate = 1
        scene.render.use_persistent_data = True
        prefs = bpy.context.preferences.addons["cycles"].preferences
        prefs.compute_device_type = "METAL"
        prefs.get_devices()
        devices = [d for d in prefs.devices if d.type == "METAL"]
        if not devices:
            raise RuntimeError(
                "Cycles Metal device unavailable; choose another renderer explicitly"
            )
        for d in prefs.devices:
            d.use = d.type == "METAL"
        scene.cycles.device = "GPU"

    def begin(self, anchor, source_frame):
        self.scene.frame_set(source_frame)
        for obj in self.original_geometry:
            obj.hide_render = True
        for record in self.anchors.values():
            record[-1].hide_render = True
            record[-1].hide_viewport = True
        self.anchor = self.anchors[anchor]
        self.anchor[-1].hide_render = False
        self.anchor[-1].hide_viewport = False
        self.cloud_view = self.cloud_views[anchor]
        self.live = set()
        self.current = []
        self.sun.data.energy, self.sun.data.angle = self.original_sun
        for record in self.owned.values():
            for obj in record["objects"]:
                obj.hide_render = True
        bpy.context.view_layer.update()

    def apply(self, frame, *, cloud_motion=None, cloud_layout=None):
        from dataclasses import replace

        self.cloud_motion = cloud_motion
        self.cloud_layout = cloud_layout
        self.bindings.dispatch(
            replace(frame, effects=tuple(e for e in frame.effects if e.space == "world_3d"))
        )
        # Objects absent from this frame remain hidden. This reconciles instances
        # removed when plans/plugins change, including arbitrary reverse seeks.
        bpy.context.view_layer.update()
        return self.current

    def clouds(self, sample):
        key = sample.instance_id
        self.live.add(key)
        if key not in self.owned:
            objects = []
            controls = []
            for i in range(MAX_CLOUDS):
                bpy.ops.mesh.primitive_cube_add(size=1)
                obj = bpy.context.object
                obj.name = f"Composer / {key} / cumulus {i}"
                mat, strength, noise = cloud_material(
                    obj.name, 100, (sample.seed % 10000) * 0.001 + i * 0.47
                )
                obj.data.materials.append(mat)
                obj.hide_render = True
                objects.append(obj)
                controls.append((strength, noise))
            self.owned[key] = {"objects": objects, "controls": controls}
        origin, right, forward, up, basis, points, _ = self.anchor
        p = dict(sample.parameters)
        coverage = p["coverage"]
        height = p["height"]
        t = sample.time_seconds
        sizes = (
            (0.155, 0.105, 0.080),
            (0.115, 0.080, 0.057),
            (0.14, 0.095, 0.052),
            (0.145, 0.085, 0.048),
        )
        layout = self.cloud_layout
        count = len(layout) if layout else len(points)
        motion = self.cloud_motion.world(t) if self.cloud_motion is not None else None
        for i, (obj, (strength, noise)) in enumerate(
            zip(self.owned[key]["objects"], self.owned[key]["controls"])
        ):
            if i >= count or (motion is not None and i >= len(motion)):
                obj.hide_render = True
                continue
            if layout:
                # The stop's layout already chose how many clouds coverage needs.
                slot = layout[i]
                weight = 1
                base = point_at_screen(
                    self.scene,
                    slot.x,
                    slot.y,
                    slot.altitude,
                    camera_matrix=self.cloud_view[0],
                    view_frame=self.cloud_view[1],
                )
                size = tuple(v * slot.size for v in sizes[i % 4])
            else:
                weight = 1 if i < 2 else max(0, min(1, (coverage - 0.28 - i * 0.06) / 0.40))
                base = points[i]
                size = sizes[i]
            amount = sample.strength * weight
            obj.hide_render = amount <= 0.0001
            obj.rotation_euler = basis.to_euler()
            obj.scale = tuple(v * (0.90 + coverage * 0.32) for v in size)
            obj.location = (
                base
                + right * (0.024 * math.sin(t * 0.18 + i * 0.9))
                + up * ((height - 0.6) * 0.075)
            )
            strength.default_value = amount
            noise.default_value = (sample.seed % 10000) * 0.001 + i * 0.47 + t * 0.028
            if motion is not None:
                pose = motion[i]
                # The motion controller supplies a compositional path; these
                # are actual world-space coordinates, never screen billboards.
                if not pose.active or pose.x < -0.12 or pose.x > 1.18:
                    obj.hide_render = True
                    continue
                obj.hide_render = amount <= 0.0001
                # Freeze the arrival projection, so later camera motion sees
                # parallax instead of clouds being locked to screen pixels.
                obj.location = point_at_screen(
                    self.scene,
                    pose.x,
                    pose.y,
                    pose.altitude,
                    camera_matrix=self.cloud_view[0],
                    view_frame=self.cloud_view[1],
                )
                obj.scale = tuple(v * pose.scale * 1.35 for v in obj.scale)
                noise.default_value = pose.evolution
            if amount > 0:
                self.current.append(
                    {
                        "instance": key,
                        "object": obj.name,
                        "kind": "volume",
                        "strength": amount,
                        "location": list(obj.location),
                        "scale": list(obj.scale),
                        "evolution": noise.default_value,
                    }
                )

    def sunlight(self, sample):
        p = dict(sample.parameters)
        # This light shades the weather volume/particles. Ground lighting comes
        # from the existing Cycles beauty pass, not from an approximate catcher.
        self.sun.data.energy = self.original_sun[0] * (0.55 + 0.45 * sample.strength)
        self.sun.data.angle = self.original_sun[1] * (1 + p["softness"] * 2)

    def precipitation(self, sample):
        key = sample.instance_id
        rain = sample.role == "rain_volume"
        self.live.add(key)
        if key not in self.owned:
            rng = random.Random(sample.seed)
            count = 560 if rain else 360
            particles = [
                (
                    rng.uniform(-0.78, 0.78),
                    rng.uniform(-0.6, 0.60),
                    rng.random(),
                    rng.uniform(0.7, 1.3),
                    rng.uniform(0.00065, 0.0012),
                )
                for _ in range(count)
            ]
            faces = [(i * 4, i * 4 + 1, i * 4 + 2, i * 4 + 3) for i in range(count)]
            mesh = bpy.data.meshes.new("Weather particles / " + key)
            mesh.from_pydata([(0, 0, 0)] * (count * 4), [], faces)
            obj = bpy.data.objects.new("Composer / " + key, mesh)
            self.scene.collection.objects.link(obj)
            obj.visible_shadow = False
            mat = bpy.data.materials.new("Weather crystals / " + key)
            mat.use_nodes = True
            bsdf = mat.node_tree.nodes["Principled BSDF"]
            bsdf.inputs["Base Color"].default_value = (0.84, 0.92, 1, 1)
            bsdf.inputs["Roughness"].default_value = 0.75
            bsdf.inputs["Emission Color"].default_value = (0.82, 0.91, 1, 1)
            bsdf.inputs["Emission Strength"].default_value = 0.7 if rain else 0.45
            mesh.materials.append(mat)
            self.owned[key] = {"objects": [obj], "particles": particles}
        record = self.owned[key]
        obj = record["objects"][0]
        obj.hide_render = sample.strength <= 0.0001
        if obj.hide_render:
            return
        origin, right, forward, up, basis, _, _ = self.anchor
        t = sample.time_seconds
        speed = dict(sample.parameters)["speed"]
        vertices = []
        for x, y, phase, rate, radius in record["particles"]:
            fall = (0.35 + speed * 0.8) if rain else (0.045 + speed * 0.18)
            h = (phase - t * rate * fall) % 1
            center = (
                origin
                + right * (x + 0.024 * math.sin(t * 0.6 + phase * 10))
                + forward * y
                + up * (0.02 + h * 0.7)
            )
            taper = min(1, h * 12, (1 - h) * 12) * math.sqrt(sample.strength)
            r = radius * taper
            across = right * r
            along = up * (r * (14 if rain else 1.4)) + right * r * (2 if rain else 0)
            vertices.extend(
                (
                    tuple(center - across - along),
                    tuple(center + across - along),
                    tuple(center + across + along),
                    tuple(center - across + along),
                )
            )
        obj.data.vertices.foreach_set("co", [v for point in vertices for v in point])
        obj.data.update()
        self.current.append(
            {
                "instance": key,
                "object": obj.name,
                "kind": "mesh_particles",
                "count": len(record["particles"]),
                "strength": sample.strength,
            }
        )

    def dispose(self):
        for record in self.owned.values():
            for obj in record["objects"]:
                mesh = obj.data
                bpy.data.objects.remove(obj, do_unlink=True)
                if mesh.users == 0:
                    bpy.data.meshes.remove(mesh)
        self.owned.clear()
