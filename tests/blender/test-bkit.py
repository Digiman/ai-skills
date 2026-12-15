#!/usr/bin/env python3
"""Decision logic of the blender skill's bkit helpers, against synthetic input.

The helpers that touch bpy are not exercised here: they need a running Blender,
and rendering a scene covers them. What is tested is the logic that decides
things -- frame ranges, preset merging, which GPU to use, which ffmpeg command
to build -- because a machine with one GPU and no audio file would otherwise
never run those paths.

Tests live at the repo root rather than inside the skill folder: both `npx
skills` and `apm install` copy a skill folder whole, so anything under
skills/<category>/<name>/ ships to every consumer.
"""

from __future__ import annotations

import contextlib
import io
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

REPO_ROOT = Path(__file__).resolve().parents[2]
SCRIPTS = REPO_ROOT / "skills" / "media" / "blender" / "scripts"

# Importing bkit from the skill folder would otherwise write __pycache__ next
# to it, inside the skill, and that ships to every consumer.
sys.dont_write_bytecode = True
sys.path.insert(0, str(SCRIPTS))

from bkit import args as bkargs  # noqa: E402
from bkit import blender, devices, presets, video  # noqa: E402


class FrameParsing(unittest.TestCase):
    def test_single_frame_is_a_range_of_one(self):
        self.assertEqual(presets.parse_frames("12"), (12, 12))

    def test_range(self):
        self.assertEqual(presets.parse_frames("1-48"), (1, 48))

    def test_surrounding_whitespace_is_ignored(self):
        self.assertEqual(presets.parse_frames(" 1 - 48 "), (1, 48))

    def test_reversed_range_is_rejected(self):
        with self.assertRaises(ValueError):
            presets.parse_frames("48-1")

    def test_non_integers_are_rejected(self):
        for text in ("", "a-b", "1.5", "1-", "-3", "1,2", "1-48:2"):
            with self.subTest(text=text), self.assertRaises(ValueError):
                presets.parse_frames(text)


class ResParsing(unittest.TestCase):
    def test_lowercase_and_uppercase_x(self):
        self.assertEqual(presets.parse_res("1920x1080"), (1920, 1080))
        self.assertEqual(presets.parse_res("1920X1080"), (1920, 1080))

    def test_zero_and_garbage_are_rejected(self):
        for text in ("0x1080", "1920x0", "1920", "axb", "", "1920*1080"):
            with self.subTest(text=text), self.assertRaises(ValueError):
                presets.parse_res(text)


class PresetResolve(unittest.TestCase):
    def test_preset_defaults(self):
        self.assertEqual(
            presets.resolve("anim"),
            {"engine": "cycles", "res": (1280, 720), "samples": 64, "adaptive_threshold": 0.02},
        )

    def test_overrides_win(self):
        out = presets.resolve("final", res="640x360", samples=8, engine="eevee",
                              view_transform="Standard")
        self.assertEqual(out["res"], (640, 360))
        self.assertEqual(out["samples"], 8)
        self.assertEqual(out["engine"], "eevee")
        self.assertEqual(out["view_transform"], "Standard")
        self.assertEqual(out["adaptive_threshold"], 0.01)

    def test_tuple_resolution_is_accepted(self):
        self.assertEqual(presets.resolve("draft", res=(800, 600))["res"], (800, 600))

    def test_unknown_preset_is_rejected(self):
        with self.assertRaises(ValueError):
            presets.resolve("ultra")

    def test_bad_overrides_are_rejected(self):
        cases = [
            {"samples": 0},
            {"engine": "workbench"},
            {"view_transform": "sRGB"},
            {"adaptive_threshold": 0},
            {"adaptive_threshold": 2},
            {"res": (0, 100)},
        ]
        for overrides in cases:
            with self.subTest(overrides=overrides), self.assertRaises(ValueError):
                presets.resolve("draft", **overrides)

    def test_resolving_does_not_mutate_the_preset(self):
        presets.resolve("draft", samples=999)
        self.assertEqual(presets.PRESETS["draft"]["samples"], 32)


