"""Build a real Blender scene from repository data and check its baked motion.

Runs when a `blender` executable is available (override with TERRA_CANTATA_BLENDER)
and is skipped otherwise, e.g. in CI. Set TERRA_CANTATA_SKIP_BLENDER=1 to skip it
locally. It needs no private photographs, fonts or cached renders.
"""

import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def blender_executable():
    if os.environ.get("TERRA_CANTATA_SKIP_BLENDER") == "1":
        return None
    return os.environ.get("TERRA_CANTATA_BLENDER") or shutil.which("blender")


def run_blender(*args, timeout=600):
    result = subprocess.run(
        [blender_executable(), "--background", *args],
        capture_output=True,
        text=True,
        timeout=timeout,
    )
    return result, result.stdout + result.stderr


@unittest.skipUnless(blender_executable(), "Blender not found or TERRA_CANTATA_SKIP_BLENDER=1")
class BlenderCombinationWheelSmokeTest(unittest.TestCase):
    def test_baked_drums_move_independently(self):
        with tempfile.TemporaryDirectory() as directory:
            scene = Path(directory) / "combination.blend"
            result, log = run_blender(
                "--factory-startup",
                "--python-exit-code",
                "1",
                "--python",
                str(ROOT / "tests/blender/build_combination_scene.py"),
                "--",
                str(scene),
            )
            self.assertEqual(result.returncode, 0, log[-4000:])
            self.assertIn("SMOKE_SCENE_BUILT", log)
            self.assertTrue(scene.is_file())

            result, log = run_blender(
                str(scene),
                "--python-exit-code",
                "1",
                "--python",
                str(ROOT / "tools/check_combination_scene.py"),
            )
            self.assertEqual(result.returncode, 0, log[-4000:])
            self.assertIn('COMBINATION_SCENE_CHECK {"status": "passed"', log)


if __name__ == "__main__":
    unittest.main()
