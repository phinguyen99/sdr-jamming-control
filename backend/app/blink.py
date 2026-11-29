"""
blink.py - che do BAT/TAT luan phien mot chan GPIO (mac dinh 2 s) cho toi khi nguoi van hanh yeu cau dung.

AN TOAN (day la dieu khien nguon cong suat that):
 - Chi bat dau khi lenh co confirm=true + vai tro operator/admin (kiem o main.py) va duoc ghi nhat ky.
 - Chi cho phep cac chan trong BLINKABLE (hien chi PA1 = PC11).
 - Moi lan doi trang thai deu doc lai tu board; sai khac / loi gateway / mat ket noi (ke ca ngat roi noi lai
   nhanh) => DUNG NGAY va gui lenh TAT; khong tu chay lai sau khi noi lai.
 - Khi dung (nguoi dung, /api/pa/off, /api/emergency-off, lenh GPIO tay, tat dich vu) luon gui lenh TAT, thu lai
   toi 3 lan; neu khong xac nhan duoc thi ghi nhat ky that bai (firmware van tu keo chan xuong khi ngat TCP).
"""
from __future__ import annotations

import asyncio
import logging
import time
from typing import Any, Optional

from . import protocol as proto
from .db import CommandLog
from .gateway import GatewayClient, GatewayError

log = logging.getLogger("blink")

BLINKABLE = {"pa1": proto.GW_CMD_PA1}
MIN_PERIOD_S = 1.0
MAX_PERIOD_S = 60.0
DEFAULT_PERIOD_S = 2.0
_SYSTEM = {"username": "system", "role": None}


class BlinkError(Exception):
    pass


class BlinkController:
    def __init__(self, gw: GatewayClient, cmdlog: CommandLog):
        self.gw = gw
        self.cmdlog = cmdlog
        self._task: Optional[asyncio.Task] = None
        self._stop = asyncio.Event()
        self._end: dict[str, Any] = {}          # nguoi/ly do dung (do stop() dat)
        self.running = False
        self.pin: Optional[str] = None
        self.period_s = DEFAULT_PERIOD_S
        self.toggles = 0
        self.since: Optional[float] = None
        self.started_by: Optional[str] = None
        self.last_end: Optional[dict[str, Any]] = None

    # ───────────── API ─────────────
    def snapshot(self) -> dict[str, Any]:
        return {"running": self.running, "pin": self.pin if self.running else None, "period_s": self.period_s,
                "toggles": self.toggles, "since": self.since if self.running else None,
                "started_by": self.started_by if self.running else None, "last_end": self.last_end}

    async def start(self, user: dict, name: str, period_s: float) -> None:
        if name not in BLINKABLE:
            raise BlinkError(f"Chế độ nhấp nháy chỉ hỗ trợ: {', '.join(sorted(BLINKABLE))}")
        if not MIN_PERIOD_S <= period_s <= MAX_PERIOD_S:
            raise BlinkError(f"Chu kỳ phải trong khoảng {MIN_PERIOD_S:g}–{MAX_PERIOD_S:g} giây")
        if self.running:
            raise BlinkError("Chế độ nhấp nháy đang chạy")
        if not self.gw.connected:
            raise GatewayError("Chưa kết nối tới gateway")
        self.pin, self.period_s, self.toggles = name, period_s, 0
        self.since, self.started_by, self.last_end = time.time(), user.get("username"), None
        self._stop = asyncio.Event()
        self._end = {}
        self.running = True
        await self.cmdlog.add(user, f"{name}_blink_start", {"period_s": period_s}, True, "")
        self._task = asyncio.create_task(self._run(name, period_s), name="gw-blink")

    async def stop(self, reason: str = "người dùng dừng", user: Optional[dict] = None) -> bool:
        """Dung va DAM BAO da gui lenh TAT truoc khi tra ve. True neu dang chay."""
        t = self._task
        if t is None or t.done():
            return False
        self._end = {"reason": reason, "user": user}
        self._stop.set()
        try:
            await asyncio.wait_for(asyncio.shield(t), 6.0)
        except asyncio.TimeoutError:
            t.cancel()
            await asyncio.gather(t, return_exceptions=True)
        return True

    # ───────────── vong nhap nhay ─────────────
    async def _run(self, name: str, period_s: float) -> None:
        cmd = BLINKABLE[name]
        value = 0
        ok, detail = True, ""
        connects0 = self.gw.stats["connects"]
        try:
            while not self._stop.is_set():
                if not self.gw.connected or self.gw.stats["connects"] != connects0:
                    raise GatewayError("Mất kết nối gateway giữa chừng — firmware đã tắt PA")
                value ^= 1
                d = await self.gw.gw_request(cmd, bytes([value]))
                rb = d[0] if d else None
                self.gw.gpio[name] = rb
                self.gw.gpio_ts = time.time()
                if rb != value:
                    raise GatewayError(f"Chân {name} đọc lại = {rb}, khác giá trị yêu cầu {value}")
                self.toggles += 1
                try:
                    await asyncio.wait_for(self._stop.wait(), period_s)
                except asyncio.TimeoutError:
                    pass
        except GatewayError as e:
            ok, detail = False, str(e)
            log.warning("Nhap nhay %s dung do loi: %s", name, e)
        except asyncio.CancelledError:
            ok, detail = False, "bị huỷ cưỡng bức"
            raise
        finally:
            off_ok = await self._force_off(name, cmd)
            self.running = False
            user = self._end.get("user") or _SYSTEM
            reason = self._end.get("reason") or detail or "dừng"
            if not off_ok:
                ok = False
                reason += " | KHÔNG xác nhận được lệnh TẮT (firmware tự tắt khi ngắt TCP)"
            self.last_end = {"ts": time.time(), "reason": reason, "ok": ok, "toggles": self.toggles}
            try:
                await self.cmdlog.add(user, f"{name}_blink_stop", {"toggles": self.toggles}, ok, reason)
            except Exception:
                log.exception("Khong ghi duoc nhat ky dung nhap nhay")

    async def _force_off(self, name: str, cmd: int) -> bool:
        for attempt in range(3):
            try:
                d = await self.gw.gw_request(cmd, b"\x00")
                self.gw.gpio[name] = d[0] if d else None
                self.gw.gpio_ts = time.time()
                if d and d[0] == 0:
                    return True
            except GatewayError:
                if not self.gw.connected:
                    return False
                await asyncio.sleep(0.2 * (attempt + 1))
        return False
