# Video models, limits and prices

Checked against the live OpenRouter catalog on **2026-12-12**. The catalog is
the source of truth:

```bash
python3 <skill-dir>/scripts/video.py models --refresh
python3 <skill-dir>/scripts/video.py models --json > /tmp/video-models.json
```

Prices move. The table below is for choosing a model, not for quoting a final
price; the CLI prints the estimate from the current catalog and the response
prints the actual charge.

## What the catalog tells you

`GET /api/v1/videos/models` gives, per model:

- `supported_durations` — the exact durations accepted, sometimes `-1` for
  "model decides";
- `supported_resolutions`, `supported_aspect_ratios`, `supported_sizes`;
- `supported_frame_images` — `first_frame`, `last_frame`, both, or none;
- `supported_tasks` — `generate`, `edit`, `extend`, or `null`;
- `generate_audio` — whether the model can produce sound;
- `required_input_modalities` — inputs the request must carry. `text` alone
  means text-to-video works; `image` means a first frame or reference is
  mandatory; `video` or `audio` marks edit, upscale and avatar models this
  skill does not drive;
- `seed` — whether the seed parameter is supported;
- `supported_qualities` — `low` / `high`, when the model trades speed for
  quality;
- `pricing_skus` — the raw price book used by the estimator.

`null` means "not advertised". It does not always mean "unsupported"; the API
may still accept the parameter. The CLI is conservative: it validates what is
advertised and lets the API decide the rest, with the error message preserved.

## Model matrix

Prices are per second of output at 720p unless noted, from the live catalog on
2026-12-12. "measured" values come from this project and include the actual
`usage.cost`.

| Model | Durations | Frames | Audio | Price | Use it for |
|---|---|---|---:|---|---|
| `tbc/mischief-1` | 3, 5 | first | no | $0.005/s 480p, $0.01/s 720p | cheapest image-to-video smoke test; **needs an image** |
| `x-ai/grok-imagine-video-1.5-lite` | 1–15 | first | yes | $0.02/s 480p, $0.03/s 720p, $0.14/s 1080p + $0.01/image | cheap drafts; HTTP 403 in the tested region |
| `google/veo-3.1-lite` | 4, 6, 8 | first+last | yes | $0.03/s silent, $0.05/s with sound (720p); $0.05/$0.08 1080p | best quality per dollar for short shots |
| `google/veo-3.1-fast` | 4, 6, 8 | first+last | yes | $0.08/s silent, $0.10/s with sound (720p) | final short shots |
| `google/veo-3.1` | 4, 6, 8 | first+last | yes | $0.20/s silent, $0.40/s with sound (720p) | maximum quality |
| `alibaba/wan-3.0` | 2–30 | first+last | yes | $0.10/s 720p; measured **$0.06/s** on a 30 s take | text to video, one continuous take, best value |
| `alibaba/wan-3.0-prime` | 2–30 | first+last | yes | $0.14/s 720p | premium Wan |
| `alibaba/happywan` | **2–45** | first+last | yes | $0.10/s 720p | longest single take |
| `alibaba/happywan-prime` | 2–45 | first+last | yes | $0.14/s 720p | premium long take |
| `bytedance/seedance-2.0-mini` | 4–15 | first+last | yes | token-priced, measured **$0.0764/s** 720p | cheap drafts with frames |
| `bytedance/seedance-2.0-fast` | 4–15 | first+last | yes | token-priced, ~$0.122/s 720p | middle ground |
| `bytedance/seedance-2.0` | 4–15 | first+last | yes | token-priced, measured **$0.1525/s** 720p | quality |
| `bytedance/seedance-2.5-flash` | 4–30, `-1` | first+last | yes | token-priced, measured **$0.1528/s** 720p | long clips |
| `bytedance/seedance-2.5` | 4–30, `-1` | first+last | yes | token-priced, ~$0.233/s 720p | quality, long |
| `minimax/hailuo-3-max` | 5–15 | first+last | yes | $0.05/s 480p, $0.08/s 768p, +$0.04/reference | cheap 768p |
| `minimax/hailuo-2.3` | 6, 10 | first | **no** | $0.0817/s 1080p | 1080p, silent |
| `minimax/hailuo-3` | 5–15 | first+last | yes | $0.13/s 2K, +$0.04/reference | 2K |
| `black-forest-labs/flux-3-video` | 5–20 | first+last | yes | $0.17/s 720p | alternative style |
| `black-forest-labs/flux-3-1-video` | 5–20 | first | yes | $0.10–0.12/s 720p (low/high), up to 4K | quality tiers |
| `runway/gen-4.5` | 2–10 | first | no | $0.12/s 720p | alternative |
| `google/gemini-omni-1.1-flash` | 3–10 | first+last | yes | $0.023/s 360p, $0.070/s 720p, $0.21/s 4K, all with sound; measured **$0.0695** per 3 s at 360p | `extend` (verified), cheap drafts |
| `google/gemini-omni-1.2-flash` | 3–15 | first+last | yes | same SKUs as 1.1 | multimodal edits; `extend` advertised, not tried |

