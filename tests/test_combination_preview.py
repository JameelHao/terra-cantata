"""Optional pixel checks for the user's fixed-year regression and panel crop."""
import json
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from terra_cantata.presentation.timeline.quarter_wheel import compile_wheel


class CombinationPreviewTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        try:
            from terra_cantata.adapters.preview.combination_wheel import CombinationPreview
        except ImportError:
            raise unittest.SkipTest("Install the package (pip install -e .) for pixel checks")
        bindings = ROOT / ".local/presentation-fonts.json"
        if not bindings.is_file():
            raise unittest.SkipTest("Local font bindings are required for pixel checks")
        fonts = json.loads(bindings.read_text())
        if not all(Path(path).expanduser().is_file() for path in fonts.values()):
            raise unittest.SkipTest("Local font files are unavailable")
        project = json.loads((ROOT / "examples/alps-six-stops/project.json").read_text())
        theme = json.loads((ROOT / "presets/combination-wheel.v2.json").read_text())
        cls.renderer = CombinationPreview(compile_wheel(project, theme), theme, fonts)

    def test_year_pixels_stay_identical_while_quarter_rotates(self):
        frames = [self.renderer.render(frame) for frame in range(714, 734)]
        years = {image.crop((104, 110, 331, 222)).tobytes() for image in frames}
        quarters = {image.crop((440, 110, 493, 222)).tobytes() for image in frames}
        self.assertEqual(len(years), 1)
        self.assertGreater(len(quarters), 10)

    def test_cross_year_keeps_202_fixed_while_the_last_digit_rotates(self):
        frames = [self.renderer.render(frame) for frame in (294, 300, 303, 307, 312)]
        fixed = {image.crop((104, 110, 273, 222)).tobytes() for image in frames}
        changed = {image.crop((278, 110, 331, 222)).tobytes() for image in frames}
        self.assertEqual(len(fixed), 1)
        self.assertGreater(len(changed), 2)

    def test_travel_collapses_empty_caption_region(self):
        traveling = self.renderer.render(720)
        arrived = self.renderer.render(775)
        self.assertEqual(traveling.getpixel((200, 340))[3], 0)
        self.assertGreater(arrived.getpixel((200, 340))[3], 240)

    def test_render_can_seek_backwards_without_retaining_later_glyphs(self):
        expected = self.renderer.render(723).tobytes()
        self.renderer.render(775)
        self.renderer.render(303)
        self.assertEqual(self.renderer.render(723).tobytes(), expected)


if __name__ == "__main__":
    unittest.main()
