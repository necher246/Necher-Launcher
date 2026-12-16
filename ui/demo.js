/* Демо-режим: используется ТОЛЬКО если index.html открыт в обычном браузере.
   Позволяет менять дизайн без запуска Python. В лаунчере этот файл не участвует. */
(() => {
  const now = Math.floor(Date.now() / 1000);
  const emit = (e, p) => window.__emit(e, p);
  const ok = (x = {}) => ({ ok: true, ...x });

  // процедурный скин 64×64 для превью
  function makeSkin(shirt, pants) {
    const c = document.createElement("canvas"); c.width = 64; c.height = 64;
    const g = c.getContext("2d");
    const fill = (x, y, w, h, col) => { g.fillStyle = col; g.fillRect(x, y, w, h); };
    const skin = "#c99a6e", hair = "#4a2f1b";
    fill(0, 0, 32, 16, skin); fill(8, 0, 8, 8, hair); fill(0, 8, 32, 3, hair); fill(8, 8, 8, 2, hair);
    fill(9, 12, 2, 1, "#fff"); fill(10, 12, 1, 1, "#3355aa"); fill(13, 12, 2, 1, "#fff"); fill(13, 12, 1, 1, "#3355aa"); fill(11, 14, 2, 1, "#8a5a3c");
    fill(16, 16, 24, 16, shirt); fill(40, 16, 16, 16, shirt); fill(44, 28, 8, 4, skin);
    fill(0, 16, 16, 16, pants); fill(16, 48, 16, 16, pants); fill(32, 48, 16, 16, shirt); fill(36, 60, 8, 4, skin);
    fill(0, 28, 16, 4, "#333"); fill(16, 60, 16, 4, "#333");
    return c.toDataURL();
  }
  function makeCape(col) {
    const c = document.createElement("canvas"); c.width = 64; c.height = 32;
    const g = c.getContext("2d"); g.fillStyle = col; g.fillRect(0, 0, 22, 17); g.fillStyle = "#fff"; g.fillRect(4, 5, 4, 4);
    return c.toDataURL();
  }

  const state = {
    app: { name: "Necher Launcher", version: "1.1.0 (демо)", data_dir: "C:\\Users\\Player\\AppData\\Roaming\\.necherlauncher", platform: "win32", update_repo: "necher246/Necher-Launcher", frozen: false },
    settings: { ram_mb: 4096, java_path: "", jvm_args: "-XX:+UseG1GC", show_snapshots: false, close_on_launch: false, width: 1280, height: 720, language: "ru", accent: "ember", check_updates: true, news_snapshots: false },
    accounts: { active: { uuid: "069a79f444e94726a5befca90e38aaf5", name: "Steve", active: true },
      accounts: [{ uuid: "069a79f444e94726a5befca90e38aaf5", name: "Steve", active: true }] },
    profiles: [
      { id: "a1", name: "Выживание с друзьями", mc_version: "1.21.1", loader: "fabric", loader_version: "0.16.9", icon: "diamond", ram_mb: 6144, java_path: "", jvm_args: "", game_args: "", installed_id: "x", last_played: now - 3600, playtime: 158400, created: now - 99999 },
      { id: "b2", name: "Последний релиз", mc_version: "latest-release", loader: "vanilla", loader_version: "", icon: "grass", ram_mb: 0, java_path: "", jvm_args: "", game_args: "", installed_id: "", last_played: now - 86400 * 2, playtime: 7200, created: now - 99999 },
      { id: "c3", name: "Техно-модпак", mc_version: "1.20.1", loader: "forge", loader_version: "", icon: "redstone", ram_mb: 8192, java_path: "", jvm_args: "", game_args: "", installed_id: "x", last_played: now - 86400 * 5, playtime: 40000, created: now - 99999 },
      { id: "d4", name: "Скайблок", mc_version: "1.21.1", loader: "neoforge", loader_version: "", icon: "ender", ram_mb: 0, java_path: "", jvm_args: "", game_args: "", installed_id: "x", last_played: 0, playtime: 0, created: now - 9999 },
    ],
    selected: "a1",
    icons: ["grass", "stone", "diamond", "gold", "redstone", "emerald", "ender", "netherite", "lapis", "copper", "tnt", "obsidian"],
    loaders: ["vanilla", "fabric", "forge", "quilt", "neoforge"],
    total_ram_mb: 16384, running: null, busy: false, task: "", window: { maximized: false, fullscreen: false },
    templates: [
      { id: "optimized", name: "Оптимизированная", desc: "Ванильная игра, но с максимальным FPS.", icon: "emerald", count: 8 },
      { id: "survival", name: "Выживание+", desc: "Мини-карта, карта мира, полезные подсказки и оптимизация.", icon: "grass", count: 11 },
      { id: "pvp", name: "PvP", desc: "Высокий FPS, зум, удобный HUD — для серверов с PvP.", icon: "redstone", count: 10 },
      { id: "shaders", name: "Шейдеры", desc: "Красивая картинка: Iris + Complementary Shaders.", icon: "gold", count: 7 },
      { id: "lowend", name: "Для слабого ПК", desc: "Минимум нагрузки: все оптимизации и меньше памяти.", icon: "stone", count: 9 }],
    discord_available: true,
    maps_available: true,
    friends: { code: "nl-Xk2a9QpL7rT4vWz1", error: "", friends: [
      { id: "f1", nick: "Alex", state: "playing", instance: "Выживание", mc: "1.21.1", loader: "Fabric", server: "play.friends.ru:25565", online: true, t: now - 30 },
      { id: "f2", nick: "Jeb", state: "launcher", online: true, t: now - 50 },
      { id: "f3", nick: "Notch", state: "offline", online: false, t: now - 7200 }] },
    update: { version: "1.2.0", notes: "• Новые шейдеры\n• Исправления", page: "https://github.com", asset: "", size: 0, can_install: true },
  };
  const content = {
    mod: [
      { file: "sodium-fabric-0.6.5.jar", enabled: true, title: "Sodium", version: "0.6.5", project_id: "AANobbMI", icon: "", size: 1240000 },
      { file: "fabric-api-0.115.jar", enabled: true, title: "Fabric API", version: "0.115.0", project_id: "P7dR8mSH", icon: "", size: 2100000 },
      { file: "iris-1.8.jar", enabled: true, title: "Iris Shaders", version: "1.8.1", project_id: "YL57xq9U", icon: "", size: 3400000 },
      { file: "journeymap-6.0.jar.disabled", enabled: false, title: "JourneyMap", version: "6.0.0", project_id: "", icon: "", size: 5200000 },
    ],
    resourcepack: [{ file: "Faithful 32x.zip", enabled: true, title: "Faithful 32x", version: "", project_id: "", icon: "", size: 18000000 }],
    shader: [{ file: "ComplementaryReimagined_r5.zip", enabled: true, title: "Complementary Reimagined", version: "r5.3", project_id: "", icon: "", size: 900000 }],
  };
  const hits = {
    mod: [["Sodium", "Современный движок рендеринга — сильно поднимает FPS.", 92e6, "jellysquid"], ["Fabric API", "Базовая библиотека для модов на Fabric.", 110e6, "modmuss50"],
      ["Iris Shaders", "Шейдеры вместе с Sodium.", 60e6, "coderbot"], ["Lithium", "Оптимизация игровой логики без изменения механик.", 40e6, "jellysquid"],
      ["Mod Menu", "Список модов и их настройки прямо в игре.", 70e6, "Prospector"], ["Xaero's Minimap", "Мини-карта с путевыми точками.", 45e6, "xaero96"]],
    modpack: [["Fabulously Optimized", "Сборка для максимальной производительности.", 9e6, "robotkoer"], ["Cobblemon Official", "Покемоны в Minecraft.", 5e6, "Cobblemon"]],
    resourcepack: [["Fresh Animations", "Живые анимации мобов.", 12e6, "FreshLX"], ["Faithful 32x", "Классические текстуры в 32x.", 20e6, "Faithful"]],
    map: [["Parkour Paradise", "Сотни уровней паркура разной сложности.", 2.4e6, "Hielke"], ["Diversity 3", "Мульти-жанровая карта: паркур, головоломки, PvE.", 1.1e6, "qmagnet"], ["Skyblock Original", "Классический скайблок от Noobcrew.", 3.5e6, "Noobcrew"]],
    shader: [["Complementary Shaders", "Красивые и быстрые шейдеры.", 30e6, "EminGT"], ["BSL Shaders", "Яркие кинематографичные шейдеры.", 25e6, "capttatsu"]],
  };
  const news = [
    { id: "n1", title: "Minecraft Java Edition 1.21.4", version: "1.21.4", type: "release", date: "2024-12-03T10:00:00Z", short: "Сад бледной древесины, скрипун и новые блоки.", image: "" },
    { id: "n2", title: "Minecraft 1.21.3", version: "1.21.3", type: "release", date: "2024-10-23T10:00:00Z", short: "Исправления ошибок и улучшения стабильности.", image: "" },
    { id: "n3", title: "Minecraft 1.21.2", version: "1.21.2", type: "release", date: "2024-10-22T10:00:00Z", short: "Bundles of Bravery: мешки и новые предметы.", image: "" },
  ];
  const skinProfile = () => ({ name: "Steve", skin: makeSkin("#2f9e9e", "#34397a"), variant: "classic",
    capes: [{ id: "c1", alias: "Migrator", active: true, texture: makeCape("#6b4ea2") }, { id: "c2", alias: "Vanilla", active: false, texture: makeCape("#c98a3a") }] });
  const library = [{ id: "s1", name: "Красный", variant: "classic", data: makeSkin("#b33a3a", "#2b2b2b") }, { id: "s2", name: "Лесной", variant: "slim", data: makeSkin("#3f7d3a", "#5a4630") }];

  function fakeTask(label, result, steps = 14) {
    emit("task", { stage: "start", label });
    let i = 0;
    const tm = setInterval(() => {
      i++;
      emit("progress", { status: `${label}: ${i}/${steps}`, progress: i, maximum: steps });
      if (i >= steps) { clearInterval(tm); emit("task", { stage: "done", label, result }); emit("progress", { status: "Готово", progress: 1, maximum: 1 }); }
    }, 90);
    return ok();
  }

  window.pywebview = {
    api: {
      get_state: async () => state,
      get_versions: async (snap) => ok({ installed: ["1.21.1", "1.20.1"], versions: [...(snap ? [{ id: "24w46a", type: "snapshot" }] : []),
        ...["1.21.4", "1.21.3", "1.21.1", "1.21", "1.20.6", "1.20.4", "1.20.1", "1.19.4", "1.19.2", "1.18.2", "1.16.5", "1.12.2", "1.8.9", "1.7.10"].map((id) => ({ id, type: "release" }))] }),
      get_loader_versions: async () => ok({ versions: ["0.16.9", "0.16.7", "0.16.5", "0.15.11"] }),
      save_settings: async (d) => Object.assign(state.settings, d),
      save_profile: async (p) => {
        if (p.id) Object.assign(state.profiles.find((x) => x.id === p.id), p);
        else { p = { ...p, id: Math.random().toString(36).slice(2, 8), created: now, last_played: 0, playtime: 0, installed_id: "" }; state.profiles.push(p); }
        state.selected = p.id; return ok({ profile: p, profiles: state.profiles, selected: state.selected });
      },
      delete_profile: async (id) => { state.profiles = state.profiles.filter((p) => p.id !== id); state.selected = state.profiles[0]?.id; return ok({ profiles: state.profiles, selected: state.selected }); },
      select_profile: async (id) => { state.selected = id; return ok({ profiles: state.profiles, selected: state.selected }); },
      reset_profile_install: async () => ok({ profiles: state.profiles, selected: state.selected }),
      duplicate_profile: async () => fakeTask("duplicate", {}),
      instance_summary: async () => ({ mods: 4, resourcepacks: 1, shaders: 1, worlds: 2, screenshots: 3 }),
      open_folder: async () => ok(), open_path: async () => ok(), open_url: async () => {},
      browse_java: async () => "C:\\Program Files\\Java\\jdk-21\\bin\\javaw.exe",
      find_java: async () => [{ path: "C:\\Program Files\\Eclipse Adoptium\\jdk-21.0.5\\bin\\javaw.exe", version: "21.0.5", major: 21 }, { path: "C:\\Program Files\\Java\\jre1.8.0_421\\bin\\javaw.exe", version: "1.8.0_421", major: 8 }],
      set_active_account: async () => state.accounts, logout: async () => state.accounts, login: async () => ok(),
      list_content: async (pid, kind) => ok({ items: content[kind] }),
      toggle_content: async (pid, kind, file) => { const it = content[kind].find((i) => i.file === file); it.enabled = !it.enabled; it.file = it.enabled ? file.replace(/\.disabled$/, "") : file + ".disabled"; return ok({ file: it.file }); },
      delete_content: async (pid, kind, file) => { content[kind] = content[kind].filter((i) => i.file !== file); return ok(); },
      add_content_files: async () => ok({ added: 0 }),
      content_projects: async () => ["AANobbMI"],
      check_content_updates: async () => ok({ updates: [{ file: "sodium-fabric-0.6.5.jar", title: "Sodium", from: "0.6.5", to: "0.6.6", project_id: "AANobbMI", version_id: "v" }] }),
      apply_content_updates: async (pid, kind) => fakeTask("content", { pid, kind }),
      modrinth_search: async ({ kind, query }) => ok({ total: 2, hits: hits[kind].filter((h) => !query || h[0].toLowerCase().includes(query.toLowerCase()))
        .map(([title, description, downloads, author], i) => ({ id: title === "Sodium" ? "AANobbMI" : `${kind}${i}`, title, description, downloads, follows: Math.round(downloads / 300), author, icon: "", kind, versions: kind === "map" ? ["1.20.1", "1.19.4"] : [], categories: kind === "map" ? ["Parkour"] : ["optimization", "fabric"] })) }),
      map_categories: async () => ok({ categories: [{ id: 1, name: "Adventure" }, { id: 2, name: "Parkour" }, { id: 3, name: "Puzzle" }, { id: 4, name: "Survival" }] }),
      install_map: async (pid) => fakeTask("worlds", { pid }),
      import_world_zip: async (pid) => fakeTask("worlds", { pid }),
      server_catalog: async () => ok({ source: "github", servers: [
        { name: "Hypixel", ip: "mc.hypixel.net", category: "minigames", lang: "en", desc: "SkyBlock, BedWars, SkyWars and dozens of minigames" },
        { name: "Wynncraft", ip: "play.wynncraft.com", category: "rpg", lang: "en", desc: "The largest Minecraft MMORPG" },
        { name: "2b2t", ip: "2b2t.org", category: "anarchy", lang: "en", desc: "The oldest anarchy server — no rules" },
        { name: "FunTime", ip: "mc.funtime.su", category: "survival", lang: "ru", desc: "Гриферское выживание, мини-игры" }] }),
      get_game_options: async () => ok({ options: { exists: true, fov: 85, renderDistance: 16, simulationDistance: 10, maxFps: 260, guiScale: 2, graphicsMode: 1, enableVsync: false, fullscreen: false, entityShadows: true, particles: 1, brightness: 60, mouseSensitivity: 100, autoJump: false, volumeMaster: 80, volumeMusic: 30, lang: "ru_ru" } }),
      save_game_options: async () => ok(),
      migrate_scan: async () => ({ found: true, path: "C:\\Users\\Player\\AppData\\Roaming\\.minecraft", saves: 4, resourcepacks: 2, shaderpacks: 0, servers: true, options: true }),
      migrate_run: async (pid) => fakeTask("worlds", { pid }),
      modrinth_project: async (id) => ok({ project: { id, title: "Sodium", description: "Современный движок рендеринга для Minecraft.", icon: "", downloads: 92e6, follows: 25000, categories: ["optimization", "fabric"], kind: "mod", gallery: [], links: { source_url: "https://github.com" }, slug: "sodium" },
        versions: [{ id: "v1", name: "Sodium 0.6.6", number: "0.6.6", type: "release", loaders: ["fabric", "quilt"], games: ["1.21.1"], date: "2024-12-01" }, { id: "v2", name: "Sodium 0.6.5", number: "0.6.5", type: "beta", loaders: ["fabric"], games: ["1.21.1"], date: "2024-11-01" }] }),
      modrinth_install: async (pid, id, kind) => fakeTask("content", { pid, kind }),
      modrinth_install_modpack: async () => fakeTask("modpack", { pid: "a1" }, 20),
      import_pack: async () => ok({ cancelled: true }),
      export_profile: async () => fakeTask("export", {}),
      list_worlds: async () => ok({ worlds: [
        { folder: "Новый мир", name: "Новый мир", mode: "survival", hardcore: false, cheats: false, version: "1.21.1", last_played: Date.now() - 3600e3, icon: "", size: 48e6 },
        { folder: "Creative", name: "Город", mode: "creative", hardcore: false, cheats: true, version: "1.21.1", last_played: Date.now() - 86400e3 * 3, icon: "", size: 120e6 }],
        backups: [{ file: "Новый мир-20241201-1830.zip", size: 41e6, time: now - 86400 }] }),
      backup_world: async () => fakeTask("worlds", {}), delete_world: async () => fakeTask("worlds", {}),
      restore_backup: async () => ok({ folder: "Новый мир (2)" }), delete_backup: async () => ok(),
      list_servers: async () => ok({ servers: [{ name: "Hypixel", ip: "mc.hypixel.net" }, { name: "Сервер друзей", ip: "play.friends.ru:25570" }] }),
      ping_server: async (ip) => (ip.includes("2b2t") ? { online: false } : { online: true, motd: ip.includes("hypixel") ? "Hypixel Network [1.8-26.2]" : "Welcome!", players: ip.includes("hypixel") ? 31254 : 1840, max: 200000, version: "1.8-26.2", ping: 142 }),
      save_server: async () => ok(), remove_server: async () => ok(), move_server: async () => ok(),
      play_server: async (pid) => window.pywebview.api.play(pid), play_world: async (pid) => window.pywebview.api.play(pid),
      list_screenshots: async () => ok({ items: [{ file: "2024-12-01_18.30.12.png", time: now }, { file: "2024-11-28_20.11.40.png", time: now - 9e4 }, { file: "2024-11-20_15.02.01.png", time: now - 9e5 }] }),
      get_screenshot: async () => {
        const c = document.createElement("canvas"); c.width = 320; c.height = 180; const g = c.getContext("2d");
        const gr = g.createLinearGradient(0, 0, 0, 180); gr.addColorStop(0, "#6aa7ff"); gr.addColorStop(1, "#cfe6ff"); g.fillStyle = gr; g.fillRect(0, 0, 320, 180);
        g.fillStyle = "#4f9630"; g.fillRect(0, 120, 320, 60); g.fillStyle = "#7a4e2d"; g.fillRect(0, 140, 320, 40); return c.toDataURL();
      },
      open_screenshot: async () => ok(), delete_screenshot: async () => ok(),
      skin_profile: async () => ok({ profile: skinProfile(), library }),
      skin_upload_file: async () => ok({ profile: skinProfile(), library }),
      skin_library_add: async () => ok({ library }), skin_library_apply: async () => ok({ profile: skinProfile() }),
      skin_library_remove: async () => ok({ library }), skin_reset: async () => ok({ profile: skinProfile() }), skin_set_cape: async () => ok({ profile: skinProfile() }),
      get_news: async () => ok({ items: news }),
      get_news_body: async () => ok({ html: "<h2>Что нового</h2><ul><li>Новый биом — бледный сад</li><li>Моб скрипун</li></ul>" }),
      get_storage: async () => ({ sections: { versions: 1.2e9, libraries: 6e8, assets: 9e8, runtime: 4e8, instances: 2.4e9 },
        versions: [{ id: "1.21.1", size: 3e7, used: true }, { id: "fabric-loader-0.16.9-1.21.1", size: 1e5, used: true }, { id: "1.19.2", size: 2.4e7, used: false }] }),
      delete_version: async () => ok(),
      check_update: async () => ok({ update: state.update }),
      install_update: async () => fakeTask("update", {}),
      share_log: async () => ok({ url: "https://mclo.gs/demo123" }),
      cancel_task: async () => ok(),
      add_offline_account: async (name) => { const a = { uuid: "off" + name, name, active: true, offline: true }; state.accounts.accounts.forEach((x) => (x.active = false)); state.accounts.accounts.push(a); state.accounts.active = a; return ok(state.accounts); },
      optimize_profile: async (pid) => fakeTask("content", { pid, kind: "mod" }),
      create_from_template: async () => fakeTask("modpack", { pid: "a1" }, 20),
      friends_state: async () => state.friends,
      friends_create: async () => { state.friends.code = "nl-NewGroup12345abc"; return ok(state.friends); },
      friends_join: async (c) => (c.startsWith("nl-") ? ok({ ...state.friends, code: c }) : { ok: false, error: "Неверный код группы." }),
      friends_leave: async () => ok({ code: "", friends: [] }),
      kill_game: async () => { emit("game", { stage: "stopped" }); return ok(); },
      minimize: async () => {}, close: async () => {},
      toggle_maximize: (() => { let m = false; return async () => ({ maximized: (m = !m), fullscreen: false }); })(),
      toggle_fullscreen: (() => { let f = false; return async () => ({ maximized: false, fullscreen: (f = !f) }); })(),
      play: async (pid) => {
        emit("task", { stage: "start", label: "play" });
        emit("game", { stage: "preparing", profile: pid });
        let i = 0;
        const tm = setInterval(() => {
          i += 7;
          emit("progress", { status: i < 50 ? "Загрузка библиотек" : "Загрузка ресурсов", progress: Math.min(i, 100), maximum: 100 });
          if (i >= 100) {
            clearInterval(tm);
            emit("task", { stage: "done", label: "play", result: pid });
            emit("game", { stage: "running", profile: pid });
            emit("progress", { status: "Игра запущена", progress: 1, maximum: 1 });
            emit("log", ["[main/INFO]: Setting user: Steve", "[Render thread/WARN]: Demo warning", "[Render thread/INFO]: Loaded 1234 recipes"]);
          }
        }, 120);
        return ok();
      },
    },
  };
})();
