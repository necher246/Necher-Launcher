"""Каталог карт (миров) с CurseForge и установка карт из .zip.

Нужен бесплатный API-ключ CurseForge: https://console.curseforge.com → API Keys.
Ключ вписывается в CURSEFORGE_API_KEY (launcher/config.py) или в файл curseforge_key.txt.
"""
from __future__ import annotations

import os
import re
import shutil
import threading
import zipfile
from pathlib import Path

import requests

from .config import CACHE_DIR, app_root
from .i18n import tr
from .net import USER_AGENT, Cancelled, download

API = "https://api.curseforge.com/v1"
GAME_MINECRAFT = 432
CLASS_WORLDS = 17
SORTS = {"popularity": 2, "updated": 3, "name": 4, "downloads": 6}


class CurseError(Exception):
    pass


def api_key() -> str:
    from . import config
    env = os.environ.get("NECHER_CURSEFORGE_KEY", "").strip()
    if env:
        return env
    f = app_root() / "curseforge_key.txt"
    if f.is_file():
        for line in f.read_text(encoding="utf-8-sig").splitlines():
            line = line.strip()
            if line and not line.startswith("#"):
                return line
    return getattr(config, "CURSEFORGE_API_KEY", "").strip()


def available() -> bool:
    return bool(api_key())


def _get(path: str, params: dict | None = None):
    key = api_key()
    if not key:
        raise CurseError(tr("Каталогу карт нужен бесплатный ключ CurseForge (инструкция в README)."))
    try:
        r = requests.get(f"{API}{path}", params=params, timeout=20,
                         headers={"x-api-key": key, "Accept": "application/json", "User-Agent": USER_AGENT})
    except requests.RequestException:
        raise CurseError(tr("Нет подключения к интернету или сервер не отвечает.")) from None
    if r.status_code == 403:
        raise CurseError(tr("CurseForge не принял API-ключ. Проверьте его в curseforge_key.txt."))
    if r.status_code >= 400:
        raise CurseError(tr("Сервер ответил ошибкой {code}.", code=r.status_code))
    return r.json()


def categories() -> list[dict]:
    data = _get("/categories", {"gameId": GAME_MINECRAFT, "classId": CLASS_WORLDS}).get("data", [])
    return sorted(({"id": c["id"], "name": c["name"]} for c in data if c.get("id") != CLASS_WORLDS),
                  key=lambda c: c["name"])


def search(query: str, sort: str = "popularity", category: int | None = None, mc: str | None = None,
           offset: int = 0, limit: int = 20) -> dict:
    params = {"gameId": GAME_MINECRAFT, "classId": CLASS_WORLDS, "searchFilter": query or "",
              "sortField": SORTS.get(sort, 2), "sortOrder": "desc", "index": max(0, int(offset)),
              "pageSize": max(1, min(50, int(limit)))}
    if category:
        params["categoryId"] = int(category)
    if mc:
        params["gameVersion"] = mc
    data = _get("/mods/search", params)
    hits = []
    for m in data.get("data", []):
        versions = sorted({v for f in m.get("latestFiles", []) for v in f.get("gameVersions", [])
                           if re.match(r"^\d+\.\d+", v)}, reverse=True)
        hits.append({
            "id": str(m["id"]), "title": m.get("name"), "description": m.get("summary", ""),
            "icon": (m.get("logo") or {}).get("thumbnailUrl", ""), "author": (m.get("authors") or [{}])[0].get("name", ""),
            "downloads": int(m.get("downloadCount") or 0), "follows": int(m.get("thumbsUpCount") or 0),
            "categories": [c.get("name") for c in m.get("categories", [])][:4], "kind": "map",
            "versions": versions[:4], "url": (m.get("links") or {}).get("websiteUrl", ""),
        })
    pag = data.get("pagination", {})
    return {"hits": hits, "total": min(int(pag.get("totalCount", len(hits))), 10000), "offset": offset}


