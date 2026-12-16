"""Каталог Modrinth: поиск, версии, зависимости, обновления (без API-ключа)."""
from __future__ import annotations

import json

from .i18n import tr
from .net import get_json, post_json

API = "https://api.modrinth.com/v2"
KINDS = ("mod", "modpack", "resourcepack", "shader")
SORTS = ("relevance", "downloads", "follows", "newest", "updated")

# какие загрузчики подходят моду для сборки на данном загрузчике
MOD_LOADER_COMPAT = {
    "fabric": ["fabric"],
    "quilt": ["quilt", "fabric"],
    "forge": ["forge"],
    "neoforge": ["neoforge"],
}
SHADER_LOADERS = ["iris", "optifine", "canvas", "vanilla"]


class ModrinthError(Exception):
    pass


def loaders_for(kind: str, loader: str) -> list[str] | None:
    if kind == "mod":
        return MOD_LOADER_COMPAT.get(loader)
    if kind == "resourcepack":
        return ["minecraft"]
    if kind == "shader":
        return SHADER_LOADERS
    return None


def search(query: str, kind: str, mc: str | None = None, loader: str | None = None,
           index: str = "relevance", offset: int = 0, limit: int = 24) -> dict:
    if kind not in KINDS:
        raise ModrinthError(tr("Неизвестный тип контента."))
    facets = [[f"project_type:{kind}"]]
    if mc:
        facets.append([f"versions:{mc}"])
    if kind in ("mod", "modpack") and loader and loader != "vanilla":
        compat = MOD_LOADER_COMPAT.get(loader)
        if compat:
            facets.append([f"categories:{l}" for l in compat])
    data = get_json(f"{API}/search", params={
        "query": query or "",
        "facets": json.dumps(facets),
        "index": index if index in SORTS else "relevance",
        "offset": max(0, int(offset)),
        "limit": max(1, min(50, int(limit))),
    })
    hits = [{
        "id": h["project_id"],
        "slug": h.get("slug"),
        "title": h.get("title"),
        "description": h.get("description"),
        "icon": h.get("icon_url") or "",
        "author": h.get("author"),
        "downloads": h.get("downloads", 0),
        "follows": h.get("follows", 0),
        "categories": h.get("display_categories") or h.get("categories") or [],
        "kind": h.get("project_type"),
        "updated": h.get("date_modified"),
        "gallery": (h.get("gallery") or [])[:1],
    } for h in data.get("hits", [])]
    return {"hits": hits, "total": data.get("total_hits", 0), "offset": data.get("offset", 0)}


def project(pid: str) -> dict:
    return get_json(f"{API}/project/{pid}")


def projects(ids: list[str]) -> list[dict]:
    if not ids:
        return []
    out = []
    for i in range(0, len(ids), 100):
        out += get_json(f"{API}/projects", params={"ids": json.dumps(ids[i:i + 100])})
    return out


def version(vid: str) -> dict:
    return get_json(f"{API}/version/{vid}")


def versions(pid: str, mc: str | None = None, loaders: list[str] | None = None) -> list[dict]:
    params = {}
    if loaders:
        params["loaders"] = json.dumps(loaders)
    if mc:
        params["game_versions"] = json.dumps([mc])
    return get_json(f"{API}/project/{pid}/version", params=params)


def best_version(pid: str, kind: str, mc: str | None, loader: str) -> dict | None:
    vs = versions(pid, mc, loaders_for(kind, loader) if kind in ("mod", "resourcepack") else None)
    if not vs:
        return None
    releases = [v for v in vs if v.get("version_type") == "release"]
    return (releases or vs)[0]


def primary_file(v: dict) -> dict:
    files = v.get("files") or []
    if not files:
        raise ModrinthError(tr("У этой версии нет файлов для скачивания."))
    return next((f for f in files if f.get("primary")), files[0])


def resolve_install(pid: str, kind: str, mc: str, loader: str, installed_projects: set[str],
                    version_id: str | None = None, skip_installed: bool = False) -> tuple[list[dict], list[str]]:
    """План установки: проект + обязательные зависимости (рекурсивно).
    Возвращает ([{version, project}], [предупреждения])."""
    plan: list[dict] = []
    warnings: list[str] = []
    seen: set[str] = set()

    def add(project_id: str, vid: str | None, is_dep: bool):
        if project_id in seen:
            return
        seen.add(project_id)
        if is_dep and project_id in installed_projects:
            return
        v = None
        if vid:
            v = version(vid)
            if mc and mc not in v.get("game_versions", []):
                v = None
        if v is None:
            v = best_version(project_id, kind if not is_dep else "mod", mc, loader)
        if v is None:
            if is_dep:
                warnings.append(project_id)
                return
            raise ModrinthError(tr("Нет версии для Minecraft {mc} и вашего загрузчика.", mc=mc))
        real_id = v.get("project_id") or project_id   # slug → настоящий id
        seen.add(real_id)
        if (is_dep or skip_installed) and real_id in installed_projects:
            return
        plan.append({"version": v, "project_id": real_id})
        for d in v.get("dependencies") or []:
            if d.get("dependency_type") != "required":
                continue
            dep_pid = d.get("project_id")
            if not dep_pid and d.get("version_id"):
                try:
                    dep_pid = version(d["version_id"])["project_id"]
                except Exception:
                    continue
            if dep_pid:
                add(dep_pid, None, True)

    add(pid, version_id, False)

    # названия и иконки
    meta = {p["id"]: p for p in projects([x["project_id"] for x in plan] + warnings)}
    for item in plan:
        p = meta.get(item["project_id"], {})
        item["title"] = p.get("title") or item["project_id"]
        item["icon"] = p.get("icon_url") or ""
        item["kind"] = p.get("project_type") or kind
    warn_titles = [meta.get(w, {}).get("title", w) for w in warnings]
    return plan, warn_titles


def identify(sha1s: list[str]) -> dict:
    """Узнаём проекты по хэшам файлов (в т.ч. установленных вручную)."""
    if not sha1s:
        return {}
    return post_json(f"{API}/version_files", {"hashes": sha1s, "algorithm": "sha1"})


def latest_for(sha1s: list[str], kind: str, mc: str, loader: str) -> dict:
    if not sha1s:
        return {}
    body = {"hashes": sha1s, "algorithm": "sha1", "game_versions": [mc]}
    ls = loaders_for(kind, loader)
    if ls:
        body["loaders"] = ls
    return post_json(f"{API}/version_files/update", body)
