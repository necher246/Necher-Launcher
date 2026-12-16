"""Necher Launcher — точка входа.

Запуск из исходников:  python main.py
Отладка интерфейса (DevTools по F12):  set NECHER_DEBUG=1  (Windows)  /  NECHER_DEBUG=1 python main.py
"""
from __future__ import annotations

import logging
import os
import sys


def main() -> None:
    from launcher.config import APP_ID, APP_NAME, LOG_FILE, ensure_dirs, resource_path
    from launcher import winutil

    # чтобы в панели задач было «Necher Launcher» со своей иконкой, а не Python
    winutil.set_app_id(f"Necher.{APP_ID}.1")

    ensure_dirs()
    logging.basicConfig(
        filename=str(LOG_FILE),
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        encoding="utf-8",
    )

    try:
        import webview
    except ImportError:
        print("Не установлен pywebview. Запустите start.bat (или: pip install -r requirements.txt)")
        sys.exit(1)

    from launcher.api import Api

    api = Api()
    window = webview.create_window(
        APP_NAME,
        url=str(resource_path("ui", "index.html")),
        js_api=api,
        width=1140,
        height=720,
        min_size=(980, 640),
        frameless=True,
        easy_drag=False,
        background_color="#0c0d12",
    )
    api._attach(window)
    webview.start(debug=os.environ.get("NECHER_DEBUG") == "1")


if __name__ == "__main__":
    main()
