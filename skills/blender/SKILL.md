---
name: blender
description: Use when the user wants a 3D scene made or rendered in Blender - a still, a turntable, an animation, a product shot, a motion-graphics clip - or mentions Blender, bpy, Cycles, EEVEE, or rendering frames or video from a script. Builds the scene as a headless Python script with the bundled bkit helpers, renders drafts, checks the frames visually, and assembles the clip with ffmpeg.
compatibility: macOS on Apple silicon, developed against Blender 5.3 (4.x untested); needs ffmpeg on PATH for clips.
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
If it is not, run it by its path under this skill's directory:
`python3 <skill-dir>/scripts/bk ...`.

## Before anything

`bk doctor`. It reports Blender, the GPU backend and ffmpeg. If Blender or
ffmpeg is missing, stop and tell the user what to install. Do not try to
render without them.

## Workflow

1. **Write the scene script** at `scenes/<name>.py` in the project, starting
   from [assets/scene_template.py](assets/scene_template.py). Its shape never
   changes: `scene_args()`, `scene.reset()`, build, `render.run(args)`. See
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
4. **Render final only when the draft is right**, or when the user asked for a
   final outright: `--preset anim` for a sequence, `--preset final` for a
   still. Estimate the time first, as described in
   [references/rendering.md](references/rendering.md), and ask when it looks
   longer than about ten minutes.
5. **Assemble**:
   `bk encode renders/<name> --out renders/<name>/clip.mp4`, with `--audio`
   when the user has a sound file. Look at the contact sheet once more and
   report.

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
- **bkit is a thin layer, not a framework.** Where it has nothing for what
  the scene needs, write bpy. Do not edit bkit and do not work around it.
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
  started by `bk`. In a Blender session you started yourself, add
  `<skill-dir>/scripts` to `sys.path` first.

## When to stop

Hand back, in one message:

- the paths to the frames, the contact sheet and the clip;
- the preset used and the seconds per frame that `bk` printed;
- which output is a draft and which is final;
- anything that differs from what the user asked for.

Stop and ask when: Blender or ffmpeg is missing; a final render is estimated
at more than about ten minutes; the scene needs assets, add-ons or tools that
are not installed; or the result is still wrong after a few draft iterations.
