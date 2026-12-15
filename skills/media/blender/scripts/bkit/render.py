"""Render setup and execution."""

from __future__ import annotations

import os
import time

import bpy

from . import devices, presets


def setup(*, engine="cycles", res=(960, 540), samples=64, adaptive_threshold=0.02,
          view_transform=presets.DEFAULT_VIEW_TRANSFORM, look=None, gpu=True,
          denoise=True, motion_blur=False, scene=None):
    """Configure the scene's renderer and colour management.

    Cycles runs on the GPU when one is available and on the CPU otherwise, with
    OpenImageDenoise on top. EEVEE gets raytracing so that glass and
    reflections are not black. Returns the scene.

    `view_transform` decides how colours reach the file: AgX (the default)
    keeps highlights from clipping but desaturates, Standard shows the colours
    as specified and clips. With AgX and no explicit `look`, presets.DEFAULT_LOOK
    is applied; pass look="None" for Blender's own flat default.
    """
    scene = scene or bpy.context.scene
    render = scene.render
    render.resolution_x, render.resolution_y = res
    render.resolution_percentage = 100
    render.image_settings.file_format = "PNG"
    render.image_settings.color_mode = "RGB"
    render.use_persistent_data = True
    render.use_motion_blur = motion_blur

    scene.view_settings.view_transform = view_transform
    if look is None and view_transform == presets.DEFAULT_VIEW_TRANSFORM:
        look = presets.DEFAULT_LOOK
    if look is not None:
        scene.view_settings.look = look

    if engine == "cycles":
        render.engine = "CYCLES"
        _select_device(scene, gpu)
        cycles = scene.cycles
        cycles.samples = samples
        cycles.use_adaptive_sampling = True
        cycles.adaptive_threshold = adaptive_threshold
        cycles.use_denoising = denoise
        cycles.denoiser = "OPENIMAGEDENOISE"
        # Glass needs the transmission bounces; the defaults leave it dark.
        cycles.max_bounces = 8
        cycles.transmission_bounces = 8
    elif engine == "eevee":
        render.engine = "BLENDER_EEVEE"
        scene.eevee.taa_render_samples = samples
        scene.eevee.use_raytracing = True
    else:
        raise ValueError(f"unknown engine {engine!r}")
    return scene


def still(frame, path, scene=None):
    """Render one frame to `path`, a full file name."""
    scene = scene or bpy.context.scene
    scene.frame_set(frame)
    scene.render.filepath = path
    started = time.time()
    bpy.ops.render.render(write_still=True)
    print(f"[bkit] frame {frame} in {time.time() - started:.1f}s -> {path}")


def animation(start, end, out_dir, *, prefix="frame_", scene=None):
    """Render frames start..end as out_dir/prefix0001.png, out_dir/prefix0002.png, ..."""
    scene = scene or bpy.context.scene
    scene.frame_start, scene.frame_end = start, end
    scene.render.filepath = os.path.join(out_dir, prefix)
    started = time.time()
    bpy.ops.render.render(animation=True)
    count = end - start + 1
    elapsed = time.time() - started
    print(f"[bkit] {count} frames in {elapsed:.1f}s ({elapsed / count:.2f}s/frame) -> {out_dir}")


def run(args, **overrides):
    """Set the renderer up from scene_args() and render a still or a sequence.

    Keyword arguments override what the flags asked for, for example
    run(args, look="AgX - Punchy") or run(args, motion_blur=True).
    """
    scene = setup(**{**args.render, **overrides})
    out_dir = os.path.abspath(args.out)
    os.makedirs(out_dir, exist_ok=True)
    if args.save_blend:
        bpy.ops.wm.save_as_mainfile(filepath=os.path.abspath(args.save_blend))
        print(f"[bkit] saved {args.save_blend}")
    start, end = args.frames
    if start == end:
        still(start, os.path.join(out_dir, f"still_f{start:04d}.png"), scene)
    else:
        animation(start, end, out_dir, scene=scene)


def _select_device(scene, gpu):
    """Enable the first GPU backend that has a device; otherwise stay on the CPU."""
    prefs = bpy.context.preferences.addons["cycles"].preferences
    if not gpu:
        prefs.compute_device_type = "NONE"
        scene.cycles.device = "CPU"
        print("[bkit] cycles on CPU (gpu=False)")
        return

    listings = {}
    for backend in devices.BACKENDS:
        try:
            prefs.compute_device_type = backend
        except TypeError:
            continue  # this build has no such backend
        prefs.get_devices()
        listings[backend] = [(device.name, device.type) for device in prefs.devices]

    backend, names = devices.choose(listings)
    if backend == "NONE":
        prefs.compute_device_type = "NONE"
        scene.cycles.device = "CPU"
        print("[bkit] cycles on CPU (no GPU backend reported a device)")
        return

    # Probing the other backends overwrote the device list; refresh it.
    prefs.compute_device_type = backend
    prefs.get_devices()
    for device in prefs.devices:
        device.use = device.name in names
    scene.cycles.device = "GPU"
    print(f"[bkit] cycles on {backend}: {', '.join(names)}")
