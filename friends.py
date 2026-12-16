"""Друзья онлайн без своего сервера.

Лаунчеры одной группы раз в минуту публикуют свой статус в общий «канал» на
бесплатном сервисе ntfy.sh и читают статусы остальных. Канал — это код группы:
видят статусы только те, кто знает код. Передаётся лишь ник, сборка и сервер
(если включено «показывать сервер»).
"""
from __future__ import annotations

import json
import re
import secrets
import threading
import time
from typing import Callable

import requests

from .net import USER_AGENT

NTFY = "https://ntfy.sh"
ONLINE_WINDOW = 150      # сек: кто не отписывался дольше — офлайн
HEARTBEAT = 60
POLL = 25


def new_code() -> str:
    return "nl-" + secrets.token_urlsafe(15).replace("-", "x").replace("_", "y")


def valid_code(code: str) -> bool:
    return bool(re.fullmatch(r"nl-[A-Za-z0-9]{12,40}", code or ""))


class Friends:
    def __init__(self, on_update: Callable[[list[dict]], None]):
        self.code = ""
        self.me_id = secrets.token_hex(6)
        self.status: dict = {"state": "launcher"}
        self.nick = ""
        self.friends: dict[str, dict] = {}
        self.on_update = on_update
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._dirty = threading.Event()
        self.last_error = ""

    def start(self, code: str, nick: str) -> None:
        self.stop(publish_offline=False)
        if not valid_code(code):
            return
        self.code, self.nick = code, nick
        self.friends = {}
        self._stop = threading.Event()  # своё событие на каждый поток
        stop = self._stop
        self._thread = threading.Thread(target=self._loop, args=(stop,), daemon=True)
        self._thread.start()

    def stop(self, publish_offline: bool = True) -> None:
        if self.code and publish_offline:
            self._publish({"state": "offline"})
        self._stop.set()
        self.code = ""
        self.friends = {}

    def set_status(self, **status) -> None:
        self.status = status
        self._dirty.set()

    def set_nick(self, nick: str) -> None:
        if nick and nick != self.nick:
            self.nick = nick
            self._dirty.set()

    def list(self) -> list[dict]:
        now = time.time()
        out = []
        for f in self.friends.values():
            online = f.get("state") != "offline" and now - f.get("t", 0) < ONLINE_WINDOW
            out.append({**f, "online": online})
        out.sort(key=lambda f: (not f["online"], f.get("state") != "playing", f.get("nick", "").lower()))
        return out

    # ── сеть ────────────────────────────────────────────────────────────────
    def _publish(self, status: dict) -> None:
        if not self.code:
            return
        body = {"id": self.me_id, "nick": self.nick or "Player", "t": int(time.time()), **status}
        try:
            requests.post(f"{NTFY}/{self.code}", data=json.dumps(body, ensure_ascii=False).encode("utf-8"),
                          headers={"User-Agent": USER_AGENT, "Cache": "yes"}, timeout=10)
            self.last_error = ""
        except requests.RequestException as e:
            self.last_error = str(e)

    def _poll(self) -> None:
        try:
            r = requests.get(f"{NTFY}/{self.code}/json", params={"poll": "1", "since": "10m"},
                             headers={"User-Agent": USER_AGENT}, timeout=15)
            r.raise_for_status()
        except requests.RequestException as e:
            self.last_error = str(e)
            return
        changed = False
        for line in r.text.splitlines():
            try:
                ev = json.loads(line)
                if ev.get("event") != "message":
                    continue
                msg = json.loads(ev.get("message", "{}"))
            except ValueError:
                continue
            fid = str(msg.get("id", ""))[:20]
            if not fid or fid == self.me_id:
                continue
            msg["t"] = int(ev.get("time") or msg.get("t") or 0)
            prev = self.friends.get(fid)
            if prev is None or msg["t"] >= prev.get("t", 0):
                clean = {k: str(msg.get(k, ""))[:80] for k in ("nick", "state", "instance", "mc", "loader", "server")}
                clean.update(id=fid, t=msg["t"])
                self.friends[fid] = clean
                changed = True
        if changed or self.friends:
            self.on_update(self.list())

    def _loop(self, stop: threading.Event) -> None:
        last_pub = 0.0
        last_poll = 0.0
        while not stop.is_set():
            now = time.time()
            if self._dirty.is_set() or now - last_pub >= HEARTBEAT:
                self._dirty.clear()
                self._publish(self.status)
                last_pub = now
            if now - last_poll >= POLL and not stop.is_set():
                self._poll()
                last_poll = now
            self._dirty.wait(timeout=2)
