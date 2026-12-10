"""Geographic seams, scene compilation and asset integrity without Blender."""

import copy
import json
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from build_weather_film import scene_ready, world_commands

from terra_cantata.atmosphere.seasons import STATES, evaluate_season
from terra_cantata.geography.assets import acquire, contained, digest
from terra_cantata.geography.cache import (
    geometry_input,
    validate_prepared_geometry,
    validate_route_sources,
)
from terra_cantata.geography.surface import Globe, lod_state, triangles_sample
from terra_cantata.scene.plan import compile_scene
from terra_cantata.scene.render_size import parse_resolution, with_render


class SurfaceTests(unittest.TestCase):
    def test_geographic_anchor_and_radius(self):
        globe = Globe({"radius": 160, "anchor_lon": 10.85, "anchor_lat": 46.125})
        np.testing.assert_allclose(globe.xyz(10.85, 46.125), [0, 0, 0], atol=1e-5)
        points = globe.xyz(np.array([-180, 0, 180]), np.array([0, 45, 0]))
        np.testing.assert_allclose(np.linalg.norm(points - globe.center, axis=1), 160, atol=1e-4)

    def test_sampling_respects_triangle_diagonal_not_bilinear_smoothing(self):
        grid = np.array([[[0.0, 0, 0], [1, 0, 0]], [[0, 1, 0], [1, 1, 1]]])
        points, normals = triangles_sample(grid, [0.25, 0.75], [0.75, 0.25])
        np.testing.assert_allclose(points, [[0.25, 0.75, 0.25], [0.75, 0.25, 0.25]])
        np.testing.assert_allclose(np.linalg.norm(normals, axis=1), 1)
        np.testing.assert_allclose(triangles_sample(grid, 0.5, 0.5)[0], [0.5, 0.5, 0.5])

    def test_exaggeration_preserves_base_sphere_and_underwater_relief(self):
        globe = Globe({"radius": 160, "anchor_lon": 0, "anchor_lat": 0})
        original = globe.xyz(np.array([0, 0, 0]), np.array([0, 0, 0]), np.array([160, 162, 159]))
        scaled = globe.rescale(original, 2, 1)
        np.testing.assert_allclose(
            np.linalg.norm(scaled - globe.center, axis=1), [160, 161, 159], atol=1e-5
        )

    def test_lod_boundary_starts_on_parent_and_finishes_on_detail(self):
        levels = [
            {"level": 0},
            {"level": 1, "altitude_transition": [100, 50]},
            {"level": 2, "altitude_transition": [20, 10]},
        ]
        self.assertEqual(lod_state(levels, 101), (0, 0))
        self.assertEqual(lod_state(levels, 100), (1, 0))
        self.assertEqual(lod_state(levels, 50), (1, 1))
        self.assertEqual(lod_state(levels, 20), (2, 0))
        self.assertEqual(lod_state(levels, 10), (2, 1))


