"""bkit -- thin helpers over Blender's Python API (bpy).

Import the modules you need:

    from bkit import camera, lights, materials, objects, render, scene
    from bkit.args import scene_args

Nothing is imported here on purpose. The modules that touch bpy only work
inside Blender, while args, presets, devices, blender and video are plain
Python and also run in the system interpreter (the `bk` CLI and the tests use
them that way).
"""

__version__ = "0.1.0"
