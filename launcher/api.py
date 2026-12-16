"""Мост между интерфейсом (JS) и ядром лаунчера (Python).

Все публичные методы класса Api доступны из JS как  window.pywebview.api.<метод>().
Python → JS: события через window.__emit(event, payload).
Долгие операции (установка, загрузки, экспорт) идут как «задачи» с прогрессом и отменой.
"""
from __future__ import annotations

import collections
import json
import logging
import os
import shutil
import subprocess
import sys
import threading
import time
import traceback
from pathlib import Path

import webview

from . import (content, crash, curseforge, gameopts, javafind, migrate, modrinth, mrpack, news, presets,
               servercat, skins, updater, winutil, worlds)
from .discord_rpc import DiscordRPC
from .friends import Friends, new_code, valid_code
from .auth import REDIRECT_URI, AccountManager, AuthError, AuthNetworkError
from .config import (
    APP_NAME, APP_VERSION, BACKUPS_DIR, DATA_DIR, DEFAULT_SETTINGS, DISCORD_APP_ID, IS_MAC, IS_WINDOWS,
    SETTINGS_FILE, JsonStore, github_repo, resource_path,
)
from .game import ICONS, LATEST, LOADER_NAMES, GameManager, LauncherError, ProfileManager, instance_dir
from .i18n import get_lang, set_lang, tr
from .net import Cancelled, NetError
from .system import total_ram_mb

log = logging.getLogger("necher")

KNOWN_ERRORS = (AuthError, LauncherError, modrinth.ModrinthError, mrpack.PackError, skins.SkinError, curseforge.CurseError,
                NetError, ValueError, RuntimeError)
NORMAL_EXIT = (0, 1, 130, 143, -15, -9, 137)


