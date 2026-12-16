"""Перевод сообщений ядра (ошибки, статусы). Ключ — русский текст.

    tr("Сборка не найдена.")                       → в зависимости от языка
    tr("Forge для Minecraft {mc} не найден.", mc=…) → с подстановкой
"""
from __future__ import annotations

from .i18n_en import EN

_lang = "ru"


def set_lang(lang: str) -> None:
    global _lang
    _lang = lang if lang in ("ru", "en") else "ru"


def get_lang() -> str:
    return _lang


def tr(text: str, **kwargs) -> str:
    if _lang == "en":
        text = EN.get(text, text)
    if kwargs:
        try:
            return text.format(**kwargs)
        except (KeyError, IndexError, ValueError):
            return text
    return text
