"""Пути, константы и хранение настроек лаунчера."""
from __future__ import annotations

import copy
import json
import os
import sys
import threading
from pathlib import Path

APP_NAME = "Necher Launcher"
APP_ID = "NecherLauncher"
APP_VERSION = "1.2.0"

# ─────────────────────────────────────────────────────────────────────────────
#  Автообновление через GitHub Releases
#  Впишите свой репозиторий в формате "имя/репозиторий", например
#  "necher/necher-launcher". Пусто — проверка обновлений выключена.
#  Можно также положить файл update_repo.txt рядом с лаунчером.
# ─────────────────────────────────────────────────────────────────────────────
GITHUB_REPO = "necher246/Necher-Launcher"

# ─────────────────────────────────────────────────────────────────────────────
#  Discord-статус («Играет в Necher Launcher»)
#  Создайте приложение на https://discord.com/developers/applications
#  (имя «Necher Launcher»), скопируйте Application ID и вставьте сюда.
#  В разделе Rich Presence → Art Assets загрузите иконку с именем  logo.
# ─────────────────────────────────────────────────────────────────────────────
DISCORD_APP_ID = ""

# ─────────────────────────────────────────────────────────────────────────────
#  Каталог карт (CurseForge). Бесплатный ключ: https://console.curseforge.com
#  → войдите → API Keys → скопируйте ключ сюда (или в файл curseforge_key.txt).
# ─────────────────────────────────────────────────────────────────────────────
CURSEFORGE_API_KEY = ""

IS_WINDOWS = sys.platform.startswith("win")
IS_MAC = sys.platform == "darwin"


def app_root() -> Path:
    """Папка, где лежит лаунчер (рядом с .exe или main.py)."""
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent.parent


def resource_path(*parts: str) -> Path:
    """Путь к ресурсам (работает и из исходников, и из PyInstaller-сборки)."""
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent))
    return base.joinpath(*parts)


def _base_data_dir() -> Path:
    override = os.environ.get("NECHER_DATA_DIR")
    if override:
        return Path(override)
    if IS_WINDOWS:
        return Path(os.environ.get("APPDATA", str(Path.home()))) / ".necherlauncher"
    if IS_MAC:
        return Path.home() / "Library" / "Application Support" / APP_ID
    return Path.home() / ".necherlauncher"


DATA_DIR = _base_data_dir()
MC_DIR = DATA_DIR / "minecraft"          # общие версии, библиотеки, ассеты, Java
INSTANCES_DIR = DATA_DIR / "instances"   # отдельная папка игры на каждую сборку
SETTINGS_FILE = DATA_DIR / "settings.json"
ACCOUNTS_FILE = DATA_DIR / "accounts.json"
PROFILES_FILE = DATA_DIR / "profiles.json"
LOG_FILE = DATA_DIR / "launcher.log"
CACHE_DIR = DATA_DIR / "cache"
BACKUPS_DIR = DATA_DIR / "backups"
SKINS_DIR = DATA_DIR / "skins"


def github_repo() -> str:
    env = os.environ.get("NECHER_UPDATE_REPO", "").strip()
    if env:
        return env
    f = app_root() / "update_repo.txt"
    if f.is_file():
        for line in f.read_text(encoding="utf-8-sig").splitlines():
            line = line.strip()
            if line and not line.startswith("#"):
                return line
    return GITHUB_REPO.strip()


def ensure_dirs() -> None:
    for d in (DATA_DIR, MC_DIR, INSTANCES_DIR, CACHE_DIR, BACKUPS_DIR, SKINS_DIR):
        d.mkdir(parents=True, exist_ok=True)


DEFAULT_SETTINGS = {
    "ram_mb": 4096,            # память по умолчанию для всех сборок
    "java_path": "",           # пусто = Java от Mojang скачивается автоматически
    "jvm_args": "-XX:+UseG1GC -XX:+UnlockExperimentalVMOptions -XX:G1NewSizePercent=20 -XX:MaxGCPauseMillis=50",
    "show_snapshots": False,
    "close_on_launch": False,
    "width": 1280,
    "height": 720,
    "language": "ru",          # ru | en
    "accent": "ember",         # цвет темы
    "check_updates": True,     # проверять обновления лаунчера
    "news_snapshots": False,   # показывать снапшоты в новостях
    "discord_rpc": True,       # статус в Discord
    "auto_backup": True,       # копия изменённых миров после каждой игры
    "auto_backup_keep": 5,     # сколько автокопий хранить на мир
    "friends_group": "",       # код группы друзей
    "friends_nick": "",        # имя в группе (пусто = ник аккаунта)
    "friends_share_server": True,
}


class JsonStore:
    """Маленькое потокобезопасное JSON-хранилище с атомарной записью."""

    def __init__(self, path: Path, default: dict):
        self.path = path
        self._lock = threading.RLock()
        self.data = copy.deepcopy(default)
        if path.is_file():
            try:
                loaded = json.loads(path.read_text(encoding="utf-8"))
                if isinstance(loaded, dict):
                    self.data.update(loaded)
            except (OSError, ValueError):
                # повреждённый файл — сохраним копию и начнём с чистого
                try:
                    path.replace(path.with_suffix(".broken.json"))
                except OSError:
                    pass

    @property
    def lock(self):
        return self._lock

    def save(self) -> None:
        with self._lock:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.path.with_suffix(".tmp")
            tmp.write_text(json.dumps(self.data, ensure_ascii=False, indent=2), encoding="utf-8")
            tmp.replace(self.path)
