"""Минимальное чтение/запись NBT — для level.dat и servers.dat."""
from __future__ import annotations

import gzip
import io
import struct

END, BYTE, SHORT, INT, LONG, FLOAT, DOUBLE, BYTE_ARRAY, STRING, LIST, COMPOUND, INT_ARRAY, LONG_ARRAY = range(13)


def _str(f) -> str:
    (n,) = struct.unpack(">H", f.read(2))
    return f.read(n).decode("utf-8", "replace")


def _payload(f, t):
    if t == BYTE:
        return struct.unpack(">b", f.read(1))[0]
    if t == SHORT:
        return struct.unpack(">h", f.read(2))[0]
    if t == INT:
        return struct.unpack(">i", f.read(4))[0]
    if t == LONG:
        return struct.unpack(">q", f.read(8))[0]
    if t == FLOAT:
        return struct.unpack(">f", f.read(4))[0]
    if t == DOUBLE:
        return struct.unpack(">d", f.read(8))[0]
    if t == BYTE_ARRAY:
        (n,) = struct.unpack(">i", f.read(4))
        return f.read(n)
    if t == STRING:
        return _str(f)
    if t == LIST:
        (et,) = struct.unpack(">b", f.read(1))
        (n,) = struct.unpack(">i", f.read(4))
        return [_payload(f, et) for _ in range(max(0, n))]
    if t == COMPOUND:
        out = {}
        while True:
            (tt,) = struct.unpack(">b", f.read(1))
            if tt == END:
                return out
            name = _str(f)
            out[name] = _payload(f, tt)
    if t == INT_ARRAY:
        (n,) = struct.unpack(">i", f.read(4))
        return list(struct.unpack(f">{n}i", f.read(4 * n)))
    if t == LONG_ARRAY:
        (n,) = struct.unpack(">i", f.read(4))
        return list(struct.unpack(f">{n}q", f.read(8 * n)))
    raise ValueError(f"bad NBT tag {t}")


def loads(data: bytes) -> dict:
    if data[:2] == b"\x1f\x8b":
        data = gzip.decompress(data)
    f = io.BytesIO(data)
    (t,) = struct.unpack(">b", f.read(1))
    if t != COMPOUND:
        raise ValueError("root is not a compound")
    _str(f)
    return _payload(f, COMPOUND)


def load(path) -> dict:
    with open(path, "rb") as fh:
        return loads(fh.read())


# ── запись (только то, что нужно для servers.dat) ─────────────────────────────
def _w_str(out: io.BytesIO, s: str) -> None:
    b = s.encode("utf-8")
    out.write(struct.pack(">H", len(b)))
    out.write(b)


def dump_servers(servers: list[dict]) -> bytes:
    out = io.BytesIO()
    out.write(struct.pack(">b", COMPOUND))
    _w_str(out, "")
    out.write(struct.pack(">b", LIST))
    _w_str(out, "servers")
    out.write(struct.pack(">b", COMPOUND))
    out.write(struct.pack(">i", len(servers)))
    for s in servers:
        for key in ("name", "ip", "icon"):
            if s.get(key):
                out.write(struct.pack(">b", STRING))
                _w_str(out, key)
                _w_str(out, str(s[key]))
        if "acceptTextures" in s:
            out.write(struct.pack(">b", BYTE))
            _w_str(out, "acceptTextures")
            out.write(struct.pack(">b", 1 if s["acceptTextures"] else 0))
        out.write(struct.pack(">b", END))
    out.write(struct.pack(">b", END))
    return out.getvalue()
