#!/usr/bin/env python3
"""Generate, chain and stitch videos through OpenRouter.

    python3 video.py models [--refresh] [--filter text] [--json]
    python3 video.py balance
    python3 video.py estimate --model alibaba/wan-3.0 --duration 10 --resolution 720p
    python3 video.py generate --prompt "..." --out clips/s1.mp4 \
        --model google/veo-3.1-fast --duration 4 --resolution 720p --first-frame ref.png
    python3 video.py chain prompts/chain_1.txt prompts/chain_2.txt \
        --out-prefix clips/chain --duration 10 --first-frame ref.png
    python3 video.py stitch --out out/final.mp4 clips/a.mp4 clips/b.mp4 --xfade 0.5
    python3 video.py status --job-id <id> --out clips/s1.mp4 --wait

Video jobs are asynchronous: the command submits one job, polls it to
completion and downloads the result. A sidecar at <out>.json keeps the job id
and parameters, so an interrupted run can be resumed with `status`.
"""
from __future__ import annotations

import argparse
import json
import math
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))

import _openrouter as orx

DEFAULT_MODEL = "alibaba/wan-3.0"
DEFAULT_DURATION = 4
DEFAULT_ASPECT = "16:9"
DEFAULT_RESOLUTION = "720p"
DEFAULT_GAP = 10
SHORT_SIDE = {"480p": 480, "720p": 720, "1080p": 1080, "2k": 1440, "4k": 2160}


class JobTimeout(orx.MediaError):
    pass


class JobFailed(orx.MediaError):
    pass


# --------------------------------------------------------------------------- #
# catalog and pricing helpers
# --------------------------------------------------------------------------- #
def _values(model: dict, param: str) -> list | None:
    spec = (model.get("supported_parameters") or {}).get(param) or {}
    values = spec.get("values")
    return list(values) if values else None


def condense_numbers(values: list[int]) -> str:
    """[2..30] -> '2-30', [4,6,8] -> '4, 6, 8'."""
    nums = sorted(set(int(v) for v in values))
    if not nums:
        return "-"
    ranges: list[str] = []
    start = prev = nums[0]
    for num in nums[1:]:
        if num == prev + 1:
            prev = num
            continue
        ranges.append(str(start) if start == prev else f"{start}-{prev}")
        start = prev = num
    ranges.append(str(start) if start == prev else f"{start}-{prev}")
    return ", ".join(ranges)


def parse_aspect(aspect: str | None) -> float:
    if not aspect:
        return 16 / 9
    match = re.fullmatch(r"\s*(\d+(?:\.\d+)?)\s*:\s*(\d+(?:\.\d+)?)\s*", aspect)
    if not match:
        raise orx.MediaError(f"invalid aspect ratio: {aspect!r}; expected W:H, e.g. 16:9")
    width, height = float(match.group(1)), float(match.group(2))
    if width <= 0 or height <= 0:
        raise orx.MediaError(f"invalid aspect ratio: {aspect!r}")
    return width / height


def parse_size(size: str) -> tuple[int, int]:
    match = re.fullmatch(r"\s*(\d+)\s*[xX]\s*(\d+)\s*", size)
    if not match:
        raise orx.MediaError(f"invalid size: {size!r}; expected WxH, e.g. 1280x720")
    width, height = int(match.group(1)), int(match.group(2))
    if width <= 0 or height <= 0:
        raise orx.MediaError(f"invalid size: {size!r}")
    return width, height


def _even(value: float) -> int:
    return max(2, int(round(value / 2.0)) * 2)


def _is_resolution(token: str) -> bool:
    """A resolution a catalog SKU can carry: 360p, 768p, 2k, 4k."""
    return bool(re.fullmatch(r"\d{3,4}p|[24]k", token))


def _short_side(resolution: str | None) -> int:
    token = (resolution or DEFAULT_RESOLUTION).lower()
    if re.fullmatch(r"\d{3,4}p", token):
        return int(token[:-1])
    return SHORT_SIDE.get(token, SHORT_SIDE[DEFAULT_RESOLUTION])


def estimate_tokens(
    resolution: str | None, aspect: str | None, size: str | None, duration: int
) -> int:
    if size:
        width, height = parse_size(size)
    else:
        ratio = parse_aspect(aspect)
        short = _short_side(resolution)
        if ratio >= 1:
            height, width = short, _even(short * ratio)
        else:
            width, height = short, _even(short / ratio)
    return int(width * height * 24 * max(duration, 0) / 1024)


def _qualifiers(key: str) -> tuple[str | None, str | None, str | None]:
    parts = key.lower().split("_")
    resolution = next((p for p in parts if _is_resolution(p)), None)
    audio = None
    if "audio" in parts:
        if "with" in parts:
            audio = "with"
        elif "without" in parts:
            audio = "without"
    quality = next((p for p in parts if p in ("low", "high")), None)
    return resolution, audio, quality


def _pick_price(
    skus: dict,
    resolution: str | None,
    quality: str | None,
    audio: bool | None,
) -> tuple[int, str, str, float] | None:
    """Pick the most specific pricing SKU.

    Returns (score, key, kind, value) or None. kind is one of
    per_second_usd, per_second_cents, tokens.
    """
    best = None
    for key, raw in skus.items():
        try:
            value = float(raw)
        except (TypeError, ValueError):
            continue
        if key.startswith("duration_seconds"):
            kind, score = "per_second_usd", 100
        elif key.startswith("cents_per_video_output_second"):
            kind, score = "per_second_cents", 95
        elif key.startswith("cents_per_second_output"):
            kind, score = "per_second_cents", 90
        elif key.startswith("video_tokens"):
            kind, score = "tokens", 50
        else:
            continue
        if "video_input" in key:
            # Only relevant when a video is passed as input; not estimated here.
            continue

        key_res, key_audio, key_quality = _qualifiers(key)
        if key_res:
            if not resolution or key_res != resolution.lower():
                continue
            score += 30
        elif resolution:
            score += 3

        if key_audio:
            if audio is True and key_audio == "with":
                score += 15
            elif audio is False and key_audio == "without":
                score += 15
            elif audio is None and key_audio == "with":
                score += 5
            elif audio is None and key_audio == "without":
                score += 0
            else:
                continue
        else:
            score += 5 if audio is not None else 3

        if key_quality:
            if quality and key_quality == quality.lower():
                score += 15
            elif quality:
                continue
            else:
                score += 0
        elif quality:
            score += 5

        if best is None or score > best[0]:
            best = (score, key, kind, value)
    return best


