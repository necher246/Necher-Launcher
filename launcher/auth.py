"""Вход по лицензии через Microsoft — без регистрации своего приложения в Azure.

Используется публичный клиент официального лаунчера Minecraft (login.live.com),
поэтому не нужны ни Client ID, ни заявка в Mojang. Цепочка входа:
    Microsoft (login.live.com) → Xbox Live → XSTS → Minecraft Services → профиль.
"""
from __future__ import annotations

import hashlib
import re
import secrets
import uuid as uuidlib
import threading
import time
from urllib.parse import parse_qs, urlencode, urlparse

import requests

from .config import ACCOUNTS_FILE, JsonStore
from .i18n import tr

CLIENT_ID = "00000000402b5328"                       # публичный клиент лаунчера Minecraft
REDIRECT_URI = "https://login.live.com/oauth20_desktop.srf"
SCOPE = "service::user.auth.xboxlive.com::MBI_SSL"
AUTHORIZE_URL = "https://login.live.com/oauth20_authorize.srf"
TOKEN_URL = "https://login.live.com/oauth20_token.srf"
XBL_URL = "https://user.auth.xboxlive.com/user/authenticate"
XSTS_URL = "https://xsts.auth.xboxlive.com/xsts/authorize"
MC_LOGIN_URL = "https://api.minecraftservices.com/authentication/login_with_xbox"
MC_PROFILE_URL = "https://api.minecraftservices.com/minecraft/profile"

TOKEN_TTL = 20 * 60 * 60   # токен Minecraft живёт ~24 ч, обновляем с запасом
TIMEOUT = 20

XSTS_ERRORS = {
    2148916233: "У этого аккаунта Microsoft нет профиля Xbox. Зайдите один раз на xbox.com или minecraft.net и попробуйте снова.",
    2148916235: "Xbox Live недоступен в стране этого аккаунта.",
    2148916236: "Аккаунту нужна проверка возраста на xbox.com.",
    2148916237: "Аккаунту нужна проверка возраста на xbox.com.",
    2148916238: "Это детский аккаунт — его нужно добавить в семью (Microsoft Family) взрослым.",
}


class AuthError(Exception):
    pass


class AuthNetworkError(AuthError):
    """Нет интернета — можно запустить игру в офлайне с последним известным ником."""


def _post_json(url: str, payload: dict, headers: dict | None = None) -> requests.Response:
    h = {"Content-Type": "application/json", "Accept": "application/json"}
    if headers:
        h.update(headers)
    try:
        return requests.post(url, json=payload, headers=h, timeout=TIMEOUT)
    except requests.RequestException as e:
        raise AuthNetworkError(tr("Нет связи с серверами Microsoft: {err}", err=e)) from None


def _ms_token(data: dict) -> dict:
    form = {"client_id": CLIENT_ID, "redirect_uri": REDIRECT_URI, "scope": SCOPE, **data}
    try:
        r = requests.post(TOKEN_URL, data=form, timeout=TIMEOUT)
    except requests.RequestException as e:
        raise AuthNetworkError(tr("Нет связи с серверами Microsoft: {err}", err=e)) from None
    body = r.json() if r.content else {}
    if r.status_code != 200 or "access_token" not in body:
        if body.get("error") == "invalid_grant":
            raise _ExpiredSession()
        raise AuthError(tr("Microsoft отклонил вход: {err}", err=body.get("error_description") or body.get("error") or r.status_code))
    return body


class _ExpiredSession(AuthError):
    pass


