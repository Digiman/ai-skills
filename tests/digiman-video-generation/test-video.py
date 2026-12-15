#!/usr/bin/env python3
"""Decision-logic tests for the digiman-video-generation skill. No network calls."""
from __future__ import annotations

import importlib.util
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CANDIDATES = (
    ROOT / "skills" / "media" / "digiman-video-generation" / "scripts",
    ROOT / ".agents" / "skills" / "digiman-video-generation" / "scripts",
)
SCRIPTS = next(path for path in CANDIDATES if path.is_dir())
sys.dont_write_bytecode = True
sys.path.insert(0, str(SCRIPTS))
SPEC = importlib.util.spec_from_file_location("video_skill", SCRIPTS / "video.py")
video = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(video)

WAN = {
    "id": "alibaba/wan-3.0",
    "supported_durations": list(range(2, 31)),
    "supported_resolutions": ["480p", "720p", "1080p"],
    "supported_aspect_ratios": ["16:9", "9:16", "1:1"],
    "supported_frame_images": ["first_frame", "last_frame"],
    "supported_tasks": None,
    "generate_audio": True,
    "seed": False,
    "pricing_skus": {
        "duration_seconds_480p": "0.05",
        "duration_seconds_720p": "0.1",
        "duration_seconds_1080p": "0.2",
    },
    "input_modalities": [
        {
            "type": "image",
            "supported_inputs": {
                "role": {"type": "enum", "values": ["first_frame", "last_frame"]}
            },
        }
    ],
}

VEO = {
    "id": "google/veo-3.1-lite",
    "supported_durations": [4, 6, 8],
    "supported_resolutions": ["720p", "1080p"],
    "supported_aspect_ratios": ["16:9", "9:16"],
    "supported_frame_images": ["first_frame", "last_frame"],
    "supported_tasks": None,
    "generate_audio": True,
    "seed": False,
    "pricing_skus": {
        "duration_seconds_with_audio_720p": "0.05",
        "duration_seconds_without_audio_720p": "0.03",
        "duration_seconds_with_audio": "0.08",
        "duration_seconds_without_audio": "0.05",
    },
    "input_modalities": [
        {
            "type": "image",
            "supported_inputs": {
                "role": {"type": "enum", "values": ["first_frame", "last_frame"]}
            },
        }
    ],
}

SEEDANCE = {
    "id": "bytedance/seedance-2.0-mini",
    "supported_durations": list(range(4, 16)),
    "supported_resolutions": ["480p", "720p"],
    "supported_aspect_ratios": ["16:9", "9:16"],
    "supported_frame_images": ["first_frame", "last_frame"],
    "supported_tasks": None,
    "generate_audio": True,
    "seed": False,
    "pricing_skus": {"video_tokens": "0.0000035"},
}

GROK = {
    "id": "x-ai/grok-imagine-video-1.5-lite",
    "supported_durations": list(range(1, 16)),
    "supported_resolutions": ["480p", "720p", "1080p"],
    "supported_aspect_ratios": ["16:9", "9:16"],
    "supported_frame_images": ["first_frame"],
    "supported_tasks": None,
    "generate_audio": True,
    "seed": False,
    "pricing_skus": {
        "cents_per_video_output_second_480p": "2",
        "cents_per_video_output_second_720p": "3",
        "cents_per_image_input": "1",
    },
}

HAILUO = {
    "id": "minimax/hailuo-2.3",
    "supported_durations": [6, 10],
    "supported_resolutions": ["1080p"],
    "supported_aspect_ratios": ["16:9"],
    "supported_frame_images": ["first_frame"],
    "supported_tasks": None,
    "generate_audio": False,
    "seed": False,
    "pricing_skus": {"duration_seconds": "0.0817"},
}

FLUX_EDIT = {
    "id": "black-forest-labs/flux-video-edit",
    "supported_durations": None,
    "supported_resolutions": [],
    "supported_aspect_ratios": [],
    "supported_frame_images": [],
    "supported_tasks": ["edit"],
    "generate_audio": False,
    "seed": False,
    "pricing_skus": {"cents_per_second_output": "3"},
}

TEXT_ONLY = {
    "id": "example/text-only",
    "supported_durations": [4],
    "supported_resolutions": ["720p"],
    "supported_aspect_ratios": ["16:9"],
    "supported_frame_images": [],
    "supported_tasks": None,
    "generate_audio": False,
    "seed": False,
    "pricing_skus": {"duration_seconds_720p": "0.1"},
    "input_modalities": [{"type": "text"}],
}

MISCHIEF = {
    "id": "tbc/mischief-1",
    "supported_durations": [3, 5],
    "supported_resolutions": ["480p", "720p"],
    "supported_aspect_ratios": ["16:9"],
    "supported_frame_images": ["first_frame"],
    "supported_tasks": None,
    "generate_audio": False,
    "seed": True,
    "required_input_modalities": ["text", "image"],
    "pricing_skus": {"cents_per_video_output_second_480p": "0.5"},
    "input_modalities": [
        {
            "type": "image",
            "supported_inputs": {
                "role": {"type": "enum", "values": ["first_frame"]}
            },
        }
    ],
}

