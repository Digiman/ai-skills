# Using the skill in several projects

## What is already global

- **The skill itself.** `~/.agents/skills/blender` is a link to the skill
  folder, and the harness directories link to that. Every agent finds it, in
  every project, without anything being set up per project.
- **The CLI.** `bk` sits in `~/.local/bin`. That is on `PATH` in the user's
  own terminal, because the shell profile adds it. An agent's shell often
  skips the profile, so there `bk` is not found even where it is installed:
  run it by its path, `python3 <skill-dir>/scripts/bk ...`. A link in a
  directory that is always on `PATH` fixes that for good, and needs the user
  to run it once because the directory is root's:

      sudo ln -s ~/.agents/skills/blender/scripts/bk /usr/local/bin/bk

- **The asset cache.** `~/.cache/blender-kit`, shared by every project.
- **The Blender GUI hook.** `bk install` writes it once per machine and per
  Blender version, see below.

`bk doctor` reports all four: where the kit is, what Blender and GPU it can
see, whether the GUI hook is in place, and how much is in the asset cache.

## What lives in a project

A project holds two things and nothing else:

    scenes/<name>.py     the scene script
    renders/<name>/      frames, contact sheets, clips

The scene script is the source of truth for what was rendered. It is plain
Python, so the user can open it, change it and re-render without this skill.

## Running from another project

    cd ~/Projects/some/other/project
    bk doctor
    bk render scenes/shot.py --preset draft --frames 1 --out renders/shot

Nothing has to be installed per project. The scene script imports `bkit`, and
`bk` puts it on the import path for the Blender process it starts.

To use bkit from a Blender session you started yourself -- the GUI, or a
script in the Text Editor -- run `bk install` once per machine:

    bk install

It writes `~/Library/Application Support/Blender/<major.minor>/scripts/startup/blender_kit.py`,
a startup script that puts the skill's `scripts` directory on the import path.
Blender runs startup scripts before anything else, so `import bkit` works from
the first command in any session, GUI included. The script also turns off
bytecode writing: the skill folder ships to every consumer, and a
`__pycache__` in it would ship too.

The path is per Blender version, so re-run `bk install` after an upgrade; the
"GUI hook" line of `bk doctor` says when it is missing. The script points at
the skill folder, so updating the skill needs no second step.

On Windows the same directory is `%APPDATA%\Blender Foundation\Blender\<version>\scripts\startup`.

## Using bkit outside Blender

`bkit.args`, `bkit.presets`, `bkit.devices`, `bkit.blender`, `bkit.video` and
`bkit.assets` do not import `bpy`. They run in any Python 3.10 or newer, which
is what the `bk` CLI and the tests use. The modules that need `bpy` --
`scene`, `objects`, `materials`, `lights`, `camera`, `anim`, `render` and
`assets_scene` -- only work inside Blender.

## Keeping the cache honest

    bk doctor                         # cache location, asset count and size
    bk assets list                    # what is installed
    rm -rf ~/.cache/blender-kit       # start over; assets are re-fetchable

The catalogue is cached too, so searching works offline once it has been
fetched. Set `BLENDER_KIT_CACHE` to keep the cache somewhere else, for
example on a bigger disk.

## Things the skill does not do

- **No assets in the skill folder.** It would ship to every consumer.
- **No per-project installs.** A project never needs anything but its scene
  script.
- **No background service.** Nothing runs unless the user asks.
