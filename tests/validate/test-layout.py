#!/usr/bin/env python3
"""Test the category layout rules and Claude manifest paths in validate.py.

Skills live at skills/<category>/<name>/SKILL.md with a fixed set of category
folders. The category is repo layout only: the leaf directory is still the
skill name, and two categories cannot hold the same leaf name because every
install path is flat.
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


class LayoutTests(unittest.TestCase):
    def discover(self, rels: list[str]):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for rel in rels:
                (root / rel).mkdir(parents=True)
            dirs, problems = validate.discover_skills(root)
            found = sorted(d.relative_to(root).as_posix() for d in dirs)
            return found, problems

    def test_grouped_skills_pass(self):
        found, problems = self.discover(["development/alpha", "media/beta"])
        self.assertEqual(found, ["development/alpha", "media/beta"])
        self.assertEqual(problems, [])

    def test_flat_skill_is_rejected(self):
        _, problems = self.discover(["alpha"])
        self.assertTrue(any("unknown category 'alpha'" in p for p in problems), problems)

    def test_unknown_category_is_rejected(self):
        _, problems = self.discover(["misc/alpha"])
        self.assertTrue(any("unknown category 'misc'" in p for p in problems), problems)

    def test_empty_category_is_rejected(self):
        _, problems = self.discover(["development"])
        self.assertTrue(any("category 'development' is empty" in p for p in problems), problems)

    def test_skill_file_directly_in_category_is_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "development").mkdir()
            (root / "development" / "SKILL.md").write_text("x")
            _, problems = validate.discover_skills(root)
        self.assertTrue(any("not a skill directory" in p for p in problems), problems)

    def test_duplicate_leaf_name_across_categories_is_rejected(self):
        _, problems = self.discover(["development/alpha", "media/alpha"])
        self.assertTrue(any("duplicate skill name 'alpha'" in p for p in problems), problems)

    def test_manifest_paths_must_match_category_folders(self):
        expected = ["./skills/development", "./skills/media"]
        self.assertEqual(
            validate._check_skill_paths(
                "skills", ["./skills/development/", "./skills/media/"], expected),
            [])
        missing = validate._check_skill_paths("skills", ["./skills/development/"], expected)
        self.assertTrue(any("missing ./skills/media" in p for p in missing), missing)
        extra = validate._check_skill_paths("skills", ["./skills/"], expected)
        self.assertTrue(any("unexpected ./skills" in p for p in extra), extra)
        duplicated = validate._check_skill_paths(
            "skills", ["./skills/development/", "./skills/development/", "./skills/media/"],
            expected)
        self.assertTrue(any("more than once" in p for p in duplicated), duplicated)

    def test_repo_tree_is_grouped_into_known_categories(self):
        dirs, problems = validate.discover_skills()
        self.assertEqual(problems, [])
        self.assertTrue(dirs)
        self.assertEqual(
            validate.expected_skill_paths(),
            [f"./skills/{category}" for category in validate.CATEGORIES])


if __name__ == "__main__":
    unittest.main()
