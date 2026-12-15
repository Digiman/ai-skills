---
name: digiman-image-generation
description: Use when the user wants an image generated, drawn, restyled, or edited from a description or reference images - keyframes, character sheets, storyboard stills, illustrations, icons, posters, product shots - or when they mention Gemini/Nano Banana, Seedream, FLUX, GPT Image, Recraft, or OpenRouter image generation. Generates through the bundled CLI, keeps characters consistent with ordered reference images, checks the result, and records model, prompt and cost in a sidecar.
compatibility: Python 3.10+ with network access and an OpenRouter API key (OPENROUTER_API_KEY; a local config-file fallback is built in). No GPU, Blender or ComfyUI required. ffmpeg is not needed by this skill.
license: MIT
metadata:
  version: "0.1.0"
---

# Image generation

One image costs cents; a character that changes between images costs a whole
reshoot. The work is not the prompt — it is the **reference discipline** that
keeps the same character, the same palette and the same composition across a
set of stills.

This skill wraps OpenRouter's image endpoint. It validates the request against
the live model catalog, sends reference images in a deliberate order, writes
the result, and records the model, prompt, parameters and cost next to it.

Run commands from the **project directory**, not from this skill's directory,
so outputs land in the project. Replace `<skill-dir>` below with the absolute
path of the directory containing this `SKILL.md`.

## Before anything

```bash
python3 <skill-dir>/scripts/image.py balance
python3 <skill-dir>/scripts/image.py models
```

`balance` shows the OpenRouter credit left. `models` prints the live catalog:
reference limits, resolutions and aspect counts. The catalog is cached for 24
hours; `models --refresh` forces a fetch. The key comes from
`$OPENROUTER_API_KEY`; if it is absent, the CLI checks a local config file and
the ZCode provider config. The exact order is in
[references/api.md](references/api.md).

Do not guess a model's limits. If a parameter is not in the catalog, the CLI
refuses to send it rather than letting the API reject a paid request.

## Pick a model

Start from the task, not the brand:

| Need | Start with | Why |
|---|---|---|
| Fast drafts, many stills | `google/gemini-2.5-flash-image` | cheap, no resolution knob, 3 references |
| Cheapest tested still | `bytedance-seed/seedream-5-0-flash` | measured $0.018, 14 references, PNG or JPEG |
| Same character across shots | `google/gemini-nano-banana-3` | up to 14 references, 1K–8K |
| Careful edits, text in image | `google/gemini-3-pro-image` | strong instruction following, 1K–4K |
| Painterly style | `bytedance-seed/seedream-5-5` | 1K–2K, strong style |
| Product / graphic design | `black-forest-labs/flux-3-1-image` | 1K–4K, 16 aspect ratios |
| Vector / brand shapes | a Recraft model | vector-oriented, check references in the catalog |

The full list, with live limits, is `models`. The dated notes and measured
prices are in [references/models.md](references/models.md).

## Write the prompt

One concrete prompt, in the user's language unless they asked otherwise:

1. **Subject and action** — who or what, doing what, where.
2. **Composition** — shot size, angle, what is in the foreground and background.
3. **Materials and light** — what surfaces are made of, where the light comes
   from, colour temperature.
4. **Style** — lens, depth of field, grain, illustration or photo.
5. **Exact text** — only when it must appear, quoted, with placement.

For anything longer than a sentence, write the prompt to a file and pass
`--prompt-file`. It avoids shell quoting and makes the prompt reviewable and
reusable.

Describe only what is present. Negative phrasing about a face — "no mouth, no
smile" — tends to produce the thing it forbids. Say "the face is two coal eyes
and a carrot nose" instead. The same rule applies to clothing and props: name
the red hat, not the absence of a blue one.

## Reference images

References are the only reliable way to keep a character. Their **order is the
instruction**:

```bash
python3 <skill-dir>/scripts/image.py generate \
    --prompt-file prompts/s3.txt --model google/gemini-nano-banana-3 \
    --ref renders/frame_0300.png keyframes/character.png \
    --out keyframes/s3.png --aspect 16:9 --resolution 1K
```

- **First reference** — composition, camera and blocking. A previz frame or a
  locked keyframe belongs here.
- **Second reference** — the canonical character portrait.
- **Later references** — props or a location, only if the frame cannot carry
  them by description.

The source/previz frame **counts toward the model's reference limit**. Google's
`gemini-2.5-flash-image` currently accepts three references total, so a previz
frame plus a character leaves room for one more. The CLI reads the live limit
and rejects the request before spending if the count is over it.

Do not pass a reference for something that is already visible in the source
frame. The model tends to draw it twice or place it too early. Describe it in
words instead.

**The first reference wins a conflict.** If the composition frame already shows
a character, the model draws that one and ignores the character portrait. Use
a composition frame without the character. Even then the portrait is followed
loosely: on `gemini-2.5-flash-image` a clean composition frame gave the right
scene, snowball count and buttons, but the hat shape and face drifted. When
identity has to be exact, make a locked keyframe the first reference.

Do not take a frame at the moment of an event. At the landing frame the model
may draw both the falling and the landed object. Take the frame a second
earlier, where the action is still in progress.

## Generate

```bash
# one image
python3 <skill-dir>/scripts/image.py generate \
    --prompt "a small snowman in a night forest, warm star light" \
    --out keyframes/s1.png --aspect 16:9

# transparent background, when the model supports it; the output must be PNG
python3 <skill-dir>/scripts/image.py generate \
    --prompt "a golden five-pointed star, flat vector" \
    --model google/gemini-nano-banana-3 \
    --out assets/star.png --background transparent

# check the plan without spending
python3 <skill-dir>/scripts/image.py generate ... --dry-run
```

