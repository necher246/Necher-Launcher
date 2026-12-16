/* ═══════════════  Necher Launcher — интерфейс  ═══════════════ */
"use strict";

const $ = (s, el = document) => el.querySelector(s);
const $$ = (s, el = document) => [...el.querySelectorAll(s)];
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

/* ── переводы: ключ — русский текст ── */
let LANG = "ru";
function t(ru, vars) {
  const dict = LANG !== "ru" && window.I18N ? window.I18N[LANG] : null;
  let s = (dict && dict[ru]) || ru;
  if (vars) s = s.replace(/\{(\w+)\}/g, (m, k) => (k in vars ? vars[k] : m));
  return s;
}
function applyI18n() {
  document.documentElement.lang = LANG;
  $$("[data-i18n]").forEach((el) => { if (!el.dataset.ru) el.dataset.ru = el.textContent.trim(); el.textContent = t(el.dataset.ru); });
  $$("[data-i18n-ph]").forEach((el) => (el.placeholder = t(el.dataset.i18nPh)));
  $$("[data-i18n-title]").forEach((el) => (el.title = t(el.dataset.i18nTitle)));
}

const LATEST = "latest-release";
const LOADER_NAMES = { vanilla: "Vanilla", fabric: "Fabric", forge: "Forge", quilt: "Quilt", neoforge: "NeoForge" };
const KIND_FOLDER = { mod: "mods", resourcepack: "resourcepacks", shader: "shaderpacks" };
const GAME_LANGS = [["en_us", "English"], ["ru_ru", "Русский"], ["de_de", "Deutsch"], ["fr_fr", "Français"], ["es_es", "Español"],
  ["it_it", "Italiano"], ["pt_br", "Português (Brasil)"], ["pl_pl", "Polski"], ["tr_tr", "Türkçe"], ["uk_ua", "Українська"],
  ["be_by", "Беларуская"], ["kk_kz", "Қазақша"], ["zh_cn", "简体中文"], ["ja_jp", "日本語"], ["ko_kr", "한국어"],
  ["vi_vn", "Tiếng Việt"], ["id_id", "Bahasa Indonesia"]];
const SRV_CATS = { minigames: "Мини-игры", survival: "Выживание", rpg: "RPG", skyblock: "Skyblock", anarchy: "Анархия", prison: "Тюрьма", modded: "С модами", creative: "Творчество" };
const ACCENTS = { ember: "#ff7a1a", emerald: "#22c55e", sky: "#3b82f6", violet: "#8b5cf6", rose: "#f43f5e", gold: "#eab308" };

const S = {
  state: null,
  running: null, busy: false, task: "",
  progress: { status: "", progress: 0, maximum: 0 },
  versions: [], installed: [], versionsSnap: null,
  editing: null,
  logLines: 0,
  page: "home",
  inst: { pid: null, tab: "mod", items: [], updates: [], servers: [], shots: [], shotIndex: 0 },
  cat: { kind: "mod", query: "", sort: "relevance", offset: 0, total: 0, hits: [], pid: null, filter: true, installed: new Set(), loading: false },
  news: [], newsLoaded: false,
  skin: { side: "front", model: "classic", profile: null, img: null, capeImg: null },
  crash: null,
};

let api = null;
const call = async (name, ...args) => {
  try { return await api[name](...args); }
  catch (e) { console.error(name, e); toast(t("Ошибка: {err}", { err: e.message || e }), "error"); return null; }
};

/* ═════════════ Пиксельная графика (генерируется, без картинок) ═════════════ */
function rng(seed) {
  let s = 0;
  for (const ch of String(seed)) s = (s * 31 + ch.charCodeAt(0)) >>> 0;
  return () => { s = (s + 0x6d2b79f5) >>> 0; let x = s; x = Math.imul(x ^ (x >>> 15), x | 1); x ^= x + Math.imul(x ^ (x >>> 7), x | 61); return ((x ^ (x >>> 14)) >>> 0) / 4294967296; };
}

const STONE = ["#7d7d7d", "#8a8a8a", "#6e6e6e"];
const BLOCKS = {
  grass:     { top: ["#5fa83a", "#6dbb44", "#4f9630", "#79c74f"], body: ["#8a5a35", "#7a4e2d", "#996640", "#6b4426"], topRows: 3 },
  stone:     { body: ["#7d7d7d", "#8e8e8e", "#6e6e6e", "#9a9a9a"] },
  diamond:   { body: STONE, ore: ["#4ee6e0", "#2bc6c0", "#a9fffb"] },
  gold:      { body: STONE, ore: ["#f8d33a", "#e0ac1c", "#fff09a"] },
  redstone:  { body: STONE, ore: ["#e3261b", "#b5170f", "#ff6a5c"] },
  emerald:   { body: STONE, ore: ["#2fd36a", "#17a34a", "#9bffbf"] },
  lapis:     { body: STONE, ore: ["#2d5bd8", "#1d3fa5", "#7aa2ff"] },
  ender:     { body: ["#e9e5ad", "#dcd69a", "#f3f0c4", "#cfc98a"] },
  netherite: { body: ["#3d3536", "#4a4142", "#332c2d", "#55494a"] },
  copper:    { body: ["#c06a45", "#d47b52", "#a95a39", "#e08c63", "#5fa98d"] },
  obsidian:  { body: ["#140f1d", "#1d1529", "#0d0a14", "#2a1f3d", "#3b2a57"] },
  tnt:       { body: ["#d63a2c", "#c22f22", "#e2493a"], band: true },
};

function blockSVG(type, n = 8) {
  const b = BLOCKS[type] || BLOCKS.grass;
  const r = rng(type);
  let out = `<svg viewBox="0 0 ${n} ${n}" xmlns="http://www.w3.org/2000/svg" shape-rendering="crispEdges">`;
  for (let y = 0; y < n; y++) {
    for (let x = 0; x < n; x++) {
      let pal = b.body;
      if (b.top && (y < b.topRows - 1 || (y === b.topRows - 1 && r() > 0.45))) pal = b.top;
      if (b.band && (y === 3 || y === 4)) pal = ["#f0f0f0", "#dcdcdc"];
      out += `<rect x="${x}" y="${y}" width="1.02" height="1.02" fill="${pal[Math.floor(r() * pal.length)]}"/>`;
    }
  }
  if (b.ore) {
    for (const [ox, oy] of [[1, 1], [5, 2], [2, 5], [6, 5], [4, 4]]) {
      out += `<rect x="${ox}" y="${oy}" width="1" height="1" fill="${b.ore[0]}"/><rect x="${ox + 1}" y="${oy}" width="1" height="1" fill="${b.ore[1]}"/>`;
      if (r() > 0.4) out += `<rect x="${ox}" y="${oy + 1}" width="1" height="1" fill="${b.ore[2]}"/>`;
    }
  }
  if (b.band) out += `<rect x="2" y="3" width="1" height="2" fill="#222"/><rect x="4" y="3" width="1" height="2" fill="#222"/><rect x="5" y="3" width="1" height="2" fill="#222"/>`;
  if (type === "ender") out += `<rect x="2" y="2" width="4" height="4" fill="#1f5c4f"/><rect x="3" y="3" width="2" height="2" fill="#3fbfa0"/>`;
  return out + "</svg>";
}
const blockDataURL = (type) => "data:image/svg+xml;utf8," + encodeURIComponent(blockSVG(type));

function drawHero() {
  const svg = $("#heroArt");
  const W = 160, H = 56;
  const r = rng("ember-world");
  let s = `<defs>
    <linearGradient id="sky" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0" stop-color="#0a0c1a"/><stop offset=".55" stop-color="#2a1630"/>
      <stop offset=".8" stop-color="#8a3318"/><stop offset="1" stop-color="#ff8a2a"/>
    </linearGradient>
    <radialGradient id="glow" cx=".72" cy=".78" r=".5">
      <stop offset="0" stop-color="#ffb547" stop-opacity=".55"/><stop offset="1" stop-color="#ff7a1a" stop-opacity="0"/>
    </radialGradient>
  </defs>
  <rect width="${W}" height="${H}" fill="url(#sky)"/><rect width="${W}" height="${H}" fill="url(#glow)"/>`;
  for (let i = 0; i < 70; i++) {
    const x = Math.floor(r() * W), y = Math.floor(r() * H * 0.45);
    s += `<rect x="${x}" y="${y}" width=".5" height=".5" fill="#fff" opacity="${(0.25 + r() * 0.6).toFixed(2)}"/>`;
  }
  const sx = 114, sy = 20;
  s += `<rect x="${sx}" y="${sy}" width="9" height="9" fill="#ffc46b"/><rect x="${sx + 2}" y="${sy + 2}" width="5" height="5" fill="#ffe7b0"/>`;
  const noise = (seed, scale, amp) => {
    const rr = rng(seed), pts = [];
    for (let i = 0; i <= W / scale + 2; i++) pts.push(rr());
    return (x) => { const q = x / scale, i = Math.floor(q), f = q - i, k = f * f * (3 - 2 * f); return (pts[i] * (1 - k) + pts[i + 1] * k) * amp; };
  };
  const far = noise("far", 18, 14);
  for (let x = 0; x < W; x++) { const h = Math.round(26 + far(x)); s += `<rect x="${x}" y="${H - h}" width="1.02" height="${h}" fill="#251a33"/>`; }
  const mid = noise("mid", 11, 9);
  for (let x = 0; x < W; x++) {
    const h = Math.round(15 + mid(x));
    s += `<rect x="${x}" y="${H - h}" width="1.02" height="${h}" fill="#1a1426"/><rect x="${x}" y="${H - h}" width="1.02" height="1" fill="#2f2440"/>`;
  }
  const near = noise("near", 9, 6);
  const tops = [];
  for (let x = 0; x < W; x++) {
    const h = Math.round(7 + near(x));
    tops.push(H - h);
    for (let y = H - h; y < H; y++) {
      const d = y - (H - h);
      const pal = d === 0 ? ["#3e7a2a", "#4a8a32", "#356b24"] : d < 3 ? ["#4a3020", "#553624", "#3f281a"] : ["#2b2b30", "#333338", "#252529"];
      s += `<rect x="${x}" y="${y}" width="1.02" height="1.02" fill="${pal[Math.floor(r() * pal.length)]}"/>`;
    }
  }
  for (const tx of [96, 138, 150]) {
    const ty = tops[tx];
    s += `<rect x="${tx}" y="${ty - 5}" width="1" height="5" fill="#3b2616"/>`;
    for (let dy = -9; dy <= -5; dy++) for (let dx = -2; dx <= 2; dx++) {
      if (Math.abs(dx) === 2 && (dy === -9 || dy === -5)) continue;
      s += `<rect x="${tx + dx}" y="${ty + dy}" width="1.02" height="1.02" fill="${["#1f4a1c", "#275a22", "#18391a"][Math.floor(r() * 3)]}"/>`;
    }
  }
  const fx = 124, fy = tops[fx];
  s += `<rect x="${fx - 1}" y="${fy - 1}" width="3" height="1" fill="#4a2e1a"/><rect x="${fx}" y="${fy - 3}" width="1" height="2" fill="#ffb547"/>
        <rect x="${fx - 1}" y="${fy - 2}" width="1" height="1" fill="#ff7a1a"/><rect x="${fx + 1}" y="${fy - 2}" width="1" height="1" fill="#ff7a1a"/>
        <rect x="${fx}" y="${fy - 4}" width="1" height="1" fill="#ffe08a" opacity=".8"/>`;
  svg.setAttribute("viewBox", `0 0 ${W} ${H}`);
  svg.setAttribute("shape-rendering", "crispEdges");
  svg.innerHTML = s;
}

/* ═════════════ Отрисовка скина (2D, спереди / сзади) ═════════════ */
function loadImage(src) {
  return new Promise((res) => { if (!src) return res(null); const i = new Image(); i.onload = () => res(i); i.onerror = () => res(null); i.src = src; });
}

function drawSkin(canvas, img, { slim = false, back = false, cape = null } = {}) {
  const ctx = canvas.getContext("2d");
  const k = canvas.width / 16;
  ctx.imageSmoothingEnabled = false;
  ctx.clearRect(0, 0, canvas.width, canvas.height);
  if (!img) return;
  const legacy = img.height === 32;
  const aw = slim ? 3 : 4;
  const part = (sx, sy, w, h, dx, dy, mirror = false) => {
    if (mirror) {
      ctx.save(); ctx.translate((dx + w) * k, dy * k); ctx.scale(-1, 1);
      ctx.drawImage(img, sx, sy, w, h, 0, 0, w * k, h * k); ctx.restore();
    } else ctx.drawImage(img, sx, sy, w, h, dx * k, dy * k, w * k, h * k);
  };
  const rx = 4 - aw; // правая рука (для зрителя слева)
  if (!back) {
    part(8, 8, 8, 8, 4, 0); part(40, 8, 8, 8, 4, 0);
    part(20, 20, 8, 12, 4, 8); if (!legacy) part(20, 36, 8, 12, 4, 8);
    part(44, 20, aw, 12, rx, 8); if (!legacy) part(44, 36, aw, 12, rx, 8);
    if (legacy) part(44, 20, aw, 12, 12, 8, true); else { part(36, 52, aw, 12, 12, 8); part(52, 52, aw, 12, 12, 8); }
    part(4, 20, 4, 12, 4, 20); if (!legacy) part(4, 36, 4, 12, 4, 20);
    if (legacy) part(4, 20, 4, 12, 8, 20, true); else { part(20, 52, 4, 12, 8, 20); part(4, 52, 4, 12, 8, 20); }
  } else {
    part(24, 8, 8, 8, 4, 0); part(56, 8, 8, 8, 4, 0);
    part(32, 20, 8, 12, 4, 8); if (!legacy) part(32, 36, 8, 12, 4, 8);
    const rb = 44 + aw + 4, lb = 36 + aw + 4;
    part(rb, 20, aw, 12, 12, 8); if (!legacy) part(rb, 36, aw, 12, 12, 8);
    if (legacy) part(rb, 20, aw, 12, rx, 8, true); else { part(lb, 52, aw, 12, rx, 8); part(lb + 16, 52, aw, 12, rx, 8); }
    part(12, 20, 4, 12, 8, 20); if (!legacy) part(12, 36, 4, 12, 8, 20);
    if (legacy) part(12, 20, 4, 12, 4, 20, true); else { part(28, 52, 4, 12, 4, 20); part(12, 52, 4, 12, 4, 20); }
    if (cape) { ctx.drawImage(cape, 1, 1, 10, 16, 3 * k, 8 * k, 10 * k, 16 * k); }
  }
}

