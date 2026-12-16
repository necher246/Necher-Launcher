"""Сеть: общая сессия, загрузка файлов с проверкой хэша и отменой."""
from __future__ import annotations

import hashlib
import os
import threading
import time
from pathlib import Path
from typing import Callable

import requests

from .config import APP_ID, APP_VERSION
from .i18n import tr

USER_AGENT = f"{APP_ID}/{APP_VERSION} (minecraft launcher)"

session = requests.Session()
session.headers["User-Agent"] = USER_AGENT
_adapter = requests.adapters.HTTPAdapter(pool_connections=16, pool_maxsize=16, max_retries=2)
session.mount("https://", _adapter)
session.mount("http://", _adapter)


class Cancelled(Exception):
    """Пользователь нажал «Отменить»."""


class NetError(Exception):
    pass


def _wrap(e: Exception) -> NetError:
    if isinstance(e, requests.HTTPError) and e.response is not None:
        return NetError(tr("Сервер ответил ошибкой {code}.", code=e.response.status_code))
    return NetError(tr("Нет подключения к интернету или сервер не отвечает."))


def get_json(url: str, params: dict | None = None, timeout: float = 20, headers: dict | None = None):
    try:
        r = session.get(url, params=params, timeout=timeout, headers=headers)
        r.raise_for_status()
        return r.json()
    except requests.RequestException as e:
        raise _wrap(e) from None


def post_json(url: str, payload, timeout: float = 20):
    try:
        r = session.post(url, json=payload, timeout=timeout)
        r.raise_for_status()
        return r.json()
    except requests.RequestException as e:
        raise _wrap(e) from None


def get_bytes(url: str, timeout: float = 20) -> bytes:
    try:
        r = session.get(url, timeout=timeout)
        r.raise_for_status()
        return r.content
    except requests.RequestException as e:
        raise _wrap(e) from None


def file_hash(path: Path | str, algo: str = "sha1") -> str:
    h = hashlib.new(algo)
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def download(
    url: str,
    dest: Path,
    sha1: str | None = None,
    cancel: threading.Event | None = None,
    on_bytes: Callable[[int], None] | None = None,
    retries: int = 3,
) -> Path:
    """Скачивает файл атомарно (через .part) и проверяет SHA-1."""
    dest = Path(dest)
    dest.parent.mkdir(parents=True, exist_ok=True)
    if sha1 and dest.is_file() and file_hash(dest) == sha1:
        return dest  # уже есть
    part = dest.with_name(dest.name + ".part")
    last_error: Exception | None = None
    for attempt in range(retries):
        if cancel is not None and cancel.is_set():
            raise Cancelled()
        try:
            h = hashlib.sha1()
            with session.get(url, stream=True, timeout=30) as r:
                r.raise_for_status()
                with open(part, "wb") as f:
                    for chunk in r.iter_content(1 << 16):
                        if cancel is not None and cancel.is_set():
                            raise Cancelled()
                        f.write(chunk)
                        h.update(chunk)
                        if on_bytes:
                            on_bytes(len(chunk))
            if sha1 and h.hexdigest() != sha1:
                raise NetError(tr("Файл {name} скачался повреждённым.", name=dest.name))
            os.replace(part, dest)
            return dest
        except Cancelled:
            part.unlink(missing_ok=True)
            raise
        except (requests.RequestException, NetError, OSError) as e:
            last_error = e
            part.unlink(missing_ok=True)
            time.sleep(0.8 * (attempt + 1))
    if isinstance(last_error, NetError):
        raise last_error
    raise _wrap(last_error or Exception())
