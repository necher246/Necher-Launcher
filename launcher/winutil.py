"""Windows: своё имя и иконка в панели задач, разворачивание окна без рамки.

Без этого окно, запущенное через pythonw.exe, группируется в панели задач
как «Python» и показывает иконку Python.
"""
from __future__ import annotations

import os
import sys
import threading
import time

AVAILABLE = sys.platform.startswith("win")

if AVAILABLE:
    import ctypes
    from ctypes import wintypes

    _user32 = ctypes.WinDLL("user32", use_last_error=True)
    _shell32 = ctypes.WinDLL("shell32", use_last_error=True)

    class RECT(ctypes.Structure):
        _fields_ = [("left", wintypes.LONG), ("top", wintypes.LONG),
                    ("right", wintypes.LONG), ("bottom", wintypes.LONG)]

    class MONITORINFO(ctypes.Structure):
        _fields_ = [("cbSize", wintypes.DWORD), ("rcMonitor", RECT),
                    ("rcWork", RECT), ("dwFlags", wintypes.DWORD)]

    _EnumProc = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

    _user32.EnumWindows.argtypes = [_EnumProc, wintypes.LPARAM]
    _user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
    _user32.IsWindowVisible.argtypes = [wintypes.HWND]
    _user32.GetWindowTextLengthW.argtypes = [wintypes.HWND]
    _user32.GetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
    _user32.LoadImageW.argtypes = [wintypes.HINSTANCE, wintypes.LPCWSTR, wintypes.UINT,
                                   ctypes.c_int, ctypes.c_int, wintypes.UINT]
    _user32.LoadImageW.restype = wintypes.HANDLE
    _user32.SendMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
    _user32.SendMessageW.restype = wintypes.LPARAM
    _user32.GetSystemMetrics.argtypes = [ctypes.c_int]
    _user32.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(RECT)]
    _user32.MonitorFromWindow.argtypes = [wintypes.HWND, wintypes.DWORD]
    _user32.MonitorFromWindow.restype = wintypes.HANDLE
    _user32.GetMonitorInfoW.argtypes = [wintypes.HANDLE, ctypes.POINTER(MONITORINFO)]
    _user32.SetWindowPos.argtypes = [wintypes.HWND, wintypes.HWND, ctypes.c_int, ctypes.c_int,
                                     ctypes.c_int, ctypes.c_int, wintypes.UINT]
    _shell32.SetCurrentProcessExplicitAppUserModelID.argtypes = [wintypes.LPCWSTR]

SWP_NOZORDER = 0x0004
SWP_NOACTIVATE = 0x0010
SWP_FRAMECHANGED = 0x0020


def set_app_id(app_id: str) -> None:
    """Отдельная кнопка в панели задач со своим именем (а не «Python»)."""
    if AVAILABLE:
        try:
            _shell32.SetCurrentProcessExplicitAppUserModelID(app_id)
        except Exception:
            pass


def find_hwnd(title: str) -> int | None:
    """Ищем окно нашего процесса по заголовку."""
    if not AVAILABLE:
        return None
    pid, found = os.getpid(), []

    def cb(hwnd, _lparam):
        owner = wintypes.DWORD()
        _user32.GetWindowThreadProcessId(hwnd, ctypes.byref(owner))
        if owner.value == pid and _user32.IsWindowVisible(hwnd):
            n = _user32.GetWindowTextLengthW(hwnd)
            buf = ctypes.create_unicode_buffer(n + 1)
            _user32.GetWindowTextW(hwnd, buf, n + 1)
            if buf.value == title:
                found.append(hwnd)
                return False
        return True

    _user32.EnumWindows(_EnumProc(cb), 0)
    return found[0] if found else None


def set_icon(hwnd: int, ico_path: str) -> None:
    if not (AVAILABLE and hwnd and os.path.isfile(ico_path)):
        return
    IMAGE_ICON, LR_LOADFROMFILE, WM_SETICON = 1, 0x10, 0x80
    big = _user32.LoadImageW(None, ico_path, IMAGE_ICON,
                             _user32.GetSystemMetrics(11), _user32.GetSystemMetrics(12), LR_LOADFROMFILE)
    small = _user32.LoadImageW(None, ico_path, IMAGE_ICON,
                               _user32.GetSystemMetrics(49), _user32.GetSystemMetrics(50), LR_LOADFROMFILE)
    if small:
        _user32.SendMessageW(hwnd, WM_SETICON, 0, small)
    if big:
        _user32.SendMessageW(hwnd, WM_SETICON, 1, big)


def apply_icon_when_ready(title: str, ico_path: str, on_found=None) -> None:
    """Окно появляется не сразу — ждём его в фоне и ставим иконку."""
    if not AVAILABLE:
        return

    def worker():
        for _ in range(100):  # до ~20 секунд
            hwnd = find_hwnd(title)
            if hwnd:
                set_icon(hwnd, ico_path)
                if on_found:
                    on_found(hwnd)
                return
            time.sleep(0.2)

    threading.Thread(target=worker, daemon=True).start()


def get_rect(hwnd: int) -> tuple[int, int, int, int]:
    r = RECT()
    _user32.GetWindowRect(hwnd, ctypes.byref(r))
    return r.left, r.top, r.right - r.left, r.bottom - r.top


def work_area(hwnd: int) -> tuple[int, int, int, int]:
    """Рабочая область монитора, где сейчас окно (без панели задач)."""
    mon = _user32.MonitorFromWindow(hwnd, 2)  # MONITOR_DEFAULTTONEAREST
    mi = MONITORINFO()
    mi.cbSize = ctypes.sizeof(MONITORINFO)
    _user32.GetMonitorInfoW(mon, ctypes.byref(mi))
    w = mi.rcWork
    return w.left, w.top, w.right - w.left, w.bottom - w.top


def set_rect(hwnd: int, rect: tuple[int, int, int, int]) -> None:
    x, y, w, h = rect
    _user32.SetWindowPos(hwnd, None, x, y, w, h, SWP_NOZORDER | SWP_FRAMECHANGED)
