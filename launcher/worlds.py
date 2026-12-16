"""Миры (saves), серверы (servers.dat + пинг) и скриншоты сборки."""
from __future__ import annotations

import base64
import json
import os
import random
import shutil
import socket
import struct
import threading
import time
import zipfile
from pathlib import Path

from . import nbt
from .config import BACKUPS_DIR
from .game import dir_size
from .i18n import tr
from .net import Cancelled

GAME_MODES = {0: "survival", 1: "creative", 2: "adventure", 3: "spectator"}


# ═════════════════════════════════════════════════════════════════════════════
#  Миры
# ═════════════════════════════════════════════════════════════════════════════
def _world_dir(inst: Path, folder: str) -> Path:
    saves = (inst / "saves").resolve()
    p = (saves / folder).resolve()
    if p.parent != saves or not p.is_dir():
        raise ValueError(tr("Мир не найден."))
    return p


def list_worlds(inst: Path) -> list[dict]:
    saves = inst / "saves"
    saves.mkdir(parents=True, exist_ok=True)
    out = []
    for d in saves.iterdir():
        if not d.is_dir() or not (d / "level.dat").is_file():
            continue
        info = {"folder": d.name, "name": d.name, "mode": "survival", "hardcore": False,
                "version": "", "last_played": int(d.stat().st_mtime * 1000), "icon": "", "size": dir_size(d),
                "cheats": False}
        try:
            data = nbt.load(d / "level.dat").get("Data", {})
            info["name"] = data.get("LevelName") or d.name
            info["mode"] = GAME_MODES.get(data.get("GameType", 0), "survival")
            info["hardcore"] = bool(data.get("hardcore", 0))
            info["cheats"] = bool(data.get("allowCommands", 0))
            info["last_played"] = int(data.get("LastPlayed") or info["last_played"])
            ver = data.get("Version") or {}
            info["version"] = ver.get("Name", "") if isinstance(ver, dict) else ""
        except Exception:
            pass
        icon = d / "icon.png"
        if icon.is_file() and icon.stat().st_size < 200_000:
            info["icon"] = "data:image/png;base64," + base64.b64encode(icon.read_bytes()).decode()
        out.append(info)
    out.sort(key=lambda w: w["last_played"], reverse=True)
    return out


def backup_world(inst: Path, pid: str, folder: str, report, cancel: threading.Event, auto: bool = False) -> Path:
    src = _world_dir(inst, folder)
    dest_dir = BACKUPS_DIR / pid
    dest_dir.mkdir(parents=True, exist_ok=True)
    stamp = time.strftime('%Y%m%d-%H%M%S')
    tag = "-auto" if auto else ""
    out = dest_dir / f"{folder}{tag}-{stamp}.zip"
    n = 2
    while out.exists():
        out = dest_dir / f"{folder}{tag}-{stamp}-{n}.zip"
        n += 1
    files = [Path(r) / n for r, _d, ns in os.walk(src) for n in ns if n != "session.lock"]
    tmp = out.with_suffix(".zip.part")
    with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as z:
        for i, f in enumerate(files):
            if cancel.is_set():
                tmp.unlink(missing_ok=True)
                raise Cancelled()
            if i % 25 == 0:
                report(status=tr("Резервная копия: {n} из {total}", n=i, total=len(files)), progress=i, maximum=len(files))
            try:
                z.write(f, f"{folder}/{f.relative_to(src).as_posix()}")
            except OSError:
                pass  # файл занят игрой — пропускаем
    os.replace(tmp, out)
    return out


def auto_backup(inst: Path, pid: str, since: float, keep: int) -> list[str]:
    """После игры: копии миров, изменённых за сессию; старые автокопии удаляются."""
    import glob
    saves = inst / "saves"
    done = []
    if not saves.is_dir():
        return done
    for d in saves.iterdir():
        lvl = d / "level.dat"
        if not lvl.is_file() or lvl.stat().st_mtime < since - 5:
            continue
        try:
            backup_world(inst, pid, d.name, lambda **kw: None, threading.Event(), auto=True)
            done.append(d.name)
        except Exception:
            continue
        olds = sorted(glob.glob(os.path.join(glob.escape(str(BACKUPS_DIR / pid)), glob.escape(d.name) + "-auto-*.zip")),
                      key=os.path.getmtime, reverse=True)
        for old in olds[max(1, int(keep)):]:
            try:
                os.remove(old)
            except OSError:
                pass
    return done


