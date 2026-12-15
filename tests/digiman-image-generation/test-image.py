#!/usr/bin/env python3
"""Decision-logic tests for the digiman-image-generation skill. No network calls."""
from __future__ import annotations

import argparse
import base64
import importlib.util
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CANDIDATES = (
    ROOT / "skills" / "media" / "digiman-image-generation" / "scripts",
    ROOT / ".agents" / "skills" / "digiman-image-generation" / "scripts",
)
SCRIPTS = next(path for path in CANDIDATES if path.is_dir())
sys.dont_write_bytecode = True
sys.path.insert(0, str(SCRIPTS))
SPEC = importlib.util.spec_from_file_location("image_skill", SCRIPTS / "image.py")
image = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(image)

# Keep the tests offline: endpoint limits are a live call in production.
image._endpoint_ref_limits = lambda model_id: []

GOOGLE = {
    "id": "google/gemini-2.5-flash-image",
    "supported_parameters": {
        "aspect_ratio": {"type": "enum", "values": ["1:1", "16:9", "9:16"]},
        "input_references": {"type": "range", "min": 0, "max": 3},
    },
    "input_modalities": [
        {
            "type": "image",
            "supported_inputs": {"references": {"type": "integer", "min": 0, "max": 3}},
        },
        {"type": "text"},
    ],
}

SEEDREAM = {
    "id": "bytedance-seed/seedream-5-0-flash",
    "supported_parameters": {
        "aspect_ratio": {"type": "enum", "values": ["16:9"]},
        "output_format": {"type": "enum", "values": ["png", "jpeg"]},
        "background": {"type": "enum", "values": ["auto", "transparent", "opaque"]},
    },
    "input_modalities": [{"type": "text"}],
}

JPEG_ONLY = {
    "id": "example/jpeg-only",
    "supported_parameters": {
        "aspect_ratio": {"type": "enum", "values": ["16:9"]},
        "output_format": {"type": "enum", "values": ["jpeg"]},
        "background": {"type": "enum", "values": ["auto", "transparent", "opaque"]},
    },
    "input_modalities": [{"type": "text"}],
}

PNG_MAGIC = b"\x89PNG\r\n\x1a\n" + b"\x00" * 8
JPEG_MAGIC = b"\xff\xd8\xff\xe0" + b"\x00" * 8


def make_args(**overrides) -> argparse.Namespace:
    values = {
        "prompt": "a test image",
        "prompt_file": None,
        "model": GOOGLE["id"],
        "aspect": None,
        "resolution": None,
        "background": None,
        "ref": [],
    }
    values.update(overrides)
    return argparse.Namespace(**values)


class ParamTests(unittest.TestCase):
    def test_default_is_used_when_supported(self):
        self.assertEqual(
            image._effective("aspect_ratio", None, "16:9", ["1:1", "16:9"]),
            "16:9",
        )

    def test_default_is_omitted_when_not_advertised(self):
        self.assertIsNone(image._effective("resolution", None, "1K", None))

    def test_explicit_value_must_be_advertised(self):
        with self.assertRaises(image.orx.MediaError):
            image._effective("aspect_ratio", "21:9", "16:9", ["1:1", "16:9"])

    def test_explicit_value_on_unadvertised_parameter(self):
        with self.assertRaises(image.orx.MediaError):
            image._effective("resolution", "1K", "1K", None)

    def test_ref_limit_from_model(self):
        self.assertEqual(image.ref_limit(GOOGLE, probe_endpoints=False), 3)


