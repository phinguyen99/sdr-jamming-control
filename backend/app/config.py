"""config.py - cau hinh luu o data/config.json (sua duoc qua API), mac dinh theo thiet ke phan cung."""
from __future__ import annotations

import ipaddress
import json
import os
import re
import threading
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = Path(os.environ.get("JAM_DATA_DIR", ROOT / "data"))

DEFAULTS: dict[str, Any] = {
    "board_host": "192.168.50.2",        # STM32 NUCLEO-F767ZI (IP tinh)
    "board_port": 5000,                  # TCP server tren board
    "module_num": 1,                     # dia chi khoi SDR tren bus RS422
    "poll_interval_s": 2.0,              # chu ky doc trang thai GPIO (RF/PA)
    "sdr_poll_interval_s": 5.0,          # chu ky doc trang thai khoi SDR (chi LENH DOC)
    "tracker_url": "http://127.0.0.1:8000",   # UAV-Tracker: noi giu CSDL tai khoan dung chung
    # Lien ket dieu huong tren header giao dien (chi de hien thi, trinh duyet mo tab moi).
    # De trong => giao dien tu suy ra "<giao-thuc>//<hostname-dang-mo>:<cong-mac-dinh>".
    "tracker_ui_url": "",                # giao dien UAV-Tracker (mac dinh :5173)
    "iq_ui_url": "",                     # giao dien iq-stft-ai (mac dinh :5174)
}

_HOST_RE = re.compile(r"^[A-Za-z0-9]([A-Za-z0-9.-]{0,251}[A-Za-z0-9])?$")


class ConfigError(ValueError):
    pass


def _validate(cfg: dict[str, Any]) -> dict[str, Any]:
    out = dict(cfg)
    host = str(out["board_host"]).strip()
    try:
        ipaddress.ip_address(host)
    except ValueError:
        if not _HOST_RE.match(host):
            raise ConfigError("board_host không hợp lệ")
    out["board_host"] = host
    for key, lo, hi in (("board_port", 1, 65535), ("module_num", 0, 255)):
        try:
            v = int(out[key])
        except (TypeError, ValueError):
            raise ConfigError(f"{key} phải là số nguyên")
        if not lo <= v <= hi:
            raise ConfigError(f"{key} phải trong khoảng {lo}..{hi}")
        out[key] = v
    for key, lo, hi in (("poll_interval_s", 0.5, 60.0), ("sdr_poll_interval_s", 1.0, 300.0)):
        try:
            v = float(out[key])
        except (TypeError, ValueError):
            raise ConfigError(f"{key} phải là số")
        if not lo <= v <= hi:
            raise ConfigError(f"{key} phải trong khoảng {lo}..{hi}")
        out[key] = v
    url = str(out["tracker_url"]).strip().rstrip("/")
    if not re.match(r"^https?://[^\s/]+", url):
        raise ConfigError("tracker_url phải bắt đầu bằng http:// hoặc https://")
    out["tracker_url"] = url
    for key in ("tracker_ui_url", "iq_ui_url"):
        ui = str(out.get(key) or "").strip().rstrip("/")
        if ui and not re.match(r"^https?://[^\s/]+$|^https?://[^\s/]+/\S*$", ui):
            raise ConfigError(f"{key} phải để trống hoặc bắt đầu bằng http:// hoặc https://")
        out[key] = ui
    return out


class ConfigStore:
    def __init__(self, path: Path | None = None):
        self.path = path or (DATA_DIR / "config.json")
        self._lock = threading.Lock()
        self._cfg = dict(DEFAULTS)
        self.load()

    def load(self) -> None:
        with self._lock:
            if self.path.exists():
                try:
                    stored = json.loads(self.path.read_text(encoding="utf-8"))
                    merged = {**DEFAULTS, **{k: v for k, v in stored.items() if k in DEFAULTS}}
                    self._cfg = _validate(merged)
                except (OSError, ValueError, ConfigError):
                    self._cfg = dict(DEFAULTS)     # file hong -> dung mac dinh, khong lam sap service
            env_host = os.environ.get("JAM_BOARD_HOST")
            env_port = os.environ.get("JAM_BOARD_PORT")
            if env_host or env_port:
                tmp = dict(self._cfg)
                if env_host:
                    tmp["board_host"] = env_host
                if env_port:
                    tmp["board_port"] = env_port
                self._cfg = _validate(tmp)

    def get(self) -> dict[str, Any]:
        with self._lock:
            return dict(self._cfg)

    def __getitem__(self, k: str) -> Any:
        with self._lock:
            return self._cfg[k]

    def update(self, changes: dict[str, Any]) -> dict[str, Any]:
        with self._lock:
            unknown = set(changes) - set(DEFAULTS)
            if unknown:
                raise ConfigError(f"trường không tồn tại: {', '.join(sorted(unknown))}")
            new = _validate({**self._cfg, **changes})
            self.path.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.path.with_suffix(".tmp")
            tmp.write_text(json.dumps(new, indent=2, ensure_ascii=False), encoding="utf-8")
            os.replace(tmp, self.path)
            self._cfg = new
            return dict(new)