The full catalog has 33 video models. Some are avatar/upscale/edit models with
different contracts; the matrix above covers shot generation.

## Duration is a model property

| Constraint | Models |
|---|---|
| 4, 6 or 8 seconds only | all Veo 3.1 variants |
| 6 or 10 seconds only | `minimax/hailuo-2.3` |
| 3 or 5 seconds only | `tbc/mischief-1` |
| 1–15 seconds | `x-ai/grok-imagine-video-1.5-lite` |
| 2–30 seconds | `alibaba/wan-3.0`, `wan-3.0-prime` |
| 2–45 seconds | `alibaba/happywan`, `happywan-prime` |
| 4–15 seconds | Seedance 2.0 family |
| 4–30 seconds | Seedance 2.5 family |
| 5–15 seconds | Hailuo 3 family |
| 5–20 seconds | FLUX 3 video family |

This is why a seven-shot cut designed for 4-second clips cannot simply be
switched to Veo: Veo has no 5-second step. Reshape the cut or change the model.

## How the estimate is computed

`pricing_skus` uses several shapes:

| Key shape | Unit | Example |
|---|---|---|
| `duration_seconds_<res>` | USD per second | Wan 720p `0.1` |
| `duration_seconds_with_audio_<res>` | USD per second | Veo Lite 720p `0.05` |
| `duration_seconds_without_audio_<res>` | USD per second | Veo Lite 720p `0.03` |
| `cents_per_video_output_second_<res>` | cents per second | Grok Lite 720p `3` |
| `cents_per_second_output_<quality>_<res>` | cents per second | FLUX low 720p `10` |
| `video_tokens` | USD per token | Seedance `0.0000035` |
| `cents_per_image_input` | cents per input image | Grok `1` |
| `reference_images` | USD per reference image | Hailuo 3 `0.04` |
| `minimum_cents_per_generation` | floor in cents | Runway |

Token-priced models are estimated with:

```text
tokens = width * height * 24 fps * duration / 1024
cost   = tokens * token_price
```

The estimate is marked `≈`. It is normally within a few percent, but the
actual charge comes from `usage.cost` in the completed job. A 30-second
token-priced clip on a 720p frame is about 648,000 tokens; at $0.0000035 that
is $2.27, before any resolution multiplier.

Input image costs are added on top: a first frame, a last frame and each
reference count as input images. Check the specific model's SKU; a "free"
first frame does not exist if `cents_per_image_input` is set.

## Measured in this project

| Clip | Model | Length | Cost | $/s |
|---|---|---:|---:|---:|
| `ab_mini_s2.mp4` | `seedance-2.0-mini` | 4 s | $0.3055 | 0.0764 |
| `ab_veo_s2.mp4` | `veo-3.1-fast` | 4 s | $0.4000 | 0.1000 |
| `ab_flash_s2.mp4` | `seedance-2.5-flash` | 4 s | $0.6110 | 0.1528 |
| `test_s2.mp4` | `seedance-2.0` | 5 s | $0.7620 | 0.1525 |
| `star_take.mp4` | `wan-3.0` | 30 s | $1.8000 | 0.0600 |
| `veo_firstlast.mp4` | `veo-3.1-lite`, first+last+audio | 4 s | $0.2000 | 0.0500 |
| `seedance_ref.mp4` | `seedance-2.0-mini`, ref+audio, 480p | 4 s | $0.1420 | 0.0355 |
| `wan_first.mp4` | `wan-3.0`, first+audio, 480p | 2 s | $0.0600 | 0.0300 |
| `happywan_gen.mp4` | `happywan`, first+audio, 480p | 2 s | $0.1000 | 0.0500 |
| `wan_t2v.mp4` | `wan-3.0`, text only+audio, 480p | 2 s | $0.0600 | 0.0300 |
| `omni_gen.mp4` | `gemini-omni-1.1-flash`, text only+audio, 360p | 3 s | $0.0695 | 0.0232 |
| `omni_extend.mp4` | `gemini-omni-1.1-flash`, `extend` of `omni_gen`, +audio | 6 s, 3 of them new | $0.0695 | 0.0232 |