function drawCapeThumb(canvas, img) {
  const ctx = canvas.getContext("2d");
  ctx.imageSmoothingEnabled = false;
  ctx.clearRect(0, 0, canvas.width, canvas.height);
  if (img) ctx.drawImage(img, 1, 1, 10, 16, 0, 0, canvas.width, canvas.height);
}

/* ═════════════ Утилиты интерфейса ═════════════ */
function toast(text, kind = "info") {
  const el = document.createElement("div");
  el.className = `toast ${kind}`;
  el.textContent = text;
  $("#toasts").appendChild(el);
  setTimeout(() => { el.classList.add("out"); setTimeout(() => el.remove(), 300); }, kind === "error" ? 7000 : 3800);
}

function showPage(name) {
  S.page = name;
  $$(".nav-item").forEach((b) => b.classList.toggle("active", b.dataset.page === name || (name === "instance" && b.dataset.page === "profiles")));
  $$(".page").forEach((p) => p.classList.toggle("active", p.id === `page-${name}`));
  closeMenu();
  if (name === "catalog") openCatalog();
  if (name === "news") loadNews(true);
  if (name === "skin") loadSkin();
  if (name === "friends") renderFriends();
}

const openModal = (id) => ($(id).hidden = false);
const closeModal = (id) => ($(id).hidden = true);

function confirmBox({ title, text, ok, extra = null, extraChecked = false }) {
  return new Promise((resolve) => {
    $("#cfTitle").textContent = title;
    $("#cfText").textContent = text;
    $("#cfOk").textContent = ok || t("Удалить");
    $("#cfExtraWrap").hidden = !extra;
    $("#cfExtra").checked = extraChecked;
    if (extra) $("#cfExtraLabel").textContent = extra;
    openModal("#confirmModal");
    const done = (v) => { closeModal("#confirmModal"); $("#cfOk").onclick = $("#cfCancel").onclick = null; resolve(v); };
    $("#cfOk").onclick = () => done({ ok: true, extra: $("#cfExtra").checked });
    $("#cfCancel").onclick = () => done({ ok: false });
  });
}

function openMenu(anchor, items) {
  const m = $("#popMenu");
  m.innerHTML = items.map((it, i) => (it === "-" ? "<hr>" : `<button data-mi="${i}" class="${it.danger ? "danger" : ""}">${esc(it.label)}</button>`)).join("");
  m.hidden = false;
  const r = anchor.getBoundingClientRect();
  const w = m.offsetWidth, h = m.offsetHeight;
  m.style.left = `${Math.min(window.innerWidth - w - 10, Math.max(10, r.right - w))}px`;
  m.style.top = `${r.bottom + h + 6 > window.innerHeight ? r.top - h - 6 : r.bottom + 6}px`;
  m.onclick = (ev) => { const b = ev.target.closest("[data-mi]"); if (!b) return; closeMenu(); items[+b.dataset.mi].action(); };
}
function closeMenu() { $("#popMenu").hidden = true; }

function setRangeFill(input) {
  const min = +input.min, max = +input.max, v = +input.value;
  input.style.setProperty("--fill", `${((v - min) / (max - min || 1)) * 100}%`);
}
function ramMax() {
  const total = S.state?.total_ram_mb || 8192;
  return Math.max(2048, Math.floor(Math.min(total - 1024, 32768) / 512) * 512);
}

const gb = (mb) => (mb / 1024).toFixed(mb % 1024 ? 1 : 0);
function bytes(n) {
  if (!n) return "0 " + t("Б");
  const u = [t("Б"), t("КБ"), t("МБ"), t("ГБ")];
  let i = 0; while (n >= 1024 && i < u.length - 1) { n /= 1024; i++; }
  return `${n.toFixed(n < 10 && i ? 1 : 0)} ${u[i]}`;
}
const fmtNum = (n) => (n >= 1e6 ? (n / 1e6).toFixed(1) + "M" : n >= 1e3 ? (n / 1e3).toFixed(1) + "K" : String(n));
const versionLabel = (p) => (p.mc_version === LATEST ? t("Последний релиз") : p.mc_version);
const profiles = () => S.state?.profiles || [];
const profile = (pid) => profiles().find((p) => p.id === pid);
const selected = () => profile(S.state.selected) || profiles()[0] || null;
const activeAccount = () => S.state?.accounts?.active || null;

function timeAgo(ts) {
  if (!ts) return t("ещё не запускалась");
  const d = Date.now() / 1000 - ts;
  if (d < 90) return t("только что");
  if (d < 3600) return t("{n} мин назад", { n: Math.round(d / 60) });
  if (d < 86400) return t("{n} ч назад", { n: Math.round(d / 3600) });
  return t("{n} дн назад", { n: Math.round(d / 86400) });
}
function playtime(sec) {
  if (!sec) return "";
  const h = Math.floor(sec / 3600), m = Math.floor((sec % 3600) / 60);
  return h ? t("{h} ч {m} мин", { h, m }) : t("{m} мин", { m: Math.max(1, m) });
}
const fmtDate = (v) => { const d = new Date(v); return isNaN(d) ? "" : d.toLocaleDateString({ en: "en-US", de: "de-DE", fr: "fr-FR", es: "es-ES" }[LANG] || "ru-RU", { day: "numeric", month: "short", year: "numeric" }); };
const letterIcon = (title, cls = "ri") => `<div class="${cls} ph">${esc((title || "?").trim().charAt(0).toUpperCase())}</div>`;
const imgIcon = (src, title, cls = "ri") => (src ? `<img class="${cls}" src="${esc(src)}" loading="lazy" onerror="this.outerHTML='${letterIcon(title, cls).replace(/'/g, "&#39;").replace(/"/g, "&quot;")}'">` : letterIcon(title, cls));

/* ═════════════ Отрисовка: общее ═════════════ */
function renderAll() {
  applyAccent();
  applyI18n();
  renderAccount();
  renderHome();
  renderProfiles();
  renderSettings();
  renderUpdate();
  renderFriends();
  if (S.page === "instance") renderInstanceHead();
  setProgress({});
}

function applyAccent() { document.body.dataset.accent = S.state.settings.accent || "ember"; }

function renderAccount() {
  const acc = activeAccount();
  const img = $("#accountAvatar");
  if (acc) {
    $("#accountName").textContent = acc.name;
    $("#accountSub").textContent = acc.offline ? t("Офлайн-аккаунт") : t("Лицензия");
    $("#accountSub").className = acc.offline ? "account-sub" : "account-sub ok";
    img.onerror = () => { img.onerror = null; img.src = blockDataURL("grass"); };
    img.src = `https://mc-heads.net/avatar/${acc.offline ? encodeURIComponent(acc.name) : acc.uuid}/64`;
  } else {
    $("#accountName").textContent = t("Гость");
    $("#accountSub").textContent = t("Войти через Microsoft");
    $("#accountSub").className = "account-sub";
    img.src = blockDataURL("grass");
  }
  $("#greeting").textContent = acc ? t("Привет, {name}", { name: acc.name }) : t("Войдите, чтобы играть");
  $("#msLoginLabel").textContent = t("Войти через Microsoft");
  const accounts = S.state.accounts.accounts;
  $("#accountList").innerHTML = accounts.length ? accounts.map((a) => `
    <div class="acc-row ${a.active ? "on" : ""}">
      <img class="avatar" src="https://mc-heads.net/avatar/${esc(a.offline ? a.name : a.uuid)}/64" onerror="this.onerror=null;this.src='${blockDataURL("grass")}'">
      <div class="n">${esc(a.name)}${a.active ? `<div class="badge">${t("Активный")}</div>` : ""}${a.offline ? `<div class="badge off">${t("Офлайн")}</div>` : ""}</div>
      ${a.active ? "" : `<button class="mini" data-use="${esc(a.uuid)}">${t("Выбрать")}</button>`}
      <button class="mini" data-logout="${esc(a.uuid)}">${t("Выйти")}</button>
    </div>`).join("") : `<div class="empty-acc">${t("Аккаунтов пока нет")}</div>`;
}

function chipsFor(p, extra = false) {
  const ram = p.ram_mb || S.state.settings.ram_mb;
  let html = `<span class="chip">${esc(versionLabel(p))}</span><span class="chip ${p.loader}">${LOADER_NAMES[p.loader]}${p.loader_version && extra ? " " + esc(p.loader_version) : ""}</span><span class="chip">${gb(ram)} ${t("ГБ")}</span>`;
  if (extra && p.playtime) html += `<span class="chip">⏱ ${playtime(p.playtime)}</span>`;
  return html;
}

function renderHome() {
  const p = selected();
  $("#heroTitle").textContent = p ? p.name : t("Нет сборок");
  $("#heroChips").innerHTML = p ? chipsFor(p) : "";
  $("#heroIcon").innerHTML = blockSVG(p ? p.icon : "stone");
  renderPlayButton();
  $("#switchMenu").innerHTML = profiles().map((x) => `
    <button class="switch-item ${x.id === p?.id ? "sel" : ""}" data-select="${x.id}">
      <div class="block-icon">${blockSVG(x.icon)}</div>
      <div><div class="t">${esc(x.name)}</div><div class="s">${esc(versionLabel(x))} · ${LOADER_NAMES[x.loader]}</div></div>
    </button>`).join("");
  const recent = [...profiles()].sort((a, b) => (b.last_played || b.created) - (a.last_played || a.created)).slice(0, 3);
  $("#recentList").innerHTML = recent.map((x) => `
    <button class="mini-card" data-open="${x.id}">
      <div class="block-icon">${blockSVG(x.icon)}</div>
      <div><div class="t">${esc(x.name)}</div><div class="s">${esc(versionLabel(x))} · ${LOADER_NAMES[x.loader]} · ${timeAgo(x.last_played)}</div></div>
    </button>`).join("");
}

function renderPlayButton() {
  const btn = $("#playBtn"), p = selected();
  btn.classList.remove("busy", "running");
  btn.style.removeProperty("--p");
  if (!activeAccount()) {
    $("#playLabel").textContent = t("Войти");
    $("#playSub").textContent = t("через аккаунт Microsoft");
  } else if (S.busy) {
    btn.classList.add("busy");
    const { progress, maximum } = S.progress;
    const pct = maximum > 0 ? Math.min(100, Math.round((progress / maximum) * 100)) : null;
    if (pct !== null) btn.style.setProperty("--p", `${pct}%`);
    $("#playLabel").textContent = pct !== null ? `${pct}%` : t("Подождите");
    $("#playSub").textContent = S.progress.status || "";
  } else if (S.running && S.running === p?.id) {
    btn.classList.add("running");
    $("#playLabel").textContent = t("В игре");
    $("#playSub").textContent = t("открыть журнал");
  } else {
    $("#playLabel").textContent = t("Играть");
    $("#playSub").textContent = S.running ? t("уже запущена другая сборка") : p && !p.installed_id ? t("будет установлена при запуске") : "";
  }
  $("#killBtn").hidden = !S.running;
  const ip = S.inst.pid && profile(S.inst.pid);
  if (ip) $("#instPlayLabel").textContent = S.running === ip.id ? t("В игре") : t("Играть");
}

function renderProfiles() {
  const sel = selected();
  $("#profileGrid").innerHTML = profiles().map((p) => `
    <div class="pcard ${p.id === sel?.id ? "sel" : ""}">
      ${S.running === p.id ? `<span class="running-dot" title="${t("Запущена")}"></span>` : ""}
      <button class="pcard-top" data-open="${p.id}">
        <div class="block-icon lg">${blockSVG(p.icon)}</div>
        <div>
          <div class="t">${esc(p.name)}</div>
          <div class="pcard-meta">${esc(versionLabel(p))} · ${LOADER_NAMES[p.loader]} · ${gb(p.ram_mb || S.state.settings.ram_mb)} ${t("ГБ")}</div>
          <div class="pcard-meta">${timeAgo(p.last_played)}${p.playtime ? " · ⏱ " + playtime(p.playtime) : ""}</div>
        </div>
      </button>
      <div class="pcard-actions">
        <button class="primary-btn" data-play="${p.id}"><svg viewBox="0 0 24 24"><path d="M7 4l13 8-13 8z" fill="currentColor" stroke="none"/></svg>${t("Играть")}</button>
        <button class="ghost-btn" data-open="${p.id}" title="${t("Открыть сборку")}"><svg viewBox="0 0 24 24"><path d="M12 3l8 4.5v9L12 21l-8-4.5v-9z"/><path d="M4 7.5l8 4.5 8-4.5M12 12v9"/></svg></button>
        <button class="ghost-btn" data-pmenu="${p.id}" title="${t("Ещё")}"><svg viewBox="0 0 24 24"><circle cx="5" cy="12" r="1.4" fill="currentColor"/><circle cx="12" cy="12" r="1.4" fill="currentColor"/><circle cx="19" cy="12" r="1.4" fill="currentColor"/></svg></button>
      </div>
    </div>`).join("") + `
    <button class="pcard new-card" id="newCard"><div><svg viewBox="0 0 24 24"><path d="M12 5v14M5 12h14"/></svg>${t("Новая сборка")}</div></button>`;
}

