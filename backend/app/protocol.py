"""
protocol.py - 2 giao thuc di chung 1 ket noi TCP toi gateway STM32:

 1) Khung SDR (khoi tao nhieu) - truyen NGUYEN KHOI xuong RS422:
      7E 55 | mod | cmd | lenH lenL | data | crcL crcH | 55 7E        (CRC-16/Modbus gom 7E 55 ... het data)
 2) Khung dieu khien gateway (GPIO RF/PA, trang thai board):
      AA 55 | CMD | LEN | VALUE.. | XOR                              (XOR = CMD ^ LEN ^ VALUE..)
    CMD: 10=RF, 20=PA1, 21=PA2, 30=doc trang thai, 31=ping/phien ban, 32=thong ke
    Phan hoi: cung dinh dang; loi: CMD|0x80, LEN=1, VALUE = ma loi (1 checksum, 2 do dai/gia tri, 3 lenh la)
"""
from __future__ import annotations

from dataclasses import dataclass
from enum import IntEnum
from typing import Optional

# ═════════════════════════ Khung SDR ═════════════════════════

SDR_HEADER = bytes([0x7E, 0x55])
SDR_TAIL = bytes([0x55, 0x7E])
SDR_MAX_DATA = 1024


def crc16_modbus(data: bytes) -> int:
    crc = 0xFFFF
    for b in data:
        crc ^= b
        for _ in range(8):
            crc = (crc >> 1) ^ 0xA001 if crc & 1 else crc >> 1
    return crc & 0xFFFF


class SdrSwitch(IntEnum):
    OFF = 0x00
    BOTH_ON = 0x01
    CH1_ONLY = 0x02
    CH2_ONLY = 0x03


class SdrCode(IntEnum):
    CW = 0x00
    TBS_868 = 0x01
    TBS_915 = 0x02
    TBS_868_915 = 0x03
    ELRS_868 = 0x04
    ELRS_915 = 0x05
    ELRS_2450_A = 0x06
    ELRS_868_915 = 0x07
    TBS_ELRS_A = 0x08
    GNSS_70M = 0x09
    OFDM_5M = 0x0A
    OFDM_10M = 0x0B
    OFDM_20M = 0x0C
    OFDM_70M = 0x0D
    OFDM_100M = 0x0E
    OFDM_150M = 0x0F
    OFDM_140M = 0x10
    OFDM_200M = 0x11
    LFM_5M = 0x12
    LFM_10M = 0x13
    LFM_20M = 0x14
    LFM_70M = 0x15
    LFM_100M = 0x16
    LFM_150M = 0x17
    LFM_140M = 0x18
    LFM_200M = 0x19
    OFDM_80M = 0x1A
    TBS_ELRS_30M = 0x1D
    TBS_ELRS_60M = 0x21

    @classmethod
    def display_list(cls) -> list[dict]:
        return [{"name": i.name, "value": i.value} for i in cls]


GAIN_MIN = 1
GAIN_MAX = 35   # 0x01~0x23 theo tai lieu protocol V1.0.1 muc 18/19/20


@dataclass
class ModuleStatus:
    alarm_status: int
    init_error_code: int
    sdr_status: int
    temperature: int
    baseband_voltage_mv: int
    adc_a_mv: int
    adc_b_mv: int

    @property
    def alarm_text(self) -> str:
        names = [(0x01, "Temp"), (0x02, "Volt"), (0x04, "I"), (0x08, "T"), (0x10, "ANT")]
        parts = [n for bit, n in names if self.alarm_status & bit]
        return ", ".join(parts) if parts else "None"

    @property
    def sdr_text(self) -> str:
        return {0: "OFF", 1: "CH1+CH2 ON", 2: "CH1 ON", 3: "CH2 ON"}.get(self.sdr_status, "Unknown")


