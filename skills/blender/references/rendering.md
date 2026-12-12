# Rendering

## Presets

The numbers live in `scripts/bkit/presets.py`; read them there rather than
trusting a copy. What they are for:

- **draft** - a still, or a whole sequence, cheap enough to iterate on.
- **anim** - a sequence meant to be watched: enough samples that the denoiser
  does not shimmer from frame to frame.
- **final** - a still, or a sequence when the user wants the best quality and
  has the time.

`--res` and `--samples` override a preset.

## Engines

**Cycles** (default) is path tracing: correct glass, soft shadows, light that
bounces. bkit runs it on the GPU when Cycles reports one (Metal on Apple
silicon) and on the CPU otherwise, with OpenImageDenoise on top and eight
bounces so glass does not come out dark.

**EEVEE** (`--engine eevee`) is rasterisation: much faster on heavy scenes,
approximate everywhere else. bkit turns raytracing on, without which glass and
reflections render black. Use it when the user asks, or when a draft is too
slow to iterate with.

## Colour

The view transform decides how scene colours reach the file.

- **AgX** (default) keeps highlights from clipping and looks photographic, but
  desaturates. bkit adds the `AgX - Punchy` look, because plain AgX looks
  washed out.
- **Standard** shows colours as specified and clips highlights. Use it for
  graphics, flat or stylised looks, and anything where the exact colour matters.
- **Filmic** and **Khronos PBR Neutral** sit in between.

Looks for AgX: `None`, `AgX - Punchy`, `AgX - Greyscale`,
`AgX - Very High Contrast`, `AgX - High Contrast`, `AgX - Medium High Contrast`,
`AgX - Base Contrast`, `AgX - Medium Low Contrast`, `AgX - Low Contrast`,
`AgX - Very Low Contrast`. The other transforms take `None` and the plain
`... Contrast` names. Pass one with `render.run(args, look="...")`.

## Grades

A grade is a set of ffmpeg filters run on the rendered frames when they are
encoded, so it costs no render time and leaves `renders/<name>/` untouched:

    bk grade renders/shot/still_f0001.png --out renders/shot/graded.png --grade film
    bk encode renders/shot --out renders/shot/clip.mp4 --grade film

Grade a still first and open it next to the ungraded one. A grade changes the
deliverable, so it goes on the clip the user agreed to and not on spec.

| Grade | What it does | For |
| --- | --- | --- |
| `clean` | a little more contrast and colour, a soft vignette | product shots, anything that should simply look good |
| `bloom` | highlights bleed into their surroundings | emissive surfaces and lamps on a scene darker than they are |
| `film` | bloom, contrast, a vignette and fine grain | a clip that should look filmed rather than rendered |

`bloom` on a bright scene lifts the whole frame into a haze, because the
background is as bright as the highlights: use `clean` or `film` there. The
numbers behind the presets are in `scripts/bkit/video.py`, tuned by eye on the
template scene at 1280x720; change them there, never in a scene script.

Grading 48 frames at 1280x720 takes under a second, and the grain in `film`
grew the clip by about 3 %. The grain is per pixel, so it has the same
strength at 1080p as at 720p and only looks finer. It is deliberately subtle:
grain cannot be taken out of a clip once it is encoded, and it can always be
added.

**If you touch the filter graphs, keep every stage in planar RGB**
(`format=gbrp`). Two faults hide in ffmpeg's format negotiation and both are
quiet:

- `eq` has no planar RGB mode, so ffmpeg converts to YUV behind it, and its
  saturation pulls neutral greys about two levels towards green.
- The two halves of a `split` can end up in different pixel formats, and
  `blend` then turns the whole frame purple.

`tests/blender/test-bkit.py` runs every grade through the real ffmpeg on flat
greys and reds and fails on either, so run it after a change. Looking at the
graded still is still the last check.

## Time

Measured on an M4 Pro with the Metal GPU, on the bundled template scenes:

| Preset | Resolution | Samples | Per frame, plain template | Per frame, assets template |
| --- | --- | --- | --- | --- |
| draft | 960x540 | 32 | about 1.2 s | about 2.4 s |
| anim | 1280x720 | 64 | about 2.1 s | about 2.7 s |
| final | 1920x1080 | 256 | about 11 s | about 19 s |

The assets template adds a studio HDRI, a textured floor and two models of
72k polygons in total.

The first render on a machine adds a minute or two while Cycles compiles its
shaders. That cost is paid once.

These are a starting point, not a promise: glass, emissive surfaces, many
lights and volumes all cost more. To estimate a final, render two or three
frames with the final preset and multiply by the frame count. Ask the user
before a run that looks longer than about ten minutes. A 48-frame final is
already there: about 9 minutes without assets and about 16 with them.

## Noise and flicker

- Raise the samples, or lower the adaptive threshold, for glass, emissive
  surfaces and dim indirect light.
- The denoiser hides the rest in a still, but in a sequence a low sample count
  makes it shimmer from frame to frame. Use `anim` or `final` for sequences.
- `--samples` is the lever, and doubling it roughly doubles the time.

## Extras worth knowing

- **Motion blur**: `render.run(args, motion_blur=True)`. Costs time, and only
  shows where things move.
- **Depth of field**: set on the camera, as the scene script notes describe.
- **Transparent background**: `render.setup()` writes RGB PNGs. For an alpha
  channel, call `render.setup(...)` yourself, then set
  `scene.render.film_transparent = True` and
  `scene.render.image_settings.color_mode = "RGBA"`, then `render.still(...)`
  or `render.animation(...)`.
- **Output names**: a still is `still_fNNNN.png`, a sequence is
  `frame_NNNN.png`. `bk encode` and `bk contact` read that pattern; pass
  `--pattern` for another.
