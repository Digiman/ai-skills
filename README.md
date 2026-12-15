# ai-skills

Custom [Agent Skills](https://agentskills.io) — the open format Anthropic
released, adopted by Claude Code, opencode, Cursor, GitHub Copilot, Gemini CLI,
and 75+ others.

Built on the standard, so the same repo installs with **three** tools. Nothing
is duplicated: every one of them reads `skills/<category>/<name>/SKILL.md`
directly.

| Tool | Command | Installs as |
| ---- | ------- | ----------- |
| skills CLI | `npx skills add Digiman/ai-skills` | `dotnet-versions` |
| APM | `apm install Digiman/ai-skills` | `dotnet-versions` |
| Claude Code plugin | `/plugin marketplace add Digiman/ai-skills` | `/digiman-skills:dotnet-versions` |

**Two names, on purpose.** The repo is `Digiman/ai-skills`. The *collection* it
publishes is `digiman-skills`. The repo path says where the code lives; the
collection name says who owns the set of skills and what they are called as a
unit. It also keeps the install identifier distinctive — `ai-skills` is a name
many repos on skills.sh already use.

## Install

### Claude Code, as a plugin

```text
/plugin marketplace add Digiman/ai-skills
/plugin install digiman-skills@digiman
```

Skills arrive as `/digiman-skills:dotnet-versions`, and Claude Code keeps them in
its plugin cache rather than copying them into `~/.claude/skills/`. That is the
one install path where a generic skill name cannot overwrite an unrelated skill
from another author — see [Skill names](#skill-names).

To try it without installing, start Claude Code with `--plugin-dir` pointing at
a clone of this repo.

### With the skills CLI

```bash
npx skills add Digiman/ai-skills                    # every skill, detected agents
npx skills add Digiman/ai-skills --skill dotnet-versions -a claude-code -a opencode
npx skills add Digiman/ai-skills --list             # preview without installing
```

Also publishes to [skills.sh](https://skills.sh/Digiman/ai-skills) via
anonymous install telemetry.

### With APM

Add to the consuming project's `apm.yml`:

```yaml
dependencies:
  apm:
    - Digiman/ai-skills
    # pin it, or pick a subset:
    # - Digiman/ai-skills#v0.1.0
    # - git: Digiman/ai-skills
    #   skills: [engineering/dotnet-versions]
```

```bash
apm install
```

All paths read straight from git — no registry, no build step. To produce an
offline bundle or a Claude plugin artifact, `apm pack --archive`.

### On another machine

Nothing is machine-specific, so a fresh machine needs one command:

```bash
npx skills add Digiman/ai-skills -g       # or: apm install Digiman/ai-skills
```

`-g` installs for the current user (`~/.agents/skills/`); drop it to install
into the project instead. Both tools read straight from git, so there is no
build step and no registry.

To link from a local clone instead — useful while authoring:

```bash
git clone git@github.com:Digiman/ai-skills.git && cd ai-skills
./scripts/install.sh                       # symlinks into ~/.agents/skills and ~/.claude/skills
```

## Layout

```
skills/<category>/<name>/     # one directory per skill, grouped by category
    SKILL.md                  # required: frontmatter + instructions
    scripts/                  # executable code the agent runs
    references/               # docs loaded on demand
    assets/                   # templates and data
tests/<name>/test-*.py        # decision-logic tests -- repo root on purpose
scripts/install.sh            # link skills into ~/.agents/skills
scripts/validate.py           # spec + packaging checks for every skill
apm.yml                       # APM manifest -- package name digiman-skills
.claude-plugin/plugin.json    # Claude Code plugin manifest -- name digiman-skills
.claude-plugin/marketplace.json  # marketplace index -- marketplace name digiman
.agents/skills/               # NOT used -- see below
```

## Categories

Skills are grouped into three category folders directly under `skills/`:

- `development` — day-to-day development workflow: work items, branches, PRs,
  reviews.
- `engineering` — developer tooling and environment: SDKs, runtimes, build,
  deploy, diagnostics.
- `media` — content generation: 3D, images, video.

The category is repo layout only. A skill's `name`, frontmatter, installed
directory and `tests/<name>/` stay the leaf name, and the install namespace
remains flat. Only one category level is allowed; a new category appears with
its first skill and must be added to `scripts/validate.py` and both
`.claude-plugin` manifests (`skills` list) at the same time. `validate.py`
enforces the allowlist, rejects duplicate leaf names across categories, and
checks those manifest lists.

## Skill names

Every install path except the Claude plugin puts skills into one flat
directory per agent (`~/.agents/skills/<name>/`), so the name itself has to be
unique. New skills carry the `digiman-` prefix (`digiman-image-generation`,
not `image-generation`). The four skills released before 0.6.0 keep their
plain names (`dotnet-versions`, `blender`, the two `azure-devops-*`) because
renaming a published skill breaks the install identity for anyone who already
has it; `validate.py` enforces both halves with a permanent legacy allowlist.

The **repo** carries the identity as well — `digiman/ai-skills` — and the
collection is `digiman-skills`. Installing as a Claude plugin namespaces every
skill as `/digiman-skills:<name>` and keeps them in the plugin cache rather
than `~/.claude/skills/`, so plugin installs cannot collide at all.

The spec has no namespace mechanism: RFC
[agentskills#312](https://github.com/agentskills/agentskills/issues/312)
proposed `collection/skill-name`, closed without landing, and `name` still
permits only `a-z`, `0-9` and hyphens. On the `npx skills` and APM paths there
is nothing protecting a generic name, which is what the `digiman-` prefix
buys.

**Renaming is a breaking change** for anyone who installed the old name.

**Two deliberate choices.** There is no `.agents/skills` directory in this repo.
`npx skills` scans both `skills/` and `.agents/skills/`, so a symlink between
them doubles the discovery surface; APM deploys *to* `.agents/skills/`, so a
symlink there turns its own deploy into a silent no-op. Use `./scripts/install.sh`
for your machine instead.

Tests live at the repo root rather than inside a skill, because both package
managers copy a skill folder whole — anything under `skills/<category>/<name>/`
installs into every consumer's harness. `scripts/validate.py` fails the build if
that invariant breaks.

## Adding a skill

```bash
mkdir -p skills/<category>/<name>/scripts
$EDITOR skills/<category>/<name>/SKILL.md
./scripts/validate.py
python3 tests/<name>/test-*.py      # if you added decision logic
./scripts/install.sh                 # link it locally
```

Pick one of `development`, `engineering` or `media`; if a skill does not fit
any of them, discuss a new category before creating its folder.

Read [AGENTS.md](AGENTS.md) for the frontmatter contract and the house rules
before writing one.

## Skills

### development

| Skill | What it does |
| ----- | ------------ |
| [azure-devops-workitems](skills/development/azure-devops-workitems) | Read-only Azure DevOps work item reader: story, acceptance criteria, comments, links, linked PRs/commits, hierarchy tree, my-work lists, and branch/PR name suggestions as compact plain text, to enrich coding context cheaply. Uses a PAT or `az login`. See [setup](skills/development/azure-devops-workitems/references/setup.md). |
| [azure-devops-pullrequests](skills/development/azure-devops-pullrequests) | Creates, lists, and reads Azure DevOps pull requests (summary, reviewers, open review comments, build/policy checks, accepts PR URLs), links work items, and edits title/description/draft state. Writes are dry-run by default; never pushes, merges, approves, or comments. Reads work with a read-only PAT; writes need a write PAT or `az login`. See [setup](skills/development/azure-devops-pullrequests/references/setup.md). |

### engineering

| Skill | What it does |
| ----- | ------------ |
| [dotnet-versions](skills/engineering/dotnet-versions) | Audits installed .NET SDKs/runtimes against Microsoft's release index for support status and EOL, decides what to keep, checks `global.json` pins, and prints `sudo` commands for you to run. Never removes anything itself. |

### media

| Skill | What it does |
| ----- | ------------ |
| [blender](skills/media/blender) | Builds Blender scenes as headless Python scripts with the bundled bkit helpers, renders stills and frame sequences with Cycles on the GPU, pulls HDRI lighting, PBR textures and models from Poly Haven into a shared cache, and assembles graded clips with ffmpeg through the `bk` CLI. |
| [digiman-image-generation](skills/media/digiman-image-generation) | Generates and batches images through OpenRouter, validates the live model catalog, keeps characters consistent with ordered reference images, requests the output format the file name promises, and records the model, prompt and cost in a sidecar. |
| [digiman-video-generation](skills/media/digiman-video-generation) | Estimates cost and checks balance, submits one OpenRouter video job at a time, validates durations, frames, audio and the inputs a model requires, chains segments on the previous last frame, extends a finished clip, and stitches clips into an mp4. |

## Verifying a change

```bash
./scripts/validate.py            # frontmatter, layout, packaging hazards
python3 tests/*/test-*.py        # decision logic
apm audit --file skills/<category>/<name>/SKILL.md   # APM's own security scan
npx skills add . --list        # confirm discovery finds each skill exactly once
```

CI runs all of these on every push. `validate.py` also checks the two
`.claude-plugin` manifests, so `claude plugin validate` should never be the
thing that tells you a manifest is broken.

## License

[MIT](LICENSE)