def estimate_usd(
    model: dict,
    duration: int,
    resolution: str | None,
    aspect: str | None = None,
    size: str | None = None,
    quality: str | None = None,
    audio: bool | None = None,
    input_images: int = 0,
) -> dict | None:
    skus = model.get("pricing_skus") or {}
    picked = _pick_price(skus, resolution, quality, audio)
    if picked is None:
        return None

    _score, key, kind, value = picked
    approx = False
    if kind == "per_second_usd":
        base = value * max(duration, 0)
    elif kind == "per_second_cents":
        base = value / 100.0 * max(duration, 0)
    else:
        tokens = estimate_tokens(resolution, aspect, size, duration)
        base = tokens * value
        approx = True

    input_cost = 0.0
    if input_images > 0:
        cents = skus.get("cents_per_image_input")
        if cents is not None:
            input_cost += float(cents) / 100.0 * input_images
        per_ref = skus.get("reference_images")
        if per_ref is not None:
            input_cost += float(per_ref) * input_images

    minimum_applied = False
    minimum = skus.get("minimum_cents_per_generation")
    if minimum is not None:
        floor = float(minimum) / 100.0
        if base < floor:
            base = floor
            minimum_applied = True

    return {
        "key": key,
        "kind": kind,
        "base_usd": base,
        "input_usd": input_cost,
        "total_usd": base + input_cost,
        "approx": approx,
        "minimum_applied": minimum_applied,
    }


def price_hint(model: dict) -> str:
    skus = model.get("pricing_skus") or {}
    per_second: list[float] = []
    generic: list[float] = []
    for key, raw in skus.items():
        try:
            value = float(raw)
        except (TypeError, ValueError):
            continue
        if key.startswith(("duration_seconds", "cents_per_video_output_second",
                           "cents_per_second_output")):
            value = value / 100.0 if key.startswith("cents") else value
            if "720p" in key:
                per_second.append(value)
            elif not any(_is_resolution(token) for token in key.split("_")):
                generic.append(value)
    values = per_second or generic
    if values:
        low, high = min(values), max(values)
        return f"${low:g}/s" if low == high else f"${low:g}-{high:g}/s"
    token = skus.get("video_tokens")
    if token is not None:
        try:
            text = f"{float(token):.7f}".rstrip("0").rstrip(".")
            return f"${text}/tok"
        except (TypeError, ValueError):
            pass
    return "-"


def ref_limit(model: dict) -> int | None:
    limits: list[int] = []
    has_image_input = False
    for modality in model.get("input_modalities") or []:
        if modality.get("type") != "image":
            continue
        has_image_input = True
        refs = ((modality.get("supported_inputs") or {}).get("references") or {})
        if refs.get("max") is not None:
            limits.append(int(refs["max"]))
    if limits:
        return min(limits)
    return None if has_image_input else 0


def check_required_inputs(
    model: dict, *, has_image: bool, task: str | None
) -> None:
    """Refuse a request the catalog says cannot run: a mandatory input is
    missing. `extend` is skipped: the previous job carries the inputs."""
    if task == "extend":
        return
    model_id = str(model.get("id"))
    required = model.get("required_input_modalities") or []
    if "image" in required and not has_image:
        raise orx.MediaError(
            f"{model_id} requires an image input: add --first-frame or --ref"
        )
    blocked = [kind for kind in ("video", "audio") if kind in required]
    if blocked:
        raise orx.MediaError(
            f"{model_id} requires {' and '.join(blocked)} input, which this CLI "
            "does not send; choose a text-to-video or image-to-video model"
        )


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


def _preview(text: str, width: int = 160) -> str:
    text = " ".join(text.split())
    return text if len(text) <= width else text[: width - 3] + "..."


