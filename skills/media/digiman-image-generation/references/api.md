# OpenRouter image API and the skill contract

## Endpoint

```text
POST https://openrouter.ai/api/v1/images
Authorization: Bearer $OPENROUTER_API_KEY
Content-Type: application/json
```

The CLI sends:

```json
{
  "model": "google/gemini-2.5-flash-image",
  "prompt": "a small snowman in a night forest",
  "response_format": "b64_json",
  "aspect_ratio": "16:9",
  "output_format": "png",
  "input_references": [
    {"type": "image_url", "image_url": {"url": "data:image/png;base64,..."}}
  ]
}
```

Only parameters advertised by the chosen model are sent. `resolution` and
`background` are omitted when the catalog does not list them; passing them
explicitly to such a model is an error before the request. `output_format` is
sent only when the model advertises it: the format matching the output file's
extension, or `png` for a transparent background.

Response:

```json
{
  "data": [
    {"b64_json": "..."}
  ],
  "usage": {"cost": 0.039}
}
```

The script accepts `url` instead of `b64_json` and downloads it, but
`response_format: "b64_json"` is the normal path. `usage.cost` is the actual
charge; it can be absent, in which case the sidecar records `null` rather than
inventing a number.

## Catalog

```text
GET /api/v1/images/models
GET /api/v1/images/models/<model-id>/endpoints
GET /api/v1/credits
```

- `/images/models` is cached for 24 hours in
  `~/.cache/openrouter-media/images-models.json`.
- `/images/models/<id>/endpoints` is fetched when reference limits are checked.
  The CLI takes the minimum advertised limit across endpoints.
- `/credits` returns `total_credits` and `total_usage`; the balance is the
  difference.

With `--refresh`, the CLI bypasses the fresh cache. If the live fetch fails and
a stale cache exists, it uses the stale cache with a warning instead of
stopping. If neither works, it stops.

## Key resolution

1. `$OPENROUTER_API_KEY`
2. `~/.config/openrouter/api_key`
3. `~/.zcode/v2/provider_config.json` — convenience fallback for this machine

The key is never printed, logged, stored in a manifest or written to a sidecar.

## Sidecar

For every generated image, `<out>.json` contains:

```json
{
  "schema": 1,
  "kind": "image",
  "created_at": "2026-12-11T01:23:45+03:00",
  "model": "google/gemini-2.5-flash-image",
  "prompt": "...",
  "aspect_ratio": "16:9",
  "resolution": null,
  "background": null,
  "format": "png",
  "refs": ["/abs/path/previz.png", "/abs/path/character.png"],
  "ref_limit": 3,
  "out": "/abs/path/keyframes/s3.png",
  "bytes": 1234567,
  "cost_usd": 0.039,
  "balance_before_usd": 4.995,
  "balance_after_usd": 4.956,
  "status": "completed",
  "sidecar": "/abs/path/keyframes/s3.png.json",
  "updated_at": "2026-12-11T01:23:45+03:00"
}
```

This is enough to rebuild the request later, including the reference order.
`format` is the format read from the written bytes, not from the file name.
It is not a copy of the images; those live next to it.

## Error map

| HTTP | Body marker | Meaning | Action |
|---:|---|---|---|
| 400 | `must have between 0 and N items` | too many references | count the source frame; drop a reference |
| 400 | `Gemini could not generate an image (STOP)` | prompt filtered | reword once, then stop |
| 400 | unsupported parameter | model has no such knob | check `models`; omit the flag |
| 400 | `makes transparent images only from a reference image` | no text-to-transparent on this model | add a reference, or use the model the message names |
| 402 | `in_flight_budget_exhausted` | another job is in flight | the CLI waits 120 s and retries once |
| 402 | credits | balance exhausted | top up; `balance` |
| 429 | rate limit | too many requests | the CLI retries 5/15/45 s |
| 5xx | provider error | transient | the CLI retries 5/15/45 s |

The CLI does not retry a paid 4xx silently. The 402 in-flight pause is the only
automatic retry that carries a cost risk, and it is the documented OpenRouter
behaviour.

## What the script does not do

- It does not train a LoRA or run ControlNet. Those are local alternatives.
- It does not composite, crop or colour-correct the result.
- It does not estimate a dollar price for images; the catalog is token-priced
  and the actual charge comes from `usage.cost`.
- It does not hide a failed reference read: a missing file stops the request
  before any money is spent.
