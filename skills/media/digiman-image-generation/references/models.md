# Image models and prices

Checked against the live OpenRouter catalog on **2026-12-13**. The catalog is
the source of truth: run

```bash
python3 <skill-dir>/scripts/image.py models --refresh
```

and do not trust a table in a document, including this one, over the live
response.

## What the catalog tells you

`GET /api/v1/images/models` gives, per model:

- `supported_parameters.resolution.values` — resolutions the model advertises;
- `supported_parameters.aspect_ratio.values` — aspect ratios;
- `supported_parameters.input_references.max` — reference limit;
- `supported_parameters.background.values` — transparent/opaque support;
- `supported_parameters.output_format.values` — the formats the model can
  emit, such as `png` and `jpeg`;
- `input_modalities` — whether the model takes image input at all.

The per-model endpoint adds provider-level limits:

```text
GET /api/v1/images/models/<model-id>/endpoints
```

A model can advertise 14 references while a particular endpoint accepts 3. The
CLI takes the **minimum** across the advertised endpoints and refuses a request
above it. The source/previz frame is just another reference and counts toward
that limit.

## Model notes

Limits are from the live catalog; prices are measured where marked.

| Model | References | Resolutions | Aspects | Use it for |
|---|---:|---|---:|---|
| `google/gemini-2.5-flash-image` | 3 | not advertised | 10 | cheap drafts; measured **$0.039/image** in this project |
| `google/gemini-nano-banana-3` | 14 | 1K, 2K, 4K, 8K | 14 | best consistency, edits and longer in-image text; many references |
| `google/gemini-nano-banana-2.1` | 14 | 1K, 2K, 4K | 14 | previous generation, same niche |
| `google/gemini-3.1-flash-image` | 14 | 512, 1K, 2K, 4K | 14 | fast, many references |
| `google/gemini-3-pro-image` | 14 | 1K, 2K, 4K | 10 | careful edits, text in image |
| `bytedance-seed/seedream-5-0-flash` | 14 | 1K, 1.5K, 2K | 18 | cheapest tested still, measured **$0.018**; transparent only from a reference |
| `bytedance-seed/seedream-5-5` | 10 | 1K, 1.5K, 2K | 18 | painterly and cinematic style; named by the provider for text-to-transparent |
| `black-forest-labs/flux-3-1-image` | 10 | 1K, 1.5K, 2K, 2.5K, 3.5K, 4K | 16 | product and graphic work |
| `minimax/minimax-h3-image` | 16 | 1K, 2K, 4K | 24 | many references, unusual shapes |
| `openai/gpt-image-2.6-flare` | 16 | not advertised | 15 | instruction following, text |
| `qwen/qwen-image-2.1-turbo` | 10 | 1K, 2K | 15 | cheap drafts with references |
| `microsoft/mai-image-2.7` | 5 | not advertised | 8 | alternative general model |
| `sourceful/riverflow-v2.6-pro` | 10 | 1K, 2K, 4K | 11 | alternative general model |
| `recraft/recraft-v4.1-flash-v2` | 0 | not advertised | 12 | vector / brand shapes; no references |

## Price

Image pricing in the catalog is **token-based** (`output_image` cost per token
on the endpoint), not a flat price per image. The token count depends on the
resolution and the model's internal image encoding, so the CLI deliberately
does not print a preflight dollar estimate for images. Instead:

- `generate` reports the actual `usage.cost` from the response;
- the sidecar stores `cost_usd` and the balance before/after;
- `balance` shows the account level.

To measure a new model, take the balance before and after one image, or read
`usage.cost`. In this project:

| Operation | Measured |
|---|---:|
| `gemini-2.5-flash-image`, 1K, 16:9 | **$0.039** |
| 8 keyframes on the same model | **$0.31** |
| One retake of a keyframe | **$0.039** |
| `gemini-nano-banana-3`, 1K, 4:5, short text | **$0.042** |
| `gemini-nano-banana-3`, 1K, 9:16, short text | **$0.048** |
| `gemini-nano-banana-3`, 1K, 4:5, two-line text | **$0.062** |
| `gemini-nano-banana-3`, 1K, 1:1, transparent background | **$0.040** |
| `gemini-2.5-flash-image`, 16:9 and 4:5, two references | **$0.039** |
| `seedream-5-0-flash`, 1K, 16:9, as JPEG and as PNG | **$0.018** |

Do not carry these numbers to other models. Nano Banana and Gemini 3 Pro price
differently.

## Quirks

**`gemini-2.5-flash-image` has no resolution parameter.** Passing
`--resolution` is an error because the catalog does not advertise it; omit the
flag. Aspect ratio is supported.

**A model may reject a prompt with `Gemini could not generate an image
(STOP)`.** Reword once. The same idea in different words usually passes. This
is a content filter, not a broken request.

**Longer text depends on the model.** `gemini-nano-banana-3` rendered a
two-line ~100-character Russian greeting exactly at 1K; `gemini-2.5-flash-image`
garbled the same text. Start with one short line, test longer text cheaply,
and read the result character by character.

**Quotes in the prompt are rendered.** `«...»` around the text appears as
quotation marks in the image. Remove them if you do not want quotes.

**References are counted, not weighted.** Three references are three items,
even if one is a tiny prop crop. If the limit is 3 and the previz frame is one
of them, there is room for two more.

**Do not reference what is already in the source frame.** The model draws it
twice or moves it in time. The project learned this with a star that was
already visible in the previz frame: feeding the star reference duplicated it.

**The first reference wins a conflict.** A composition frame that already
shows a character overrides the character portrait: on `gemini-2.5-flash-image`
the result copied the previz snowman, not the portrait. With a composition
frame that has no character, the portrait was used: scene, snowball count and
buttons matched, hat shape and face drifted. A locked keyframe as the first
reference is the strict route.

**`--background transparent` only works when the model advertises
`background`.** The CLI checks and errors early. If the model does not support
it, render on a flat colour and key it out later. The result must be PNG; on
`gemini-nano-banana-3` a 1K transparent image came back as RGBA with 74 % of
the pixels fully transparent and about 1 % semi-transparent speckles around
the object.

**Transparency can require a reference.** `seedream-5-0-flash` answered HTTP 400
`makes transparent images only from a reference image` and named `seedream-5-5`
for text-to-transparent. The catalog does not advertise this; the request fails
before any charge.

**The output format is requested, then checked.** `seedream-5-0-flash` answers
in JPEG by default, whatever the file is named. The CLI sends `output_format`
to match the output's extension when the model advertises it, forces PNG for a
transparent background, and warns if the returned bytes are still another
format. The sidecar records the format that was actually written.

## How to refresh this knowledge

```bash
python3 <skill-dir>/scripts/image.py models --refresh
python3 <skill-dir>/scripts/image.py models --json > /tmp/image-models.json
```

The cache lives in `~/.cache/openrouter-media/images-models.json` and expires
after 24 hours. If the live fetch fails, the CLI falls back to the stale cache
with a warning; with no cache it stops.
