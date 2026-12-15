"""ffmpeg wrappers: a frame sequence becomes a clip, a contact sheet or a graded still.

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

GRADES = ("clean", "bloom", "film")

# A grade is a few ffmpeg filters run on the rendered frames. The numbers
# were tuned by eye on the template scene at 1280x720. They are a starting
# look, not a colour pipeline: a scene that wants something else should say so.
#
#   contrast, saturation  1.0 leaves that alone
#   vignette              the angle given to vignette, or None
#   bloom                 how much of the blurred highlights is screened back
#   grain                 the noise strength; 0 is off
_GRADES = {
    # A touch more contrast and colour, a soft vignette. Nothing that shows.
    "clean": {"contrast": 1.04, "saturation": 1.06, "vignette": "PI/5.5", "bloom": 0.0, "grain": 0},
    # Highlights bleed into their surroundings. For emissive surfaces and
    # lamps on a scene darker than they are; on a bright background it lifts
    # the whole frame instead.
    "bloom": {"contrast": 1.0, "saturation": 1.05, "vignette": None, "bloom": 0.45, "grain": 0},
    # Bloom, a vignette and fine grain.
    "film": {"contrast": 1.05, "saturation": 1.1, "vignette": "PI/4.6", "bloom": 0.4, "grain": 6},
}

# Only the highlights are allowed to glow: the curve keeps almost everything
# below 60% brightness out of the blur.
_BLOOM_THRESHOLD = "curves=all='0/0 0.6/0.02 0.85/0.45 1/1'"
_BLOOM_SIGMA = 14

# Every stage is fed planar RGB. Left to pick formats on its own, ffmpeg gets
# the colours wrong in two ways that are quiet and ugly: eq works in YUV and
# pulls neutral greys a couple of levels towards green, and a split whose two
# halves end up in different formats blends them into purple.
_RGB = "format=gbrp,"


def encode(frames_dir, out, *, fps: int = 24, crf: int = 18, audio=None,
           pattern: str = DEFAULT_PATTERN, grade: str | None = None) -> list[str]:
    """Encode frames into an H.264 .mp4 that plays everywhere.

    With `audio`, the sound file is muxed in and the clip is cut to the
    shorter of the two. With `grade`, the frames are graded on the way in, so
    the look costs no render time. Returns the ffmpeg command that was run.
    """
    ffmpeg = _require_ffmpeg()
    directory = _require_frames(frames_dir, pattern)
    filters = grade_filters(grade)
    cmd = [ffmpeg, "-y", "-loglevel", "error", "-framerate", str(fps), "-i", str(directory / pattern)]
    if audio is not None:
        cmd += ["-i", str(audio)]
    if filters is not None:
        cmd += ["-vf", filters]
    cmd += ["-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", str(crf), "-movflags", "+faststart"]
    if audio is not None:
        cmd += ["-c:a", "aac", "-shortest"]
    cmd += [str(out)]
    subprocess.run(cmd, check=True)
    return cmd


def grade_image(source, out, grade: str) -> list[str]:
    """Grade one still, to judge the look before a whole clip is encoded.

    Returns the ffmpeg command that was run.
    """
    ffmpeg = _require_ffmpeg()
    source = Path(source)
    if not source.is_file():
        raise FileNotFoundError(f"no such image: {source}")
    cmd = [ffmpeg, "-y", "-loglevel", "error", "-i", str(source), "-vf", grade_filters(grade),
           "-frames:v", "1", str(out)]
    subprocess.run(cmd, check=True)
    return cmd


def grade_filters(grade: str | None) -> str | None:
    """The ffmpeg filter graph for a grade, or None when there is no grade.

    The graph has one unlabelled input and one unlabelled output, so ffmpeg
    accepts it as a plain -vf.
    """
    if grade is None:
        return None
    if grade not in _GRADES:
        raise ValueError(f"unknown grade {grade!r}; choose from {', '.join(GRADES)}")

    spec = _GRADES[grade]
    stages = []
    if spec["bloom"]:
        # Blur a copy with only its highlights left, and screen it back over
        # the frame: light appears to spill out of whatever is brightest.
        stages.append("split=2[base][glow];[glow]" + _BLOOM_THRESHOLD
                      + f",gblur=sigma={_BLOOM_SIGMA}[halo];"
                      f"[base][halo]blend=all_mode=screen:all_opacity={spec['bloom']:.2f}")
    if spec["contrast"] != 1.0:
        stages.append(f"curves=all='{_contrast_curve(spec['contrast'])}'")
    if spec["saturation"] != 1.0:
        stages.append(f"hue=s={spec['saturation']:.2f}")
    if spec["vignette"]:
        stages.append(f"vignette=angle={spec['vignette']}")
    if spec["grain"]:
        # t+u is a different pattern on every frame, so the grain does not stick.
        stages.append(f"noise=alls={spec['grain']}:allf=t+u")
    if not stages:
        return "null"

    # The first stage takes the frame, the last hands it on; the ones between
    # are joined by labels.
    chains = []
    for index, stage in enumerate(stages):
        head = _RGB if index == 0 else f"[s{index}]" + _RGB
        tail = "" if index == len(stages) - 1 else f"[s{index + 1}]"
        chains.append(head + stage + tail)
    return ";".join(chains)


def _contrast_curve(factor: float) -> str:
    """A curve that stretches the frame away from mid-grey by `factor`.

    The line is pivoted on 0.5 and clamped at both ends, sampled at points
    that all lie on it so the spline through them is straight.
    """
    points = ["0/0"]
    for position in (0.1, 0.3, 0.5, 0.7, 0.9):
        value = min(1.0, max(0.0, (position - 0.5) * factor + 0.5))
        points.append(f"{position:.3f}/{value:.3f}")
    points.append("1/1")
    return " ".join(points)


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
