"""Оптимизация в один клик и готовые шаблоны сборок (моды с Modrinth)."""
from __future__ import annotations

from . import modrinth
from .i18n import tr
from .net import get_json

# Моды оптимизации для каждого загрузчика (slug на Modrinth).
OPTIMIZATION = {
    "fabric": ["sodium", "lithium", "ferrite-core", "immediatelyfast", "entityculling", "modernfix", "moreculling"],
    "quilt": ["sodium", "lithium", "ferrite-core", "immediatelyfast", "entityculling", "modernfix"],
    "forge": ["embeddium", "ferrite-core", "modernfix", "entityculling", "immediatelyfast"],
    "neoforge": ["sodium", "ferrite-core", "modernfix", "entityculling", "immediatelyfast"],
}

# Шаблоны: Fabric + набор модов. Версия Minecraft подбирается сама —
# самая свежая, под которую есть главный мод шаблона.
TEMPLATES = {
    "optimized": {
        "name": "Оптимизированная", "icon": "emerald", "ram_mb": 0,
        "desc": "Ванильная игра, но с максимальным FPS.",
        "mods": OPTIMIZATION["fabric"] + ["modmenu"],
        "extra": [],
    },
    "survival": {
        "name": "Выживание+", "icon": "grass", "ram_mb": 0,
        "desc": "Мини-карта, карта мира, полезные подсказки и оптимизация.",
        "mods": ["sodium", "lithium", "ferrite-core", "immediatelyfast", "xaeros-minimap", "xaeros-world-map",
                 "appleskin", "jade", "emi", "mouse-tweaks", "modmenu"],
        "extra": [],
    },
    "pvp": {
        "name": "PvP", "icon": "redstone", "ram_mb": 0,
        "desc": "Высокий FPS, зум, удобный HUD — для серверов с PvP.",
        "mods": OPTIMIZATION["fabric"] + ["zoomify", "appleskin", "modmenu"],
        "extra": [],
    },
    "shaders": {
        "name": "Шейдеры", "icon": "gold", "ram_mb": 6144,
        "desc": "Красивая картинка: Iris + Complementary Shaders.",
        "mods": ["sodium", "iris", "lithium", "ferrite-core", "entityculling", "modmenu"],
        "extra": [("shader", "complementary-reimagined")],
    },
    "lowend": {
        "name": "Для слабого ПК", "icon": "stone", "ram_mb": 2048,
        "desc": "Минимум нагрузки: все оптимизации и меньше памяти.",
        "mods": OPTIMIZATION["fabric"] + ["ebe", "modmenu"],
        "extra": [],
    },
}


def templates_payload() -> list[dict]:
    return [{"id": k, "name": tr(v["name"]), "desc": tr(v["desc"]), "icon": v["icon"], "count": len(v["mods"]) + len(v["extra"])}
            for k, v in TEMPLATES.items()]


def pick_mc_version(main_mod: str, loader: str, releases: list[str]) -> str:
    """Самая новая версия Minecraft (релиз), под которую есть главный мод шаблона."""
    vs = modrinth.versions(main_mod, None, [loader])
    supported = set()
    for v in vs:
        if v.get("version_type") == "release":
            supported.update(v.get("game_versions", []))
    for mc in releases:  # releases идут от новых к старым
        if mc in supported:
            return mc
    raise modrinth.ModrinthError(tr("Не удалось подобрать версию Minecraft для шаблона."))


def install_list(slugs: list[tuple[str, str]], mc: str, loader: str, installed: set[str], on_each=None):
    """Собирает общий план установки для списка (kind, slug). Возвращает (план, не найдено)."""
    plan: list[dict] = []
    missing: list[str] = []
    have = set(installed)
    for i, (kind, slug) in enumerate(slugs):
        if on_each:
            on_each(i, len(slugs), slug)
        try:
            items, warn = modrinth.resolve_install(slug, kind, mc, loader, have, skip_installed=True)
        except modrinth.ModrinthError:
            missing.append(slug)
            continue
        except Exception:
            missing.append(slug)
            continue
        for it in items:
            if it["project_id"] not in have:
                if it.get("kind") not in ("mod", "resourcepack", "shader"):
                    it["kind"] = kind if it is items[0] else "mod"
                plan.append(it)
                have.add(it["project_id"])
        missing += warn
    return plan, missing


def release_list() -> list[str]:
    data = get_json("https://piston-meta.mojang.com/mc/game/version_manifest_v2.json")
    return [v["id"] for v in data.get("versions", []) if v.get("type") == "release"]
