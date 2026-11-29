"""
auth.py - dang nhap DUNG CHUNG voi UAV-Tracker (UAV-Tracker giu CSDL users, cap cookie `uav_session`).

Giong co che cua sdr-iq-stft-ai: moi phien duoc xac minh bang GET {tracker}/api/auth/me (nho ngan han);
/api/auth/login|session|logout o day la PROXY sang tracker de giao dien khong can biet dia chi tracker.
Quyen: viewer = chi xem; operator/admin = dieu khien; admin = doi cau hinh ket noi.
Tracker tam tat: giu phien da xac minh toi da GRACE_SEC; chua tung xac minh -> 503.
Tat kiem tra (CHI de phat trien/test): bien moi truong JAM_AUTH_REQUIRED=0 -> moi request la tai khoan dev (admin).
"""
from __future__ import annotations

import hashlib
import logging
import os
import time
from typing import Optional
from urllib.parse import urlsplit

import httpx
from fastapi import HTTPException, Request

from .config import ConfigStore

log = logging.getLogger("auth")

COOKIE_NAME = "uav_session"      # PHAI khop UAV-Tracker app/core/config.py::SESSION_COOKIE_NAME
CACHE_TTL = 20.0
NEG_TTL = 5.0
GRACE_SEC = 600.0
ROLE_RANK = {"viewer": 1, "operator": 2, "admin": 3}
SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}
DEV_USER = {"id": 0, "username": "dev", "full_name": "Chế độ phát triển (không đăng nhập)", "role": "admin"}


class TrackerUnavailable(Exception):
    pass


def _hostname(v: str) -> str:
    if "//" not in v:
        v = "//" + v
    return (urlsplit(v).hostname or "").lower()


def origin_ok(origin: Optional[str], host: Optional[str]) -> bool:
    """Chong CSRF cho xac thuc bang cookie: Origin (neu co) phai cung hostname voi Host."""
    if origin is None:
        return True
    if origin == "null":
        return False
    return bool(host) and _hostname(origin) == _hostname(host)


class Auth:
    def __init__(self, cfg: ConfigStore, transport: Optional[httpx.AsyncBaseTransport] = None):
        self.cfg = cfg
        self.enabled = os.environ.get("JAM_AUTH_REQUIRED", "1") != "0"
        self._transport = transport
        self._client: Optional[httpx.AsyncClient] = None
        self._cache: dict[str, tuple[Optional[dict], float]] = {}
        if not self.enabled:
            log.warning("!!! JAM_AUTH_REQUIRED=0 - KHONG kiem tra dang nhap (chi dung de phat trien) !!!")

    def base_url(self) -> str:
        return self.cfg["tracker_url"].replace("//localhost", "//127.0.0.1", 1)

    def client(self) -> httpx.AsyncClient:
        if self._client is None:
            # Client dung chung -> TUYET DOI khong giu cookie (tranh lan phien giua cac nguoi dung)
            from http.cookiejar import CookieJar, DefaultCookiePolicy
            self._client = httpx.AsyncClient(
                cookies=CookieJar(policy=DefaultCookiePolicy(allowed_domains=[])),
                timeout=httpx.Timeout(3.0, connect=1.0), transport=self._transport)
        return self._client

    async def aclose(self) -> None:
        if self._client:
            await self._client.aclose()
            self._client = None

    async def verify(self, token: str) -> Optional[dict]:
        if not self.enabled:
            return dict(DEV_USER)
        key = hashlib.sha256(token.encode()).hexdigest()
        now = time.monotonic()
        entry = self._cache.get(key)
        if entry and now - entry[1] < (CACHE_TTL if entry[0] else NEG_TTL):
            return entry[0]
        try:
            r = await self.client().get(f"{self.base_url()}/api/auth/me", headers={"Authorization": f"Bearer {token}"})
        except httpx.HTTPError as e:
            return self._grace(entry, now, f"không kết nối được UAV-Tracker ({type(e).__name__})")
        if r.status_code == 200:
            try:
                d = r.json()
            except ValueError:
                return self._grace(entry, now, "UAV-Tracker trả phản hồi không phải JSON")
            user = {"id": d.get("id"), "username": d.get("username"), "full_name": d.get("full_name"), "role": d.get("role")}
            if user["role"] not in ROLE_RANK or d.get("is_active") is False:
                user = None
            self._store(key, user, now)
            return user
        if r.status_code in (401, 403):
            self._store(key, None, now)
            return None
        return self._grace(entry, now, f"UAV-Tracker trả HTTP {r.status_code}")

    def _grace(self, entry, now, why):
        if entry and entry[0] and now - entry[1] < GRACE_SEC:
            log.warning("Xac minh phien: %s - dùng phiên đã xác minh trước đó", why)
            return entry[0]
        raise TrackerUnavailable(why)

    def _store(self, key, user, now):
        if len(self._cache) > 256:
            for k, _ in sorted(self._cache.items(), key=lambda kv: kv[1][1])[:128]:
                self._cache.pop(k, None)
        self._cache[key] = (user, now)

    def forget(self, token: str) -> None:
        self._cache.pop(hashlib.sha256(token.encode()).hexdigest(), None)

    @staticmethod
    def token_of(request: Request) -> tuple[Optional[str], bool]:
        h = request.headers.get("authorization", "")
        if h.lower().startswith("bearer ") and h[7:].strip():
            return h[7:].strip(), False
        c = request.cookies.get(COOKIE_NAME)
        return (c, True) if c else (None, False)


async def _user(request: Request, min_role: int) -> dict:
    auth: Auth = request.app.state.auth
    if not auth.enabled:
        return dict(DEV_USER)
    token, via_cookie = auth.token_of(request)
    if not token:
        raise HTTPException(401, "Chưa đăng nhập")
    if via_cookie and request.method not in SAFE_METHODS and not origin_ok(request.headers.get("origin"), request.headers.get("host")):
        raise HTTPException(403, "Origin không hợp lệ")
    try:
        user = await auth.verify(token)
    except TrackerUnavailable as e:
        raise HTTPException(503, f"Không xác minh được phiên đăng nhập ({e}). Kiểm tra UAV-Tracker (cổng 8000).")
    if user is None:
        raise HTTPException(401, "Phiên đăng nhập hết hạn hoặc không hợp lệ")
    if ROLE_RANK[user["role"]] < min_role:
        raise HTTPException(403, "Không đủ quyền cho thao tác này")
    return user


async def require_viewer(request: Request) -> dict:
    return await _user(request, ROLE_RANK["viewer"])


async def require_operator(request: Request) -> dict:
    return await _user(request, ROLE_RANK["operator"])


async def require_admin(request: Request) -> dict:
    return await _user(request, ROLE_RANK["admin"])
