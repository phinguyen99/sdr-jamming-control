"""
gateway.py - ket noi TCP BEN toi board STM32 (gateway Ethernet <-> RS422 + GPIO RF/PA).

 - Giu 1 ket noi duy nhat (board chi nhan 1 client), tu noi lai khi mat.
 - Tach luong tra ve thanh khung gateway (AA 55) va khung SDR (7E 55).
 - Moi yeu cau/ phan hoi duoc tuan tu hoa bang 1 asyncio.Lock.
 - Vong poll CHI gui lenh DOC (trang thai GPIO, thong ke board, trang thai khoi SDR).
   Khong bao gio tu dong bat/tat RF, PA hay phat xa.
"""
from __future__ import annotations

import asyncio
import logging
import socket
import time
from collections import deque
from datetime import datetime, timezone
from typing import Any, Optional

from . import protocol as proto
from .config import ConfigStore

log = logging.getLogger("gateway")

CONNECT_TIMEOUT = 3.0
GW_TIMEOUT = 1.0
SDR_TIMEOUT = 1.5
COMM_LOG_MAX = 300


class GatewayError(Exception):
    """Loi giao tiep voi board (chua ket noi, timeout, board bao loi)."""


class SdrTimeout(GatewayError):
    """Board song nhung khoi SDR khong tra loi tren RS422."""


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