def delete_world(inst: Path, folder: str) -> None:
    shutil.rmtree(_world_dir(inst, folder))


def list_backups(pid: str) -> list[dict]:
    d = BACKUPS_DIR / pid
    if not d.is_dir():
        return []
    return [{"file": f.name, "size": f.stat().st_size, "time": int(f.stat().st_mtime)}
            for f in sorted(d.glob("*.zip"), key=lambda p: p.stat().st_mtime, reverse=True)]


def restore_backup(inst: Path, pid: str, file: str) -> str:
    src = (BACKUPS_DIR / pid / file).resolve()
    if src.parent != (BACKUPS_DIR / pid).resolve() or not src.is_file():
        raise ValueError(tr("Резервная копия не найдена."))
    saves = (inst / "saves").resolve()
    with zipfile.ZipFile(src) as z:
        top = {n.split("/", 1)[0] for n in z.namelist() if "/" in n}
        name = next(iter(top), "world")
        target = name
        i = 2
        while (saves / target).exists():
            target = f"{name} ({i})"
            i += 1
        for info in z.infolist():
            if info.is_dir() or "/" not in info.filename:
                continue
            rel = info.filename.split("/", 1)[1]
            out = (saves / target / rel).resolve()
            if not out.is_relative_to(saves):
                continue
            out.parent.mkdir(parents=True, exist_ok=True)
            with z.open(info) as s, open(out, "wb") as o:
                shutil.copyfileobj(s, o)
    return target


# ═════════════════════════════════════════════════════════════════════════════
#  Серверы
# ═════════════════════════════════════════════════════════════════════════════
def list_servers(inst: Path) -> list[dict]:
    f = inst / "servers.dat"
    if not f.is_file():
        return []
    try:
        data = nbt.load(f)
    except Exception:
        return []
    out = []
    for s in data.get("servers", []):
        if isinstance(s, dict) and s.get("ip"):
            out.append({"name": s.get("name") or s["ip"], "ip": s["ip"], "icon": s.get("icon", ""),
                        **({"acceptTextures": s["acceptTextures"]} if "acceptTextures" in s else {})})
    return out


def save_servers(inst: Path, servers: list[dict]) -> None:
    f = inst / "servers.dat"
    tmp = f.with_suffix(".dat.tmp")
    tmp.write_bytes(nbt.dump_servers(servers))
    os.replace(tmp, f)


def split_address(addr: str) -> tuple[str, int | None]:
    addr = addr.strip()
    if addr.startswith("["):  # IPv6 [::1]:25565
        host, _, rest = addr[1:].partition("]")
        return host, int(rest[1:]) if rest.startswith(":") and rest[1:].isdigit() else None
    if addr.count(":") == 1:
        host, port = addr.split(":")
        return host, int(port) if port.isdigit() else None
    return addr, None


def _resolve_srv(host: str) -> tuple[str, int] | None:
    """SRV-запись _minecraft._tcp.<host> через публичный DNS (без сторонних библиотек)."""
    qname = f"_minecraft._tcp.{host}"
    tid = random.randint(0, 65535)
    q = struct.pack(">HHHHHH", tid, 0x0100, 1, 0, 0, 0)
    for label in qname.split("."):
        q += bytes([len(label)]) + label.encode()
    q += b"\x00" + struct.pack(">HH", 33, 1)
    for dns in ("1.1.1.1", "8.8.8.8"):
        try:
            with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
                s.settimeout(1.5)
                s.sendto(q, (dns, 53))
                resp, _ = s.recvfrom(2048)
        except OSError:
            continue
        try:
            _id, _flags, qd, an, _ns, _ar = struct.unpack(">HHHHHH", resp[:12])
            pos = 12
            for _ in range(qd):
                pos = _skip_name(resp, pos) + 4
            for _ in range(an):
                pos = _skip_name(resp, pos)
                rtype, _cls, _ttl, rdlen = struct.unpack(">HHIH", resp[pos:pos + 10])
                pos += 10
                if rtype == 33:
                    _prio, _w, port = struct.unpack(">HHH", resp[pos:pos + 6])
                    target = _read_name(resp, pos + 6)
                    return target.rstrip("."), port
                pos += rdlen
        except (struct.error, IndexError):
            pass
        return None
    return None


