#!/usr/bin/env python3
"""Small OpenRouter client shared by the media skills.

Standard library only. Each skill ships its own copy on purpose: the skill
folder is installed whole, so a module outside the folder would not survive
installation.

Key resolution order:
  1. $OPENROUTER_API_KEY
  2. ~/.config/openrouter/api_key
  3. ~/.zcode/v2/provider_config.json (convenience fallback on this machine)

The key is never printed and never written to a sidecar.
"""
from __future__ import annotations

import base64
import json
import mimetypes
import os
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime
from pathlib import Path

BASE = "https://openrouter.ai/api/v1"
CACHE_TTL = 24 * 3600
CACHE_DIR = Path(os.environ.get("XDG_CACHE_HOME") or (Path.home() / ".cache")) / "openrouter-media"
USER_AGENT = "digiman-media-skill/0.1"


class MediaError(RuntimeError):
    """Expected, user-facing failure."""


class ApiError(MediaError):
    def __init__(self, status: int, url: str, detail: str):
        self.status = status
        self.url = url
        self.detail = detail
        super().__init__(f"HTTP {status} on {url}: {detail[:900]}")


def api_key() -> str:
    key = os.environ.get("OPENROUTER_API_KEY", "").strip()
    if key:
        return key

    key_file = Path.home() / ".config" / "openrouter" / "api_key"
    try:
        if key_file.is_file():
            key = key_file.read_text(encoding="utf-8").strip()
            if key:
                return key
    except OSError:
        pass

    config = Path.home() / ".zcode" / "v2" / "provider_config.json"
    try:
        rules = json.loads(config.read_text(encoding="utf-8"))["config"][
            "providerConfigRules"
        ]["providerRules"]
    except Exception:
        rules = []
    for rule in rules:
        access = (rule.get("config") or {}).get("access") or {}
        if "openrouter" in (rule.get("providerId") or "").lower() and access.get("apiKey"):
            return str(access["apiKey"]).strip()

    raise MediaError(
        "OpenRouter API key not found. Set OPENROUTER_API_KEY, or put the key "
        "in ~/.config/openrouter/api_key."
    )


def _headers(key: str) -> dict:
    return {
        "Authorization": f"Bearer {key}",
        "Content-Type": "application/json",
        "User-Agent": USER_AGENT,
    }


def _detail(exc: urllib.error.HTTPError) -> str:
    try:
        return exc.read().decode("utf-8", "replace")
    except Exception:
        return ""


def request(
    method: str,
    path: str,
    body: dict | None = None,
    *,
    timeout: int = 120,
    retries: int = 3,
    busy_wait: int = 120,
    key: str | None = None,
) -> dict:
    """JSON request with retries for 429/5xx and a 120 s pause on in-flight 402."""
    key = key or api_key()
    url = path if path.startswith(("http://", "https://")) else BASE + path
    data = None if body is None else json.dumps(body).encode("utf-8")
    delays = (5, 15, 45)
    busy_retried = False
    last: Exception | None = None

    for attempt in range(retries + 1):
        req = urllib.request.Request(url, data=data, headers=_headers(key), method=method)
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                raw = resp.read()
            return json.loads(raw) if raw else {}
        except urllib.error.HTTPError as exc:
            detail = _detail(exc)
            if exc.code == 402 and "in_flight_budget_exhausted" in detail and not busy_retried:
                print(
                    f"[openrouter] another job is in flight; waiting {busy_wait}s",
                    file=sys.stderr,
                    flush=True,
                )
                time.sleep(busy_wait)
                busy_retried = True
                continue
            if exc.code == 429 or 500 <= exc.code < 600:
                last = ApiError(exc.code, url, detail)
                if attempt < retries:
                    delay = delays[min(attempt, len(delays) - 1)]
                    print(
                        f"[openrouter] HTTP {exc.code}; retrying in {delay}s",
                        file=sys.stderr,
                        flush=True,
                    )
                    time.sleep(delay)
                    continue
            raise ApiError(exc.code, url, detail)
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            last = MediaError(f"network error on {url}: {exc}")
            if attempt < retries:
                delay = delays[min(attempt, len(delays) - 1)]
                print(
                    f"[openrouter] {exc}; retrying in {delay}s",
                    file=sys.stderr,
                    flush=True,
                )
                time.sleep(delay)
                continue
            raise last from exc

    raise last or MediaError(f"request failed: {url}")


def download(
    url: str,
    dest: str | Path,
    *,
    key: str | None = None,
    timeout: int = 300,
    retries: int = 3,
) -> int:
    """Download a generated file, atomically replacing dest."""
    key = key or api_key()
    dest = Path(dest)
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_name(dest.name + ".part")
    delays = (5, 15, 45)

    for attempt in range(retries + 1):
        req = urllib.request.Request(
            url, headers={"Authorization": f"Bearer {key}", "User-Agent": USER_AGENT}
        )
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                data = resp.read()
            tmp.write_bytes(data)
            tmp.replace(dest)
            return len(data)
        except urllib.error.HTTPError as exc:
            detail = _detail(exc)
            if exc.code in (401, 403):
                # Signed URLs sometimes reject an Authorization header.
                try:
                    with urllib.request.urlopen(url, timeout=timeout) as resp:
                        data = resp.read()
                    tmp.write_bytes(data)
                    tmp.replace(dest)
                    return len(data)
                except Exception:
                    pass
            if (exc.code == 429 or 500 <= exc.code < 600) and attempt < retries:
                time.sleep(delays[min(attempt, len(delays) - 1)])
                continue
            raise ApiError(exc.code, url, detail)
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            if attempt < retries:
                time.sleep(delays[min(attempt, len(delays) - 1)])
                continue
            raise MediaError(f"download failed: {url}: {exc}") from exc

    raise MediaError(f"download failed: {url}")


