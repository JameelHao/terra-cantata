"""Check independence in the baked six-stop Blender scene, not just the model.

Run after the render worker exits:
  blender -b <derived-scene.blend> --python-exit-code 1 \
    --python tools/check_combination_scene.py
"""

import json

import bpy

PREFIX = "TC / quarter-wheel / "
scene = bpy.context.scene


def snapshot(frame, indices):
    scene.frame_set(frame)
    bpy.context.view_layer.update()
    result = []
    for index in indices:
        for symbol in "0123456789" if index < 4 else "1234":
            obj = bpy.data.objects[PREFIX + f"drum-{index}-glyph-{symbol}"]
            matrix = tuple(value for row in obj.matrix_world for value in row)
            visibility = (
                obj.data.materials[0].node_tree.nodes["Visibility"].outputs[0].default_value
            )
            result.append((matrix, obj.hide_render, visibility))
    return tuple(result)


quarter_frames = range(673, 770)
year_before = snapshot(673, range(4))
assert all(snapshot(frame, range(4)) == year_before for frame in quarter_frames), (
    "2026 moved during the quarter transition"
)
assert snapshot(715, (4,)) != snapshot(724, (4,)) != snapshot(733, (4,)), "Quarter did not rotate"
first_three = snapshot(295, range(3))
assert all(snapshot(frame, range(3)) == first_three for frame in range(295, 314)), (
    "Unchanged 202 digits moved at year boundary"
)
assert snapshot(295, (3,)) != snapshot(304, (3,)) != snapshot(313, (3,)), (
    "Last year digit did not rotate"
)
expected = snapshot(724, range(5))
snapshot(1045, range(5))
snapshot(304, range(5))
assert snapshot(724, range(5)) == expected, "Backwards seeking changed a baked drum"
scene.frame_set(776)
active_counts = [
    obj for obj in scene.objects if obj.name.startswith(PREFIX + "count-") and not obj.hide_render
]
assert len(active_counts) == 1 and active_counts[0].name.endswith("count-5"), (
    "Inactive counts overlap"
)
active_titles = [
    obj
    for obj in scene.objects
    if obj.name.startswith(PREFIX + "caption-")
    and obj.name.endswith("-title")
    and not obj.hide_render
]
assert len(active_titles) == 1 and active_titles[0].name.endswith("caption-4-title"), (
    "Inactive captions overlap"
)
print(
    "COMBINATION_SCENE_CHECK",
    json.dumps(
        {
            "status": "passed",
            "year_static_frames_checked": len(quarter_frames),
            "cross_year_carry": "passed",
            "quarter_rotates": "passed",
            "random_seek": "passed",
            "inactive_text_excluded": "passed",
        }
    ),
)