class ScenePlanTests(unittest.TestCase):
    def setUp(self):
        self.project = json.loads((ROOT / "examples/alps-six-stops/project.json").read_text())
        self.preset = json.loads((ROOT / "presets/world/alps-world.v1.json").read_text())

    def test_baseline_cues_and_season_match_independent_reference(self):
        plan = compile_scene(self.project, self.preset)
        baseline = json.loads((ROOT / "examples/alps-six-stops/expected-cues.json").read_text())
        self.assertEqual(plan["frame_count"], 1056)
        self.assertEqual(plan["closing_start"], 40)
        for stop in plan["stops"]:
            for cue in ("travel_start", "arrival", "photo_start", "photo_end", "clip_end"):
                self.assertAlmostEqual(stop[cue], baseline["clips"][stop["clip_id"]][cue])
        self.assertEqual(plan["season_track"]["transitions"][0]["start"], 27.5)
        self.assertEqual(plan["season_track"]["transitions"][0]["end"], 30.5)

    def test_edited_duration_recomputes_later_cues_and_season_anchors(self):
        before = copy.deepcopy(self.project)
        self.project["sequence"]["clips"][0]["timing"]["photo_seconds"] += 1
        plan = compile_scene(self.project, self.preset)
        self.assertEqual(plan["closing_start"], 41)
        self.assertEqual(plan["frame_count"], 1080)
        self.assertEqual(plan["season_track"]["transitions"][0]["start"], 28.5)
        self.assertEqual(before["sequence"]["clips"][0]["timing"]["photo_seconds"], 2.8)

    def test_test_render_changes_only_size_and_samples(self):
        plan = compile_scene(self.project, self.preset)
        quick = with_render(plan, parse_resolution("960x540"), 8)
        self.assertEqual((quick["resolution"], quick["render"]["samples"]), ([960, 540], 8))
        self.assertEqual(plan, compile_scene(self.project, self.preset))
        rest = {k: v for k, v in quick.items() if k not in ("resolution", "render")}
        self.assertEqual(rest, {k: v for k, v in plan.items() if k not in ("resolution", "render")})
        self.assertEqual(with_render(plan), plan)
        for bad in ("961x540", "8x8", "960"):
            with self.assertRaises(ValueError):
                parse_resolution(bad)

    def test_single_stop_does_not_depend_on_six_element_arrays(self):
        self.project["sequence"]["clips"] = self.project["sequence"]["clips"][:1]
        self.project["sequence"]["season_track"]["transitions"] = []
        plan = compile_scene(self.project, self.preset)
        self.assertEqual(len(plan["stops"]), 1)
        self.assertEqual(len(plan["focus_regions"]), 1)
        self.assertEqual(plan["focus_regions"][0]["stops"], [0])

    def test_geometry_cache_can_survive_retiming_but_rejects_moved_coordinates(self):
        plan = compile_scene(self.project, self.preset)
        prepared = {"scene_geometry_input": geometry_input(plan)}
        self.project["sequence"]["clips"][0]["timing"]["photo_seconds"] += 1
        validate_prepared_geometry(compile_scene(self.project, self.preset), prepared)
        self.project["places"][0]["longitude"] += 0.1
        with self.assertRaisesRegex(ValueError, "coordinates"):
            validate_prepared_geometry(compile_scene(self.project, self.preset), prepared)
        with self.assertRaises(ValueError):
            validate_prepared_geometry(plan, {})

    def test_legacy_cache_identity_is_pinned_and_road_sources_match_itinerary(self):
        plan = compile_scene(self.project, self.preset)
        reference = json.loads((ROOT / "presets/world/assets.v1.json").read_text())[
            "prepared_geometry"
        ]
        validate_prepared_geometry(plan, {}, reference)
        roads = json.loads((ROOT / "data/alps/production-v11/route-sources.json").read_text())[
            "sources"
        ]
        validate_route_sources(plan, roads)
        moved = copy.deepcopy(plan)
        moved["stops"][0]["lon"] += 0.1
        with self.assertRaisesRegex(ValueError, "endpoints"):
            validate_route_sources(moved, roads)
        with self.assertRaisesRegex(ValueError, "count"):
            validate_route_sources(plan, roads[:-1])

    def test_unknown_region_fails_before_constructing_a_wrong_surface(self):
        world = self.project["world"]
        world["focus_regions"] = world["focus_regions"][:1]
        with self.assertRaisesRegex(ValueError, "focus region"):
            compile_scene(self.project, self.preset)

    def test_other_alps_places_get_automatic_focus_regions(self):
        del self.project["world"]
        extra = [
            ("chamonix", "Chamonix", 6.8694, 45.9237),
            ("zermatt", "Zermatt", 7.7491, 46.0207),
            ("interlaken", "Interlaken", 7.8632, 46.6863),
            ("bled", "Bled", 14.1146, 46.3683),
        ]
        for pid, name, lon, lat in extra:
            self.project["places"].append(
                {"id": pid, "name": name, "country": "CH", "longitude": lon, "latitude": lat}
            )
            self.project["visits"].append(
                {**self.project["visits"][0], "id": "visit-" + pid, "place_id": pid}
            )
            self.project["sequence"]["clips"].append(
                {
                    **self.project["sequence"]["clips"][0],
                    "id": "clip-" + pid,
                    "visit_id": "visit-" + pid,
                }
            )
        plan = compile_scene(self.project, self.preset)
        regions = plan["focus_regions"]
        self.assertEqual(sorted(i for r in regions for i in r["stops"]), list(range(10)))
        for a in regions:
            for b in regions:
                if a is not b:
                    w1, s1, e1, n1 = a["bounds"]
                    w2, s2, e2, n2 = b["bounds"]
                    self.assertFalse(w1 < e2 and w2 < e1 and s1 < n2 and s2 < n1)
        for stop in plan["stops"]:
            (owner,) = [r for r in regions if stop["id"] in r["place_ids"]]
            w, s, e, n = owner["bounds"]
            self.assertTrue(w < stop["lon"] < e and s < stop["lat"] < n)

    def test_places_outside_the_terrain_are_rejected(self):
        del self.project["world"]
        self.project["places"][0]["longitude"] = 2.35
        with self.assertRaisesRegex(ValueError, "coverage"):
            compile_scene(self.project, self.preset)

    def test_routes_reuse_bundled_roads_and_fall_back_to_direct_lines(self):
        import tempfile

        from terra_cantata.geography.routes import resolve_routes

        plan = compile_scene(self.project, self.preset)
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            store = root / "assets/production-v11"
            store.mkdir(parents=True)
            bundled = ROOT / "data/alps/production-v11"
            for f in bundled.glob("road*.json"):
                (store / f.name).write_bytes(f.read_bytes())
            (store / "route-sources.json").write_bytes(
                (bundled / "route-sources.json").read_bytes()
            )
            legs = resolve_routes(root, plan["stops"], root / "assets/itineraries/x")
            self.assertEqual({leg["source"] for leg in legs}, {"osrm_bundled"})
            self.assertEqual(
                (root / "assets/itineraries/x/road-0.json").read_bytes(),
                (bundled / "road-0.json").read_bytes(),
            )
            moved = copy.deepcopy(plan["stops"])
            moved[1]["lon"] += 0.5
            legs = resolve_routes(root, moved, root / "assets/itineraries/y")
            self.assertEqual(
                [leg["source"] for leg in legs][:3], ["direct", "direct", "osrm_bundled"]
            )
            road = json.loads((root / "assets/itineraries/y/road-0.json").read_text())
            line = road["routes"][0]["geometry"]["coordinates"]
            self.assertEqual(line[0], [moved[0]["lon"], moved[0]["lat"]])
            self.assertAlmostEqual(line[-1][0], moved[1]["lon"], places=5)

    def test_all_four_seasons_and_continuous_interpolation(self):
        for season, state in STATES.items():
            self.assertEqual(evaluate_season({"initial": season, "transitions": []}, 5), state)
        track = {
            "initial": "winter",
            "transitions": [{"from": "winter", "to": "spring", "start": 1, "end": 3}],
        }
        middle = evaluate_season(track, 2)
        self.assertEqual(middle.atlas_mix, 0.5)
        self.assertEqual(middle.snowline, (650 + 2500) / 2)
        self.assertEqual(evaluate_season(track, 3), STATES["spring"])

    def test_reversed_and_disconnected_seasons_are_rejected(self):
        for change in [
            {"from": "winter", "to": "spring", "start": 3, "end": 1},
            {"from": "summer", "to": "spring", "start": 1, "end": 3},
        ]:
            with self.assertRaises(ValueError):
                evaluate_season({"initial": "winter", "transitions": [change]}, 10)


