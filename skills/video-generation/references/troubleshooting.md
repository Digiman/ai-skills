# Video generation: errors and recovery

The messages below are the ones that actually cost time or money. Match on the
text, not on the HTTP code alone.

## Submission errors

### HTTP 402 `in_flight_budget_exhausted`

```text
HTTP 402 on /videos:
{"error":{"message":"... in_flight_budget_exhausted ..."}}
```

Another job is still running. Wait **120 seconds**, then submit one job. The
CLI does this pause once automatically; a second 402 is a real budget/queue
problem.

Never work around it by submitting the same prompt from a second shell. Two
jobs in flight can both fail, and the first one may already have been charged.

### HTTP 403 `This service is not available in your region`

The model or its provider is blocked for the current network region. No job is
created and nothing is charged. Choose another model; model availability is
regional even when the OpenRouter account is fine.

This was observed with `x-ai/grok-imagine-video-1.5-lite` on 2026-12-11. The
same account could still use other video models. Do not retry the blocked
model; switch, and record which models work from this region.

### HTTP 402 without `in_flight_budget_exhausted`

Credits are exhausted. Run `balance`; top up OpenRouter. The CLI stops before
submitting when it can compare the balance with the estimate, but a price can
change between the check and the request.

### `duration Ns is not supported by <model>`

The model has a fixed duration list. The CLI prints the supported values:

```text
duration 5s is not supported by google/veo-3.1-fast; supported: 4, 6, 8
```

Change the duration or the model. Do not expect the API to round it.

### `--last-frame requires --first-frame`

A last frame without a first frame has no start. Supply both, or use a
first-frame-only model.

### `<model> does not accept --first-frame` / `--last-frame`

`supported_frame_images` does not include that role. Choose another model, or
use `--ref` for style if the model supports references.

### `<model> does not generate audio`

`generate_audio` is `false`. Remove `--audio`; add sound in assembly. Passing
`--no-audio` is fine and simply omits the flag.

### audio copyright filter

```text
The request failed because the output audio may be related to copyright
restrictions.
```

The filter runs on the generated audio, not on the prompt text. Add "only
natural ambience, no music, no voice, no singing" and retry once, or
regenerate with `--no-audio` and add music later.

### `does not support task 'extend'`

The model's `supported_tasks` list does not include `extend`. Use a model that
does (`alibaba/happywan`, `x-ai/grok-imagine-video`), or generate a new clip
with the last frame as the first frame.

### `task extend requires --previous-job-id`

Extend continues a specific completed job. Use the id from that job's sidecar.

### `does not support --seed`

The catalog's `seed` boolean is false. Remove the flag; the model decides the
random seed.

### HTTP 400 on `size` or `resolution`

The requested size is not in `supported_sizes` or the resolution is not in
`supported_resolutions`. Check `models`; do not send both `--size` and
`--aspect/--resolution`.

## Job errors

### `job <id> ended with status failed`

Read the state printed by the CLI. Common causes: content filter, unsupported
combination of inputs, provider-side failure. Do not resubmit blindly; the
next attempt costs the same money. Fix the prompt or the parameters first.

### `job <id> ended with status cancelled`

The job was cancelled (often by the provider or by the client after a timeout).
Check `status`; if it is genuinely cancelled, submit a new job only after
understanding why.

### `job <id> ended with status expired`

The job result is gone. The generation may have completed but the URL expired.
The only recovery is a new job; download immediately next time.

### `job <id> did not finish within Ns`

The poll timed out, but the job may still be running. Do **not** resubmit:

```bash
python3 <skill-dir>/scripts/video.py status --job-id <id> --wait \
    --out clips/s1.mp4 --timeout 3600
```

The sidecar next to the output has the same job id:

```bash
python3 <skill-dir>/scripts/video.py status --sidecar clips/s1.mp4.json --wait
```

### `completed job has no video URLs`

The state has no `unsigned_urls` or `urls`. Run `status` once more; temporary
URLs can take a moment. If they never appear, the job is unusable; a new job is
the only path. Do not loop on `download`.

### Download fails but the job is complete

Signed URLs can reject an `Authorization` header; the CLI retries without it.
If the URL itself expired, `status` may return a fresh one. If not, the result
is lost.

## Quality problems that look like API problems

### Output is 1270×726 instead of 1280×720

Seedance 2.5 Flash ignores `size` and returns its own frame. Normalize in
`stitch`; do not regenerate for a 10-pixel difference.

### Output is 30 fps instead of 24

Wan 3.0 returns 30 fps and 1268×724. `stitch` normalizes to the requested fps
and size. If the clip is a single take, one ffmpeg pass is enough.

### The character changes inside the clip

The model is too weak for the shot, or the prompt describes too many actions.
Try a stronger model (Veo, Seedance 2.5) or simplify the action. A new seed
rarely fixes identity drift.

### The camera moves the wrong way

The prompt named two moves or a move and a zoom. Keep one camera instruction.

### The clip has a second star / extra tree / a person

The prompt is overloaded, or a reference contains the object twice. Remove
the extra reference and simplify the prompt.

## Cost and billing

### The estimate and the actual cost differ

- **Token-priced models** (Seedance) are estimated from pixels × 24 fps ×
  duration / 1024. The estimate is marked `≈`; the actual `usage.cost` is the
  truth.
- **Wan 3.0** measured $0.06/s on a 30 s take while the catalog said $0.10/s.
  The estimator uses the catalog, so it overestimates; the sidecar records the
  measured charge.
- **Input images** can cost extra (`cents_per_image_input`,
  `reference_images`). The estimator adds them when it knows the count.

### A retry doubled the spend

That is normal. Plan for 1.5–2× the naive estimate when iterating. Drafts on a
cheap model are cheaper than a single final retry.

### Balance is lower than expected

`balance` shows `total_credits - total_usage`. Check the sidecars for
`cost_usd`; each paid job writes one. Do not trust a balance from a document.

## Recovery checklist

1. Read the sidecar next to the output: job id, model, prompt, estimate.
2. If the job is running, `status --wait`; do not resubmit.
3. If the job failed, fix the request, then submit a **new** job.
4. If the clip is complete but wrong, check frames before paying again.
5. Record the actual cost from the sidecar; the next estimate depends on it.

## Diagnostic commands

```bash
# job state, no download
python3 <skill-dir>/scripts/video.py status --job-id <id>

# wait and download
python3 <skill-dir>/scripts/video.py status --job-id <id> --wait --out clips/s1.mp4

# inspect a clip
ffprobe -v error -show_entries format=duration,size:stream=width,height,r_frame_rate -of default=nw=1 clips/s1.mp4

# first, middle and last frame
ffmpeg -y -v error -i clips/s1.mp4 -vf "select=eq(n\,0)+eq(n\,48)" -vsync vfr frame_%02d.png

# balance
python3 <skill-dir>/scripts/video.py balance
```