function profileMenu(anchor, pid) {
  const p = profile(pid);
  openMenu(anchor, [
    { label: t("Настроить"), action: () => openEditor(pid) },
    { label: t("Папка игры"), action: () => call("open_folder", "game", pid) },
    { label: t("Сделать копию"), action: () => runTask(call("duplicate_profile", pid)) },
    { label: t("Перенести из Minecraft Launcher"), action: () => openMigrate(pid) },
    "-",
    { label: t("Экспорт в .mrpack (Modrinth)"), action: () => runTask(call("export_profile", pid, "mrpack", false)) },
    { label: t("Экспорт в .zip (с мирами)"), action: () => runTask(call("export_profile", pid, "zip", true)) },
    "-",
    { label: t("Удалить сборку"), danger: true, action: () => deleteProfile(p) },
  ]);
}

/* ═════════════ Страница сборки ═════════════ */
async function openInstance(pid, tab) {
  if (!profile(pid)) return;
  S.inst.pid = pid;
  if (pid !== S.state.selected) selectProfile(pid);
  showPage("instance");
  renderInstanceHead();
  setInstTab(tab || S.inst.tab || "mod");
  const sum = await call("instance_summary", pid);
  if (sum) {
    $("#cnt-mod").textContent = sum.mods || ""; $("#cnt-resourcepack").textContent = sum.resourcepacks || "";
    $("#cnt-shader").textContent = sum.shaders || ""; $("#cnt-worlds").textContent = sum.worlds || "";
    $("#cnt-screenshots").textContent = sum.screenshots || "";
  }
}

function renderInstanceHead() {
  const p = profile(S.inst.pid);
  if (!p) { showPage("profiles"); return; }
  $("#instIcon").innerHTML = blockSVG(p.icon);
  $("#instName").textContent = p.name;
  $("#instChips").innerHTML = chipsFor(p, true);
  renderPlayButton();
}

function setInstTab(tab) {
  S.inst.tab = tab;
  $$("#instTabs button").forEach((b) => b.classList.toggle("on", b.dataset.tab === tab));
  const contentTab = ["mod", "resourcepack", "shader"].includes(tab);
  $("#tab-content").hidden = !contentTab;
  $("#tab-worlds").hidden = tab !== "worlds";
  $("#tab-servers").hidden = tab !== "servers";
  $("#tab-screenshots").hidden = tab !== "screenshots";
  $("#tab-options").hidden = tab !== "options";
  if (tab === "options") loadOptions();
  if (contentTab) loadContent();
  if (tab === "worlds") loadWorlds();
  if (tab === "servers") loadServers();
  if (tab === "screenshots") loadShots();
}

/* ── моды / ресурспаки / шейдеры ── */
async function loadContent() {
  const { pid, tab } = S.inst;
  const p = profile(pid);
  $("#vanillaNotice").hidden = !(tab === "mod" && p.loader === "vanilla");
  $("#contentOptimize").hidden = !(tab === "mod" && p.loader !== "vanilla");
  $("#updatesPanel").hidden = true;
  $("#contentList").innerHTML = `<div class="skeleton"></div>`;
  const res = await call("list_content", pid, tab);
  S.inst.items = res?.items || [];
  $(`#cnt-${tab}`).textContent = S.inst.items.length || "";
  renderContent();
}

function renderContent() {
  const q = $("#contentFilter").value.trim().toLowerCase();
  const items = S.inst.items.filter((i) => !q || i.title.toLowerCase().includes(q) || i.file.toLowerCase().includes(q));
  const empty = { mod: t("Модов пока нет. Добавьте их из каталога Modrinth или перетащите .jar в папку mods."), resourcepack: t("Ресурспаков пока нет."), shader: t("Шейдеров пока нет. Для шейдеров на Fabric/Quilt нужен мод Iris.") }[S.inst.tab];
  $("#contentList").innerHTML = items.length ? items.map((i) => `
    <div class="row ${i.enabled ? "" : "off"}">
      ${imgIcon(i.icon, i.title)}
      <div class="rt">
        <div class="t">${esc(i.title)}${i.version ? ` <span class="muted small">${esc(i.version)}</span>` : ""}</div>
        <div class="s">${esc(i.file)}${i.size ? " · " + bytes(i.size) : ""}</div>
      </div>
      <div class="ra">
        <label class="toggle" title="${i.enabled ? t("Выключить") : t("Включить")}"><input type="checkbox" data-ctoggle="${esc(i.file)}" ${i.enabled ? "checked" : ""}><span class="track"></span></label>
        <button class="icon-btn danger" data-cdelete="${esc(i.file)}" title="${t("Удалить")}"><svg viewBox="0 0 24 24"><path d="M5 7h14M10 11v6M14 11v6M6 7l1 12a2 2 0 0 0 2 2h6a2 2 0 0 0 2-2l1-12M9 7V4h6v3"/></svg></button>
      </div>
    </div>`).join("") : `<div class="empty">${q ? t("Ничего не найдено") : empty}</div>`;
}

async function checkUpdates() {
  const btn = $("#contentUpdates");
  btn.disabled = true;
  const label = btn.querySelector("span");
  label.textContent = t("Проверяем…");
  const res = await call("check_content_updates", S.inst.pid, S.inst.tab);
  btn.disabled = false;
  label.textContent = t("Проверить обновления");
  if (!res) return;
  if (!res.ok) { toast(res.error, "error"); return; }
  S.inst.updates = res.updates;
  const panel = $("#updatesPanel");
  panel.hidden = false;
  panel.innerHTML = res.updates.length ? `
    <div class="head"><b>${t("Доступно обновлений: {n}", { n: res.updates.length })}</b>
      <button class="primary-btn small" id="applyUpdates">${t("Обновить всё")}</button></div>
    ${res.updates.map((u) => `<div class="upd-line"><span>${esc(u.title)}</span><span class="muted">${esc(u.from || "?")}</span><span class="arrow">→</span><span>${esc(u.to)}</span></div>`).join("")}`
    : `<div class="head"><span>✓ ${t("Всё обновлено")}</span><button class="icon-x small" id="closeUpdates">×</button></div>`;
  await loadContentSilently();
}

async function loadContentSilently() {
  const res = await call("list_content", S.inst.pid, S.inst.tab);
  if (res) { S.inst.items = res.items; renderContent(); }
}

/* ── миры ── */
async function loadWorlds() {
  $("#worldList").innerHTML = `<div class="skeleton"></div>`;
  const res = await call("list_worlds", S.inst.pid);
  if (!res) return;
  const modes = { survival: t("Выживание"), creative: t("Творчество"), adventure: t("Приключение"), spectator: t("Наблюдатель") };
  $("#cnt-worlds").textContent = res.worlds.length || "";
  $("#worldList").innerHTML = res.worlds.length ? res.worlds.map((w) => `
    <div class="row">
      ${w.icon ? `<img class="ri" src="${w.icon}">` : `<div class="ri">${blockSVG("grass")}</div>`}
      <div class="rt">
        <div class="t">${esc(w.name)}</div>
        <div class="s">${w.hardcore ? t("Хардкор") : modes[w.mode] || w.mode}${w.cheats ? " · " + t("читы") : ""}${w.version ? " · " + esc(w.version) : ""} · ${fmtDate(w.last_played)} · ${bytes(w.size)}</div>
      </div>
      <div class="ra">
        <button class="primary-btn" data-wplay="${esc(w.folder)}" title="${t("Сразу в мир (Minecraft 1.20+)")}">${t("Играть")}</button>
        <button class="ghost-btn wide" data-wbackup="${esc(w.folder)}">${t("Копия")}</button>
        <button class="icon-btn danger" data-wdelete="${esc(w.folder)}" data-wname="${esc(w.name)}" title="${t("Удалить")}"><svg viewBox="0 0 24 24"><path d="M5 7h14M10 11v6M14 11v6M6 7l1 12a2 2 0 0 0 2 2h6a2 2 0 0 0 2-2l1-12M9 7V4h6v3"/></svg></button>
      </div>
    </div>`).join("") : `<div class="empty">${t("Миров пока нет — создайте мир в игре.")}</div>`;
  $("#backupList").innerHTML = res.backups.length ? res.backups.map((b) => `
    <div class="row">
      <div class="rt"><div class="t">${esc(b.file)}</div><div class="s">${fmtDate(b.time * 1000)} · ${bytes(b.size)}</div></div>
      <div class="ra">
        <button class="ghost-btn wide" data-brestore="${esc(b.file)}">${t("Восстановить")}</button>
        <button class="icon-btn danger" data-bdelete="${esc(b.file)}" title="${t("Удалить")}"><svg viewBox="0 0 24 24"><path d="M5 7h14M10 11v6M14 11v6M6 7l1 12a2 2 0 0 0 2 2h6a2 2 0 0 0 2-2l1-12M9 7V4h6v3"/></svg></button>
      </div>
    </div>`).join("") : `<div class="empty">${t("Резервных копий нет.")}</div>`;
}

/* ── серверы ── */
async function loadServers() {
  const res = await call("list_servers", S.inst.pid);
  S.inst.servers = res?.servers || [];
  $("#cnt-servers").textContent = S.inst.servers.length || "";
  renderServers();
  S.inst.servers.forEach(async (s, i) => {
    const st = await call("ping_server", s.ip);
    const row = $(`#srv-${i}`);
    if (!row || !st) return;
    row.querySelector(".ping").innerHTML = st.online
      ? `<span class="status-dot on"></span>${st.players}/${st.max} · ${st.ping} ${t("мс")}`
      : `<span class="status-dot off"></span>${t("недоступен")}`;
    if (st.online) {
      row.querySelector(".motd").textContent = st.motd || st.version;
      if (st.icon) row.querySelector(".ri").outerHTML = `<img class="ri" src="${esc(st.icon)}">`;
    }
  });
}

function renderServers() {
  $("#serverList").innerHTML = S.inst.servers.length ? S.inst.servers.map((s, i) => `
    <div class="row" id="srv-${i}">
      ${s.icon ? `<img class="ri" src="data:image/png;base64,${esc(s.icon)}">` : `<div class="ri">${blockSVG("stone")}</div>`}
      <div class="rt">
        <div class="t">${esc(s.name)} <span class="muted small">${esc(s.ip)}</span></div>
        <div class="motd">…</div>
      </div>
      <div class="ping"><span class="status-dot"></span>…</div>
      <div class="ra">
        <button class="primary-btn" data-splay="${i}">${t("Играть")}</button>
        <button class="icon-btn" data-sup="${i}" title="${t("Выше")}" ${i === 0 ? "disabled" : ""}><svg viewBox="0 0 24 24"><path d="M6 15l6-6 6 6"/></svg></button>
        <button class="icon-btn" data-sedit="${i}" title="${t("Изменить")}"><svg viewBox="0 0 24 24"><path d="M4 20h4L19 9l-4-4L4 16z"/></svg></button>
        <button class="icon-btn danger" data-sdel="${i}" title="${t("Удалить")}"><svg viewBox="0 0 24 24"><path d="M5 7h14M10 11v6M14 11v6M6 7l1 12a2 2 0 0 0 2 2h6a2 2 0 0 0 2-2l1-12M9 7V4h6v3"/></svg></button>
      </div>
    </div>`).join("") : `<div class="empty">${t("Серверов пока нет.")}</div>`;
}

function editServer(i) {
  const s = S.inst.servers[i] || { name: "", ip: "" };
  $("#svTitle").textContent = i >= 0 ? t("Изменить сервер") : t("Добавить сервер");
  $("#svName").value = s.name; $("#svAddr").value = s.ip;
  $("#svSave").onclick = async () => {
    const res = await call("save_server", S.inst.pid, i, $("#svName").value, $("#svAddr").value);
    if (!res) return;
    if (!res.ok) return toast(res.error, "error");
    closeModal("#serverModal");
    loadServers();
  };
  openModal("#serverModal");
  setTimeout(() => $(i >= 0 ? "#svName" : "#svAddr").focus(), 50);
}

/* ── скриншоты ── */
let shotObserver = null;
async function loadShots() {
  const res = await call("list_screenshots", S.inst.pid);
  S.inst.shots = res?.items || [];
  $("#cnt-screenshots").textContent = S.inst.shots.length || "";
  $("#shotGrid").innerHTML = S.inst.shots.length ? S.inst.shots.map((s, i) => `<div class="shot" data-shot="${i}"><img alt=""></div>`).join("")
    : `<div class="empty">${t("Скриншотов пока нет.")}</div>`;
  shotObserver?.disconnect();
  shotObserver = new IntersectionObserver((entries) => entries.forEach(async (e) => {
    if (!e.isIntersecting) return;
    shotObserver.unobserve(e.target);
    const s = S.inst.shots[+e.target.dataset.shot];
    const img = e.target.querySelector("img");
    img.src = await call("get_screenshot", S.inst.pid, s.file) || "";
    img.onload = () => img.classList.add("loaded");
  }), { root: $("#page-instance"), rootMargin: "200px" });
  $$("#shotGrid .shot").forEach((el) => shotObserver.observe(el));
}

