"""Keyframes."""

from __future__ import annotations

import math


def key(obj, path, frame, value=None):
    """Keyframe `obj.path` at `frame`, setting it to `value` first when given.

    scene.reset() makes new keys linear. For easing, set
    bpy.context.preferences.edit.keyframe_new_interpolation_type before this.
    """
    if value is not None:
        setattr(obj, path, value)
    obj.keyframe_insert(path, frame=frame)


def turntable(obj, *, frames=(1, 48), turns=1.0, axis=2):
    """Spin `obj` about one axis (0 x, 1 y, 2 z) over `frames`."""
    rotation = list(obj.rotation_euler)
    obj.keyframe_insert("rotation_euler", frame=frames[0])
    rotation[axis] += turns * 2.0 * math.pi
    obj.rotation_euler = rotation
    obj.keyframe_insert("rotation_euler", frame=frames[1])
