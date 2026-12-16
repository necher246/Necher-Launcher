# Necher Launcher

**A clean, modern launcher for Minecraft: Java Edition.**
Versions, mods, instances, skins and servers — all in one window, no setup required.

[**⬇ Download the latest release**](../../releases/latest)

---

## ✨ Features

### Playing
- 🔐 **Official sign-in** — log in with your Microsoft account through the official Microsoft window. The launcher never sees your password.
- 🎮 **Any Minecraft version** — from classic releases to the newest snapshots.
- 🧩 **Mod loaders** — Fabric, Forge, Quilt and NeoForge in one click.
- ☕ **Automatic Java** — the right Java is downloaded for every game version.
- 📴 **Offline mode** — no internet? Singleplayer still works.

### Instances & mods
- 📦 **Separate instances** — each one has its own mods, worlds, settings, memory and Java.
- 🔎 **Built-in Modrinth catalog** — browse and install mods, modpacks, resource packs and shaders.
- 🔗 **Automatic dependencies** — everything a mod needs is installed with it.
- ⬆️ **Mod updates** — check and update all mods with one button, even ones you added manually.
- 📤 **Share instances** — export as `.mrpack` or `.zip` (with worlds) and import them back.

### Worlds & servers
- 🌍 **Worlds** — jump straight into a world, back it up and restore it. Worlds are backed up automatically before deletion.
- 🖥️ **Servers** — see player count and ping, join in one click.
- 🖼️ **Screenshots** — browse your in-game screenshots in a gallery.

### And more
- 👕 **Skins & capes** — preview, upload and switch skins, choose your cape, keep a skin library.
- 💥 **Crash helper** — explains why the game crashed and how to fix it, and lets you share the log with a link.
- 📰 **Minecraft news** — official changelogs right in the launcher.
- ⏱️ **Playtime tracking** for every instance.
- 🎨 **6 color themes**, 🌐 **English and Russian** interface.
- 🔄 **Auto-update** — new launcher versions install with one click.

---

## 📥 Installation

1. Download **`NecherLauncher.exe`** from the [latest release](../../releases/latest).
2. Run it — no Python or other software needed.
3. Sign in with your Microsoft account and press **Play**.

> ⚠️ Windows may show a SmartScreen warning because the app is new. Click **More info → Run anyway**.

**Requirements:** Windows 10/11 and a Microsoft account that owns Minecraft: Java Edition.

---

## ❓ FAQ

**Is it safe to sign in?**
Yes. You sign in on Microsoft's own page; the launcher only receives a session token and never sees your password.

**Where are my files?**
In `%APPDATA%\.necherlauncher`. Each instance has its own folder, which you can open from the launcher.

**Shaders don't work on Fabric.**
Install the **Iris** mod from the catalog. Sodium will be installed with it automatically.

**The game crashed. What now?**
The launcher will show the likely cause. If that doesn't help, press **Share log** and send the link when asking for help.

---

## 🐞 Bug reports

Found a bug? [Open an issue](../../issues) and include the log link from the **Share log** button if the game crashed.

---

## 🛠 For developers

Built with Python, [pywebview](https://pywebview.flowrl.com/) and [minecraft-launcher-lib](https://minecraft-launcher-lib.readthedocs.io/).

```bash
pip install -r requirements.txt
python main.py
```

Or just run `start.bat` (Windows) / `start.sh` (Linux, macOS) to set everything up automatically.

- Open `ui/index.html` in a browser to preview the interface in demo mode.
- Releases are built automatically: push a tag like `v1.0.1` and GitHub Actions builds `NecherLauncher.exe` and attaches it to the release.

---

*Necher Launcher is not affiliated with Mojang Studios or Microsoft. Minecraft is a trademark of Mojang Studios.*