VIDEO_REQUIRED = {
    "id": "example/video-upscale",
    "supported_durations": None,
    "supported_resolutions": ["720p"],
    "supported_aspect_ratios": ["16:9"],
    "supported_frame_images": [],
    "supported_tasks": None,
    "generate_audio": False,
    "seed": False,
    "required_input_modalities": ["video"],
    "pricing_skus": {"cents_per_second_output": "3"},
}

OMNI = {
    "id": "google/gemini-omni-1.1-flash",
    "supported_durations": list(range(3, 11)),
    "supported_resolutions": ["360p", "720p", "1080p", "4K"],
    "supported_aspect_ratios": ["16:9"],
    "supported_frame_images": ["first_frame", "last_frame"],
    "supported_tasks": ["generate", "edit", "extend"],
    "generate_audio": True,
    "seed": True,
    "pricing_skus": {
        "duration_seconds_with_audio": "0.104256",
        "duration_seconds_with_audio_360p": "0.023172",
        "duration_seconds_with_audio_720p": "0.069504",
    },
}


def make_plan(model: dict, **overrides) -> dict:
    params = {
        "prompt": "test prompt",
        "duration": 4,
        "aspect": None,
        "resolution": None,
        "size": None,
        "quality": None,
        "audio": None,
        "seed": None,
        "first_frame": None,
        "last_frame": None,
        "refs": [],
        "task": None,
        "previous_job_id": None,
    }
    params.update(overrides)
    return video.resolve_video(model, **params)


class PricingTests(unittest.TestCase):
    def test_wan_per_second(self):
        estimate = video.estimate_usd(WAN, 4, "720p", "16:9", None, None, None, 0)
        self.assertAlmostEqual(estimate["total_usd"], 0.4)
        self.assertFalse(estimate["approx"])
        self.assertEqual(estimate["key"], "duration_seconds_720p")

    def test_veo_audio_prices(self):
        with_audio = video.estimate_usd(VEO, 4, "720p", "16:9", None, None, True, 0)
        without = video.estimate_usd(VEO, 4, "720p", "16:9", None, None, False, 0)
        self.assertAlmostEqual(with_audio["total_usd"], 0.2)
        self.assertAlmostEqual(without["total_usd"], 0.12)

    def test_veo_default_prefers_audio_price(self):
        estimate = video.estimate_usd(VEO, 4, "720p", "16:9", None, None, None, 0)
        self.assertEqual(estimate["key"], "duration_seconds_with_audio_720p")

    def test_seedance_token_estimate(self):
        tokens = video.estimate_tokens("720p", "16:9", None, 4)
        self.assertEqual(tokens, 86400)
        estimate = video.estimate_usd(
            SEEDANCE, 4, "720p", "16:9", None, None, None, 0
        )
        self.assertAlmostEqual(estimate["total_usd"], 0.3024)
        self.assertTrue(estimate["approx"])
        self.assertEqual(estimate["key"], "video_tokens")

    def test_resolution_sku_beats_generic_price(self):
        # 360p is not a common resolution: its SKU must still win over the
        # generic per-second price, which is 4.5x higher.
        cheap = video.estimate_usd(OMNI, 3, "360p", "16:9", None, None, True, 0)
        base = video.estimate_usd(OMNI, 3, "720p", "16:9", None, None, True, 0)
        self.assertEqual(cheap["key"], "duration_seconds_with_audio_360p")
        self.assertAlmostEqual(cheap["base_usd"], 0.069516)
        self.assertAlmostEqual(base["base_usd"], 0.208512)

    def test_grok_input_image(self):
        estimate = video.estimate_usd(GROK, 3, "480p", "16:9", None, None, None, 1)
        self.assertAlmostEqual(estimate["base_usd"], 0.06)
        self.assertAlmostEqual(estimate["input_usd"], 0.01)
        self.assertAlmostEqual(estimate["total_usd"], 0.07)

    def test_unknown_price(self):
        model = dict(WAN, pricing_skus={})
        self.assertIsNone(video.estimate_usd(model, 4, "720p", "16:9"))


