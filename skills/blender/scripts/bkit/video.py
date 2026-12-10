"""ffmpeg wrappers: a frame sequence becomes a clip or a contact sheet.

Command construction plus one subprocess call, so the tests can check the
command without an encoder.
"""

from __future__ import annotations

import math
import re
import shutil
import subprocess
from pathlib import Path

DEFAULT_PATTERN = "frame_%04d.png"


def encode(frames_dir, out, *, fps: int = 24, crf: int = 18, audio=None,
           pattern: str = DEFAULT_PATTERN) -> list[str]:
    """Encode frames into an H.264 .mp4 that plays everywhere.

    With `audio`, the sound file is muxed in and the clip is cut to the
    shorter of the two. Returns the ffmpeg command that was run.
    """
    ffmpeg = _require_ffmpeg()
    directory = _require_frames(frames_dir, pattern)
    cmd = [ffmpeg, "-y", "-loglevel", "error", "-framerate", str(fps), "-i", str(directory / pattern)]
    if audio is not None:
        cmd += ["-i", str(audio)]
    cmd += ["-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", str(crf), "-movflags", "+faststart"]
    if audio is not None:
        cmd += ["-c:a", "aac", "-shortest"]
    cmd += [str(out)]
    subprocess.run(cmd, check=True)
    return cmd


def contact_sheet(frames_dir, out, *, cols: int = 4, every: int = 1, width: int = 480,
                  pattern: str = DEFAULT_PATTERN) -> list[str]:
    """Tile every `every`-th frame into one image, so motion can be read at a glance.

    Returns the ffmpeg command that was run.
    """
    ffmpeg = _require_ffmpeg()
    if cols < 1 or every < 1 or width < 1:
        raise ValueError(f"cols, every and width must be at least 1, got {cols}, {every}, {width}")
    directory = _require_frames(frames_dir, pattern)
    picked = math.ceil(len(_matching(directory, pattern)) / every)
    rows = math.ceil(picked / cols)
    # The comma inside mod() is escaped because it would otherwise separate
    # filters in the graph.
    graph = f"select='not(mod(n\\,{every}))',scale={width}:-1,tile={cols}x{rows}"
    cmd = [ffmpeg, "-y", "-loglevel", "error", "-i", str(directory / pattern),
           "-vf", graph, "-frames:v", "1", str(out)]
    subprocess.run(cmd, check=True)
    return cmd


def _require_ffmpeg() -> str:
    binary = shutil.which("ffmpeg")
    if binary is None:
        raise RuntimeError("ffmpeg is not on PATH")
    return binary


def _require_frames(frames_dir, pattern: str) -> Path:
    directory = Path(frames_dir)
    if not directory.is_dir():
        raise FileNotFoundError(f"no such frames directory: {directory}")
    if not _matching(directory, pattern):
        raise FileNotFoundError(f"no frames matching {pattern!r} in {directory}")
    return directory


def _matching(directory: Path, pattern: str) -> list[Path]:
    """Frames whose names fit the printf pattern. Order does not matter: ffmpeg
    reads the sequence itself, this only counts what is there."""
    regex = re.compile(re.sub(r"%0?\d*d", r"\\d+", re.escape(pattern)))
    return [p for p in directory.iterdir() if p.is_file() and regex.fullmatch(p.name)]
