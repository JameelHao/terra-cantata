"""Shared pale relief shader; independent of historical Blender files."""

import bpy
import numpy as np


def build_palette(data_root, geo):
    images = {}
    for month in ("january", "may"):
        images["NASA " + month] = bpy.data.images.load(
            str(data_root / "assets/cinematic" / f"earth-{month}.jpg"), check_existing=True
        )
    with np.load(data_root / "assets/cinematic/season-fields.npz") as archive:
        for key, name in [
            ("fields", "Shared geographic fields"),
            ("normals", "LOD independent terrain normals"),
        ]:
            values = archive[key]
            height, width = values.shape[:2]
            image = bpy.data.images.new(
                name, width=width, height=height, alpha=True, float_buffer=True
            )
            image.colorspace_settings.name = "Non-Color"
            image.alpha_mode = "CHANNEL_PACKED"
            image.pixels.foreach_set(np.flipud(values).copy().ravel())
            image.update()
            # pack_all skips GENERATED images. Explicit packing preserves the
            # float fields and normals when a later process opens world.blend.
            image.pack()
            images[name] = image
    m = bpy.data.materials.new("V9 / continuous pale Earth and alpine relief")
    m.use_nodes = True
    n, l = m.node_tree.nodes, m.node_tree.links
    n.clear()

    def node(kind, name):
        o = n.new(kind)
        o.name = o.label = name
        return o

    def link_or_value(value, socket):
        if isinstance(value, (int, float, tuple)):
            socket.default_value = value
        else:
            l.new(value, socket)

    def mathnode(op, name, a, b=None):
        o = node("ShaderNodeMath", name)
        o.operation = op
        link_or_value(a, o.inputs[0])
        if b is not None:
            link_or_value(b, o.inputs[1])
        return o.outputs[0]

    def mix(name, factor, a, b, mode="MIX"):
        o = node("ShaderNodeMixRGB", name)
        o.blend_type = mode
        for x, socket in zip([factor, a, b], o.inputs):
            link_or_value(x, socket)
        return o.outputs[0]

    def mapped(name, value, lo, hi, out_lo=0, out_hi=1):
        o = node("ShaderNodeMapRange", name)
        o.clamp = True
        o.interpolation_type = "SMOOTHERSTEP"
        l.new(value, o.inputs["Value"])
        for name_, value_ in [
            ("From Min", lo),
            ("From Max", hi),
            ("To Min", out_lo),
            ("To Max", out_hi),
        ]:
            o.inputs[name_].default_value = value_
        return o.outputs[0]

    def image_node(name, coordinates, extension="REPEAT"):
        o = node("ShaderNodeTexImage", name)
        o.image = images[name]
        o.extension = extension
        o.interpolation = "Linear"
        l.new(coordinates, o.inputs["Vector"])
        return o

    uv = node("ShaderNodeTexCoord", "Shared geographic UV").outputs["UV"]
    season = node("ShaderNodeValue", "Shared winter to spring progress").outputs[0]
    snowline = node("ShaderNodeValue", "Shared seasonal snowline metres").outputs[0]
    normal_strength = node("ShaderNodeValue", "Relief normal strength").outputs[0]
    land = node("ShaderNodeRGB", "Shared lowland clay").outputs[0]
    snow_color = (0.89, 0.92, 0.93, 1)
    lake_color = (0.065, 0.25, 0.29, 1)

    # Both the entire Earth and the dense patch use this exact material, palette,
    # seasonal clock and light response. NASA imagery supplies geography, not an
    # unrelated dark photographic palette outside a pale rectangular patch.
    january = image_node("NASA january", uv)
    may = image_node("NASA may", uv)
    photographic = mix(
        "Global photographic seasons", season, january.outputs["Color"], may.outputs["Color"]
    )
    rgb = node("ShaderNodeSeparateColor", "Global land ocean and snow information")
    rgb.mode = "RGB"
    l.new(photographic, rgb.inputs[0])
    red, green, blue = rgb.outputs["Red"], rgb.outputs["Green"], rgb.outputs["Blue"]
    total = mathnode("ADD", "Global red and green", red, green)
    total = mathnode("ADD", "Global brightness sum", total, blue)
    total = mathnode("ADD", "Stable chromatic denominator", total, 0.0001)
    blue_fraction = mathnode("DIVIDE", "Blue chromatic water fraction", blue, total)
    ocean = mapped("Smooth true coastline", blue_fraction, 0.45, 0.59)
    bw = node("ShaderNodeRGBToBW", "Global low frequency brightness")
    l.new(photographic, bw.inputs[0])
    brightness = bw.outputs[0]
    tone = mapped("Restrained global clay modulation", brightness, 0.012, 0.36, 0.88, 1.15)
    global_land = mix("Global clay shading", 1, land, tone, "MULTIPLY")
    dry = mapped(
        "Warm dry land", mathnode("SUBTRACT", "Red versus green", red, green), 0.03, 0.24, 0, 0.38
    )
    global_land = mix("Subtle desert tint", dry, global_land, (0.43, 0.37, 0.27, 1))
    global_clay = global_land
    neutral = mathnode(
        "DIVIDE",
        "Snow spectral neutrality",
        blue,
        mathnode("ADD", "Snow safe denominator", red, 0.0001),
    )
    global_snow = mathnode(
        "MULTIPLY",
        "Global bright neutral snow",
        mapped("Bright snow in NASA months", brightness, 0.23, 0.68),
        mapped("Exclude warm desert from snow", neutral, 0.66, 0.92),
    )
    # The satellite atlas contains low-resolution snow patches on European plains.
    # Reduce those uniformly across a broad geographic neighbourhood; local high
    # altitude snow is supplied by the DEM below. This prevents magnified white
    # texture blobs at the north edge without introducing a rectangular colour cut.
    climate_offset = node("ShaderNodeVectorMath", "Broad alpine climate centre")
    climate_offset.operation = "SUBTRACT"
    climate_offset.inputs[1].default_value = (
        (geo["anchor_lon"] + 180) / 360,
        (geo["anchor_lat"] + 90) / 180,
        0,
    )
    l.new(uv, climate_offset.inputs[0])
    climate_scale = node("ShaderNodeVectorMath", "Broad alpine climate extent")
    climate_scale.operation = "MULTIPLY"
    climate_scale.inputs[1].default_value = (360 / 17, 180 / 8, 0)
    l.new(climate_offset.outputs[0], climate_scale.inputs[0])
    climate_radius = node("ShaderNodeVectorMath", "Smooth geographic climate distance")
    climate_radius.operation = "LENGTH"
    l.new(climate_scale.outputs[0], climate_radius.inputs[0])
    snow_context = mapped(
        "Continuous broad lowland winter snow", climate_radius.outputs["Value"], 0.5, 1.4, 0.06, 1
    )
    global_snow = mathnode(
        "MULTIPLY", "Coherent lowland winter coverage", global_snow, snow_context
    )
    global_land = mix("Global seasonal snow", global_snow, global_land, snow_color)
    global_color = mix(
        "Global pale land and blue sea", ocean, global_land, (0.025, 0.095, 0.135, 1)
    )

    w, s, e, north = geo["season_fields_bounds"]
    offset = node("ShaderNodeVectorMath", "Geographic patch offset")
    offset.operation = "SUBTRACT"
    offset.inputs[1].default_value = ((w + 180) / 360, (s + 90) / 180, 0)
    l.new(uv, offset.inputs[0])
    scale = node("ShaderNodeVectorMath", "Geographic patch coordinates")
    scale.operation = "MULTIPLY"
    scale.inputs[1].default_value = (360 / (e - w), 180 / (north - s), 1)
    l.new(offset.outputs[0], scale.inputs[0])
    fields = image_node("Shared geographic fields", scale.outputs[0], "CLIP")
    channels = node("ShaderNodeSeparateColor", "Metres slope and lake coverage")
    channels.mode = "RGB"
    l.new(fields.outputs["Color"], channels.inputs[0])
    metres = mathnode("MULTIPLY", "Regional metres above sea", channels.outputs["Red"], 6000)
    height_tone = mapped("Pale altitude relief", metres, 200, 3200)
    regional_land = mix(
        "Unified clay altitude palette", height_tone, global_clay, (0.64, 0.66, 0.61, 1)
    )
    relative_height = mathnode("SUBTRACT", "Altitude above shared snowline", metres, snowline)
    cover = mapped("Soft seasonal snow retreat", relative_height, -130, 210)
    cover = mathnode(
        "MAXIMUM", "Shared global lowland snow and alpine snowline", cover, global_snow
    )
    regional_land = mix("Regional snow from same season", cover, regional_land, snow_color)
    regional_color = mix(
        "Geographic lake water", channels.outputs["Blue"], regional_land, lake_color
    )
    color = mix(
        "Broad continuous geographic colour feather",
        fields.outputs["Alpha"],
        global_color,
        regional_color,
    )

    surface = node("ShaderNodeBsdfPrincipled", "One matte geographic surface")
    surface.inputs["Roughness"].default_value = 0.88
    surface.inputs["Specular IOR Level"].default_value = 0.22
    l.new(color, surface.inputs["Base Color"])

    # Shared normals are independent of topology, avoiding lighting pops at LOD
    # swaps. Their regional feather is identical to the colour feather.
    geometry = node("ShaderNodeNewGeometry", "Surface geometry")
    radial = node("ShaderNodeVectorMath", "Radial sphere normal")
    radial.operation = "ADD"
    radial.inputs[1].default_value = (0, 0, geo["radius"])
    l.new(geometry.outputs["Position"], radial.inputs[0])
    unit = node("ShaderNodeVectorMath", "Unit sphere normal")
    unit.operation = "NORMALIZE"
    l.new(radial.outputs[0], unit.inputs[0])
    nt = image_node("LOD independent terrain normals", scale.outputs[0], "EXTEND")
    twice = node("ShaderNodeVectorMath", "Normal decode scale")
    twice.operation = "SCALE"
    twice.inputs[3].default_value = 2
    l.new(nt.outputs["Color"], twice.inputs[0])
    decoded = node("ShaderNodeVectorMath", "Normal decode offset")
    decoded.operation = "ADD"
    decoded.inputs[1].default_value = (-1, -1, -1)
    l.new(twice.outputs[0], decoded.inputs[0])
    normal_factor = mathnode(
        "MULTIPLY", "Shared boundary normal feather", fields.outputs["Alpha"], normal_strength
    )
    normal = mix(
        "Continuous global to mountain normals", normal_factor, unit.outputs[0], decoded.outputs[0]
    )
    normal_unit = node("ShaderNodeVectorMath", "Unit relief normal")
    normal_unit.operation = "NORMALIZE"
    l.new(normal, normal_unit.inputs[0])
    l.new(normal_unit.outputs[0], surface.inputs["Normal"])
    output = node("ShaderNodeOutputMaterial", "Pale globe surface")
    l.new(surface.outputs[0], output.inputs["Surface"])
    return m