The Wan catalogue price was $0.10/s at 720p and $0.05/s at 480p at the time,
but the measured charge was $0.06/s and $0.03/s. The estimator uses the
catalog, so it overestimates Wan; the sidecar records the truth.

## Quirks

**Wan 3.0 returns 30 fps and keeps the aspect ratio of its first frame.** A
1344×768 first frame gave 846×482 at 480p and 1268×724 at 720p instead of
1280×720; a text-only request gave 854×480. `stitch` normalizes.

**Seedance 2.5 Flash ignores `size`** and returns 1270×726. Accept it or
normalize; do not assume the requested size.

**Veo reference-to-video is limited to 8 seconds, and not every Veo
integration accepts references.** `google/veo-3.1-lite` returned HTTP 400 on
`--ref`; the other Veo variants were not tried. For a longer clip with a style
reference, use `--first-frame` or another model. The CLI rejects `--ref` with
`duration > 8` on any Veo model.

**`tbc/mischief-1` is image-to-video only.** The catalog lists
`required_input_modalities: text, image`; a text-only request returned HTTP 400
`requires image input` before any charge. The CLI now rejects it without a
request.

**Reference support is provider-specific.** `--ref` worked on
`bytedance/seedance-2.0-mini`; `google/veo-3.1-lite` and `tbc/mischief-1`
returned HTTP 400 `does not support image input references`. The catalog does
not advertise reference support, so the CLI cannot know until the API responds;
the request fails before any charge.

**`extend` works on `google/gemini-omni-1.1-flash` and nowhere else it was
tried.** A 3 s clip extended by 3 s cost $0.0695, the 360p rate for the new
seconds only, and came back as one 6 s file that starts with a re-render of the
original. Three rules, each from a rejected request:

- the previous job must come from the same model;
- the request carries no `aspect_ratio` or `size`; the CLI refuses them;
- `supported_tasks` is a hint: `alibaba/happywan` advertises `extend` but
  returns HTTP 400 `does not support previous_job_id` even for its own job, and
  `x-ai/grok-imagine-video` returned HTTP 403 in the tested region.

`happywan-prime` and `gemini-omni-1.2-flash` also advertise `extend` and were
not tried. `chain` remains the model-independent way to get a longer clip.

**Audio price is model-specific.** Seedance's measured audio price was the same
as silent; Veo charges more with sound (Lite 720p: $0.03→$0.05/s; Fast:
$0.08→$0.10/s; full Veo: $0.20→$0.40/s). The estimator picks the matching SKU
when `--audio` or `--no-audio` is given.

**`-1` means the model decides the duration.** It appears in the Seedance 2.5
duration list. The estimator cannot price an unknown duration; prefer an
explicit number.

**`seed` is not universal.** Check the `seed` boolean in the catalog. The CLI
refuses `--seed` when the model advertises `false`.

**Temporary URLs expire.** The CLI downloads immediately. If a download fails,
use `status` with the job id; do not regenerate.

**Extend is not advertised by every model.** `supported_tasks` lists it where
the catalog knows; `null` means unknown. Keep the job id of every clip: it is
the only input `extend` needs besides the prompt.

## Refreshing

The cache lives in `~/.cache/openrouter-media/videos-models.json` and expires
after 24 hours. If the live fetch fails, the CLI falls back to the stale cache
with a warning; with no cache it stops. `models --refresh` bypasses the cache.
