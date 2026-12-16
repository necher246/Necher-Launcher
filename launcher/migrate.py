"""Перенос из официального лаунчера Minecraft (папка .minecraft): миры, ресурспаки, шейдеры, серверы, настройки."""
from __future__ import annotations

import os
import shutil
import threading
from pathlib import Path

from .config import IS_MAC, IS_WINDOWS
from .net import Cancelled


def official_dir() -> Path:
    if IS_WINDOWS:
        return Path(os.environ.get("APPDATA", str(Path.home()))) / ".minecraft"
    if IS_MAC:
        return Path.home() / "Library" / "Application Support" / "minecraft"
    return Path.home() / ".minecraft"


def scan() -> dict:
    d = official_dir()
    def count(sub, pred):
        p = d / sub
        return sum(1 for x in p.iterdir() if pred(x)) if p.is_dir() else 0
    return {
        "path": str(d), "found": d.is_dir(),
        "saves": count("saves", lambda x: (x / "level.dat").is_file()),
        "resourcepacks": count("resourcepacks", lambda x: x.suffix.lower() == ".zip" or x.is_dir()),
        "shaderpacks": count("shaderpacks", lambda x: x.suffix.lower() == ".zip" or x.is_dir()),
        "servers": (d / "servers.dat").is_file(),
        "options": (d / "options.txt").is_file(),
    }


def _unique(target: Path) -> Path:
    if not target.exists():
        return target
    i = 2
    while True:
        cand = target.with_name(f"{target.name} ({i})" if target.is_dir() else f"{target.stem} ({i}){target.suffix}")
        if not cand.exists():
            return cand
        i += 1


def run(inst: Path, parts: list[str], report, cancel: threading.Event) -> dict:
    src = official_dir()
    copied = {}
    for part in parts:
        if part in ("saves", "resourcepacks", "shaderpacks"):
            folder = src / part
            if not folder.is_dir():
                continue
            items = [x for x in folder.iterdir() if (part != "saves" or (x / "level.dat").is_file())]
            for i, item in enumerate(items):
                if cancel.is_set():
                    raise Cancelled()
                report(status=f"{part}: {item.name}", progress=i, maximum=len(items))
                dest = _unique(inst / part / item.name)
                dest.parent.mkdir(parents=True, exist_ok=True)
                if item.is_dir():
                    shutil.copytree(item, dest, ignore=shutil.ignore_patterns("session.lock"))
                else:
                    shutil.copy2(item, dest)
            copied[part] = len(items)
        elif part in ("servers", "options"):
            name = "servers.dat" if part == "servers" else "options.txt"
            if (src / name).is_file():
                shutil.copy2(src / name, inst / name)
                copied[part] = 1
    return copied
