"""Independently moving cloud banks from lit, isolated volume sprites."""

from functools import lru_cache

from PIL import Image, ImageEnhance, ImageFilter


class ScreenCloudRenderer:
    def __init__(self, size, sprites):
        if len(sprites) < 4:
            raise ValueError("Cloud choreography requires four distinct bank assets")
        self.size = tuple(size)
        self.sprites = []
        for path in sprites:
            with Image.open(path) as source:
                image = source.convert("RGBA")
            # Denoise volume alpha in premultiplied space before enlargement.
            premult = image.convert("RGBa")
            blurred = Image.merge("RGBA", premult.split()).filter(ImageFilter.GaussianBlur(1.15))
            image = Image.merge("RGBa", blurred.split()).convert("RGBA")
            image = ImageEnhance.Brightness(image).enhance(0.91)
            # Crop transparent padding; spatial paths refer to visible cloud.
            box = image.getchannel("A").point(lambda a: 255 if a > 3 else 0).getbbox()
            if box is None:
                raise ValueError("Empty cloud asset")
            self.sprites.append(image.crop(box))

    @lru_cache(maxsize=24)
    def transformed(self, index, width, height, angle, blur, opacity):
        cloud = self.sprites[index % len(self.sprites)].convert("RGBa")
        cloud = cloud.resize((width, height), Image.Resampling.BICUBIC)
        cloud = cloud.rotate(angle, Image.Resampling.BICUBIC, expand=True)
        if blur:
            cloud = Image.merge("RGBA", cloud.split()).filter(ImageFilter.GaussianBlur(blur))
            cloud = Image.merge("RGBa", cloud.split())
        cloud = cloud.convert("RGBA")
        cloud.putalpha(cloud.getchannel("A").point([round(a * opacity) for a in range(256)]))
        return cloud

    def render(self, cue, time):
        image = Image.new("RGBA", self.size)
        w, h = self.size
        for pose in cue.screen(time):
            if pose.opacity <= 0:
                continue
            width = max(2, round(pose.width * w))
            height = max(2, round(pose.height * h))
            cloud = self.transformed(
                pose.index,
                width,
                height,
                round(pose.angle, 1),
                round(pose.blur * w / 1280, 1),
                pose.opacity,
            )
            image.alpha_composite(
                cloud, (round(pose.x * w - cloud.width / 2), round(pose.y * h - cloud.height / 2))
            )
        return image
