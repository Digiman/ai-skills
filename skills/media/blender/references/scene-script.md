# Scene scripts

A scene is one Python file. `bk render` runs it in headless Blender. The file
is the only description of the scene, so it lives in the project and is the
source of truth for what was rendered.

## Layout

    scenes/<name>.py        the scene
    renders/<name>/         frames, contact sheets, clips

## Shape

    from bkit import anim, camera, lights, materials, objects, render, scene
    from bkit.args import scene_args

    args = scene_args()          # the flags after `--`
    scene.reset()                # empty scene, linear keyframes
    scene.timeline(1, 48)        # the range the animation is authored for

    ... build ...

    render.run(args)             # set the renderer up, render a still or a sequence

`render.run(args, **overrides)` passes the overrides to `render.setup()`, for
example `look="None"`, `motion_blur=True` or `gpu=False`.

## Flags

| Flag | Default | Meaning |
| --- | --- | --- |
| `--frames N` or `--frames N-M` | `1` | one still, or a sequence |
| `--preset draft\|anim\|final` | `draft` | quality preset |
| `--res WxH` | preset | resolution |
| `--samples N` | preset | samples per pixel |
| `--engine cycles\|eevee` | `cycles` | render engine |
| `--view Standard\|AgX\|Filmic\|Khronos PBR Neutral` | `AgX` | colour view transform |
| `--out DIR` | `renders` | output directory |
| `--save-blend FILE` | none | also save the scene as a .blend |

`--verbose` is consumed by `bk` itself. Flags bkit does not know end up in
`args.extra`, for the scene to parse as it likes.

## bkit in one page

Every function returns the Blender object, so plain `bpy` continues from there.

**scene** - `reset()`, `timeline(start, end, fps=24)`,
`look_at(obj, target)`. The target is in the object's parent space, which is
world space for an unparented object.

**objects** - `plane(name, *, size, location, mat)`,
`cube(name, *, size, location, rotation, mat, bevel)`,
`sphere(name, *, radius, location, mat)`,
`cylinder(name, *, radius, depth, location, rotation, mat)`,
`cone(name, *, radius, depth, location, rotation, mat)`,
`torus(name, *, major_radius, minor_radius, location, rotation, mat)`.
Primitives are centred on `location`, so a cone of depth 1.5 standing on the
ground sits at z=0.75.

**materials** - `make(name, base, *, metallic, rough, emission,
emission_strength, transmission, ior, alpha)`, plus the shorthands `matte`,
`metal`, `glass`, `emissive`. Colours are linear RGB triples.

**lights** - `area(name, location, *, target, power, size, color)`,
`sun(name, direction, *, strength, angle_deg, color)`,
`spot(name, location, *, target, power, size_deg, blend, color)`,
`point(name, location, *, power, radius, color)`,
`three_point(target, *, distance, key, fill, rim)`,
`world(color, *, strength)`. Powers are watts. `three_point` scales them with
distance, so the exposure stays the same when the rig is moved in or out.

**camera** - `add(name, *, location, target, lens)` sets the scene's camera.
`orbit_rig(target, *, distance, height, lens, start_deg, sweep_deg, frames,
look_offset)` returns `(pivot, camera)` with the orbit already keyframed.

**anim** - `key(obj, path, frame, value=None)`,
`turntable(obj, *, frames, turns, axis)`. New keys are linear, because
`scene.reset()` sets that preference.

**render** - `setup(**options)`, `still(frame, path)`,
`animation(start, end, out_dir)`, `run(args, **overrides)`. A still is
written as `still_fNNNN.png`, a sequence as `frame_NNNN.png`.

**assets_scene** - `hdri_world(path, *, strength, rotation_deg)`,
`pbr_material(name, folder, *, tile_m, size_m)`,
`place_model(path, at, *, rotation_deg, scale)`. They take files that
`bk assets fetch` has put in the cache; see [assets.md](assets.md).

## Where bkit stops

bkit covers primitives, Principled materials, lights, a camera rig, keyframes,
render settings and Poly Haven assets. Everything else is `bpy` on the objects
bkit returned:

- **Procedural materials**: add nodes to `mat.node_tree`
  (`nodes.new("ShaderNodeTexNoise")`, `ShaderNodeBump`, ...) and link them to
  the Principled BSDF's inputs. For a texture set from Poly Haven, use
  `assets_scene.pbr_material`.
- **Modifiers, constraints, parenting, geometry nodes**: `obj.modifiers.new`,
  `obj.constraints.new`, `obj.parent`.
- **Image-based lighting of your own**: an Environment Texture node in
  `world.node_tree`. For a Poly Haven HDRI, use `assets_scene.hdri_world`.
- **Compositing**: in Blender 5.x the tree is `scene.compositing_node_group`.
- **Importing models**: `assets_scene.place_model` stands a glTF on the
  floor. For anything else, `bpy.ops.import_scene.gltf(filepath=...)`,
  `bpy.ops.wm.obj_import`, `bpy.ops.import_scene.fbx`.
- **Depth of field**: `camera.data.dof.use_dof = True`, then `focus_object` or
  `focus_distance`, and `aperture_fstop`.

Check anything unfamiliar against the installed Blender rather than from
memory; the Blender 5.x notes in this skill's `references/` list how.
