#!/usr/bin/env python3
"""Generate and batch-generate images through OpenRouter.

    python3 image.py models [--refresh] [--filter text] [--json]
    python3 image.py balance
    python3 image.py generate --prompt "..." --out keyframes/s1.png \
        --aspect 16:9 --resolution 1K --ref previz.png character.png
    python3 image.py batch --manifest keyframes.json [--dry-run]

The catalog is fetched live and cached for 24 hours. Every generated image
gets a sidecar at <out>.json with the model, prompt, parameters and cost.
"""
from __future__ import annotations

import argparse
import base64
import json
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))

import _openrouter as orx

DEFAULT_MODEL = "google/gemini-2.5-flash-image"
DEFAULT_ASPECT = "16:9"
DEFAULT_RESOLUTION = "1K"
IMAGE_FORMATS = {".png": "png", ".jpg": "jpeg", ".jpeg": "jpeg", ".webp": "webp"}


# --------------------------------------------------------------------------- #
# catalog helpers
# --------------------------------------------------------------------------- #
def sniff_image_format(blob: bytes) -> str | None:
    """Format of an image by its magic bytes: png, jpeg, webp or gif."""
    if blob.startswith(b"\x89PNG\r\n\x1a\n"):
        return "png"
    if blob.startswith(b"\xff\xd8\xff"):
        return "jpeg"
    if blob[:4] == b"RIFF" and blob[8:12] == b"WEBP":
        return "webp"
    if blob[:6] in (b"GIF87a", b"GIF89a"):
        return "gif"
    return None
def _values(model: dict, param: str) -> list | None:
    spec = (model.get("supported_parameters") or {}).get(param) or {}
    values = spec.get("values")
    return list(values) if values else None


def _endpoint_ref_limits(model_id: str) -> list[int]:
    if not model_id:
        return []
    try:
        payload = orx.request("GET", f"/images/models/{model_id}/endpoints", timeout=60)
    except orx.MediaError:
        return []
    limits: list[int] = []
    for endpoint in payload.get("endpoints") or []:
        spec = (endpoint.get("supported_parameters") or {}).get("input_references") or {}
        if spec.get("max") is not None:
            limits.append(int(spec["max"]))
    return limits


def ref_limit(model: dict, probe_endpoints: bool = True) -> int | None:
    """Maximum input references, or None when the model does not advertise it.

    0 means the model takes no reference images. The source/previz frame counts
    toward the limit: it is just another input reference.
    """
    limits: list[int] = []
    spec = (model.get("supported_parameters") or {}).get("input_references") or {}
    if spec.get("max") is not None:
        limits.append(int(spec["max"]))

    has_image_input = False
    for modality in model.get("input_modalities") or []:
        if modality.get("type") != "image":
            continue
        has_image_input = True
        refs = ((modality.get("supported_inputs") or {}).get("references") or {})
        if refs.get("max") is not None:
            limits.append(int(refs["max"]))

    if probe_endpoints:
        limits.extend(_endpoint_ref_limits(str(model.get("id") or "")))
    if limits:
        return min(limits)
    return None if has_image_input else 0


def _effective(
    name: str, requested: str | None, default: str, allowed: list | None
) -> str | None:
    if requested is not None:
        if allowed is not None and requested not in allowed:
            raise orx.MediaError(
                f"{name} {requested!r} is not supported by this model; "
                f"supported: {', '.join(allowed)}"
            )
        if not allowed:
            raise orx.MediaError(
                f"this model does not advertise {name}; omit --{name.replace('_', '-')}"
            )
        return requested
    if not allowed:
        return None
    if default in allowed:
        return default
    return allowed[0]


def _resolve(path: str | Path, base: Path) -> Path:
    p = Path(path)
    return p if p.is_absolute() else (base / p)


def _preview(text: str, width: int = 160) -> str:
    text = " ".join(text.split())
    return text if len(text) <= width else text[: width - 3] + "..."