# --------------------------------------------------------------------------- #
# request preparation
# --------------------------------------------------------------------------- #
def resolve_video(
    model: dict,
    *,
    prompt: str,
    duration: int,
    aspect: str | None,
    resolution: str | None,
    size: str | None,
    quality: str | None,
    audio: bool | None,
    seed: int | None,
    first_frame: str | None,
    last_frame: str | None,
    refs: list[str],
    task: str | None,
    previous_job_id: str | None,
    input_images: int | None = None,
    check_inputs: bool = True,
) -> dict:
    model_id = str(model.get("id"))

    if not prompt and task != "extend":
        raise orx.MediaError("a prompt is required (use --prompt or --prompt-file)")

    durations = model.get("supported_durations")
    if durations is not None and duration not in durations:
        raise orx.MediaError(
            f"duration {duration}s is not supported by {model_id}; "
            f"supported: {condense_numbers(durations)}"
        )

    extending = task == "extend"
    if extending and (aspect is not None or size is not None):
        raise orx.MediaError(
            "extend inherits the frame from the previous job; "
            "do not pass --aspect or --size"
        )

    if size is not None:
        if aspect is not None:
            raise orx.MediaError("use either --size or --aspect/--resolution, not both")
        allowed_sizes = model.get("supported_sizes")
        if allowed_sizes and size not in allowed_sizes:
            raise orx.MediaError(
                f"size {size!r} is not supported by {model_id}; "
                f"supported examples: {', '.join(allowed_sizes[:8])}"
            )
        parse_size(size)
        aspect_value = None
        resolution_value = None
    else:
        aspect_value = (
            None
            if extending
            else _effective(
                "aspect_ratio",
                aspect,
                DEFAULT_ASPECT,
                model.get("supported_aspect_ratios"),
            )
        )
        resolution_value = _effective(
            "resolution",
            resolution,
            DEFAULT_RESOLUTION,
            model.get("supported_resolutions"),
        )

    quality_value = None
    if quality is not None:
        allowed_quality = model.get("supported_qualities")
        if allowed_quality is not None and quality not in allowed_quality:
            raise orx.MediaError(
                f"quality {quality!r} is not supported by {model_id}; "
                f"supported: {', '.join(allowed_quality)}"
            )
        quality_value = quality

    frames_supported = model.get("supported_frame_images")
    if last_frame and not first_frame:
        raise orx.MediaError("--last-frame requires --first-frame")
    if first_frame and frames_supported is not None and "first_frame" not in frames_supported:
        raise orx.MediaError(f"{model_id} does not accept --first-frame")
    if last_frame and frames_supported is not None and "last_frame" not in frames_supported:
        raise orx.MediaError(f"{model_id} does not accept --last-frame")

    for path in (first_frame, last_frame, *refs):
        if path and not Path(path).is_file():
            raise orx.MediaError(f"input image not found: {path}")

    if check_inputs:
        check_required_inputs(
            model, has_image=bool(first_frame or last_frame or refs), task=task
        )

    limit = ref_limit(model)
    if refs:
        if limit == 0:
            raise orx.MediaError(f"{model_id} does not accept reference images")
        if limit is not None and len(refs) > limit:
            raise orx.MediaError(
                f"{model_id} accepts at most {limit} reference image(s); got {len(refs)}"
            )
        if "veo" in model_id.lower() and duration > 8:
            raise orx.MediaError(
                "Veo reference-to-video supports at most 8 seconds; "
                "use --first-frame for longer clips or shorten the duration"
            )

    audio_value = audio
    if audio_value is True and model.get("generate_audio") is False:
        raise orx.MediaError(
            f"{model_id} does not generate audio; omit --audio and add sound in assembly"
        )
    if audio_value is not None and model.get("generate_audio") is False:
        audio_value = None

    if seed is not None and model.get("seed") is False:
        raise orx.MediaError(f"{model_id} does not support --seed")

    tasks = model.get("supported_tasks")
    if task is not None:
        if tasks is not None and task not in tasks:
            raise orx.MediaError(
                f"{model_id} does not support task {task!r}; "
                f"supported: {', '.join(tasks)}"
            )
        if task == "extend" and not previous_job_id:
            raise orx.MediaError("task extend requires --previous-job-id")
        if task != "extend" and previous_job_id:
            raise orx.MediaError("--previous-job-id requires --task extend")
    elif previous_job_id:
        raise orx.MediaError("--previous-job-id requires --task extend")

    if input_images is None:
        input_images = int(bool(first_frame)) + int(bool(last_frame)) + len(refs)
    estimate = estimate_usd(
        model,
        duration,
        resolution_value,
        aspect_value,
        size,
        quality_value,
        audio_value,
        input_images,
    )

    return {
        "model": model,
        "prompt": prompt,
        "duration": duration,
        "aspect": aspect_value,
        "resolution": resolution_value,
        "size": size,
        "quality": quality_value,
        "audio": audio_value,
        "seed": seed,
        "task": task,
        "previous_job_id": previous_job_id,
        "first_frame": Path(first_frame) if first_frame else None,
        "last_frame": Path(last_frame) if last_frame else None,
        "refs": [Path(ref) for ref in refs],
        "input_images": input_images,
        "estimate": estimate,
    }


def build_video_body(plan: dict) -> dict:
    body: dict = {
        "model": plan["model"]["id"],
        "duration": plan["duration"],
    }
    if plan["prompt"]:
        body["prompt"] = plan["prompt"]
    if plan["aspect"]:
        body["aspect_ratio"] = plan["aspect"]
    if plan["resolution"]:
        body["resolution"] = plan["resolution"]
    if plan["size"]:
        body["size"] = plan["size"]
    if plan["quality"]:
        body["quality"] = plan["quality"]
    if plan["seed"] is not None:
        body["seed"] = plan["seed"]
    if plan["task"] and plan["task"] != "generate":
        body["task"] = plan["task"]
    if plan["previous_job_id"]:
        body["previous_job_id"] = plan["previous_job_id"]
    if plan["audio"] is not None and plan["model"].get("generate_audio") is not False:
        body["generate_audio"] = plan["audio"]

    frames = []
    if plan["first_frame"]:
        frames.append(
            {
                "type": "image_url",
                "image_url": {"url": orx.data_url(plan["first_frame"])},
                "frame_type": "first_frame",
            }
        )
    if plan["last_frame"]:
        frames.append(
            {
                "type": "image_url",
                "image_url": {"url": orx.data_url(plan["last_frame"])},
                "frame_type": "last_frame",
            }
        )
    if frames:
        body["frame_images"] = frames

    if plan["refs"]:
        body["input_references"] = [
            {"type": "image_url", "image_url": {"url": orx.data_url(ref)}}
            for ref in plan["refs"]
        ]
    return body


def print_estimate(plan: dict) -> None:
    estimate = plan["estimate"]
    if estimate is None:
        print("estimate: unknown (the catalog has no price for these parameters)")
        return
    suffix = " (approximate)" if estimate["approx"] else ""
    print(f"price: {estimate['key']} -> {orx.fmt_usd(estimate['base_usd'])}{suffix}")
    if plan["audio"] is None and "with_audio" in estimate["key"]:
        print("note: audio not specified; the estimate assumes audio is generated")
    if estimate["input_usd"]:
        print(
            f"input images: {plan['input_images']} -> "
            f"{orx.fmt_usd(estimate['input_usd'])}"
        )
    if estimate["minimum_applied"]:
        print("minimum charge applied")
    print(f"estimate: {orx.fmt_usd(estimate['total_usd'])}")


# --------------------------------------------------------------------------- #
# job execution
# --------------------------------------------------------------------------- #
def poll_job(job_id: str, poll_url: str, timeout: int) -> dict:
    started = time.time()
    deadline = started + timeout
    errors = 0
    while True:
        if time.time() > deadline:
            raise JobTimeout(
                f"job {job_id} did not finish within {timeout}s; it may still be running. "
                f"Resume with: video.py status --job-id {job_id} --out <path> --wait"
            )
        elapsed = time.time() - started
        delay = 6 if elapsed < 120 else 10 if elapsed < 600 else 20
        time.sleep(delay)
        try:
            state = orx.request("GET", poll_url, timeout=120)
            errors = 0
        except orx.MediaError as exc:
            errors += 1
            print(f"[video] poll error {errors}/3: {exc}", file=sys.stderr, flush=True)
            if errors >= 3:
                raise
            continue

        status = state.get("status")
        print(f"[video]   {status} ({int(time.time() - started)}s)", flush=True)
        if status == "completed":
            return state
        if status in ("failed", "cancelled", "expired"):
            raise JobFailed(
                f"job {job_id} ended with status {status}: "
                f"{json.dumps(state, ensure_ascii=False)[:600]}"
            )


