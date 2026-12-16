"""Статус в Discord (Rich Presence) через локальный IPC — без сторонних библиотек.

Работает, только если Discord запущен на компьютере и в config.py указан DISCORD_APP_ID.
Если Discord закрыт — лаунчер тихо пробует переподключиться позже.
"""
from __future__ import annotations

import json
import os
import socket
import struct
import sys
import threading
import time
import uuid

OP_HANDSHAKE, OP_FRAME, OP_CLOSE = 0, 1, 2


class DiscordRPC:
    def __init__(self, app_id: str):
        self.app_id = (app_id or "").strip()
        self._conn = None
        self._lock = threading.Lock()
        self._activity: dict | None = None
        self._enabled = False
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

    @property
    def available(self) -> bool:
        return bool(self.app_id)

    # ── управление ──────────────────────────────────────────────────────────
    def set_enabled(self, on: bool) -> None:
        if not self.available:
            return
        self._enabled = bool(on)
        if self._enabled and (self._thread is None or not self._thread.is_alive()):
            self._stop.clear()
            self._thread = threading.Thread(target=self._loop, daemon=True)
            self._thread.start()
        if not self._enabled:
            self.clear()

    def update(self, details: str, state: str = "", start: float | None = None,
               large_text: str = "Necher Launcher", buttons: list[dict] | None = None) -> None:
        act = {"details": details[:128], "assets": {"large_image": "logo", "large_text": large_text[:128]}}
        if state:
            act["state"] = state[:128]
        if start:
            act["timestamps"] = {"start": int(start)}
        if buttons:
            act["buttons"] = buttons[:2]
        self._activity = act
        self._send_activity()

    def clear(self) -> None:
        self._activity = None
        self._send_activity()

    def close(self) -> None:
        self._stop.set()
        with self._lock:
            self._disconnect()

    # ── фоновый цикл: держим соединение ─────────────────────────────────────
    def _loop(self) -> None:
        while not self._stop.is_set():
            if self._enabled and self._conn is None:
                with self._lock:
                    self._connect()
                if self._conn is not None:
                    self._send_activity()
            time.sleep(15)

    def _connect(self) -> None:
        for i in range(10):
            try:
                if sys.platform.startswith("win"):
                    conn = open(rf"\\?\pipe\discord-ipc-{i}", "r+b", buffering=0)
                else:
                    base = os.environ.get("XDG_RUNTIME_DIR") or os.environ.get("TMPDIR") or "/tmp"
                    path = None
                    for sub in ("", "app/com.discordapp.Discord/", "snap.discord/"):
                        cand = os.path.join(base, sub, f"discord-ipc-{i}")
                        if os.path.exists(cand):
                            path = cand
                            break
                    if not path:
                        continue
                    s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
                    s.settimeout(3)
                    s.connect(path)
                    conn = _SockFile(s)
                self._conn = conn
                self._write(OP_HANDSHAKE, {"v": 1, "client_id": self.app_id})
                self._read()
                return
            except (OSError, ValueError, struct.error):
                self._disconnect()
        self._conn = None

    def _disconnect(self) -> None:
        try:
            if self._conn is not None:
                self._conn.close()
        except OSError:
            pass
        self._conn = None

    def _write(self, op: int, payload: dict) -> None:
        data = json.dumps(payload).encode("utf-8")
        self._conn.write(struct.pack("<II", op, len(data)) + data)

    def _read(self) -> dict:
        header = self._conn.read(8)
        if len(header) < 8:
            raise OSError("discord closed")
        op, length = struct.unpack("<II", header)
        body = self._conn.read(length)
        if op == OP_CLOSE:
            raise OSError("discord closed")
        return json.loads(body.decode("utf-8") or "{}")

    def _send_activity(self) -> None:
        if not (self._enabled and self.available):
            return
        with self._lock:
            if self._conn is None:
                return
            try:
                self._write(OP_FRAME, {"cmd": "SET_ACTIVITY", "nonce": uuid.uuid4().hex,
                                       "args": {"pid": os.getpid(), "activity": self._activity}})
                self._read()
            except (OSError, ValueError, struct.error):
                self._disconnect()


class _SockFile:
    def __init__(self, s: socket.socket):
        self.s = s

    def write(self, b: bytes) -> None:
        self.s.sendall(b)

    def read(self, n: int) -> bytes:
        buf = b""
        while len(buf) < n:
            chunk = self.s.recv(n - len(buf))
            if not chunk:
                break
            buf += chunk
        return buf

    def close(self) -> None:
        self.s.close()
