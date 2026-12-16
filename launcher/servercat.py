"""Каталог серверов: список из GitHub-репозитория лаунчера (servers.json), иначе встроенный."""
from __future__ import annotations

import json
import time

from .config import github_repo, resource_path
from .net import get_json

_cache: dict = {"time": 0.0, "servers": None, "source": ""}


def _clean(items) -> list[dict]:
    out = []
    for s in items or []:
        if isinstance(s, dict) and s.get("ip") and s.get("name"):
            out.append({k: str(s.get(k, ""))[:120] for k in ("name", "ip", "category", "lang", "desc")})
    return out


def catalog() -> dict:
    if _cache["servers"] is not None and time.time() - _cache["time"] < 3600:
        return {"servers": _cache["servers"], "source": _cache["source"]}
    servers, source = [], "builtin"
    repo = github_repo()
    if repo:
        for branch in ("main", "master"):
            try:
                servers = _clean(get_json(f"https://raw.githubusercontent.com/{repo}/{branch}/servers.json", timeout=8).get("servers"))
                if servers:
                    source = "github"
                    break
            except Exception:
                continue
    if not servers:
        try:
            servers = _clean(json.loads(resource_path("servers.json").read_text(encoding="utf-8")).get("servers"))
        except (OSError, ValueError):
            servers = []
    _cache.update(time=time.time(), servers=servers, source=source)
    return {"servers": servers, "source": source}
