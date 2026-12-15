#!/usr/bin/env python3
"""Check every skill in skills/<category>/<name>/ against the Agent Skills spec.

Validates the parts of the spec that can be checked mechanically: frontmatter
required fields, name constraints, directory-name match, and the recommended
SKILL.md size.

Also enforces the packaging constraints that only bite at distribution time.
`npx skills` and `apm install` both copy a skill folder whole, and APM rejects
bundles containing symlinks or non-ASCII frontmatter, so those are errors here
rather than a failed install for a consumer. Exits non-zero if any skill fails.
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

try:
    import yaml
except ImportError:
    print("needs PyYAML: pip3 install pyyaml", file=sys.stderr)
    sys.exit(2)

REPO_ROOT = Path(__file__).resolve().parent.parent
SKILLS_DIR = REPO_ROOT / "skills"
# Categories are the folder taxonomy under skills/. The list is closed: the
# category folder is repo layout only, never part of a skill's install name.
# Add a category here together with its path in both .claude-plugin manifests.
CATEGORIES = ("development", "engineering", "media")
MANIFEST = REPO_ROOT / "apm.yml"
LICENSE_FILE = REPO_ROOT / "LICENSE"
MAX_NAME = 64
MAX_DESCRIPTION = 1024
MAX_COMPATIBILITY = 500
MAX_SKILL_MD_LINES = 500
NAME_RE = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")
# Every install path except the Claude plugin drops skills into one flat
# directory, so a new name has to stand on its own: `digiman-image-generation`,
# not `image-generation`. The four skills released before 0.6.0 keep their
# plain names, because renaming a published skill breaks the install identity
# of anyone who already has it. Add to this set only for a skill that shipped.
PREFIX = "digiman-"
LEGACY_NAMES = {
    "azure-devops-pullrequests",
    "azure-devops-workitems",
    "blender",
    "dotnet-versions",
}
ALLOWED_FRONTMATTER = {"name", "description", "license", "compatibility", "metadata", "allowed-tools"}
# APM refuses to deploy non-ASCII frontmatter, so a non-ASCII value is an error
# here rather than a blocked install for every consumer.
ASCII_RE = re.compile(r"^[\x00-\x7f]*$")
# Directories that only matter to this repo. Anything else under a skill folder
# is shipped to consumers, so these must stay at the repo root. __pycache__
# counts because running the tests writes bytecode next to the script it loads.
REPO_ONLY_SKILL_SUBDIRS = {"tests", "__pycache__"}
TEXT_SUFFIXES = {".py", ".sh", ".md", ".json", ".yaml", ".yml", ".txt"}


def discover_skills(skills_dir: Path | None = None) -> tuple[list[Path], list[str]]:
    """Return skill dirs at skills/<category>/<name>/ and any layout problems.

    Categories are a fixed allowlist. A skill directly under skills/, an
    unknown category, an empty category, and two skills with the same leaf
    name across categories are errors, because the installed namespace is flat.
    """
    root = SKILLS_DIR if skills_dir is None else skills_dir
    dirs: list[Path] = []
    problems: list[str] = []
    seen: dict[str, str] = {}

    for entry in sorted(root.iterdir()):
        if entry.name.startswith("."):
            continue
        if not entry.is_dir():
            problems.append(
                f"{entry.name} is a file; skills live in skills/<category>/<name>/")
            continue
        if entry.name not in CATEGORIES:
            problems.append(
                f"unknown category {entry.name!r}: expected one of {', '.join(CATEGORIES)}")
            continue
        children = [child for child in sorted(entry.iterdir())
                    if not child.name.startswith(".")]
        if not children:
            problems.append(
                f"category {entry.name!r} is empty; add a skill or remove the folder")
            continue
        for child in children:
            rel = f"{entry.name}/{child.name}"
            if not child.is_dir():
                problems.append(
                    f"{rel} is not a skill directory; expected skills/{rel}/SKILL.md")
                continue
            if child.name in seen:
                problems.append(
                    f"duplicate skill name {child.name!r} in {seen[child.name]} and {rel}: "
                    f"install paths are flat, so every skill name must be unique")
            else:
                seen[child.name] = rel
            dirs.append(child)
    return dirs, problems


def parse_skill(skill_dir: Path) -> list[str]:
    """Return a list of problems; empty means the skill is valid."""
    problems: list[str] = []
    skill_md = skill_dir / "SKILL.md"
    name = skill_dir.name

    if not skill_md.is_file():
        return ["missing SKILL.md"]

    text = skill_md.read_text(encoding="utf-8")
    if not text.startswith("---"):
        return ["SKILL.md does not open with YAML frontmatter"]

    parts = text.split("---", 2)
    if len(parts) < 3:
        return ["unterminated YAML frontmatter"]

    try:
        front = yaml.safe_load(parts[1]) or {}
    except yaml.YAMLError as exc:
        return [f"invalid YAML frontmatter: {exc}"]

    if not isinstance(front, dict):
        return ["frontmatter is not a mapping"]

    unknown = set(front) - ALLOWED_FRONTMATTER
    if unknown:
        problems.append(f"unknown frontmatter field(s): {', '.join(sorted(unknown))}")

    for field in ("name", "description"):
        if field not in front:
            problems.append(f"missing required field: {field}")

    fm_name = front.get("name")
    if fm_name is not None:
        if not isinstance(fm_name, str):
            problems.append("name must be a string")
        else:
            if not 1 <= len(fm_name) <= MAX_NAME:
                problems.append(f"name is {len(fm_name)} chars (max {MAX_NAME})")
            if not NAME_RE.match(fm_name):
                problems.append(f"name {fm_name!r} must be lowercase a-z/0-9 with single hyphens")
            if fm_name != name:
                problems.append(f"name {fm_name!r} does not match directory {name!r}")

    if name not in LEGACY_NAMES and not name.startswith(PREFIX):
        problems.append(
            f"new skill {name!r} must start with {PREFIX!r}: a flat install has "
            f"no namespace, so the name itself has to be unique. Only the four "
            f"skills released before 0.6.0 keep a plain name.")

    description = front.get("description")
    if description is not None:
        if not isinstance(description, str):
            problems.append("description must be a string")
        else:
            if not 1 <= len(description) <= MAX_DESCRIPTION:
                problems.append(f"description is {len(description)} chars (max {MAX_DESCRIPTION})")

    compat = front.get("compatibility")
    if compat is not None:
        if not isinstance(compat, str):
            problems.append("compatibility must be a string")
        elif len(compat) > MAX_COMPATIBILITY:
            problems.append(f"compatibility is {len(compat)} chars (max {MAX_COMPATIBILITY})")

    metadata = front.get("metadata")
    if metadata is not None and not isinstance(metadata, dict):
        problems.append("metadata must be a mapping")
    if isinstance(metadata, dict):
        for key, value in metadata.items():
            if not isinstance(value, str):
                problems.append(f"metadata.{key} must be a string, got {type(value).__name__}")
            elif not ASCII_RE.match(f"{key}{value}"):
                problems.append(f"metadata.{key} must be ASCII (APM rejects non-ASCII frontmatter)")
    # `metadata:` with nothing under it parses as None, so check presence of the
    # version key separately from the type of the mapping.
    if not isinstance(metadata, dict) or "version" not in metadata:
        problems.append("metadata.version is missing; add the skill's own semver version")

    for field in ("name", "description", "compatibility", "license"):
        value = front.get(field)
        if isinstance(value, str) and not ASCII_RE.match(value):
            problems.append(f"{field} must be ASCII (APM rejects non-ASCII frontmatter)")

    lines = len(parts[2].strip().splitlines())
    if lines > MAX_SKILL_MD_LINES:
        problems.append(f"body is {lines} lines (max {MAX_SKILL_MD_LINES}, move detail to references/)")

    body = parts[2]
    for ref in re.findall(r"\]\((references/[^)]+)\)", body):
        if not (skill_dir / ref).is_file():
            problems.append(f"broken reference link: {ref}")

    problems.extend(check_payload(skill_dir))
    return problems


def check_payload(skill_dir: Path) -> list[str]:
    """Packaging hazards: anything here breaks a consumer's install, not ours."""
    problems = []
    # A repo-only directory is reported once, however deep it is. The common
    # case is skills/<category>/<name>/scripts/__pycache__, so a top-level-only
    # check would miss the one that actually happens.
    reported: set[str] = set()
    for path in sorted(skill_dir.rglob("*")):
        rel = path.relative_to(skill_dir)
        offender = next((p for p in rel.parts[:-1] if p in REPO_ONLY_SKILL_SUBDIRS), None)
        if offender is None and path.is_dir() and path.name in REPO_ONLY_SKILL_SUBDIRS:
            offender = path.name
        if offender and offender not in reported:
            reported.add(offender)
            if offender == "__pycache__":
                problems.append(
                    f"{offender}/ inside the skill folder would install to every consumer. "
                    f"It is bytecode written by running the tests; the tests set "
                    f"sys.dont_write_bytecode so it should not exist. Delete it and "
                    f"check that a test is not importing from skills/.")
            else:
                problems.append(
                    f"{offender}/ lives inside the skill folder, so it installs to every "
                    f"consumer. Move it to tests/{skill_dir.name}/ at the repo root.")
            continue
        if offender:
            continue
        # APM refuses a bundle with any symlink, and filters them at deploy.
        if path.is_symlink():
            problems.append(
                f"{rel} is a symlink; APM rejects symlinks in a bundle. Use a real file.")
        elif path.is_file() and path.suffix in TEXT_SUFFIXES:
            try:
                path.read_text(encoding="utf-8")
            except UnicodeDecodeError:
                problems.append(f"{rel} is not valid UTF-8")
    return problems


