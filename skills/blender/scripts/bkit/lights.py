"""Lights and the world background."""

from __future__ import annotations

import math

import bpy
from mathutils import Vector

from .scene import look_at


def area(name, location, *, target=(0, 0, 0), power=500.0, size=2.0, color=(1, 1, 1)):
    """A soft rectangular light aimed at `target`. Power in watts."""
    data = bpy.data.lights.new(name, "AREA")
    data.energy = power
    data.size = size
    data.color = color
    return _place(name, data, location, target)


def sun(name, direction=(-0.4, 0.3, -1.0), *, strength=3.0, angle_deg=1.0, color=(1, 1, 1)):
    """A sun shining along `direction`, the way the light travels.

    Strength is in W/m2 and does not fall off with distance. `angle_deg` is the
    apparent size of the disc, which decides how soft the shadows are.
    """
    data = bpy.data.lights.new(name, "SUN")
    data.energy = strength
    data.angle = math.radians(angle_deg)
    data.color = color
    return _place(name, data, Vector(direction).normalized() * -10.0, (0, 0, 0))


def spot(name, location, *, target=(0, 0, 0), power=500.0, size_deg=45.0, blend=0.3,
         color=(1, 1, 1)):
    """A cone of light aimed at `target`. Power in watts."""
    data = bpy.data.lights.new(name, "SPOT")
    data.energy = power
    data.spot_size = math.radians(size_deg)
    data.spot_blend = blend
    data.color = color
    return _place(name, data, location, target)


def point(name, location, *, power=100.0, radius=0.1, color=(1, 1, 1)):
    """An omnidirectional bulb. Power in watts."""
    data = bpy.data.lights.new(name, "POINT")
    data.energy = power
    data.shadow_soft_size = radius
    data.color = color
    obj = bpy.data.objects.new(name, data)
    bpy.context.scene.collection.objects.link(obj)
    obj.location = location
    return obj


def three_point(target=(0, 0, 0), *, distance=8.0, key=900.0, fill=220.0, rim=600.0):
    """Key, fill and rim lights around `target`: a studio setup that flatters most objects.

    Powers are quoted for distance=8 and scale with its square, so the
    exposure stays the same when the rig is moved in or out. Returns the three
    light objects.
    """
    scale = (distance / 8.0) ** 2
    target = Vector(target)
    return [
        area("Key", target + Vector((0.55, -0.55, 0.65)) * distance, target=target,
             power=key * scale, size=0.5 * distance, color=(1.0, 0.96, 0.9)),
        area("Fill", target + Vector((-0.8, -0.45, 0.35)) * distance, target=target,
             power=fill * scale, size=0.6 * distance, color=(0.75, 0.85, 1.0)),
        area("Rim", target + Vector((0.06, 0.75, 0.5)) * distance, target=target,
             power=rim * scale, size=0.375 * distance, color=(1.0, 0.8, 0.7)),
    ]


def world(color=(0.02, 0.025, 0.035), *, strength=1.0, name="World"):
    """A flat background colour. The default is a near-black studio.

    A sky or an HDRI is node work on the returned world's `node_tree`.
    """
    world = bpy.data.worlds.new(name)
    if world.node_tree is None:
        # Blender 4.x needs this; 5.x always has a tree and warns on the setter.
        world.use_nodes = True
    background = next(n for n in world.node_tree.nodes if n.bl_idname == "ShaderNodeBackground")
    background.inputs["Color"].default_value = (*color, 1.0)
    background.inputs["Strength"].default_value = strength
    bpy.context.scene.world = world
    return world


def _place(name, data, location, target):
    obj = bpy.data.objects.new(name, data)
    bpy.context.scene.collection.objects.link(obj)
    obj.location = location
    return look_at(obj, target)