def _download_video(state: dict, out: Path) -> int:
    urls = state.get("unsigned_urls") or state.get("urls") or []
    if not urls:
        raise orx.MediaError(
            f"completed job has no video URLs: {json.dumps(state, ensure_ascii=False)[:400]}"
        )
    return orx.download(urls[0], out)


def generate_one(
    plan: dict,
    out: str | Path,
    *,
    timeout: int,
    force: bool,
    dry_run: bool,
) -> dict:
    out = Path(out)
    if out.exists() and not force and not dry_run:
        raise orx.MediaError(f"output already exists: {out} (use --force to overwrite)")

    model_id = plan["model"]["id"]
    print(f"[video] model: {model_id}")
    print(f"[video] prompt: {_preview(plan['prompt'])}")
    params = [f"{plan['duration']}s"]
    if plan["resolution"]:
        params.append(plan["resolution"])
    if plan["aspect"]:
        params.append(plan["aspect"])
    if plan["size"]:
        params.append(plan["size"])
    if plan["quality"]:
        params.append(f"quality={plan['quality']}")
    if plan["audio"] is True:
        params.append("audio=yes")
    elif plan["audio"] is False:
        params.append("audio=no")
    else:
        params.append("audio=default")
    if plan["first_frame"]:
        params.append(f"first={plan['first_frame']}")
    if plan["last_frame"]:
        params.append(f"last={plan['last_frame']}")
    if plan["refs"]:
        params.append(f"refs={len(plan['refs'])}")
    if plan["task"]:
        params.append(f"task={plan['task']}")
    print(f"[video] params: {' '.join(params)}")
    print_estimate(plan)

    if dry_run:
        print("[video] dry run: no job submitted")
        orx.print_balance()
        return {"out": str(out), "cost": None, "sidecar": None, "dry_run": True}

    balance_before = orx.balance()
    print(f"[video] balance before: {orx.fmt_usd(balance_before)}")
    estimate = plan["estimate"]
    if estimate is not None and balance_before + 0.01 < estimate["total_usd"]:
        raise orx.MediaError(
            f"insufficient balance: {orx.fmt_usd(balance_before)} < estimated "
            f"{orx.fmt_usd(estimate['total_usd'])}; top up or choose a cheaper model"
        )

    body = build_video_body(plan)
    job = orx.request("POST", "/videos", body, timeout=300)
    job_id = job.get("id")
    if not job_id:
        raise orx.MediaError(
            f"submit response has no job id: {json.dumps(job, ensure_ascii=False)[:400]}"
        )
    poll_url = job.get("polling_url") or f"/videos/{job_id}"

    sidecar_payload = {
        "schema": 1,
        "kind": "video",
        "created_at": orx.iso_now(),
        "model": model_id,
        "prompt": plan["prompt"],
        "duration": plan["duration"],
        "aspect_ratio": plan["aspect"],
        "resolution": plan["resolution"],
        "size": plan["size"],
        "quality": plan["quality"],
        "audio": plan["audio"],
        "seed": plan["seed"],
        "task": plan["task"],
        "previous_job_id": plan["previous_job_id"],
        "first_frame": str(plan["first_frame"].resolve()) if plan["first_frame"] else None,
        "last_frame": str(plan["last_frame"].resolve()) if plan["last_frame"] else None,
        "refs": [str(ref.resolve()) for ref in plan["refs"]],
        "out": str(out.resolve()),
        "job_id": job_id,
        "poll_url": poll_url,
        "estimate_usd": estimate["total_usd"] if estimate else None,
        "balance_before_usd": balance_before,
        "status": "submitted",
    }
    sidecar = orx.write_sidecar(out, sidecar_payload)
    print(f"[video] job {job_id}; polling (timeout {timeout}s)")

    try:
        state = poll_job(job_id, poll_url, timeout)
    except orx.MediaError as exc:
        if isinstance(exc, JobTimeout):
            status = "timeout"
        elif isinstance(exc, JobFailed):
            status = "failed"
        else:
            status = "unknown"
        sidecar_payload.update({"status": status, "error": str(exc)})
        orx.write_sidecar(out, sidecar_payload)
        raise

    size = _download_video(state, out)
    cost = (state.get("usage") or {}).get("cost")
    balance_after = orx.balance_after(balance_before, cost)

    sidecar_payload.update(
        {
            "status": "completed",
            "bytes": size,
            "cost_usd": cost,
            "balance_after_usd": balance_after,
            "output_url": (state.get("unsigned_urls") or state.get("urls") or [None])[0],
        }
    )
    orx.write_sidecar(out, sidecar_payload)

    print(f"[video] wrote {out} ({size / 1024:.0f} KB, cost {orx.fmt_usd(cost)})")
    if plan["task"] == "extend":
        print(
            "[video] extend: the output includes the previous clip; "
            "use this file alone, do not concat it with the original"
        )
    print(f"[video] sidecar: {sidecar}")
    return {
        "out": str(out),
        "cost": cost,
        "sidecar": str(sidecar),
        "job_id": job_id,
        "dry_run": False,
    }


