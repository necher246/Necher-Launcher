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
- 🌍 **Worlds** — jump straight into a world, back it up and restore it. Worlds are backed up automatically after every session and before deletion.
- 🗺️ **Map catalog** — download adventure, parkour, puzzle and other maps from CurseForge right into an instance, or import any map from a `.zip`.
- 🖥️ **Servers** — see player count and ping, join in one click.
- 🌐 **Server catalog** — popular servers by category (mini-games, survival, PvP, anarchy…), with live online count. Add to an instance or play in one click.
- 🖼️ **Screenshots** — browse your in-game screenshots in a gallery.

### Friends & sharing
- 👥 **Friends online** — create a group, share the code, and see who's playing what and on which server. Join a friend in one click.
- 🎮 **Discord status** — shows your current instance and server in your Discord profile.

### Quick start tools
- ⚡ **One-click optimization** — installs Sodium, Lithium, FerriteCore, ModernFix and more for the instance's loader.
- ⭐ **Instance templates** — Optimized, Survival+, PvP, Shaders, Low-end PC: the right Minecraft version, Fabric and mods in one click.
- 🧪 **Offline account for testing** — play singleplayer and LAN with just a nickname.

### And more
- 🎛️ **Game settings in the launcher** — FOV, render distance, FPS limit, graphics, brightness, sounds, game language and more, per instance.
- 🚚 **Move from Minecraft Launcher** — bring your worlds, resource packs, shaders, servers and settings over in one click.
- 👕 **Skins & capes** — preview, upload and switch skins, choose your cape, keep a skin library.
- 💥 **Crash helper** — explains why the game crashed and how to fix it, and lets you share the log with a link.
- 📰 **Minecraft news** — official changelogs right in the launcher.
- ⏱️ **Playtime tracking** for every instance.
- 🎨 **6 color themes**, 🌐 **17 languages**: English, Русский, Українська, Беларуская, Қазақша, Deutsch, Français, Español, Português, Polski, Türkçe, Italiano, Tiếng Việt, Bahasa Indonesia, 中文, 日本語, 한국어.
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

## 🔒 Privacy

- Your password is only ever entered on Microsoft's own page.
- **Friends online** uses the free [ntfy.sh](https://ntfy.sh) service. Only people with your group code can see your status, and only your name, instance and (optionally) server are shared.
- No analytics or tracking.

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
- **Translations** live in `tools/translations_en.py`, `tools/translations_dfe.py` and `tools/i18n/<code>.txt` (numbered lines matching `tools/i18n/keys.txt`). After editing, run `python tools/build_i18n.py`.
- **Map catalog:** get a free API key at [console.curseforge.com](https://console.curseforge.com) → *API Keys*, and put it into `CURSEFORGE_API_KEY` in `launcher/config.py` (or into a `curseforge_key.txt` file next to the exe).
- **Server catalog** is loaded from `servers.json` in this repository, so you can edit the list on GitHub without a new release. The copy built into the exe is used offline.
- **Discord status:** create an app at [discord.com/developers](https://discord.com/developers/applications), upload an image named `logo` under *Rich Presence → Art Assets*, and put the Application ID into `DISCORD_APP_ID` in `launcher/config.py`.
- To make a release, run `build_exe.bat`, then create a GitHub release with a tag like `v1.2.0` and attach `dist/NecherLauncher.exe`.

---

*Necher Launcher is not affiliated with Mojang Studios or Microsoft. Minecraft is a trademark of Mojang Studios.*