def project(mod_id: str) -> dict:
    m = _get(f"/mods/{int(mod_id)}").get("data", {})
    files = _get(f"/mods/{int(mod_id)}/files", {"pageSize": 40}).get("data", [])
    return {
        "project": {
            "id": str(m.get("id")), "title": m.get("name"), "description": m.get("summary", ""), "body": "",
            "icon": (m.get("logo") or {}).get("thumbnailUrl", ""), "downloads": int(m.get("downloadCount") or 0),
            "follows": int(m.get("thumbsUpCount") or 0), "categories": [c.get("name") for c in m.get("categories", [])],
            "kind": "map", "gallery": [s.get("url") for s in (m.get("screenshots") or [])][:8],
            "links": {"website_url": (m.get("links") or {}).get("websiteUrl", "")}, "slug": m.get("slug"),
            "installed": False,
        },
        "versions": [{
            "id": str(f["id"]), "name": f.get("displayName") or f.get("fileName"), "number": f.get("fileName"),
            "type": {1: "release", 2: "beta", 3: "alpha"}.get(f.get("releaseType"), "release"),
            "loaders": [], "games": [v for v in f.get("gameVersions", []) if re.match(r"^\d+\.\d+", v)][:4],
            "date": f.get("fileDate", ""), "downloads": int(f.get("downloadCount") or 0),
        } for f in files],
    }


def download_map(mod_id: str, file_id: str | None, cancel: threading.Event, report) -> tuple[Path, str, str]:
    """Скачивает архив карты. Возвращает (путь к zip, название карты, ссылка на сайт)."""
    m = _get(f"/mods/{int(mod_id)}").get("data", {})
    title = m.get("name") or "map"
    site = (m.get("links") or {}).get("websiteUrl", "")
    if file_id:
        f = _get(f"/mods/{int(mod_id)}/files/{int(file_id)}").get("data", {})
    else:
        files = _get(f"/mods/{int(mod_id)}/files", {"pageSize": 10}).get("data", [])
        if not files:
            raise CurseError(tr("У этой версии нет файлов для скачивания."))
        f = files[0]
    url = f.get("downloadUrl")
    if not url:
        raise CurseError(tr("Автор запретил скачивание через сторонние программы. Скачайте карту на сайте и импортируйте .zip: {url}", url=site))
    total = max(1, int(f.get("fileLength") or 0))
    got = {"n": 0}

    def on_bytes(n):
        got["n"] += n
        report(status=tr("Загрузка карты: {name}", name=title), progress=got["n"], maximum=total)

    dest = CACHE_DIR / f"map-{int(mod_id)}-{f.get('id')}.zip"
    download(url, dest, cancel=cancel, on_bytes=on_bytes)
    return dest, title, site


def install_world_zip(zip_path: Path, saves: Path, title: str, cancel: threading.Event | None = None) -> str:
    """Распаковывает мир из .zip в saves/. Сам находит папку с level.dat внутри архива."""
    saves = saves.resolve()
    saves.mkdir(parents=True, exist_ok=True)
    try:
        z = zipfile.ZipFile(zip_path)
    except zipfile.BadZipFile:
        raise CurseError(tr("Это не архив .zip с миром Minecraft.")) from None
    with z:
        names = [n for n in z.namelist() if not n.startswith("__MACOSX/")]
        roots = sorted((n[: -len("level.dat")] for n in names if n.endswith("level.dat") and not n.endswith("/level.dat_old")),
                       key=lambda p: p.count("/"))
        if not roots:
            raise CurseError(tr("В архиве нет мира Minecraft (не найден level.dat)."))
        prefix = roots[0]
        base = prefix.rstrip("/").rsplit("/", 1)[-1] if prefix else ""
        name = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", base or title or "world").strip(" .") or "world"
        target_name, i = name, 2
        while (saves / target_name).exists():
            target_name = f"{name} ({i})"
            i += 1
        target = saves / target_name
        for info in z.infolist():
            if info.is_dir() or not info.filename.startswith(prefix) or info.filename.startswith("__MACOSX/"):
                continue
            if cancel is not None and cancel.is_set():
                shutil.rmtree(target, ignore_errors=True)
                raise Cancelled()
            out = (target / info.filename[len(prefix):]).resolve()
            if not out.is_relative_to(target.resolve()):
                continue
            out.parent.mkdir(parents=True, exist_ok=True)
            with z.open(info) as src, open(out, "wb") as dst:
                shutil.copyfileobj(src, dst)
    return target_name