@dataclass
class FrequencyRange:
    ch1_min_khz: int
    ch1_max_khz: int
    ch2_min_khz: int
    ch2_max_khz: int
    ch1_current_khz: int
    ch2_current_khz: int

    def ch1_range_text(self) -> str:
        return f"{self.ch1_min_khz / 1000:.0f} ~ {self.ch1_max_khz / 1000:.0f} MHz"

    def ch2_range_text(self) -> str:
        return f"{self.ch2_min_khz / 1000:.0f} ~ {self.ch2_max_khz / 1000:.0f} MHz"


def build_sdr_frame(module_num: int, cmd: int, data: bytes = b"") -> bytes:
    body = SDR_HEADER + bytes([module_num & 0xFF, cmd & 0xFF, (len(data) >> 8) & 0xFF, len(data) & 0xFF]) + data
    crc = crc16_modbus(body)
    return body + bytes([crc & 0xFF, (crc >> 8) & 0xFF]) + SDR_TAIL


def parse_sdr_frame(raw: bytes) -> Optional[tuple[int, int, bytes]]:
    """Kiem tra khung SDR day du; tra (module, cmd, payload) hoac None neu sai dinh dang/CRC."""
    if len(raw) < 10 or raw[:2] != SDR_HEADER or raw[-2:] != SDR_TAIL:
        return None
    dl = (raw[4] << 8) | raw[5]
    if len(raw) != 10 + dl:
        return None
    if crc16_modbus(raw[:6 + dl]) != (raw[6 + dl] | (raw[7 + dl] << 8)):
        return None
    return raw[2], raw[3], raw[6:6 + dl]


def _u32(d: bytes, o: int) -> int:
    return d[o] << 24 | d[o + 1] << 16 | d[o + 2] << 8 | d[o + 3]


def _freq_payload(channel: int, ch1_khz: int, ch2_khz: int) -> bytes:
    return bytes([channel]) + ch1_khz.to_bytes(4, "big") + ch2_khz.to_bytes(4, "big")


# --- Lenh DOC (khong thay doi trang thai phat xa) ---
SDR_CMD_GET_VERSION = 0x02
SDR_CMD_GET_STATUS = 0x03
SDR_CMD_GET_CODE = 0x38
SDR_CMD_GET_FREQ_RANGE = 0x3B
SDR_CMD_GET_GAIN = 0x3D
# --- Lenh GHI ---
SDR_CMD_SET_SWITCH = 0x04
SDR_CMD_SET_CODE = 0x39
SDR_CMD_SET_DEFAULT_CODE = 0x3A
SDR_CMD_SET_FREQ = 0x3C
SDR_CMD_SET_GAIN = 0x3E
SDR_CMD_SAVE_GAIN = 0x44
SDR_CMD_SET_DEFAULT_FREQ = 0x45
SDR_CMD_CONFIG_MODULE_NUM = 0x01

SDR_READ_ONLY_CMDS = frozenset({SDR_CMD_GET_VERSION, SDR_CMD_GET_STATUS, SDR_CMD_GET_CODE,
                                SDR_CMD_GET_FREQ_RANGE, SDR_CMD_GET_GAIN})


def parse_status(p: bytes) -> Optional[ModuleStatus]:
    if not p or len(p) < 13:
        return None
    temp = p[4] if p[4] < 128 else p[4] - 256
    return ModuleStatus(p[0], (p[1] << 8) | p[2], p[3], temp, _u32(p, 5), (p[9] << 8) | p[10], (p[11] << 8) | p[12])


def parse_frequency_range(p: bytes) -> Optional[FrequencyRange]:
    if not p or len(p) < 24:
        return None
    return FrequencyRange(_u32(p, 0), _u32(p, 4), _u32(p, 8), _u32(p, 12), _u32(p, 16), _u32(p, 20))


# ═════════════════════════ Khung dieu khien gateway ═════════════════════════