def check_manifest() -> list[str]:
    """apm.yml only has to satisfy the schema's two required fields."""
    if not MANIFEST.is_file():
        return ["apm.yml missing; a skills/<category>/<name>/ tree still installs, "
                "but APM synthesizes minimal metadata and apm pack warns"]
    try:
        data = yaml.safe_load(MANIFEST.read_text(encoding="utf-8")) or {}
    except yaml.YAMLError as exc:
        return [f"apm.yml is not valid YAML: {exc}"]
    if not isinstance(data, dict):
        return ["apm.yml is not a mapping"]
    problems = []
    for field in ("name", "version"):
        if not data.get(field):
            problems.append(f"apm.yml is missing required field: {field}")
    version = data.get("version")
    if isinstance(version, str) and not re.match(r"^\d+\.\d+\.\d+", version):
        problems.append(f"apm.yml version {version!r} is not semver")
    if data.get("license") and not LICENSE_FILE.is_file():
        problems.append(f"apm.yml declares license {data['license']!r} but no LICENSE file exists")
    return problems


# Claude Code plugin / marketplace manifest.
# https://code.claude.com/docs/en/plugins/manifest-reference
# https://code.claude.com/docs/en/plugins/marketplace-reference
PLUGIN_DIR = REPO_ROOT / ".claude-plugin"
PLUGIN_MANIFEST = PLUGIN_DIR / "plugin.json"
MARKETPLACE_MANIFEST = PLUGIN_DIR / "marketplace.json"
# name must be non-empty with no spaces, '@', ':', path separators, or
# control/bidi characters. kebab-case is the documented recommendation.
PLUGIN_NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*$")
RESERVED_PLUGIN_PREFIXES = ("claude-", "anthropic-", "anthropics-", "cc-plugin-")
RESERVED_PLUGIN_NAMES = {"claude", "anthropic", "anthropics", "claude-code", "claude-mods"}