# --------------------------------------------------------------------------- #
# request preparation
# --------------------------------------------------------------------------- #
def prepare_request(args, models: list[dict]) -> dict:
    model = orx.find_model(models, args.model)
    prompt = orx.read_prompt(args.prompt, args.prompt_file)

    aspect = _effective(
        "aspect_ratio", args.aspect, DEFAULT_ASPECT, _values(model, "aspect_ratio")
    )
    resolution = _effective(
        "resolution", args.resolution, DEFAULT_RESOLUTION, _values(model, "resolution")
    )

    background = None
    if args.background is not None:
        allowed = _values(model, "background")
        if allowed is None:
            raise orx.MediaError(
                "this model does not advertise the `background` parameter; omit --background"
            )
        if args.background not in allowed:
            raise orx.MediaError(
                f"background {args.background!r} is not supported; "
                f"supported: {', '.join(allowed)}"
            )
        background = args.background

    if background == "transparent":
        formats = _values(model, "output_format")
        if formats is not None and "png" not in formats:
            raise orx.MediaError(
                "a transparent background needs PNG, but this model outputs only "
                f"{', '.join(formats)}"
            )

    refs = [Path(p) for p in (args.ref or [])]
    for ref in refs:
        if not ref.is_file():
            raise orx.MediaError(f"reference image not found: {ref}")

    limit = ref_limit(model)
    if limit == 0 and refs:
        raise orx.MediaError("this model does not accept reference images")
    if limit is not None and len(refs) > limit:
        raise orx.MediaError(
            f"this model accepts at most {limit} reference image(s); got {len(refs)}. "
            "The source/previz frame counts toward the limit."
        )

    return {
        "model": model,
        "prompt": prompt,
        "aspect": aspect,
        "resolution": resolution,
        "background": background,
        "refs": refs,
        "ref_limit": limit,
        "out": Path(args.out) if getattr(args, "out", None) else None,
    }


def build_body(plan: dict) -> dict:
    body: dict = {
        "model": plan["model"]["id"],
        "prompt": plan["prompt"],
        "response_format": "b64_json",
    }
    if plan["aspect"]:
        body["aspect_ratio"] = plan["aspect"]
    if plan["resolution"]:
        body["resolution"] = plan["resolution"]
    if plan["background"]:
        body["background"] = plan["background"]
    formats = _values(plan["model"], "output_format")
    wanted = IMAGE_FORMATS.get(plan["out"].suffix.lower()) if plan["out"] else None
    if plan["background"] == "transparent":
        wanted = "png"
    # Left alone, a model answers in its own default format, whatever the
    # output file is named.
    if formats and wanted in formats:
        body["output_format"] = wanted
    if plan["refs"]:
        body["input_references"] = [
            {"type": "image_url", "image_url": {"url": orx.data_url(ref)}}
            for ref in plan["refs"]
        ]
    return body


def _write_image(result: dict, out: Path) -> tuple[int, str | None]:
    """Save the first image; returns (bytes, actual format)."""
    items = result.get("data") or []
    if not items:
        raise orx.MediaError("response has no data[] items")
    item = items[0]
    out.parent.mkdir(parents=True, exist_ok=True)

    if item.get("b64_json"):
        blob = base64.b64decode(item["b64_json"])
        tmp = out.with_name(out.name + ".part")
        tmp.write_bytes(blob)
        tmp.replace(out)
        return len(blob), sniff_image_format(blob)

    url = item.get("url")
    if url:
        size = orx.download(url, out)
        with open(out, "rb") as handle:
            return size, sniff_image_format(handle.read(16))

    raise orx.MediaError(
        f"response item has neither b64_json nor url: {json.dumps(item)[:300]}"
    )


