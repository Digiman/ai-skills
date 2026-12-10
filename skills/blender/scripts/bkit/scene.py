"""Scene-level helpers: a clean slate, the timeline, and aiming things."""

from __future__ import annotations

import bpy
from mathutils import Vector


def reset():
    """Start from an empty scene, with new keyframes defaulting to linear.

    Linear by default because a turntable or a bob that eases in and out at
    every key looks wrong, and it is easy to forget to set the interpolation.
    """
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.context.preferences.edit.keyframe_new_interpolation_type = "LINEAR"
    return bpy.context.scene


def timeline(start=1, end=48, fps=24, scene=None):
    """Set the frame range and frame rate. Keyframes outside it still exist."""
    scene = scene or bpy.context.scene
    scene.frame_start, scene.frame_end = start, end
    scene.render.fps = fps
    return scene


def look_at(obj, target):
    """Aim a camera or light at `target`.

    `target` is in the object's parent space, which is world space for an
    unparented object. For a camera on an orbit pivot, the pivot's origin is
    the natural target.
    """
    direction = Vector(target) - obj.location
    obj.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()
    return obj
