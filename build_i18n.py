"""Собирает переводы в ui/i18n.js (интерфейс) и launcher/i18n_langs.py (ядро).

Источник — tools/translations_en.py и tools/translations_dfe.py.
Чтобы добавить язык: добавьте столбец в translations_dfe.py, код языка в LANGS ниже
и пункт <option> в ui/index.html. Затем запустите:  python tools/build_i18n.py
"""
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
from translations_en import EN  # noqa: E402
from translations_dfe import T  # noqa: E402

LANGS = {"en": EN}
for i, code in enumerate(("de", "fr", "es")):
    LANGS[code] = {ru: tr[i] for ru, tr in T.items()}

(ROOT / "ui" / "i18n.js").write_text(
    "/* Переводы интерфейса (ключ — русский текст). Не правьте вручную: tools/build_i18n.py */\n"
    "window.I18N = " + json.dumps(LANGS, ensure_ascii=False, indent=1, sort_keys=True) + ";\n",
    encoding="utf-8",
)
(ROOT / "launcher" / "i18n_langs.py").write_text(
    '"""Переводы сообщений ядра. Не правьте вручную: tools/build_i18n.py"""\n'
    "LANGS = " + json.dumps(LANGS, ensure_ascii=False, indent=1, sort_keys=True) + "\n",
    encoding="utf-8",
)
print("ok:", {k: len(v) for k, v in LANGS.items()})
