#!/usr/bin/env python3
"""Decision logic of the asset pipeline: where files go, what gets fetched, what
is recorded in the cache.

The network is stubbed out: a test that downloads 17 MB is a test that fails
when the network does. What is checked here is the part that decides things --
paths, plans, and the manifest.

Tests live at the repo root rather than inside the skill folder: both `npx
skills` and `apm install` copy a skill folder whole, so anything under
skills/<category>/<name>/ ships to every consumer.
"""

from __future__ import annotations

import importlib.util
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

REPO_ROOT = Path(__file__).resolve().parents[2]
SCRIPT = REPO_ROOT / "skills" / "media" / "blender" / "scripts" / "bkit" / "assets.py"

sys.dont_write_bytecode = True
spec = importlib.util.spec_from_file_location("bkit_assets", SCRIPT)
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)


HDRI_FILES = {
    "hdri": {
        "1k": {"hdr": {"url": "https://dl.polyhaven.org/a/studio_1k.hdr", "size": 100, "md5": "h1"}},
        "2k": {"hdr": {"url": "https://dl.polyhaven.org/a/studio_2k.hdr", "size": 200, "md5": "h2"}},
    },
    "colorchart": {"1k": {"hdr": {"url": "https://dl.polyhaven.org/a/cc_1k.hdr", "size": 10, "md5": "c1"}}},
}

TEXTURE_FILES = {
    "Diffuse": {"2k": {"jpg": {"url": "https://dl.polyhaven.org/t/diff_2k.jpg", "size": 11, "md5": "d2"},
                       "png": {"url": "https://dl.polyhaven.org/t/diff_2k.png", "size": 22, "md5": "d2p"}}},
    "arm": {"2k": {"jpg": {"url": "https://dl.polyhaven.org/t/arm_2k.jpg", "size": 33, "md5": "a2"}}},
    "nor_gl": {"2k": {"jpg": {"url": "https://dl.polyhaven.org/t/nor_2k.jpg", "size": 44, "md5": "n2"}}},
    "Rough": {"2k": {"jpg": {"url": "https://dl.polyhaven.org/t/rough_2k.jpg", "size": 55, "md5": "r2"}}},
}

MODEL_FILES = {
    "gltf": {
        "1k": {"gltf": {
            "url": "https://dl.polyhaven.org/m/sofa_1k.gltf", "size": 4, "md5": "g1",
            "include": {"textures/sofa_diff.jpg": {"url": "https://dl.polyhaven.org/m/sofa_diff.jpg",
                                                    "size": 5, "md5": "s1"}},
        }},
    },
}


class CachePaths(unittest.TestCase):
    def test_default_cache_is_under_the_home_cache(self):
        with mock.patch.dict(os.environ, {}, clear=True), \
                mock.patch.object(Path, "home", return_value=Path("/home/tester")):
            self.assertEqual(mod.cache_dir(), Path("/home/tester/.cache/blender-kit"))

    def test_env_var_overrides_the_cache(self):
        with mock.patch.dict(os.environ, {"BLENDER_KIT_CACHE": "/tmp/kit"}, clear=True):
            self.assertEqual(mod.cache_dir(), Path("/tmp/kit"))

    def test_explicit_root_wins_over_the_env_var(self):
        with mock.patch.dict(os.environ, {"BLENDER_KIT_CACHE": "/tmp/kit"}, clear=True):
            self.assertEqual(mod.cache_dir("/tmp/other"), Path("/tmp/other"))

    def test_asset_path_layout(self):
        self.assertEqual(
            mod.file_path("hdri", "studio_small_08", "2k", "studio_small_08_2k.hdr", "/c"),
            Path("/c/hdri/studio_small_08/2k/studio_small_08_2k.hdr"))

    def test_unknown_type_is_rejected(self):
        with self.assertRaises(ValueError):
            mod.asset_dir("sound", "x", "2k", "/c")

    def test_unknown_resolution_is_rejected(self):
        with self.assertRaises(ValueError):
            mod.plan("hdri", "studio_small_08", "16k")


