"""Версии, установка (Vanilla / Fabric / Forge / Quilt / NeoForge), сборки и запуск игры."""
from __future__ import annotations

import json
import os
import re
import shlex
import shutil
import subprocess
import threading
import time
import uuid
from pathlib import Path
from typing import Callable

import minecraft_launcher_lib as mll

from .config import APP_ID, APP_VERSION, INSTANCES_DIR, IS_WINDOWS, MC_DIR, PROFILES_FILE, JsonStore
from .i18n import tr
from .net import Cancelled

ALL_LOADERS = ("vanilla", "fabric", "forge", "quilt", "neoforge")
LOADER_NAMES = {"vanilla": "Vanilla", "fabric": "Fabric", "forge": "Forge", "quilt": "Quilt", "neoforge": "NeoForge"}
ICONS = ("grass", "stone", "diamond", "gold", "redstone", "emerald", "ender", "netherite", "lapis", "copper", "tnt", "obsidian")
LATEST = "latest-release"


class LauncherError(Exception):
    pass


# ═════════════════════════════════════════════════════════════════════════════
#  Сборки (профили)
# ═════════════════════════════════════════════════════════════════════════════
class ProfileManager:
    def __init__(self):
        self.store = JsonStore(PROFILES_FILE, {"selected": None, "profiles": []})
        if not self.store.data["profiles"]:
            p = self.normalize({"name": tr("Последний релиз"), "mc_version": LATEST, "icon": "grass"})
            self.store.data["profiles"].append(p)
            self.store.data["selected"] = p["id"]
            self.store.save()
        else:  # миграция старых сборок
            self.store.data["profiles"] = [self.normalize(p) for p in self.store.data["profiles"]]

    @staticmethod
    def normalize(p: dict) -> dict:
        loader = p.get("loader", "vanilla")
        return {
            "id": p.get("id") or uuid.uuid4().hex[:10],
            "name": (p.get("name") or tr("Новая сборка")).strip()[:40],
            "mc_version": p.get("mc_version") or LATEST,
            "loader": loader if loader in ALL_LOADERS else "vanilla",
            "loader_version": (p.get("loader_version") or "").strip(),   # пусто = последняя
            "icon": p.get("icon") if p.get("icon") in ICONS else "grass",
            "ram_mb": int(p.get("ram_mb") or 0),                         # 0 = как в настройках
            "java_path": (p.get("java_path") or "").strip(),
            "jvm_args": (p.get("jvm_args") or "").strip(),
            "game_args": (p.get("game_args") or "").strip(),
            "installed_id": p.get("installed_id") or "",
            "resolved_mc": p.get("resolved_mc") or "",
            "last_played": int(p.get("last_played") or 0),
            "playtime": int(p.get("playtime") or 0),                     # секунды
            "created": int(p.get("created") or time.time()),
            "source": p.get("source") or "",                             # например «modrinth:<id>»
        }

    def payload(self) -> dict:
        return {"profiles": self.store.data["profiles"], "selected": self.store.data["selected"]}

    def get(self, pid: str) -> dict:
        for p in self.store.data["profiles"]:
            if p["id"] == pid:
                return p
        raise LauncherError(tr("Сборка не найдена."))

    def save(self, data: dict) -> dict:
        with self.store.lock:
            profiles = self.store.data["profiles"]
            for i, p in enumerate(profiles):
                if p["id"] == data.get("id"):
                    merged = {**p, **data}
                    if any(p.get(k) != merged.get(k) for k in ("mc_version", "loader", "loader_version")):
                        merged["installed_id"] = ""
                    profiles[i] = self.normalize(merged)
                    self.store.data["selected"] = profiles[i]["id"]
                    self.store.save()
                    return profiles[i]
            new = self.normalize({**data, "id": None, "installed_id": "", "playtime": 0, "last_played": 0})
            profiles.append(new)
            self.store.data["selected"] = new["id"]
            self.store.save()
            return new

    def update(self, pid: str, **fields) -> dict:
        with self.store.lock:
            p = self.get(pid)
            p.update(fields)
            self.store.save()
            return p

    def delete(self, pid: str, delete_files: bool) -> None:
        with self.store.lock:
            self.store.data["profiles"] = [p for p in self.store.data["profiles"] if p["id"] != pid]
            if self.store.data["selected"] == pid:
                self.store.data["selected"] = (
                    self.store.data["profiles"][0]["id"] if self.store.data["profiles"] else None
                )
            self.store.save()
        if delete_files:
            shutil.rmtree(INSTANCES_DIR / pid, ignore_errors=True)

    def select(self, pid: str) -> None:
        with self.store.lock:
            self.get(pid)
            self.store.data["selected"] = pid
            self.store.save()