# --------------------------------------------------------------------------- #
# commands
# --------------------------------------------------------------------------- #
def cmd_models(args) -> int:
    models = orx.load_models("videos", refresh=args.refresh)
    if args.filter:
        needle = args.filter.lower()
        models = [m for m in models if needle in str(m.get("id", "")).lower()]

    if args.json:
        print(json.dumps(models, ensure_ascii=False, indent=2))
        return 0

    print(f"{len(models)} video model(s)")
    for model in models:
        durations = model.get("supported_durations")
        frames = model.get("supported_frame_images") or []
        tasks = model.get("supported_tasks") or []
        print(
            f"{str(model.get('id')):<44} "
            f"durs={condense_numbers(durations) if durations else '-':<12} "
            f"res={','.join(model.get('supported_resolutions') or []) or '-':<22} "
            f"frames={','.join(frames) or '-':<16} "
            f"tasks={','.join(tasks) or '-':<18} "
            f"audio={'yes' if model.get('generate_audio') else 'no':<3} "
            f"needs={','.join(kind for kind in model.get('required_input_modalities') or [] if kind != 'text') or '-':<11} "
            f"{price_hint(model)}"
        )
    return 0


def cmd_balance(args) -> int:
    orx.print_balance()
    return 0


def cmd_estimate(args) -> int:
    models = orx.load_models("videos")
    model = orx.find_model(models, args.model)
    refs = args.ref or []

    plan = resolve_video(
        model,
        prompt="(estimate)",
        duration=args.duration,
        aspect=args.aspect,
        resolution=args.resolution,
        size=args.size,
        quality=args.quality,
        audio=args.audio,
        seed=None,
        first_frame=args.first_frame,
        last_frame=args.last_frame,
        refs=refs,
        task=None,
        previous_job_id=None,
        input_images=args.input_images,
        check_inputs=False,
    )
    audio = "default" if args.audio is None else ("yes" if args.audio else "no")
    print(f"model: {model['id']}")
    print(
        f"duration={args.duration}s "
        f"resolution={plan['resolution'] or '-'} "
        f"aspect={plan['aspect'] or '-'} "
        f"audio={audio}"
    )
    print_estimate(plan)
    orx.print_balance()
    if args.json:
        print(
            json.dumps(
                {
                    "model": model["id"],
                    "duration": args.duration,
                    "resolution": plan["resolution"],
                    "aspect": plan["aspect"],
                    "audio": args.audio,
                    "input_images": plan["input_images"],
                    "estimate": plan["estimate"],
                },
                ensure_ascii=False,
                indent=2,
            )
        )
    return 0


def _plan_from_args(args, prompt: str) -> dict:
    models = orx.load_models("videos")
    model = orx.find_model(models, args.model)
    return resolve_video(
        model,
        prompt=prompt,
        duration=args.duration,
        aspect=args.aspect,
        resolution=args.resolution,
        size=args.size,
        quality=args.quality,
        audio=args.audio,
        seed=args.seed,
        first_frame=args.first_frame,
        last_frame=args.last_frame,
        refs=args.ref or [],
        task=args.task,
        previous_job_id=args.previous_job_id,
    )


def cmd_generate(args) -> int:
    prompt = orx.read_prompt(
        args.prompt, args.prompt_file, required=args.task != "extend"
    )
    plan = _plan_from_args(args, prompt)
    timeout = args.timeout or max(600, int(plan["duration"] * 90))
    generate_one(
        plan,
        args.out,
        timeout=timeout,
        force=args.force,
        dry_run=args.dry_run,
    )
    return 0


def cmd_status(args) -> int:
    job_id = args.job_id
    sidecar_path = None
    sidecar_payload = None
    out = Path(args.out) if args.out else None

    if args.sidecar:
        sidecar_path = Path(args.sidecar)
        try:
            sidecar_payload = json.loads(sidecar_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise orx.MediaError(f"cannot read sidecar {sidecar_path}: {exc}") from exc
        job_id = job_id or sidecar_payload.get("job_id")
        if out is None and sidecar_payload.get("out"):
            out = Path(sidecar_payload["out"])

    if not job_id:
        raise orx.MediaError("provide --job-id or --sidecar")

    if args.wait:
        state = poll_job(job_id, f"/videos/{job_id}", args.timeout)
    else:
        state = orx.request("GET", f"/videos/{job_id}", timeout=120)

    status = state.get("status")
    print(f"job: {job_id}")
    print(f"status: {status}")
    if state.get("model"):
        print(f"model: {state['model']}")
    cost = (state.get("usage") or {}).get("cost")
    if cost is not None:
        print(f"cost: {orx.fmt_usd(cost)}")
    urls = state.get("unsigned_urls") or state.get("urls") or []
    if urls:
        print(f"url: {urls[0]}")

    if args.json:
        print(json.dumps(state, ensure_ascii=False, indent=2))

    if status == "completed" and out is not None:
        size = _download_video(state, out)
        print(f"wrote {out} ({size / 1024:.0f} KB)")
        if sidecar_payload is not None and sidecar_path is not None:
            sidecar_payload.update(
                {
                    "status": "completed",
                    "bytes": size,
                    "cost_usd": cost,
                    "output_url": urls[0] if urls else None,
                }
            )
            orx.write_sidecar(out, sidecar_payload)
            print(f"sidecar: {out}.json")

    elif status in ("failed", "cancelled", "expired"):
        print(
            f"error: job ended with status {status}: "
            f"{json.dumps(state, ensure_ascii=False)[:600]}",
            file=sys.stderr,
        )
        return 1

    return 0


def _require_tools() -> None:
    for tool in ("ffmpeg", "ffprobe"):
        if shutil.which(tool) is None:
            raise orx.MediaError(f"{tool} not found on PATH; install ffmpeg first")


def _extract_last_frame(clip: Path, dest: Path) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    result = subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-v",
            "error",
            "-sseof",
            "-0.2",
            "-i",
            str(clip),
            "-frames:v",
            "1",
            str(dest),
        ],
        capture_output=True,
        text=True,
    )
    if result.returncode != 0:
        raise orx.MediaError(
            f"cannot extract the last frame from {clip}: {result.stderr.strip()[:500]}"
        )
    if not dest.is_file():
        raise orx.MediaError(f"ffmpeg produced no frame for {clip}")