class Plans(unittest.TestCase):
    def test_hdri_plan_is_one_file(self):
        with mock.patch.object(mod, "fetch_json", return_value=HDRI_FILES):
            plan = mod.plan("hdri", "studio_small_08", "2k")
        self.assertEqual(len(plan), 1)
        self.assertEqual(plan[0]["filename"], "studio_2k.hdr")
        self.assertEqual(plan[0]["md5"], "h2")

    def test_texture_plan_picks_the_requested_maps(self):
        with mock.patch.object(mod, "fetch_json", return_value=TEXTURE_FILES):
            plan = mod.plan("texture", "laminate_floor_02", "2k", ["Diffuse", "arm"])
        self.assertEqual([entry["filename"] for entry in plan], ["diff_2k.jpg", "arm_2k.jpg"])

    def test_texture_plan_prefers_jpg_over_png(self):
        with mock.patch.object(mod, "fetch_json", return_value=TEXTURE_FILES):
            plan = mod.plan("texture", "x", "2k", ["Diffuse"])
        self.assertEqual(plan[0]["filename"], "diff_2k.jpg")

    def test_texture_plan_skips_maps_that_do_not_exist(self):
        with mock.patch.object(mod, "fetch_json", return_value=TEXTURE_FILES):
            plan = mod.plan("texture", "x", "2k", ["Diffuse", "nonexistent"])
        self.assertEqual(len(plan), 1)

    def test_texture_plan_fails_when_no_map_matches(self):
        with mock.patch.object(mod, "fetch_json", return_value=TEXTURE_FILES):
            with self.assertRaises(ValueError):
                mod.plan("texture", "x", "2k", ["nonexistent"])

    def test_model_plan_includes_the_textures(self):
        with mock.patch.object(mod, "fetch_json", return_value=MODEL_FILES):
            plan = mod.plan("model", "sofa_02", "1k")
        self.assertEqual(len(plan), 2)
        self.assertEqual(plan[0]["filename"], "sofa_1k.gltf")
        self.assertEqual(plan[1]["filename"], "textures/sofa_diff.jpg")


class Downloads(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)

    def _payload(self, entry):
        """Bytes whose md5 matches the stubbed checksum."""
        return b"x"

    def test_download_writes_the_files(self):
        with mock.patch.object(mod, "fetch_json", return_value=HDRI_FILES), \
                mock.patch.object(mod, "checksum", return_value="h2"), \
                mock.patch.object(mod.urllib.request, "urlopen") as urlopen:
            urlopen.return_value.__enter__.return_value.read.return_value = b"x"
            files = mod.download("hdri", "studio_small_08", "2k", root=self.root)
        self.assertEqual(len(files), 1)
        self.assertTrue(files[0].is_file())
        self.assertEqual(files[0].name, "studio_2k.hdr")

    def test_download_skips_a_file_that_is_already_there(self):
        target = mod.file_path("hdri", "studio_small_08", "2k", "studio_2k.hdr", self.root)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(b"x")

        with mock.patch.object(mod, "fetch_json", return_value=HDRI_FILES), \
                mock.patch.object(mod, "checksum", return_value="h2"), \
                mock.patch.object(mod.urllib.request, "urlopen") as urlopen:
            files = mod.download("hdri", "studio_small_08", "2k", root=self.root)
        urlopen.assert_not_called()
        self.assertEqual(len(files), 1)

    def test_download_refuses_a_checksum_mismatch(self):
        with mock.patch.object(mod, "fetch_json", return_value=HDRI_FILES), \
                mock.patch.object(mod, "checksum", return_value="wrong"), \
                mock.patch.object(mod.urllib.request, "urlopen") as urlopen:
            urlopen.return_value.__enter__.return_value.read.return_value = b"x"
            with self.assertRaises(RuntimeError):
                mod.download("hdri", "studio_small_08", "2k", root=self.root)

    def test_download_records_the_asset_in_the_manifest(self):
        with mock.patch.object(mod, "fetch_json", return_value=HDRI_FILES), \
                mock.patch.object(mod, "checksum", return_value="h2"), \
                mock.patch.object(mod.urllib.request, "urlopen") as urlopen:
            urlopen.return_value.__enter__.return_value.read.return_value = b"x"
            mod.download("hdri", "studio_small_08", "2k", root=self.root)

        manifest = json.loads(mod.manifest_path(self.root).read_text())
        self.assertIn("hdri/studio_small_08/2k", manifest)
        self.assertIn("files", manifest["hdri/studio_small_08/2k"])

    def test_installed_lists_what_was_fetched(self):
        with mock.patch.object(mod, "fetch_json", return_value=HDRI_FILES), \
                mock.patch.object(mod, "checksum", return_value="h2"), \
                mock.patch.object(mod.urllib.request, "urlopen") as urlopen:
            urlopen.return_value.__enter__.return_value.read.return_value = b"x"
            mod.download("hdri", "studio_small_08", "2k", root=self.root)
        self.assertEqual(mod.installed(root=self.root), ["hdri/studio_small_08/2k"])
        self.assertEqual(mod.installed("texture", root=self.root), [])

    def test_installed_on_an_empty_cache(self):
        self.assertEqual(mod.installed(root=self.root), [])

    def test_cache_stats_count_assets_and_their_bytes(self):
        with mock.patch.object(mod, "fetch_json", return_value=HDRI_FILES), \
                mock.patch.object(mod, "checksum", return_value="h2"), \
                mock.patch.object(mod.urllib.request, "urlopen") as urlopen:
            urlopen.return_value.__enter__.return_value.read.return_value = b"12345"
            mod.download("hdri", "studio_small_08", "2k", root=self.root)
        self.assertEqual(mod.cache_stats(root=self.root), (1, 5))
        self.assertEqual(mod.cache_stats("texture", root=self.root), (0, 0))

    def test_cache_stats_count_the_files_inside_a_model(self):
        # A model is a folder with a textures/ folder inside it, not one file.
        textures = mod.asset_dir("model", "sofa_02", "1k", self.root) / "textures"
        textures.mkdir(parents=True)
        (textures.parent / "sofa.gltf").write_bytes(b"1234")
        (textures / "diff.jpg").write_bytes(b"12345678")
        self.assertEqual(mod.cache_stats(root=self.root), (1, 12))

    def test_cache_stats_on_an_empty_cache(self):
        self.assertEqual(mod.cache_stats(root=self.root), (0, 0))

    def test_a_catalogue_file_and_an_unknown_folder_are_not_assets(self):
        mod.cache_dir(self.root).mkdir(parents=True, exist_ok=True)
        (mod.cache_dir(self.root) / "catalogue-hdris.json").write_bytes(b"{}{}{}{}{}")
        (mod.cache_dir(self.root) / "other" / "x" / "2k").mkdir(parents=True)
        self.assertEqual(mod.installed(root=self.root), [])
        self.assertEqual(mod.cache_stats(root=self.root), (0, 0))


