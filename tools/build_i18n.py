"""Собирает переводы в ui/i18n.js (интерфейс) и launcher/i18n_langs.py (ядро).

Источники:
  tools/translations_en.py     — английский (ключ — русский текст)
  tools/translations_dfe.py    — немецкий, французский, испанский
  tools/i18n/keys.txt          — пронумерованные русские ключи
  tools/i18n/<код>.txt         — остальные языки: строки вида «номер|перевод»

Чтобы добавить язык: скопируйте tools/i18n/en_template.txt в tools/i18n/<код>.txt,
переведите строки, добавьте <option value="<код>"> в ui/index.html и запустите:
    python tools/build_i18n.py
"""
import json
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
TOOLS = ROOT / "tools"
sys.path.insert(0, str(TOOLS))
from translations_en import EN  # noqa: E402
from translations_dfe import T  # noqa: E402

LANGS = {"en": EN}
for i, code in enumerate(("de", "fr", "es")):
    LANGS[code] = {ru: tr[i] for ru, tr in T.items()}

keys = {}
for line in (TOOLS / "i18n" / "keys.txt").read_text(encoding="utf-8").splitlines():
    n, _, ru = line.partition("|")
    keys[int(n)] = ru

problems = []
ph = lambda s: sorted(re.findall(r"\{(\w+)\}", s))
for f in sorted((TOOLS / "i18n").glob("*.txt")):
    code = f.stem
    if code in ("keys", "en_template"):
        continue
    d = {}
    for line in f.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        n, _, text = line.partition("|")
        n = int(n)
        if n not in keys:
            problems.append(f"{code}: лишний номер {n}")
            continue
        if ph(keys[n]) != ph(text):
            problems.append(f"{code}:{n}: плейсхолдеры {ph(keys[n])} ≠ {ph(text)}")
        d[keys[n]] = text
    missing = sorted(set(keys) - {k for k, v in keys.items() if v in d})
    if missing:
        problems.append(f"{code}: нет строк {missing[:20]}{'…' if len(missing) > 20 else ''}")
    LANGS[code] = d

(TOOLS / "i18n" / "en_template.txt").write_text(
    "".join(f"{n}|{EN.get(ru, ru)}\n" for n, ru in sorted(keys.items())), encoding="utf-8")
(ROOT / "ui" / "i18n.js").write_text(
    "/* Переводы интерфейса (ключ — русский текст). Не правьте вручную: tools/build_i18n.py */\n"
    "window.I18N = " + json.dumps(LANGS, ensure_ascii=False, indent=0, sort_keys=True) + ";\n", encoding="utf-8")
(ROOT / "launcher" / "i18n_langs.py").write_text(
    '"""Переводы сообщений ядра. Не правьте вручную: tools/build_i18n.py"""\n'
    "LANGS = " + json.dumps(LANGS, ensure_ascii=False, indent=0, sort_keys=True) + "\n", encoding="utf-8")
print("ok:", {k: len(v) for k, v in LANGS.items()})
for p in problems:
    print("⚠", p)