def load_models(kind: str, refresh: bool = False) -> list[dict]:
    """Load the live model catalog, cached for 24 hours.

    kind is 'images' or 'videos'. A stale cache is used when the live fetch
    fails; with no cache the error is raised.
    """
    if kind not in ("images", "videos"):
        raise ValueError(f"unknown catalog kind: {kind}")

    path = CACHE_DIR / f"{kind}-models.json"
    cache = None
    if path.is_file():
        try:
            cache = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            cache = None
        if not refresh and cache:
            age = time.time() - float(cache.get("fetched_at", 0) or 0)
            if age < CACHE_TTL:
                return cache.get("data") or []

    try:
        payload = request("GET", f"/{kind}/models", timeout=60)
        data = payload.get("data") or []
        if not data:
            raise MediaError(f"empty {kind} catalog in response")
        CACHE_DIR.mkdir(parents=True, exist_ok=True)
        _write_json(path, {"fetched_at": time.time(), "data": data})
        return data
    except Exception as exc:
        if cache and cache.get("data"):
            age_h = (time.time() - float(cache.get("fetched_at", 0) or 0)) / 3600
            print(
                f"[openrouter] live {kind} catalog unavailable ({exc}); "
                f"using cache {age_h:.1f}h old",
                file=sys.stderr,
                flush=True,
            )
            return cache["data"]
        raise


def credits() -> dict:
    payload = request("GET", "/credits", timeout=60)
    data = payload.get("data") or {}
    if "total_credits" not in data or "total_usage" not in data:
        raise MediaError(f"unexpected /credits response: {json.dumps(payload)[:300]}")
    total = float(data["total_credits"])
    used = float(data["total_usage"])
    return {"total_credits": total, "total_usage": used, "balance": total - used}


def balance() -> float:
    return credits()["balance"]


def balance_after(before: float, cost: float | None) -> float | None:
    """Snapshot the balance, giving the credits endpoint a moment to catch up.

    OpenRouter can update /credits a moment after the response. Returning None
    is honest: the actual charge is in usage.cost, not in this snapshot.
    """
    try:
        after = balance()
    except MediaError:
        return None
    if cost is not None and abs(after - before) < 1e-9:
        time.sleep(2)
        try:
            after = balance()
        except MediaError:
            return None
        if abs(after - before) < 1e-9:
            return None
    return after


def print_balance() -> float:
    info = credits()
    print(
        f"balance: {fmt_usd(info['balance'])} left "
        f"(spent {fmt_usd(info['total_usage'])} of {fmt_usd(info['total_credits'])})"
    )
    return info["balance"]


def find_model(models: list[dict], model_id: str) -> dict:
    for model in models:
        if model.get("id") == model_id:
            return model
    needle = model_id.lower()
    close = [str(m.get("id")) for m in models if needle in str(m.get("id", "")).lower()]
    hint = f"; close matches: {', '.join(close[:5])}" if close else ""
    raise MediaError(f"model not found: {model_id}{hint}. Run `models --refresh`.")


def data_url(path: str | Path) -> str:
    p = Path(path)
    if not p.is_file():
        raise MediaError(f"file not found: {path}")
    mime = mimetypes.guess_type(str(p))[0] or "image/png"
    encoded = base64.b64encode(p.read_bytes()).decode("ascii")
    return f"data:{mime};base64,{encoded}"


def read_prompt(
    prompt: str | None, prompt_file: str | None, *, required: bool = True
) -> str:
    if prompt_file:
        p = Path(prompt_file)
        if not p.is_file():
            raise MediaError(f"prompt file not found: {prompt_file}")
        text = p.read_text(encoding="utf-8").strip()
        if not text:
            raise MediaError(f"prompt file is empty: {prompt_file}")
        return text
    if prompt and prompt.strip():
        return prompt.strip()
    if required:
        raise MediaError("provide --prompt or --prompt-file")
    return ""


def write_sidecar(out: str | Path, payload: dict) -> Path:
    out_path = Path(out).resolve()
    path = Path(str(out_path) + ".json")
    payload = dict(payload)
    payload["sidecar"] = str(path)
    payload["updated_at"] = iso_now()
    _write_json(path, payload)
    return path


def _write_json(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    tmp.replace(path)


def iso_now() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def fmt_usd(value: float | None) -> str:
    if value is None:
        return "unknown"
    if 0 < value < 0.01:
        return f"${value:.4f}"
    return f"${value:.3f}"
