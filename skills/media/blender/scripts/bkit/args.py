"""The command-line flags every scene script understands.

`bk render` passes them to Blender after `--`; a scene script reads them with
scene_args() and hands the result to render.run().
"""

from __future__ import annotations

import argparse
import sys

from . import presets


def scene_args(argv=None) -> argparse.Namespace:
    """Parse the flags after `--` in a scene script's command line.

    Returns a namespace with:
      frames          (start, end) -- equal for a single still
      render          keyword arguments for render.setup(), preset merged with overrides
      out             output directory, relative to the working directory
      save_blend      path to write a .blend to, or None
      extra           flags this parser did not recognise, for the scene's own use
    """
    if argv is None:
        argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []

    parser = argparse.ArgumentParser(prog="scene", add_help=False)
    parser.add_argument("--frames", default="1", help="'N' for a still, 'N-M' for a sequence")
    parser.add_argument("--preset", default="draft", choices=sorted(presets.PRESETS))
    parser.add_argument("--res", default=None, help="WxH, overrides the preset")
    parser.add_argument("--samples", type=int, default=None, help="overrides the preset")
    parser.add_argument("--engine", default=None, choices=presets.ENGINES)
    parser.add_argument("--view", default=None, choices=presets.VIEW_TRANSFORMS,
                        help="colour management view transform")
    parser.add_argument("--out", default="renders")
    parser.add_argument("--save-blend", default=None)
    parsed, extra = parser.parse_known_args(argv)

    try:
        parsed.frames = presets.parse_frames(parsed.frames)
        parsed.render = presets.resolve(
            parsed.preset,
            res=parsed.res,
            samples=parsed.samples,
            engine=parsed.engine,
            view_transform=parsed.view,
        )
    except ValueError as exc:
        parser.error(str(exc))
    parsed.extra = extra
    return parsed
