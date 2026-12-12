"""Find the Blender binary and read its version. No bpy, no Blender needed."""

from __future__ import annotations

import os
import re
import shutil
import subprocess

MAC_APP = "/Applications/Blender.app/Contents/MacOS/Blender"

_VERSION_RE = re.compile(r"Blender\s+(\d+)\.(\d+)(?:\.(\d+))?")


def find_blender() -> str | None:
    """Path to a Blender binary, or None.

    BLENDER_BIN overrides everything, and an override that does not exist is an
    error rather than a reason to fall back to some other install.
    """
    override = os.environ.get("BLENDER_BIN")
    if override:
        return override if os.path.isfile(override) else None
    if os.path.isfile(MAC_APP):
        return MAC_APP
    return shutil.which("blender")


def version(binary: str, timeout: float = 60.0) -> tuple[int, int, int] | None:
    """(major, minor, patch) as printed by `blender --version`, or None."""
    try:
        done = subprocess.run([binary, "--version"], capture_output=True, text=True, timeout=timeout)
    except (OSError, subprocess.SubprocessError):
        return None
    match = _VERSION_RE.search(done.stdout)
    if match is None:
        return None
    return int(match.group(1)), int(match.group(2)), int(match.group(3) or 0)