class DeviceChoice(unittest.TestCase):
    def test_metal_gpu_is_chosen(self):
        listings = {"METAL": [("Apple M4 Pro", "CPU"), ("Apple M4 Pro (GPU)", "METAL")]}
        self.assertEqual(devices.choose(listings), ("METAL", ["Apple M4 Pro (GPU)"]))

    def test_no_gpu_falls_back_to_cpu(self):
        listings = {"METAL": [("Apple M4 Pro", "CPU")]}
        self.assertEqual(devices.choose(listings), ("NONE", []))

    def test_empty_listings_fall_back_to_cpu(self):
        self.assertEqual(devices.choose({}), ("NONE", []))

    def test_backend_order_decides(self):
        listings = {
            "METAL": [("gpu-a", "METAL")],
            "OPTIX": [("gpu-b", "OPTIX")],
        }
        self.assertEqual(devices.choose(listings)[0], "METAL")
        self.assertEqual(devices.choose(listings, preferred=("OPTIX", "METAL"))[0], "OPTIX")

    def test_every_device_of_the_backend_is_enabled(self):
        listings = {"CUDA": [("a", "CUDA"), ("b", "CUDA"), ("cpu", "CPU")]}
        self.assertEqual(devices.choose(listings), ("CUDA", ["a", "b"]))

    def test_a_backend_reports_only_its_own_devices(self):
        # Cycles keeps listing the CPU under every backend; a device whose type
        # is not the backend being tried must not count as a GPU.
        listings = {"OPTIX": [("cpu", "CPU")], "METAL": [("gpu", "METAL")]}
        self.assertEqual(devices.choose(listings), ("METAL", ["gpu"]))


class FindBlender(unittest.TestCase):
    def test_env_override_wins(self):
        with tempfile.TemporaryDirectory() as tmp:
            binary = Path(tmp) / "blender"
            binary.write_text("")
            with mock.patch.dict(os.environ, {"BLENDER_BIN": str(binary)}):
                self.assertEqual(blender.find_blender(), str(binary))

    def test_missing_env_override_is_an_error_not_a_fallback(self):
        with tempfile.TemporaryDirectory() as tmp:
            app = Path(tmp) / "Blender"
            app.write_text("")
            with mock.patch.dict(os.environ, {"BLENDER_BIN": "/nonexistent/blender"}), \
                    mock.patch.object(blender, "MAC_APP", str(app)):
                self.assertIsNone(blender.find_blender())

    def test_mac_app_is_used_when_present(self):
        with tempfile.TemporaryDirectory() as tmp:
            app = Path(tmp) / "Blender"
            app.write_text("")
            with mock.patch.dict(os.environ, {}, clear=True), \
                    mock.patch.object(blender, "MAC_APP", str(app)):
                self.assertEqual(blender.find_blender(), str(app))

    def test_path_is_the_last_resort(self):
        with mock.patch.dict(os.environ, {}, clear=True), \
                mock.patch.object(blender, "MAC_APP", "/nonexistent/Blender"), \
                mock.patch.object(blender.shutil, "which", return_value="/usr/bin/blender"):
            self.assertEqual(blender.find_blender(), "/usr/bin/blender")

    def test_nothing_found(self):
        with mock.patch.dict(os.environ, {}, clear=True), \
                mock.patch.object(blender, "MAC_APP", "/nonexistent/Blender"), \
                mock.patch.object(blender.shutil, "which", return_value=None):
            self.assertIsNone(blender.find_blender())

    def _version_of(self, stdout):
        done = subprocess.CompletedProcess(args=[], returncode=0, stdout=stdout, stderr="")
        with mock.patch.object(blender.subprocess, "run", return_value=done):
            return blender.version("/path/to/blender")

    def test_version_parsing(self):
        self.assertEqual(self._version_of("Blender 5.3.1\n\tbuild date: 2026-12-08\n"), (5, 3, 1))
        self.assertEqual(self._version_of("Blender 4.2.0"), (4, 2, 0))
        self.assertEqual(self._version_of("Blender 5.0"), (5, 0, 0))

    def test_unparseable_version(self):
        self.assertIsNone(self._version_of("not blender"))

    def test_binary_that_cannot_run(self):
        with mock.patch.object(blender.subprocess, "run", side_effect=OSError("nope")):
            self.assertIsNone(blender.version("/path/to/blender"))