async function showShot(i) {
  const s = S.inst.shots[i];
  if (!s) return;
  S.inst.shotIndex = i;
  $("#lightbox").hidden = false;
  $("#lbName").textContent = `${s.file} · ${i + 1}/${S.inst.shots.length}`;
  const cached = $(`#shotGrid [data-shot="${i}"] img`)?.src;
  $("#lbImg").src = cached && cached.startsWith("data:") ? cached : await call("get_screenshot", S.inst.pid, s.file);
}

/* ═════════════ Каталог Modrinth ═════════════ */
function openCatalog() {
  const sel = $("#catTarget");
  const cur = S.cat.pid || S.inst.pid || S.state.selected;
  sel.innerHTML = profiles().map((p) => `<option value="${p.id}">${esc(p.name)} — ${esc(versionLabel(p))} · ${LOADER_NAMES[p.loader]}</option>`).join("");
  sel.value = profile(cur) ? cur : profiles()[0]?.id;
  S.cat.pid = sel.value;
  const k = S.cat.kind;
  $$("#catKinds button").forEach((b) => b.classList.toggle("on", b.dataset.kind === k));
  $("#catTargetWrap").style.visibility = k === "modpack" ? "hidden" : "visible";
  $("#catFilterWrap").style.visibility = ["modpack", "servers"].includes(k) ? "hidden" : "visible";
  $(".search-box").style.visibility = k === "servers" ? "hidden" : "visible";
  $("#catSort").hidden = k === "servers";
  $("#catCategory").hidden = k !== "map";
  $("#srvCats").hidden = k !== "servers";
  $("#mapsNoKey").hidden = !(k === "map" && !S.state.maps_available);
  $("#catMore").hidden = true;
  $("#catQuery").dataset.i18nPh = k === "map" ? "Поиск карт" : "Поиск на Modrinth";
  $("#catQuery").placeholder = t($("#catQuery").dataset.i18nPh);
  if (k === "servers") { loadServerCatalog(); return; }
  if (k === "map") {
    if (!S.state.maps_available) { $("#catList").innerHTML = ""; return; }
    loadMapCategories();
  }
  if (!S.cat.hits.length || S.cat.dirty) searchCatalog(true);
}

async function refreshInstalled() {
  S.cat.installed = new Set(S.cat.pid ? (await call("content_projects", S.cat.pid)) || [] : []);
}

let searchSeq = 0;
async function searchCatalog(reset) {
  const seq = ++searchSeq;
  S.cat.dirty = false;
  if (reset) {
    S.cat.offset = 0; S.cat.hits = [];
    $("#catList").innerHTML = `<div class="skeleton"></div>`.repeat(5);
    await refreshInstalled();
  }
  S.cat.loading = true;
  const res = await call("modrinth_search", { query: S.cat.query, kind: S.cat.kind, sort: S.cat.sort, offset: S.cat.offset, limit: 24, pid: S.cat.pid, filter: S.cat.filter, category: S.cat.category || null });
  S.cat.loading = false;
  if (seq !== searchSeq || !res) return;
  if (!res.ok) { $("#catList").innerHTML = `<div class="empty">${esc(res.error)}</div>`; return; }
  S.cat.hits = S.cat.hits.concat(res.hits);
  S.cat.total = res.total;
  S.cat.offset = S.cat.hits.length;
  renderCatalog();
}

function renderCatalog() {
  const p = profile(S.cat.pid);
  const needLoader = S.cat.kind === "mod" && p?.loader === "vanilla";
  $("#catList").innerHTML = (needLoader ? `<div class="notice"><span>${t("Для модов нужна сборка с загрузчиком (Fabric, Forge, Quilt или NeoForge).")}</span></div>` : "") +
    (S.cat.hits.length ? S.cat.hits.map((h) => `
    <div class="proj" data-proj="${esc(h.id)}">
      ${imgIcon(h.icon, h.title, "pi")}
      <div class="pb">
        <div class="pt">${esc(h.title)}<small>${t("от {author}", { author: esc(h.author) })}</small></div>
        <div class="pd">${esc(h.description)}</div>
        <div class="pm">
          <span>⬇ ${fmtNum(h.downloads)}</span>${h.kind === "map" ? "" : `<span>♥ ${fmtNum(h.follows)}</span>`}
          ${(h.versions || []).map((v) => `<span class="tag-chip">${esc(v)}</span>`).join("")}
          ${h.categories.slice(0, 4).map((c) => `<span class="tag-chip">${esc(c)}</span>`).join("")}
        </div>
      </div>
      <div class="pa">
        ${S.cat.installed.has(h.id) && S.cat.kind !== "modpack"
          ? `<span class="installed-badge">✓ ${t("Установлено")}</span>`
          : `<button class="primary-btn" data-install="${esc(h.id)}" ${needLoader ? "disabled" : ""}>${S.cat.kind === "modpack" ? t("Создать сборку") : t("Установить")}</button>`}
      </div>
    </div>`).join("") : `<div class="empty">${t("Ничего не найдено")}</div>`);
  $("#catMore").hidden = S.cat.hits.length >= S.cat.total;
}

async function installProject(projectId, versionId = null) {
  if (S.cat.kind === "modpack") {
    const ok = await confirmBox({ title: t("Установить модпак?"), text: t("Будет создана новая сборка, моды скачаются автоматически."), ok: t("Установить") });
    if (!ok.ok) return;
    runTask(call("modrinth_install_modpack", projectId, versionId));
    return;
  }
  runTask(call("modrinth_install", S.cat.pid, projectId, S.cat.kind, versionId));
}

async function openProject(projectId) {
  openModal("#projectModal");
  $("#prjTitle").textContent = "…"; $("#prjDesc").textContent = ""; $("#prjGallery").innerHTML = ""; $("#prjLinks").innerHTML = "";
  $("#prjVersions").innerHTML = `<div class="skeleton"></div>`; $("#prjMeta").textContent = ""; $("#prjIcon").src = "";
  const res = await call("modrinth_project", projectId, S.cat.kind === "modpack" ? null : S.cat.pid, S.cat.kind);
  if (!res) return;
  if (!res.ok) { $("#prjVersions").innerHTML = `<div class="empty">${esc(res.error)}</div>`; return; }
  const p = res.project;
  $("#prjTitle").textContent = p.title;
  $("#prjIcon").src = p.icon || blockDataURL("stone");
  $("#prjMeta").textContent = `⬇ ${fmtNum(p.downloads)} · ♥ ${fmtNum(p.follows)} · ${p.categories.join(", ")}`;
  $("#prjDesc").textContent = p.description;
  $("#prjGallery").innerHTML = p.gallery.map((g) => `<img src="${esc(g)}" loading="lazy">`).join("");
  const linkNames = { source_url: t("Исходный код"), wiki_url: t("Вики"), issues_url: t("Сообщить об ошибке"), discord_url: "Discord", website_url: "CurseForge" };
  $("#prjLinks").innerHTML = (p.kind === "map" ? [] : [`<button class="ghost-btn wide" data-url="https://modrinth.com/${esc(p.kind)}/${esc(p.slug)}">Modrinth ↗</button>`])
    .concat(Object.entries(p.links).map(([k, u]) => `<button class="ghost-btn wide" data-url="${esc(u)}">${linkNames[k]} ↗</button>`)).join("");
  $("#prjVersions").innerHTML = res.versions.length ? res.versions.map((v) => `
    <div class="row">
      <div class="rt">
        <div class="t">${esc(v.name || v.number)} ${v.type !== "release" ? `<span class="tag-chip">${esc(v.type)}</span>` : ""}</div>
        <div class="s">${esc(v.games.join(", "))} · ${esc(v.loaders.join(", "))} · ${fmtDate(v.date)}</div>
      </div>
      <div class="ra"><button class="ghost-btn wide" data-vinstall="${esc(v.id)}" data-vproj="${esc(p.id)}">${t("Установить")}</button></div>
    </div>`).join("") : `<div class="empty">${t("Нет версий для этой сборки (версия Minecraft или загрузчик не подходят).")}</div>`;
}

/* ═════════════ Друзья ═════════════ */
function friendStatus(f) {
  if (!f.online) return { cls: "", text: t("Не в сети") + (f.t ? " · " + timeAgo(f.t) : "") };
  if (f.state === "playing") {
    const where = f.server ? t("на сервере {server}", { server: f.server }) : `Minecraft ${f.mc} · ${f.loader}`;
    return { cls: "playing", text: t("Играет: {name}", { name: f.instance }) + " — " + where };
  }
  return { cls: "", text: t("В лаунчере") };
}

function renderFriends() {
  const fr = S.state.friends || { code: "", friends: [] };
  const inGroup = !!fr.code;
  $("#friendsSetup").hidden = inGroup;
  $("#friendsGroup").hidden = !inGroup;
  const online = (fr.friends || []).filter((f) => f.online).length;
  $("#friendsBadge").hidden = !online;
  $("#friendsBadge").textContent = online;
  if (!inGroup) return;
  $("#friendsCodeShow").textContent = fr.code;
  if (document.activeElement !== $("#friendsNick")) $("#friendsNick").value = S.state.settings.friends_nick || "";
  $("#friendsShare").checked = S.state.settings.friends_share_server !== false;
  const list = fr.friends || [];
  $("#friendsList").innerHTML = list.length ? list.map((f) => {
    const st = friendStatus(f);
    return `<div class="row ${f.online ? "" : "offline"}">
      <img class="ri round" src="https://mc-heads.net/avatar/${encodeURIComponent(f.nick)}/64" onerror="this.onerror=null;this.src='${blockDataURL("grass")}'">
      <div class="rt"><div class="t">${esc(f.nick)}</div><div class="friend-status ${st.cls}">${esc(st.text)}</div></div>
      <div class="ra">${f.online && f.state === "playing" && f.server ? `<button class="primary-btn" data-fjoin="${esc(f.id)}">${t("Присоединиться")}</button>` : ""}</div>
    </div>`;
  }).join("") : `<div class="empty">${t("Пока никого нет. Отправьте друзьям код — они появятся здесь, как только откроют лаунчер.")}</div>`;
}

async function joinFriend(fid) {
  const f = (S.state.friends.friends || []).find((x) => x.id === fid);
  if (!f) return;
  if (!activeAccount()) return openModal("#accountModal");
  const loaderId = Object.keys(LOADER_NAMES).find((k) => LOADER_NAMES[k] === f.loader) || "vanilla";
  const same = profiles().find((p) => (p.resolved_mc || p.mc_version) === f.mc && p.loader === loaderId)
    || profiles().find((p) => (p.resolved_mc || p.mc_version) === f.mc);
  let pid = same?.id;
  if (!pid) {
    const ans = await confirmBox({ title: t("Нет подходящей сборки"), text: t("Друг играет на Minecraft {mc} ({loader}). Создать такую сборку?", { mc: f.mc, loader: f.loader }), ok: t("Создать") });
    if (!ans.ok) return;
    const r = await call("save_profile", { name: `${f.loader} ${f.mc}`, mc_version: f.mc, loader: loaderId, icon: "emerald" });
    if (!r?.ok) return toast(r?.error || "", "error");
    Object.assign(S.state, { profiles: r.profiles, selected: r.selected });
    renderHome(); renderProfiles();
    pid = r.profile.id;
  }
  const res = await call("play_server", pid, f.server);
  if (res && !res.ok) toast(res.error, "error");
  else showPage("home");
}

/* ═════════════ Шаблоны ═════════════ */
function openTemplates() {
  $("#templateList").innerHTML = (S.state.templates || []).map((tp) => `
    <button class="tpl" data-tpl="${tp.id}">
      <div class="block-icon">${blockSVG(tp.icon)}</div>
      <div class="t">${esc(t(tp.name))}</div>
      <div class="d">${esc(t(tp.desc))}</div>
      <div class="n">Fabric · ${t("модов: {n}", { n: tp.count })}</div>
    </button>`).join("");
  openModal("#templatesModal");
}

/* ── карты: категории ── */
async function loadMapCategories() {
  if (S.mapCats) return;
  const r = await call("map_categories");
  if (!r?.ok) return;
  S.mapCats = r.categories;
  $("#catCategory").innerHTML = `<option value="">${t("Все категории")}</option>` + r.categories.map((c) => `<option value="${c.id}">${esc(c.name)}</option>`).join("");
}

/* ── каталог серверов ── */
async function loadServerCatalog() {
  $("#catList").innerHTML = `<div class="skeleton"></div>`.repeat(4);
  const r = await call("server_catalog");
  if (!r) return;
  if (!r.ok) { $("#catList").innerHTML = `<div class="empty">${esc(r.error)}</div>`; return; }
  S.srv = { list: r.servers, cat: S.srv?.cat || "", status: S.srv?.status || {} };
  const cats = [...new Set(r.servers.map((x) => x.category).filter(Boolean))];
  $("#srvCats").innerHTML = [`<span class="chip ${S.srv.cat ? "" : "on"}" data-scat="">${t("Все")}</span>`]
    .concat(cats.map((c) => `<span class="chip ${S.srv.cat === c ? "on" : ""}" data-scat="${esc(c)}">${esc(t(SRV_CATS[c] || c))}</span>`)).join("");
  renderServerCatalog();
  r.servers.forEach(async (x) => {
    const st = await call("ping_server", x.ip);
    if (!st) return;
    S.srv.status[x.ip] = st;
    const el = $(`[data-srvcard="${CSS.escape(x.ip)}"]`);
    if (el) el.outerHTML = serverCard(x);
  });
}

