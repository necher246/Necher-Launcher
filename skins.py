"""Скины и плащи лицензионного аккаунта + локальная библиотека скинов."""
from __future__ import annotations

import base64
import shutil
import struct
import time
import uuid
from pathlib import Path

import requests

from .config import SKINS_DIR, JsonStore
from .i18n import tr
from .net import USER_AGENT

PROFILE_URL = "https://api.minecraftservices.com/minecraft/profile"


class SkinError(Exception):
    pass


def _headers(token: str) -> dict:
    return {"Authorization": f"Bearer {token}", "User-Agent": USER_AGENT}


def _check(r: requests.Response) -> dict:
    if r.status_code == 401:
        raise SkinError(tr("Сессия устарела — войдите в аккаунт заново."))
    if r.status_code == 429:
        raise SkinError(tr("Слишком много запросов. Подождите минуту."))
    if r.status_code >= 400:
        try:
            msg = r.json().get("errorMessage") or r.json().get("error")
        except ValueError:
            msg = r.text[:200]
        raise SkinError(tr("Сервер Minecraft вернул ошибку: {err}", err=msg or r.status_code))
    try:
        return r.json()
    except ValueError:
        return {}


def _texture_data(url: str) -> str:
    if not url:
        return ""
    url = url.replace("http://", "https://")
    try:
        r = requests.get(url, timeout=15, headers={"User-Agent": USER_AGENT})
        r.raise_for_status()
        return "data:image/png;base64," + base64.b64encode(r.content).decode()
    except requests.RequestException:
        return ""


def _shape(profile: dict) -> dict:
    skins = profile.get("skins") or []
    active = next((s for s in skins if s.get("state") == "ACTIVE"), skins[0] if skins else {})
    capes = profile.get("capes") or []
    return {
        "name": profile.get("name"),
        "skin": _texture_data(active.get("url", "")),
        "variant": (active.get("variant") or "CLASSIC").lower(),
        "capes": [{"id": c["id"], "alias": c.get("alias") or "Cape", "active": c.get("state") == "ACTIVE",
                   "texture": _texture_data(c.get("url", ""))} for c in capes],
    }


def get_profile(token: str) -> dict:
    try:
        return _shape(_check(requests.get(PROFILE_URL, headers=_headers(token), timeout=20)))
    except requests.RequestException:
        raise SkinError(tr("Нет подключения к интернету или сервер не отвечает.")) from None


def validate_png(path: Path) -> tuple[int, int]:
    with open(path, "rb") as f:
        head = f.read(24)
    if head[:8] != b"\x89PNG\r\n\x1a\n":
        raise SkinError(tr("Скин должен быть PNG-файлом."))
    w, h = struct.unpack(">II", head[16:24])
    if (w, h) not in ((64, 64), (64, 32)):
        raise SkinError(tr("Размер скина должен быть 64×64 или 64×32 пикселя (сейчас {w}×{h}).", w=w, h=h))
    return w, h


def upload(token: str, path: Path, variant: str) -> dict:
    validate_png(path)
    try:
        with open(path, "rb") as f:
            r = requests.post(f"{PROFILE_URL}/skins", headers=_headers(token), timeout=30,
                              data={"variant": "slim" if variant == "slim" else "classic"},
                              files={"file": ("skin.png", f, "image/png")})
        return _shape(_check(r))
    except requests.RequestException:
        raise SkinError(tr("Нет подключения к интернету или сервер не отвечает.")) from None


def reset(token: str) -> dict:
    try:
        return _shape(_check(requests.delete(f"{PROFILE_URL}/skins/active", headers=_headers(token), timeout=20)))
    except requests.RequestException:
        raise SkinError(tr("Нет подключения к интернету или сервер не отвечает.")) from None


def set_cape(token: str, cape_id: str | None) -> dict:
    try:
        if cape_id:
            r = requests.put(f"{PROFILE_URL}/capes/active", headers=_headers(token), json={"capeId": cape_id}, timeout=20)
        else:
            r = requests.delete(f"{PROFILE_URL}/capes/active", headers=_headers(token), timeout=20)
        return _shape(_check(r))
    except requests.RequestException:
        raise SkinError(tr("Нет подключения к интернету или сервер не отвечает.")) from None


# ── локальная библиотека ────────────────────────────────────────────────────
class SkinLibrary:
    def __init__(self):
        self.store = JsonStore(SKINS_DIR / "library.json", {"skins": []})

    def list(self) -> list[dict]:
        out = []
        for s in self.store.data["skins"]:
            p = SKINS_DIR / s["file"]
            if p.is_file():
                out.append({**s, "data": "data:image/png;base64," + base64.b64encode(p.read_bytes()).decode()})
        return out

    def add(self, src: Path, name: str, variant: str) -> dict:
        validate_png(src)
        sid = uuid.uuid4().hex[:10]
        dest = SKINS_DIR / f"{sid}.png"
        shutil.copyfile(src, dest)
        entry = {"id": sid, "file": dest.name, "name": (name or src.stem)[:32],
                 "variant": "slim" if variant == "slim" else "classic", "added": int(time.time())}
        self.store.data["skins"].insert(0, entry)
        self.store.save()
        return entry

    def path(self, sid: str) -> Path:
        for s in self.store.data["skins"]:
            if s["id"] == sid:
                return SKINS_DIR / s["file"]
        raise SkinError(tr("Скин не найден."))

    def get(self, sid: str) -> dict:
        for s in self.store.data["skins"]:
            if s["id"] == sid:
                return s
        raise SkinError(tr("Скин не найден."))

    def remove(self, sid: str) -> None:
        p = self.path(sid)
        p.unlink(missing_ok=True)
        self.store.data["skins"] = [s for s in self.store.data["skins"] if s["id"] != sid]
        self.store.save()