INSTANCE_SUBDIRS = ("mods", "resourcepacks", "shaderpacks", "saves", "screenshots", "config")


def instance_dir(pid: str) -> Path:
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,40}", pid or ""):
        raise LauncherError(tr("Сборка не найдена."))
    d = INSTANCES_DIR / pid
    for sub in INSTANCE_SUBDIRS:
        (d / sub).mkdir(parents=True, exist_ok=True)
    return d


def is_legacy_quickplay(mc: str) -> bool:
    """До 1.20 вход на сервер — аргументы --server/--port, с 1.20 — Quick Play."""
    m = re.match(r"^1\.(\d+)", mc or "")
    return bool(m) and int(m.group(1)) < 20


# ═════════════════════════════════════════════════════════════════════════════
#  Установка и запуск
# ═════════════════════════════════════════════════════════════════════════════
Reporter = Callable[..., None]  # report(status=?, progress=?, maximum=?)


class GameManager:
    def __init__(self):
        self._versions: list[dict] | None = None
        self._versions_time = 0.0
        self._loader_cache: dict[tuple, tuple[float, list]] = {}
        self.process: subprocess.Popen | None = None
        self.running_profile: str | None = None
        self.started_at = 0.0
        self.cancel_event = threading.Event()
        self._lock = threading.Lock()

    # ── версии ──────────────────────────────────────────────────────────────
    def versions(self, include_snapshots: bool) -> list[dict]:
        if self._versions is None or time.time() - self._versions_time > 600:
            try:
                raw = mll.utils.get_version_list()
                self._versions = [{"id": v["id"], "type": v["type"]} for v in raw]
                self._versions_time = time.time()
            except Exception as e:
                if self._versions is None:
                    installed = self.installed()
                    if not installed:
                        raise LauncherError(tr("Не удалось загрузить список версий: {err}", err=e)) from e
                    return [{"id": v, "type": "installed"} for v in installed]
        allowed = {"release", "snapshot"} if include_snapshots else {"release"}
        return [v for v in self._versions if v["type"] in allowed]

    @staticmethod
    def installed() -> list[str]:
        try:
            return [v["id"] for v in mll.utils.get_installed_versions(str(MC_DIR))]
        except Exception:
            return []

    @staticmethod
    def latest_release() -> str:
        return mll.utils.get_latest_version()["release"]

    # ── загрузчики ──────────────────────────────────────────────────────────
    @staticmethod
    def _mod_loader_module():
        ml = getattr(mll, "mod_loader", None)
        return ml if ml is not None and hasattr(ml, "get_mod_loader") else None

    def available_loaders(self) -> list[str]:
        ml = self._mod_loader_module()
        ids: set[str] = set()
        if ml is not None:
            try:
                ids = set(ml.list_mod_loader())
            except Exception:
                ids = set()
        for legacy in ("forge", "fabric", "quilt"):
            if hasattr(mll, legacy):
                ids.add(legacy)
        return ["vanilla"] + [x for x in ALL_LOADERS[1:] if x in ids]

    def loader_versions(self, loader: str, mc: str) -> list[str]:
        if loader == "vanilla" or not mc or mc == LATEST:
            return []
        key = (loader, mc)
        cached = self._loader_cache.get(key)
        if cached and time.time() - cached[0] < 600:
            return cached[1]
        result: list[str] = []
        ml = self._mod_loader_module()
        try:
            if ml is not None and loader in self.available_loaders():
                obj = ml.get_mod_loader(loader)
                try:
                    result = list(obj.get_loader_versions(mc, stable_only=False))
                except TypeError:
                    result = list(obj.get_loader_versions(mc, False))
            elif loader == "fabric":
                result = [v["version"] for v in mll.fabric.get_all_loader_versions()]
            elif loader == "quilt" and hasattr(mll, "quilt"):
                result = [v["version"] for v in mll.quilt.get_all_loader_versions()]
            elif loader == "forge":
                result = [v for v in mll.forge.list_forge_versions() if v.startswith(mc + "-")]
        except Exception:
            result = []
        result = result[:80]
        self._loader_cache[key] = (time.time(), result)
        return result

    # ── Java ────────────────────────────────────────────────────────────────
    @staticmethod
    def runtime_java(mc_version: str) -> str | None:
        """Java от Mojang, которую minecraft-launcher-lib скачал для этой версии."""
        try:
            path = MC_DIR / "versions" / mc_version / f"{mc_version}.json"
            component = json.loads(path.read_text(encoding="utf-8")).get("javaVersion", {}).get("component")
            if component:
                exe = mll.runtime.get_executable_path(component, str(MC_DIR))
                if exe and os.path.exists(exe):
                    return exe
        except Exception:
            pass
        return None

    # ── установка ───────────────────────────────────────────────────────────
    def _callback(self, report: Reporter) -> dict:
        def check():
            if self.cancel_event.is_set():
                raise Cancelled()

        def status(s):
            check()
            report(status=_translate_status(s))

        def progress(v):
            check()
            report(progress=v)

        def maximum(v):
            check()
            report(maximum=v)

        return {"setStatus": status, "setProgress": progress, "setMax": maximum}

    def resolve_mc(self, profile: dict) -> str:
        mc = profile["mc_version"]
        return self.latest_release() if mc == LATEST else mc

    def install(self, profile: dict, report: Reporter, java_override: str = "") -> tuple[str, str]:
        """Возвращает (id установленной версии, версия Minecraft)."""
        mc = self.resolve_mc(profile)
        callback = self._callback(report)
        report(status=tr("Загрузка Minecraft {mc}…", mc=mc), progress=0, maximum=0)
        mll.install.install_minecraft_version(mc, str(MC_DIR), callback=callback)

        loader = profile["loader"]
        if loader == "vanilla":
            return mc, mc

        java = java_override or self.runtime_java(mc)
        before = set(self.installed())
        report(status=tr("Установка {loader} для {mc}…", loader=LOADER_NAMES[loader], mc=mc), progress=0, maximum=0)
        result = self._install_loader(loader, mc, profile.get("loader_version") or "", callback, java)
        if isinstance(result, str) and result in self.installed():
            return result, mc
        return self._detect_loader_version(loader, mc, before), mc

    def _pick_loader_version(self, loader: str, mc: str, wanted: str, available: list[str]) -> str | None:
        if not wanted:
            return None
        candidates = [wanted, f"{mc}-{wanted}"]
        if wanted.startswith(mc + "-"):
            candidates.append(wanted[len(mc) + 1:])
        for c in candidates:
            if c in available:
                return c
        for v in available:
            if v.endswith("-" + wanted) or v.endswith(wanted):
                return v
        return wanted

    def _install_loader(self, loader: str, mc: str, loader_version: str, callback: dict, java: str | None):
        name = LOADER_NAMES[loader]
        ml = self._mod_loader_module()
        if ml is not None:
            try:
                obj = ml.get_mod_loader(loader)
            except Exception:
                obj = None
            if obj is not None:
                if hasattr(obj, "is_minecraft_version_supported") and not obj.is_minecraft_version_supported(mc):
                    raise LauncherError(tr("{loader} не поддерживает Minecraft {mc}.", loader=name, mc=mc))
                lv = None
                if loader_version:
                    lv = self._pick_loader_version(loader, mc, loader_version, self.loader_versions(loader, mc))
                try:
                    return obj.install(mc, str(MC_DIR), loader_version=lv, callback=callback, java=java)
                except Cancelled:
                    raise
                except Exception as e:
                    if type(e).__name__ in ("VersionNotFound", "UnsupportedVersion"):
                        raise LauncherError(tr("{loader} для Minecraft {mc} не найден.", loader=name, mc=mc)) from None
                    raise

        # minecraft-launcher-lib 6.x / 7.x: отдельные модули
        if loader in ("fabric", "quilt"):
            mod = getattr(mll, loader, None)
            if mod is None:
                raise LauncherError(tr("{loader} не поддерживается этой версией библиотеки.", loader=name))
            if not mod.is_minecraft_version_supported(mc):
                raise LauncherError(tr("{loader} не поддерживает Minecraft {mc}.", loader=name, mc=mc))
            lv = loader_version or mod.get_latest_loader_version()
            installer = mod.install_fabric if loader == "fabric" else mod.install_quilt
            installer(mc, str(MC_DIR), loader_version=lv, callback=callback, java=java)
            return f"{'fabric' if loader == 'fabric' else 'quilt'}-loader-{lv}-{mc}"

        if loader == "forge":
            if loader_version:
                forge_version = self._pick_loader_version("forge", mc, loader_version, self.loader_versions("forge", mc))
            else:
                forge_version = mll.forge.find_forge_version(mc)
            if not forge_version:
                raise LauncherError(tr("{loader} для Minecraft {mc} не найден.", loader=name, mc=mc))
            if not mll.forge.supports_automatic_install(forge_version):
                raise LauncherError(tr("Forge {version} нельзя установить автоматически.", version=forge_version))
            mll.forge.install_forge_version(forge_version, str(MC_DIR), callback=callback, java=java)
            return mll.forge.forge_to_installed_version(forge_version)

        raise LauncherError(tr("{loader} не поддерживается этой версией библиотеки.", loader=name))

    def _detect_loader_version(self, loader: str, mc: str, before: set[str]) -> str:
        def match(v: str) -> bool:
            low = v.lower()
            if loader == "fabric":
                return low.startswith("fabric-loader-") and low.endswith("-" + mc)
            if loader == "quilt":
                return low.startswith("quilt-loader-") and low.endswith("-" + mc)
            if loader == "neoforge":
                return "neoforge" in low
            return "forge" in low and "neoforge" not in low and mc in low

        installed = self.installed()
        fresh = [v for v in installed if v not in before and match(v)]
        candidates = fresh or sorted((v for v in installed if match(v)), reverse=True)
        if not candidates:
            raise LauncherError(tr("{loader} установлен, но версия не найдена. Попробуйте ещё раз.", loader=LOADER_NAMES[loader]))
        return candidates[0]

    # ── запуск ──────────────────────────────────────────────────────────────
    def is_running(self) -> bool:
        return self.process is not None and self.process.poll() is None

    def launch(
        self,
        profile: dict,
        version_id: str,
        mc: str,
        creds: dict,
        settings: dict,
        on_line: Callable[[str], None],
        on_exit: Callable[[int, float], None],
        quick: dict | None = None,
    ) -> None:
        game_dir = instance_dir(profile["id"])
        ram = int(profile.get("ram_mb") or settings.get("ram_mb") or 4096)
        jvm_args = [f"-Xmx{ram}M", f"-Xms{min(ram, 1024)}M"]
        extra = profile.get("jvm_args") or settings.get("jvm_args") or ""
        if extra.strip():
            jvm_args += shlex.split(extra, posix=not IS_WINDOWS)

        options = {
            "username": creds["username"],
            "uuid": creds["uuid"],
            "token": creds["token"],
            "jvmArguments": jvm_args,
            "gameDirectory": str(game_dir),
            "launcherName": APP_ID,
            "launcherVersion": APP_VERSION,
            "customResolution": True,
            "resolutionWidth": str(settings.get("width") or 1280),
            "resolutionHeight": str(settings.get("height") or 720),
        }
        if quick and quick.get("type") == "server":
            host, port = quick["host"], str(quick.get("port") or 25565)
            if is_legacy_quickplay(mc):
                options["server"], options["port"] = host, port
            else:
                options["quickPlayMultiplayer"] = f"{host}:{port}"
        elif quick and quick.get("type") == "world" and not is_legacy_quickplay(mc):
            options["quickPlaySingleplayer"] = quick["name"]

        java = profile.get("java_path") or settings.get("java_path")
        if java:
            if not os.path.exists(java):
                raise LauncherError(tr("Java не найдена по пути: {path}", path=java))
            options["executablePath"] = java

        command = mll.command.get_minecraft_command(version_id, str(MC_DIR), options)
        if profile.get("game_args"):
            command += shlex.split(profile["game_args"], posix=not IS_WINDOWS)

        kwargs = {}
        if IS_WINDOWS:
            kwargs["creationflags"] = subprocess.CREATE_NO_WINDOW
        with self._lock:
            if self.is_running():
                raise LauncherError(tr("Игра уже запущена."))
            self.process = subprocess.Popen(
                command,
                cwd=str(game_dir),
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                stdin=subprocess.DEVNULL,
                text=True,
                encoding="utf-8",
                errors="replace",
                **kwargs,
            )
            self.running_profile = profile["id"]
            self.started_at = time.time()

        proc, started = self.process, self.started_at

        def pump():
            assert proc.stdout is not None
            for line in proc.stdout:
                on_line(line.rstrip("\n"))
            code = proc.wait()
            self.running_profile = None
            on_exit(code, time.time() - started)

        threading.Thread(target=pump, daemon=True).start()

    def kill(self) -> None:
        if self.is_running():
            self.process.terminate()
            try:
                self.process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                self.process.kill()

    # ── хранилище ───────────────────────────────────────────────────────────
    def storage(self, profiles: list[dict]) -> dict:
        used = {p.get("installed_id") for p in profiles if p.get("installed_id")}
        # версии загрузчиков ссылаются на ванильную через inheritsFrom
        for vid in list(used):
            try:
                data = json.loads((MC_DIR / "versions" / vid / f"{vid}.json").read_text(encoding="utf-8"))
                if data.get("inheritsFrom"):
                    used.add(data["inheritsFrom"])
            except Exception:
                pass
        versions = []
        vdir = MC_DIR / "versions"
        if vdir.is_dir():
            for d in sorted(vdir.iterdir()):
                if d.is_dir():
                    versions.append({"id": d.name, "size": dir_size(d), "used": d.name in used})
        sections = {name: dir_size(MC_DIR / name) for name in ("libraries", "assets", "runtime")}
        sections["instances"] = dir_size(INSTANCES_DIR)
        sections["versions"] = sum(v["size"] for v in versions)
        return {"versions": versions, "sections": sections}

    @staticmethod
    def delete_version(version_id: str) -> None:
        target = (MC_DIR / "versions" / version_id).resolve()
        if target.parent != (MC_DIR / "versions").resolve() or not target.is_dir():
            raise LauncherError(tr("Версия не найдена."))
        shutil.rmtree(target, ignore_errors=True)


def dir_size(path: Path) -> int:
    total = 0
    if not path.exists():
        return 0
    for root, _dirs, files in os.walk(path):
        for f in files:
            try:
                total += os.path.getsize(os.path.join(root, f))
            except OSError:
                pass
    return total


_STATUS_KEYS = {
    "Download Libraries": "Загрузка библиотек",
    "Download Assets": "Загрузка ресурсов",
    "Download Client": "Загрузка клиента",
    "Installation complete": "Установка завершена",
    "Running Forge Installer": "Запуск установщика Forge",
    "Running Forge installer": "Запуск установщика Forge",
    "Download Forge Installer": "Загрузка установщика Forge",
    "Extract version.json": "Распаковка version.json",
    "Download Java runtime": "Загрузка Java",
}


def _translate_status(s) -> str:
    if not isinstance(s, str):
        return str(s)
    for en, ru in _STATUS_KEYS.items():
        if s.startswith(en):
            return tr(ru) + s[len(en):]
    if s.lower().startswith(("install java runtime", "installing java")):
        return tr("Загрузка Java")
    return s