def _load_json(path: Path, problems: list[str]) -> dict | None:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        problems.append(f"{path.name} is not valid JSON: {exc}")
        return None
    if not isinstance(data, dict):
        problems.append(f"{path.name} must be a JSON object")
        return None
    return data


def expected_skill_paths() -> list[str]:
    """The category directories the Claude manifests must list in `skills`."""
    if not SKILLS_DIR.is_dir():
        return []
    return [f"./skills/{d.name}" for d in sorted(SKILLS_DIR.iterdir())
            if d.is_dir() and not d.name.startswith(".")]


def _check_skill_paths(label: str, raw: object, expected: list[str]) -> list[str]:
    """A manifest's `skills` list must name exactly the category folders."""
    if not isinstance(raw, list) or not all(isinstance(p, str) for p in raw):
        return [f"{label} must be an array of directory paths"]
    actual = [p.rstrip("/") for p in raw]
    want = [p.rstrip("/") for p in expected]
    problems: list[str] = []
    duplicates = sorted({p for p in actual if actual.count(p) > 1})
    if duplicates:
        problems.append(f"{label} lists a directory more than once: {', '.join(duplicates)}")
    missing = [p for p in want if p not in actual]
    extra = [p for p in actual if p not in want]
    if missing or extra:
        detail = []
        if missing:
            detail.append(f"missing {', '.join(missing)}")
        if extra:
            detail.append(f"unexpected {', '.join(extra)}")
        problems.append(
            f"{label} does not match the skills/ category folders "
            f"({'; '.join(detail)}). Declare: {json.dumps(expected)}")
    return problems