class GatewayClient:
    def __init__(self, cfg: ConfigStore):
        self.cfg = cfg
        self.comm_log: deque[dict] = deque(maxlen=COMM_LOG_MAX)
        self._writer: Optional[asyncio.StreamWriter] = None
        self._lock = asyncio.Lock()
        self._gw_waiter: Optional[tuple[int, asyncio.Future]] = None
        self._sdr_waiter: Optional[asyncio.Future] = None
        self._tasks: list[asyncio.Task] = []
        self._reconnect_evt = asyncio.Event()
        self._stopping = False

        # ---- trang thai quan sat duoc ----
        self.connected = False
        self.connected_since: Optional[float] = None
        self.last_rx: Optional[float] = None
        self.last_error: Optional[str] = None
        self.fw_version: Optional[str] = None
        self.gpio: dict[str, Optional[int]] = {"rf": None, "pa1": None, "pa2": None}
        self.gpio_ts: Optional[float] = None
        self.board_stats: Optional[dict[str, int]] = None
        self.sdr: dict[str, Any] = {"online": None, "status": None, "ts": None, "error": None}
        self.stats = {"connects": 0, "tx_frames": 0, "rx_frames": 0, "bad_frames": 0, "junk_bytes": 0}

    # ───────────────────────── vong doi ─────────────────────────
    async def start(self) -> None:
        self._stopping = False
        self._tasks = [asyncio.create_task(self._conn_loop(), name="gw-conn"),
                       asyncio.create_task(self._poll_loop(), name="gw-poll")]

    async def stop(self) -> None:
        self._stopping = True
        for t in self._tasks:
            t.cancel()
        await asyncio.gather(*self._tasks, return_exceptions=True)
        self._tasks = []
        await self._close()

    def reconnect(self) -> None:
        """Yeu cau noi lai ngay (vd sau khi doi IP/port trong cau hinh)."""
        self._reconnect_evt.set()
        if self._writer is not None:
            try:
                self._writer.close()
            except Exception:
                pass

    async def _close(self) -> None:
        w, self._writer = self._writer, None
        self.connected = False
        self.connected_since = None
        if w is not None:
            try:
                w.close()
                await asyncio.wait_for(w.wait_closed(), 1.0)
            except Exception:
                pass
        for fut in ([self._gw_waiter[1]] if self._gw_waiter else []) + ([self._sdr_waiter] if self._sdr_waiter else []):
            if not fut.done():
                fut.set_exception(GatewayError("Mất kết nối tới gateway"))

    def _clog(self, kind: str, tx: Optional[bytes], rx: Optional[bytes], ok: bool, error: Optional[str] = None) -> None:
        self.comm_log.append({"ts": _now_iso(), "kind": kind,
                              "tx": proto.hex_str(tx) if tx else None,
                              "rx": proto.hex_str(rx) if rx else None,
                              "ok": ok, "error": error})

    async def _conn_loop(self) -> None:
        backoff = 1.0
        while not self._stopping:
            host, port = self.cfg["board_host"], self.cfg["board_port"]
            self._reconnect_evt.clear()
            try:
                reader, writer = await asyncio.wait_for(asyncio.open_connection(host, port), CONNECT_TIMEOUT)
            except (OSError, asyncio.TimeoutError) as e:
                self.last_error = f"Không kết nối được {host}:{port} ({type(e).__name__})"
                self.sdr.update(online=None)
                await self._sleep_or_reconnect(backoff)
                backoff = min(backoff * 1.7, 10.0)
                continue
            backoff = 1.0
            sock = writer.get_extra_info("socket")
            if sock is not None:
                try:
                    sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
                    sock.setsockopt(socket.SOL_SOCKET, socket.SO_KEEPALIVE, 1)
                except OSError:
                    pass
            self._writer = writer
            self.connected = True
            self.connected_since = time.time()
            self.last_error = None
            self.stats["connects"] += 1
            self._clog("conn", None, None, True, f"Đã kết nối {host}:{port}")
            log.info("Da ket noi gateway %s:%s", host, port)
            try:
                asyncio.create_task(self._after_connect())
                await self._read_loop(reader)
            except (ConnectionError, OSError, asyncio.IncompleteReadError) as e:
                self.last_error = f"Mất kết nối: {e}"
            finally:
                await self._close()
                self.gpio = {"rf": None, "pa1": None, "pa2": None}   # khong con biet trang thai that
                self.sdr.update(online=None)
                self._clog("conn", None, None, False, self.last_error or "Đóng kết nối")
                log.warning("Gateway ngat ket noi: %s", self.last_error)
            await self._sleep_or_reconnect(2.0)

    async def _sleep_or_reconnect(self, secs: float) -> None:
        try:
            await asyncio.wait_for(self._reconnect_evt.wait(), secs)
        except asyncio.TimeoutError:
            pass

    async def _after_connect(self) -> None:
        try:
            await self.refresh_gateway(full=True)
        except GatewayError:
            pass

    async def _read_loop(self, reader: asyncio.StreamReader) -> None:
        demux = proto.StreamDemux()
        while True:
            data = await reader.read(4096)
            if not data:
                raise ConnectionError("board đóng kết nối (có thể đã có client khác thay thế)")
            self.last_rx = time.time()
            for kind, raw in demux.feed(data):
                self._dispatch(kind, raw)
            self.stats["junk_bytes"] = demux.junk

    def _dispatch(self, kind: str, raw: bytes) -> None:
        self.stats["rx_frames"] += 1
        if kind == "gw":
            parsed = proto.parse_gw_frame(raw)
            if parsed is None:
                self.stats["bad_frames"] += 1
                self._clog("gw", None, raw, False, "Khung gateway sai XOR/định dạng")
                return
            cmd, data = parsed
            w = self._gw_waiter
            if w and not w[1].done() and cmd in (w[0], w[0] | proto.GW_ERR_FLAG):
                w[1].set_result((cmd, data))
            else:
                self._clog("gw", None, raw, True, "Khung không được yêu cầu")
        else:
            w = self._sdr_waiter
            if w and not w.done():
                w.set_result(raw)
            else:
                self._clog("sdr", None, raw, True, "Khung SDR không được yêu cầu (trễ/thừa)")

    # ───────────────────────── yeu cau/phan hoi ─────────────────────────
    async def _send(self, data: bytes) -> None:
        w = self._writer
        if w is None or not self.connected:
            raise GatewayError("Chưa kết nối tới gateway")
        try:
            w.write(data)
            await w.drain()
        except (ConnectionError, OSError) as e:
            raise GatewayError(f"Gửi thất bại: {e}")
        self.stats["tx_frames"] += 1

    async def gw_request(self, cmd: int, value: bytes = b"\x00", timeout: float = GW_TIMEOUT) -> bytes:
        frame = proto.build_gw_frame(cmd, value)
        async with self._lock:
            fut: asyncio.Future = asyncio.get_running_loop().create_future()
            self._gw_waiter = (cmd, fut)
            try:
                await self._send(frame)
                try:
                    rcmd, data = await asyncio.wait_for(fut, timeout)
                except asyncio.TimeoutError:
                    self._clog("gw", frame, None, False, "Timeout - gateway không trả lời")
                    raise GatewayError("Gateway không trả lời (timeout)")
            finally:
                self._gw_waiter = None
        if rcmd & proto.GW_ERR_FLAG:
            msg = proto.GW_ERRORS.get(data[0] if data else 0, "lỗi không rõ")
            self._clog("gw", frame, None, False, f"Board báo lỗi: {msg}")
            raise GatewayError(f"Gateway báo lỗi: {msg}")
        self._clog("gw", frame, proto.build_gw_frame(rcmd, data), True)
        return data

    async def sdr_request(self, frame: bytes, timeout: float = SDR_TIMEOUT) -> bytes:
        """Gui 1 khung SDR xuong RS422, doi khung tra loi, tra payload. Raise SdrTimeout neu khoi SDR im lang."""
        async with self._lock:
            fut: asyncio.Future = asyncio.get_running_loop().create_future()
            self._sdr_waiter = fut
            try:
                await self._send(frame)
                try:
                    raw = await asyncio.wait_for(fut, timeout)
                except asyncio.TimeoutError:
                    self._clog("sdr", frame, None, False, "Timeout - khối SDR không phản hồi trên RS422")
                    raise SdrTimeout("Khối SDR không phản hồi (kiểm tra dây RS422/MAX490, nguồn, địa chỉ module)")
            finally:
                self._sdr_waiter = None
        parsed = proto.parse_sdr_frame(raw)
        if parsed is None:
            self.stats["bad_frames"] += 1
            self._clog("sdr", frame, raw, False, "Khung SDR lỗi CRC/định dạng")
            raise GatewayError("Khung SDR trả về lỗi CRC/định dạng")
        mod, rcmd, payload = parsed
        req_cmd = frame[3]
        if rcmd != req_cmd and rcmd != (req_cmd | 0x80):
            log.warning("SDR: phan hoi cmd=0x%02X khac yeu cau 0x%02X", rcmd, req_cmd)
        self._clog("sdr", frame, raw, True)
        return payload

    # ───────────────────────── API muc cao (DOC) ─────────────────────────
    async def gw_ping(self) -> str:
        d = await self.gw_request(proto.GW_CMD_PING)
        self.fw_version = f"{d[0]}.{d[1]}" if len(d) >= 2 else None
        return self.fw_version or "?"

    async def gw_read_state(self) -> dict[str, int]:
        d = await self.gw_request(proto.GW_CMD_READ_STATE)
        if len(d) < 3:
            raise GatewayError("Phản hồi trạng thái GPIO sai độ dài")
        self.gpio = {"rf": d[0], "pa1": d[1], "pa2": d[2]}
        self.gpio_ts = time.time()
        return dict(self.gpio)

    async def gw_stats(self) -> dict[str, int]:
        d = await self.gw_request(proto.GW_CMD_STATS)
        if len(d) < 16:
            raise GatewayError("Phản hồi thống kê sai độ dài")
        be = lambda o: int.from_bytes(d[o:o + 4], "big")  # noqa: E731
        self.board_stats = {"uptime_ms": be(0), "rs422_tx_bytes": be(4), "rs422_rx_bytes": be(8), "rs422_errors": be(12)}
        return dict(self.board_stats)

    async def refresh_gateway(self, full: bool = False) -> None:
        if full or self.fw_version is None:
            await self.gw_ping()
        await self.gw_read_state()
        if full:
            await self.gw_stats()

    async def sdr_get_status(self) -> proto.ModuleStatus:
        frame = proto.build_sdr_frame(self.cfg["module_num"], proto.SDR_CMD_GET_STATUS)
        try:
            payload = await self.sdr_request(frame)
        except SdrTimeout as e:
            self.sdr.update(online=False, status=None, ts=time.time(), error=str(e))
            raise
        st = proto.parse_status(payload)
        if st is None:
            self.sdr.update(online=False, error="Dữ liệu trạng thái SDR sai định dạng", ts=time.time())
            raise GatewayError("Dữ liệu trạng thái SDR sai định dạng")
        self.sdr.update(online=True, ts=time.time(), error=None, status={
            "temperature": st.temperature, "sdr_status": st.sdr_status, "sdr_text": st.sdr_text,
            "alarm_status": st.alarm_status, "alarm_text": st.alarm_text, "has_alarm": st.alarm_status != 0,
            "baseband_voltage_mv": st.baseband_voltage_mv, "adc_a_mv": st.adc_a_mv, "adc_b_mv": st.adc_b_mv,
            "init_error_code": st.init_error_code})
        return st

    # ───────────────────────── vong poll (chi lenh doc) ─────────────────────────
    async def _poll_loop(self) -> None:
        last_sdr = 0.0
        last_stats = 0.0
        while not self._stopping:
            await asyncio.sleep(self.cfg["poll_interval_s"])
            if not self.connected:
                continue
            try:
                await self.gw_read_state()
                now = time.monotonic()
                if now - last_stats >= 10.0:
                    last_stats = now
                    await self.gw_stats()
                if now - last_sdr >= self.cfg["sdr_poll_interval_s"]:
                    last_sdr = now
                    try:
                        await self.sdr_get_status()
                    except SdrTimeout:
                        pass
            except GatewayError as e:
                self.last_error = str(e)
            except Exception:                                    # khong de vong poll chet
                log.exception("Loi vong poll")

    # ───────────────────────── anh chup cho API ─────────────────────────
    def snapshot(self) -> dict[str, Any]:
        cfg = self.cfg.get()
        now = time.time()
        return {
            "board": {
                "host": cfg["board_host"], "port": cfg["board_port"],
                "connected": self.connected,
                "connected_for_s": round(now - self.connected_since, 1) if self.connected_since else None,
                "last_rx_age_s": round(now - self.last_rx, 1) if self.last_rx else None,
                "fw_version": self.fw_version,
                "stats": self.board_stats,
                "last_error": self.last_error,
            },
            "gpio": {**self.gpio, "age_s": round(now - self.gpio_ts, 1) if self.gpio_ts else None},
            "sdr": {**self.sdr, "module_num": cfg["module_num"],
                    "age_s": round(now - self.sdr["ts"], 1) if self.sdr.get("ts") else None},
            "counters": dict(self.stats),
        }