function serverCard(x) {
  const st = S.srv.status[x.ip];
  const online = st ? (st.online ? `<span class="srv-online">● ${fmtNum(st.players)} ${t("онлайн")}</span> · ${st.ping} ${t("мс")}` : `<span class="srv-off">● ${t("недоступен")}</span>`) : "…";
  return `<div class="proj srv-card" data-srvcard="${esc(x.ip)}">
    ${st?.icon ? `<img class="pi" src="${esc(st.icon)}">` : `<div class="pi">${blockSVG("stone")}</div>`}
    <div class="pb">
      <div class="pt">${esc(x.name)}<small>${esc(x.ip)}</small></div>
      <div class="pd">${esc(x.desc)}</div>
      ${st?.motd ? `<div class="motd-line">${esc(st.motd)}</div>` : ""}
      <div class="pm"><span>${online}</span><span class="tag-chip">${esc(t(SRV_CATS[x.category] || x.category))}</span>${x.lang ? `<span class="tag-chip">${esc(x.lang.toUpperCase())}</span>` : ""}${st?.version ? `<span class="tag-chip">${esc(st.version.slice(0, 30))}</span>` : ""}</div>
    </div>
    <div class="pa"><div class="row-gap">
      <button class="ghost-btn wide" data-srvadd="${esc(x.ip)}" data-srvname="${esc(x.name)}">${t("+ В список")}</button>
      <button class="primary-btn" data-srvplay="${esc(x.ip)}">${t("Играть")}</button>
    </div></div>
  </div>`;
}

function renderServerCatalog() {
  const list = S.srv.list.filter((x) => !S.srv.cat || x.category === S.srv.cat);
  $("#catList").innerHTML = list.map(serverCard).join("") || `<div class="empty">${t("Ничего не найдено")}</div>`;
}

/* ── настройки игры ── */
async function loadOptions() {
  const sel = $("#optLang");
  if (!sel.options.length) sel.innerHTML = GAME_LANGS.map(([c, n]) => `<option value="${c}">${n}</option>`).join("");
  const r = await call("get_game_options", S.inst.pid);
  if (!r?.ok) return r && toast(r.error, "error");
  const o = r.options;
  if (!o.exists) {
    const map = { ru: "ru_ru", en: "en_us", de: "de_de", fr: "fr_fr", es: "es_es", it: "it_it", pt: "pt_br", pl: "pl_pl", tr: "tr_tr", uk: "uk_ua", be: "be_by", kk: "kk_kz", zh: "zh_cn", ja: "ja_jp", ko: "ko_kr", vi: "vi_vn", id: "id_id" };
    o.lang = map[LANG] || "en_us";
  }
  $$("#tab-options [data-opt]").forEach((el) => {
    const v = o[el.dataset.opt];
    if (el.type === "checkbox") el.checked = !!v; else el.value = v;
    if (el.type === "range") { setRangeFill(el); updateOptOut(el); }
  });
}
function updateOptOut(el) {
  const out = $(`#tab-options [data-out="${el.dataset.opt}"]`);
  if (!out) return;
  const v = +el.value, id = el.dataset.opt;
  out.textContent = id === "maxFps" && v >= 260 ? "∞" : id === "fov" ? `${v}°` : ["brightness", "volumeMaster", "volumeMusic", "mouseSensitivity"].includes(id) ? `${v}%` : v;
}
async function saveOptions() {
  const data = {};
  $$("#tab-options [data-opt]").forEach((el) => { data[el.dataset.opt] = el.type === "checkbox" ? el.checked : el.tagName === "SELECT" && el.id !== "optLang" ? +el.value : el.type === "range" ? +el.value : el.value; });
  const r = await call("save_game_options", S.inst.pid, data);
  if (!r) return;
  if (!r.ok) return toast(r.error, "error");
  toast(t("Настройки игры сохранены"), "success");
}

/* ── перенос из Minecraft Launcher ── */
async function openMigrate(pid) {
  const s = await call("migrate_scan");
  if (!s) return;
  if (!s.found) return toast(t("Папка официального лаунчера не найдена: {path}", { path: s.path }), "error");
  $("#migPath").textContent = s.path;
  const parts = [["saves", t("Миры"), s.saves], ["resourcepacks", t("Ресурспаки"), s.resourcepacks], ["shaderpacks", t("Шейдеры"), s.shaderpacks],
    ["servers", t("Серверы"), s.servers ? 1 : 0], ["options", t("Настройки игры"), s.options ? 1 : 0]];
  $("#migParts").innerHTML = parts.map(([id, name, n]) => `<label class="toggle"><input type="checkbox" data-mig="${id}" ${n ? "checked" : "disabled"}><span class="track"></span><span>${name}${typeof n === "number" && !["servers", "options"].includes(id) ? ` (${n})` : ""}</span></label>`).join("");
  $("#migRun").onclick = () => {
    const sel = $$("#migParts [data-mig]:checked").map((x) => x.dataset.mig);
    closeModal("#migrateModal");
    if (sel.length) runTask(call("migrate_run", pid, sel));
  };
  openModal("#migrateModal");
}

/* ═════════════ Новости ═════════════ */
async function loadNews(force) {
  if (S.newsLoaded && !force) return renderNews();
  const res = await call("get_news", S.state.settings.news_snapshots);
  if (!res) return;
  if (!res.ok) {
    $("#newsGrid").innerHTML = `<div class="empty">${esc(res.error)}</div>`;
    $("#homeNews").innerHTML = `<div class="empty">${t("Новости недоступны без интернета.")}</div>`;
    return;
  }
  S.news = res.items; S.newsLoaded = true;
  renderNews();
}

function newsCard(n) {
  return `<button class="news-card" data-news="${esc(n.id)}">
    <div class="nimg-wrap" data-ver="${esc(n.version)}">${n.image ? `<img class="nimg" src="${esc(n.image)}" loading="lazy" onerror="this.remove()">` : ""}</div>
    <div class="nb">
      <div class="nd">${n.type === "snapshot" ? `<span class="badge-snap">${t("Снапшот")}</span>` : ""}${fmtDate(n.date)}</div>
      <div class="nt">${esc(n.title)}</div>
      <div class="ns">${esc(n.short)}</div>
    </div></button>`;
}
function renderNews() {
  $("#newsGrid").innerHTML = S.news.map(newsCard).join("") || `<div class="empty">${t("Новостей нет.")}</div>`;
  $("#homeNews").innerHTML = S.news.slice(0, 3).map(newsCard).join("");
}

function sanitize(html) {
  const doc = new DOMParser().parseFromString(html, "text/html");
  doc.querySelectorAll("script,style,iframe,object,embed,link,meta,form,input,button").forEach((el) => el.remove());
  doc.querySelectorAll("*").forEach((el) => {
    [...el.attributes].forEach((a) => {
      if (a.name.startsWith("on") || (["href", "src"].includes(a.name) && /^\s*javascript:/i.test(a.value))) el.removeAttribute(a.name);
    });
    if (el.tagName === "IMG" && el.getAttribute("src")?.startsWith("/")) el.src = "https://launchercontent.mojang.com" + el.getAttribute("src");
  });
  return doc.body.innerHTML;
}

async function openArticle(id) {
  const n = S.news.find((x) => x.id === id);
  $("#artTitle").textContent = n ? n.title : "";
  $("#artBody").innerHTML = `<div class="skeleton"></div>`;
  openModal("#articleModal");
  const res = await call("get_news_body", id);
  if (!res) return;
  $("#artBody").innerHTML = res.ok ? (n?.image ? `<img src="${esc(n.image)}">` : "") + sanitize(res.html) : `<div class="empty">${esc(res.error)}</div>`;
}

/* ═════════════ Скин ═════════════ */
async function loadSkin() {
  const acc = activeAccount();
  const logged = !!acc && !acc.offline;
  const gp = $("#skinGuest p");
  gp.dataset.ru = acc?.offline ? "Скин и плащ можно менять только на лицензионном аккаунте." : "Войдите в аккаунт Microsoft, чтобы менять скин и плащ.";
  gp.textContent = t(gp.dataset.ru);
  $(".skin-layout").hidden = !logged;
  $("#skinGuest").hidden = logged;
  if (!logged) return;
  const res = await call("skin_profile");
  if (!res) return;
  if (!res.ok) toast(res.error, "error");
  if (res.profile) await applySkinProfile(res.profile);
  renderSkinLib(res.library || []);
}

async function applySkinProfile(p) {
  S.skin.profile = p;
  S.skin.img = await loadImage(p.skin);
  const activeCape = p.capes.find((c) => c.active);
  S.skin.capeImg = activeCape ? await loadImage(activeCape.texture) : null;
  S.skin.model = p.variant === "slim" ? "slim" : "classic";
  $$("#skinModel button").forEach((b) => b.classList.toggle("on", b.dataset.v === S.skin.model));
  $("#skinVariant").textContent = S.skin.model === "slim" ? t("Тонкие руки") : t("Классическая модель");
  redrawSkin();
  const capes = $("#capeList");
  capes.innerHTML = `<button class="cape ${activeCape ? "" : "on"}" data-cape=""><div class="none">∅</div>${t("Без плаща")}</button>` +
    p.capes.map((c) => `<button class="cape ${c.active ? "on" : ""}" data-cape="${esc(c.id)}"><canvas width="40" height="64" data-capetex="${esc(c.id)}"></canvas>${esc(c.alias)}</button>`).join("");
  if (!p.capes.length) capes.innerHTML += `<span class="muted small">${t("На аккаунте нет плащей.")}</span>`;
  for (const c of p.capes) drawCapeThumb($(`[data-capetex="${CSS.escape(c.id)}"]`), await loadImage(c.texture));
}

function redrawSkin() {
  drawSkin($("#skinCanvas"), S.skin.img, { slim: S.skin.model === "slim", back: S.skin.side === "back", cape: S.skin.capeImg });
}

async function renderSkinLib(lib) {
  $("#skinLib").innerHTML = lib.length ? lib.map((s) => `
    <div class="lib-item" data-skin="${esc(s.id)}" title="${t("Применить")}">
      <button class="del" data-skindel="${esc(s.id)}">×</button>
      <canvas width="48" height="96" data-skintex="${esc(s.id)}"></canvas>
      <div class="n">${esc(s.name)}</div>
    </div>`).join("") : `<span class="muted small">${t("Здесь появятся загруженные скины — для быстрого переключения.")}</span>`;
  for (const s of lib) drawSkin($(`[data-skintex="${CSS.escape(s.id)}"]`), await loadImage(s.data), { slim: s.variant === "slim" });
}

async function skinAction(promise, okText) {
  const res = await promise;
  if (!res || res.cancelled) return;
  if (!res.ok) return toast(res.error, "error");
  if (res.profile) await applySkinProfile(res.profile);
  if (res.library) renderSkinLib(res.library);
  if (okText) toast(okText, "success");
}

/* ═════════════ Настройки ═════════════ */
function renderSettings() {
  const st = S.state.settings;
  const ram = $("#setRam");
  ram.max = ramMax();
  ram.value = Math.min(st.ram_mb, ram.max);
  $("#setRamVal").textContent = gb(+ram.value);
  setRangeFill(ram);
  $("#setRamHint").textContent = t("В компьютере {n} ГБ. Для ванили хватит 2–4 ГБ, для больших модпаков — 6–8 ГБ.", { n: gb(S.state.total_ram_mb) });
  $("#setJava").value = st.java_path || "";
  $("#setJvm").value = st.jvm_args || "";
  $("#setWidth").value = st.width || 1280;
  $("#setHeight").value = st.height || 720;
  $("#setSnapshots").checked = !!st.show_snapshots;
  $("#setCloseOnLaunch").checked = !!st.close_on_launch;
  $("#setCheckUpdates").checked = st.check_updates !== false;
  $("#setDiscord").checked = st.discord_rpc !== false;
  $("#setDiscord").disabled = !S.state.discord_available;
  $("#discordHint").hidden = !!S.state.discord_available;
  $("#setAutoBackup").checked = st.auto_backup !== false;
  $("#setBackupKeep").value = st.auto_backup_keep || 5;
  $("#setLang").value = st.language || "ru";
  $("#newsSnapshots").checked = !!st.news_snapshots;
  $("#setAccent").innerHTML = Object.entries(ACCENTS).map(([k, c]) => `<button data-accent="${k}" class="${(st.accent || "ember") === k ? "on" : ""}" style="background:${c}" title="${k}"></button>`).join("");
  $("#aboutName").textContent = S.state.app.name;
  $("#aboutVersion").textContent = "v" + S.state.app.version;
  $("#aboutDir").textContent = S.state.app.data_dir;
  $("#updateRepoInfo").textContent = S.state.app.update_repo
    ? t("Источник: github.com/{repo}", { repo: S.state.app.update_repo })
    : t("Репозиторий обновлений не настроен (см. README).");
}