# --------------------------------------------------------------------------- #
# commands
# --------------------------------------------------------------------------- #
def generate_one(args, models: list[dict]) -> dict:
    plan = prepare_request(args, models)
    out = Path(args.out)

    if out.exists() and not args.force and not args.dry_run:
        raise orx.MediaError(f"output already exists: {out} (use --force to overwrite)")

    refs = plan["refs"]
    limit = plan["ref_limit"]
    print(f"[image] model: {plan['model']['id']}")
    print(f"[image] prompt: {_preview(plan['prompt'])}")
    print(
        f"[image] aspect={plan['aspect'] or '-'} "
        f"resolution={plan['resolution'] or '-'} "
        f"refs={len(refs)}" + (f"/{limit}" if limit is not None else "")
    )
    if refs:
        for i, ref in enumerate(refs, 1):
            print(f"[image]   ref {i}: {ref}")

    if args.dry_run:
        print("[image] dry run: no request sent")
        orx.print_balance()
        return {"out": str(out), "cost": None, "sidecar": None, "dry_run": True}

    balance_before = orx.balance()
    if balance_before < 0.01:
        raise orx.MediaError(
            f"balance too low: {orx.fmt_usd(balance_before)}; top up before generating"
        )
    print(f"[image] balance before: {orx.fmt_usd(balance_before)}")

    body = build_body(plan)
    result = orx.request("POST", "/images", body, timeout=600)

    size, image_format = _write_image(result, out)
    expected = IMAGE_FORMATS.get(out.suffix.lower())
    if image_format and expected and image_format != expected:
        print(
            f"[image] warning: {out.name} holds {image_format.upper()} data, "
            f"not {expected}"
        )
    cost = (result.get("usage") or {}).get("cost")
    balance_after = orx.balance_after(balance_before, cost)

    sidecar = orx.write_sidecar(
        out,
        {
            "schema": 1,
            "kind": "image",
            "created_at": orx.iso_now(),
            "model": plan["model"]["id"],
            "prompt": plan["prompt"],
            "aspect_ratio": plan["aspect"],
            "resolution": plan["resolution"],
            "background": plan["background"],
            "format": image_format,
            "refs": [str(ref.resolve()) for ref in refs],
            "ref_limit": limit,
            "out": str(out.resolve()),
            "bytes": size,
            "cost_usd": cost,
            "balance_before_usd": balance_before,
            "balance_after_usd": balance_after,
            "status": "completed",
        },
    )

    print(
        f"[image] wrote {out} ({size / 1024:.0f} KB, cost {orx.fmt_usd(cost)})"
    )
    print(f"[image] sidecar: {sidecar}")
    return {"out": str(out), "cost": cost, "sidecar": str(sidecar), "dry_run": False}


def cmd_generate(args) -> int:
    models = orx.load_models("images")
    generate_one(args, models)
    return 0


def _manifest_item(item: dict, defaults: dict, base: Path, index: int) -> dict:
    merged = {**defaults, **item}

    prompt = merged.get("prompt")
    prompt_file = merged.get("prompt_file")
    if prompt_file:
        prompt_path = _resolve(prompt_file, base)
        try:
            prompt = prompt_path.read_text(encoding="utf-8").strip()
        except OSError as exc:
            raise orx.MediaError(f"item {index}: cannot read {prompt_path}: {exc}") from exc
        if not prompt:
            raise orx.MediaError(f"item {index}: empty prompt file {prompt_path}")
    if not prompt:
        raise orx.MediaError(f"item {index}: needs `prompt` or `prompt_file`")

    out_value = merged.get("out")
    if not out_value:
        name = merged.get("name")
        if not name:
            raise orx.MediaError(f"item {index}: needs `out` or `name`")
        out_dir = merged.get("out_dir") or "."
        out_value = str(Path(out_dir) / f"{name}.png")
    out = _resolve(out_value, base)

    refs = [_resolve(ref, base) for ref in (merged.get("refs") or [])]
    for ref in refs:
        if not ref.is_file():
            raise orx.MediaError(f"item {index}: reference not found: {ref}")

    model = merged.get("model") or DEFAULT_MODEL
    return {
        "prompt": prompt,
        "out": out,
        "model": model,
        "aspect": merged.get("aspect"),
        "resolution": merged.get("resolution"),
        "background": merged.get("background"),
        "refs": refs,
    }