def check_plugin_manifests() -> list[str]:
    """Both are optional, so a missing one is not an error -- a broken one is."""
    problems: list[str] = []
    plugin = _load_json(PLUGIN_MANIFEST, problems) if PLUGIN_MANIFEST.is_file() else None
    market = _load_json(MARKETPLACE_MANIFEST, problems) if MARKETPLACE_MANIFEST.is_file() else None
    expected_paths = expected_skill_paths()

    if plugin:
        name = plugin.get("name")
        if not name or not isinstance(name, str):
            problems.append("plugin.json is missing required field: name")
        else:
            lowered = name.lower()
            if not PLUGIN_NAME_RE.match(name):
                problems.append(
                    f"plugin.json name {name!r} must be non-empty with no spaces, '@', ':', "
                    f"or path separators; use kebab-case")
            if lowered.startswith(RESERVED_PLUGIN_PREFIXES):
                problems.append(f"plugin.json name {name!r} uses an Anthropic-reserved prefix")
            if lowered in RESERVED_PLUGIN_NAMES:
                problems.append(f"plugin.json name {name!r} is reserved by Anthropic")
            if "claude" in lowered.replace("-", "").replace(".", "").split("_") or \
               re.search(r"(^|[-_.])(claude|anthropic)([-_.]|$)", lowered):
                problems.append(
                    f"plugin.json name {name!r} puts 'claude' or 'anthropic' in the name; "
                    f"that is an Anthropic-reserved pattern")
        if not plugin.get("description"):
            problems.append("plugin.json has no description; claude plugin validate warns")
        author = plugin.get("author")
        if author is not None:
            if isinstance(author, str):
                pass
            elif isinstance(author, dict):
                if not author.get("name"):
                    problems.append("plugin.json author.name is required when author is an object")
            else:
                problems.append("plugin.json author must be a string or an object")
        if expected_paths:
            if "skills" not in plugin:
                problems.append(
                    "plugin.json has no `skills` key; skills/ is grouped by category, "
                    "so the default scan finds nothing. Declare: "
                    f"{json.dumps(expected_paths)}")
            else:
                problems.extend(_check_skill_paths(
                    "plugin.json skills", plugin.get("skills"), expected_paths))

    if market:
        for field in ("name", "owner", "plugins"):
            if field not in market:
                problems.append(f"marketplace.json is missing required field: {field}")
        if "description" not in market and "metadata" not in market:
            problems.append("marketplace.json has no description; claude plugin validate warns")
        owner = market.get("owner")
        if isinstance(owner, dict) and not owner.get("name"):
            problems.append("marketplace.json owner.name is required")
        elif owner is not None and not isinstance(owner, dict):
            problems.append("marketplace.json owner must be an object")
        entries = market.get("plugins")
        if not isinstance(entries, list):
            problems.append("marketplace.json plugins must be an array")
        else:
            for i, entry in enumerate(entries):
                if not isinstance(entry, dict):
                    problems.append(f"marketplace.json plugins[{i}] must be an object")
                    continue
                for field in ("name", "source"):
                    if not entry.get(field):
                        problems.append(f"marketplace.json plugins[{i}] is missing {field}")
                # The docs say to keep the two names the same.
                if plugin and entry.get("name") and entry["name"] != plugin.get("name"):
                    problems.append(
                        f"marketplace.json plugins[{i}].name {entry['name']!r} differs from "
                        f"plugin.json name {plugin.get('name')!r}; the docs say keep them equal")
                # A relative source must start with './' unless metadata.pluginRoot is set.
                src = entry.get("source")
                if (isinstance(src, str) and not src.startswith((".", "http", "git", "/"))
                        and not (market.get("metadata") or {}).get("pluginRoot")):
                    problems.append(
                        f"marketplace.json plugins[{i}].source {src!r} must start with './' "
                        f"unless metadata.pluginRoot is set")
                if expected_paths and "skills" in entry:
                    problems.extend(_check_skill_paths(
                        f"marketplace.json plugins[{i}].skills",
                        entry.get("skills"), expected_paths))

    # A `source: "./"` entry disables the default skills/ scan, so `skills` must
    # then be declared explicitly or the plugin loads with nothing in it.
    if market and plugin:
        for i, entry in enumerate(market.get("plugins") or []):
            if not isinstance(entry, dict):
                continue
            if entry.get("source") == "./" and not entry.get("skills"):
                problems.append(
                    f"marketplace.json plugins[{i}].source is './', which stops the default "
                    f"skills/ scan; declare the category folders in `skills`: "
                    f"{json.dumps(expected_paths)}")
    return problems


SEMVER = re.compile(r"^(\d+)\.(\d+)\.(\d+)$")


