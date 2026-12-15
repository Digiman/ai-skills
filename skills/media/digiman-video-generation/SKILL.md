---
name: digiman-video-generation
description: Use when the user wants a video, clip, shot, or animation generated from text, a first or last frame, reference images, or an existing job - or when they mention Veo, Seedance, Wan, Hailuo, Grok Imagine, OpenRouter video generation, text-to-video, image-to-video, extending or chaining clips. Estimates cost and checks balance, submits one job at a time, polls to completion, can chain segments on the previous last frame, and stitches the result into an mp4.
compatibility: Python 3.10+ with network access and an OpenRouter API key (OPENROUTER_API_KEY; a local config-file fallback is built in). ffmpeg and ffprobe on PATH for chain and stitch. No GPU required.
license: MIT
metadata:
  version: "0.1.0"
---

# Video generation

Video is the part that costs real money. The expensive mistake is not a bad
frame; it is generating a clip before the motion, the duration and the cost are
understood. Everything here exists to make the paid step deliberate.

The skill wraps OpenRouter's asynchronous video API. It checks the model's
actual limits, estimates the price from the live catalog, submits **one** job,
polls, downloads, and records the job id and parameters in a sidecar. It can
also chain segments and join clips into one file.

Run commands from the **project directory**, not from this skill's directory.
Replace `<skill-dir>` below with the absolute path of the directory containing
this `SKILL.md`.

## Before anything

```bash
python3 <skill-dir>/scripts/video.py balance
python3 <skill-dir>/scripts/video.py models --filter wan
python3 <skill-dir>/scripts/video.py estimate --model alibaba/wan-3.0 \
    --duration 10 --resolution 720p
```

`models` prints the live catalog with durations, resolutions, frame support,
tasks, audio support, required inputs and a price hint. The catalog is cached
for 24 hours;
`models --refresh` forces a fetch. `estimate` is free and does not submit
anything.

**The cost gate.** If the estimate for one job is above **$0.50**, or the total
for a chain/batch is above **$0.50**, show the estimate and the balance to the
user and wait for an explicit yes. Do not submit first and explain later.

Do not guess a model's duration. Duration is a property of the model, not of
the platform: Veo accepts only 4, 6 or 8 seconds; Hailuo 2.3 only 6 or 10;
Wan 2–30; Seedance 4–30. The CLI rejects an unsupported duration before any
request.

## Pick a model

Start from the constraints, then the price:

| Constraint | Candidate |
|---|---|
| cheapest smoke test, image to video | `tbc/mischief-1` (3/5 s, 480p/720p, needs a first frame) |
| cheap drafts, 1–15 s, first frame | `x-ai/grok-imagine-video-1.5-lite` (blocked in some regions) |
| 4/6/8 s, first and last frame, audio | `google/veo-3.1-lite` or `veo-3.1-fast` |
| text to video, one long continuous take, 2–30 s | `alibaba/wan-3.0` |
| longest single take, 2–45 s | `alibaba/happywan` |
| first and last frame, cheap per second | `bytedance/seedance-2.0-mini` |
| 1080p, 6/10 s | `minimax/hailuo-2.3` |
| reference-to-video | `bytedance/seedance-2.0-mini` |
| continue a finished clip (`extend`), cheapest 360p | `google/gemini-omni-1.1-flash` |

The full list, with live durations and dated measured prices, is in
[references/models.md](references/models.md). The catalog is authoritative;
the table is a starting point.

`models` prints `needs=` for inputs a model requires beyond the prompt. A model
with `needs=image` is image-to-video only; `needs=video` or `needs=audio` marks
edit, upscale and avatar models that this skill cannot drive. The CLI refuses a
request that lacks a required input before any charge.

## Modes

```bash
# text to video
python3 <skill-dir>/scripts/video.py generate \
    --prompt "a paper boat drifting down a rainy street" \
    --out clips/s1.mp4 --model alibaba/wan-3.0 \
    --duration 4 --resolution 720p

# image to video: the first frame fixes identity and composition
python3 <skill-dir>/scripts/video.py generate \
    --prompt-file prompts/s2.txt --first-frame keyframes/s2.png \
    --out clips/s2.mp4 --model google/veo-3.1-fast \
    --duration 4 --resolution 720p --audio

# first and last frame: the clip travels between two locked stills
python3 <skill-dir>/scripts/video.py generate \
    --prompt-file prompts/s5.txt \
    --first-frame keyframes/s5a.png --last-frame keyframes/s5b.png \
    --out clips/s5.mp4 --model bytedance/seedance-2.0-mini \
    --duration 6 --resolution 720p

# reference-to-video: style references, not a first frame
python3 <skill-dir>/scripts/video.py generate \
    --prompt-file prompts/s6.txt --ref references/hero.png \
    --out clips/s6.mp4 --model bytedance/seedance-2.0-mini \
    --duration 4 --resolution 480p

# extend an existing job: the output includes the original clip
python3 <skill-dir>/scripts/video.py generate \
    --prompt "continue the same camera move" --task extend \
    --previous-job-id <job-id> --out clips/s1_long.mp4 \
    --model google/gemini-omni-1.1-flash --duration 3 --resolution 360p --audio
```