def rescale_normals(landmat, EXAG):
    n, l = landmat.node_tree.nodes, landmat.node_tree.links
    radial = n["Unit sphere normal"].outputs[0]
    old = n["Normal decode offset"].outputs[0]
    dot = n.new("ShaderNodeVectorMath")
    dot.operation = "DOT_PRODUCT"
    l.new(old, dot.inputs[0])
    l.new(radial, dot.inputs[1])
    normal_up = n.new("ShaderNodeVectorMath")
    normal_up.operation = "SCALE"
    l.new(radial, normal_up.inputs[0])
    l.new(dot.outputs["Value"], normal_up.inputs[3])
    tangent = n.new("ShaderNodeVectorMath")
    tangent.operation = "SUBTRACT"
    l.new(old, tangent.inputs[0])
    l.new(normal_up.outputs[0], tangent.inputs[1])
    strength = n.new("ShaderNodeVectorMath")
    strength.operation = "SCALE"
    strength.inputs[3].default_value = EXAG / 1.9
    l.new(tangent.outputs[0], strength.inputs[0])
    normal_sum = n.new("ShaderNodeVectorMath")
    normal_sum.operation = "ADD"
    l.new(normal_up.outputs[0], normal_sum.inputs[0])
    l.new(strength.outputs[0], normal_sum.inputs[1])
    l.new(normal_sum.outputs[0], n["Continuous global to mountain normals"].inputs[2])