def check_versions(skill_dirs: list[Path]) -> list[str]:
    """The collection version (apm.yml, plugin.json) is one release number; each
    skill carries its own and bumps it only when that skill changes.

    So: apm.yml and plugin.json must match, and no skill may claim a version
    newer than the release that shipped it.
    """
    collection: dict[str, str] = {}
    try:
        apm = yaml.safe_load(MANIFEST.read_text(encoding="utf-8")) or {}
        if isinstance(apm, dict) and isinstance(apm.get("version"), str):
            collection["apm.yml"] = apm["version"]
    except (OSError, yaml.YAMLError):
        pass
    plugin_problems: list[str] = []
    if PLUGIN_MANIFEST.is_file():
        plugin = _load_json(PLUGIN_MANIFEST, plugin_problems)
        if plugin and isinstance(plugin.get("version"), str):
            collection["plugin.json"] = plugin["version"]

    problems = []
    if len(set(collection.values())) > 1:
        detail = ", ".join(f"{k}={v}" for k, v in sorted(collection.items()))
        problems.append(f"collection versions disagree: {detail}. "
                        f"Keep apm.yml and plugin.json in step.")

    release = next(iter(collection.values()), None)
    release_t = _semver(release) if release else None
    for skill_dir in skill_dirs:
        front = _read_frontmatter(skill_dir / "SKILL.md")
        meta = front.get("metadata") if isinstance(front, dict) else None
        version = meta.get("version") if isinstance(meta, dict) else None
        if not isinstance(version, str):
            continue
        skill_t = _semver(version)
        if skill_t is None:
            problems.append(f"{skill_dir.name}/SKILL.md metadata.version {version!r} is not semver (X.Y.Z)")
        elif release_t and skill_t > release_t:
            problems.append(f"{skill_dir.name}/SKILL.md version {version} is newer than the collection "
                            f"version {release}; bump apm.yml and plugin.json first")
    return problems


def _semver(text: str) -> tuple[int, int, int] | None:
    m = SEMVER.match(text)
    return (int(m[1]), int(m[2]), int(m[3])) if m else None


def versions_present(skill_dirs: list[Path]) -> bool:
    """True when there is more than one version field worth cross-checking."""
    count = 1 if MANIFEST.is_file() else 0
    count += 1 if PLUGIN_MANIFEST.is_file() else 0
    for skill_dir in skill_dirs:
        front = _read_frontmatter(skill_dir / "SKILL.md")
        if isinstance(front, dict) and isinstance(front.get("metadata"), dict) \
                and "version" in front["metadata"]:
            count += 1
    return count > 1


def _read_frontmatter(skill_md: Path) -> dict | None:
    try:
        text = skill_md.read_text(encoding="utf-8")
    except OSError:
        return None
    if not text.startswith("---"):
        return None
    parts = text.split("---", 2)
    if len(parts) < 3:
        return None
    try:
        data = yaml.safe_load(parts[1])
    except yaml.YAMLError:
        return None
    return data if isinstance(data, dict) else None


def main() -> int:
    if not SKILLS_DIR.is_dir():
        print(f"no skills/ directory at {REPO_ROOT}", file=sys.stderr)
        return 2

    failed = False
    for problem in check_manifest():
        print(f"FAIL  apm.yml\n        {problem}")
        failed = True
    if MANIFEST.is_file() and not check_manifest():
        print("ok    apm.yml")

    plugin_problems = check_plugin_manifests()
    if plugin_problems:
        failed = True
        print("FAIL  .claude-plugin")
        for problem in plugin_problems:
            print(f"        {problem}")
    elif PLUGIN_MANIFEST.is_file() or MARKETPLACE_MANIFEST.is_file():
        print("ok    .claude-plugin")

    skill_dirs, layout_problems = discover_skills()
    if layout_problems:
        failed = True
        print("FAIL  layout")
        for problem in layout_problems:
            print(f"        {problem}")

    if not skill_dirs:
        print("no skills found")
        return 1 if failed else 0

    for skill_dir in skill_dirs:
        label = skill_dir.relative_to(SKILLS_DIR).as_posix()
        problems = parse_skill(skill_dir)
        if problems:
            failed = True
            print(f"FAIL  {label}")
            for problem in problems:
                print(f"        {problem}")
        else:
            print(f"ok    {label}")

    version_problems = check_versions(skill_dirs)
    if version_problems:
        failed = True
        print("FAIL  versions")
        for problem in version_problems:
            print(f"        {problem}")
    elif versions_present(skill_dirs):
        print("ok    versions")

    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
