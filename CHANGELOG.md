# Changelog

Collection releases, newest first. The collection version is `apm.yml` and
`.claude-plugin/plugin.json`; each skill also has its own version in its
`SKILL.md` (`metadata.version`). Format: one line per changed skill. See
`AGENTS.md` for the versioning rules.

## 0.7.0

- Layout: skills are grouped into `skills/<category>/<name>/` — `development`
  (`azure-devops-pullrequests`, `azure-devops-workitems`), `engineering`
  (`dotnet-versions`) and `media` (`blender`, `digiman-image-generation`,
  `digiman-video-generation`). Skill names, frontmatter and installed
  directories are unchanged. APM selectors use the source path, for example
  `engineering/dotnet-versions`. Claude manifests declare the category folders,
  the validator enforces the layout, and `install.sh` repoints moved symlinks.

## 0.6.0

- `digiman-image-generation` 0.1.0: new. Generates and batches images through
  OpenRouter, validates the live model catalog, keeps characters consistent
  with ordered reference images, requests the output format the file name
  promises, and records the model, prompt, real format and cost in a sidecar.
  Tested on `gemini-2.5-flash-image`, `gemini-nano-banana-3` and
  `seedream-5-0-flash`: single images, a real batch, two references and a
  transparent background.
- `digiman-video-generation` 0.1.0: new. Estimates cost and checks balance, submits one
  OpenRouter video job at a time, validates durations, frames, audio and the
  inputs a model requires, chains segments on the previous last frame, extends
  a finished clip, and stitches clips into an mp4. Tested on `tbc/mischief-1`,
  `veo-3.1-lite` (first and last frame, audio), `seedance-2.0-mini` (reference,
  audio), `wan-3.0` (text only, first frame, audio), `happywan` (first frame,
  audio) and `gemini-omni-1.1-flash` (text only, `extend`), and on resuming an
  interrupted job. `extend` is verified on Gemini Omni only: HappyWan rejects
  it and Grok is region-blocked.

## 0.5.0

- `blender` 0.1.0: new. Build Blender scenes as headless Python scripts with
  the bundled bkit helpers, render stills and frame sequences with Cycles on
  the GPU, and assemble clips with ffmpeg through the `bk` CLI. Poly Haven
  assets: `bk assets search|fetch|list|path` puts HDRIs, PBR texture sets and
  models into a cache shared by every project (`~/.cache/blender-kit`);
  `bkit.assets_scene` applies them to a scene (`hdri_world`, `pbr_material`,
  `place_model`). `bk install` writes a Blender startup script so `import bkit`
  works in any session, GUI included. Colour grades applied after the render
  (`bk grade`, `bk encode --grade`): clean, bloom and film.

## 0.4.0

- `azure-devops-workitems` 0.4.0: writes and branch creation. `--comment` /
  `--comment-file` adds a comment to the discussion thread, `--set
  FIELD=VALUE` updates fields (state, title, tags, assignee, custom fields),
  `--add-tag` merges tags. Every ADO write is a dry run until `--yes`; the
  dry run asks the server to validate the change first. `--create-branch`
  creates and checks out the branch named after the item and prints the PR
  title and body. Branch prefixes are `features/` and `bugfix/`; the
  suggested PR title is `<id>: <title>`.

## 0.3.0

- `azure-devops-pullrequests` 0.1.0: new. Create PRs and link work items;
  list, show, read open review comments and build/policy checks; edit title,
  description, or draft state. Writes are dry-run unless `--yes`.
- Versioning: skills now carry independent versions; `validate.py` requires
  only that the two manifests match and no skill is newer than the collection.

## 0.2.0

- `azure-devops-workitems` 0.2.0: `--fields`, `--prs`, `--tree`, `--branch`,
  `--mine`, and a setup guide.
- `dotnet-versions` 0.2.0: released with the collection.

## 0.1.0

- `dotnet-versions` 0.1.0: initial release.