class PrepareTests(unittest.TestCase):
    def test_accepts_three_refs(self):
        with tempfile.TemporaryDirectory() as tmp:
            refs = []
            for index in range(3):
                path = Path(tmp) / f"ref{index}.png"
                path.write_bytes(b"x")
                refs.append(str(path))
            plan = image.prepare_request(make_args(ref=refs), [GOOGLE])
        self.assertEqual(len(plan["refs"]), 3)
        self.assertEqual(plan["ref_limit"], 3)
        self.assertEqual(plan["aspect"], "16:9")
        self.assertIsNone(plan["resolution"])

    def test_rejects_four_refs(self):
        with tempfile.TemporaryDirectory() as tmp:
            refs = []
            for index in range(4):
                path = Path(tmp) / f"ref{index}.png"
                path.write_bytes(b"x")
                refs.append(str(path))
            with self.assertRaises(image.orx.MediaError) as ctx:
                image.prepare_request(make_args(ref=refs), [GOOGLE])
        self.assertIn("at most 3", str(ctx.exception))
        self.assertIn("counts toward the limit", str(ctx.exception))

    def test_rejects_unsupported_aspect(self):
        with self.assertRaises(image.orx.MediaError):
            image.prepare_request(make_args(aspect="21:9"), [GOOGLE])

    def test_rejects_explicit_resolution(self):
        with self.assertRaises(image.orx.MediaError):
            image.prepare_request(make_args(resolution="1K"), [GOOGLE])

    def test_body_has_no_resolution_when_not_advertised(self):
        plan = image.prepare_request(make_args(), [GOOGLE])
        body = image.build_body(plan)
        self.assertEqual(body["response_format"], "b64_json")
        self.assertEqual(body["aspect_ratio"], "16:9")
        self.assertNotIn("resolution", body)
        self.assertNotIn("input_references", body)

    def test_missing_ref_file(self):
        with self.assertRaises(image.orx.MediaError):
            image.prepare_request(make_args(ref=["/no/such/file.png"]), [GOOGLE])


class FormatTests(unittest.TestCase):
    def test_sniff_image_format(self):
        self.assertEqual(image.sniff_image_format(PNG_MAGIC), "png")
        self.assertEqual(image.sniff_image_format(JPEG_MAGIC), "jpeg")
        self.assertIsNone(image.sniff_image_format(b"not an image"))

    def test_output_format_follows_file_extension(self):
        plan = image.prepare_request(
            make_args(model=SEEDREAM["id"], out="keyframe.png"), [SEEDREAM]
        )
        self.assertEqual(image.build_body(plan)["output_format"], "png")

    def test_transparent_background_forces_png(self):
        plan = image.prepare_request(
            make_args(
                model=SEEDREAM["id"], out="keyframe.jpg", background="transparent"
            ),
            [SEEDREAM],
        )
        body = image.build_body(plan)
        self.assertEqual(body["output_format"], "png")
        self.assertEqual(body["background"], "transparent")

    def test_transparent_rejected_when_model_cannot_emit_png(self):
        with self.assertRaises(image.orx.MediaError) as ctx:
            image.prepare_request(
                make_args(
                    model=JPEG_ONLY["id"], out="x.png", background="transparent"
                ),
                [JPEG_ONLY],
            )
        self.assertIn("needs PNG", str(ctx.exception))

    def test_no_output_format_when_model_does_not_advertise_it(self):
        plan = image.prepare_request(make_args(out="x.png"), [GOOGLE])
        self.assertNotIn("output_format", image.build_body(plan))

    def test_write_image_reports_the_real_format(self):
        # A model can answer with JPEG whatever the output is named.
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "x.png"
            payload = {"data": [{"b64_json": base64.b64encode(JPEG_MAGIC).decode()}]}
            size, image_format = image._write_image(payload, out)
            self.assertEqual(out.read_bytes(), JPEG_MAGIC)
        self.assertEqual(size, len(JPEG_MAGIC))
        self.assertEqual(image_format, "jpeg")


class ManifestTests(unittest.TestCase):
    def test_relative_paths(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            (base / "prompts").mkdir()
            (base / "prompts" / "s1.txt").write_text("prompt text", encoding="utf-8")
            (base / "refs").mkdir()
            (base / "refs" / "character.png").write_bytes(b"x")
            item = {
                "name": "s1",
                "prompt_file": "prompts/s1.txt",
                "refs": ["refs/character.png"],
                "out_dir": "keyframes",
            }
            spec = image._manifest_item(item, {}, base, 1)
        self.assertEqual(spec["prompt"], "prompt text")
        self.assertEqual(spec["out"], base / "keyframes" / "s1.png")
        self.assertEqual(spec["refs"], [base / "refs" / "character.png"])

    def test_missing_prompt(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(image.orx.MediaError):
                image._manifest_item({"name": "x"}, {}, Path(tmp), 1)

    def test_missing_out_and_name(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(image.orx.MediaError):
                image._manifest_item({"prompt": "x"}, {}, Path(tmp), 1)


def main() -> int:
    suite = unittest.defaultTestLoader.loadTestsFromModule(sys.modules[__name__])
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    return 0 if result.wasSuccessful() else 1


if __name__ == "__main__":
    raise SystemExit(main())
