"""The photo sits between independently rendered volume layers."""


def compose_weather_depth(world, background_clouds, photo_card, foreground_clouds):
    image = world.copy()
    for layer in (background_clouds, photo_card, foreground_clouds):
        image.alpha_composite(layer)
    return image