class Search(unittest.TestCase):
    CATALOGUE = {
        "studio_small_08": {"name": "Studio Small 08", "categories": ["studio", "indoor"],
                            "tags": ["soft"], "download_count": 602422, "date_published": 1633564800},
        "kloppenheim_02": {"name": "Kloppenheim 02", "categories": ["outdoor", "night"],
                           "tags": [], "download_count": 591240, "date_published": 1600000000},
    }

    def test_search_sorts_by_popularity(self):
        with mock.patch.object(mod, "fetch_json", return_value=self.CATALOGUE):
            found = mod.search("hdri", order="popular", root="/tmp/empty")
        self.assertEqual([item["id"] for item in found], ["studio_small_08", "kloppenheim_02"])

    def test_search_sorts_by_date(self):
        with mock.patch.object(mod, "fetch_json", return_value=self.CATALOGUE):
            found = mod.search("hdri", order="new", root="/tmp/empty")
        self.assertEqual([item["id"] for item in found], ["studio_small_08", "kloppenheim_02"])

    def test_search_filters_by_category(self):
        with mock.patch.object(mod, "fetch_json", return_value=self.CATALOGUE):
            found = mod.search("hdri", category="night", root="/tmp/empty")
        self.assertEqual([item["id"] for item in found], ["kloppenheim_02"])

    def test_search_limits_the_result(self):
        with mock.patch.object(mod, "fetch_json", return_value=self.CATALOGUE):
            found = mod.search("hdri", limit=1, root="/tmp/empty")
        self.assertEqual(len(found), 1)

    def test_search_uses_the_cached_catalogue_the_second_time(self):
        with tempfile.TemporaryDirectory() as tmp:
            with mock.patch.object(mod, "fetch_json", return_value=self.CATALOGUE):
                mod.search("hdri", root=tmp)
                self.assertTrue(mod.cache_dir(tmp).joinpath("catalogue-hdris.json").is_file())

            with mock.patch.object(mod, "fetch_json", side_effect=AssertionError("network used")):
                found = mod.search("hdri", root=tmp)
            self.assertEqual(len(found), 2)

    def test_search_rejects_an_unknown_type(self):
        with self.assertRaises(ValueError):
            mod.search("sound")


if __name__ == "__main__":
    unittest.main()