def cmd_chain(args) -> int:
    prompt_files = [Path(p) for p in args.prompt_files]
    if not prompt_files:
        raise orx.MediaError("provide at least one prompt file")
    for path in prompt_files:
        if not path.is_file():
            raise orx.MediaError(f"prompt file not found: {path}")

    if args.durations:
        try:
            durations = [int(v.strip()) for v in args.durations.split(",") if v.strip()]
        except ValueError as exc:
            raise orx.MediaError(f"invalid --durations: {exc}") from exc
        if len(durations) != len(prompt_files):
            raise orx.MediaError(
                f"--durations has {len(durations)} values for {len(prompt_files)} prompts"
            )
    else:
        durations = [args.duration] * len(prompt_files)

    prefix = args.out_prefix
    if prefix.endswith(".mp4"):
        prefix = prefix[:-4]
    prefix_path = Path(prefix)
    outputs = [Path(f"{prefix}_{i + 1:02d}.mp4") for i in range(len(prompt_files))]
    for out in outputs:
        if out.exists() and not args.force:
            raise orx.MediaError(
                f"output already exists: {out} (use --force to overwrite)"
            )

    models = orx.load_models("videos")
    model = orx.find_model(models, args.model)
    if len(prompt_files) > 1:
        frames_supported = model.get("supported_frame_images")
        if frames_supported is not None and "first_frame" not in frames_supported:
            raise orx.MediaError(
                f"{model['id']} cannot chain: it does not accept --first-frame, "
                "and every segment after the first needs one"
            )

    plans = []
    for index, (prompt_file, duration) in enumerate(zip(prompt_files, durations)):
        prompt = prompt_file.read_text(encoding="utf-8").strip()
        if not prompt:
            raise orx.MediaError(f"prompt file is empty: {prompt_file}")
        first_frame = args.first_frame if index == 0 else "(previous last frame)"
        plan = resolve_video(
            model,
            prompt=prompt,
            duration=duration,
            aspect=args.aspect,
            resolution=args.resolution,
            size=args.size,
            quality=args.quality,
            audio=args.audio,
            seed=args.seed,
            first_frame=args.first_frame if index == 0 else None,
            last_frame=args.last_frame if index == len(prompt_files) - 1 else None,
            refs=args.ref or [],
            task=None,
            previous_job_id=None,
            input_images=(1 if index > 0 or args.first_frame else 0) + len(args.ref or []),
        )
        plans.append(plan)
        print(
            f"[chain] {index + 1}/{len(plans)}: {duration}s, "
            f"first_frame={first_frame}, estimate "
            f"{orx.fmt_usd(plan['estimate']['total_usd']) if plan['estimate'] else 'unknown'}"
        )

    total_estimate = sum(
        plan["estimate"]["total_usd"] for plan in plans if plan["estimate"]
    )
    if all(plan["estimate"] for plan in plans):
        print(f"[chain] total estimate: {orx.fmt_usd(total_estimate)}")
    else:
        print("[chain] total estimate: partial (some prices unknown)")

    if args.dry_run:
        print("[chain] dry run: no jobs submitted")
        orx.print_balance()
        return 0

    _require_tools()
    frames_dir = prefix_path.parent / f".{prefix_path.name}_frames"
    frames_dir.mkdir(parents=True, exist_ok=True)

    produced: list[Path] = []
    try:
        for index, (plan, out) in enumerate(zip(plans, outputs), 1):
            if index > 1:
                _extract_last_frame(produced[-1], frames_dir / f"last_{index - 1:02d}.png")
                plan["first_frame"] = frames_dir / f"last_{index - 1:02d}.png"

            timeout = args.timeout or max(600, int(plan["duration"] * 90))
            generate_one(
                plan,
                out,
                timeout=timeout,
                force=args.force,
                dry_run=False,
            )
            produced.append(out)
            if index < len(plans):
                print(f"[chain] waiting {args.gap}s before the next segment")
                time.sleep(args.gap)
    finally:
        if not args.keep_frames:
            shutil.rmtree(frames_dir, ignore_errors=True)

    print("[chain] produced:")
    for out in produced:
        print(f"[chain]   {out}")
    print(
        "[chain] stitch them with: video.py stitch --out <final.mp4> "
        + " ".join(str(out) for out in produced)
    )
    return 0


# --------------------------------------------------------------------------- #
# stitch
# --------------------------------------------------------------------------- #
def probe_clip(path: Path) -> dict:
    _require_tools()
    result = subprocess.run(
        [
            "ffprobe",
            "-v",
            "error",
            "-show_entries",
            "format=duration:stream=codec_type,width,height,r_frame_rate",
            "-of",
            "json",
            str(path),
        ],
        capture_output=True,
        text=True,
    )
    if result.returncode != 0:
        raise orx.MediaError(f"ffprobe failed on {path}: {result.stderr.strip()[:500]}")
    try:
        payload = json.loads(result.stdout)
    except json.JSONDecodeError as exc:
        raise orx.MediaError(f"ffprobe returned invalid JSON for {path}: {exc}") from exc

    streams = payload.get("streams") or []
    video = next((s for s in streams if s.get("codec_type") == "video"), None)
    if video is None:
        raise orx.MediaError(f"no video stream in {path}")
    duration_raw = (payload.get("format") or {}).get("duration")
    if duration_raw is None:
        raise orx.MediaError(f"no duration in {path}")
    try:
        duration = float(duration_raw)
    except ValueError as exc:
        raise orx.MediaError(f"invalid duration in {path}: {duration_raw}") from exc
    if duration <= 0:
        raise orx.MediaError(f"non-positive duration in {path}")

    fps_raw = video.get("avg_frame_rate") or video.get("r_frame_rate") or "0/1"
    if fps_raw in ("0/0", "0", None):
        fps_raw = video.get("r_frame_rate") or "0/1"
    if "/" in fps_raw:
        num, den = fps_raw.split("/", 1)
        fps = float(num) / float(den) if float(den) else 0.0
    else:
        fps = float(fps_raw)

    return {
        "duration": duration,
        "width": int(video.get("width") or 0),
        "height": int(video.get("height") or 0),
        "fps": fps,
        "has_audio": any(s.get("codec_type") == "audio" for s in streams),
    }


def _run(cmd: list[str], what: str) -> None:
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0:
        raise orx.MediaError(
            f"{what} failed: {result.stderr.strip()[:800] or result.stdout.strip()[:800]}"
        )