def _minecraft_from_ms(ms_access_token: str) -> dict:
    """Microsoft-токен → токен и профиль Minecraft."""
    # 1. Xbox Live
    r = _post_json(XBL_URL, {
        "Properties": {"AuthMethod": "RPS", "SiteName": "user.auth.xboxlive.com", "RpsTicket": ms_access_token},
        "RelyingParty": "http://auth.xboxlive.com",
        "TokenType": "JWT",
    })
    if r.status_code != 200:
        raise AuthError(tr("Xbox Live не принял вход (код {code}).", code=r.status_code))
    xbl = r.json()
    xbl_token = xbl["Token"]
    uhs = xbl["DisplayClaims"]["xui"][0]["uhs"]

    # 2. XSTS
    r = _post_json(XSTS_URL, {
        "Properties": {"SandboxId": "RETAIL", "UserTokens": [xbl_token]},
        "RelyingParty": "rp://api.minecraftservices.com/",
        "TokenType": "JWT",
    })
    if r.status_code == 401:
        xerr = (r.json() if r.content else {}).get("XErr")
        raise AuthError(tr(XSTS_ERRORS[xerr]) if xerr in XSTS_ERRORS else tr("Xbox отказал во входе (XErr {code}).", code=xerr))
    if r.status_code != 200:
        raise AuthError(tr("Ошибка XSTS (код {code}).", code=r.status_code))
    xsts_token = r.json()["Token"]

    # 3. Minecraft Services
    r = _post_json(MC_LOGIN_URL, {"identityToken": f"XBL3.0 x={uhs};{xsts_token}"})
    if r.status_code == 429:
        raise AuthError(tr("Слишком много попыток входа. Подождите пару минут."))
    if r.status_code != 200:
        raise AuthError(tr("Сервер Minecraft не принял вход (код {code}).", code=r.status_code))
    mc_token = r.json()["access_token"]

    # 4. Профиль (если 404 — игра не куплена)
    try:
        r = requests.get(MC_PROFILE_URL, headers={"Authorization": f"Bearer {mc_token}"}, timeout=TIMEOUT)
    except requests.RequestException as e:
        raise AuthNetworkError(tr("Нет связи с серверами Microsoft: {err}", err=e)) from None
    if r.status_code == 404:
        raise AuthError(tr("На этом аккаунте нет лицензии Minecraft: Java Edition (или ещё не создан ник на minecraft.net)."))
    if r.status_code != 200:
        raise AuthError(tr("Не удалось получить профиль Minecraft (код {code}).", code=r.status_code))
    profile = r.json()
    return {"id": profile["id"], "name": profile["name"], "access_token": mc_token}


