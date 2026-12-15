"""Scene script template for a scene that uses Poly Haven assets.

A studio HDRI lights the scene, a PBR texture covers the floor and two models
dress the set. Copy this into the project as scenes/<name>.py, fetch the
assets once, and render from the project directory:

    bk assets fetch hdri studio_small_08 --res 2k
    bk assets fetch texture laminate_floor_02 --res 2k
    bk assets fetch model sofa_02 --res 1k
    bk assets fetch model potted_plant_02 --res 1k
    bk render scenes/<name>.py --preset draft --frames 1 --out renders/<name>

For a scene without assets, start from scene_template.py. The shape is the
same either way: read the flags, reset the scene, build it, hand the flags to
render.run().
"""

from bkit import anim, assets_scene, camera, materials, objects, render, scene
from bkit.assets import cache_dir
from bkit.args import scene_args

args = scene_args()


def asset(kind, asset_id, resolution="2k"):
    """The cache folder of an asset, or the command that fetches it."""
    folder = cache_dir() / kind / asset_id / resolution
    if not folder.is_dir():
        raise SystemExit(
            f"{asset_id} is not in the cache. "
            f"Run: bk assets fetch {kind} {asset_id} --res {resolution}")
    return folder


# --- scene -------------------------------------------------------------------
scene.reset()
scene.timeline(1, 48)

# The floor carries a PBR texture. tile_m is the real size of one tile of it,
# as Poly Haven states, and size_m is the floor's, so the planks come out at
# the right scale.
FLOOR_M = 200
floor = assets_scene.pbr_material("Floor", asset("texture", "laminate_floor_02"),
                                  tile_m=1.7, size_m=FLOOR_M)
objects.plane("Ground", size=FLOOR_M, mat=floor)

# The subject. Replace this with what the scene is about.
objects.cube("Cube", size=1.3, location=(-2.3, 0.4, 0.65), rotation=(0, 0, 0.49),
             mat=materials.matte("Cube", (0.85, 0.18, 0.12), rough=0.35))
ball = objects.sphere("Ball", radius=0.85, location=(0, 0, 0.85),
                      mat=materials.metal("Gold", (1.0, 0.76, 0.33), rough=0.18))
ring = objects.torus("Ring", major_radius=0.75, minor_radius=0.24, location=(2.4, 0.3, 0.99),
                     rotation=(0.35, 0, 0),
                     mat=materials.emissive("Ring", (0.1, 0.45, 0.95), strength=1.5))
objects.cone("Spike", radius=0.6, depth=1.5, location=(-0.8, 2.3, 0.75),
             mat=materials.matte("Spike", (0.92, 0.92, 0.9), rough=0.6))
objects.sphere("Lens", radius=0.5, location=(1.2, -1.7, 0.5), mat=materials.glass("Glass"))

# A studio photo lights the scene and shows as the background. It takes the
# place of a rig of lights: lower `strength` if the scene has lamps too, and
# turn it with `rotation_deg` to move the reflections.
assets_scene.hdri_world(asset("hdri", "studio_small_08") / "studio_small_08_2k.hdr", strength=1.0)

# Set dressing. place_model stands a model on the floor at the given point.
assets_scene.place_model(asset("model", "sofa_02", "1k") / "sofa_02_1k.gltf",
                         at=(0.74, -3.29, 0), rotation_deg=56)
assets_scene.place_model(asset("model", "potted_plant_02", "1k") / "potted_plant_02_1k.gltf",
                         at=(2.72, -1.44, 0))

# --- motion ------------------------------------------------------------------
camera.orbit_rig(target=(0, 0, 0.6), distance=9.9, height=3.4, lens=45,
                 start_deg=-46.6, sweep_deg=55, frames=(1, 48))

anim.key(ball, "location", 1, (0, 0, 0.85))
anim.key(ball, "location", 24, (0, 0, 1.35))
anim.key(ball, "location", 48, (0, 0, 0.85))

anim.turntable(ring, frames=(1, 48), turns=0.5, axis=1)

# --- render ------------------------------------------------------------------
render.run(args)