async function loadStorage() {
  $("#storageBox").innerHTML = `<div class="skeleton" style="height:60px"></div>`;
  const st = await call("get_storage");
  if (!st) return;
  const colors = { versions: "var(--accent)", libraries: "#5aa9ff", assets: "#a78bfa", runtime: "#3ddc84", instances: "#f5c26b" };
  const names = { versions: t("Версии"), libraries: t("Библиотеки"), assets: t("Ресурсы игры"), runtime: "Java", instances: t("Сборки") };
  const total = Object.values(st.sections).reduce((a, b) => a + b, 0) || 1;
  $("#storageBox").innerHTML = `
    <div class="bars">${Object.entries(st.sections).map(([k, v]) => `<div style="width:${(v / total) * 100}%;background:${colors[k]}"></div>`).join("")}</div>
    <div class="legend">${Object.entries(st.sections).map(([k, v]) => `<span><i style="background:${colors[k]}"></i>${names[k]}: ${bytes(v)}</span>`).join("")}</div>
    <div class="list compact">${st.versions.map((v) => `
      <div class="row">
        <div class="rt"><div class="t">${esc(v.id)}</div><div class="s">${bytes(v.size)} · ${v.used ? t("используется") : t("не используется")}</div></div>
        <div class="ra">${v.used ? "" : `<button class="icon-btn danger" data-vdel="${esc(v.id)}" title="${t("Удалить")}"><svg viewBox="0 0 24 24"><path d="M5 7h14M10 11v6M14 11v6M6 7l1 12a2 2 0 0 0 2 2h6a2 2 0 0 0 2-2l1-12M9 7V4h6v3"/></svg></button>`}</div>
      </div>`).join("") || `<div class="empty">${t("Версий ещё нет.")}</div>`}</div>`;
}

let saveTimer = null;
function queueSettingsSave(extra = {}) {
  clearTimeout(saveTimer);
  const data = {
    ram_mb: +$("#setRam").value, java_path: $("#setJava").value.trim(), jvm_args: $("#setJvm").value.trim(),
    width: Math.max(640, +$("#setWidth").value || 1280), height: Math.max(480, +$("#setHeight").value || 720),
    show_snapshots: $("#setSnapshots").checked, close_on_launch: $("#setCloseOnLaunch").checked,
    check_updates: $("#setCheckUpdates").checked, language: $("#setLang").value, news_snapshots: $("#newsSnapshots").checked,
    discord_rpc: $("#setDiscord").checked, auto_backup: $("#setAutoBackup").checked,
    auto_backup_keep: Math.min(50, Math.max(1, +$("#setBackupKeep").value || 5)),
    ...extra,
  };
  saveTimer = setTimeout(async () => {
    const res = await call("save_settings", data);
    if (!res) return;
    const langChanged = (res.language || "ru") !== LANG;
    S.state.settings = res;
    if (langChanged) { LANG = res.language; renderAll(); if (S.newsLoaded) renderNews(); if (S.page === "instance") setInstTab(S.inst.tab); }
    else { applyAccent(); renderHome(); renderProfiles(); renderSettings(); }
  }, 300);
}

/* ═════════════ Обновление лаунчера ═════════════ */
function renderUpdate() {
  const u = S.state.update;
  const show = !!u && !S.updateHidden;
  $("#updateBar").hidden = !show;
  document.body.classList.toggle("has-update", show);
  if (u) {
    $("#updateText").textContent = t("Доступна новая версия лаунчера: {v}", { v: u.version });
    $("#updateInstall").querySelector("span").textContent = u.can_install ? t("Обновить") : t("Скачать");
  }
}

/* ═════════════ Прогресс, задачи, журнал ═════════════ */
function setProgress(p) {
  Object.assign(S.progress, p);
  const { status, progress, maximum } = S.progress;
  $("#statusText").textContent = status || t("Готово");
  const bar = $(".progress");
  if (S.busy && !(maximum > 0)) {
    bar.classList.add("indeterminate"); $("#statusPct").textContent = "";
  } else {
    bar.classList.remove("indeterminate");
    const pct = maximum > 0 ? Math.min(100, (progress / maximum) * 100) : 0;
    $("#progressFill").style.width = `${pct}%`;
    $("#statusPct").textContent = maximum > 0 ? `${Math.round(pct)}%` : "";
  }
  $("#cancelBtn").hidden = !S.busy;
  renderPlayButton();
}

async function runTask(promise) {
  const res = await promise;
  if (!res) return;
  if (res.ok === false) toast(res.error, "error");
  else if (!res.cancelled && !res.opened) { S.busy = true; setProgress({ status: t("Подождите…"), progress: 0, maximum: 0 }); }
}

function appendLog(lines) {
  const box = $("#console");
  const stick = box.scrollTop + box.clientHeight >= box.scrollHeight - 30;
  const q = $("#logFilter").value.trim().toLowerCase();
  const frag = document.createDocumentFragment();
  for (const line of lines) {
    const span = document.createElement("span");
    if (/^\[(Лаунчер|Launcher)\]/.test(line)) span.className = "l-launcher";
    else if (/\b(ERROR|FATAL|Exception)\b/.test(line)) span.className = "l-err";
    else if (/\bWARN\b/.test(line)) span.className = "l-warn";
    span.textContent = line + "\n";
    if (q && !line.toLowerCase().includes(q)) span.hidden = true;
    frag.appendChild(span);
  }
  box.appendChild(frag);
  S.logLines += lines.length;
  while (S.logLines > 5000 && box.firstChild) { box.firstChild.remove(); S.logLines--; }
  if (stick) box.scrollTop = box.scrollHeight;
}

async function shareLog(text) {
  toast(t("Загружаем журнал на mclo.gs…"));
  const res = await call("share_log", text || "");
  if (!res) return;
  if (!res.ok) return toast(res.error, "error");
  try { await navigator.clipboard.writeText(res.url); } catch { /* буфер недоступен */ }
  toast(t("Ссылка скопирована: {url}", { url: res.url }), "success");
  call("open_url", res.url);
}

/* ═════════════ События из Python ═════════════ */
const handlers = {
  progress: (p) => setProgress(p),
  log: (lines) => appendLog(lines),
  toast: ({ text, kind }) => toast(text, kind),
  accounts: (a) => { S.state.accounts = a; renderAccount(); renderPlayButton(); if (S.page === "skin") loadSkin(); },
  friends: (f) => { S.state.friends = f; renderFriends(); },
  profiles: (p) => { Object.assign(S.state, p); renderHome(); renderProfiles(); if (S.page === "instance") renderInstanceHead(); },
  update: (u) => { S.state.update = u; renderUpdate(); },
  login: ({ stage }) => {
    const btn = $("#msLoginBtn");
    if (stage === "working") { $("#msLoginLabel").textContent = t("Проверяем лицензию…"); btn.disabled = true; return; }
    btn.disabled = false;
    $("#msLoginLabel").textContent = t("Войти через Microsoft");
    if (stage === "done") closeModal("#accountModal");
  },
  task: ({ stage, label, result }) => {
    if (stage === "start") { S.busy = true; S.task = label; setProgress({}); return; }
    S.busy = false; S.task = "";
    setProgress({});
    if (stage !== "done") return;
    if (label === "content") {
      S.cat.dirty = true;
      if (S.page === "catalog") refreshInstalled().then(renderCatalog);
      if (S.page === "instance" && result?.pid === S.inst.pid) loadContent();
      if (!$("#projectModal").hidden) closeModal("#projectModal");
    }
    if (["modpack", "import"].includes(label) && result?.pid) { closeModal("#projectModal"); openInstance(result.pid, "mod"); }
    if (label === "worlds" && S.page === "instance") loadWorlds();
  },
  game: ({ stage, profile: pid }) => {
    if (stage === "preparing") { S.busy = true; }
    if (stage === "running") { S.running = pid; }
    if (stage === "stopped") { S.running = null; setProgress({ status: t("Готово"), progress: 0, maximum: 0 }); }
    setProgress({});
    renderProfiles();
  },
  crash: (info) => {
    S.crash = info;
    $("#crashDesc").textContent = info.description ? t("Причина: {d}", { d: info.description }) + ` · ${t("код")} ${info.code}` : `${t("Код завершения")}: ${info.code}`;
    $("#crashHints").innerHTML = info.hints.map((h) => `<li>${esc(h)}</li>`).join("");
    $("#crashDetails").hidden = !info.details.length;
    $("#crashDetails").textContent = info.details.join("\n");
    $("#crashReport").hidden = !info.report;
    openModal("#crashModal");
  },
};
window.__emit = (ev, payload) => { try { handlers[ev]?.(payload); } catch (e) { console.error(e); } };

/* ═════════════ Действия ═════════════ */
async function refreshState() {
  S.state = await call("get_state");
  if (!S.state) return;
  LANG = S.state.settings.language || "ru";
  S.running = S.state.running;
  S.busy = S.state.busy;
  renderAll();
  setProgress({});
}

async function play(pid) {
  if (!activeAccount()) { openModal("#accountModal"); return; }
  if (S.running && S.running === pid) { showPage("logs"); return; }
  if (pid !== S.state.selected) await selectProfile(pid);
  const res = await call("play", pid);
  if (res && !res.ok) toast(res.error, "error");
}

async function selectProfile(pid) {
  const res = await call("select_profile", pid);
  if (res?.ok) { Object.assign(S.state, res); renderHome(); renderProfiles(); }
}

async function login() {
  const res = await call("login");
  if (res && !res.ok) { toast(res.error, "error"); return; }
  $("#msLoginLabel").textContent = t("Завершите вход в окне Microsoft…");
}

async function deleteProfile(p) {
  const ans = await confirmBox({
    title: t("Удалить «{name}»?", { name: p.name }),
    text: t("Сборка исчезнет из списка. Общие файлы версий останутся — их можно использовать в других сборках."),
    extra: t("Удалить также миры, моды и настройки этой сборки"),
  });
  if (!ans.ok) return;
  const res = await call("delete_profile", p.id, ans.extra);
  if (!res) return;
  if (!res.ok) { toast(res.error, "error"); return; }
  Object.assign(S.state, { profiles: res.profiles, selected: res.selected });
  closeModal("#profileModal");
  renderHome(); renderProfiles();
  if (S.page === "instance" && S.inst.pid === p.id) showPage("profiles");
  toast(t("Сборка удалена"), "success");
}

/* ── редактор сборки ── */
async function openEditor(pid = null) {
  const base = pid ? profile(pid) : null;
  S.editing = base ? { ...base } : { id: null, name: "", mc_version: LATEST, loader: "vanilla", loader_version: "", icon: "grass", ram_mb: 0, java_path: "", jvm_args: "", game_args: "" };
  const e = S.editing;
  $("#pmTitle").textContent = base ? t("Настройки сборки") : t("Новая сборка");
  $("#pmName").value = e.name;
  $("#pmJava").value = e.java_path; $("#pmJvm").value = e.jvm_args; $("#pmGameArgs").value = e.game_args || "";
  $("#pmEditOnly").hidden = !base;
  $("#pmVersionSearch").value = "";
  $("#pmSnapshots").checked = !!S.state.settings.show_snapshots;
  $(".advanced").open = false;
  $("#pmIcons").innerHTML = S.state.icons.map((ic) => `<button data-icon="${ic}" class="${ic === e.icon ? "on" : ""}" title="${ic}">${blockSVG(ic)}</button>`).join("");
  $("#pmLoader").innerHTML = S.state.loaders.map((l) => `<button data-v="${l}" class="${l === e.loader ? "on" : ""}">${LOADER_NAMES[l]}</button>`).join("");
  const ram = $("#pmRam");
  ram.max = ramMax();
  $("#pmRamDefault").checked = !e.ram_mb;
  ram.value = Math.min(e.ram_mb || S.state.settings.ram_mb, ram.max);
  ram.disabled = !e.ram_mb;
  $("#pmRamVal").textContent = gb(+ram.value);
  setRangeFill(ram);
  openModal("#profileModal");
  loadLoaderVersions();
  $("#pmVersionList").innerHTML = `<div class="empty">${t("Загрузка списка версий…")}</div>`;
  await loadVersions($("#pmSnapshots").checked);
  setTimeout(() => $("#pmName").focus(), 50);
}

async function loadVersions(snap) {
  if (S.versionsSnap !== snap || !S.versions.length) {
    const res = await call("get_versions", snap);
    if (!res) return;
    if (!res.ok) { $("#pmVersionList").innerHTML = `<div class="empty">${esc(res.error)}</div>`; return; }
    S.versions = res.versions; S.installed = res.installed || []; S.versionsSnap = snap;
  }
  renderVersionList();
}

function renderVersionList() {
  const q = $("#pmVersionSearch").value.trim().toLowerCase();
  const cur = S.editing.mc_version;
  let html = q ? "" : `<button data-ver="${LATEST}" class="${cur === LATEST ? "on" : ""}">${t("Последний")} <span class="tag ok">${t("авто")}</span></button>`;
  html += S.versions.filter((v) => !q || v.id.toLowerCase().includes(q)).slice(0, 400).map((v) => {
    const tag = S.installed.includes(v.id) ? `<span class="tag ok">${t("есть")}</span>` : v.type === "snapshot" ? `<span class="tag">${t("снапшот")}</span>` : "";
    return `<button data-ver="${esc(v.id)}" class="${v.id === cur ? "on" : ""}">${esc(v.id)} ${tag}</button>`;
  }).join("");
  $("#pmVersionList").innerHTML = html || `<div class="empty">${t("Ничего не найдено")}</div>`;
  $("#pmVersionList .on")?.scrollIntoView({ block: "nearest" });
}

let lvSeq = 0;
async function loadLoaderVersions() {
  const e = S.editing;
  const wrap = $("#pmLoaderVersionWrap"), sel = $("#pmLoaderVersion");
  if (e.loader === "vanilla" || e.mc_version === LATEST) { wrap.hidden = true; return; }
  wrap.hidden = false;
  sel.innerHTML = `<option value="">${t("Последняя (рекомендуется)")}</option>`;
  const seq = ++lvSeq;
  const res = await call("get_loader_versions", e.loader, e.mc_version);
  if (seq !== lvSeq || !res?.ok) return;
  sel.innerHTML += res.versions.map((v) => `<option value="${esc(v)}">${esc(v)}</option>`).join("");
  if (e.loader_version && !res.versions.includes(e.loader_version)) sel.innerHTML += `<option value="${esc(e.loader_version)}">${esc(e.loader_version)}</option>`;
  sel.value = e.loader_version || "";
}

