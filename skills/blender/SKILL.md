---
name: blender
description: Use when the user wants a 3D scene made or rendered in Blender - a still, a turntable, an animation, a product shot, a motion-graphics clip - or mentions Blender, bpy, Cycles, EEVEE, or rendering frames or video from a script. Builds the scene as a headless Python script with the bundled bkit helpers, renders drafts, checks the frames visually, and assembles the clip with ffmpeg. Can pull HDRI lighting, PBR textures and ready-made models from Poly Haven into a shared cache.
compatibility: macOS on Apple silicon, developed against Blender 5.3 (4.x untested), needs ffmpeg on PATH for clips, and network access for Poly Haven assets.
license: MIT
metadata:
  version: "0.1.0"
---

# Blender scenes and renders

A scene is a Python script. `bk render` runs it in headless Blender and writes
frames; `bk encode` turns the frames into a clip. The bundled `bkit` helpers
cover what is easy to get wrong (GPU, denoising, colour, lights, camera rigs);
everything else is plain `bpy`.

Run every command from the **project directory**, not from this skill's
directory, so scripts and renders land in the project. `bk` should be on PATH.
Agent shells often skip the user's shell profile, so it can be missing there
even where it is installed: then run it by its path under this skill's
directory, `python3 <skill-dir>/scripts/bk ...`.

## Before anything

`bk doctor`. It reports Blender, the GPU backend, ffmpeg, the asset cache and
whether the Blender GUI can import bkit. If Blender or ffmpeg is missing,
stop and tell the user what to install. Do not try to render without them.

## Assets

The scene will look like a computer graphic until it has a real light source
and real surfaces. Poly Haven has both, all CC0, and the catalogue is worth
looking at before building a scene from scratch:

    bk assets search hdri --category studio --limit 10
    bk assets fetch hdri studio_small_08 --res 2k

Assets land in a cache shared by every project, so fetch once and reuse.
`bk assets` covers search, fetch, list and path; the scene-side helpers are in
`bkit.assets_scene` (`hdri_world`, `pbr_material`, `place_model`). See
[references/assets.md](references/assets.md) for what the catalogue holds, what
it costs in render time, and the rules.

Reach for assets when the scene is a place, a product or anything with a
surface. Skip them for abstract or geometric work, where a plain material is
right. A scene built on them starts from
[assets/scene_template_assets.py](assets/scene_template_assets.py).

## Workflow

1. **Write the scene script** at `scenes/<name>.py` in the project, starting
   from [assets/scene_template.py](assets/scene_template.py), or from
   [assets/scene_template_assets.py](assets/scene_template_assets.py) when the
   scene uses Poly Haven assets. The shape never changes: `scene_args()`,
   `scene.reset()`, build, `render.run(args)`. See
   [references/scene-script.md](references/scene-script.md) for what bkit
   offers and where plain bpy takes over.
2. **Draft a still**:
   `bk render scenes/<name>.py --preset draft --frames 1 --out renders/<name>`.
   Open the PNG and look at it. Drafts take seconds, so iterate here on
   composition, materials, light and camera.
3. **Check motion** before paying for it: render the range at draft
   (`--frames 1-48`), then
   `bk contact renders/<name> --out renders/<name>/sheet.jpg --every 6`.
   Look at the sheet, fix the script, repeat.
4. **Agree on the look** once the picture is right. A grade is applied after
   the render, so it costs no render time:
   `bk grade renders/<name>/still_f0001.png --out renders/<name>/graded.png --grade film`.
   Open the graded still next to the ungraded one and show the user both.
   Offer a grade when the result is meant to look filmed rather than rendered;
   never apply one unasked. The presets are in
   [references/rendering.md](references/rendering.md).
5. **Render final only when the draft is right**, or when the user asked for a
   final outright: `--preset anim` for a sequence, `--preset final` for a
   still. Estimate the time first, as described in
   [references/rendering.md](references/rendering.md), and ask when it looks
   longer than about ten minutes.
6. **Assemble**:
   `bk encode renders/<name> --out renders/<name>/clip.mp4 --grade <grade>`,
   with `--audio` when the user has a sound file. Look at the contact sheet
   once more, and at a frame of the clip, then report.

## Rules

- **Look at every frame you report.** A render nobody inspected is not done.
  If something is off, fix the scene script and render again; do not describe
  the problem and leave it.
- **Do not render `final` on spec.** Drafts are cheap, finals are not. When
  the user has not seen a draft, show one first, unless they asked for the
  final outright.
- **Keep the project clean.** Scripts in `scenes/`, output in
  `renders/<name>/`. Never write anything into this skill's directory.
- **Cycles is the default engine.** Use `--engine eevee` only when the user
  asks or a draft is too slow to iterate with; its glass and reflections are
  approximations.
- **Fetch assets only when the user wants them.** A 4k texture set is 80 MB,
  and the catalogue has thousands of entries; fetch the ones the scene needs,
  at the resolution the shot needs.
- **bkit is a thin layer, not a framework.** Where it has nothing for what
  the scene needs, write bpy. Do not edit bkit and do not work around it.
- **Keep the render as rendered.** A grade belongs to the clip the user agreed
  to, not to the frames: leave `renders/<name>/` untouched and write the
  graded still or clip beside it.
- **Install nothing without asking**: no add-ons, asset packs or other tools.
  If a scene needs external assets, say which ones and where they would come
  from.

## Things that look like failures but are not

- **The first render on a machine takes a minute or two.** Cycles compiles
  its GPU shaders once and caches them; later runs start in seconds. A slow
  first `bk doctor` is the same thing.
- **`bk` hides Blender's per-sample progress lines.** Add `--verbose` to see
  them.

## Gotchas

- Blender 5.x removed `scene.node_tree` and deprecated `use_nodes`. The
  helpers avoid both; hand-written bpy can still hit them. See
  [references/blender-5x.md](references/blender-5x.md).
- AgX, Blender's default view transform, desaturates, so bkit applies the
  `AgX - Punchy` look. For colours exactly as specified, pass `--view Standard`.
- Blender ignores `PYTHONPATH`, so `import bkit` works only in processes
  started by `bk`. For a Blender session you started yourself -- the GUI, or
  the Text Editor -- run `bk install` once; it writes a startup script that
  puts bkit on the import path. See [references/global-setup.md](references/global-setup.md).

## When to stop

Hand back, in one message:

- the paths to the frames, the contact sheet and the clip;
- the preset used, the seconds per frame that `bk` printed, and the grade if
  there is one;
- which output is a draft and which is final;
- anything that differs from what the user asked for.

Stop and ask when: Blender or ffmpeg is missing; a final render is estimated
at more than about ten minutes; the scene needs assets, add-ons or tools that
are not installed; or the result is still wrong after a few draft iterations.
