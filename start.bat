@echo off
chcp 65001 >nul
title Necher Launcher
cd /d "%~dp0"

rem ── уже установлено? просто запускаем ──
if exist ".venv\installed.ok" goto run

echo.
echo  ===  Necher Launcher: первый запуск  ===
echo  Устанавливаю всё нужное (1-2 минуты, один раз)...
echo.

set "PY="
where py >nul 2>nul && set "PY=py -3"
if not defined PY where python >nul 2>nul && set "PY=python"
if not defined PY goto nopython

%PY% -c "import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)" || goto oldpython

if not exist ".venv\Scripts\python.exe" %PY% -m venv .venv || goto fail
".venv\Scripts\python.exe" -m pip install --upgrade pip --disable-pip-version-check -q
".venv\Scripts\python.exe" -m pip install -r requirements.txt --disable-pip-version-check || goto fail
echo ok> ".venv\installed.ok"
echo.
echo  Готово! Запускаю лаунчер...

:run
start "" ".venv\Scripts\pythonw.exe" main.py
exit /b 0

:nopython
echo  Python не найден.
echo  Установите Python 3.10 или новее с https://www.python.org/downloads/
echo  ВАЖНО: в установщике поставьте галочку "Add python.exe to PATH".
echo.
pause
exit /b 1

:oldpython
echo  Нужен Python 3.10 или новее. Обновите его с https://www.python.org/downloads/
pause
exit /b 1

:fail
echo.
echo  Не получилось установить зависимости. Проверьте интернет и запустите start.bat ещё раз.
pause
exit /b 1
