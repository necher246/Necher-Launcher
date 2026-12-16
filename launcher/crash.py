"""Разбор вылетов игры и загрузка журнала на mclo.gs."""
from __future__ import annotations

import re
from pathlib import Path

import requests

from .i18n import tr
from .net import USER_AGENT

# (регулярка, подсказка) — проверяются по порядку, берутся все совпавшие
PATTERNS: list[tuple[str, str]] = [
    (r"java\.lang\.OutOfMemoryError|There is insufficient memory",
     "Игре не хватило памяти. Увеличьте объём RAM в настройках сборки."),
    (r"Could not reserve enough space|Invalid maximum heap size|Could not create the Java Virtual Machine",
     "Java не смогла выделить столько памяти. Уменьшите RAM или установите 64-битную Java."),
    (r"UnsupportedClassVersionError|Unsupported class file major version|requires Java \d+|compiled by a more recent version of the Java Runtime",
     "Неподходящая версия Java. Очистите путь к Java в настройках — лаунчер сам скачает нужную."),
    (r"Incompatible mods? found|Mod resolution failed|Missing or unsupported mandatory dependencies|ModResolutionException",
     "Не хватает зависимостей или моды несовместимы. Подробности — ниже."),
    (r"DuplicateModsFoundException|Duplicate mods? found|duplicate mod",
     "В папке mods есть дубликаты одного и того же мода. Удалите лишние версии."),
    (r"Mixin apply (for mod )?.* failed|MixinApplyError|MixinTransformerError|InvalidInjectionException",
     "Конфликт модов (ошибка Mixin). Попробуйте отключить недавно добавленные моды."),
    (r"Pixel format not accelerated|GLFW error 65542|WGL: The driver does not appear to support OpenGL|OpenGL 3\.2",
     "Видеодрайвер не поддерживает OpenGL. Обновите драйвер видеокарты."),
    (r"EXCEPTION_ACCESS_VIOLATION|SIGSEGV",
     "Сбой в нативном коде — часто из-за драйверов или шейдеров. Обновите драйвер или отключите шейдеры."),
    (r"Failed to verify username|Invalid session|Not authenticated with Minecraft",
     "Проблема с сессией. Выйдите из аккаунта и войдите заново."),
    (r"is not a valid mod file|ZipException|zip END header not found",
     "Один из файлов модов повреждён. Переустановите его."),
    (r"Fabric mod .* can't be loaded on Forge|fabric\.mod\.json.*Forge|Found Fabric mod in Forge",
     "В Forge-сборку попал мод для Fabric (или наоборот). Проверьте загрузчик модов."),
]

DEP_LINE = re.compile(
    r"(- Mod '[^']+' \([^)]+\) [^\n]*requires[^\n]*|"       # Fabric
    r"Mod ID: '[^']+', Requested by: '[^']+'[^\n]*|"         # Forge
    r"requires (?:any version|version) [^\n]* of [^\n]*)"    # общий
)


def latest_crash_report(inst: Path, since: float) -> Path | None:
    d = inst / "crash-reports"
    if not d.is_dir():
        return None
    reports = [p for p in d.glob("*.txt") if p.stat().st_mtime >= since - 5]
    return max(reports, key=lambda p: p.stat().st_mtime) if reports else None


def analyze(inst: Path, since: float, log_tail: list[str], code: int) -> dict:
    report = latest_crash_report(inst, since)
    text = "\n".join(log_tail[-1500:])
    if report:
        try:
            text += "\n" + report.read_text(encoding="utf-8", errors="replace")
        except OSError:
            pass
    hints = []
    for pattern, hint in PATTERNS:
        if re.search(pattern, text, re.IGNORECASE) and tr(hint) not in hints:
            hints.append(tr(hint))
    details = []
    for m in DEP_LINE.finditer(text):
        line = m.group(0).strip()
        if line not in details:
            details.append(line)
        if len(details) >= 8:
            break
    if not hints:
        hints.append(tr("Точную причину определить не удалось. Откройте журнал или поделитесь им — по ссылке проще попросить помощи."))
    desc = ""
    if report:
        m = re.search(r"^Description: (.+)$", text, re.MULTILINE)
        desc = m.group(1).strip() if m else ""
    return {
        "code": code,
        "hints": hints,
        "details": details,
        "description": desc,
        "report": str(report) if report else "",
    }


def share_log(text: str) -> str:
    """Загружает журнал на mclo.gs (скрывает IP и токены автоматически) и возвращает ссылку."""
    text = re.sub(r"(--accessToken\s+)\S+", r"\1<hidden>", text)
    text = re.sub(r"(accessToken[\"'=: ]+)[A-Za-z0-9._-]{20,}", r"\1<hidden>", text)
    try:
        r = requests.post("https://api.mclo.gs/1/log", data={"content": text[-9_500_000:]},
                          headers={"User-Agent": USER_AGENT}, timeout=30)
        data = r.json()
    except (requests.RequestException, ValueError):
        raise RuntimeError(tr("Не удалось загрузить журнал на mclo.gs.")) from None
    if not data.get("success"):
        raise RuntimeError(data.get("error") or tr("Не удалось загрузить журнал на mclo.gs."))
    return data["url"]