class ValidationTests(unittest.TestCase):
    def test_wan_valid(self):
        plan = make_plan(WAN, duration=10, resolution="1080p", audio=True)
        self.assertEqual(plan["resolution"], "1080p")
        self.assertAlmostEqual(plan["estimate"]["total_usd"], 2.0)

    def test_veo_rejects_five_seconds(self):
        with self.assertRaises(video.orx.MediaError) as ctx:
            make_plan(VEO, duration=5)
        self.assertIn("supported: 4, 6, 8", str(ctx.exception))

    def test_last_frame_requires_first(self):
        with self.assertRaises(video.orx.MediaError):
            make_plan(WAN, last_frame="missing.png")

    def test_audio_on_silent_model(self):
        with self.assertRaises(video.orx.MediaError) as ctx:
            make_plan(HAILUO, duration=6, resolution="1080p", audio=True)
        self.assertIn("does not generate audio", str(ctx.exception))

    def test_extend_unsupported(self):
        with self.assertRaises(video.orx.MediaError) as ctx:
            make_plan(
                FLUX_EDIT, duration=4, task="extend", previous_job_id="job-1"
            )
        self.assertIn("does not support task", str(ctx.exception))

    def test_size_and_aspect_conflict(self):
        with self.assertRaises(video.orx.MediaError) as ctx:
            make_plan(WAN, duration=4, size="854x480", aspect="16:9")
        self.assertIn("either --size or --aspect", str(ctx.exception))

    def test_extend_allows_empty_prompt(self):
        plan = make_plan(
            WAN, prompt="", duration=4, task="extend", previous_job_id="job-1"
        )
        self.assertEqual(plan["task"], "extend")
        self.assertEqual(plan["prompt"], "")

    def test_text_only_model_rejects_refs(self):
        with tempfile.NamedTemporaryFile(suffix=".png") as tmp:
            with self.assertRaises(video.orx.MediaError) as ctx:
                make_plan(TEXT_ONLY, refs=[tmp.name])
        self.assertIn("does not accept reference images", str(ctx.exception))

    def test_unknown_ref_limit_is_allowed(self):
        with tempfile.NamedTemporaryFile(suffix=".png") as tmp:
            plan = make_plan(WAN, refs=[tmp.name])
        self.assertEqual(len(plan["refs"]), 1)

    def test_image_required_model_rejects_text_only(self):
        with self.assertRaises(video.orx.MediaError) as ctx:
            make_plan(MISCHIEF, duration=3, resolution="480p")
        self.assertIn("requires an image input", str(ctx.exception))

    def test_image_required_model_accepts_first_frame(self):
        with tempfile.NamedTemporaryFile(suffix=".png") as tmp:
            plan = make_plan(
                MISCHIEF, duration=3, resolution="480p", first_frame=tmp.name
            )
        self.assertEqual(plan["input_images"], 1)

    def test_video_required_model_is_rejected(self):
        with self.assertRaises(video.orx.MediaError) as ctx:
            make_plan(VIDEO_REQUIRED, duration=4)
        self.assertIn("requires video input", str(ctx.exception))

    def test_estimate_path_skips_required_inputs(self):
        plan = make_plan(
            MISCHIEF, duration=3, resolution="480p", check_inputs=False
        )
        self.assertAlmostEqual(plan["estimate"]["total_usd"], 0.015)


class RequestTests(unittest.TestCase):
    def test_extend_omits_frame_geometry(self):
        plan = make_plan(WAN, task="extend", previous_job_id="job-1")
        self.assertIsNone(plan["aspect"])
        body = video.build_video_body(plan)
        self.assertEqual(body["task"], "extend")
        self.assertEqual(body["previous_job_id"], "job-1")
        self.assertNotIn("aspect_ratio", body)
        self.assertNotIn("size", body)

    def test_extend_rejects_explicit_aspect(self):
        with self.assertRaises(video.orx.MediaError) as ctx:
            make_plan(
                WAN, task="extend", previous_job_id="job-1", aspect="16:9"
            )
        self.assertIn("inherits the frame", str(ctx.exception))

    def test_generate_sends_aspect_ratio(self):
        body = video.build_video_body(make_plan(WAN))
        self.assertEqual(body["aspect_ratio"], "16:9")
        self.assertNotIn("task", body)


class FormattingTests(unittest.TestCase):
    def test_condense_ranges(self):
        self.assertEqual(video.condense_numbers([2, 3, 4, 5, 30]), "2-5, 30")
        self.assertEqual(video.condense_numbers([4, 6, 8]), "4, 6, 8")

    def test_xfade_offsets(self):
        offsets, total = video.xfade_offsets([4.0, 4.0, 4.0], 0.6)
        self.assertEqual([round(value, 3) for value in offsets], [3.4, 6.8])
        self.assertAlmostEqual(total, 10.8)

    def test_xfade_longer_than_clip(self):
        with self.assertRaises(video.orx.MediaError):
            video.xfade_offsets([1.0, 2.0], 1.0)

    def test_parse_size(self):
        self.assertEqual(video.parse_size("1280x720"), (1280, 720))
        with self.assertRaises(video.orx.MediaError):
            video.parse_size("720p")

    def test_token_estimate_uses_requested_short_side(self):
        # 640x360 * 24 fps * 1 s / 1024, then 1366x768
        self.assertEqual(video.estimate_tokens("360p", "16:9", None, 1), 5400)
        self.assertEqual(video.estimate_tokens("768p", "16:9", None, 1), 24588)


def main() -> int:
    suite = unittest.defaultTestLoader.loadTestsFromModule(sys.modules[__name__])
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    return 0 if result.wasSuccessful() else 1


if __name__ == "__main__":
    raise SystemExit(main())
