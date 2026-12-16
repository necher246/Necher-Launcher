"""Модпаки формата Modrinth (.mrpack): установка и экспорт."""
from __future__ import annotations

import json
import os
import threading
import zipfile
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

from .content import FOLDERS, _manifest, cached_sha1, extract_prefixed
from .i18n import tr
from .net import Cancelled, download, file_hash

LOADER_KEYS = {"fabric-loader": "fabric", "quilt-loader": "quilt", "forge": "forge", "neoforge": "neoforge"}
ALLOWED_HOSTS = ("cdn.modrinth.com", "github.com", "raw.githubusercontent.com", "gitlab.com")


class PackError(Exception):
    pass


def read_index(path: Path) -> dict:
    try:
        with zipfile.ZipFile(path) as z:
            idx = json.loads(z.read("modrinth.index.json").decode("utf-8"))
    except (KeyError, zipfile.BadZipFile, ValueError):
        raise PackError(tr("Это не модпак Modrinth (.mrpack).")) from None
    deps = idx.get("dependencies", {})
    if "minecraft" not in deps:
        raise PackError(tr("В модпаке не указана версия Minecraft."))
    loader, loader_version = "vanilla", ""
    for key, name in LOADER_KEYS.items():
        if key in deps:
            loader, loader_version = name, deps[key]
            break
    return {
        "name": idx.get("name") or path.stem,
        "version": idx.get("versionId", ""),
        "summary": idx.get("summary", ""),
        "mc": deps["minecraft"],
        "loader": loader,
        "loader_version": loader_version,
        "files": idx.get("files", []),
    }


def install(path: Path, inst: Path, report, cancel: threading.Event) -> None:
    info = read_index(path)
    inst_res = inst.resolve()
    jobs = []
    for f in info["files"]:
        env = f.get("env") or {}
        if env.get("client") == "unsupported":
            continue
        target = (inst / f["path"]).resolve()
        if not target.is_relative_to(inst_res):
            continue
        urls = f.get("downloads") or []
        if not urls:
            continue
        jobs.append((urls, target, (f.get("hashes") or {}).get("sha1")))

    total = len(jobs)
    done = 0
    lock = threading.Lock()

    def fetch(job):
        urls, target, sha1 = job
        last = None
        for url in urls:
            try:
                download(url, target, sha1=sha1, cancel=cancel)
                return
            except Cancelled:
                raise
            except Exception as e:  # пробуем следующее зеркало
                last = e
        raise PackError(tr("Не удалось скачать {name}: {err}", name=target.name, err=last))

    report(status=tr("Модпак: загрузка файлов…"), progress=0, maximum=max(total, 1))
    with ThreadPoolExecutor(max_workers=8) as ex:
        futures = [ex.submit(fetch, j) for j in jobs]
        try:
            for fut in as_completed(futures):
                fut.result()
                with lock:
                    done += 1
                    report(status=tr("Модпак: файлы {n} из {total}", n=done, total=total), progress=done, maximum=total)
        except BaseException:
            cancel.set()
            for fut in futures:
                fut.cancel()
            raise

    report(status=tr("Модпак: распаковка настроек…"), progress=0, maximum=0)
    with zipfile.ZipFile(path) as z:
        extract_prefixed(z, "overrides/", inst, cancel)
        extract_prefixed(z, "client-overrides/", inst, cancel)


def export(inst: Path, profile: dict, mc: str, out: Path, version: str, report, cancel: threading.Event) -> None:
    """Экспорт сборки в .mrpack: моды с Modrinth — ссылками, остальное — в overrides."""
    manifest = _manifest(inst).data["files"]
    files_entries = []
    overrides: list[tuple[Path, str]] = []

    for kind, folder in FOLDERS.items():
        d = inst / folder
        if not d.is_dir():
            continue
        for p in sorted(d.iterdir()):
            if cancel.is_set():
                raise Cancelled()
            if p.name.endswith(".disabled"):
                continue
            rel = f"{folder}/{p.name}"
            meta = manifest.get(rel)
            if p.is_file() and meta and meta.get("url") and any(h in meta["url"] for h in ALLOWED_HOSTS):
                sha1 = cached_sha1(p)
                if meta.get("sha1") and meta["sha1"] != sha1:
                    meta = None  # файл изменён вручную
            else:
                meta = None
            if meta:
                files_entries.append({
                    "path": rel,
                    "hashes": {"sha1": cached_sha1(p), "sha512": meta.get("sha512") or file_hash(p, "sha512")},
                    "env": {"client": "required", "server": "required" if kind == "mod" else "unsupported"},
                    "downloads": [meta["url"]],
                    "fileSize": p.stat().st_size,
                })
            elif p.is_file():
                overrides.append((p, f"overrides/{rel}"))
            elif p.is_dir():
                for root, _d, names in os.walk(p):
                    for n in names:
                        fp = Path(root) / n
                        overrides.append((fp, "overrides/" + fp.relative_to(inst).as_posix()))

    for extra in ("config", "options.txt", "servers.dat", "defaultconfigs", "kubejs"):
        src = inst / extra
        if src.is_file():
            overrides.append((src, f"overrides/{extra}"))
        elif src.is_dir():
            for root, _d, names in os.walk(src):
                for n in names:
                    fp = Path(root) / n
                    overrides.append((fp, "overrides/" + fp.relative_to(inst).as_posix()))

    deps = {"minecraft": mc}
    if profile["loader"] != "vanilla":
        key = next(k for k, v in LOADER_KEYS.items() if v == profile["loader"])
        lv = profile.get("loader_version") or _loader_version_from_id(profile.get("installed_id", ""), profile["loader"], mc)
        if not lv:
            raise PackError(tr("Сначала запустите сборку один раз, чтобы определить версию загрузчика."))
        deps[key] = lv

    index = {
        "formatVersion": 1,
        "game": "minecraft",
        "versionId": version or "1.0.0",
        "name": profile["name"],
        "summary": tr("Сборка из Necher Launcher"),
        "files": files_entries,
        "dependencies": deps,
    }
    tmp = out.with_suffix(out.suffix + ".part")
    with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("modrinth.index.json", json.dumps(index, ensure_ascii=False, indent=2))
        for i, (src, arc) in enumerate(overrides):
            if cancel.is_set():
                raise Cancelled()
            if i % 20 == 0:
                report(status=tr("Экспорт: {n} из {total}", n=i, total=len(overrides)), progress=i, maximum=len(overrides))
            z.write(src, arc)
    os.replace(tmp, out)


def _loader_version_from_id(installed_id: str, loader: str, mc: str) -> str:
    """fabric-loader-0.16.9-1.21.1 → 0.16.9;  1.20.1-forge-47.3.0 → 47.3.0;  neoforge-21.1.77 → 21.1.77"""
    s = installed_id or ""
    if loader in ("fabric", "quilt") and s.startswith(f"{loader}-loader-") and s.endswith("-" + mc):
        return s[len(f"{loader}-loader-"):-len(mc) - 1]
    if loader == "forge" and "-forge-" in s:
        return s.split("-forge-", 1)[1]
    if loader == "neoforge" and s.startswith("neoforge-"):
        return s[len("neoforge-"):]
    return ""
