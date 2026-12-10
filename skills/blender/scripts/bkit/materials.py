"""Principled BSDF materials. Colours are linear RGB triples."""

from __future__ import annotations

import bpy


def make(name, base=(0.8, 0.8, 0.8), *, metallic=0.0, rough=0.5, emission=None,
         emission_strength=0.0, transmission=0.0, ior=1.45, alpha=1.0):
    """A Principled BSDF material, the one shader that covers most surfaces.

    `emission` is the glow colour and `transmission` 1.0 makes the surface
    glass. Anything else -- textures, noise, bump -- is node work on the
    returned material's `node_tree`.
    """
    mat = bpy.data.materials.new(name)
    bsdf = _principled(mat)
    bsdf.inputs["Base Color"].default_value = (*base, 1.0)
    bsdf.inputs["Metallic"].default_value = metallic
    bsdf.inputs["Roughness"].default_value = rough
    bsdf.inputs["IOR"].default_value = ior
    bsdf.inputs["Alpha"].default_value = alpha
    bsdf.inputs["Transmission Weight"].default_value = transmission
    if emission is not None:
        bsdf.inputs["Emission Color"].default_value = (*emission, 1.0)
        bsdf.inputs["Emission Strength"].default_value = emission_strength
    return mat


def matte(name, base, *, rough=0.6):
    """A plain diffuse-ish surface: painted walls, plastic, plaster."""
    return make(name, base, rough=rough)


def metal(name, base=(1.0, 0.76, 0.33), *, rough=0.2):
    """Polished metal. The default colour is gold."""
    return make(name, base, metallic=1.0, rough=rough)


def glass(name, tint=(1.0, 1.0, 1.0), *, rough=0.0, ior=1.5):
    """Clear glass.

    Cycles renders it as is. EEVEE needs raytracing, which render.setup()
    turns on, and the per-material flag set here.
    """
    mat = make(name, tint, rough=rough, transmission=1.0, ior=ior)
    mat.use_raytrace_refraction = True
    return mat


def emissive(name, color, *, strength=5.0):
    """A surface that glows, and lights its surroundings in Cycles."""
    return make(name, color, emission=color, emission_strength=strength)


def _principled(mat):
    if mat.node_tree is None:
        # Blender 4.x needs this; 5.x always has a tree and warns on the setter.
        mat.use_nodes = True
    return next(n for n in mat.node_tree.nodes if n.bl_idname == "ShaderNodeBsdfPrincipled")