class GeographicAssetsTests(unittest.TestCase):
    def test_traversal_and_symlink_escape_are_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "cache"
            root.mkdir()
            with self.assertRaises(ValueError):
                contained(root, "../outside")
            (root / "link").symlink_to(Path(tmp))
            with self.assertRaises(ValueError):
                contained(root, "link/outside")

    def test_verified_import_and_corrupt_cache_never_overwrite(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp) / "repo"
            repo.mkdir()
            source = repo / "source.json"
            source.write_text("{}")
            cache = Path(tmp) / "cache"
            item = {
                "path": "assets/source.json",
                "kind": "source",
                "bundled": "source.json",
                "sha256": digest(source),
                "bytes": 2,
            }
            manifest = {"files": [item]}
            self.assertEqual(acquire(manifest, cache, repo)[0]["status"], "imported")
            self.assertEqual(acquire(manifest, cache, repo)[0]["status"], "reused")
            (cache / item["path"]).write_text("changed")
            with self.assertRaisesRegex(ValueError, "differs"):
                acquire(manifest, cache, repo)
            self.assertEqual((cache / item["path"]).read_text(), "changed")

    def test_manifest_contains_no_personal_media_and_bundles_are_verified(self):
        manifest = json.loads((ROOT / "presets/world/assets.v1.json").read_text())
        paths = [a["path"] for a in manifest["files"]]
        self.assertEqual(len(paths), len(set(paths)))
        self.assertFalse(any("/personal/" in p or p.endswith((".blend", ".mp4")) for p in paths))
        for item in manifest["files"]:
            if item.get("bundled"):
                self.assertEqual(digest(ROOT / item["bundled"]), item["sha256"])
            elif item["kind"] == "source":
                self.assertTrue(item["url"].startswith("https://"))

    def test_world_builder_starts_empty_then_loads_its_own_scene_for_rendering(self):
        commands = world_commands(Path("/input/world.json"), Path("/output"))
        self.assertFalse(any(a.endswith(".blend") for a in commands[0]))
        self.assertIn("/output/world.blend", commands[1])
        self.assertTrue(all("--python-exit-code" in c for c in commands))
        self.assertFalse(scene_ready(Path("/missing/scene.json"), Path("/missing/inputs.json")))


if __name__ == "__main__":
    unittest.main()
