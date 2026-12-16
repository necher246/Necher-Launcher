"""Содержимое сборки: моды, ресурспаки, шейдеры (список, вкл/выкл, обновления),
а также копирование, экспорт и импорт сборок."""
from __future__ import annotations

import json
import os
import shutil
import threading
import time
import zipfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from . import modrinth
from .config import CACHE_DIR, JsonStore
from .i18n import tr
from .net import Cancelled, download, file_hash

FOLDERS = {"mod": "mods", "resourcepack": "resourcepacks", "shader": "shaderpacks"}
EXTS = {"mod": (".jar",), "resourcepack": (".zip",), "shader": (".zip",)}
DISABLED = ".disabled"


def _manifest(inst: Path) -> JsonStore:
    return JsonStore(inst / ".necher" / "content.json", {"files": {}})


_hash_cache = JsonStore(CACHE_DIR / "hashes.json", {"files": {}})
_hash_lock = threading.Lock()


def cached_sha1(path: Path) -> str:
    st = path.stat()
    key = str(path)
    with _hash_lock:
        entry = _hash_cache.data["files"].get(key)
        if entry and entry[0] == st.st_size and entry[1] == int(st.st_mtime):
            return entry[2]
    h = file_hash(path)
    with _hash_lock:
        _hash_cache.data["files"][key] = [st.st_size, int(st.st_mtime), h]
    return h


def _rel(kind: str, name: str) -> str:
    return f"{FOLDERS[kind]}/{name}"


def _base_name(name: str) -> str:
    return name[: -len(DISABLED)] if name.endswith(DISABLED) else name


def list_content(inst: Path, kind: str) -> list[dict]:
    folder = inst / FOLDERS[kind]
    folder.mkdir(parents=True, exist_ok=True)
    manifest = _manifest(inst).data["files"]
    items = []
    for entry in sorted(folder.iterdir(), key=lambda p: p.name.lower()):
        name = entry.name
        base = _base_name(name)
        is_dir = entry.is_dir()
        if not is_dir and not base.lower().endswith(EXTS[kind]):
            continue
        if is_dir and kind == "mod":
            continue
        meta = manifest.get(_rel(kind, base), {})
        try:
            size = entry.stat().st_size if not is_dir else 0
            mtime = int(entry.stat().st_mtime)
        except OSError:
            size, mtime = 0, 0
        items.append({
            "file": name,
            "enabled": not name.endswith(DISABLED),
            "title": meta.get("title") or _pretty(base),
            "version": meta.get("version_number") or "",
            "project_id": meta.get("project_id") or "",
            "icon": meta.get("icon") or "",
            "size": size,
            "mtime": mtime,
            "folder": is_dir,
        })
    return items


def _pretty(filename: str) -> str:
    stem = filename.rsplit(".", 1)[0]
    return stem.replace("_", " ").replace("-", " ").strip() or filename


def _safe_child(folder: Path, name: str) -> Path:
    p = (folder / name).resolve()
    if p.parent != folder.resolve():
        raise ValueError(tr("Недопустимое имя файла."))
    return p


def toggle(inst: Path, kind: str, name: str) -> str:
    folder = inst / FOLDERS[kind]
    src = _safe_child(folder, name)
    new_name = _base_name(name) if name.endswith(DISABLED) else name + DISABLED
    src.rename(folder / new_name)
    return new_name


def delete(inst: Path, kind: str, name: str) -> None:
    folder = inst / FOLDERS[kind]
    target = _safe_child(folder, name)
    if target.is_dir():
        shutil.rmtree(target)
    else:
        target.unlink(missing_ok=True)
    store = _manifest(inst)
    store.data["files"].pop(_rel(kind, _base_name(name)), None)
    store.save()


def add_local_files(inst: Path, kind: str, paths: list[str]) -> int:
    folder = inst / FOLDERS[kind]
    folder.mkdir(parents=True, exist_ok=True)
    n = 0
    for p in paths:
        src = Path(p)
        if src.is_file() and src.name.lower().endswith(EXTS[kind]):
            shutil.copy2(src, folder / src.name)
            n += 1
    return n