**`extend` is verified on `google/gemini-omni-1.1-flash` only.** Three rules,
each learned from a rejected request:

- **Same model.** It continues only a job created by the model passed as
  `--model`; take both from the previous job's sidecar.
- **Same frame.** The clip inherits the previous job's geometry, so the CLI
  refuses `--aspect` and `--size` on `extend`.
- **One longer file.** The output is the original clip followed by the new
  seconds: 3 s extended by 3 s came back 6 s long, billed for 3. Use that file
  alone; concatenating it with the original repeats the first half. The
  original part is re-rendered, not copied, so review the whole file.

Elsewhere `supported_tasks` is a hint, not a guarantee: HappyWan advertises
`extend` but its provider rejects `previous_job_id` with HTTP 400, before any
charge, and Grok Imagine is blocked in some regions (HTTP 403).

**`--ref` is provider-specific.** Seedance accepted a reference; Veo Lite and
mischief rejected it with HTTP 400 before any charge. The catalog does not
advertise reference support, so the CLI cannot know until the API responds.

**`--first-frame` and `--ref` are different things.** A first frame is the
literal frame 0 and fixes the composition; a reference is a style/identity
hint. The CLI checks `supported_frame_images` before spending.

## Write the prompt

One shot, one action, one camera move.

1. **Subject and action** — what changes on screen.
2. **Scene and light** — time of day, weather, colour temperature.
3. **Camera** — push in, pull out, pan, orbit, locked off. Name one move.
4. **Style** — lens, depth of field, grain, animation or live action.
5. **Audio** — only if the model generates sound.

Repeat the character description verbatim across shots. Drift starts when the
description is paraphrased. If the clip must be one continuous take, describe
the whole story as one camera path and one action per beat; do not describe
cuts. If the clips are chained, start each prompt with "continuation of a
single take" and keep the style/character tail identical.

For audio, ask for natural ambience only: wind, snow, footsteps. The service
has a copyright filter on generated audio, and a request that implies music,
singing or a voice can fail after the video is generated. The exact message is
`The request failed because the output audio may be related to copyright
restrictions.` Add "no music, no voice, no singing" to the prompt, or use
`--no-audio` and add sound in assembly.

Full recipes: [references/prompting.md](references/prompting.md).

## Generate

```bash
python3 <skill-dir>/scripts/video.py generate ... --dry-run
python3 <skill-dir>/scripts/video.py generate ...
```

`--dry-run` validates the request and prints the estimate and balance without
submitting. The real command submits one job, prints its id, polls until it is
`completed`, downloads the first video URL to `--out`, and reports the actual
`usage.cost`.

A sidecar at `<out>.json` is written immediately after submission and updated
on completion. It contains the job id, model, prompt, duration, resolution,
first/last frame paths, reference paths, estimate, actual cost and status. If
the process is interrupted, the job is still running on the server:

```bash
python3 <skill-dir>/scripts/video.py status --sidecar clips/s1.mp4.json --wait
```

Do not submit the same prompt again to "retry" a running job. That is a second
charge.

## Chain

A chain makes segment N+1 start from the last frame of segment N, so the join
starts from the same pixels. The model may re-render fine detail on that frame,
so check the seam visually; it should not need a dissolve. `extend` on
`google/gemini-omni-1.1-flash` is the alternative: the provider continues its
own video instead of starting from a still (see "Modes").

```bash
python3 <skill-dir>/scripts/video.py chain \
    prompts/chain_1.txt prompts/chain_2.txt prompts/chain_3.txt \
    --out-prefix clips/chain --model alibaba/wan-3.0 \
    --duration 10 --resolution 720p --first-frame references/hero.png
```

- Segments run **one at a time**, with a 10 s gap by default (`--gap`).
- Each next first frame is extracted with
  `ffmpeg -sseof -0.2 -frames:v 1`.
- A failure stops the chain and names the segment; already paid clips are kept.
- `--dry-run` prints per-segment estimates and the total without generating.
- `--keep-frames` keeps the extracted last frames for inspection.

After the chain, join the segments:

```bash
python3 <skill-dir>/scripts/video.py stitch \
    --out out/final.mp4 clips/chain_01.mp4 clips/chain_02.mp4 clips/chain_03.mp4
```

## Stitch

`stitch` normalizes every clip to the same size, fps and pixel format, adds
silence to clips without audio, then joins them:

```bash
# hard cuts
python3 <skill-dir>/scripts/video.py stitch \
    --out out/final.mp4 clips/a.mp4 clips/b.mp4 --fps 24 --width 1280 --height 720

# crossfades (output shortens by xfade * (clips - 1))
python3 <skill-dir>/scripts/video.py stitch \
    --out out/final.mp4 clips/a.mp4 clips/b.mp4 --xfade 0.5
```

It does not add titles, music or colour grading. Those belong to the film
pipeline. It also refuses to overwrite an existing output without `--force`.

Details and ffmpeg traps: [references/assembly.md](references/assembly.md).

## Verify the result

A downloaded file is not a finished shot. Check it:

```bash
ffprobe -v error -show_entries format=duration,size:stream=width,height,r_frame_rate -of default=nw=1 clips/s1.mp4
ffmpeg -y -v error -i clips/s1.mp4 -vf "select=eq(n\,0)+eq(n\,48)" -vsync vfr frame_%02d.png
```

- **Identity** — the character's hat, face, proportions and props survive the
  whole clip.
- **Motion** — one sentence describes what moves; if not, the prompt is
  overloaded.
- **Camera** — it does what the prompt asked, not the opposite drift.
- **New objects** — an extra tree, a second star or a person means the prompt
  is doing too much.
- **Duration and size** — the file matches what was requested. Some models
  return 30 fps or an odd size; `stitch` normalizes, but report it.
- **After `extend`** — the file is longer than `--duration` by the length of
  the original. Review both halves and the join between them, because the
  original half is generated again.

If the clip is wrong, fix the prompt and regenerate. Do not accept a clip
because it was expensive.

## Failure handling

| Symptom | Meaning | Action |
|---|---|---|
| HTTP 402 `in_flight_budget_exhausted` | another job is running | wait 120 s; one job at a time |
| HTTP 403 `not available in your region` | model/provider blocked | switch model; nothing was charged |
| HTTP 400 `does not support image input references` | provider rejects `--ref` | use a model that supports references, or `--first-frame` |
| HTTP 400 `does not support previous_job_id` | provider rejects `extend` | use `gemini-omni-1.1-flash`, or `chain` |
| HTTP 400 `was generated by <model>, not <model>` | `extend` on another model's job | use the previous job's model, from its sidecar |
| HTTP 400 `requires image input` | model is image-to-video only | add `--first-frame`; check `needs=` in `models` |
| HTTP 402, no such marker | credits exhausted | top up; `balance` |
| `duration Ns is not supported` | model-specific duration | use a supported duration |
| `does not accept --first-frame` | model has no frame input | choose another model or omit |
| `<model> requires an image input` | image-to-video model, no image given | add `--first-frame` or `--ref` |
| `accepts at most N reference image(s)` | reference limit | reduce references |
| audio copyright message | generated audio filtered | natural sounds only, or `--no-audio` |
| job `failed` / `expired` | generation failed | read the state, do not blindly resubmit |
| `did not finish within Ns` | poll timeout | `status --job-id ... --wait` |
| completed but no URLs | temporary URL missing | `status`; retry download, not generation |
| output is 1270x726 or 30 fps | model quirk | normalize in `stitch` |

The CLI retries 429/5xx with 5/15/45 s backoff. It does not retry a failed job
or a paid 4xx automatically. A 402 in-flight pause is the only automatic wait.

More exact messages and recovery: [references/troubleshooting.md](references/troubleshooting.md).

## Rules

- **One paid job at a time.** Parallel jobs hit the in-flight budget and one
  of them fails after waiting.
- **Never resubmit a running job.** Use `status` with its job id.
- **Ask before spending more than $0.50 on one job or one chain.** Show the
  estimate and balance first.
- **Do not overwrite without `--force`.** A take may be the only record of a
  prompt that worked.
- **Do not hide an approximate price.** Token-priced models are marked `≈`;
  the actual charge comes from `usage.cost`.
- **Keep the sidecar.** It is how the job is resumed and how the shot is
  reproduced.
- **Do not put the API key in a prompt or a sidecar.** The scripts read it from
  the environment and never print it.
- **Do not call a clip done until you have looked at frames from it.** A
  completed job is not a good shot.

## When to stop

Hand back, in one message:

- the path to each clip and its sidecar;
- model, duration, resolution, audio and frame mode;
- the estimate and the actual cost;
- the ffprobe summary (duration, size, fps, audio);
- what you checked and what still looks wrong.

Stop and ask when: the key is missing, the balance is below the estimate, the
model does not support a required duration or frame mode, a job fails twice, or
the chain's next segment would exceed the agreed budget.

Read [references/models.md](references/models.md) for the model matrix and
[references/prompting.md](references/prompting.md) for the shot recipes.
