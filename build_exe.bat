@echo off
chcp 65001 >nul
title Сборка Necher Launcher.exe
cd /d "%~dp0"

rem Сначала ставим зависимости через start.bat-логику
if not exist ".venv\installed.ok" (
  echo Сначала один раз запустите start.bat — он подготовит окружение.
  pause
  exit /b 1
)

echo Устанавливаю PyInstaller...
".venv\Scripts\python.exe" -m pip install pyinstaller --disable-pip-version-check -q || goto fail

echo Собираю NecherLauncher.exe (около минуты)...
".venv\Scripts\python.exe" -m PyInstaller --noconfirm --clean --onefile --windowed ^
  --name NecherLauncher ^
  --icon icon.ico ^
  --add-data "ui;ui" ^
  --add-data "icon.ico;." ^
  --add-data "servers.json;." ^
  --collect-submodules minecraft_launcher_lib ^
  main.py || goto fail

echo.
echo  Готово!  dist\NecherLauncher.exe
echo  Этот один файл можно просто отдать друзьям.
echo  Ставить Python им не нужно.
explorer dist
pause
exit /b 0

:fail
echo Сборка не удалась — смотрите сообщения выше.
pause
exit /b 1
