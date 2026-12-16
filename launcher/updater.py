"""Автообновление лаунчера через GitHub Releases.

Как выпустить обновление:
  1. Поднимите APP_VERSION в launcher/config.py (или просто создайте тег —
     GitHub Actions из .github/workflows/release.yml подставит версию сам).
  2. Создайте релиз с тегом вида v2.1.0 и приложите NecherLauncher.exe.
У всех, у кого .exe-версия, лаунчер сам предложит обновиться.
"""
from __future__ import annotations

import os
import re
import subprocess
import sys
import tempfile
import threading
from pathlib import Path

from .config import APP_VERSION, IS_WINDOWS, github_repo
from .i18n import tr
from .net import download, get_json


def _vt(v: str) -> tuple:
    nums = re.findall(r"\d+", v or "")
    return tuple(int(x) for x in nums[:4]) or (0,)


def is_frozen() -> bool:
    return bool(getattr(sys, "frozen", False))


def check() -> dict | None:
    repo = github_repo()
    if not repo:
        return None
    data = get_json(f"https://api.github.com/repos/{repo}/releases/latest",
                    headers={"Accept": "application/vnd.github+json"})
    latest = (data.get("tag_name") or "").lstrip("vV")
    if not latest or _vt(latest) <= _vt(APP_VERSION):
        return None
    asset = next((a for a in data.get("assets", []) if a.get("name", "").lower().endswith(".exe")), None)
    return {
        "version": latest,
        "notes": (data.get("body") or "")[:4000],
        "page": data.get("html_url", ""),
        "asset": asset.get("browser_download_url") if asset else "",
        "size": asset.get("size", 0) if asset else 0,
        "can_install": bool(asset) and is_frozen() and IS_WINDOWS,
    }


def install(info: dict, report, cancel: threading.Event) -> None:
    """Скачивает новый .exe и подменяет текущий после закрытия лаунчера."""
    if not (is_frozen() and IS_WINDOWS and info.get("asset")):
        raise RuntimeError(tr("Автоустановка доступна только для .exe-версии на Windows."))
    exe = Path(sys.executable).resolve()
    new = exe.with_name(exe.stem + ".update.exe")
    total = max(1, int(info.get("size") or 0))
    got = {"n": 0}

    def on_bytes(n):
        got["n"] += n
        report(status=tr("Загрузка обновления {version}…", version=info["version"]), progress=got["n"], maximum=total)

    download(info["asset"], new, cancel=cancel, on_bytes=on_bytes)
    bat = Path(tempfile.gettempdir()) / "necher_update.bat"
    pid = os.getpid()
    bat.write_text(
        "@echo off\r\n"
        "chcp 65001 >nul\r\n"
        ":wait\r\n"
        f'tasklist /FI "PID eq {pid}" 2>nul | find "{pid}" >nul && (timeout /t 1 /nobreak >nul & goto wait)\r\n'
        f'move /y "{new}" "{exe}" >nul\r\n'
        f'start "" "{exe}"\r\n'
        'del "%~f0"\r\n',
        encoding="utf-8",
    )
    flags = 0x00000008 | 0x08000000  # DETACHED_PROCESS | CREATE_NO_WINDOW
    subprocess.Popen(["cmd", "/c", str(bat)], creationflags=flags, close_fds=True)
