"""Poly Haven assets: search, cache and download.

Pure logic about paths and URLs lives here; the parts that touch bpy are in
`bkit.assets_scene`. The cache is shared by every project, so an HDRI fetched
once is available everywhere.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import urllib.request
from pathlib import Path

API = "https://api.polyhaven.com"
USER_AGENT = "blender-kit/0.1 (agent skill)"

TYPES = {"hdri": "hdris", "texture": "textures", "model": "models"}
RESOLUTIONS = ("1k", "2k", "4k", "8k")

# The maps that matter for a surface: colour, and the ARM pack that carries
# ambient occlusion, roughness and metallic.
DEFAULT_MAPS = ("Diffuse", "arm", "nor_gl")

# Poly Haven's files come back keyed by map name, with the resolution inside.
_MAP_RE = re.compile(r"^(?P<map>.+?)_(?P<res>\d+k)_(?P<ext>[a-z0-9]+)$")


def cache_dir(root: str | Path | None = None) -> Path:
    """Where assets are kept: BLENDER_KIT_CACHE, else ~/.cache/blender-kit."""
    if root is not None:
        return Path(root).expanduser()
    env = os.environ.get("BLENDER_KIT_CACHE")
    if env:
        return Path(env).expanduser()
    return Path.home() / ".cache" / "blender-kit"


def asset_dir(kind: str, asset_id: str, resolution: str, root=None) -> Path:
    """The folder one asset's files live in."""
    if kind not in TYPES:
        raise ValueError(f"unknown asset type {kind!r}; choose from {', '.join(TYPES)}")
    return cache_dir(root) / kind / asset_id / resolution


def file_path(kind: str, asset_id: str, resolution: str, filename: str, root=None) -> Path:
    """Where a single downloaded file belongs."""
    return asset_dir(kind, asset_id, resolution, root) / filename


def cache_key(kind: str, asset_id: str, resolution: str) -> str:
    """The key a downloaded asset is recorded under in the manifest."""
    return f"{kind}/{asset_id}/{resolution}"