class AccountManager:
    def __init__(self):
        self.store = JsonStore(ACCOUNTS_FILE, {"active": None, "accounts": {}})
        self._lock = threading.RLock()
        # токен Minecraft — только в памяти; на диске лишь refresh-токен Microsoft
        self._session: dict[str, tuple[str, float]] = {}

    # ── список ──────────────────────────────────────────────────────────────
    def payload(self) -> dict:
        d = self.store.data
        accounts = [
            {"uuid": uid, "name": a.get("name", "?"), "active": uid == d.get("active"),
             "offline": bool(a.get("offline"))}
            for uid, a in d.get("accounts", {}).items()
        ]
        active = next((a for a in accounts if a["active"]), None)
        return {"accounts": accounts, "active": active}

    def set_active(self, uid: str) -> None:
        with self._lock:
            if uid in self.store.data["accounts"]:
                self.store.data["active"] = uid
                self.store.save()

    def remove(self, uid: str) -> None:
        with self._lock:
            self.store.data["accounts"].pop(uid, None)
            self._session.pop(uid, None)
            if self.store.data.get("active") == uid:
                self.store.data["active"] = next(iter(self.store.data["accounts"]), None)
            self.store.save()

    # ── офлайн-аккаунт (для тестов, LAN и одиночной игры) ───────────────────
    def add_offline(self, name: str) -> dict:
        name = (name or "").strip()
        if not re.fullmatch(r"[A-Za-z0-9_]{3,16}", name):
            raise AuthError(tr("Ник: от 3 до 16 символов — латинские буквы, цифры и _."))
        uid = offline_uuid(name)
        with self._lock:
            self.store.data["accounts"][uid] = {"name": name, "offline": True}
            self.store.data["active"] = uid
            self.store.save()
        return {"uuid": uid, "name": name}

    def active_is_offline(self) -> bool:
        uid = self.store.data.get("active")
        return bool(uid and self.store.data["accounts"].get(uid, {}).get("offline"))

    # ── вход ────────────────────────────────────────────────────────────────
    @staticmethod
    def begin_login() -> tuple[str, str]:
        state = secrets.token_urlsafe(16)
        url = AUTHORIZE_URL + "?" + urlencode({
            "client_id": CLIENT_ID,
            "response_type": "code",
            "scope": SCOPE,
            "redirect_uri": REDIRECT_URI,
            "prompt": "select_account",
            "state": state,
        })
        return url, state

    def finish_login(self, redirected_url: str, state: str) -> dict:
        query = parse_qs(urlparse(redirected_url).query)
        if "error" in query:
            if query["error"][0] == "access_denied":
                raise AuthError(tr("Вход отменён."))
            desc = query.get("error_description", query["error"])[0]
            raise AuthError(tr("Microsoft вернул ошибку: {err}", err=desc))
        if query.get("state", [state])[0] != state:
            raise AuthError(tr("Ответ Microsoft не прошёл проверку. Попробуйте войти ещё раз."))
        code = query.get("code", [None])[0]
        if not code:
            raise AuthError(tr("Microsoft не вернул код авторизации. Попробуйте ещё раз."))

        ms = _ms_token({"grant_type": "authorization_code", "code": code})
        mc = _minecraft_from_ms(ms["access_token"])
        self._store(mc, ms.get("refresh_token", ""))
        return {"uuid": mc["id"], "name": mc["name"]}

    def _store(self, mc: dict, refresh_token: str) -> None:
        with self._lock:
            self.store.data["accounts"][mc["id"]] = {"name": mc["name"], "refresh_token": refresh_token}
            self.store.data["active"] = mc["id"]
            self.store.save()
            self._session[mc["id"]] = (mc["access_token"], time.time())

    # ── данные для запуска ──────────────────────────────────────────────────
    def launch_credentials(self) -> dict:
        with self._lock:
            uid = self.store.data.get("active")
            acct = self.store.data["accounts"].get(uid) if uid else None
            if not acct:
                raise AuthError(tr("Сначала войдите в аккаунт Microsoft."))
            if acct.get("offline"):
                return {"username": acct["name"], "uuid": uid, "token": "0", "offline": True}
            cached = self._session.get(uid)
            if not cached or time.time() - cached[1] > TOKEN_TTL:
                self._refresh(uid)
            acct = self.store.data["accounts"][uid]
            return {"username": acct["name"], "uuid": uid, "token": self._session[uid][0]}

    def offline_credentials(self) -> dict | None:
        """Ник и UUID без токена — для игры в одиночном режиме без интернета."""
        uid = self.store.data.get("active")
        acct = self.store.data["accounts"].get(uid) if uid else None
        if not acct:
            return None
        return {"username": acct["name"], "uuid": uid, "token": "0", "offline": True}

    def token(self) -> str:
        if self.active_is_offline():
            raise AuthError(tr("Скин и плащ можно менять только на лицензионном аккаунте."))
        return self.launch_credentials()["token"]

    def _refresh(self, uid: str) -> None:
        acct = self.store.data["accounts"][uid]
        try:
            ms = _ms_token({"grant_type": "refresh_token", "refresh_token": acct.get("refresh_token", "")})
        except _ExpiredSession:
            self.remove(uid)
            raise AuthError(tr("Сессия устарела — войдите в аккаунт заново.")) from None
        mc = _minecraft_from_ms(ms["access_token"])
        self._store(mc, ms.get("refresh_token") or acct.get("refresh_token", ""))


def offline_uuid(name: str) -> str:
    """UUID офлайн-игрока — так же, как его считает сам Minecraft."""
    h = bytearray(hashlib.md5(f"OfflinePlayer:{name}".encode()).digest())
    h[6] = (h[6] & 0x0F) | 0x30
    h[8] = (h[8] & 0x3F) | 0x80
    return uuidlib.UUID(bytes=bytes(h)).hex