def build_focus_material(landmat, region, geo, EXAG):
    R = geo["radius"]
    mat = landmat.copy()
    mat.name = "V11 / actual relief " + region["name"]
    mat.node_tree.animation_data_clear()
    mn, ml = mat.node_tree.nodes, mat.node_tree.links
    morph = mn.new("ShaderNodeValue")
    morph.name = "Focus detail blend"
    morph.outputs[0].default_value = 0
    normals = mn.new("ShaderNodeMixRGB")
    ml.new(morph.outputs[0], normals.inputs[0])
    ml.new(mn["Unit relief normal"].outputs[0], normals.inputs[1])
    ml.new(mn["Surface geometry"].outputs["Normal"], normals.inputs[2])
    unit = mn.new("ShaderNodeVectorMath")
    unit.operation = "NORMALIZE"
    ml.new(normals.outputs[0], unit.inputs[0])
    ml.new(unit.outputs[0], mn["One matte geographic surface"].inputs["Normal"])
    length = mn.new("ShaderNodeVectorMath")
    length.operation = "LENGTH"
    ml.new(mn["Radial sphere normal"].outputs[0], length.inputs[0])
    height = mn.new("ShaderNodeMath")
    height.operation = "SUBTRACT"
    height.inputs[1].default_value = R
    ml.new(length.outputs["Value"], height.inputs[0])
    metres = mn.new("ShaderNodeMath")
    metres.operation = "DIVIDE"
    metres.inputs[1].default_value = R / geo["earth_radius_metres"] * EXAG
    ml.new(height.outputs[0], metres.inputs[0])
    field = mn.new("ShaderNodeMath")
    field.operation = "MULTIPLY"
    field.inputs[1].default_value = 6000
    ml.new(mn["Metres slope and lake coverage"].outputs["Red"], field.inputs[0])
    delta = mn.new("ShaderNodeMath")
    delta.operation = "SUBTRACT"
    ml.new(metres.outputs[0], delta.inputs[0])
    ml.new(field.outputs[0], delta.inputs[1])
    amount = mn.new("ShaderNodeMath")
    amount.operation = "MULTIPLY"
    ml.new(delta.outputs[0], amount.inputs[0])
    ml.new(morph.outputs[0], amount.inputs[1])
    actual = mn["Regional metres above sea"]
    actual.operation = "ADD"
    ml.new(field.outputs[0], actual.inputs[0])
    ml.new(amount.outputs[0], actual.inputs[1])
    return mat, morph.outputs[0]