class VideoCommands(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.frames = Path(tmp.name)
        for i in range(1, 11):
            (self.frames / f"frame_{i:04d}.png").write_bytes(b"")
        (self.frames / "still_f0001.png").write_bytes(b"")

        self.calls = []

        def record(cmd, **kwargs):
            self.calls.append((cmd, kwargs))

        which = mock.patch.object(video.shutil, "which", return_value="/opt/homebrew/bin/ffmpeg")
        run = mock.patch.object(video.subprocess, "run", side_effect=record)
        which.start()
        run.start()
        self.addCleanup(which.stop)
        self.addCleanup(run.stop)

    def test_encode_command(self):
        out = self.frames / "clip.mp4"
        video.encode(self.frames, out, fps=30, crf=20)
        cmd, kwargs = self.calls[0]
        self.assertEqual(kwargs, {"check": True})
        self.assertEqual(cmd[0], "/opt/homebrew/bin/ffmpeg")
        self.assertIn(str(self.frames / "frame_%04d.png"), cmd)
        self.assertEqual(cmd[cmd.index("-framerate") + 1], "30")
        self.assertEqual(cmd[cmd.index("-crf") + 1], "20")
        self.assertIn("libx264", cmd)
        self.assertIn("yuv420p", cmd)
        self.assertIn("+faststart", cmd)
        self.assertEqual(cmd[-1], str(out))
        self.assertNotIn("-c:a", cmd)

    def test_encode_with_audio_muxes_and_trims(self):
        video.encode(self.frames, self.frames / "clip.mp4", audio=self.frames / "music.wav")
        cmd, _ = self.calls[0]
        self.assertEqual(cmd.count("-i"), 2)
        self.assertIn(str(self.frames / "music.wav"), cmd)
        self.assertEqual(cmd[cmd.index("-c:a") + 1], "aac")
        self.assertIn("-shortest", cmd)

    def test_encode_rejects_a_missing_or_empty_directory(self):
        with self.assertRaises(FileNotFoundError):
            video.encode(self.frames / "nope", self.frames / "clip.mp4")
        with tempfile.TemporaryDirectory() as empty:
            with self.assertRaises(FileNotFoundError):
                video.encode(empty, self.frames / "clip.mp4")

    def test_encode_rejects_frames_that_do_not_match_the_pattern(self):
        with self.assertRaises(FileNotFoundError):
            video.encode(self.frames, self.frames / "clip.mp4", pattern="shot_%04d.png")

    def test_contact_sheet_grid(self):
        video.contact_sheet(self.frames, self.frames / "sheet.jpg", cols=4, every=2)
        cmd, _ = self.calls[0]
        # 10 frames, every 2nd -> 5 tiles; 4 columns -> 2 rows.
        self.assertEqual(
            cmd[cmd.index("-vf") + 1],
            "select='not(mod(n\\,2))',scale=480:-1,tile=4x2",
        )
        self.assertEqual(cmd[cmd.index("-frames:v") + 1], "1")

    def _graph(self, call):
        cmd = call[0]
        return cmd[cmd.index("-vf") + 1]

    def test_contact_sheet_rounds_the_last_row_up(self):
        # 10 frames, every 3rd -> 4 tiles; 4 columns -> 1 row.
        video.contact_sheet(self.frames, self.frames / "sheet.jpg", cols=4, every=3)
        self.assertIn("tile=4x1", self._graph(self.calls[0]))
        # 10 frames, every 1st -> 10 tiles; 3 columns -> 4 rows.
        video.contact_sheet(self.frames, self.frames / "sheet.jpg", cols=3)
        self.assertIn("tile=3x4", self._graph(self.calls[1]))

    def test_contact_sheet_rejects_nonsense_sizes(self):
        for kwargs in ({"cols": 0}, {"every": 0}, {"width": 0}):
            with self.subTest(kwargs=kwargs), self.assertRaises(ValueError):
                video.contact_sheet(self.frames, self.frames / "sheet.jpg", **kwargs)

    def test_custom_pattern(self):
        (self.frames / "shot_007.png").write_bytes(b"")
        video.encode(self.frames, self.frames / "clip.mp4", pattern="shot_%03d.png")
        self.assertIn(str(self.frames / "shot_%03d.png"), self.calls[0][0])

    def test_encode_without_a_grade_adds_no_filter(self):
        video.encode(self.frames, self.frames / "clip.mp4")
        self.assertNotIn("-vf", self.calls[0][0])

    def test_encode_grade_sits_between_the_inputs_and_the_file(self):
        video.encode(self.frames, self.frames / "clip.mp4", audio=self.frames / "music.wav",
                     grade="film")
        cmd = self.calls[0][0]
        self.assertEqual(cmd.count("-i"), 2)
        self.assertLess(max(i for i, part in enumerate(cmd) if part == "-i"), cmd.index("-vf"))
        self.assertLess(cmd.index("-vf"), len(cmd) - 1)
        self.assertEqual(cmd[cmd.index("-vf") + 1], video.grade_filters("film"))

    def test_grade_image_command(self):
        source = self.frames / "still_f0001.png"
        video.grade_image(source, self.frames / "graded.png", "bloom")
        cmd, kwargs = self.calls[0]
        self.assertEqual(kwargs, {"check": True})
        self.assertEqual(cmd[cmd.index("-i") + 1], str(source))
        self.assertEqual(cmd[cmd.index("-vf") + 1], video.grade_filters("bloom"))
        self.assertEqual(cmd[cmd.index("-frames:v") + 1], "1")
        self.assertEqual(cmd[-1], str(self.frames / "graded.png"))

    def test_grade_image_refuses_a_missing_file(self):
        with self.assertRaises(FileNotFoundError):
            video.grade_image(self.frames / "nope.png", self.frames / "graded.png", "film")


def _label_flow(graph):
    """Count the chains ffmpeg's -vf can feed and take from, and list dangling labels.

    Returns (chains with no input label, chains with no output label, labels
    that are filled or used but not both). A graph works as a plain -vf when
    the first two counts are 1 and the list is empty.
    """
    fed = handed_on = 0
    filled, used = {}, {}
    for chain in graph.split(";"):
        head = re.match(r"^((?:\[\w+\])*)(.*)$", chain)
        # The split is taken as early as the rest of the chain allows, so the
        # second group holds every trailing label, or none.
        tail = re.match(r"^(.*?)((?:\[\w+\])*)$", head.group(2))
        inputs = re.findall(r"\[(\w+)\]", head.group(1))
        outputs = re.findall(r"\[(\w+)\]", tail.group(2))
        fed += not inputs
        handed_on += not outputs
        for name in inputs:
            used[name] = used.get(name, 0) + 1
        for name in outputs:
            filled[name] = filled.get(name, 0) + 1
    dangling = sorted(name for name in set(filled) | set(used) if filled.get(name) != used.get(name))
    return fed, handed_on, dangling


class GradeGraphs(unittest.TestCase):
    """What the grade graphs are made of, short of running them."""

    def test_no_grade_is_no_filter(self):
        self.assertIsNone(video.grade_filters(None))

    def test_unknown_grade_is_rejected(self):
        with self.assertRaises(ValueError):
            video.grade_filters("teal")

    def test_every_stage_runs_in_planar_rgb(self):
        # eq works in YUV and turns neutral greys green; a split whose halves
        # end up in different formats blends them into purple.
        for grade in video.GRADES:
            graph = video.grade_filters(grade)
            with self.subTest(grade=grade):
                self.assertNotIn("eq=", graph)
                self.assertTrue(graph.startswith("format=gbrp,"))
                for chain in graph.split(";")[1:]:
                    self.assertRegex(chain, r"^\[(s\d+|glow|base)\]")

    def test_clean_is_contrast_saturation_and_vignette(self):
        graph = video.grade_filters("clean")
        self.assertIn("curves=all='0/0", graph)
        self.assertIn("hue=s=", graph)
        self.assertIn("vignette=", graph)
        self.assertNotIn("split", graph)
        self.assertNotIn("noise", graph)

    def test_bloom_blurs_the_highlights_and_screens_them_back(self):
        graph = video.grade_filters("bloom")
        self.assertIn("split=2[base][glow]", graph)
        self.assertIn("gblur", graph)
        self.assertIn("blend=all_mode=screen", graph)
        self.assertNotIn("noise", graph)
        self.assertNotIn("vignette", graph)
        # A preset with no contrast step has only the highlight threshold curve.
        self.assertEqual(graph.count("curves="), 1)

    def test_film_has_every_stage(self):
        graph = video.grade_filters("film")
        for part in ("split=2", "gblur", "screen", "curves=all='0/0", "hue=s=", "vignette=", "noise="):
            self.assertIn(part, graph)

    def test_the_graph_takes_one_input_and_leaves_one_output(self):
        # ffmpeg accepts a multi-chain graph as -vf only when the frame feeds
        # exactly one chain, exactly one chain hands the frame on, and every
        # label in between is filled once and used once.
        for grade in video.GRADES:
            with self.subTest(grade=grade):
                fed, handed_on, dangling = _label_flow(video.grade_filters(grade))
                self.assertEqual((fed, handed_on), (1, 1))
                self.assertEqual(dangling, [])

    def test_a_broken_graph_is_reported_by_the_same_check(self):
        # The check above is only worth having if it sees a missing label.
        self.assertNotEqual(_label_flow("split=2[a][b];[a]null")[2], [])
        self.assertEqual(_label_flow("format=gbrp,split=2[a][b];[b]null[c];[a][c]blend=all_mode=screen")[0:2], (1, 1))

    def test_contrast_curve_is_pivoted_on_mid_grey(self):
        # ffmpeg curves take points as input/output, so the slope on each side
        # of the pivot has to be the same.
        points = [tuple(float(n) for n in point.split("/"))
                  for point in video._contrast_curve(1.1).split(" ")]
        self.assertIn((0.5, 0.5), points)
        below = (points[2][1] - points[1][1]) / (points[2][0] - points[1][0])
        above = (points[5][1] - points[4][1]) / (points[5][0] - points[4][0])
        self.assertAlmostEqual(below, 1.1, places=2)
        self.assertAlmostEqual(above, 1.1, places=2)


@unittest.skipUnless(shutil.which("ffmpeg"), "ffmpeg is not installed")
class GradesThroughFfmpeg(unittest.TestCase):
    """Run every grade through the real encoder on flat colours.

    The tests above cannot see what ffmpeg does with the graph. This one
    caught two faults that only showed in the picture: greys coming out green
    by two levels, and the whole frame coming out purple.
    """

    FFMPEG = shutil.which("ffmpeg")

    def _pixels(self, graph, colour, size=64):
        done = subprocess.run(
            [self.FFMPEG, "-loglevel", "error", "-f", "lavfi", "-i",
             f"color=c={colour}:s={size}x{size}:r=24:d=0.125", "-vf", graph,
             "-frames:v", "3", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
            capture_output=True, check=True)
        self.assertEqual(len(done.stdout) % 3, 0)
        return done.stdout

    def _mean(self, graph, colour):
        data = self._pixels(graph, colour)
        count = len(data) // 3
        return [sum(data[channel::3]) / count for channel in range(3)]

    def test_neutral_greys_stay_neutral(self):
        for grade in video.GRADES:
            for colour in ("0x404040", "0x808080", "0xC0C0C0"):
                means = self._mean(video.grade_filters(grade), colour)
                with self.subTest(grade=grade, colour=colour):
                    self.assertLess(max(means) - min(means), 1.0, means)

    def test_a_primary_colour_does_not_pick_up_a_cast(self):
        for grade in video.GRADES:
            data = self._pixels(video.grade_filters(grade), "0xFF0000")
            count = len(data) // 3
            means = [sum(data[channel::3]) / count for channel in range(3)]
            with self.subTest(grade=grade):
                self.assertLess(abs(means[1] - means[2]), 1.0, means)
                # Vignetting darkens most of a 64x64 frame, so only "still red".
                self.assertGreater(means[0], 150.0, means)

    def test_bloom_leaves_what_is_below_the_threshold_alone(self):
        graph = video.grade_filters("bloom")
        dark = self._mean(graph, "0x404040")
        self.assertAlmostEqual(dark[0], 64.0, delta=1.0)

    def test_grade_image_writes_the_still(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / "in.png"
            subprocess.run([self.FFMPEG, "-loglevel", "error", "-y", "-f", "lavfi", "-i",
                            "testsrc2=size=64x64:rate=24:duration=0.05", "-frames:v", "1", str(source)],
                           check=True)
            for grade in video.GRADES:
                out = Path(tmp) / f"{grade}.png"
                video.grade_image(source, out, grade)
                with self.subTest(grade=grade):
                    self.assertGreater(out.stat().st_size, 0)


class MissingFfmpeg(unittest.TestCase):
    def test_both_commands_refuse_without_ffmpeg(self):
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "frame_0001.png").write_bytes(b"")
            with mock.patch.object(video.shutil, "which", return_value=None):
                with self.assertRaises(RuntimeError):
                    video.encode(tmp, Path(tmp) / "clip.mp4")
                with self.assertRaises(RuntimeError):
                    video.contact_sheet(tmp, Path(tmp) / "sheet.jpg")


class SceneArgs(unittest.TestCase):
    def test_defaults(self):
        parsed = bkargs.scene_args([])
        self.assertEqual(parsed.frames, (1, 1))
        self.assertEqual(parsed.preset, "draft")
        self.assertEqual(parsed.out, "renders")
        self.assertIsNone(parsed.save_blend)
        self.assertEqual(parsed.render, presets.resolve("draft"))
        self.assertEqual(parsed.extra, [])

    def test_flags(self):
        parsed = bkargs.scene_args([
            "--frames", "1-48", "--preset", "anim", "--res", "640x360", "--samples", "8",
            "--engine", "eevee", "--view", "Standard", "--out", "renders/shot",
            "--save-blend", "shot.blend",
        ])
        self.assertEqual(parsed.frames, (1, 48))
        self.assertEqual(parsed.out, "renders/shot")
        self.assertEqual(parsed.save_blend, "shot.blend")
        self.assertEqual(parsed.render, {
            "engine": "eevee", "res": (640, 360), "samples": 8,
            "adaptive_threshold": 0.02, "view_transform": "Standard",
        })

    def test_unknown_flags_are_kept_for_the_scene(self):
        parsed = bkargs.scene_args(["--frames", "3", "--seed", "7", "--fast"])
        self.assertEqual(parsed.frames, (3, 3))
        self.assertEqual(parsed.extra, ["--seed", "7", "--fast"])

    def test_bad_frames_exit_instead_of_rendering(self):
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            bkargs.scene_args(["--frames", "48-1"])

    def test_reads_blender_command_line(self):
        with mock.patch.object(sys, "argv", ["blender", "-b", "-P", "scene.py", "--", "--frames", "5"]):
            self.assertEqual(bkargs.scene_args().frames, (5, 5))
        with mock.patch.object(sys, "argv", ["blender", "-b", "-P", "scene.py"]):
            self.assertEqual(bkargs.scene_args().frames, (1, 1))


if __name__ == "__main__":
    unittest.main()