def _skip_name(buf: bytes, pos: int) -> int:
    while True:
        n = buf[pos]
        if n == 0:
            return pos + 1
        if n & 0xC0 == 0xC0:
            return pos + 2
        pos += n + 1


def _read_name(buf: bytes, pos: int, depth: int = 0) -> str:
    labels = []
    while depth < 10:
        n = buf[pos]
        if n == 0:
            break
        if n & 0xC0 == 0xC0:
            ptr = struct.unpack(">H", buf[pos:pos + 2])[0] & 0x3FFF
            labels.append(_read_name(buf, ptr, depth + 1))
            break
        labels.append(buf[pos + 1:pos + 1 + n].decode(errors="replace"))
        pos += n + 1
    return ".".join(x for x in labels if x)


def _varint(n: int) -> bytes:
    n &= 0xFFFFFFFF
    out = b""
    while True:
        b = n & 0x7F
        n >>= 7
        out += bytes([b | (0x80 if n else 0)])
        if not n:
            return out


def _read_varint(sock: socket.socket) -> int:
    num = 0
    for i in range(5):
        b = sock.recv(1)
        if not b:
            raise ConnectionError("eof")
        num |= (b[0] & 0x7F) << (7 * i)
        if not b[0] & 0x80:
            return num
    raise ValueError("varint too long")


def _recv_exact(sock: socket.socket, n: int) -> bytes:
    buf = b""
    while len(buf) < n:
        chunk = sock.recv(n - len(buf))
        if not chunk:
            raise ConnectionError("eof")
        buf += chunk
    return buf


def ping(address: str, timeout: float = 4.0) -> dict:
    """Server List Ping: онлайн, MOTD, версия, иконка, задержка."""
    host, port = split_address(address)
    connect_host, connect_port = host, port or 25565
    if port is None:
        srv = _resolve_srv(host)
        if srv:
            connect_host, connect_port = srv
    try:
        t0 = time.time()
        with socket.create_connection((connect_host, connect_port), timeout=timeout) as s:
            s.settimeout(timeout)
            hs = _varint(0) + _varint(-1) + _varint(len(host.encode())) + host.encode() \
                + struct.pack(">H", connect_port) + _varint(1)
            s.sendall(_varint(len(hs)) + hs + b"\x01\x00")
            _read_varint(s)                 # длина пакета
            _read_varint(s)                 # id
            n = _read_varint(s)
            data = json.loads(_recv_exact(s, n).decode("utf-8", "replace"))
            latency = int((time.time() - t0) * 1000)
    except (OSError, ValueError, ConnectionError):
        return {"online": False}

    desc = data.get("description", "")
    return {
        "online": True,
        "motd": _flatten_chat(desc),
        "players": (data.get("players") or {}).get("online", 0),
        "max": (data.get("players") or {}).get("max", 0),
        "version": (data.get("version") or {}).get("name", ""),
        "icon": data.get("favicon", ""),
        "ping": latency,
    }


def _flatten_chat(c) -> str:
    if isinstance(c, str):
        import re
        return re.sub(r"§.", "", c)
    if isinstance(c, list):
        return "".join(_flatten_chat(x) for x in c)
    if isinstance(c, dict):
        return _flatten_chat(c.get("text", "")) + "".join(_flatten_chat(x) for x in c.get("extra", []))
    return ""


# ═════════════════════════════════════════════════════════════════════════════
#  Скриншоты
# ═════════════════════════════════════════════════════════════════════════════
def list_screenshots(inst: Path) -> list[dict]:
    d = inst / "screenshots"
    if not d.is_dir():
        return []
    files = sorted((p for p in d.iterdir() if p.suffix.lower() in (".png", ".jpg", ".jpeg")),
                   key=lambda p: p.stat().st_mtime, reverse=True)
    return [{"file": p.name, "time": int(p.stat().st_mtime), "size": p.stat().st_size} for p in files[:300]]


def screenshot_path(inst: Path, name: str) -> Path:
    d = (inst / "screenshots").resolve()
    p = (d / name).resolve()
    if p.parent != d or not p.is_file():
        raise ValueError(tr("Файл не найден."))
    return p


def screenshot_data(inst: Path, name: str) -> str:
    p = screenshot_path(inst, name)
    mime = "image/png" if p.suffix.lower() == ".png" else "image/jpeg"
    return f"data:{mime};base64," + base64.b64encode(p.read_bytes()).decode()