GW_HDR = bytes([0xAA, 0x55])
GW_CMD_RF = 0x10
GW_CMD_PA1 = 0x20
GW_CMD_PA2 = 0x21
GW_CMD_READ_STATE = 0x30
GW_CMD_PING = 0x31
GW_CMD_STATS = 0x32
GW_ERR_FLAG = 0x80
GW_ERRORS = {1: "sai checksum", 2: "sai độ dài/giá trị", 3: "lệnh không hỗ trợ"}
GW_WRITE_CMDS = frozenset({GW_CMD_RF, GW_CMD_PA1, GW_CMD_PA2})


def gw_xor(cmd: int, data: bytes) -> int:
    x = cmd ^ len(data)
    for b in data:
        x ^= b
    return x & 0xFF


def build_gw_frame(cmd: int, data: bytes = b"\x00") -> bytes:
    return GW_HDR + bytes([cmd, len(data)]) + data + bytes([gw_xor(cmd, data)])


def parse_gw_frame(raw: bytes) -> Optional[tuple[int, bytes]]:
    """Tra (cmd, data) neu hop le (dung header + do dai + XOR)."""
    if len(raw) < 5 or raw[:2] != GW_HDR:
        return None
    n = raw[3]
    if len(raw) != 5 + n:
        return None
    cmd, data = raw[2], raw[4:4 + n]
    if gw_xor(cmd, data) != raw[4 + n]:
        return None
    return cmd, data


class StreamDemux:
    """Tach luong byte tu board thanh cac khung gateway (AA 55) va khung SDR (7E 55).
    Khung SDR duoc cat theo truong do dai nen byte AA 55 nam trong data/CRC khong bi nham."""

    def __init__(self) -> None:
        self.buf = bytearray()
        self.junk = 0

    def feed(self, data: bytes) -> list[tuple[str, bytes]]:
        self.buf += data
        out: list[tuple[str, bytes]] = []
        b = self.buf
        while b:
            if b[0] == 0xAA:
                if len(b) < 2:
                    break
                if b[1] != 0x55:
                    del b[0]; self.junk += 1; continue
                if len(b) < 4:
                    break
                total = 5 + b[3]
                if b[3] > 32:                       # do dai vo ly -> khong phai khung gateway
                    del b[0]; self.junk += 1; continue
                if len(b) < total:
                    break
                out.append(("gw", bytes(b[:total])))
                del b[:total]
            elif b[0] == 0x7E:
                if len(b) < 2:
                    break
                if b[1] != 0x55:
                    del b[0]; self.junk += 1; continue
                if len(b) < 6:
                    break
                dl = (b[4] << 8) | b[5]
                if dl > SDR_MAX_DATA:
                    del b[0]; self.junk += 1; continue
                total = 10 + dl
                if len(b) < total:
                    break
                out.append(("sdr", bytes(b[:total])))
                del b[:total]
            else:
                del b[0]; self.junk += 1
        return out


def hex_str(d: bytes) -> str:
    return " ".join(f"{x:02X}" for x in d)


if __name__ == "__main__":
    # Tu kiem tra: cac vector da biet cua giao thuc SDR (khop tools/sdr_test.py cua UAV-Tracker)
    cases = [
        (build_sdr_frame(0, 0x01, bytes([1])), "7E 55 00 01 00 01 01 48 AE 55 7E"),
        (build_sdr_frame(1, SDR_CMD_GET_VERSION), "7E 55 01 02 00 00 A6 35 55 7E"),
        (build_sdr_frame(1, SDR_CMD_GET_STATUS), "7E 55 01 03 00 00 F7 F5 55 7E"),
        (build_sdr_frame(1, SDR_CMD_SET_SWITCH, bytes([1])), "7E 55 01 04 00 01 01 75 A2 55 7E"),
        (build_sdr_frame(1, SDR_CMD_SET_SWITCH, bytes([0])), "7E 55 01 04 00 01 00 B4 62 55 7E"),
    ]
    ok = True
    for got, exp in cases:
        good = hex_str(got) == exp
        ok &= good
        print("OK  " if good else "FAIL", hex_str(got))
    print("All passed" if ok else "FAILED")