def cmd_batch(args) -> int:
    manifest_path = Path(args.manifest).resolve()
    if not manifest_path.is_file():
        raise orx.MediaError(f"manifest not found: {manifest_path}")
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise orx.MediaError(f"invalid manifest JSON: {exc}") from exc
    if not isinstance(manifest, dict):
        raise orx.MediaError("manifest must be a JSON object with `items`")

    base = manifest_path.parent
    defaults = manifest.get("defaults") or {}
    items = manifest.get("items") or []
    if not items:
        raise orx.MediaError("manifest has no `items`")

    models = orx.load_models("images")
    ok = 0
    failed = 0
    total_cost = 0.0
    failures: list[str] = []

    print(f"[batch] manifest: {manifest_path}")
    print(f"[batch] items: {len(items)}")

    for index, item in enumerate(items, 1):
        name = item.get("name") or f"item {index}"
        try:
            spec = _manifest_item(item, defaults, base, index)
            ns = argparse.Namespace(
                prompt=spec["prompt"],
                prompt_file=None,
                out=str(spec["out"]),
                model=spec["model"],
                aspect=spec["aspect"],
                resolution=spec["resolution"],
                background=spec["background"],
                ref=spec["refs"],
                dry_run=args.dry_run,
                force=args.force,
            )
            print(f"\n[batch] {index}/{len(items)}: {name}")
            result = generate_one(ns, models)
            ok += 1
            if result.get("cost"):
                total_cost += float(result["cost"])
        except orx.MediaError as exc:
            failed += 1
            failures.append(f"{name}: {exc}")
            print(f"[batch] failed: {name}: {exc}", file=sys.stderr)
            if args.fail_fast:
                break

    print(f"\n[batch] done: {ok} ok, {failed} failed, cost {orx.fmt_usd(total_cost)}")
    for failure in failures:
        print(f"[batch]   {failure}", file=sys.stderr)
    return 0 if failed == 0 else 1


def cmd_models(args) -> int:
    models = orx.load_models("images", refresh=args.refresh)
    if args.filter:
        needle = args.filter.lower()
        models = [m for m in models if needle in str(m.get("id", "")).lower()]

    if args.json:
        print(json.dumps(models, ensure_ascii=False, indent=2))
        return 0

    print(f"{len(models)} image model(s)")
    for model in models:
        resolutions = _values(model, "resolution")
        aspects = _values(model, "aspect_ratio")
        limit = ref_limit(model, probe_endpoints=False)
        print(
            f"{str(model.get('id')):<52} "
            f"refs<={limit if limit is not None else '?'}  "
            f"res={','.join(resolutions) if resolutions else '-'}  "
            f"aspects={len(aspects) if aspects else '-'}"
        )
    return 0


def cmd_balance(args) -> int:
    orx.print_balance()
    return 0


# --------------------------------------------------------------------------- #
# CLI
# --------------------------------------------------------------------------- #
def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="image.py", description="Generate images through OpenRouter"
    )
    sub = parser.add_subparsers(dest="command", required=True)

    gen = sub.add_parser("generate", help="generate one image")
    gen.add_argument("--prompt")
    gen.add_argument("--prompt-file")
    gen.add_argument("--out", required=True)
    gen.add_argument("--model", default=DEFAULT_MODEL)
    gen.add_argument(
        "--aspect",
        default=None,
        help=f"aspect ratio, e.g. 16:9 (default: {DEFAULT_ASPECT} when supported)",
    )
    gen.add_argument(
        "--resolution",
        default=None,
        help=f"resolution, e.g. 1K or 2K (default: {DEFAULT_RESOLUTION} when supported)",
    )
    gen.add_argument(
        "--ref",
        nargs="*",
        default=[],
        help="reference image paths; the first one normally fixes composition",
    )
    gen.add_argument(
        "--background",
        default=None,
        help="auto, transparent or opaque, when the model supports it",
    )
    gen.add_argument("--dry-run", action="store_true")
    gen.add_argument("--force", action="store_true")
    gen.set_defaults(func=cmd_generate)

    batch = sub.add_parser("batch", help="generate several images from a JSON manifest")
    batch.add_argument("--manifest", required=True)
    batch.add_argument("--dry-run", action="store_true")
    batch.add_argument("--force", action="store_true")
    batch.add_argument("--fail-fast", action="store_true")
    batch.set_defaults(func=cmd_batch)

    models = sub.add_parser("models", help="list image models from the live catalog")
    models.add_argument("--refresh", action="store_true")
    models.add_argument("--filter")
    models.add_argument("--json", action="store_true")
    models.set_defaults(func=cmd_models)

    bal = sub.add_parser("balance", help="show OpenRouter credits")
    bal.set_defaults(func=cmd_balance)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return args.func(args) or 0
    except orx.MediaError as exc:
        sys.stdout.flush()
        print(f"error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
