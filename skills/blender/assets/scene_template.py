"""Scene script template.

Copy this into the project as scenes/<name>.py, replace the scene with your
own, and render it from the project directory:

    bk render scenes/<name>.py --preset draft --frames 1 --out renders/<name>

The shape of a scene script never changes: read the flags, reset the scene,
build it, hand the flags to render.run(). Use plain bpy wherever bkit has
nothing for what you need.

To use Poly Haven assets, fetch them first and point at the cache:

    bk assets fetch hdri studio_small_08 --res 2k
    bk assets fetch texture laminate_floor_02 --res 2k
"""
from pathlib import Path

from bkit import anim, camera, lights, materials, objects, render, scene
from bkit.assets import cache_dir
from bkit.args import scene_args

args = scene_args()
CACHE = cache_dir()

from bkit import anim, camera, lights, materials, objects, render, scene
from bkit.args import scene_args

args = scene_args()

# --- scene -------------------------------------------------------------------
scene.reset()
scene.timeline(1, 48)

ground = objects.plane("Ground", size=60, mat=materials.matte("Ground", (0.045, 0.05, 0.06), rough=0.45))

cube = objects.cube("Cube", size=1.3, location=(-2.3, 0.4, 0.65), rotation=(0, 0, 0.49),
                    mat=materials.matte("Cube", (0.85, 0.18, 0.12), rough=0.35))

ball = objects.sphere("Ball", radius=0.85, location=(0, 0, 0.85),
                      mat=materials.metal("Gold", (1.0, 0.76, 0.33), rough=0.18))

ring = objects.torus("Ring", major_radius=0.75, minor_radius=0.24, location=(2.4, 0.3, 0.99),
                     rotation=(0.35, 0, 0),
                     mat=materials.emissive("Ring", (0.1, 0.45, 0.95), strength=1.5))

spike = objects.cone("Spike", radius=0.6, depth=1.5, location=(-0.8, 2.3, 0.75),
                     mat=materials.matte("Spike", (0.92, 0.92, 0.9), rough=0.6))

lens = objects.sphere("Lens", radius=0.5, location=(1.2, -1.7, 0.5), mat=materials.glass("Glass"))

lights.three_point(target=(0, 0, 0.6), distance=8)
lights.world()

# With an HDRI, drop the light rig and use the photo instead -- it lights the
# scene, reflects in metal and glass, and shows as the background:
#
# from bkit import assets_scene
# assets_scene.hdri_world(CACHE / "hdri/studio_small_08/2k/studio_small_08_2k.hdr")

# --- motion ------------------------------------------------------------------
camera.orbit_rig(target=(0, 0, 0.6), distance=9.9, height=3.4, lens=45,
                 start_deg=-46.6, sweep_deg=55, frames=(1, 48))

anim.key(ball, "location", 1, (0, 0, 0.85))
anim.key(ball, "location", 24, (0, 0, 1.35))
anim.key(ball, "location", 48, (0, 0, 0.85))

anim.turntable(ring, frames=(1, 48), turns=0.5, axis=1)

# --- render ------------------------------------------------------------------
render.run(args)
