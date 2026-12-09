"""Bake a quarter-wheel and English captions into a Blender graphic scene."""

import math
from pathlib import Path

import bpy
from mathutils import Vector

from terra_cantata.presentation.captions.place import caption_for_stop
from terra_cantata.presentation.timeline.quarter_wheel import smooth


class WheelOverlay:
    PREFIX = "TC / quarter-wheel / "

    def __init__(self, scene, plan, theme, font_bindings):
        self.scene, self.plan, self.theme = scene, plan, theme
        self.width, self.height = scene.render.resolution_x, scene.render.resolution_y
        self.scale = min(
            self.width / theme["reference_canvas"][0], self.height / theme["reference_canvas"][1]
        )
        self.origin = theme["origin"]
        self.fonts = {}
        for role in ("serif", "sans"):
            path = Path(font_bindings[role]).expanduser()
            if not path.is_file():
                raise FileNotFoundError(f"Missing {role} font: {path}")
            self.fonts[role] = bpy.data.fonts.load(str(path), check_existing=True)
        self.collection = bpy.data.collections.new("TC quarter-wheel")
        scene.collection.children.link(self.collection)
        self.visibility = {}
        self.font_objects = []
        self.caption_groups = []
        self.row_roots = []
        self.count_groups = []

    def point(self, x, y, z=80):
        return Vector(
            (
                (self.origin[0] + x) * self.scale - self.width / 2,
                self.height / 2 - (self.origin[1] + y) * self.scale,
                z,
            )
        )

    def color(self, key):
        value = self.theme["colors"][key].lstrip("#")
        srgb = [int(value[i : i + 2], 16) / 255 for i in (0, 2, 4)]
        return tuple(c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in srgb) + (
            1,
        )

    def material(self, name, color, opacity=1.0, soft=False):
        mat = bpy.data.materials.new(self.PREFIX + name)
        mat.use_nodes = True
        # Coverage transparency preserves every glyph during caption fades.
        mat.surface_render_method = "BLENDED" if soft else "DITHERED"
        mat.use_transparency_overlap = not soft
        nodes, links = mat.node_tree.nodes, mat.node_tree.links
        nodes.clear()
        visibility = nodes.new("ShaderNodeValue")
        visibility.name = "Visibility"
        visibility.outputs[0].default_value = opacity
        alpha = visibility.outputs[0]
        if soft:
            uv = nodes.new("ShaderNodeTexCoord")
            separate = nodes.new("ShaderNodeSeparateXYZ")
            links.new(uv.outputs["UV"], separate.inputs[0])
            softness = self.theme["scrim"]["soft_border"]
            for axis in ("X", "Y"):
                ramp = nodes.new("ShaderNodeValToRGB")
                ramp.color_ramp.interpolation = "EASE"
                ramp.color_ramp.elements.remove(ramp.color_ramp.elements[1])
                first = ramp.color_ramp.elements[0]
                first.position, first.color = 0, (0, 0, 0, 1)
                for position, value in ((softness, 1), (1 - softness, 1), (1, 0)):
                    element = ramp.color_ramp.elements.new(position)
                    element.color = (value, value, value, 1)
                links.new(separate.outputs[axis], ramp.inputs[0])
                multiply = nodes.new("ShaderNodeMath")
                multiply.operation = "MULTIPLY"
                links.new(alpha, multiply.inputs[0])
                links.new(ramp.outputs[0], multiply.inputs[1])
                alpha = multiply.outputs[0]
        emission = nodes.new("ShaderNodeEmission")
        emission.inputs[0].default_value = self.color(color)
        transparent = nodes.new("ShaderNodeBsdfTransparent")
        mix = nodes.new("ShaderNodeMixShader")
        links.new(alpha, mix.inputs[0])
        links.new(transparent.outputs[0], mix.inputs[1])
        links.new(emission.outputs[0], mix.inputs[2])
        output = nodes.new("ShaderNodeOutputMaterial")
        links.new(mix.outputs[0], output.inputs[0])
        self.visibility[name] = (visibility.outputs[0], opacity)
        return mat

    def rectangle(self, name, x, y, width, height, material, z=80):
        mesh = bpy.data.meshes.new(self.PREFIX + name)
        mesh.from_pydata(
            [
                self.point(x, y + height, z),
                self.point(x + width, y + height, z),
                self.point(x + width, y, z),
                self.point(x, y, z),
            ],
            [],
            [(0, 1, 2, 3)],
        )
        mesh.uv_layers.new()
        for item, uv in zip(mesh.uv_layers.active.data, ((0, 0), (1, 0), (1, 1), (0, 1))):
            item.uv = uv
        obj = bpy.data.objects.new(self.PREFIX + name, mesh)
        self.collection.objects.link(obj)
        mesh.materials.append(material)
        return obj

    def text(self, name, body, x, y, size, material, font="sans", align="LEFT", max_width=None):
        data = bpy.data.curves.new(self.PREFIX + name, "FONT")
        data.body, data.font = body, self.fonts[font]
        data.size, data.align_x = size * self.scale, align
        obj = bpy.data.objects.new(self.PREFIX + name, data)
        self.collection.objects.link(obj)
        obj.location = self.point(x, y + size * 0.76, 90)
        data.materials.append(material)
        bpy.context.view_layer.update()
        if max_width and obj.dimensions.x > max_width * self.scale:
            factor = max_width * self.scale / obj.dimensions.x
            obj.scale = (factor, factor, factor)
        obj.location.y = (
            self.point(x, y).y - max(corner[1] for corner in obj.bound_box) * obj.scale.y
        )
        self.font_objects.append(obj)
        return obj

    def build(self):
        width, height = self.theme["size"]
        self.rectangle(
            "scrim",
            -30,
            -22,
            width + 60,
            height + 44,
            self.material("scrim", "paper", self.theme["scrim"]["opacity"], soft=True),
            75,
        )
        self.text("brand", self.plan.title, 28, 22, 24, self.material("brand", "ink"))
        wheel = self.theme["wheel"]
        cx, cy = wheel["center"]
        rule = self.material("rule", "line", 0.65)
        for y in (cy - 43, cy + 43):
            self.rectangle("datum", cx - 120, y, 240, 1, rule, 85)
        self.rectangle("pointer", cx - 121, cy - 3, 5, 6, self.material("pointer", "accent"), 92)
        for index, period in enumerate(self.plan.periods):
            root = bpy.data.objects.new(self.PREFIX + f"period-root-{index}", None)
            self.collection.objects.link(root)
            root.location = self.point(cx, cy, 90)
            material = self.material(f"period-{index}", "ink")
            pieces = period.split(" ", 1)
            if len(pieces) == 2 and pieces[1].startswith("Q"):
                objects = [
                    self.text(
                        f"year-{index}",
                        pieces[0],
                        cx - 94,
                        cy - 30,
                        wheel["year_size"],
                        material,
                        "serif",
                    ),
                    self.text(
                        f"quarter-{index}",
                        pieces[1],
                        cx + 108,
                        cy - 24,
                        wheel["quarter_size"],
                        material,
                        "serif",
                        "RIGHT",
                    ),
                ]
            else:
                objects = [
                    self.text(
                        f"period-{index}", period, cx, cy - 24, 37, material, "sans", "CENTER", 206
                    )
                ]
            for obj in objects:
                obj.parent = root
                obj.location -= root.location
            self.row_roots.append(root)
        caption = self.theme["caption"]
        x, y = caption["origin"]
        for index, stop in enumerate(self.plan.stops):
            content = caption_for_stop(stop)
            group = []
            for role, body, yy, size, font, color in (
                ("meta", content.metadata, y, caption["metadata_size"], "sans", "muted"),
                ("title", content.title, y + 39, caption["title_size"], "serif", "ink"),
                ("subtitle", content.subtitle, y + 111, caption["subtitle_size"], "serif", "muted"),
            ):
                mat_name = f"caption-{index}-{role}"
                material = self.material(mat_name, color)
                group.append(mat_name)
                self.text(
                    mat_name, body, x, yy, size, material, font, max_width=caption["max_width"]
                )
            self.caption_groups.append(group)
        for count in range(len(self.plan.stops) + 1):
            key = f"count-{count}"
            material = self.material(key, "muted")
            self.text(
                key, f"{count:02d} / {len(self.plan.stops):02d}  STOPS", x, y + 164, 17, material
            )
            self.count_groups.append(key)
        total = len(self.plan.stops)
        self.text(
            "outro-title",
            self.plan.title,
            x,
            y + 39,
            44,
            self.material("outro-title", "ink"),
            "serif",
            max_width=caption["max_width"],
        )
        self.text(
            "outro-subtitle",
            f"{total} places, one journey",
            x,
            y + 109,
            28,
            self.material("outro-subtitle", "muted"),
            "serif",
            max_width=caption["max_width"],
        )
        self.static = ("brand", "rule", "pointer")
        return self

    def opacity(self, name, value, frame):
        socket, original = self.visibility[name]
        socket.default_value = original * value
        socket.keyframe_insert("default_value", frame=frame)

    def bake(self):
        wheel = self.theme["wheel"]
        cx, cy = wheel["center"]
        spacing, curvature = wheel["row_spacing"], wheel["curvature_degrees"]
        for frame in range(1, self.plan.frame_count + 1):
            state = self.plan.evaluate_frame(frame - 1)
            self.opacity("scrim", state.hud_opacity, frame)
            for name in self.static:
                self.opacity(name, state.hud_opacity, frame)
            for index, root in enumerate(self.row_roots):
                delta = index - state.position
                amount = min(1.5, abs(delta))
                fade = (1 - smooth((amount - 1) / 0.5)) if abs(delta) < 1.5 else 0
                alpha = fade * (1 - (1 - wheel["neighbor_opacity"]) * min(1, amount))
                self.opacity(f"period-{index}", alpha * state.hud_opacity, frame)
                root.location = self.point(cx, cy + delta * spacing, 90)
                root.rotation_euler[0] = math.radians(-max(-1.5, min(1.5, delta)) * curvature)
                scale = 1 - 0.14 * amount
                root.scale = (scale, scale, scale)
                for prop in ("location", "rotation_euler", "scale"):
                    root.keyframe_insert(prop, frame=frame)
            for index, group in enumerate(self.caption_groups):
                for name in group:
                    self.opacity(
                        name, state.caption_opacity if index == state.current_stop else 0, frame
                    )
            for count, key in enumerate(self.count_groups):
                self.opacity(key, state.hud_opacity if count == state.visited_count else 0, frame)
            outro_alpha = smooth(
                (
                    (frame - 1) / float(self.plan.fps)
                    - float(self.plan.closing_start + self.plan.caption_exit)
                )
                / float(self.plan.caption_reveal)
            )
            for name in ("outro-title", "outro-subtitle"):
                self.opacity(name, outro_alpha, frame)
        # Each frame is explicitly sampled. Linear interpolation also makes
        # subframe evaluation bounded, rather than introducing Bezier overshoot.
        datablocks = [
            *self.collection.objects,
            *(m.node_tree for m in bpy.data.materials if m.name.startswith(self.PREFIX)),
        ]
        for block in datablocks:
            animation = block.animation_data
            if not animation or not animation.action:
                continue
            action = animation.action
            for layer in action.layers:
                for strip in layer.strips:
                    for slot in action.slots:
                        bag = strip.channelbag(slot)
                        if bag:
                            for curve in bag.fcurves:
                                for point in curve.keyframe_points:
                                    point.interpolation = "LINEAR"
        return self
