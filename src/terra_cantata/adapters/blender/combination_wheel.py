"""Independent number drums in a compact, camera-facing travel instrument.

Each glyph follows a cylindrical arc through a fixed aperture. The year and
quarter share no animated parent, so a quarter change cannot move the year.
"""

import math
from pathlib import Path

import bpy
from mathutils import Vector

from terra_cantata.presentation.captions.place import caption_for_stop
from terra_cantata.presentation.timeline.quarter_wheel import smooth

from .quarter_wheel import WheelOverlay


class CombinationWheelOverlay(WheelOverlay):
    def __init__(self, scene, plan, theme, font_bindings):
        super().__init__(scene, plan, theme, font_bindings)
        self.fonts["digits"] = self.fonts["sans"]
        if "digits" in font_bindings:
            path = Path(font_bindings["digits"]).expanduser()
            if not path.is_file():
                raise FileNotFoundError(f"Missing digits font: {path}")
            self.fonts["digits"] = bpy.data.fonts.load(str(path), check_existing=True)
        self.drums = []
        self.numeric_static = []
        self.last_pose = {}
        self.panel_shapes = []
        self.caption_masks = []

    def material(self, name, color, opacity=1.0, soft=False):
        material = super().material(name, color, opacity, soft)
        # Smooth alpha is essential for the cropped neighboring digits. Dither
        # coverage makes their faces sparkle against the dark readout window.
        material.surface_render_method = "BLENDED"
        material.use_transparency_overlap = True
        return material

    def opacity(self, name, value, frame):
        super().opacity(name, value, frame)
        # Exclude inactive text alternatives from the transparency/depth pass.
        obj = self.collection.objects.get(self.PREFIX + name)
        if obj is not None:
            obj.hide_render = value <= 0
            obj.keyframe_insert("hide_render", frame=frame)

    def rounded(self, name, x, y, width, height, radius, material, z=80):
        vertices = []
        for cx, cy, begin in (
            (x + width - radius, y + radius, -90),
            (x + width - radius, y + height - radius, 0),
            (x + radius, y + height - radius, 90),
            (x + radius, y + radius, 180),
        ):
            for step in range(9):
                angle = math.radians(begin + step * 90 / 8)
                vertices.append((cx + radius * math.cos(angle), cy + radius * math.sin(angle)))
        mesh = bpy.data.meshes.new(self.PREFIX + name)
        mesh.from_pydata(
            [self.point(px, py, z) for px, py in vertices],
            [],
            [tuple(reversed(range(len(vertices))))],
        )
        mesh.uv_layers.new()
        for loop in mesh.loops:
            px, py = vertices[loop.vertex_index]
            mesh.uv_layers.active.data[loop.index].uv = ((px - x) / width, 1 - (py - y) / height)
        obj = bpy.data.objects.new(self.PREFIX + name, mesh)
        self.collection.objects.link(obj)
        mesh.materials.append(material)
        return obj

    def collapsible(self, obj):
        obj.shape_key_add(name="Basis")
        compact = obj.shape_key_add(name="Compact")
        shift = (self.theme["size"][1] - self.theme["panel"]["compact_height"]) * self.scale
        for vertex in compact.data[9:27]:
            vertex.co.y += shift
        self.panel_shapes.append(compact)

    def caption_material(self, name, color):
        material = self.material(name, color)
        nodes, links = material.node_tree.nodes, material.node_tree.links
        geometry = nodes.new("ShaderNodeNewGeometry")
        separate = nodes.new("ShaderNodeSeparateXYZ")
        links.new(geometry.outputs["Position"], separate.inputs[0])
        bottom = nodes.new("ShaderNodeValue")
        bottom.name = "PanelBottom"
        subtract = nodes.new("ShaderNodeMath")
        subtract.operation = "SUBTRACT"
        links.new(separate.outputs["Y"], subtract.inputs[0])
        links.new(bottom.outputs[0], subtract.inputs[1])
        edge = nodes.new("ShaderNodeMapRange")
        edge.clamp = True
        edge.inputs["From Max"].default_value = 6 * self.scale
        links.new(subtract.outputs[0], edge.inputs["Value"])
        multiply = nodes.new("ShaderNodeMath")
        multiply.operation = "MULTIPLY"
        links.new(nodes["Visibility"].outputs[0], multiply.inputs[0])
        links.new(edge.outputs[0], multiply.inputs[1])
        mix = next(node for node in nodes if node.type == "MIX_SHADER")
        links.new(multiply.outputs[0], mix.inputs[0])
        self.caption_masks.append(bottom.outputs[0])
        return material

    def flat_material(self, name, color, opacity=1):
        material = self.material(name, color, opacity)
        material.surface_render_method = "BLENDED"
        material.use_transparency_overlap = False
        return material

    def reel_material(self, name):
        material = self.flat_material(name, "reel_dark")
        nodes, links = material.node_tree.nodes, material.node_tree.links
        uv = nodes.new("ShaderNodeTexCoord")
        separate = nodes.new("ShaderNodeSeparateXYZ")
        links.new(uv.outputs["UV"], separate.inputs[0])
        ramp = nodes.new("ShaderNodeValToRGB")
        ramp.color_ramp.interpolation = "EASE"
        ramp.color_ramp.elements[0].color = self.color("reel_dark")
        ramp.color_ramp.elements[1].color = self.color("reel_dark")
        ramp.color_ramp.elements.new(0.48).color = self.color("reel_light")
        links.new(separate.outputs["Y"], ramp.inputs[0])
        emission = next(node for node in nodes if node.type == "EMISSION")
        links.new(ramp.outputs[0], emission.inputs[0])
        return material

    def digit_material(self, name):
        material = self.material(name, "ink")
        nodes, links = material.node_tree.nodes, material.node_tree.links
        geometry = nodes.new("ShaderNodeNewGeometry")
        separate = nodes.new("ShaderNodeSeparateXYZ")
        links.new(geometry.outputs["Position"], separate.inputs[0])
        center = self.point(0, self.theme["wheel"]["center_y"]).y
        subtract = nodes.new("ShaderNodeMath")
        subtract.operation = "SUBTRACT"
        links.new(separate.outputs["Y"], subtract.inputs[0])
        subtract.inputs[1].default_value = center
        absolute = nodes.new("ShaderNodeMath")
        absolute.operation = "ABSOLUTE"
        links.new(subtract.outputs[0], absolute.inputs[0])
        edge = nodes.new("ShaderNodeMapRange")
        edge.clamp = True
        edge.interpolation_type = "SMOOTHERSTEP"
        half_height = self.theme["wheel"]["drum_height"] * self.scale / 2
        edge.inputs["From Min"].default_value = half_height - 10 * self.scale
        edge.inputs["From Max"].default_value = half_height - 2 * self.scale
        edge.inputs["To Min"].default_value = 1
        edge.inputs["To Max"].default_value = 0
        links.new(absolute.outputs[0], edge.inputs["Value"])
        multiply = nodes.new("ShaderNodeMath")
        multiply.operation = "MULTIPLY"
        links.new(nodes["Visibility"].outputs[0], multiply.inputs[0])
        links.new(edge.outputs[0], multiply.inputs[1])
        mix = next(node for node in nodes if node.type == "MIX_SHADER")
        links.new(multiply.outputs[0], mix.inputs[0])
        return material

    def glyph(self, name, symbol, material):
        pivot = bpy.data.objects.new(self.PREFIX + name + "-pivot", None)
        self.collection.objects.link(pivot)
        data = bpy.data.curves.new(self.PREFIX + name, "FONT")
        data.body, data.font = symbol, self.fonts["digits"]
        data.size = 100 * self.scale
        obj = bpy.data.objects.new(self.PREFIX + name, data)
        self.collection.objects.link(obj)
        data.materials.append(material)
        bpy.context.view_layer.update()
        data.size *= self.theme["wheel"]["digit_height"] * self.scale / obj.dimensions.y
        bpy.context.view_layer.update()
        center = Vector(
            tuple(
                (min(p[axis] for p in obj.bound_box) + max(p[axis] for p in obj.bound_box)) / 2
                for axis in range(3)
            )
        )
        obj.parent = pivot
        obj.location = -center
        self.font_objects.append(obj)
        return pivot

    def build(self):
        width, height = self.theme["size"]
        radius = self.theme["panel"]["corner_radius"]
        self.collapsible(
            self.rounded(
                "shadow",
                1,
                5,
                width + 4,
                height + 4,
                radius + 2,
                self.flat_material("shadow", "paper", 0.16),
                70,
            )
        )
        self.collapsible(
            self.rounded(
                "border",
                -1,
                -1,
                width + 2,
                height + 2,
                radius + 1,
                self.flat_material("border", "line", 0.46),
                74,
            )
        )
        self.collapsible(
            self.rounded(
                "panel",
                0,
                0,
                width,
                height,
                radius,
                self.flat_material("panel", "paper", self.theme["panel"]["opacity"]),
                76,
            )
        )
        self.text("brand", self.plan.title, 28, 21, 20, self.material("brand", "accent"))
        self.rectangle(
            "divider", 28, 166, width - 56, 1, self.flat_material("divider", "line", 0.24), 84
        )

        wheel = self.theme["wheel"]
        cy, drum_width, drum_height = wheel["center_y"], wheel["drum_width"], wheel["drum_height"]
        for index, cx in enumerate(wheel["centers_x"]):
            name = f"reel-{index}"
            self.rounded(
                name,
                cx - drum_width / 2,
                cy - drum_height / 2,
                drum_width,
                drum_height,
                5,
                self.reel_material(name),
                82,
            )
            self.numeric_static.append(name)
            glyphs = []
            for digit, symbol in enumerate("0123456789" if index < 4 else "1234"):
                key = f"drum-{index}-glyph-{symbol}"
                glyphs.append((self.glyph(key, symbol, self.digit_material(key)), key))
            self.drums.append(glyphs)
        self.text(
            "quarter-prefix",
            "Q",
            wheel["fixed_q_x"],
            cy - 12,
            31,
            self.material("quarter-prefix", "muted"),
            align="CENTER",
        )
        self.numeric_static.append("quarter-prefix")
        self.text(
            "unknown-date",
            "Date pending",
            width / 2,
            cy - 18,
            38,
            self.material("unknown-date", "ink"),
            "sans",
            "CENTER",
        )

        caption = self.theme["caption"]
        x, y = caption["origin"]
        for index, stop in enumerate(self.plan.stops):
            content = caption_for_stop(stop)
            group = []
            for role, body, yy, size, font, color in (
                ("meta", content.metadata, y, caption["metadata_size"], "sans", "muted"),
                ("title", content.title, y + 29, caption["title_size"], "serif", "ink"),
                ("subtitle", content.subtitle, y + 81, caption["subtitle_size"], "serif", "muted"),
            ):
                key = f"caption-{index}-{role}"
                self.text(
                    key,
                    body,
                    x,
                    yy,
                    size,
                    self.caption_material(key, color),
                    font,
                    max_width=caption["max_width"],
                )
                group.append(key)
            self.caption_groups.append(group)
        for count in range(len(self.plan.stops) + 1):
            key = f"count-{count}"
            self.text(
                key,
                f"{count:02d} / {len(self.plan.stops):02d}",
                width - 28,
                22,
                19,
                self.material(key, "muted"),
                align="RIGHT",
            )
            self.count_groups.append(key)
        self.text(
            "outro-title",
            self.plan.title,
            x,
            y + 29,
            caption["title_size"],
            self.caption_material("outro-title", "ink"),
            "serif",
            max_width=caption["max_width"],
        )
        self.text(
            "outro-subtitle",
            f"{len(self.plan.stops)} places, one journey",
            x,
            y + 81,
            caption["subtitle_size"],
            self.caption_material("outro-subtitle", "muted"),
            "serif",
            max_width=caption["max_width"],
        )
        self.static = ("shadow", "border", "panel", "brand")
        return self

    def pose(self, root, location, angle, frame):
        # Insert a hold immediately before each change. Stable year drums need
        # no transform keys at all during the quarter-only transition.
        value = (*location, angle)
        if self.last_pose.get(root.name) == value:
            return
        if root.name in self.last_pose:
            root.keyframe_insert("location", frame=frame - 1)
            root.keyframe_insert("rotation_euler", frame=frame - 1)
        root.location = location
        root.rotation_euler[0] = angle
        for prop in ("location", "rotation_euler"):
            root.keyframe_insert(prop, frame=frame)
        self.last_pose[root.name] = value

    def bake(self):
        wheel = self.theme["wheel"]
        cy, radius = wheel["center_y"], wheel["radius"]
        for frame in range(1, self.plan.frame_count + 1):
            state = self.plan.evaluate_frame(frame - 1)
            for name in self.static:
                self.opacity(name, state.hud_opacity, frame)
            for name in self.numeric_static:
                self.opacity(name, state.hud_opacity if state.drums else 0, frame)
            self.opacity("unknown-date", state.hud_opacity if state.date_label else 0, frame)
            for index, glyphs in enumerate(self.drums):
                drum = state.drums[index] if state.drums else None
                cx = wheel["centers_x"][index]
                for digit, (root, name) in enumerate(glyphs):
                    delta = (
                        (digit - drum.position + len(glyphs) / 2) % len(glyphs) - len(glyphs) / 2
                        if drum
                        else 0
                    )
                    # The back of a reel stays outside the aperture.
                    delta = max(-1.8, min(1.8, delta))
                    angle = math.radians(delta * wheel["step_degrees"])
                    self.pose(
                        root,
                        self.point(
                            cx,
                            cy + radius * math.sin(angle),
                            180 + radius * self.scale * (math.cos(angle) - 1),
                        ),
                        angle,
                        frame,
                    )
                    fade = 1 - smooth((abs(delta) - 1) / 0.65)
                    shade = 1 - (1 - wheel["neighbor_opacity"]) * min(1, abs(delta))
                    self.opacity(name, state.hud_opacity * fade * shade if drum else 0, frame)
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
            expansion = min(1, state.caption_opacity + outro_alpha)
            panel_height = (
                self.theme["panel"]["compact_height"]
                + (self.theme["size"][1] - self.theme["panel"]["compact_height"]) * expansion
            )
            self.opacity("divider", expansion * state.hud_opacity, frame)
            for shape in self.panel_shapes:
                shape.value = 1 - expansion
                shape.keyframe_insert("value", frame=frame)
            for bottom in self.caption_masks:
                bottom.default_value = self.point(0, panel_height - 14).y
                bottom.keyframe_insert("default_value", frame=frame)
            for name in ("outro-title", "outro-subtitle"):
                self.opacity(name, outro_alpha, frame)
        datablocks = [
            *self.collection.objects,
            *(m.node_tree for m in bpy.data.materials if m.name.startswith(self.PREFIX)),
        ]
        datablocks.extend(
            obj.data.shape_keys
            for obj in self.collection.objects
            if obj.type == "MESH" and obj.data.shape_keys
        )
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