`--dry-run` validates the model, parameters and reference count, prints the
balance, and sends nothing. It is free; use it before a batch.

**A transparent background needs PNG.** The CLI forces PNG when the model
offers a choice of output format, and refuses before spending when a model can
only emit JPEG. Some models make a transparent image only from a reference:
`seedream-5-0-flash` answered `makes transparent images only from a reference
image` and named `seedream-5-5` as its text-to-transparent model.

The file holds the bytes the API returned, so its real format can differ from
its name. The CLI asks for the format that matches the extension when the model
offers `output_format`, prints a warning if the payload still differs, and
records the real format in the sidecar.

The result is written to `--out`, with a sidecar at `<out>.json` containing the
model, prompt, reference paths, parameters, byte size, real format, actual cost
and the balance before and after. Never overwrite an existing image without
`--force`.

## Batch

For a set of keyframes, use a manifest instead of a shell loop. Paths inside
the manifest are relative to the manifest file; that makes the set portable.

```json
{
  "defaults": {
    "model": "google/gemini-nano-banana-3",
    "aspect": "16:9",
    "resolution": "1K",
    "out_dir": "keyframes"
  },
  "items": [
    {
      "name": "s1",
      "prompt_file": "prompts/s1.txt",
      "refs": ["renders/frame_0060.png", "keyframes/character.png"]
    },
    {
      "name": "s2",
      "prompt_file": "prompts/s2.txt",
      "refs": ["renders/frame_0190.png", "keyframes/character.png"]
    }
  ]
}
```

```bash
python3 <skill-dir>/scripts/image.py batch --manifest keyframes.json --dry-run
python3 <skill-dir>/scripts/image.py batch --manifest keyframes.json
```

Items run **one at a time**. Each item can override `model`, `aspect`,
`resolution`, `background` and `refs`. A failure is reported and the batch
continues; `--fail-fast` stops at the first failure. The summary gives the
number of images and the actual total cost of the ones that succeeded.

## Verify the result

Open every image you report. A generation nobody looked at is not done.

- **Character** — hat shape, nose angle, button count, arm length, silhouette.
  If you need the prompt to know it is the same character, it is not.
- **Composition** — the subject occupies the same part of the frame as in the
  previz, unless that was a deliberate change.
- **Palette** — the warm source is the same hue, the cold field is the same
  cold.
- **Text** — read it character by character. Image models still misspell.
- **Artifacts** — extra limbs, duplicated props, a second light source that
  the story did not ask for.
- **Transparent background** — check the alpha channel, not the preview:
  `ffprobe -v error -show_entries stream=pix_fmt -of csv=p=0 assets/star.png`
  must print `rgba`. Faint semi-transparent speckles around the object are
  common; remove them if the asset goes over a light background.

A useful trick: downscale all stills to the same width and put them in one row.
Silhouettes that differ jump out; faces that differ do not.

If a Gemini model rejects the prompt with `Gemini could not generate an image
(STOP)`, reword the prompt once. The same idea in different words usually
passes. Do not retry the identical prompt repeatedly.

## Failure handling

| Symptom | What it means | What to do |
|---|---|---|
| HTTP 402 `in_flight_budget_exhausted` | another job is running | wait 120 s; the CLI does this once automatically |
| HTTP 402, no such marker | credits exhausted | top up; `balance` |
| `must have between 0 and N items` | too many references | count the source frame too; drop a prop |
| `Gemini could not generate an image (STOP)` | prompt filtered | reword once, then stop |
| HTTP 400 on `resolution` | model has no such knob | omit `--resolution`; check `models` |
| HTTP 400 `makes transparent images only from a reference image` | no text-to-transparent on this model | add `--ref`, or use the model the message names |
| `a transparent background needs PNG` | model can only emit JPEG | choose a PNG-capable model |
| `warning: ... holds JPEG data` | provider ignored the requested format | convert, or rename to match the real format |
| HTTP 429 / 5xx | rate limit or provider error | the CLI retries 5/15/45 s, then reports |

The CLI never retries a 4xx that is not the in-flight 402. A paid request is
not repeated silently.

## Rules

- **One paid job at a time.** Batches are sequential for a reason: parallel
  image jobs hit the same in-flight budget as video.
- **Do not overwrite without `--force`.** A previous take may be the only
  record of a prompt that worked.
- **Keep the prompt in a file when it matters.** The sidecar records it, but a
  file is easier to review and edit.
- **Never put the API key in a prompt, a manifest or a sidecar.** The scripts
  read it from the environment and never print it.
- **Do not claim a price the response did not return.** The actual cost is
  `usage.cost`; if it is absent, say so.
- **Ask before a batch above about $0.50.** Show the item count and the
  balance; image prices are small but a large batch is not.
- **Do not generate from scratch when a previz frame exists.** Repaint the
  frame; geometry should decide composition, the model should decide materials.

## When to stop

Hand back, in one message:

- the path to each image and its sidecar;
- the model, aspect/resolution and number of references;
- the actual cost, or "cost unknown" when the response did not include it;
- anything that differs from what the user asked for.

Stop and ask when: the key is missing, the balance is too low, a model does
not advertise a parameter the user needs, a reference limit conflicts with the
storyboard, or the same prompt fails twice.

Read [references/prompting.md](references/prompting.md) for the consistency
recipes and [references/api.md](references/api.md) for the endpoint and the
sidecar schema.