class Api:
    def __init__(self):
        # Подчёркнутые атрибуты pywebview НЕ отдаёт в JS — так и нужно.
        self._window: webview.Window | None = None
        self._settings = JsonStore(SETTINGS_FILE, DEFAULT_SETTINGS)
        set_lang(self._settings.data.get("language", "ru"))
        self._accounts = AccountManager()
        self._profiles = ProfileManager()
        self._game = GameManager()
        self._cancel = self._game.cancel_event
        self._skins = skins.SkinLibrary()
        self._busy = False
        self._task_label = ""
        self._login_active = False
        self._hwnd: int | None = None
        self._maximized = False
        self._fullscreen = False
        self._normal_rect: tuple[int, int, int, int] | None = None
        self._update_info: dict | None = None
        self._discord = DiscordRPC(os.environ.get("NECHER_DISCORD_APP_ID") or DISCORD_APP_ID)
        self._friends = Friends(lambda lst: self._emit("friends", self._friends_payload()))
        self._launcher_started = time.time()
        self._game_tail: collections.deque[str] = collections.deque(maxlen=3000)
        self._log_buffer: list[str] = []
        self._log_lock = threading.Lock()
        self._last_progress = 0.0
        self._progress = {"status": "", "progress": 0, "maximum": 0}
        threading.Thread(target=self._log_flusher, daemon=True).start()

    def _attach(self, window: webview.Window) -> None:
        self._window = window
        winutil.apply_icon_when_ready(APP_NAME, str(resource_path("icon.ico")),
                                      on_found=lambda h: setattr(self, "_hwnd", h))
        if self._settings.data.get("check_updates", True):
            threading.Thread(target=self._bg_update_check, daemon=True).start()
        self._discord.set_enabled(self._settings.data.get("discord_rpc", True))
        self._presence_idle()
        self._restart_friends()

    # ── Discord и друзья: что сейчас делает игрок ───────────────────────────
    def _buttons(self) -> list[dict] | None:
        repo = github_repo()
        return [{"label": "Necher Launcher", "url": f"https://github.com/{repo}"}] if repo else None

    def _presence_idle(self) -> None:
        self._discord.update(tr("В лаунчере"), tr("Выбирает сборку"), start=self._launcher_started, buttons=self._buttons())
        self._friends.set_status(state="launcher")

    def _presence_playing(self, profile: dict, mc: str, quick: dict | None) -> None:
        server = quick.get("host", "") if quick and quick.get("type") == "server" else ""
        share = self._settings.data.get("friends_share_server", True)
        loader = LOADER_NAMES.get(profile["loader"], "")
        state = tr("На сервере {server}", server=server) if server and share else f"Minecraft {mc} · {loader}"
        self._discord.update(tr("Играет: {name}", name=profile["name"]), state, start=time.time(), buttons=self._buttons())
        self._friends.set_status(state="playing", instance=profile["name"], mc=mc, loader=loader,
                                 server=f"{server}:{quick.get('port', 25565)}" if server and share else "")

    def _friends_nick(self) -> str:
        nick = (self._settings.data.get("friends_nick") or "").strip()
        if nick:
            return nick[:24]
        acc = self._accounts.payload().get("active")
        return acc["name"] if acc else "Player"

    def _restart_friends(self) -> None:
        code = self._settings.data.get("friends_group", "")
        if valid_code(code):
            self._friends.start(code, self._friends_nick())
        else:
            self._friends.stop(publish_offline=False)

    def _friends_payload(self) -> dict:
        return {"code": self._friends.code, "friends": self._friends.list(), "error": self._friends.last_error}

    # ── Python → JS ─────────────────────────────────────────────────────────
    def _emit(self, event: str, payload=None) -> None:
        if not self._window:
            return
        try:
            self._window.evaluate_js(
                f"window.__emit && window.__emit({json.dumps(event)}, {json.dumps(payload, ensure_ascii=False)})"
            )
        except Exception:
            pass

    def _toast(self, text: str, kind: str = "info") -> None:
        self._emit("toast", {"text": text, "kind": kind})

    def _log(self, line: str) -> None:
        with self._log_lock:
            self._log_buffer.append(line)
            if len(self._log_buffer) > 2000:
                del self._log_buffer[:1000]

    def _game_line(self, line: str) -> None:
        self._game_tail.append(line)
        self._log(line)

    def _log_flusher(self) -> None:
        while True:
            time.sleep(0.35)
            with self._log_lock:
                if not self._log_buffer:
                    continue
                lines, self._log_buffer = self._log_buffer, []
            self._emit("log", lines)

    def _report(self, status=None, progress=None, maximum=None) -> None:
        if status is not None:
            self._progress["status"] = status
            self._log(f"[{tr('Лаунчер')}] {status}")
        if maximum is not None:
            self._progress["maximum"] = maximum
        if progress is not None:
            self._progress["progress"] = progress
        now = time.time()
        if status is not None or now - self._last_progress > 0.1:
            self._last_progress = now
            self._emit("progress", dict(self._progress))

    # ── задачи с прогрессом и отменой ───────────────────────────────────────
    def _start_task(self, label: str, fn, *args, on_done=None) -> dict:
        if self._busy:
            return {"ok": False, "error": tr("Подождите, идёт другая операция.")}
        self._busy = True
        self._task_label = label
        self._cancel.clear()

        def run():
            self._emit("task", {"stage": "start", "label": label})
            try:
                result = fn(*args)
                self._emit("task", {"stage": "done", "label": label, "result": result})
                if on_done:
                    on_done(result)
            except Cancelled:
                self._report(status=tr("Отменено"), progress=0, maximum=0)
                self._emit("task", {"stage": "cancelled", "label": label})
                self._toast(tr("Операция отменена"), "info")
            except KNOWN_ERRORS as e:
                self._fail(str(e), label)
            except Exception as e:
                log.exception("task %s failed", label)
                self._log(traceback.format_exc())
                self._fail(f"{type(e).__name__}: {e}", label)
            finally:
                self._busy = False
                self._task_label = ""

        threading.Thread(target=run, daemon=True).start()
        return {"ok": True}

    def _fail(self, message: str, label: str = "") -> None:
        self._report(status=message, progress=0, maximum=0)
        self._emit("task", {"stage": "error", "label": label, "error": message})
        self._toast(message, "error")

    def cancel_task(self) -> dict:
        self._cancel.set()
        return {"ok": True}

    # ── состояние ───────────────────────────────────────────────────────────
    def get_state(self) -> dict:
        return {
            "app": {"name": APP_NAME, "version": APP_VERSION, "data_dir": str(DATA_DIR),
                    "platform": sys.platform, "update_repo": github_repo(), "frozen": updater.is_frozen()},
            "settings": self._settings.data,
            "accounts": self._accounts.payload(),
            **self._profiles.payload(),
            "icons": list(ICONS),
            "loaders": self._game.available_loaders(),
            "total_ram_mb": total_ram_mb(),
            "running": self._game.running_profile,
            "busy": self._busy,
            "task": self._task_label,
            "update": self._update_info,
            "window": self.window_state(),
            "templates": presets.templates_payload(),
            "discord_available": self._discord.available,
            "maps_available": curseforge.available(),
            "friends": self._friends_payload(),
        }

    def get_versions(self, include_snapshots: bool = False) -> dict:
        try:
            return {"ok": True, "versions": self._game.versions(bool(include_snapshots)),
                    "installed": self._game.installed()}
        except Exception as e:
            return {"ok": False, "error": str(e), "versions": []}

    def get_loader_versions(self, loader: str, mc: str) -> dict:
        try:
            if mc == LATEST:
                return {"ok": True, "versions": []}
            return {"ok": True, "versions": self._game.loader_versions(loader, mc)}
        except Exception as e:
            return {"ok": False, "error": str(e), "versions": []}

    # ── настройки ───────────────────────────────────────────────────────────
    def save_settings(self, data: dict) -> dict:
        with self._settings.lock:
            for k, v in (data or {}).items():
                if k in DEFAULT_SETTINGS:
                    self._settings.data[k] = v
            self._settings.save()
        set_lang(self._settings.data.get("language", "ru"))
        data = data or {}
        if "discord_rpc" in data:
            self._discord.set_enabled(bool(data["discord_rpc"]))
            if data["discord_rpc"]:
                self._presence_idle()
        if "friends_nick" in data:
            self._friends.set_nick(self._friends_nick())
        return self._settings.data

    def _dialog(self, kind: str, types: tuple, save_name: str = "", multiple: bool = False):
        if not self._window:
            return None
        fd = getattr(webview, "FileDialog", None)
        const = {"open": fd.OPEN if fd else webview.OPEN_DIALOG,
                 "save": fd.SAVE if fd else webview.SAVE_DIALOG}[kind]
        kwargs = {"file_types": types} if types else {}
        if kind == "save":
            kwargs["save_filename"] = save_name
        else:
            kwargs["allow_multiple"] = multiple
        try:
            res = self._window.create_file_dialog(const, **kwargs)
        except Exception:
            res = self._window.create_file_dialog(const)
        if not res:
            return None
        if multiple:
            return list(res)
        return res[0] if isinstance(res, (list, tuple)) else res

    def browse_java(self):
        types = ("Java (java.exe;javaw.exe)", f"{tr('Все файлы')} (*.*)") if IS_WINDOWS else ()
        return self._dialog("open", types)

    def find_java(self) -> list[dict]:
        return javafind.find_java()

    # ── сборки ──────────────────────────────────────────────────────────────
    def save_profile(self, data: dict) -> dict:
        try:
            p = self._profiles.save(data or {})
            return {"ok": True, "profile": p, **self._profiles.payload()}
        except Exception as e:
            return {"ok": False, "error": str(e)}

    def delete_profile(self, pid: str, delete_files: bool = False) -> dict:
        if self._game.running_profile == pid:
            return {"ok": False, "error": tr("Нельзя удалить запущенную сборку.")}
        self._profiles.delete(pid, bool(delete_files))
        return {"ok": True, **self._profiles.payload()}

    def select_profile(self, pid: str) -> dict:
        try:
            self._profiles.select(pid)
        except LauncherError as e:
            return {"ok": False, "error": str(e)}
        return {"ok": True, **self._profiles.payload()}

    def reset_profile_install(self, pid: str) -> dict:
        self._profiles.update(pid, installed_id="")
        return {"ok": True, **self._profiles.payload()}

    def duplicate_profile(self, pid: str) -> dict:
        src = dict(self._profiles.get(pid))

        def work():
            self._report(status=tr("Копирование сборки…"), progress=0, maximum=0)
            new = self._profiles.save({**src, "id": None, "name": f"{src['name']} ({tr('копия')})"[:40]})
            self._profiles.update(new["id"], installed_id=src.get("installed_id", ""),
                                  resolved_mc=src.get("resolved_mc", ""))
            content.duplicate_files(instance_dir(pid), instance_dir(new["id"]))
            self._emit("profiles", self._profiles.payload())
            self._report(status=tr("Готово"), progress=1, maximum=1)
            self._toast(tr("Сборка скопирована"), "success")
            return new["id"]

        return self._start_task("duplicate", work)

    def open_folder(self, kind: str, pid: str | None = None) -> dict:
        try:
            if kind == "data":
                path = DATA_DIR
            elif kind == "backups":
                path = BACKUPS_DIR / (pid or "")
                path.mkdir(parents=True, exist_ok=True)
            else:
                base = instance_dir(pid)
                path = base if kind == "game" else base / kind
                path.mkdir(parents=True, exist_ok=True)
            _open_path(path)
            return {"ok": True}
        except Exception as e:
            return {"ok": False, "error": str(e)}

    def open_path(self, path: str) -> dict:
        p = Path(path)
        try:
            p.resolve().relative_to(DATA_DIR.resolve())
        except ValueError:
            return {"ok": False, "error": tr("Файл не найден.")}
        if p.exists():
            _open_path(p)
            return {"ok": True}
        return {"ok": False, "error": tr("Файл не найден.")}

    def instance_summary(self, pid: str) -> dict:
        inst = instance_dir(pid)
        count = lambda d, exts: sum(1 for f in (inst / d).iterdir()
                                    if f.name.lower().endswith(exts)) if (inst / d).is_dir() else 0
        return {
            "mods": count("mods", (".jar", ".jar.disabled")),
            "resourcepacks": count("resourcepacks", (".zip", ".zip.disabled")),
            "shaders": count("shaderpacks", (".zip", ".zip.disabled")),
            "worlds": sum(1 for d in (inst / "saves").iterdir() if (d / "level.dat").is_file()),
            "screenshots": count("screenshots", (".png", ".jpg")),
        }

    # ── аккаунты ────────────────────────────────────────────────────────────
    def get_accounts(self) -> dict:
        return self._accounts.payload()

    def set_active_account(self, uid: str) -> dict:
        self._accounts.set_active(uid)
        self._friends.set_nick(self._friends_nick())
        return self._accounts.payload()

    def logout(self, uid: str) -> dict:
        self._accounts.remove(uid)
        return self._accounts.payload()

    def add_offline_account(self, name: str) -> dict:
        try:
            self._accounts.add_offline(name)
            self._friends.set_nick(self._friends_nick())
            return {"ok": True, **self._accounts.payload()}
        except AuthError as e:
            return {"ok": False, "error": str(e)}

    def login(self) -> dict:
        if self._login_active:
            return {"ok": False, "error": tr("Окно входа уже открыто.")}
        try:
            url, state = self._accounts.begin_login()
        except AuthError as e:
            return {"ok": False, "error": str(e)}
        self._login_active = True
        threading.Thread(target=self._login_flow, args=(url, state), daemon=True).start()
        return {"ok": True}

    def _login_flow(self, url: str, state: str) -> None:
        win = None
        title = tr("Вход через Microsoft")
        try:
            closed = threading.Event()
            win = webview.create_window(title, url, width=520, height=700, resizable=False,
                                        background_color="#ffffff")
            winutil.apply_icon_when_ready(title, str(resource_path("icon.ico")))
            win.events.closed += lambda *a: closed.set()
            redirected = None
            deadline = time.time() + 15 * 60
            while not closed.is_set() and time.time() < deadline:
                time.sleep(0.3)
                try:
                    current = win.get_current_url()
                except Exception:
                    continue
                if current and current.startswith(REDIRECT_URI):
                    redirected = current
                    break
            if not redirected:
                self._emit("login", {"stage": "cancelled"})
                return
            try:
                win.destroy()
            except Exception:
                pass
            win = None
            self._emit("login", {"stage": "working"})
            acct = self._accounts.finish_login(redirected, state)
            self._friends.set_nick(self._friends_nick())
            self._emit("accounts", self._accounts.payload())
            self._emit("login", {"stage": "done", "name": acct["name"]})
            self._toast(tr("Добро пожаловать, {name}!", name=acct["name"]), "success")
        except AuthError as e:
            self._emit("login", {"stage": "error", "error": str(e)})
            self._toast(str(e), "error")
        except Exception as e:
            log.exception("login failed")
            self._emit("login", {"stage": "error", "error": str(e)})
            self._toast(tr("Ошибка входа: {err}", err=e), "error")
        finally:
            if win is not None:
                try:
                    win.destroy()
                except Exception:
                    pass
            self._login_active = False

    # ── игра ────────────────────────────────────────────────────────────────
    def play(self, pid: str, quick: dict | None = None) -> dict:
        if self._game.is_running():
            return {"ok": False, "error": tr("Игра уже запущена.")}
        return self._start_task("play", self._play_flow, pid, quick)

    def play_server(self, pid: str, address: str) -> dict:
        host, port = worlds.split_address(address)
        return self.play(pid, {"type": "server", "host": host, "port": port or 25565})

    def play_world(self, pid: str, folder: str) -> dict:
        return self.play(pid, {"type": "world", "name": folder})

    def _play_flow(self, pid: str, quick: dict | None):
        profile = dict(self._profiles.get(pid))
        self._emit("game", {"stage": "preparing", "profile": pid})

        self._report(status=tr("Проверка аккаунта…"), progress=0, maximum=0)
        try:
            creds = self._accounts.launch_credentials()
        except AuthNetworkError:
            creds = self._accounts.offline_credentials()
            if not creds:
                raise
            self._toast(tr("Нет интернета — запуск в офлайн-режиме: одиночная игра работает, серверы недоступны."), "info")

        version_id, mc = self._resolve_installed(profile)
        if not version_id:
            java_override = profile.get("java_path") or self._settings.data.get("java_path") or ""
            version_id, mc = self._game.install(profile, self._report, java_override)
            self._profiles.update(pid, installed_id=version_id, resolved_mc=mc)
        if self._cancel.is_set():
            raise Cancelled()

        self._report(status=tr("Запуск игры…"), progress=1, maximum=1)
        self._game_tail.clear()
        self._game.launch(profile, version_id, mc, creds, self._settings.data,
                          on_line=self._game_line,
                          on_exit=lambda code, dur: self._on_game_exit(pid, code, dur), quick=quick)
        self._profiles.update(pid, last_played=int(time.time()))
        self._emit("profiles", self._profiles.payload())
        self._emit("game", {"stage": "running", "profile": pid})
        self._report(status=tr("Игра запущена: {name}", name=profile["name"]), progress=1, maximum=1)
        self._presence_playing(profile, mc, quick)
        if self._settings.data.get("close_on_launch") and self._window:
            self._window.minimize()
        return pid

    def _resolve_installed(self, profile: dict) -> tuple[str | None, str]:
        installed_id = profile.get("installed_id")
        mc = profile.get("resolved_mc") or profile["mc_version"]
        if not installed_id or installed_id not in self._game.installed():
            return None, mc
        if profile["mc_version"] == LATEST and profile["loader"] == "vanilla":
            try:
                if self._game.latest_release() != installed_id:
                    return None, mc
            except Exception:
                pass
        if mc == LATEST:
            mc = installed_id
        return installed_id, mc

    def _on_game_exit(self, pid: str, code: int, duration: float) -> None:
        try:
            p = self._profiles.get(pid)
            self._profiles.update(pid, playtime=int(p.get("playtime", 0) + duration))
            self._emit("profiles", self._profiles.payload())
        except LauncherError:
            pass
        self._log(f"[{tr('Лаунчер')}] {tr('Игра закрыта (код {code})', code=code)}")
        self._presence_idle()
        if self._settings.data.get("auto_backup", True):
            threading.Thread(target=self._auto_backup, args=(pid, time.time() - duration), daemon=True).start()
        self._emit("game", {"stage": "stopped", "code": code, "profile": pid})
        if code not in NORMAL_EXIT:
            try:
                info = crash.analyze(instance_dir(pid), time.time() - duration, list(self._game_tail), code)
                self._emit("crash", {**info, "profile": pid})
            except Exception:
                log.exception("crash analyze failed")
                self._toast(tr("Игра завершилась с ошибкой (код {code}). Подробности — в «Журнале».", code=code), "error")
        if self._settings.data.get("close_on_launch") and self._window:
            try:
                self._window.restore()
            except Exception:
                pass

    def _auto_backup(self, pid: str, since: float) -> None:
        try:
            done = worlds.auto_backup(instance_dir(pid), pid, since, int(self._settings.data.get("auto_backup_keep", 5)))
            if done:
                self._toast(tr("Автобэкап миров: {list}", list=", ".join(done)), "success")
        except Exception:
            log.exception("auto backup failed")

    def kill_game(self) -> dict:
        self._game.kill()
        return {"ok": True}

    def share_log(self, text: str) -> dict:
        try:
            return {"ok": True, "url": crash.share_log(text or "\n".join(self._game_tail))}
        except Exception as e:
            return {"ok": False, "error": str(e)}

    # ── оптимизация и шаблоны ───────────────────────────────────────────────
    def optimize_profile(self, pid: str) -> dict:
        profile = self._profiles.get(pid)
        if profile["loader"] not in presets.OPTIMIZATION:
            return {"ok": False, "error": tr("Для модов нужна сборка с загрузчиком (Fabric, Forge, Quilt или NeoForge).")}

        def work():
            mc, loader = self._mc_loader(pid)
            inst = instance_dir(pid)
            slugs = [("mod", s) for s in presets.OPTIMIZATION[loader]]
            plan, missing = presets.install_list(
                slugs, mc, loader, content.installed_projects(inst),
                on_each=lambda i, n, slug: self._report(status=tr("Подбираем моды оптимизации: {n} из {total}", n=i + 1, total=n), progress=i, maximum=n))
            if not plan:
                self._report(status=tr("Оптимизация уже установлена"), progress=1, maximum=1)
                self._toast(tr("Оптимизация уже установлена"), "success")
                return {"pid": pid, "kind": "mod"}
            content.install_plan(inst, plan, self._cancel, self._report)
            msg = tr("Оптимизация установлена: {list}", list=", ".join(p["title"] for p in plan))
            self._report(status=msg, progress=1, maximum=1)
            self._toast(msg, "success")
            return {"pid": pid, "kind": "mod"}

        return self._start_task("content", work)

    def create_from_template(self, tid: str) -> dict:
        tpl = presets.TEMPLATES.get(tid)
        if not tpl:
            return {"ok": False, "error": tr("Шаблон не найден.")}

        def work():
            self._report(status=tr("Подбираем версию Minecraft…"), progress=0, maximum=0)
            releases = [v["id"] for v in self._game.versions(False)]
            mc = presets.pick_mc_version(tpl["mods"][0], "fabric", releases)
            profile = self._profiles.save({"name": tr(tpl["name"]), "mc_version": mc, "loader": "fabric",
                                           "icon": tpl["icon"], "ram_mb": tpl["ram_mb"], "source": f"template:{tid}"})
            pid = profile["id"]
            try:
                inst = instance_dir(pid)
                slugs = [("mod", s) for s in tpl["mods"]] + list(tpl["extra"])
                plan, missing = presets.install_list(
                    slugs, mc, "fabric", set(),
                    on_each=lambda i, n, slug: self._report(status=tr("Подбираем моды: {n} из {total}", n=i + 1, total=n), progress=i, maximum=n))
                content.install_plan(inst, plan, self._cancel, self._report)
            except BaseException:
                self._profiles.delete(pid, True)
                raise
            self._emit("profiles", self._profiles.payload())
            self._report(status=tr("Сборка «{name}» готова", name=profile["name"]), progress=1, maximum=1)
            self._toast(tr("Сборка «{name}» готова: Minecraft {mc}, модов: {n}. Нажмите «Играть».", name=profile["name"], mc=mc, n=len(plan)), "success")
            return {"pid": pid}

        return self._start_task("modpack", work)

    # ── друзья ──────────────────────────────────────────────────────────────
    def friends_state(self) -> dict:
        return self._friends_payload()

    def friends_create(self) -> dict:
        code = new_code()
        self.save_settings({"friends_group": code})
        self._restart_friends()
        return {"ok": True, **self._friends_payload()}

    def friends_join(self, code: str) -> dict:
        code = (code or "").strip()
        if not valid_code(code):
            return {"ok": False, "error": tr("Неверный код группы. Он выглядит так: nl-… (скопируйте у друга целиком).")}
        self.save_settings({"friends_group": code})
        self._restart_friends()
        return {"ok": True, **self._friends_payload()}

    def friends_leave(self) -> dict:
        self._friends.stop(publish_offline=True)
        self.save_settings({"friends_group": ""})
        return {"ok": True, **self._friends_payload()}

    # ── содержимое сборки ───────────────────────────────────────────────────
    def _mc_loader(self, pid: str) -> tuple[str, str]:
        p = self._profiles.get(pid)
        mc = p.get("resolved_mc") or p["mc_version"]
        if mc == LATEST:
            try:
                mc = self._game.latest_release()
            except Exception:
                mc = ""
        return mc, p["loader"]

    def list_content(self, pid: str, kind: str) -> dict:
        try:
            return {"ok": True, "items": content.list_content(instance_dir(pid), kind)}
        except Exception as e:
            return {"ok": False, "error": str(e), "items": []}

    def toggle_content(self, pid: str, kind: str, file: str) -> dict:
        try:
            return {"ok": True, "file": content.toggle(instance_dir(pid), kind, file)}
        except Exception as e:
            return {"ok": False, "error": str(e)}

    def delete_content(self, pid: str, kind: str, file: str) -> dict:
        try:
            content.delete(instance_dir(pid), kind, file)
            return {"ok": True}
        except Exception as e:
            return {"ok": False, "error": str(e)}

    def add_content_files(self, pid: str, kind: str) -> dict:
        ext = {"mod": "*.jar", "resourcepack": "*.zip", "shader": "*.zip"}[kind]
        paths = self._dialog("open", (f"{tr('Файлы')} ({ext})",), multiple=True)
        if not paths:
            return {"ok": True, "added": 0}
        return {"ok": True, "added": content.add_local_files(instance_dir(pid), kind, paths)}

    def content_projects(self, pid: str) -> list[str]:
        try:
            return sorted(content.installed_projects(instance_dir(pid)))
        except Exception:
            return []

    def check_content_updates(self, pid: str, kind: str) -> dict:
        try:
            mc, loader = self._mc_loader(pid)
            return {"ok": True, "updates": content.check_updates(instance_dir(pid), kind, mc, loader)}
        except Exception as e:
            return {"ok": False, "error": str(e), "updates": []}

    def apply_content_updates(self, pid: str, kind: str, updates: list) -> dict:
        def work():
            inst = instance_dir(pid)
            for i, u in enumerate(updates):
                self._report(status=tr("Обновление {n} из {total}: {name}", n=i + 1, total=len(updates), name=u["title"]),
                             progress=i, maximum=len(updates))
                content.apply_update(inst, kind, u, self._cancel, lambda **kw: None)
            self._report(status=tr("Обновлено: {n}", n=len(updates)), progress=1, maximum=1)
            self._toast(tr("Обновлено: {n}", n=len(updates)), "success")
            return {"pid": pid, "kind": kind}

        return self._start_task("content", work)

    # ── Modrinth ────────────────────────────────────────────────────────────
    def modrinth_search(self, params: dict) -> dict:
        try:
            p = params or {}
            if p.get("kind") == "map":
                mc = None
                if p.get("pid") and p.get("filter", True):
                    mc, _ = self._mc_loader(p["pid"])
                sort = {"relevance": "popularity", "follows": "popularity", "newest": "updated"}.get(p.get("sort"), p.get("sort", "popularity"))
                return {"ok": True, **curseforge.search(p.get("query", ""), sort, p.get("category") or None, mc or None,
                                                         p.get("offset", 0), p.get("limit", 20))}
            mc, loader = (None, None)
            if p.get("pid") and p.get("filter", True) and p.get("kind") != "modpack":
                mc, loader = self._mc_loader(p["pid"])
            return {"ok": True, **modrinth.search(p.get("query", ""), p.get("kind", "mod"), mc or None, loader,
                                                   p.get("sort", "relevance"), p.get("offset", 0), p.get("limit", 24))}
        except Exception as e:
            return {"ok": False, "error": str(e), "hits": [], "total": 0}

    def modrinth_project(self, project_id: str, pid: str | None = None, kind: str = "") -> dict:
        try:
            if kind == "map":
                return {"ok": True, **curseforge.project(project_id)}
            p = modrinth.project(project_id)
            kind = p.get("project_type", "mod")
            mc, loader = self._mc_loader(pid) if pid and kind != "modpack" else (None, None)
            vs = modrinth.versions(project_id, mc,
                                   modrinth.loaders_for(kind, loader) if loader and kind in ("mod", "resourcepack") else None)
            installed = content.installed_projects(instance_dir(pid)) if pid else set()
            return {"ok": True, "project": {
                "id": p["id"], "title": p.get("title"), "description": p.get("description"),
                "body": (p.get("body") or "")[:20000], "icon": p.get("icon_url") or "",
                "downloads": p.get("downloads", 0), "follows": p.get("followers", 0),
                "categories": p.get("categories", []), "kind": kind,
                "gallery": [g.get("url") for g in (p.get("gallery") or [])][:8],
                "links": {k: p.get(k) for k in ("source_url", "wiki_url", "issues_url", "discord_url") if p.get(k)},
                "slug": p.get("slug"), "installed": p["id"] in installed,
            }, "versions": [{
                "id": v["id"], "name": v.get("name"), "number": v.get("version_number"),
                "type": v.get("version_type"), "loaders": v.get("loaders", []),
                "games": v.get("game_versions", [])[-4:], "date": v.get("date_published", ""),
                "downloads": v.get("downloads", 0),
            } for v in vs[:60]]}
        except Exception as e:
            return {"ok": False, "error": str(e)}

    def modrinth_install(self, pid: str, project_id: str, kind: str, version_id: str | None = None) -> dict:
        if kind == "map":
            return self.install_map(pid, project_id, version_id)
        if kind == "modpack":
            return self.modrinth_install_modpack(project_id, version_id)
        profile = self._profiles.get(pid)
        if kind == "mod" and profile["loader"] == "vanilla":
            return {"ok": False, "error": tr("Для модов нужна сборка с загрузчиком (Fabric, Forge, Quilt или NeoForge).")}

        def work():
            mc, loader = self._mc_loader(pid)
            inst = instance_dir(pid)
            self._report(status=tr("Поиск подходящей версии и зависимостей…"), progress=0, maximum=0)
            plan, warnings = modrinth.resolve_install(project_id, kind, mc, loader,
                                                      content.installed_projects(inst), version_id)
            for it in plan:
                if it.get("kind") not in content.FOLDERS:
                    it["kind"] = kind if it["project_id"] == project_id else "mod"
            names = content.install_plan(inst, plan, self._cancel, self._report)
            msg = tr("Установлено: {title}", title=plan[0]["title"])
            if len(plan) > 1:
                msg += " " + tr("(+ зависимости: {n})", n=len(plan) - 1)
            self._report(status=msg, progress=1, maximum=1)
            self._toast(msg, "success")
            if warnings:
                self._toast(tr("Не нашлись зависимости: {list}", list=", ".join(warnings)), "error")
            return {"pid": pid, "kind": kind, "files": names, "project_id": project_id}

        return self._start_task("content", work)

    def modrinth_install_modpack(self, project_id: str, version_id: str | None = None) -> dict:
        def work():
            self._report(status=tr("Получение модпака…"), progress=0, maximum=0)
            proj = modrinth.project(project_id)
            if version_id:
                v = modrinth.version(version_id)
            else:
                vs = modrinth.versions(project_id)
                if not vs:
                    raise modrinth.ModrinthError(tr("У этой версии нет файлов для скачивания."))
                v = next((x for x in vs if x.get("version_type") == "release"), vs[0])
            f = modrinth.primary_file(v)
            tmp = DATA_DIR / "cache" / f"pack-{v['id']}.mrpack"
            from .net import download
            download(f["url"], tmp, sha1=f.get("hashes", {}).get("sha1"), cancel=self._cancel)
            pid = self._install_pack_file(tmp, name=proj.get("title"), source=f"modrinth:{project_id}")
            tmp.unlink(missing_ok=True)
            return {"pid": pid}

        return self._start_task("modpack", work)

    def _install_pack_file(self, path: Path, name: str | None = None, source: str = "") -> str:
        info = mrpack.read_index(path)
        if info["loader"] not in self._game.available_loaders():
            raise LauncherError(tr("{loader} не поддерживается этой версией библиотеки.", loader=LOADER_NAMES.get(info["loader"], info["loader"])))
        icon = {"fabric": "emerald", "forge": "redstone", "quilt": "lapis", "neoforge": "copper"}.get(info["loader"], "grass")
        profile = self._profiles.save({
            "name": (name or info["name"])[:40], "mc_version": info["mc"], "loader": info["loader"],
            "loader_version": info["loader_version"], "icon": icon, "source": source,
        })
        try:
            mrpack.install(path, instance_dir(profile["id"]), self._report, self._cancel)
        except BaseException:
            self._profiles.delete(profile["id"], True)
            raise
        self._emit("profiles", self._profiles.payload())
        self._report(status=tr("Модпак установлен: {name}", name=profile["name"]), progress=1, maximum=1)
        self._toast(tr("Модпак установлен: {name}. Нажмите «Играть» — игра и загрузчик докачаются.", name=profile["name"]), "success")
        return profile["id"]

    # ── карты ───────────────────────────────────────────────────────────────
    def map_categories(self) -> dict:
        try:
            return {"ok": True, "categories": curseforge.categories()}
        except Exception as e:
            return {"ok": False, "error": str(e), "categories": []}

    def install_map(self, pid: str, mod_id: str, file_id: str | None = None) -> dict:
        def work():
            zip_path, title, _site = curseforge.download_map(mod_id, file_id, self._cancel, self._report)
            self._report(status=tr("Распаковка карты…"), progress=0, maximum=0)
            name = curseforge.install_world_zip(zip_path, instance_dir(pid) / "saves", title, self._cancel)
            zip_path.unlink(missing_ok=True)
            self._report(status=tr("Карта установлена: {name}", name=name), progress=1, maximum=1)
            self._toast(tr("Карта «{name}» установлена в сборку. Откройте вкладку «Миры».", name=name), "success")
            return {"pid": pid, "world": name}

        return self._start_task("worlds", work)

    def import_world_zip(self, pid: str) -> dict:
        path = self._dialog("open", (f"{tr('Карты')} (*.zip)",))
        if not path:
            return {"ok": True, "cancelled": True}

        def work():
            self._report(status=tr("Распаковка карты…"), progress=0, maximum=0)
            name = curseforge.install_world_zip(Path(path), instance_dir(pid) / "saves", Path(path).stem, self._cancel)
            self._report(status=tr("Карта установлена: {name}", name=name), progress=1, maximum=1)
            self._toast(tr("Карта установлена: {name}", name=name), "success")
            return {"pid": pid, "world": name}

        return self._start_task("worlds", work)

    # ── каталог серверов ────────────────────────────────────────────────────
    def server_catalog(self) -> dict:
        try:
            return {"ok": True, **servercat.catalog()}
        except Exception as e:
            return {"ok": False, "error": str(e), "servers": []}

    # ── настройки игры (options.txt) ────────────────────────────────────────
    def get_game_options(self, pid: str) -> dict:
        try:
            return {"ok": True, "options": gameopts.read(instance_dir(pid))}
        except Exception as e:
            return {"ok": False, "error": str(e)}

    def save_game_options(self, pid: str, data: dict) -> dict:
        if self._game.running_profile == pid:
            return {"ok": False, "error": tr("Закройте игру — она перезапишет настройки при выходе.")}
        try:
            gameopts.write(instance_dir(pid), data)
            return {"ok": True}
        except Exception as e:
            return {"ok": False, "error": str(e)}

    # ── перенос из официального лаунчера ────────────────────────────────────
    def migrate_scan(self) -> dict:
        return migrate.scan()

    def migrate_run(self, pid: str, parts: list) -> dict:
        def work():
            res = migrate.run(instance_dir(pid), list(parts or []), self._report, self._cancel)
            total = sum(res.values())
            self._report(status=tr("Перенесено: {n}", n=total), progress=1, maximum=1)
            self._toast(tr("Перенесено из Minecraft Launcher: {n}", n=total), "success")
            return {"pid": pid}

        return self._start_task("worlds", work)

    # ── импорт / экспорт ────────────────────────────────────────────────────
    def import_pack(self) -> dict:
        path = self._dialog("open", (f"{tr('Сборки')} (*.mrpack;*.zip)",))
        if not path:
            return {"ok": True, "cancelled": True}
        src = Path(path)

        def work():
            if src.suffix.lower() == ".mrpack":
                return {"pid": self._install_pack_file(src)}
            prof = content.read_zip_profile(src)
            if prof is None:
                # обычный zip — может быть mrpack с другим расширением
                return {"pid": self._install_pack_file(src)}
            self._report(status=tr("Импорт сборки…"), progress=0, maximum=0)
            new = self._profiles.save({**prof, "id": None})
            try:
                content.import_zip(src, instance_dir(new["id"]), self._cancel)
            except BaseException:
                self._profiles.delete(new["id"], True)
                raise
            self._emit("profiles", self._profiles.payload())
            self._report(status=tr("Готово"), progress=1, maximum=1)
            self._toast(tr("Сборка импортирована: {name}", name=new["name"]), "success")
            return {"pid": new["id"]}

        return self._start_task("import", work)

    def export_profile(self, pid: str, fmt: str, include_saves: bool = False) -> dict:
        profile = dict(self._profiles.get(pid))
        ext = "mrpack" if fmt == "mrpack" else "zip"
        safe = "".join(c for c in profile["name"] if c.isalnum() or c in " ._-").strip() or "pack"
        out = self._dialog("save", (f"{tr('Сборка')} (*.{ext})",), save_name=f"{safe}.{ext}")
        if not out:
            return {"ok": True, "cancelled": True}
        out = Path(out)
        if out.suffix.lower() != f".{ext}":
            out = out.with_suffix(f".{ext}")

        def work():
            inst = instance_dir(pid)
            if fmt == "mrpack":
                mc, _ = self._mc_loader(pid)
                mrpack.export(inst, profile, mc, out, "1.0.0", self._report, self._cancel)
            else:
                content.export_zip(inst, profile, out, include_saves, self._report, self._cancel)
            self._report(status=tr("Сохранено: {path}", path=out.name), progress=1, maximum=1)
            self._toast(tr("Сохранено: {path}", path=out.name), "success")
            return {"path": str(out)}

        return self._start_task("export", work)

    # ── миры ────────────────────────────────────────────────────────────────
    def list_worlds(self, pid: str) -> dict:
        try:
            return {"ok": True, "worlds": worlds.list_worlds(instance_dir(pid)), "backups": worlds.list_backups(pid)}
        except Exception as e:
            return {"ok": False, "error": str(e), "worlds": [], "backups": []}

    def backup_world(self, pid: str, folder: str) -> dict:
        def work():
            out = worlds.backup_world(instance_dir(pid), pid, folder, self._report, self._cancel)
            self._report(status=tr("Резервная копия создана"), progress=1, maximum=1)
            self._toast(tr("Резервная копия создана: {name}", name=out.name), "success")
            return {"pid": pid}

        return self._start_task("worlds", work)

    def delete_world(self, pid: str, folder: str, backup_first: bool = True) -> dict:
        def work():
            inst = instance_dir(pid)
            if backup_first:
                worlds.backup_world(inst, pid, folder, self._report, self._cancel)
            worlds.delete_world(inst, folder)
            self._report(status=tr("Мир удалён"), progress=1, maximum=1)
            self._toast(tr("Мир удалён") + (" " + tr("(копия сохранена)") if backup_first else ""), "success")
            return {"pid": pid}

        return self._start_task("worlds", work)

    def restore_backup(self, pid: str, file: str) -> dict:
        try:
            name = worlds.restore_backup(instance_dir(pid), pid, file)
            return {"ok": True, "folder": name}
        except Exception as e:
            return {"ok": False, "error": str(e)}

    def delete_backup(self, pid: str, file: str) -> dict:
        p = (BACKUPS_DIR / pid / file).resolve()
        if p.parent == (BACKUPS_DIR / pid).resolve() and p.is_file():
            p.unlink()
            return {"ok": True}
        return {"ok": False, "error": tr("Резервная копия не найдена.")}

    # ── серверы ─────────────────────────────────────────────────────────────
    def list_servers(self, pid: str) -> dict:
        try:
            return {"ok": True, "servers": worlds.list_servers(instance_dir(pid))}
        except Exception as e:
            return {"ok": False, "error": str(e), "servers": []}

    def save_server(self, pid: str, index: int, name: str, address: str) -> dict:
        address = (address or "").strip()
        if not address:
            return {"ok": False, "error": tr("Укажите адрес сервера.")}
        inst = instance_dir(pid)
        servers = worlds.list_servers(inst)
        entry = {"name": (name or address).strip()[:60], "ip": address}
        if 0 <= int(index) < len(servers):
            servers[int(index)] = {**servers[int(index)], **entry}
        else:
            servers.append(entry)
        worlds.save_servers(inst, servers)
        return {"ok": True, "servers": servers}

    def remove_server(self, pid: str, index: int) -> dict:
        inst = instance_dir(pid)
        servers = worlds.list_servers(inst)
        if 0 <= int(index) < len(servers):
            servers.pop(int(index))
            worlds.save_servers(inst, servers)
        return {"ok": True, "servers": servers}

    def move_server(self, pid: str, index: int, delta: int) -> dict:
        inst = instance_dir(pid)
        servers = worlds.list_servers(inst)
        i, j = int(index), int(index) + int(delta)
        if 0 <= i < len(servers) and 0 <= j < len(servers):
            servers[i], servers[j] = servers[j], servers[i]
            worlds.save_servers(inst, servers)
        return {"ok": True, "servers": servers}

    def ping_server(self, address: str) -> dict:
        return worlds.ping(address)

    # ── скриншоты ───────────────────────────────────────────────────────────
    def list_screenshots(self, pid: str) -> dict:
        return {"ok": True, "items": worlds.list_screenshots(instance_dir(pid))}

    def get_screenshot(self, pid: str, file: str) -> str:
        try:
            return worlds.screenshot_data(instance_dir(pid), file)
        except Exception:
            return ""

    def open_screenshot(self, pid: str, file: str) -> dict:
        try:
            _open_path(worlds.screenshot_path(instance_dir(pid), file))
            return {"ok": True}
        except Exception as e:
            return {"ok": False, "error": str(e)}

    def delete_screenshot(self, pid: str, file: str) -> dict:
        try:
            worlds.screenshot_path(instance_dir(pid), file).unlink()
            return {"ok": True}
        except Exception as e:
            return {"ok": False, "error": str(e)}

    # ── скины ───────────────────────────────────────────────────────────────
    def _skin_call(self, fn, *args) -> dict:
        try:
            return {"ok": True, "profile": fn(self._accounts.token(), *args)}
        except (AuthError, skins.SkinError) as e:
            return {"ok": False, "error": str(e)}
        except Exception as e:
            log.exception("skin call failed")
            return {"ok": False, "error": str(e)}

    def skin_profile(self) -> dict:
        res = self._skin_call(skins.get_profile)
        res["library"] = self._skins.list()
        return res

    def skin_upload_file(self, variant: str, save_to_library: bool = True) -> dict:
        path = self._dialog("open", (f"{tr('Скины')} (*.png)",))
        if not path:
            return {"ok": True, "cancelled": True}
        try:
            skins.validate_png(Path(path))
        except skins.SkinError as e:
            return {"ok": False, "error": str(e)}
        if save_to_library:
            self._skins.add(Path(path), Path(path).stem, variant)
        res = self._skin_call(skins.upload, Path(path), variant)
        res["library"] = self._skins.list()
        return res

    def skin_library_add(self, variant: str) -> dict:
        path = self._dialog("open", (f"{tr('Скины')} (*.png)",))
        if not path:
            return {"ok": True, "cancelled": True, "library": self._skins.list()}
        try:
            self._skins.add(Path(path), Path(path).stem, variant)
            return {"ok": True, "library": self._skins.list()}
        except skins.SkinError as e:
            return {"ok": False, "error": str(e), "library": self._skins.list()}

    def skin_library_apply(self, sid: str) -> dict:
        try:
            entry = self._skins.get(sid)
            return self._skin_call(skins.upload, self._skins.path(sid), entry["variant"])
        except skins.SkinError as e:
            return {"ok": False, "error": str(e)}

    def skin_library_remove(self, sid: str) -> dict:
        try:
            self._skins.remove(sid)
        except skins.SkinError:
            pass
        return {"ok": True, "library": self._skins.list()}

    def skin_reset(self) -> dict:
        return self._skin_call(skins.reset)

    def skin_set_cape(self, cape_id: str | None) -> dict:
        return self._skin_call(skins.set_cape, cape_id or None)

    # ── новости ─────────────────────────────────────────────────────────────
    def get_news(self, include_snapshots: bool = False) -> dict:
        try:
            return {"ok": True, "items": news.patch_notes(bool(include_snapshots))}
        except Exception as e:
            return {"ok": False, "error": str(e), "items": []}

    def get_news_body(self, entry_id: str) -> dict:
        try:
            return {"ok": True, "html": news.body(entry_id)}
        except Exception as e:
            return {"ok": False, "error": str(e)}

    # ── хранилище ───────────────────────────────────────────────────────────
    def get_storage(self) -> dict:
        return self._game.storage(self._profiles.store.data["profiles"])

    def delete_version(self, version_id: str) -> dict:
        try:
            self._game.delete_version(version_id)
            for p in self._profiles.store.data["profiles"]:
                if p.get("installed_id") == version_id:
                    self._profiles.update(p["id"], installed_id="")
            return {"ok": True, **self.get_storage()}
        except Exception as e:
            return {"ok": False, "error": str(e)}

    # ── обновления лаунчера ─────────────────────────────────────────────────
    def _bg_update_check(self) -> None:
        time.sleep(3)
        try:
            self._update_info = updater.check()
        except Exception:
            return
        if self._update_info:
            self._emit("update", self._update_info)

    def check_update(self) -> dict:
        if not github_repo():
            return {"ok": False, "error": tr("Репозиторий обновлений не настроен (см. README).")}
        try:
            self._update_info = updater.check()
            return {"ok": True, "update": self._update_info}
        except Exception as e:
            return {"ok": False, "error": str(e)}

    def install_update(self) -> dict:
        info = self._update_info
        if not info:
            return {"ok": False, "error": tr("Обновлений нет.")}
        if not info.get("can_install"):
            self.open_url(info.get("page", ""))
            return {"ok": True, "opened": True}

        def work():
            updater.install(info, self._report, self._cancel)
            self._report(status=tr("Перезапуск…"), progress=1, maximum=1)
            time.sleep(0.5)
            if self._window:
                self._window.destroy()
            return {}

        return self._start_task("update", work)

    # ── окно ────────────────────────────────────────────────────────────────
    def minimize(self) -> None:
        if self._window:
            self._window.minimize()

    def close(self) -> None:
        try:
            self._friends.stop(publish_offline=True)
            self._discord.close()
        except Exception:
            pass
        if self._window:
            self._window.destroy()

    def window_state(self) -> dict:
        return {"maximized": self._maximized, "fullscreen": self._fullscreen}

    def toggle_maximize(self) -> dict:
        w = self._window
        if not w:
            return self.window_state()
        if self._fullscreen:
            w.toggle_fullscreen()
            self._fullscreen = False
        hwnd = self._hwnd or (winutil.find_hwnd(APP_NAME) if winutil.AVAILABLE else None)
        try:
            if hwnd:
                self._hwnd = hwnd
                if self._maximized:
                    if self._normal_rect:
                        winutil.set_rect(hwnd, self._normal_rect)
                else:
                    self._normal_rect = winutil.get_rect(hwnd)
                    winutil.set_rect(hwnd, winutil.work_area(hwnd))
            elif self._maximized:
                w.restore()
            else:
                w.maximize()
            self._maximized = not self._maximized
        except Exception:
            log.exception("toggle_maximize failed")
        return self.window_state()

    def toggle_fullscreen(self) -> dict:
        if self._window:
            try:
                self._window.toggle_fullscreen()
                self._fullscreen = not self._fullscreen
            except Exception:
                log.exception("toggle_fullscreen failed")
        return self.window_state()

    def open_url(self, url: str) -> None:
        if isinstance(url, str) and url.startswith("https://"):
            import webbrowser
            webbrowser.open(url)


def _open_path(path: Path) -> None:
    if IS_WINDOWS:
        os.startfile(str(path))  # type: ignore[attr-defined]
    elif IS_MAC:
        subprocess.Popen(["open", str(path)])
    else:
        subprocess.Popen(["xdg-open", str(path)])
