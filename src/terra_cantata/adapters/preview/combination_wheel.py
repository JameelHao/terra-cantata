"""Fast CPU drawing of the same drum state, theme and cylindrical projection.

Pillow is optional and belongs to the preview adapter, not the timeline model.
The Blender adapter remains responsible for the production graphic scene.
"""

import math
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw, ImageFont

from terra_cantata.presentation.captions.place import caption_for_stop
from terra_cantata.presentation.timeline.quarter_wheel import smooth


class CombinationPreview:
    def __init__(self, plan, theme, fonts):
        self.plan, self.theme = plan, theme
        self.fonts = {role: str(Path(path).expanduser()) for role, path in fonts.items()}
        self.fonts.setdefault("digits", self.fonts["sans"])
        self.scale = min(
            plan.width / theme["reference_canvas"][0], plan.height / theme["reference_canvas"][1]
        )
        self.factor = 2 * self.scale
        self.pad = 4
        self.cache = {}

    def px(self, value):
        return round(value * self.factor)

    def color(self, name, alpha=1):
        value = self.theme["colors"][name].lstrip("#")
        return tuple(int(value[i : i + 2], 16) for i in (0, 2, 4)) + (round(255 * alpha),)

    @staticmethod
    def fade(image, alpha):
        if alpha >= 1:
            return image
        result = image.copy()
        result.putalpha(
            result.getchannel("A").point([round(value * max(0, alpha)) for value in range(256)])
        )
        return result

    def sprite(self, text, size, role, color, height=None, max_width=None):
        key = text, size, role, color, height, max_width
        if key not in self.cache:
            font = ImageFont.truetype(self.fonts[role], self.px(size))
            left, top, right, bottom = font.getbbox(text)
            image = Image.new("RGBA", (max(1, right - left), max(1, bottom - top)))
            ImageDraw.Draw(image).text((-left, -top), text, font=font, fill=self.color(color))
            target_height = height
            if target_height:
                ratio = self.px(target_height) / image.height
                image = image.resize(
                    (max(1, round(image.width * ratio)), self.px(target_height)),
                    Image.Resampling.LANCZOS,
                )
            if max_width and image.width > self.px(max_width):
                ratio = self.px(max_width) / image.width
                image = image.resize(
                    (self.px(max_width), max(1, round(image.height * ratio))),
                    Image.Resampling.LANCZOS,
                )
            self.cache[key] = image
        return self.cache[key]

    def text(
        self,
        target,
        text,
        x,
        y,
        size,
        role="sans",
        color="ink",
        alpha=1,
        align="LEFT",
        max_width=None,
    ):
        image = self.fade(self.sprite(text, size, role, color, max_width=max_width), alpha)
        xx = self.px(x + self.pad)
        if align == "RIGHT":
            xx -= image.width
        elif align == "CENTER":
            xx -= image.width // 2
        target.alpha_composite(image, (xx, self.px(y + self.pad)))

    def shape(self, target, box, radius, color, alpha=1):
        layer = Image.new("RGBA", target.size)
        ImageDraw.Draw(layer).rounded_rectangle(
            tuple(self.px(v + self.pad) for v in box),
            self.px(radius),
            fill=self.color(color, alpha),
        )
        target.alpha_composite(layer)

    def make_base(self, height, expansion):
        width, full_height = self.theme["size"]
        image = Image.new("RGBA", (self.px(width + 12), self.px(full_height + 16)))
        radius = self.theme["panel"]["corner_radius"]
        self.shape(image, (1, 5, width + 5, height + 9), radius + 2, "paper", 0.16)
        self.shape(image, (-1, -1, width + 1, height + 1), radius + 1, "line", 0.46)
        self.shape(image, (0, 0, width, height), radius, "paper", self.theme["panel"]["opacity"])
        self.text(image, self.plan.title, 28, 21, 20, color="accent")
        self.shape(image, (28, 166, width - 28, 167), 0, "line", 0.24 * expansion)
        return image

    def reel(self, drum):
        wheel = self.theme["wheel"]
        width, height = self.px(wheel["drum_width"]), self.px(wheel["drum_height"])
        reel = Image.new("RGBA", (width, height))
        draw = ImageDraw.Draw(reel)
        low, high = self.color("reel_dark"), self.color("reel_light")
        for row in range(height):
            amount = smooth(1 - abs(row / (height - 1) - 0.48) / 0.52)
            color = tuple(round(a + (b - a) * amount) for a, b in zip(low, high))
            draw.line((0, row, width, row), fill=color)
        digits = Image.new("RGBA", reel.size)
        for index, symbol in enumerate(drum.symbols):
            delta = (index - drum.position + len(drum.symbols) / 2) % len(drum.symbols) - len(
                drum.symbols
            ) / 2
            if abs(delta) >= 1.65:
                continue
            angle = math.radians(delta * wheel["step_degrees"])
            glyph = self.sprite(symbol, 100, "digits", "ink", height=wheel["digit_height"])
            glyph = glyph.resize(
                (glyph.width, max(1, round(glyph.height * math.cos(angle)))),
                Image.Resampling.LANCZOS,
            )
            alpha = (1 - smooth((abs(delta) - 1) / 0.65)) * (
                1 - (1 - wheel["neighbor_opacity"]) * min(1, abs(delta))
            )
            center = height / 2 + self.px(wheel["radius"] * math.sin(angle))
            digits.alpha_composite(
                self.fade(glyph, alpha),
                ((width - glyph.width) // 2, round(center - glyph.height / 2)),
            )
        edge_mask = Image.new("L", reel.size)
        draw = ImageDraw.Draw(edge_mask)
        for row in range(height):
            distance = abs(row - height / 2)
            alpha = 1 - smooth((distance - (height / 2 - self.px(10))) / self.px(8))
            draw.line((0, row, width, row), fill=round(255 * alpha))
        digits.putalpha(ImageChops.multiply(digits.getchannel("A"), edge_mask))
        reel.alpha_composite(digits)
        corners = Image.new("L", reel.size)
        ImageDraw.Draw(corners).rounded_rectangle(
            (0, 0, width - 1, height - 1), self.px(5), fill=255
        )
        reel.putalpha(corners)
        return reel

    def render(self, frame):
        state = self.plan.evaluate_frame(frame)
        outro = smooth(
            (frame / float(self.plan.fps) - float(self.plan.closing_start + self.plan.caption_exit))
            / float(self.plan.caption_reveal)
        )
        expansion = min(1, state.caption_opacity + outro)
        panel_height = (
            self.theme["panel"]["compact_height"]
            + (self.theme["size"][1] - self.theme["panel"]["compact_height"]) * expansion
        )
        image = self.make_base(panel_height, expansion)
        wheel, caption = self.theme["wheel"], self.theme["caption"]
        for index, drum in enumerate(state.drums):
            reel = self.reel(drum)
            image.alpha_composite(
                reel,
                (
                    self.px(self.pad + wheel["centers_x"][index] - wheel["drum_width"] / 2),
                    self.px(self.pad + wheel["center_y"] - wheel["drum_height"] / 2),
                ),
            )
        if state.drums:
            self.text(
                image,
                "Q",
                wheel["fixed_q_x"],
                wheel["center_y"] - 12,
                31,
                color="muted",
                align="CENTER",
            )
        else:
            self.text(
                image,
                state.date_label,
                self.theme["size"][0] / 2,
                wheel["center_y"] - 18,
                38,
                "sans",
                align="CENTER",
            )
        self.text(
            image,
            f"{state.visited_count:02d} / {len(self.plan.stops):02d}",
            self.theme["size"][0] - 28,
            22,
            19,
            color="muted",
            align="RIGHT",
        )
        x, y = caption["origin"]
        captions = Image.new("RGBA", image.size)
        if state.current_stop is not None:
            content = caption_for_stop(self.plan.stops[state.current_stop])
            for text, yy, size, role, color in (
                (content.metadata, y, caption["metadata_size"], "sans", "muted"),
                (content.title, y + 29, caption["title_size"], "serif", "ink"),
                (content.subtitle, y + 81, caption["subtitle_size"], "serif", "muted"),
            ):
                alpha = state.caption_opacity / state.hud_opacity if state.hud_opacity else 0
                self.text(
                    captions, text, x, yy, size, role, color, alpha, max_width=caption["max_width"]
                )
        if outro:
            title = self.plan.title
            self.text(
                captions,
                title,
                x,
                y + 29,
                caption["title_size"],
                "serif",
                alpha=outro,
                max_width=caption["max_width"],
            )
            self.text(
                captions,
                f"{len(self.plan.stops)} places, one journey",
                x,
                y + 81,
                caption["subtitle_size"],
                "serif",
                "muted",
                outro,
                max_width=caption["max_width"],
            )
        clip = Image.new("L", image.size)
        clip_draw = ImageDraw.Draw(clip)
        bottom = self.px(panel_height - 14 + self.pad)
        for row in range(max(0, bottom)):
            alpha = min(1, (bottom - row) / self.px(6))
            clip_draw.line((0, row, image.width, row), fill=round(255 * alpha))
        captions.putalpha(ImageChops.multiply(captions.getchannel("A"), clip))
        image.alpha_composite(captions)
        image = self.fade(image, state.hud_opacity)
        image = image.resize(
            (round(image.width / 2), round(image.height / 2)), Image.Resampling.LANCZOS
        )
        output = Image.new("RGBA", (self.plan.width, self.plan.height))
        output.alpha_composite(
            image, tuple(round((v - self.pad) * self.scale) for v in self.theme["origin"])
        )
        return output
