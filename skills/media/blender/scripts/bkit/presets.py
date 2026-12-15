"""Render presets, and the parsing that turns CLI text into numbers.

Pure data and functions, no bpy: the tests run in a plain Python.
"""

from __future__ import annotations

import re

PRESETS = {
    # Cheap enough to iterate on: render, look at the frame, change, repeat.
    "draft": {"engine": "cycles", "res": (960, 540), "samples": 32, "adaptive_threshold": 0.05},
    # Balanced for a sequence that is meant to be watched.
    "anim": {"engine": "cycles", "res": (1280, 720), "samples": 64, "adaptive_threshold": 0.02},
    # Slow. Run it once the draft looks right.
    "final": {"engine": "cycles", "res": (1920, 1080), "samples": 256, "adaptive_threshold": 0.01},
}

ENGINES = ("cycles", "eevee")

# The subset worth exposing. Blender 5.3 also has ACES 1.3, ACES 2.0,
# Filmic Log, False Color and Raw; pass those straight to render.setup().
VIEW_TRANSFORMS = ("Standard", "AgX", "Filmic", "Khronos PBR Neutral")

DEFAULT_VIEW_TRANSFORM = "AgX"

# AgX on its own is flat and desaturated; this look reads as a normal photo.
# It only exists for AgX, so render.setup() applies it to that transform only.
DEFAULT_LOOK = "AgX - Punchy"

_FRAMES_RE = re.compile(r"^(\d+)(?:\s*-\s*(\d+))?$")
_RES_RE = re.compile(r"^(\d+)\s*[xX]\s*(\d+)$")


def parse_frames(text: str) -> tuple[int, int]:
    """'12' -> (12, 12); '1-48' -> (1, 48). Anything else raises ValueError."""
    match = _FRAMES_RE.match(text.strip())
    if match is None:
        raise ValueError(f"frames must be 'N' or 'N-M', got {text!r}")
    start = int(match.group(1))
    end = int(match.group(2)) if match.group(2) is not None else start
    if end < start:
        raise ValueError(f"frame range ends before it starts: {text!r}")
    return start, end


def parse_res(text: str) -> tuple[int, int]:
    """'1920x1080' -> (1920, 1080). Anything else raises ValueError."""
    match = _RES_RE.match(text.strip())
    if match is None or int(match.group(1)) == 0 or int(match.group(2)) == 0:
        raise ValueError(f"resolution must be 'WxH' with positive numbers, got {text!r}")
    return int(match.group(1)), int(match.group(2))


def resolve(preset: str = "draft", *, res=None, samples=None, engine=None,
            adaptive_threshold=None, view_transform=None) -> dict:
    """Merge a preset with explicit overrides; None keeps the preset's value.

    Returns the keyword arguments render.setup() takes.
    """
    if preset not in PRESETS:
        raise ValueError(f"unknown preset {preset!r}; choose from {', '.join(PRESETS)}")

    out = dict(PRESETS[preset])
    if res is not None:
        out["res"] = parse_res(res) if isinstance(res, str) else _checked_res(res)
    if samples is not None:
        if int(samples) < 1:
            raise ValueError(f"samples must be at least 1, got {samples!r}")
        out["samples"] = int(samples)
    if engine is not None:
        if engine not in ENGINES:
            raise ValueError(f"unknown engine {engine!r}; choose from {', '.join(ENGINES)}")
        out["engine"] = engine
    if adaptive_threshold is not None:
        if not 0 < float(adaptive_threshold) <= 1:
            raise ValueError(f"adaptive_threshold must be in (0, 1], got {adaptive_threshold!r}")
        out["adaptive_threshold"] = float(adaptive_threshold)
    if view_transform is not None:
        if view_transform not in VIEW_TRANSFORMS:
            raise ValueError(
                f"unknown view transform {view_transform!r}; choose from {', '.join(VIEW_TRANSFORMS)}")
        out["view_transform"] = view_transform
    return out


def _checked_res(res) -> tuple[int, int]:
    width, height = res
    if int(width) < 1 or int(height) < 1:
        raise ValueError(f"resolution must be positive, got {res!r}")
    return int(width), int(height)
