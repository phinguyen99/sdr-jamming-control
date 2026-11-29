"""
SDR RS422 Control Client
-------------------------
Kênh điều khiển nhị phân, request-response, TÁCH BIỆT hoàn toàn với
serial_device_client.py (đọc luồng ASCII liên tục từ đầu thu DJI).
"""
import asyncio
import concurrent.futures
import logging
import time
from collections import deque
from datetime import datetime, timezone
from typing import Dict, List, Optional

from app.services.sdr_rs422 import protocol as proto

logger = logging.getLogger(__name__)
_RESPONSE_TIMEOUT = 1.5
_LOG_MAXLEN = 200   # chỉ giữ trong bộ nhớ — phục vụ debug kết nối trực tiếp,
                     # KHÔNG phải nhật ký audit (đã có SdrRs422CommandLog trong DB)


class SdrRs422Connection:
    """1 cổng COM vật lý — có thể phục vụ nhiều module_num trên cùng bus."""

    def __init__(self, port: str, baudrate: int = 115200):
        self.port = port
        self.baudrate = baudrate
        self._ser = None
        self._lock = asyncio.Lock()               # serialize truy cập bus
        self._executor = concurrent.futures.ThreadPoolExecutor(max_workers=1)
        self._log: deque = deque(maxlen=_LOG_MAXLEN)
        self._last_error: Optional[str] = None

    def _ensure_open(self):
        import serial as pyserial
        if self._ser is None or not self._ser.is_open:
            self._ser = pyserial.Serial(
                port=self.port, baudrate=self.baudrate,
                bytesize=pyserial.EIGHTBITS, parity=pyserial.PARITY_NONE,
                stopbits=pyserial.STOPBITS_ONE, timeout=_RESPONSE_TIMEOUT,
            )
            logger.info(f"SDR RS422: opened {self.port}@{self.baudrate}")

    def _send_recv_blocking(self, frame: bytes) -> Optional[bytes]:
        self._last_error = None
        try:
            self._ensure_open()
            self._ser.reset_input_buffer()
            self._ser.write(frame)
            buf = b""
            deadline = time.time() + _RESPONSE_TIMEOUT
            while time.time() < deadline:
                chunk = self._ser.read(64)
                if chunk:
                    buf += chunk
                    if buf.endswith(proto.FRAME_TAIL) and len(buf) >= 10:
                        return buf
            self._last_error = "Timeout — không nhận được phản hồi"
            return None
        except Exception as e:
            self._last_error = f"{type(e).__name__}: {e}"
            logger.error(f"SDR RS422 ({self.port}): {e}")
            self._close()
            return None

    def _close(self):
        try:
            if self._ser and self._ser.is_open:
                self._ser.close()
        except Exception:
            pass
        self._ser = None

    async def send_command(self, frame: bytes) -> Optional[bytes]:
        async with self._lock:
            loop = asyncio.get_event_loop()
            raw = await loop.run_in_executor(self._executor, self._send_recv_blocking, frame)
        entry = {
            "ts": datetime.now(timezone.utc).isoformat(),
            "tx": proto.bytes_to_hex(frame),
            "rx": proto.bytes_to_hex(raw) if raw else None,
            "ok": raw is not None,
            "error": None if raw is not None else self._last_error,
        }
        if raw is None:
            self._log.append(entry)
            return None
        payload = proto.parse_response(raw)
        if payload is None:
            entry["ok"] = False
            logger.warning(f"SDR RS422 ({self.port}): frame lỗi CRC/format")
        self._log.append(entry)
        return payload

    def get_log(self) -> List[dict]:
        return list(self._log)

    async def close(self):
        async with self._lock:
            self._close()


class SdrRs422Manager:
    """
    Singleton — cache connection theo com_port, tránh mở lại cổng COM mỗi lệnh.

    Nhiều module (module_num khác nhau) có thể dùng chung 1 cổng COM vật lý
    (bus RS422 nhiều địa chỉ) — nên cache key là com_port, không phải module_id.
    """

    def __init__(self):
        self._connections: Dict[str, SdrRs422Connection] = {}   # key = com_port
        self._lock = asyncio.Lock()

    async def _get_connection(self, com_port: str, baudrate: int) -> SdrRs422Connection:
        async with self._lock:
            conn = self._connections.get(com_port)
            if conn is None:
                conn = SdrRs422Connection(com_port, baudrate)
                self._connections[com_port] = conn
            return conn

    async def send(self, module, frame_builder, *args) -> Optional[bytes]:
        """
        module        : đối tượng có .com_port, .baudrate, .module_num
                         (SdrRs422Module hoặc bất kỳ object nào có 3 field này)
        frame_builder : hàm build frame trong protocol.py, luôn nhận module_num
                         là tham số đầu tiên — vd proto.cmd_get_status,
                         proto.cmd_set_sdr, proto.cmd_switch_sdr_code...
        *args         : các tham số còn lại truyền tiếp cho frame_builder
                         (không tính module_num)
        """
        conn = await self._get_connection(module.com_port, module.baudrate)
        frame = frame_builder(module.module_num, *args)
        return await conn.send_command(frame)

    def get_log(self, com_port: str) -> List[dict]:
        """Log raw TX/RX gần nhất trên cổng COM này (in-memory, mất khi restart)."""
        conn = self._connections.get(com_port)
        return conn.get_log() if conn else []

    async def close_port(self, com_port: str):
        """Đóng + bỏ cache connection của 1 cổng COM — gọi khi sửa com_port/baudrate
        của module để lệnh tiếp theo mở lại đúng thông số mới thay vì dùng bản cache cũ."""
        async with self._lock:
            conn = self._connections.pop(com_port, None)
        if conn:
            await conn.close()

    async def close_all(self):
        """Đóng toàn bộ cổng COM đang mở — gọi khi shutdown nếu cần dọn dẹp tường minh."""
        async with self._lock:
            for conn in self._connections.values():
                await conn.close()
            self._connections.clear()


# Singleton dùng chung toàn app
sdr_rs422_manager = SdrRs422Manager()