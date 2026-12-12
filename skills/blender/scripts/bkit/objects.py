"""Primitive objects.

Every function returns the Blender object, so the caller can keep working on
it with plain bpy: modifiers, parenting, constraints, whatever bkit lacks.
"""

from __future__ import annotations

import math

import bmesh
import bpy


def plane(name, *, size=10.0, location=(0, 0, 0), mat=None):
    bpy.ops.mesh.primitive_plane_add(size=size, location=location)
    return _finish(bpy.context.active_object, name, mat)


def cube(name, *, size=1.0, location=(0, 0, 0), rotation=(0, 0, 0), mat=None, bevel=0.0):
    """A cube of edge `size`. `bevel` rounds the edges by that width."""
    bpy.ops.mesh.primitive_cube_add(size=size, location=location, rotation=rotation)
    obj = _finish(bpy.context.active_object, name, mat)
    if bevel > 0:
        modifier = obj.modifiers.new("Bevel", "BEVEL")
        modifier.width = bevel
        modifier.segments = 3
    return obj


def sphere(name, *, radius=0.5, location=(0, 0, 0), mat=None, segments=48, rings=24):
    bpy.ops.mesh.primitive_uv_sphere_add(
        segments=segments, ring_count=rings, radius=radius, location=location)
    return _finish(bpy.context.active_object, name, mat, smooth=True)


def cylinder(name, *, radius=0.5, depth=1.0, location=(0, 0, 0), rotation=(0, 0, 0),
             mat=None, vertices=48):
    bpy.ops.mesh.primitive_cylinder_add(
        vertices=vertices, radius=radius, depth=depth, location=location, rotation=rotation)
    return _finish(bpy.context.active_object, name, mat, smooth=True)


def cone(name, *, radius=0.5, depth=1.0, location=(0, 0, 0), rotation=(0, 0, 0),
         mat=None, vertices=48):
    """A cone standing on its base, centred on `location` like every other primitive."""
    bpy.ops.mesh.primitive_cone_add(
        vertices=vertices, radius1=radius, radius2=0.0, depth=depth,
        location=location, rotation=rotation)
    return _finish(bpy.context.active_object, name, mat, smooth=True)


def torus(name, *, major_radius=1.0, minor_radius=0.25, location=(0, 0, 0),
          rotation=(0, 0, 0), mat=None):
    bpy.ops.mesh.primitive_torus_add(
        major_radius=major_radius, minor_radius=minor_radius,
        major_segments=64, minor_segments=24, location=location, rotation=rotation)
    return _finish(bpy.context.active_object, name, mat, smooth=True)


def _finish(obj, name, mat, smooth=False):
    obj.name = name
    if mat is not None:
        obj.data.materials.append(mat)
    if smooth:
        _shade_smooth(obj.data)
    return obj


def _shade_smooth(mesh, angle_deg=40.0):
    """Smooth faces, keeping edges sharper than `angle_deg` hard.

    Without the hard edges a cylinder's flat caps shade as if they were domes.
    """
    limit = math.radians(angle_deg)
    bm = bmesh.new()
    bm.from_mesh(mesh)
    for face in bm.faces:
        face.smooth = True
    for edge in bm.edges:
        if len(edge.link_faces) == 2 and edge.calc_face_angle() > limit:
            edge.smooth = False
    bm.to_mesh(mesh)
    bm.free()
