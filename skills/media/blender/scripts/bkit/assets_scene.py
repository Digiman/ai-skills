"""Putting Poly Haven assets into a scene.

Needs bpy, so it only runs inside Blender. The functions take paths to files
that bkit.assets has already downloaded.
"""

from __future__ import annotations

import math
import re
from pathlib import Path

import bpy
from mathutils import Vector


def hdri_world(path, *, strength=1.0, rotation_deg=0.0, name="HDRI"):
    """Light the scene with a 360 photo: lighting, reflections and background at once.

    This replaces a rig of lights for anything that wants to look photographed.
    """
    world = bpy.data.worlds.new(name)
    tree = world.node_tree
    background = next(n for n in tree.nodes if n.bl_idname == "ShaderNodeBackground")

    environment = tree.nodes.new("ShaderNodeTexEnvironment")
    environment.image = bpy.data.images.load(str(path))

    coord = tree.nodes.new("ShaderNodeTexCoord")
    mapping = tree.nodes.new("ShaderNodeMapping")
    mapping.inputs["Rotation"].default_value = (0.0, 0.0, math.radians(rotation_deg))
    tree.links.new(coord.outputs["Generated"], mapping.inputs["Vector"])
    tree.links.new(mapping.outputs["Vector"], environment.inputs["Vector"])
    tree.links.new(environment.outputs["Color"], background.inputs["Color"])
    background.inputs["Strength"].default_value = strength

    bpy.context.scene.world = world
    return world


def pbr_material(name, folder, *, tile_m=1.0, size_m=None, rough=None, metallic=None):
    """A Principled BSDF driven by a diffuse / ARM / normal map set in `folder`.

    The maps tile so that one texture covers `tile_m` metres of surface. The
    surface is `size_m` metres across -- a plane's width -- which is what the
    tiling is counted against; without it the texture stretches over the whole
    surface and the grain comes out the size of the room. With `size_m` unset,
    one texture covers the surface exactly.

    Poly Haven's ARM pack holds ambient occlusion in red, roughness in green and
    metallic in blue.
    """
    folder = _folder(folder)
    mat = bpy.data.materials.new(name)
    tree = mat.node_tree
    bsdf = next(n for n in tree.nodes if n.bl_idname == "ShaderNodeBsdfPrincipled")

    repeats = (size_m / tile_m) if size_m else 1.0
    coord = tree.nodes.new("ShaderNodeTexCoord")
    mapping = tree.nodes.new("ShaderNodeMapping")
    mapping.inputs["Scale"].default_value = (repeats, repeats, repeats)
    tree.links.new(coord.outputs["UV"], mapping.inputs["Vector"])

    def image(suffix, colorspace):
        found = _find(folder, suffix)
        if found is None:
            return None
        node = tree.nodes.new("ShaderNodeTexImage")
        node.image = bpy.data.images.load(str(found))
        node.image.colorspace_settings.name = colorspace
        tree.links.new(mapping.outputs["Vector"], node.inputs["Vector"])
        return node

    diffuse = image("diff", "sRGB")
    arm = image("arm", "Non-Color")
    normal = image("nor_gl", "Non-Color")

    if diffuse is not None:
        bsdf.inputs["Base Color"].default_value = (0.8, 0.8, 0.8, 1.0)
        tree.links.new(diffuse.outputs["Color"], bsdf.inputs["Base Color"])

    if arm is not None:
        separate = tree.nodes.new("ShaderNodeSeparateColor")
        tree.links.new(arm.outputs["Color"], separate.inputs["Color"])
        tree.links.new(separate.outputs["Green"], bsdf.inputs["Roughness"])
        tree.links.new(separate.outputs["Blue"], bsdf.inputs["Metallic"])

    if normal is not None:
        normal_map = tree.nodes.new("ShaderNodeNormalMap")
        tree.links.new(normal.outputs["Color"], normal_map.inputs["Color"])
        tree.links.new(normal_map.outputs["Normal"], bsdf.inputs["Normal"])

    if rough is not None:
        bsdf.inputs["Roughness"].default_value = rough
    if metallic is not None:
        bsdf.inputs["Metallic"].default_value = metallic
    return mat


def place_model(path, at=(0, 0, 0), *, rotation_deg=0.0, scale=1.0, name=None):
    """Import a glTF and stand it on the floor at `at`, turned about Z.

    The model's own origin is ignored: it is moved so its bottom centre sits on
    the floor at `at`. Returns the empty that carries it.
    """
    before = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=str(path))
    new = [obj for obj in bpy.data.objects if obj not in before]
    bpy.context.view_layer.update()

    meshes = [obj for obj in new if obj.type == "MESH"]
    if not meshes:
        raise ValueError(f"{path} imported no meshes")

    corners = [obj.matrix_world @ Vector(corner) for obj in meshes for corner in obj.bound_box]
    low = Vector((min(c.x for c in corners), min(c.y for c in corners), min(c.z for c in corners)))
    high = Vector((max(c.x for c in corners), max(c.y for c in corners), max(c.z for c in corners)))

    holder = bpy.data.objects.new(name or Path(path).stem, None)
    bpy.context.scene.collection.objects.link(holder)
    offset = Vector(((low.x + high.x) / 2, (low.y + high.y) / 2, low.z))
    for obj in new:
        if obj.parent is None:
            obj.location -= offset
            obj.parent = holder

    holder.location = at
    holder.rotation_euler = (0.0, 0.0, math.radians(rotation_deg))
    holder.scale = (scale, scale, scale)
    holder["polyhaven_size_m"] = [high.x - low.x, high.y - low.y, high.z - low.z]
    holder["polyhaven_polys"] = sum(len(obj.data.polygons) for obj in meshes)
    return holder


def _folder(folder):
    path = Path(folder)
    if not path.is_dir():
        raise FileNotFoundError(f"no such asset folder: {path}")
    return path


# Poly Haven names its files <asset>_<map>_<res>.jpg, so the map sits in the
# middle of the name, not at the end.
_MAP_RE = re.compile(r"_(?P<map>[a-z0-9]+)_(?P<res>\d+k)$")


def _find(folder, suffix):
    """The image in `folder` whose name carries `_suffix_`, whatever resolution."""
    for path in sorted(Path(folder).iterdir()):
        if path.suffix.lower() not in (".jpg", ".jpeg", ".png", ".exr"):
            continue
        match = _MAP_RE.search(path.stem)
        if match and match.group("map") == suffix:
            return path
    return None