def xfade_offsets(lengths: list[float], duration: float) -> tuple[list[float], float]:
    """Offsets for a chain of xfade filters and the resulting total length."""
    if duration <= 0:
        raise orx.MediaError("--xfade must be greater than zero")
    if not lengths:
        raise orx.MediaError("no clip lengths for xfade")
    if duration >= min(lengths):
        raise orx.MediaError(
            f"--xfade {duration}s is not shorter than the shortest clip "
            f"({min(lengths):.2f}s)"
        )
    offsets: list[float] = []
    acc = lengths[0]
    for length in lengths[1:]:
        offsets.append(acc - duration)
        acc = acc + length - duration
    return offsets, acc


def _normalize_clip(
    src: Path,
    dest: Path,
    *,
    width: int,
    height: int,
    fps: int,
    crf: int,
    preset: str,
    include_audio: bool,
    has_audio: bool,
    duration: float,
) -> None:
    vf = (
        f"scale={width}:{height}:force_original_aspect_ratio=decrease,"
        f"pad={width}:{height}:(ow-iw)/2:(oh-ih)/2,"
        f"setsar=1,fps={fps},format=yuv420p"
    )
    cmd = ["ffmpeg", "-y", "-v", "error", "-i", str(src)]
    if include_audio and not has_audio:
        cmd += [
            "-f",
            "lavfi",
            "-i",
            "anullsrc=channel_layout=stereo:sample_rate=48000",
        ]
    cmd += ["-filter_complex", f"[0:v]{vf}[v]", "-map", "[v]"]
    if include_audio:
        if has_audio:
            cmd += ["-map", "0:a:0"]
        else:
            cmd += ["-map", "1:a:0"]
        cmd += ["-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-ac", "2"]
    else:
        cmd += ["-an"]
    cmd += [
        "-t",
        f"{duration:.3f}",
        "-c:v",
        "libx264",
        "-preset",
        preset,
        "-crf",
        str(crf),
        "-pix_fmt",
        "yuv420p",
        str(dest),
    ]
    _run(cmd, f"normalizing {src.name}")


def cmd_stitch(args) -> int:
    clips = [Path(p) for p in args.clips]
    if not clips:
        raise orx.MediaError("provide at least one clip")
    for clip in clips:
        if not clip.is_file():
            raise orx.MediaError(f"clip not found: {clip}")
    if args.xfade < 0:
        raise orx.MediaError("--xfade cannot be negative")
    if args.xfade > 0 and len(clips) < 2:
        raise orx.MediaError("--xfade needs at least two clips")

    out = Path(args.out)
    if out.exists() and not args.force:
        raise orx.MediaError(f"output already exists: {out} (use --force to overwrite)")

    probes = [probe_clip(clip) for clip in clips]
    if args.xfade > 0:
        shortest = min(probe["duration"] for probe in probes)
        if args.xfade >= shortest:
            raise orx.MediaError(
                f"--xfade {args.xfade}s is not shorter than the shortest clip "
                f"({shortest:.2f}s)"
            )
    total = sum(probe["duration"] for probe in probes) - args.xfade * (len(clips) - 1)

    print(f"[stitch] clips: {len(clips)}, xfade={args.xfade}s, output={out}")
    for clip, probe in zip(clips, probes):
        audio = "audio" if probe["has_audio"] else "no audio"
        print(
            f"[stitch]   {clip}  {probe['duration']:.2f}s  "
            f"{probe['width']}x{probe['height']}  {probe['fps']:.3f}fps  {audio}"
        )
    print(f"[stitch] expected duration: {total:.2f}s")

    if args.dry_run:
        print("[stitch] dry run: no files written")
        return 0

    include_audio = not args.no_audio and any(p["has_audio"] for p in probes)
    out.parent.mkdir(parents=True, exist_ok=True)
    temp = Path(tempfile.mkdtemp(prefix=".stitch-", dir=str(out.parent)))
    normalized: list[Path] = []

    try:
        for index, (clip, probe) in enumerate(zip(clips, probes), 1):
            dest = temp / f"norm_{index:02d}.mp4"
            _normalize_clip(
                clip,
                dest,
                width=args.width,
                height=args.height,
                fps=args.fps,
                crf=args.crf,
                preset=args.preset,
                include_audio=include_audio,
                has_audio=probe["has_audio"],
                duration=probe["duration"],
            )
            normalized.append(dest)
            print(f"[stitch] normalized {index}/{len(clips)}")

        if args.xfade == 0:
            list_path = temp / "list.txt"
            lines = []
            for path in normalized:
                escaped = str(path.resolve()).replace("'", "'\\''")
                lines.append(f"file '{escaped}'")
            list_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
            cmd = [
                "ffmpeg",
                "-y",
                "-v",
                "error",
                "-f",
                "concat",
                "-safe",
                "0",
                "-i",
                str(list_path),
                "-c:v",
                "libx264",
                "-preset",
                args.preset,
                "-crf",
                str(args.crf),
                "-pix_fmt",
                "yuv420p",
                "-movflags",
                "+faststart",
                str(out),
            ]
            if include_audio:
                cmd[-1:-1] = ["-c:a", "aac", "-b:a", "192k"]
            else:
                cmd[-1:-1] = ["-an"]
            _run(cmd, "concat")
        else:
            lengths = [probe_clip(path)["duration"] for path in normalized]
            offsets, _total = xfade_offsets(lengths, args.xfade)

            parts = []
            vprev = "[0:v]"
            for index in range(1, len(normalized)):
                vout = f"[v{index}]"
                parts.append(
                    f"{vprev}[{index}:v]xfade=transition={args.transition}:"
                    f"duration={args.xfade:.3f}:offset={offsets[index - 1]:.3f}{vout}"
                )
                vprev = vout
            parts.append(f"{vprev}format=yuv420p[v]")

            if include_audio:
                aprev = "[0:a]"
                for index in range(1, len(normalized)):
                    aout = f"[a{index}]"
                    parts.append(
                        f"{aprev}[{index}:a]acrossfade=d={args.xfade:.3f}:"
                        f"c1=tri:c2=tri{aout}"
                    )
                    aprev = aout

            cmd = ["ffmpeg", "-y", "-v", "error"]
            for path in normalized:
                cmd += ["-i", str(path)]
            cmd += ["-filter_complex", ";".join(parts), "-map", "[v]"]
            if include_audio:
                cmd += ["-map", aprev]
            cmd += [
                "-c:v",
                "libx264",
                "-preset",
                args.preset,
                "-crf",
                str(args.crf),
                "-pix_fmt",
                "yuv420p",
            ]
            if include_audio:
                cmd += ["-c:a", "aac", "-b:a", "192k"]
            else:
                cmd += ["-an"]
            cmd += ["-movflags", "+faststart", str(out)]
            _run(cmd, "xfade")

        final = probe_clip(out)
        size = out.stat().st_size
        print(
            f"[stitch] wrote {out} ({size / 1024 / 1024:.1f} MB, "
            f"{final['duration']:.2f}s, {final['width']}x{final['height']} @ "
            f"{final['fps']:.3f}fps)"
        )
    finally:
        if args.keep_temp:
            print(f"[stitch] temp kept: {temp}")
        else:
            shutil.rmtree(temp, ignore_errors=True)

    return 0


