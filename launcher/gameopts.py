"""Настройки игры (options.txt сборки): графика, звук, управление, язык.

Читаем и пишем только известные ключи, остальные строки файла сохраняются как есть.
Если options.txt ещё нет (игру не запускали), создаём его — Minecraft допишет остальное сам.
"""
from __future__ import annotations

import os
from pathlib import Path

# id: (ключ в options.txt, тип, по умолчанию)
FIELDS = {
    "fov": ("fov", "fov", 70),                       # градусы 30–110 (в файле: (deg-70)/40)
    "renderDistance": ("renderDistance", "int", 12),
    "simulationDistance": ("simulationDistance", "int", 12),
    "maxFps": ("maxFps", "int", 120),                # 260 = без ограничения
    "guiScale": ("guiScale", "int", 0),              # 0 = авто
    "graphicsMode": ("graphicsMode", "int", 1),      # 0 быстрая, 1 детальная, 2 сказочная
    "enableVsync": ("enableVsync", "bool", True),
    "fullscreen": ("fullscreen", "bool", False),
    "entityShadows": ("entityShadows", "bool", True),
    "particles": ("particles", "int", 0),            # 0 все, 1 меньше, 2 минимум
    "brightness": ("gamma", "pct", 50),              # 0–100 %
    "mouseSensitivity": ("mouseSensitivity", "sens", 100),  # 0–200 %
    "autoJump": ("autoJump", "bool", False),
    "volumeMaster": ("soundCategory_master", "pct", 100),
    "volumeMusic": ("soundCategory_music", "pct", 100),
    "lang": ("lang", "str", "en_us"),
}

LANG_CODES = {
    "ru": "ru_ru", "en": "en_us", "de": "de_de", "fr": "fr_fr", "es": "es_es", "uk": "uk_ua", "kk": "kk_kz",
    "be": "be_by", "zh": "zh_cn", "ja": "ja_jp", "ko": "ko_kr", "pt": "pt_br", "pl": "pl_pl", "tr": "tr_tr",
    "it": "it_it", "vi": "vi_vn", "id": "id_id",
}


def _parse(path: Path) -> tuple[list[str], dict[str, str]]:
    lines, values = [], {}
    if path.is_file():
        lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
        for ln in lines:
            if ":" in ln:
                k, v = ln.split(":", 1)
                values[k] = v
    return lines, values


def read(inst: Path) -> dict:
    _lines, values = _parse(inst / "options.txt")
    out = {"exists": (inst / "options.txt").is_file()}
    for fid, (key, typ, default) in FIELDS.items():
        raw = values.get(key)
        try:
            if raw is None:
                val = default
            elif typ == "fov":
                val = round(70 + float(raw) * 40)
            elif typ == "int":
                val = int(float(raw))
            elif typ == "bool":
                val = raw.strip() == "true"
            elif typ == "pct":
                val = round(float(raw) * 100)
            elif typ == "sens":
                val = round(float(raw) * 200)
            else:
                val = raw.strip().strip('"')
        except ValueError:
            val = default
        out[fid] = val
    return out


def write(inst: Path, data: dict) -> None:
    path = inst / "options.txt"
    lines, _values = _parse(path)
    new_vals: dict[str, str] = {}
    for fid, val in (data or {}).items():
        if fid not in FIELDS:
            continue
        key, typ, _default = FIELDS[fid]
        if typ == "fov":
            v = max(30, min(110, int(val)))
            new_vals[key] = repr((v - 70) / 40)
        elif typ == "int":
            new_vals[key] = str(int(val))
        elif typ == "bool":
            new_vals[key] = "true" if val else "false"
        elif typ == "pct":
            new_vals[key] = repr(max(0, min(100, int(val))) / 100)
        elif typ == "sens":
            new_vals[key] = repr(max(0, min(200, int(val))) / 200)
        else:
            new_vals[key] = str(val).replace("\n", "")
    done = set()
    for i, ln in enumerate(lines):
        if ":" in ln:
            k = ln.split(":", 1)[0]
            if k in new_vals:
                lines[i] = f"{k}:{new_vals[k]}"
                done.add(k)
    lines += [f"{k}:{v}" for k, v in new_vals.items() if k not in done]
    tmp = path.with_suffix(".txt.tmp")
    tmp.write_text("\n".join(lines) + "\n", encoding="utf-8")
    os.replace(tmp, path)
