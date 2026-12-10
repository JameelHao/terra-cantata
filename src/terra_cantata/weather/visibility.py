"""Visibility: estimate it from a photograph and turn it into haze.

The estimate is a heuristic, not a measurement. It combines two classic haze
cues: the dark channel prior (He et al., 2009), which says haze-free outdoor
patches almost always contain some very dark pixel, and the loss of local
contrast that haze causes. Bright snow defeats the dark channel on its own, so
contrast carries part of the score. A visibility given in the project always
wins over the photograph.
"""

import math

import numpy as np

# Visibility range the film distinguishes, in kilometres.
MIN_KM = 0.3
MAX_KM = 60.0


def haze_score(rgb):
    """0 = crisp, 1 = dense haze, for an HxWx3 uint8 or float image."""
    # Imported here: Blender's bundled Python, which imports this module via
    # the journey schedule, has numpy but not scipy, and never estimates.
    from scipy.ndimage import minimum_filter, uniform_filter

    image = np.asarray(rgb, dtype=np.float32)
    if image.ndim != 3 or image.shape[2] < 3:
        raise ValueError("Expected an RGB image")
    if image.max() > 1.5:
        image = image / 255.0
    image = image[..., :3]
    # Work at a fixed scale, so the patch size means the same on every photo.
    step = max(1, round(max(image.shape[:2]) / 480))
    image = image[::step, ::step]
    patch = 11
    dark = minimum_filter(image.min(axis=2), size=patch)
    # Atmospheric light: the colour of the haziest (brightest-dark) pixels.
    top = dark >= np.quantile(dark, 0.999)
    light = np.clip(image[top].mean(axis=0), 0.35, 1.0)
    transmission = 1 - 0.95 * minimum_filter((image / light).min(axis=2), size=patch)
    # Sky and open water read as haze to both cues whatever the weather, so
    # judge the most detailed part of the scene: the clearest third of the
    # transmission map and the most textured fifth of the contrast map.
    dcp = float(np.clip(1 - np.quantile(transmission, 0.65), 0, 1))
    luma = image @ np.array([0.2126, 0.7152, 0.0722], dtype=np.float32)
    mean = uniform_filter(luma, size=9)
    local = np.sqrt(np.clip(uniform_filter(luma * luma, size=9) - mean * mean, 0, None))
    contrast = float(np.quantile(local, 0.8))
    flat = float(np.clip(1 - contrast / 0.16, 0, 1))
    # Calm water and plain sky are flat without any haze, so contrast is the
    # weaker witness; the dark channel carries most of the score.
    return round(0.75 * dcp + 0.25 * flat, 4)


def visibility_km(score):
    """Map a haze score to a visibility distance, monotonically decreasing."""
    if not 0 <= score <= 1:
        raise ValueError("Haze score must lie in [0, 1]")
    km = MAX_KM * math.exp(-5.3 * score)
    return round(min(MAX_KM, max(MIN_KM, km)), 2)


def estimate_visibility_km(rgb):
    return visibility_km(haze_score(rgb))


# A photo alone cannot always tell haze from smooth water or plain sky. Clear
# weather implies good visibility, so it sets a floor under the estimate.
WEATHER_FLOOR_KM = {"sunny": 25.0, "partly_cloudy": 15.0}


def with_weather(km, weather):
    return max(km, WEATHER_FLOOR_KM.get(weather, MIN_KM))


def clarity(km):
    """0 at the shortest visibility the film shows, 1 at the clearest."""
    if km <= 0:
        raise ValueError("Visibility must be positive")
    return min(1.0, max(0.0, math.log(km / MIN_KM) / math.log(MAX_KM / MIN_KM)))


def haze_for(km):
    """2D haze strength and far-distance falloff for a visibility in km."""
    c = clarity(km)
    return round(0.04 + 0.42 * (1 - c) ** 1.4, 4), round(0.15 + 0.85 * (1 - c), 4)
