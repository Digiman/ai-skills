#!/usr/bin/env python3
"""Test the name rules in scripts/validate.py.

Every install path except the Claude plugin drops skills into one flat
directory, so a new name must carry the `digiman-` prefix. The four skills
released before 0.6.0 keep their plain names: renaming a published skill is a
breaking change for anyone who installed it, so the allowlist is permanent.
"""

from __future__ import annotations

import importlib.util
import sys
import tempfile
import unittest
from pathlib import Path

sys.dont_write_bytecode = True
SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "validate.py"
spec = importlib.util.spec_from_file_location("validate", SCRIPT)
validate = importlib.util.module_from_spec(spec)
spec.loader.exec_module(validate)


class NameTests(unittest.TestCase):
    def check(self, name: str, fm_name: str | None = None) -> list[str]:
        """Validate a skill directory called `name`, with `fm_name` in frontmatter."""
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp) / name
            d.mkdir()
            (d / "SKILL.md").write_text(
                f'---\nname: {fm_name or name}\ndescription: d\nlicense: MIT\n'
                f'metadata:\n  version: "0.1.0"\n---\n')
            return validate.parse_skill(d)

    def test_prefixed_new_skill_passes(self):
        self.assertEqual(self.check("digiman-image-generation"), [])

    def test_unprefixed_new_skill_fails(self):
        problems = self.check("image-generation")
        self.assertTrue(any("must start with 'digiman-'" in p for p in problems), problems)

    def test_bare_prefix_is_not_enough(self):
        problems = self.check("digiman")
        self.assertTrue(any("must start with 'digiman-'" in p for p in problems), problems)

    def test_released_plain_names_are_grandfathered(self):
        for name in sorted(validate.LEGACY_NAMES):
            self.assertEqual(self.check(name), [], name)

    def test_name_must_match_directory(self):
        problems = self.check("digiman-image-generation", "digiman-video-generation")
        self.assertTrue(any("does not match directory" in p for p in problems), problems)

    def test_legacy_list_matches_the_tree(self):
        # A stale entry would excuse a plain name that no longer exists, and a
        # missing one would fail a skill that is already installed elsewhere.
        skill_dirs, _ = validate.discover_skills()
        tree = {p.name for p in skill_dirs if not p.name.startswith(validate.PREFIX)}
        self.assertEqual(tree, set(validate.LEGACY_NAMES))


if __name__ == "__main__":
    unittest.main()