def fetch_json(path: str, timeout: float = 60.0) -> dict:
    """GET a JSON document from the Poly Haven API."""
    request = urllib.request.Request(API + path, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return json.load(response)


def search(kind: str, *, category: str | None = None, order: str | None = None,
           limit: int | None = None, root=None) -> list[dict]:
    """List Poly Haven assets of `kind`, newest or most downloaded first.

    Returns one dict per asset with `id`, `name`, `categories`, `tags` and
    `downloads`. The full catalogue is fetched once and cached on disk, so
    repeated searches work offline.
    """
    if kind not in TYPES:
        raise ValueError(f"unknown asset type {kind!r}; choose from {', '.join(TYPES)}")

    catalogue = _catalogue(kind, root)
    if category:
        catalogue = [a for a in catalogue if category in a.get("categories", [])]
    if order == "popular":
        catalogue.sort(key=lambda a: a.get("downloads", 0), reverse=True)
    else:
        catalogue.sort(key=lambda a: a.get("published", 0), reverse=True)
    return catalogue[:limit] if limit else catalogue


def plan(kind: str, asset_id: str, resolution: str = "2k", maps=None) -> list[dict]:
    """The files a download would fetch: url, filename, md5 and size.

    For a model this is the glTF file plus every texture it includes.
    """
    if kind not in TYPES:
        raise ValueError(f"unknown asset type {kind!r}; choose from {', '.join(TYPES)}")
    if resolution not in RESOLUTIONS:
        raise ValueError(f"unknown resolution {resolution!r}; choose from {', '.join(RESOLUTIONS)}")

    files = fetch_json(f"/files/{asset_id}")

    if kind == "hdri":
        entry = files["hdri"][resolution]["hdr"]
        return [_file_entry(entry, Path(entry["url"]).name)]

    if kind == "texture":
        wanted = tuple(maps or DEFAULT_MAPS)
        out = []
        for map_name in wanted:
            if map_name not in files:
                continue
            formats = files[map_name].get(resolution)
            if not formats:
                continue
            entry = formats.get("jpg") or formats.get("png") or next(iter(formats.values()))
            out.append(_file_entry(entry, Path(entry["url"]).name))
        if not out:
            raise ValueError(f"{asset_id} has no {resolution} maps for {', '.join(wanted)}")
        return out

    gltf = files["gltf"][resolution]["gltf"]
    out = [_file_entry(gltf, Path(gltf["url"]).name)]
    for relative, included in (gltf.get("include") or {}).items():
        out.append(_file_entry(included, relative))
    return out


def download(kind: str, asset_id: str, resolution: str = "2k", maps=None, root=None) -> list[Path]:
    """Fetch an asset into the cache and return the files written.

    Files already there with the right checksum are left alone.
    """
    written = []
    for entry in plan(kind, asset_id, resolution, maps):
        destination = file_path(kind, asset_id, resolution, entry["filename"], root)
        if destination.exists() and checksum(destination.read_bytes()) == entry["md5"]:
            written.append(destination)
            continue
        request = urllib.request.Request(entry["url"], headers={"User-Agent": USER_AGENT})
        with urllib.request.urlopen(request, timeout=300) as response:
            data = response.read()
        if checksum(data) != entry["md5"]:
            raise RuntimeError(f"checksum mismatch for {entry['url']}")
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_bytes(data)
        written.append(destination)
    _record(kind, asset_id, resolution, written, root)
    return written


def installed(kind: str | None = None, root=None) -> list[str]:
    """The assets present in the cache, as 'kind/id/resolution'.

    With `kind`, only that type is listed.
    """
    return [cache_key(found_kind, asset_id, resolution)
            for found_kind, asset_id, resolution, _ in _walk(kind, root)]


def cache_stats(kind: str | None = None, root=None) -> tuple[int, int]:
    """How many assets are in the cache, and how many bytes they take."""
    folders = list(_walk(kind, root))
    size = sum(path.stat().st_size for *_, folder in folders for path in folder.rglob("*")
               if path.is_file())
    return len(folders), size


def _walk(kind: str | None, root):
    """Yield (kind, asset id, resolution, folder) for everything in the cache."""
    base = cache_dir(root)
    if not base.is_dir():
        return
    for kind_dir in sorted(base.iterdir()):
        if not kind_dir.is_dir() or kind_dir.name not in TYPES:
            continue
        if kind is not None and kind_dir.name != kind:
            continue
        for asset in sorted(kind_dir.iterdir()):
            if not asset.is_dir():
                continue
            for resolution in sorted(asset.iterdir()):
                if resolution.is_dir():
                    yield kind_dir.name, asset.name, resolution.name, resolution


def manifest_path(root=None) -> Path:
    return cache_dir(root) / "manifest.json"


def _file_entry(entry: dict, filename: str) -> dict:
    return {"url": entry["url"], "filename": filename, "md5": entry["md5"],
            "size": entry.get("size", 0)}


def checksum(data: bytes) -> str:
    # Integrity check against the API's own hash, not a security control.
    return hashlib.md5(data, usedforsecurity=False).hexdigest()


def _catalogue(kind: str, root=None) -> list[dict]:
    """The full catalogue for a type, cached on disk."""
    path = cache_dir(root) / f"catalogue-{TYPES[kind]}.json"
    if path.is_file():
        with path.open(encoding="utf-8") as handle:
            raw = json.load(handle)
    else:
        raw = fetch_json(f"/assets?t={TYPES[kind]}")
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(raw), encoding="utf-8")

    out = []
    for asset_id, asset in raw.items():
        out.append({
            "id": asset_id,
            "name": asset.get("name", asset_id),
            "categories": asset.get("categories", []),
            "tags": asset.get("tags", []),
            "downloads": asset.get("download_count", 0),
            "published": asset.get("date_published", 0),
            "polycount": asset.get("polycount"),
            "dimensions": asset.get("dimensions"),
        })
    return out


def _record(kind: str, asset_id: str, resolution: str, files: list[Path], root=None) -> None:
    """Note a downloaded asset in the manifest, so the cache can be listed."""
    path = manifest_path(root)
    data = {}
    if path.is_file():
        with path.open(encoding="utf-8") as handle:
            data = json.load(handle)
    data[cache_key(kind, asset_id, resolution)] = {
        "files": [str(file.relative_to(cache_dir(root))) for file in files],
        "bytes": sum(file.stat().st_size for file in files),
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, sort_keys=True), encoding="utf-8")
