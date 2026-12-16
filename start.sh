#!/usr/bin/env bash
# Necher Launcher — запуск на Linux / macOS
set -e
cd "$(dirname "$0")"

if [ ! -f .venv/installed.ok ]; then
  echo "Первый запуск: устанавливаю зависимости..."
  python3 -m venv .venv
  .venv/bin/python -m pip install --upgrade pip -q
  .venv/bin/python -m pip install -r requirements.txt
  # На Linux pywebview нужен Qt (или GTK). Qt ставится из pip:
  if [ "$(uname)" = "Linux" ]; then
    .venv/bin/python -m pip install "pywebview[qt]" -q || true
  fi
  touch .venv/installed.ok
fi

exec .venv/bin/python main.py
