"""Cameras: a fixed one, and one that orbits its subject."""

from __future__ import annotations

import math

import bpy

from .scene import look_at


def add(name="Camera", *, location=(6.0, -6.0, 3.0), target=(0, 0, 0), lens=50.0):
    """A camera at `location` looking at `target`, set as the scene's camera."""
    data = bpy.data.cameras.new(name)
    data.lens = lens
    camera = bpy.data.objects.new(name, data)
    bpy.context.scene.collection.objects.link(camera)
    camera.location = location
    look_at(camera, target)
    bpy.context.scene.camera = camera
    return camera


def orbit_rig(target=(0, 0, 0), *, distance=10.0, height=3.0, lens=45.0,
              start_deg=-45.0, sweep_deg=55.0, frames=(1, 48), look_offset=(0, 0, 0)):
    """A camera circling `target` from `start_deg` through `sweep_deg` over `frames`.

    `height` is measured from the target, and `look_offset` shifts the aim away
    from it; both are in the pivot's space. The motion is linear. Returns
    (pivot, camera); keyframe the pivot yourself for anything else.
    """
    scene = bpy.context.scene
    pivot = bpy.data.objects.new("CamPivot", None)
    scene.collection.objects.link(pivot)
    pivot.location = target

    data = bpy.data.cameras.new("Camera")
    data.lens = lens
    camera = bpy.data.objects.new("Camera", data)
    scene.collection.objects.link(camera)
    camera.parent = pivot

    start = math.radians(start_deg)
    camera.location = (distance * math.cos(start), distance * math.sin(start), height)
    look_at(camera, look_offset)
    scene.camera = camera

    pivot.rotation_euler = (0.0, 0.0, 0.0)
    pivot.keyframe_insert("rotation_euler", frame=frames[0])
    pivot.rotation_euler = (0.0, 0.0, math.radians(sweep_deg))
    pivot.keyframe_insert("rotation_euler", frame=frames[1])
    return pivot, camera
