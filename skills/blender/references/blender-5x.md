# Blender 5.x notes

Written against Blender 5.3. Snippets from older tutorials break in ways that
look like typos; these are the ones that come up when scripting scenes.

## Check, do not recall

Probe the installed Blender instead of trusting memory:

    blender -b --factory-startup --python-expr "import bpy; print(bpy.app.version_string)"

The same trick answers API questions: print `dir(obj)`, the `bl_rna.properties`
of a struct, or the allowed values of an enum by assigning an invalid one and
reading the `TypeError`.

## Changes that bite

- **Compositor**: `scene.node_tree` is gone. The tree is
  `scene.compositing_node_group`.
- **`use_nodes`**: deprecated on materials and worlds, removed in 6.0. New
  materials and worlds already have a node tree; setting it only prints a
  warning. Find nodes by `bl_idname` (`ShaderNodeBsdfPrincipled`,
  `ShaderNodeBackground`), not by display name.
- **Render engines**: `CYCLES` and `BLENDER_EEVEE`. A 4.x-era script using
  another id fails here.
- **Animation**: actions are layered and slotted. `action.fcurves` no longer
  exists; the curves are in
  `action.layers[0].strips[0].channelbag(obj.animation_data.action_slot).fcurves`.
  For linear motion, set
  `bpy.context.preferences.edit.keyframe_new_interpolation_type = "LINEAR"`
  before inserting keys, as `scene.reset()` does.
- **Smooth shading**: `mesh.use_auto_smooth` is gone. Smooth the faces and mark
  the sharp edges (`edge.smooth = False` in bmesh), as `bkit.objects` does, or
  use `bpy.ops.object.shade_auto_smooth`.
- **Principled BSDF inputs**: `Base Color`, `Metallic`, `Roughness`, `IOR`,
  `Alpha`, `Transmission Weight`, `Emission Color`, `Emission Strength`,
  `Coat Weight`, `Sheen Weight`, `Subsurface Weight`.
- **Cycles devices**: `prefs.compute_device_type = "METAL"`, then
  `prefs.get_devices()`, then `device.use = True`. An unsupported backend
  raises `TypeError`. The only denoiser is `OPENIMAGEDENOISE`.
- **EEVEE glass**: `scene.eevee.use_raytracing = True` and
  `material.use_raytrace_refraction = True`; without both, glass is black.
- **Environment**: Blender ignores `PYTHONPATH` unless started with
  `--python-use-system-env`. `bk` adds bkit to `sys.path` with an expression
  that runs before the scene script instead.
- **View transforms**: `Standard`, `ACES 1.3`, `ACES 2.0`,
  `Khronos PBR Neutral`, `AgX`, `Filmic`, `Filmic Log`, `False Color`, `Raw`.
