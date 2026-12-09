"""Light/atmosphere compositing study; terrain light transport is not recomputed."""

from functools import lru_cache
import math

from PIL import Image, ImageEnhance, ImageFilter

from terra_cantata.weather.cloud_passage import smooth


@lru_cache(maxsize=4)
def corner_light(size):
    width, height = 320, 180
    values = []
    for y in range(height):
        for x in range(width):
            distance = ((x / width + 0.12) / 0.85) ** 2 + ((y / height + 0.16) / 0.9) ** 2
            values.append(round(255 * math.exp(-distance * 2.1)))
    mask = Image.new("L", (width, height))
    mask.putdata(values)
    return mask.resize(size, Image.Resampling.BICUBIC)


def daylight_state(config, time):
    """A gentle lighting change after arrival, never during geographic travel."""
    time -= config.get("start_seconds", 0)
    if time <= 0:
        return 0.0, 1.0
    entry = smooth(time / config["entry_seconds"])
    variation = config.get("variation", 0) * math.sin(time * 2.0) ** 2
    return entry, 1 + entry * (config["gain"] - 1 - variation)


def apply_daylight(image, clouds, config, time):
    entry, gain = daylight_state(config, time)
    if not entry:
        return image
    result = ImageEnhance.Brightness(image).enhance(gain)
    # A broad sky illumination study. Fine surface shadows remain in the cached
    # Cycles world; this moving cloud shade is explicitly a screen-space preview.
    shadow_strength = config.get("cloud_shade", 0) * entry
    if shadow_strength and clouds is not None:
        small = clouds.getchannel("A").resize((320, 180))
        small = small.filter(ImageFilter.GaussianBlur(15))
        shifted = Image.new("L", small.size)
        shifted.paste(small, (15, 17))
        alpha = shifted.resize(image.size, Image.Resampling.BILINEAR).point(
            [round(v * shadow_strength) for v in range(256)]
        )
        shade = Image.new("RGBA", image.size, (38, 61, 77, 0))
        shade.putalpha(alpha)
        result.alpha_composite(shade)
    glow = Image.new("RGBA", image.size, (255, 240, 208, 0))
    glow.putalpha(
        corner_light(image.size).point([round(v * config["glow"] * entry) for v in range(256)])
    )
    result.alpha_composite(glow)
    return result