def installed_projects(inst: Path) -> set[str]:
    return {m.get("project_id") for m in _manifest(inst).data["files"].values() if m.get("project_id")}


def install_plan(inst: Path, plan: list[dict], cancel: threading.Event, report) -> list[str]:
    """Скачивает всё из плана resolve_install. Возвращает имена файлов."""
    store = _manifest(inst)
    done: list[str] = []
    for i, item in enumerate(plan):
        if cancel.is_set():
            raise Cancelled()
        v = item["version"]
        kind = item.get("kind") if item.get("kind") in FOLDERS else "mod"
        f = modrinth.primary_file(v)
        folder = inst / FOLDERS[kind]
        report(status=tr("Загрузка: {name}", name=item["title"]), progress=i, maximum=len(plan))
        # удалить старые версии этого проекта
        for rel, meta in list(store.data["files"].items()):
            if meta.get("project_id") == item["project_id"] and rel != _rel(kind, f["filename"]):
                for cand in (inst / rel, inst / (rel + DISABLED)):
                    cand.unlink(missing_ok=True)
                store.data["files"].pop(rel, None)
        download(f["url"], _safe_child(folder, f["filename"]), sha1=f.get("hashes", {}).get("sha1"), cancel=cancel)
        store.data["files"][_rel(kind, f["filename"])] = {
            "project_id": item["project_id"],
            "version_id": v["id"],
            "version_number": v.get("version_number"),
            "title": item["title"],
            "icon": item.get("icon", ""),
            "url": f["url"],
            "sha1": f.get("hashes", {}).get("sha1"),
            "sha512": f.get("hashes", {}).get("sha512"),
            "size": f.get("size"),
        }
        done.append(f["filename"])
    store.save()
    report(progress=len(plan), maximum=len(plan))
    return done


def check_updates(inst: Path, kind: str, mc: str, loader: str) -> list[dict]:
    """Определяем файлы через Modrinth (даже поставленные вручную) и ищем обновления."""
    folder = inst / FOLDERS[kind]
    files = [p for p in folder.iterdir() if p.is_file() and _base_name(p.name).lower().endswith(EXTS[kind])]
    by_hash = {cached_sha1(p): p for p in files}
    _hash_cache.save()
    hashes = list(by_hash)
    known = modrinth.identify(hashes)
    store = _manifest(inst)
    # дополняем манифест данными о вручную установленных файлах
    missing = [v["project_id"] for h, v in known.items()
               if _rel(kind, _base_name(by_hash[h].name)) not in store.data["files"]]
    meta = {p["id"]: p for p in modrinth.projects(list(set(missing)))} if missing else {}
    for h, v in known.items():
        rel = _rel(kind, _base_name(by_hash[h].name))
        if rel not in store.data["files"]:
            p = meta.get(v["project_id"], {})
            f = next((x for x in v.get("files", []) if x.get("hashes", {}).get("sha1") == h), {})
            store.data["files"][rel] = {
                "project_id": v["project_id"], "version_id": v["id"], "version_number": v.get("version_number"),
                "title": p.get("title") or _pretty(by_hash[h].name), "icon": p.get("icon_url") or "",
                "url": f.get("url"), "sha1": h, "sha512": f.get("hashes", {}).get("sha512"), "size": f.get("size"),
            }
    store.save()

    latest = modrinth.latest_for(list(known), kind, mc, loader)
    updates = []
    for h, newv in latest.items():
        old = known.get(h)
        if not old or newv.get("id") == old.get("id"):
            continue
        path = by_hash[h]
        rel = _rel(kind, _base_name(path.name))
        m = store.data["files"].get(rel, {})
        updates.append({
            "file": path.name,
            "title": m.get("title") or _pretty(path.name),
            "icon": m.get("icon", ""),
            "from": old.get("version_number"),
            "to": newv.get("version_number"),
            "project_id": newv.get("project_id"),
            "version_id": newv.get("id"),
        })
    return updates