async function saveEditor() {
  const e = S.editing;
  e.name = $("#pmName").value.trim() || (e.loader === "vanilla" ? `Minecraft ${versionLabel(e)}` : `${LOADER_NAMES[e.loader]} ${versionLabel(e)}`);
  e.ram_mb = $("#pmRamDefault").checked ? 0 : +$("#pmRam").value;
  e.java_path = $("#pmJava").value.trim(); e.jvm_args = $("#pmJvm").value.trim(); e.game_args = $("#pmGameArgs").value.trim();
  e.loader_version = $("#pmLoaderVersionWrap").hidden ? "" : $("#pmLoaderVersion").value;
  if (e.loader !== "vanilla" && e.mc_version === LATEST) {
    toast(t("Для {loader} выберите конкретную версию Minecraft — загрузчики выходят не сразу после релиза.", { loader: LOADER_NAMES[e.loader] }), "error");
    return;
  }
  const res = await call("save_profile", e);
  if (!res) return;
  if (!res.ok) { toast(res.error, "error"); return; }
  Object.assign(S.state, { profiles: res.profiles, selected: res.selected });
  closeModal("#profileModal");
  renderHome(); renderProfiles();
  if (S.page === "instance") renderInstanceHead();
  toast(e.id ? t("Сборка сохранена") : t("Сборка создана"), "success");
  if (!e.id) openInstance(res.profile.id, "mod");
}

/* ── окно ── */
function setWinState(st) {
  if (!st) return;
  document.body.classList.toggle("is-max", !!st.maximized && !st.fullscreen);
  document.body.classList.toggle("is-full", !!st.fullscreen);
  $("#btnMax").title = st.maximized && !st.fullscreen ? t("Свернуть в окно") : t("Развернуть");
  $("#btnFull").title = st.fullscreen ? t("Выйти из полноэкранного режима (F11)") : t("На весь экран (F11)");
}
const toggleMaximize = async () => setWinState(await call("toggle_maximize"));
const toggleFullscreen = async () => setWinState(await call("toggle_fullscreen"));

