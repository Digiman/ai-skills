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

## Time

Measured on an M4 Pro with the Metal GPU, on the bundled template scene:

| Preset | Resolution | Samples | Per frame |
| --- | --- | --- | --- |
| draft | 960x540 | 32 | about 1.2 s |
| anim | 1280x720 | 64 | about 2.1 s |

The first render on a machine adds a minute or two while Cycles compiles its
shaders. That cost is paid once.

These are a starting point, not a promise: glass, emissive surfaces, many
lights and volumes all cost more. To estimate a final, render two or three
frames with the final preset and multiply by the frame count. Ask the user
before a run that looks longer than about ten minutes.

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