def apply_update(inst: Path, kind: str, upd: dict, cancel: threading.Event, report) -> None:
    folder = inst / FOLDERS[kind]
    v = modrinth.version(upd["version_id"])
    was_disabled = upd["file"].endswith(DISABLED)
    plan = [{"version": v, "project_id": upd["project_id"], "title": upd["title"], "icon": upd.get("icon", ""), "kind": kind}]
    old = _safe_child(folder, upd["file"])
    names = install_plan(inst, plan, cancel, report)
    new_path = folder / names[0]
    if old.exists() and old.resolve() != new_path.resolve():
        old.unlink(missing_ok=True)
    if was_disabled and new_path.exists():
        new_path.rename(folder / (names[0] + DISABLED))


# ═════════════════════════════════════════════════════════════════════════════
#  Сборка целиком: копия, экспорт / импорт .zip
# ═════════════════════════════════════════════════════════════════════════════
def duplicate_files(src: Path, dst: Path) -> None:
    if src.exists():
        shutil.copytree(src, dst, dirs_exist_ok=True,
                        ignore=shutil.ignore_patterns("logs", "crash-reports"))


def export_zip(inst: Path, profile: dict, out: Path, include_saves: bool, report, cancel: threading.Event) -> None:
    skip_top = {"logs", "crash-reports", ".necher"} | (set() if include_saves else {"saves"})
    files = []
    for root, dirs, names in os.walk(inst):
        if Path(root) == inst:
            dirs[:] = [d for d in dirs if d not in skip_top]
        for n in names:
            files.append(Path(root) / n)
    # манифест модов нужен, чтобы после импорта работали обновления
    manifest = inst / ".necher" / "content.json"
    if manifest.is_file():
        files.append(manifest)
    tmp = out.with_suffix(out.suffix + ".part")
    with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("necher-profile.json", json.dumps({k: v for k, v in profile.items()
                                                       if k not in ("id", "installed_id", "playtime", "last_played")},
                                                      ensure_ascii=False, indent=2))
        for i, f in enumerate(files):
            if cancel.is_set():
                raise Cancelled()
            if i % 20 == 0:
                report(status=tr("Экспорт: {n} из {total}", n=i, total=len(files)), progress=i, maximum=len(files))
            z.write(f, "files/" + f.relative_to(inst).as_posix())
    os.replace(tmp, out)


def read_zip_profile(path: Path) -> dict | None:
    with zipfile.ZipFile(path) as z:
        if "necher-profile.json" not in z.namelist():
            return None
        return json.loads(z.read("necher-profile.json").decode("utf-8"))


def extract_prefixed(z: zipfile.ZipFile, prefix: str, dest: Path, cancel: threading.Event | None = None) -> int:
    """Безопасно распаковывает файлы из папки prefix/ архива в dest."""
    dest = dest.resolve()
    n = 0
    for info in z.infolist():
        if not info.filename.startswith(prefix) or info.is_dir():
            continue
        if cancel is not None and cancel.is_set():
            raise Cancelled()
        rel = info.filename[len(prefix):]
        target = (dest / rel).resolve()
        if not target.is_relative_to(dest):
            continue  # защита от «../» в архиве
        target.parent.mkdir(parents=True, exist_ok=True)
        with z.open(info) as src, open(target, "wb") as out:
            shutil.copyfileobj(src, out)
        n += 1
    return n


def import_zip(path: Path, inst: Path, cancel: threading.Event) -> None:
    with zipfile.ZipFile(path) as z:
        extract_prefixed(z, "files/", inst, cancel)


def timestamp() -> str:
    return time.strftime("%Y%m%d-%H%M%S")


def parallel(fn, items, workers: int = 8):
    with ThreadPoolExecutor(max_workers=workers) as ex:
        return list(ex.map(fn, items))