/* ═════════════ Привязка событий ═════════════ */
function bind() {
  $("#btnMin").onclick = () => call("minimize");
  $("#btnClose").onclick = () => call("close");
  $("#btnMax").onclick = toggleMaximize;
  $("#btnFull").onclick = toggleFullscreen;
  $(".titlebar").addEventListener("dblclick", (ev) => { if (!ev.target.closest(".win-controls")) toggleMaximize(); });

  $$(".nav-item").forEach((b) => (b.onclick = () => showPage(b.dataset.page)));
  $$("[data-goto]").forEach((b) => (b.onclick = () => showPage(b.dataset.goto)));
  $("#accountCard").onclick = () => openModal("#accountModal");
  $("#msLoginBtn").onclick = login;
  $("#skinLogin").onclick = () => openModal("#accountModal");
  $("#accountList").onclick = async (ev) => {
    const use = ev.target.closest("[data-use]")?.dataset.use;
    const out = ev.target.closest("[data-logout]")?.dataset.logout;
    if (use) S.state.accounts = await call("set_active_account", use);
    if (out) S.state.accounts = await call("logout", out);
    if (use || out) { renderAccount(); renderPlayButton(); }
  };

  /* главная */
  $("#playBtn").onclick = () => {
    if (S.busy) return;
    const p = selected();
    if (!activeAccount()) return openModal("#accountModal");
    if (!p) return openEditor();
    play(p.id);
  };
  $("#switchBtn").onclick = (ev) => { ev.stopPropagation(); $("#switchMenu").classList.toggle("open"); };
  $("#heroOpenBtn").onclick = () => { const p = selected(); if (p) openInstance(p.id); };
  $("#heroEditBtn").onclick = () => { const p = selected(); if (p) openEditor(p.id); };
  $("#updateHide").onclick = () => { S.updateHidden = true; renderUpdate(); };
  $("#updateNotes").onclick = () => { const u = S.state.update; if (u) { $("#artTitle").textContent = `Necher Launcher ${u.version}`; $("#artBody").textContent = u.notes || "—"; openModal("#articleModal"); } };
  $("#updateInstall").onclick = () => runTask(call("install_update"));

  /* общий делегат кликов */
  document.addEventListener("click", (ev) => {
    const el = ev.target;
    if (!el.closest(".switcher")) $("#switchMenu").classList.remove("open");
    if (!el.closest("#popMenu") && !el.closest("[data-pmenu]") && !el.closest("#instMore")) closeMenu();
    const d = (attr) => el.closest(`[data-${attr}]`)?.dataset[attr.replace(/-./g, (m) => m[1].toUpperCase())];
    let v;
    if ((v = d("select")) !== undefined) { $("#switchMenu").classList.remove("open"); selectProfile(v); return; }
    if ((v = d("open")) !== undefined) return openInstance(v);
    if ((v = d("play")) !== undefined) return play(v);
    if ((v = d("pmenu")) !== undefined) return profileMenu(el.closest("[data-pmenu]"), v);
    if (el.closest("#newCard")) return openEditor();
    if ((v = d("url")) !== undefined) return call("open_url", v);
    if ((v = d("news")) !== undefined) return openArticle(v);
    if (el.closest("[data-close]")) { el.closest(".modal-backdrop").hidden = true; return; }
  });
  $$(".modal-backdrop").forEach((m) => m.addEventListener("mousedown", (ev) => { if (ev.target === m && m.id !== "confirmModal") m.hidden = true; }));
  document.addEventListener("keydown", (ev) => {
    if (ev.key === "F11") { ev.preventDefault(); toggleFullscreen(); }
    if (ev.key === "Escape") { $$(".modal-backdrop").forEach((m) => (m.hidden = true)); $("#lightbox").hidden = true; closeMenu(); }
    if (!$("#lightbox").hidden && ev.key === "ArrowRight") showShot(S.inst.shotIndex + 1);
    if (!$("#lightbox").hidden && ev.key === "ArrowLeft") showShot(S.inst.shotIndex - 1);
    if (ev.key === "Enter" && !$("#profileModal").hidden && ev.target.id === "pmName") saveEditor();
    if (ev.key === "Enter" && !$("#serverModal").hidden && ev.target.closest("#serverModal")) $("#svSave").click();
  });

  /* сборки */
  $("#newProfileBtn").onclick = () => openEditor();
  $("#templatesBtn").onclick = openTemplates;
  $("#templateList").onclick = (ev) => {
    const b = ev.target.closest("[data-tpl]"); if (!b) return;
    closeModal("#templatesModal");
    runTask(call("create_from_template", b.dataset.tpl));
  };
  $("#contentOptimize").onclick = () => runTask(call("optimize_profile", S.inst.pid));
  ["#setDiscord", "#setAutoBackup"].forEach((s) => ($(s).onchange = () => queueSettingsSave()));
  $("#setBackupKeep").oninput = () => queueSettingsSave();

  /* офлайн-аккаунт */
  $("#offlineAdd").onclick = async () => {
    const r = await call("add_offline_account", $("#offlineNick").value);
    if (!r) return;
    if (!r.ok) return toast(r.error, "error");
    S.state.accounts = { accounts: r.accounts, active: r.active };
    $("#offlineNick").value = "";
    renderAccount(); renderPlayButton(); closeModal("#accountModal");
    toast(t("Офлайн-аккаунт добавлен: {name}", { name: r.active.name }), "success");
  };

  /* друзья */
  $("#friendsCreate").onclick = async () => { const r = await call("friends_create"); if (r?.ok) { S.state.friends = r; renderFriends(); toast(t("Группа создана — скопируйте код и отправьте друзьям"), "success"); } };
  $("#friendsJoin").onclick = async () => {
    const r = await call("friends_join", $("#friendsCode").value);
    if (!r) return;
    if (!r.ok) return toast(r.error, "error");
    S.state.friends = r; renderFriends(); toast(t("Вы в группе! Друзья появятся в списке в течение минуты."), "success");
  };
  $("#friendsCopy").onclick = async () => {
    try { await navigator.clipboard.writeText(S.state.friends.code); } catch { /* нет доступа к буферу */ }
    toast(t("Код скопирован"), "success");
  };
  $("#friendsLeave").onclick = async () => {
    const ans = await confirmBox({ title: t("Покинуть группу?"), text: t("Чтобы вернуться, понадобится код группы."), ok: t("Покинуть") });
    if (!ans.ok) return;
    const r = await call("friends_leave"); if (r) { S.state.friends = r; S.state.settings.friends_group = ""; renderFriends(); }
  };
  $("#friendsNick").oninput = () => queueSettingsSave({ friends_nick: $("#friendsNick").value.trim() });
  $("#friendsShare").onchange = () => queueSettingsSave({ friends_share_server: $("#friendsShare").checked });
  $("#friendsList").onclick = (ev) => { const b = ev.target.closest("[data-fjoin]"); if (b) joinFriend(b.dataset.fjoin); };
  $("#importBtn").onclick = () => runTask(call("import_pack"));
  $("#cancelBtn").onclick = () => call("cancel_task");

  /* страница сборки */
  $("#instBack").onclick = () => showPage("profiles");
  $("#instPlay").onclick = () => play(S.inst.pid);
  $("#instEdit").onclick = () => openEditor(S.inst.pid);
  $("#instFolder").onclick = () => call("open_folder", "game", S.inst.pid);
  $("#instMore").onclick = (ev) => profileMenu(ev.currentTarget, S.inst.pid);
  $("#instTabs").onclick = (ev) => { const b = ev.target.closest("[data-tab]"); if (b) setInstTab(b.dataset.tab); };
  $("#contentFilter").oninput = renderContent;
  $("#contentUpdates").onclick = checkUpdates;
  $("#vanillaEdit").onclick = () => openEditor(S.inst.pid);
  $("#contentAddFile").onclick = async () => {
    const res = await call("add_content_files", S.inst.pid, S.inst.tab);
    if (res?.added) { toast(t("Добавлено файлов: {n}", { n: res.added }), "success"); loadContent(); }
  };
  $("#contentBrowse").onclick = () => { S.cat.kind = S.inst.tab; S.cat.pid = S.inst.pid; S.cat.dirty = true; showPage("catalog"); };
  $("#updatesPanel").onclick = (ev) => {
    if (ev.target.closest("#applyUpdates")) { runTask(call("apply_content_updates", S.inst.pid, S.inst.tab, S.inst.updates)); $("#updatesPanel").hidden = true; }
    if (ev.target.closest("#closeUpdates")) $("#updatesPanel").hidden = true;
  };
  $("#contentList").addEventListener("change", async (ev) => {
    const file = ev.target.dataset.ctoggle; if (!file) return;
    const res = await call("toggle_content", S.inst.pid, S.inst.tab, file);
    if (res && !res.ok) toast(res.error, "error");
    loadContentSilently();
  });
  $("#contentList").addEventListener("click", async (ev) => {
    const file = ev.target.closest("[data-cdelete]")?.dataset.cdelete; if (!file) return;
    const item = S.inst.items.find((i) => i.file === file);
    const ans = await confirmBox({ title: t("Удалить «{name}»?", { name: item?.title || file }), text: t("Файл будет удалён из сборки.") });
    if (!ans.ok) return;
    const res = await call("delete_content", S.inst.pid, S.inst.tab, file);
    if (res && !res.ok) toast(res.error, "error");
    loadContent();
  });

  $("#worldsFolder").onclick = () => call("open_folder", "saves", S.inst.pid);
  $("#backupsFolder").onclick = () => call("open_folder", "backups", S.inst.pid);
  $("#tab-worlds").addEventListener("click", async (ev) => {
    const el = ev.target;
    const wplay = el.closest("[data-wplay]")?.dataset.wplay;
    const wbackup = el.closest("[data-wbackup]")?.dataset.wbackup;
    const wdel = el.closest("[data-wdelete]");
    const brestore = el.closest("[data-brestore]")?.dataset.brestore;
    const bdel = el.closest("[data-bdelete]")?.dataset.bdelete;
    if (wplay) { if (!activeAccount()) return openModal("#accountModal"); const r = await call("play_world", S.inst.pid, wplay); if (r && !r.ok) toast(r.error, "error"); }
    if (wbackup) runTask(call("backup_world", S.inst.pid, wbackup));
    if (wdel) {
      const ans = await confirmBox({ title: t("Удалить мир «{name}»?", { name: wdel.dataset.wname }), text: t("Мир будет удалён из сборки."), extra: t("Сначала сделать резервную копию"), extraChecked: true });
      if (ans.ok) runTask(call("delete_world", S.inst.pid, wdel.dataset.wdelete, ans.extra));
    }
    if (brestore) { const r = await call("restore_backup", S.inst.pid, brestore); if (r?.ok) { toast(t("Мир восстановлен: {name}", { name: r.folder }), "success"); loadWorlds(); } else if (r) toast(r.error, "error"); }
    if (bdel) {
      const ans = await confirmBox({ title: t("Удалить резервную копию?"), text: bdel });
      if (ans.ok) { await call("delete_backup", S.inst.pid, bdel); loadWorlds(); }
    }
  });

  $("#serverAdd").onclick = () => editServer(-1);
  $("#serversRefresh").onclick = loadServers;
  $("#serverList").addEventListener("click", async (ev) => {
    const g = (a) => ev.target.closest(`[data-${a}]`)?.dataset[a];
    let i;
    if ((i = g("splay")) !== undefined) { if (!activeAccount()) return openModal("#accountModal"); const r = await call("play_server", S.inst.pid, S.inst.servers[+i].ip); if (r && !r.ok) toast(r.error, "error"); }
    if ((i = g("sedit")) !== undefined) editServer(+i);
    if ((i = g("sup")) !== undefined) { await call("move_server", S.inst.pid, +i, -1); loadServers(); }
    if ((i = g("sdel")) !== undefined) {
      const ans = await confirmBox({ title: t("Удалить сервер «{name}»?", { name: S.inst.servers[+i].name }), text: S.inst.servers[+i].ip });
      if (ans.ok) { await call("remove_server", S.inst.pid, +i); loadServers(); }
    }
  });

  $("#shotsFolder").onclick = () => call("open_folder", "screenshots", S.inst.pid);
  $("#shotGrid").onclick = (ev) => { const el = ev.target.closest("[data-shot]"); if (el) showShot(+el.dataset.shot); };
  $("#lbClose").onclick = () => ($("#lightbox").hidden = true);
  $("#lbPrev").onclick = () => showShot(S.inst.shotIndex - 1);
  $("#lbNext").onclick = () => showShot(S.inst.shotIndex + 1);
  $("#lbOpen").onclick = () => call("open_screenshot", S.inst.pid, S.inst.shots[S.inst.shotIndex].file);
  $("#lbDelete").onclick = async () => {
    const s = S.inst.shots[S.inst.shotIndex];
    const ans = await confirmBox({ title: t("Удалить скриншот?"), text: s.file });
    if (!ans.ok) return;
    await call("delete_screenshot", S.inst.pid, s.file);
    $("#lightbox").hidden = true;
    loadShots();
  };

  /* каталог */
  $("#catKinds").onclick = (ev) => {
    const b = ev.target.closest("[data-kind]"); if (!b) return;
    S.cat.kind = b.dataset.kind; S.cat.hits = []; S.cat.category = "";
    openCatalog();
  };
  let qTimer = null;
  $("#catQuery").oninput = (ev) => { clearTimeout(qTimer); qTimer = setTimeout(() => { S.cat.query = ev.target.value.trim(); searchCatalog(true); }, 350); };
  $("#catSort").onchange = (ev) => { S.cat.sort = ev.target.value; searchCatalog(true); };
  $("#catFilter").onchange = (ev) => { S.cat.filter = ev.target.checked; searchCatalog(true); };
  $("#catTarget").onchange = (ev) => { S.cat.pid = ev.target.value; searchCatalog(true); };
  $("#catMore").onclick = () => searchCatalog(false);
  $("#catCategory").onchange = (ev) => { S.cat.category = ev.target.value; searchCatalog(true); };
  $("#mapsImportZip").onclick = () => S.cat.pid && runTask(call("import_world_zip", S.cat.pid));
  $("#srvCats").onclick = (ev) => { const c = ev.target.closest("[data-scat]"); if (!c) return; S.srv.cat = c.dataset.scat; $$("#srvCats .chip").forEach((x) => x.classList.toggle("on", x === c)); renderServerCatalog(); };
  $("#worldsImport").onclick = () => runTask(call("import_world_zip", S.inst.pid));
  $("#worldsCatalog").onclick = () => { S.cat.kind = "map"; S.cat.pid = S.inst.pid; S.cat.dirty = true; showPage("catalog"); };
  $("#optSave").onclick = saveOptions;
  $("#tab-options").addEventListener("input", (ev) => { if (ev.target.type === "range") { setRangeFill(ev.target); updateOptOut(ev.target); } });
  $("#catList").addEventListener("click", async (ev) => {
    const sadd = ev.target.closest("[data-srvadd]");
    if (sadd) {
      const r = await call("save_server", S.cat.pid, -1, sadd.dataset.srvname, sadd.dataset.srvadd);
      if (r?.ok) toast(t("Сервер добавлен в «{name}»", { name: profile(S.cat.pid)?.name || "" }), "success"); else if (r) toast(r.error, "error");
      return;
    }
    const splay = ev.target.closest("[data-srvplay]");
    if (splay) {
      if (!activeAccount()) return openModal("#accountModal");
      const r = await call("play_server", S.cat.pid, splay.dataset.srvplay);
      if (r && !r.ok) toast(r.error, "error"); else showPage("home");
      return;
    }
    const inst = ev.target.closest("[data-install]");
    if (inst) { ev.stopPropagation(); installProject(inst.dataset.install); return; }
    const pr = ev.target.closest("[data-proj]");
    if (pr) openProject(pr.dataset.proj);
  });
  $("#prjVersions").addEventListener("click", (ev) => {
    const b = ev.target.closest("[data-vinstall]");
    if (b) installProject(b.dataset.vproj, b.dataset.vinstall);
  });

  /* новости */
  $("#newsSnapshots").onchange = () => { S.state.settings.news_snapshots = $("#newsSnapshots").checked; queueSettingsSave(); S.newsLoaded = false; loadNews(true); };
  $("#artBody").addEventListener("click", (ev) => {
    const a = ev.target.closest("a[href]"); if (!a) return;
    ev.preventDefault();
    if (a.href.startsWith("https://")) call("open_url", a.href);
  });

  /* скин */
  $("#skinSide").onclick = (ev) => { const b = ev.target.closest("[data-side]"); if (!b) return; S.skin.side = b.dataset.side; $$("#skinSide button").forEach((x) => x.classList.toggle("on", x === b)); redrawSkin(); };
  $("#skinModel").onclick = (ev) => { const b = ev.target.closest("[data-v]"); if (!b) return; S.skin.model = b.dataset.v; $$("#skinModel button").forEach((x) => x.classList.toggle("on", x === b)); redrawSkin(); };
  $("#skinUpload").onclick = () => skinAction(call("skin_upload_file", S.skin.model, true), t("Скин обновлён"));
  $("#skinReset").onclick = async () => {
    const ans = await confirmBox({ title: t("Сбросить скин?"), text: t("Будет установлен стандартный скин Minecraft."), ok: t("Сбросить") });
    if (ans.ok) skinAction(call("skin_reset"), t("Скин сброшен"));
  };
  $("#skinLibAdd").onclick = () => skinAction(call("skin_library_add", S.skin.model));
  $("#capeList").onclick = (ev) => { const b = ev.target.closest("[data-cape]"); if (b) skinAction(call("skin_set_cape", b.dataset.cape || null), t("Плащ изменён")); };
  $("#skinLib").onclick = async (ev) => {
    const del = ev.target.closest("[data-skindel]");
    if (del) { ev.stopPropagation(); const r = await call("skin_library_remove", del.dataset.skindel); if (r) renderSkinLib(r.library); return; }
    const it = ev.target.closest("[data-skin]");
    if (it) skinAction(call("skin_library_apply", it.dataset.skin), t("Скин обновлён"));
  };

  /* редактор */
  $("#pmIcons").onclick = (ev) => {
    const b = ev.target.closest("[data-icon]"); if (!b) return;
    S.editing.icon = b.dataset.icon;
    $$("#pmIcons button").forEach((x) => x.classList.toggle("on", x === b));
  };
  $("#pmLoader").onclick = (ev) => {
    const b = ev.target.closest("[data-v]"); if (!b) return;
    S.editing.loader = b.dataset.v; S.editing.loader_version = "";
    $$("#pmLoader button").forEach((x) => x.classList.toggle("on", x === b));
    loadLoaderVersions();
  };
  $("#pmVersionSearch").oninput = renderVersionList;
  $("#pmSnapshots").onchange = () => loadVersions($("#pmSnapshots").checked);
  $("#pmVersionList").onclick = (ev) => {
    const b = ev.target.closest("[data-ver]"); if (!b) return;
    S.editing.mc_version = b.dataset.ver; S.editing.loader_version = "";
    $$("#pmVersionList button").forEach((x) => x.classList.toggle("on", x === b));
    loadLoaderVersions();
  };
  $("#pmRamDefault").onchange = () => {
    const r = $("#pmRam");
    r.disabled = $("#pmRamDefault").checked;
    if (r.disabled) { r.value = Math.min(S.state.settings.ram_mb, r.max); $("#pmRamVal").textContent = gb(+r.value); setRangeFill(r); }
  };
  $("#pmRam").oninput = (ev) => { $("#pmRamVal").textContent = gb(+ev.target.value); setRangeFill(ev.target); };
  $("#pmJavaBrowse").onclick = async () => { const p = await call("browse_java"); if (p) $("#pmJava").value = p; };
  $("#pmSave").onclick = saveEditor;
  $("#pmDelete").onclick = () => deleteProfile(profile(S.editing.id));
  $("#pmReinstall").onclick = async () => {
    const res = await call("reset_profile_install", S.editing.id);
    if (res?.ok) { Object.assign(S.state, res); toast(t("При следующем запуске файлы будут проверены и докачаны"), "success"); }
  };

  /* настройки */
  $("#setRam").oninput = (ev) => { $("#setRamVal").textContent = gb(+ev.target.value); setRangeFill(ev.target); queueSettingsSave(); };
  ["#setJava", "#setJvm", "#setWidth", "#setHeight"].forEach((s) => ($(s).oninput = () => queueSettingsSave()));
  ["#setSnapshots", "#setCloseOnLaunch", "#setCheckUpdates", "#setLang"].forEach((s) => ($(s).onchange = () => queueSettingsSave()));
  $("#setAccent").onclick = (ev) => { const b = ev.target.closest("[data-accent]"); if (!b) return; document.body.dataset.accent = b.dataset.accent; queueSettingsSave({ accent: b.dataset.accent }); };
  $("#setJavaBrowse").onclick = async () => { const p = await call("browse_java"); if (p) { $("#setJava").value = p; queueSettingsSave(); } };
  $("#setJavaFind").onclick = async () => {
    const box = $("#javaList");
    box.hidden = false;
    box.innerHTML = `<div class="skeleton" style="height:40px"></div>`;
    const list = await call("find_java") || [];
    box.innerHTML = `<button class="java-item" data-java=""><b>${t("Авто")}</b><span>${t("Java от Mojang под каждую версию (рекомендуется)")}</span></button>` +
      list.map((j) => `<button class="java-item" data-java="${esc(j.path)}"><b>Java ${j.major}</b><span>${esc(j.version)} · ${esc(j.path)}</span></button>`).join("");
    if (!list.length) box.innerHTML += `<div class="muted small">${t("Установленная Java не найдена — это нормально, лаунчер скачает её сам.")}</div>`;
  };
  $("#javaList").onclick = (ev) => { const b = ev.target.closest("[data-java]"); if (!b) return; $("#setJava").value = b.dataset.java; $("#javaList").hidden = true; queueSettingsSave(); };
  $("#openDataBtn").onclick = () => call("open_folder", "data");
  $("#storageLoad").onclick = loadStorage;
  $("#storageBox").onclick = async (ev) => {
    const b = ev.target.closest("[data-vdel]"); if (!b) return;
    const ans = await confirmBox({ title: t("Удалить версию {v}?", { v: b.dataset.vdel }), text: t("Её можно будет скачать снова при запуске сборки.") });
    if (!ans.ok) return;
    const r = await call("delete_version", b.dataset.vdel);
    if (r?.ok) loadStorage(); else if (r) toast(r.error, "error");
  };
  $("#checkUpdateBtn").onclick = async () => {
    const r = await call("check_update");
    if (!r) return;
    if (!r.ok) return toast(r.error, "error");
    S.state.update = r.update; S.updateHidden = false; renderUpdate();
    if (!r.update) toast(t("У вас последняя версия"), "success");
  };

  /* журнал и вылеты */
  $("#logFilter").oninput = () => {
    const q = $("#logFilter").value.trim().toLowerCase();
    $$("#console span").forEach((s) => (s.hidden = !!q && !s.textContent.toLowerCase().includes(q)));
  };
  $("#clearLogBtn").onclick = () => { $("#console").innerHTML = ""; S.logLines = 0; };
  $("#copyLogBtn").onclick = async () => {
    try { await navigator.clipboard.writeText($("#console").textContent); }
    catch { const r = document.createRange(); r.selectNodeContents($("#console")); getSelection().removeAllRanges(); getSelection().addRange(r); document.execCommand("copy"); }
    toast(t("Журнал скопирован"), "success");
  };
  $("#shareLogBtn").onclick = () => shareLog($("#console").textContent);
  $("#killBtn").onclick = async () => {
    const ans = await confirmBox({ title: t("Остановить игру?"), text: t("Несохранённый прогресс в мире может потеряться."), ok: t("Остановить") });
    if (ans.ok) call("kill_game");
  };
  $("#crashShare").onclick = () => shareLog("");
  $("#crashLog").onclick = () => { closeModal("#crashModal"); showPage("logs"); };
  $("#crashReport").onclick = () => S.crash?.report && call("open_path", S.crash.report);
}

/* ═════════════ Запуск ═════════════ */
async function boot() {
  api = window.pywebview.api;
  drawHero();
  bind();
  await refreshState();
  setWinState(S.state?.window);
  appendLog([`[${t("Лаунчер")}] ${S.state?.app?.name || "Necher Launcher"} v${S.state?.app?.version || ""}`]);
  loadNews(false);
}

let booted = false;
const start = () => { if (!booted && window.pywebview?.api) { booted = true; boot(); } };
window.addEventListener("pywebviewready", start);
if (window.pywebview?.api) start();

/* Открыли index.html просто в браузере? Подключаем демо-режим, чтобы посмотреть дизайн. */
setTimeout(() => {
  if (booted || window.pywebview) return;
  const s = document.createElement("script");
  s.src = "demo.js";
  s.onload = start;
  document.body.appendChild(s);
}, 800);