# --------------------------------------------------------------------------- #
# CLI
# --------------------------------------------------------------------------- #
def _add_generation_args(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--prompt")
    parser.add_argument("--prompt-file")
    parser.add_argument("--model", default=DEFAULT_MODEL)
    parser.add_argument("--duration", type=int, default=DEFAULT_DURATION)
    parser.add_argument("--aspect", default=None, help=f"default: {DEFAULT_ASPECT} when supported")
    parser.add_argument(
        "--resolution", default=None, help=f"default: {DEFAULT_RESOLUTION} when supported"
    )
    parser.add_argument("--size", help="exact WxH; mutually exclusive with aspect/resolution")
    parser.add_argument("--quality")
    audio = parser.add_mutually_exclusive_group()
    audio.add_argument("--audio", dest="audio", action="store_true", default=None)
    audio.add_argument("--no-audio", dest="audio", action="store_false")
    parser.add_argument("--seed", type=int)
    parser.add_argument("--first-frame")
    parser.add_argument("--last-frame")
    parser.add_argument("--ref", nargs="*", default=[])
    parser.add_argument("--task", choices=["generate", "edit", "extend"])
    parser.add_argument("--previous-job-id")
    parser.add_argument("--timeout", type=int, default=0, help="seconds; 0 = auto")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--force", action="store_true")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="video.py", description="Generate, chain and stitch videos through OpenRouter"
    )
    sub = parser.add_subparsers(dest="command", required=True)

    gen = sub.add_parser("generate", help="submit one video job and wait for it")
    _add_generation_args(gen)
    gen.add_argument("--out", required=True)
    gen.set_defaults(func=cmd_generate)

    est = sub.add_parser("estimate", help="estimate the cost of one job without submitting")
    est.add_argument("--model", default=DEFAULT_MODEL)
    est.add_argument("--duration", type=int, default=DEFAULT_DURATION)
    est.add_argument("--aspect", default=None)
    est.add_argument("--resolution", default=None)
    est.add_argument("--size")
    est.add_argument("--quality")
    audio = est.add_mutually_exclusive_group()
    audio.add_argument("--audio", dest="audio", action="store_true", default=None)
    audio.add_argument("--no-audio", dest="audio", action="store_false")
    est.add_argument("--first-frame")
    est.add_argument("--last-frame")
    est.add_argument("--ref", nargs="*", default=[])
    est.add_argument("--input-images", type=int)
    est.add_argument("--json", action="store_true")
    est.set_defaults(func=cmd_estimate)

    chain = sub.add_parser("chain", help="generate segments, each starting from the previous last frame")
    chain.add_argument("prompt_files", nargs="+")
    chain.add_argument("--out-prefix", required=True, help="e.g. clips/chain -> clips/chain_01.mp4")
    chain.add_argument("--model", default=DEFAULT_MODEL)
    chain.add_argument("--duration", type=int, default=DEFAULT_DURATION)
    chain.add_argument("--durations", help="comma-separated per-segment durations")
    chain.add_argument("--aspect", default=None)
    chain.add_argument("--resolution", default=None)
    chain.add_argument("--size")
    chain.add_argument("--quality")
    audio = chain.add_mutually_exclusive_group()
    audio.add_argument("--audio", dest="audio", action="store_true", default=None)
    audio.add_argument("--no-audio", dest="audio", action="store_false")
    chain.add_argument("--seed", type=int)
    chain.add_argument("--first-frame")
    chain.add_argument("--last-frame")
    chain.add_argument("--ref", nargs="*", default=[])
    chain.add_argument("--gap", type=int, default=DEFAULT_GAP)
    chain.add_argument("--timeout", type=int, default=0)
    chain.add_argument("--dry-run", action="store_true")
    chain.add_argument("--force", action="store_true")
    chain.add_argument("--keep-frames", action="store_true")
    chain.set_defaults(func=cmd_chain)

    stitch = sub.add_parser("stitch", help="normalize and join clips into one mp4")
    stitch.add_argument("clips", nargs="+")
    stitch.add_argument("--out", required=True)
    stitch.add_argument("--xfade", type=float, default=0.0, help="crossfade seconds; 0 = hard cuts")
    stitch.add_argument("--transition", default="fade")
    stitch.add_argument("--fps", type=int, default=24)
    stitch.add_argument("--width", type=int, default=1280)
    stitch.add_argument("--height", type=int, default=720)
    stitch.add_argument("--crf", type=int, default=16)
    stitch.add_argument("--preset", default="medium")
    stitch.add_argument("--no-audio", action="store_true")
    stitch.add_argument("--dry-run", action="store_true")
    stitch.add_argument("--keep-temp", action="store_true")
    stitch.add_argument("--force", action="store_true")
    stitch.set_defaults(func=cmd_stitch)

    status = sub.add_parser("status", help="check or resume an existing job")
    status.add_argument("--job-id")
    status.add_argument("--sidecar")
    status.add_argument("--out")
    status.add_argument("--wait", action="store_true")
    status.add_argument("--timeout", type=int, default=900)
    status.add_argument("--json", action="store_true")
    status.set_defaults(func=cmd_status)

    models = sub.add_parser("models", help="list video models from the live catalog")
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
