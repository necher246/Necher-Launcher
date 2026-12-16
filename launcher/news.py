"""Новости: официальные патчноуты Minecraft: Java Edition из лаунчера Mojang."""
from __future__ import annotations

import time

from .net import get_json

BASE = "https://launchercontent.mojang.com"
_cache: dict = {"time": 0.0, "entries": []}
_bodies: dict[str, str] = {}


def _abs(url: str) -> str:
    if not url:
        return ""
    return url if url.startswith("http") else BASE + (url if url.startswith("/") else "/" + url)


def patch_notes(include_snapshots: bool, limit: int = 40) -> list[dict]:
    if time.time() - _cache["time"] > 3600 or not _cache["entries"]:
        data = get_json(f"{BASE}/v2/javaPatchNotes.json")
        entries = []
        for e in data.get("entries", []):
            entries.append({
                "id": e.get("id") or e.get("version"),
                "title": e.get("title", ""),
                "version": e.get("version", ""),
                "type": e.get("type", "release"),
                "date": e.get("date", ""),
                "short": e.get("shortText", ""),
                "image": _abs((e.get("image") or {}).get("url", "")),
                "content": e.get("contentPath", ""),
                "body": e.get("body", ""),
            })
        entries.sort(key=lambda x: x["date"], reverse=True)
        _cache.update(time=time.time(), entries=entries)
    items = [e for e in _cache["entries"] if include_snapshots or e["type"] == "release"]
    return [{k: v for k, v in e.items() if k != "body"} for e in items[:limit]]


def body(entry_id: str) -> str:
    if entry_id in _bodies:
        return _bodies[entry_id]
    entry = next((e for e in _cache["entries"] if e["id"] == entry_id), None)
    if entry is None:
        return ""
    html = entry.get("body") or ""
    if not html and entry.get("content"):
        html = get_json(f"{BASE}/v2/{entry['content']}").get("body", "")
    _bodies[entry_id] = html
    return html
