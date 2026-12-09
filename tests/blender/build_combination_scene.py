"""Build the six-stop combination-wheel overlay in an empty Blender scene.

Run by tests/test_blender_smoke.py with Blender's bundled Python:
  blender --background --factory-startup --python-exit-code 1 \
    --python tests/blender/build_combination_scene.py -- <output.blend>

Uses only repository data and a font shipped with Blender, so it needs no
private photographs, fonts or cached renders.
"""

import json
import sys
from pathlib import Path

import bpy

ROOT = Path(__file__).resolve().parents[2]
# Blender's bundled Python cannot see the editable install.
sys.path.insert(0, str(ROOT / "src"))
from terra_cantata.adapters.blender.combination_wheel import CombinationWheelOverlay
from terra_cantata.presentation.timeline.quarter_wheel import compile_wheel


def main():
    output = Path(sys.argv[sys.argv.index("--") + 1])
    project = json.loads((ROOT / "examples/alps-six-stops/project.json").read_text())
    theme = json.loads((ROOT / "presets/combination-wheel.v2.json").read_text())
    font = Path(bpy.utils.system_resource("DATAFILES", path="fonts")) / "Inter.woff2"
    fonts = {"serif": str(font), "sans": str(font)}

    plan = compile_wheel(project, theme)
    scene = bpy.context.scene
    scene.render.resolution_x, scene.render.resolution_y = plan.width, plan.height
    scene.render.fps, scene.render.fps_base = int(plan.fps), 1
    if plan.fps != int(plan.fps):
        raise ValueError(f"Smoke scene expects an integer frame rate, got {plan.fps}")
    scene.frame_start, scene.frame_end = 1, plan.frame_count

    CombinationWheelOverlay(scene, plan, theme, fonts).build().bake()
    scene.frame_set(1)
    bpy.ops.wm.save_as_mainfile(filepath=str(output))
    print("SMOKE_SCENE_BUILT", json.dumps({"frames": plan.frame_count, "output": str(output)}))


main()
