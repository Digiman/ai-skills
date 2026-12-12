# Poly Haven assets

Everything on Poly Haven is CC0, so the assets can go into anything the user
makes. Attribution is welcome but not required.

## What is there

- **HDRI** (about 1000): 360-degree photographs of real places with real light.
  Roughly 300 are pure sky, 300 are interiors, 230 are lit by artificial
  light, and about 210 have a matching photograph to use as a backdrop.
- **Textures** (about 875): PBR sets -- colour, normals, roughness, ambient
  occlusion, displacement. Mostly floors, walls, wood, concrete, rock, brick
  and sand.
- **Models** (about 520): ready-made objects with their textures, as glTF,
  FBX, USD or .blend. Furniture, tools, plants, rocks, containers, electronics.
  About 240 are under 10k polygons; a few trees and grass patches run into the
  millions.

What is **not** there: people, characters, vehicles (five models tagged
"car"), and animals other than one rat. For those, other sources or
procedural geometry are needed.

## Fetching

Assets land in a cache shared by every project, so an HDRI fetched once is
available everywhere:

    bk assets search hdri --category studio --limit 10
    bk assets search texture --category wood --order popular
    bk assets search model --category furniture
    bk assets fetch hdri studio_small_08 --res 2k
    bk assets fetch texture laminate_floor_02 --res 2k
    bk assets fetch model sofa_02 --res 1k
    bk assets list

The cache is `~/.cache/blender-kit`, or whatever `BLENDER_KIT_CACHE` points at.
Layout:

    ~/.cache/blender-kit/hdri/<id>/<res>/<id>_<res>.hdr
    ~/.cache/blender-kit/texture/<id>/<res>/*_<map>_<res>.jpg
    ~/.cache/blender-kit/model/<id>/<res>/<id>_<res>.gltf + textures/
    ~/.cache/blender-kit/manifest.json     what is installed
    ~/.cache/blender-kit/catalogue-*.json   the catalogue, for offline search

Resolution matters: 1k is for a small prop, 2k for a surface in view, 4k for a
close-up. Going bigger costs bandwidth and memory for detail nobody sees.

## Using them

The scene-side helpers are in `bkit.assets_scene`. A scene built on them starts
from `assets/scene_template_assets.py`, which fetches nothing by itself and
stops with the `bk assets fetch` command when an asset is missing:

    from bkit import assets_scene
    from bkit.assets import cache_dir

    assets_scene.hdri_world(cache_dir() / "hdri/studio_small_08/2k/studio_small_08_2k.hdr",
                            strength=1.0, rotation_deg=90)
    floor = assets_scene.pbr_material("Floor",
                                      cache_dir() / "texture/laminate_floor_02/2k",
                                      tile_m=1.7, size_m=200)
    objects.plane("Ground", size=200, mat=floor)
    assets_scene.place_model(cache_dir() / "model/sofa_02/1k/sofa_02_1k.gltf",
                             at=(2.0, -1.0, 0), rotation_deg=20)

`hdri_world` replaces a rig of lights: the photo lights the scene, reflects in
metal and glass, and shows as the background. Turn the world's strength down
when the scene also has lamps, or the two fight each other.

`pbr_material` takes two sizes. `tile_m` is the real size of one tile of the
texture, as Poly Haven states it, and `size_m` is the width of the surface it
goes on, in Blender units. Both are needed: with `tile_m` alone the texture is
stretched once over the whole surface, and a 200 m floor gets planks the size
of a room.

`place_model` puts the model's bottom centre on the floor at the given point,
so the origin of the downloaded file does not matter.

## What it costs

Measured on an M4 Pro, 1280x720, 64 samples, the template scene:

| Scene | Per frame at `anim` | Per frame at `final` |
| --- | --- | --- |
| Three-point lights, flat floor | 2.10 s | about 11 s |
| Studio HDRI instead of the lights | 2.67 s | |
| + PBR floor texture | 2.87 s | |
| + two models (72k polygons) | 2.65 s | about 19 s |

Roughly a quarter more time for the full set at `anim`, and nearly twice as
much at `final`. The first render on a machine adds a minute or two while
Cycles compiles its shaders and loads the maps.

Heavy models cost more than that: a 4.6-million-polygon tree will dominate the
frame time. Keep the polycount in mind -- `place_model` records it on the
holder object as `polyhaven_polys`, and its size in metres as
`polyhaven_size_m`.

## Rules

- **CC0, but attribute anyway** when the user publishes the result.
- **Do not put assets in the skill folder.** The cache belongs in the user's
  cache directory.
- **Do not fetch without being asked.** A 4k texture set is 80 MB.
- **Prefer the smallest resolution that holds up.** Drafts work at 1k.
