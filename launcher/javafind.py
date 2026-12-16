"""Поиск установленных Java на компьютере."""
from __future__ import annotations

import glob
import os
import re
import shutil
import subprocess

from .config import IS_MAC, IS_WINDOWS, MC_DIR


def _candidates() -> list[str]:
    exe = "javaw.exe" if IS_WINDOWS else "java"
    paths: list[str] = []
    if os.environ.get("JAVA_HOME"):
        paths.append(os.path.join(os.environ["JAVA_HOME"], "bin", exe))
    w = shutil.which("java")
    if w:
        paths.append(w.replace("java.exe", "javaw.exe") if IS_WINDOWS else w)
    if IS_WINDOWS:
        roots = [os.environ.get(k, "") for k in ("ProgramFiles", "ProgramFiles(x86)", "ProgramW6432")]
        vendors = ["Java", "Eclipse Adoptium", "Eclipse Foundation", "AdoptOpenJDK", "Zulu", "Microsoft",
                   "BellSoft", "Amazon Corretto", "Semeru", "GraalVM", "Liberica"]
        for r in filter(None, roots):
            for v in vendors:
                paths += glob.glob(os.path.join(r, v, "*", "bin", exe))
        local = os.environ.get("LOCALAPPDATA", "")
        if local:
            paths += glob.glob(os.path.join(local, "Programs", "*", "*", "bin", exe))
        paths += glob.glob(os.path.join(os.path.expanduser("~"), ".jdks", "*", "bin", exe))
    elif IS_MAC:
        paths += glob.glob("/Library/Java/JavaVirtualMachines/*/Contents/Home/bin/java")
        paths += glob.glob(os.path.expanduser("~/Library/Java/JavaVirtualMachines/*/Contents/Home/bin/java"))
    else:
        paths += glob.glob("/usr/lib/jvm/*/bin/java") + glob.glob("/usr/java/*/bin/java")
        paths += glob.glob(os.path.expanduser("~/.jdks/*/bin/java"))
    # Java, скачанная лаунчером для разных версий Minecraft
    paths += glob.glob(str(MC_DIR / "runtime" / "**" / "bin" / exe), recursive=True)
    seen, out = set(), []
    for p in paths:
        rp = os.path.normcase(os.path.realpath(p))
        if rp not in seen and os.path.isfile(p):
            seen.add(rp)
            out.append(p)
    return out


def _version(path: str) -> tuple[str, int]:
    java = path.replace("javaw.exe", "java.exe") if IS_WINDOWS else path
    try:
        kwargs = {"creationflags": subprocess.CREATE_NO_WINDOW} if IS_WINDOWS else {}
        r = subprocess.run([java, "-version"], capture_output=True, text=True, timeout=6, **kwargs)
        text = (r.stderr or "") + (r.stdout or "")
    except (OSError, subprocess.TimeoutExpired):
        return "", 0
    m = re.search(r'version "([^"]+)"', text)
    v = m.group(1) if m else ""
    major = int(v.split(".")[1]) if v.startswith("1.") else int(re.match(r"\d+", v).group(0)) if re.match(r"\d+", v) else 0
    return v, major


def find_java() -> list[dict]:
    out = []
    for p in _candidates():
        v, major = _version(p)
        if v:
            out.append({"path": p, "version": v, "major": major, "bundled": str(MC_DIR) in p})
    out.sort(key=lambda x: (-x["major"], x["path"]))
    return out
