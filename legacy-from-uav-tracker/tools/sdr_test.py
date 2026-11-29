"""
SDR Counter-UAV Digital Source Module
Communication protocol V1.0.1 (RS422)
Frame: 7E 55 | ModuleNum(1) | CmdCode(1) | DataLen(2) | Data(N) | CRC16-Modbus(2) | 55 7E

CRC-16 Modbus covers: 7E 55 + ModuleNum + CmdCode + DataLen + Data
(the frame header IS included in the CRC calculation)
"""
from __future__ import annotations
from dataclasses import dataclass
from enum import IntEnum
from typing import Optional


# ─── CRC-16 Modbus ────────────────────────────────────────────────────────────

def crc16_modbus(data: bytes) -> int:
    crc = 0xFFFF
    for b in data:
        crc ^= b
        for _ in range(8):
            if crc & 1:
                crc = (crc >> 1) ^ 0xA001
            else:
                crc >>= 1
    return crc & 0xFFFF


# ─── Enums ────────────────────────────────────────────────────────────────────

class JammingSwitch(IntEnum):
    OFF      = 0x00
    BOTH_ON  = 0x01
    CH1_ONLY = 0x02
    CH2_ONLY = 0x03


class JammingCode(IntEnum):
    CW           = 0x00
    TBS_868      = 0x01
    TBS_915      = 0x02
    TBS_868_915  = 0x03
    ELRS_868     = 0x04
    ELRS_915     = 0x05
    ELRS_2450_A  = 0x06
    ELRS_868_915 = 0x07
    TBS_ELRS_A   = 0x08
    GNSS_70M     = 0x09
    OFDM_5M      = 0x0A
    OFDM_10M     = 0x0B
    OFDM_20M     = 0x0C
    OFDM_70M     = 0x0D
    OFDM_100M    = 0x0E
    OFDM_150M    = 0x0F
    OFDM_140M    = 0x10
    OFDM_200M    = 0x11
    LFM_5M       = 0x12
    LFM_10M      = 0x13
    LFM_20M      = 0x14
    LFM_70M      = 0x15
    LFM_100M     = 0x16
    LFM_150M     = 0x17
    LFM_140M     = 0x18
    LFM_200M     = 0x19
    OFDM_80M     = 0x1A
    TBS_ELRS_30M = 0x1D
    TBS_ELRS_60M = 0x21

    @classmethod
    def display_list(cls) -> list[tuple[str, int]]:
        return [(item.name, item.value) for item in cls]


# ─── Parsed responses ─────────────────────────────────────────────────────────

@dataclass
class ModuleStatus:
    alarm_status: int
    init_error_code: int
    jamming_status: int
    temperature: int        # signed, Celsius
    baseband_voltage_mv: int
    adc_a_mv: int
    adc_b_mv: int

    @property
    def bb_temp_alarm(self)  -> bool: return bool(self.alarm_status & 0x01)
    @property
    def bb_volt_alarm(self)  -> bool: return bool(self.alarm_status & 0x02)
    @property
    def i_alarm(self)        -> bool: return bool(self.alarm_status & 0x04)
    @property
    def t_alarm(self)        -> bool: return bool(self.alarm_status & 0x08)
    @property
    def ant_alarm(self)      -> bool: return bool(self.alarm_status & 0x10)
    @property
    def has_alarm(self)      -> bool: return self.alarm_status != 0

    @property
    def alarm_text(self) -> str:
        parts = []
        if self.bb_temp_alarm: parts.append("Temp")
        if self.bb_volt_alarm: parts.append("Volt")
        if self.i_alarm:       parts.append("I")
        if self.t_alarm:       parts.append("T")
        if self.ant_alarm:     parts.append("ANT")
        return ", ".join(parts) if parts else "None"

    @property
    def jamming_text(self) -> str:
        return {0: "OFF", 1: "CH1+CH2 ON", 2: "CH1 ON", 3: "CH2 ON"}.get(self.jamming_status, "Unknown")


@dataclass
class FrequencyRange:
    ch1_min_khz: int
    ch1_max_khz: int
    ch2_min_khz: int
    ch2_max_khz: int
    ch1_current_khz: int
    ch2_current_khz: int

    def ch1_range_text(self) -> str:
        return f"{self.ch1_min_khz/1000:.0f} ~ {self.ch1_max_khz/1000:.0f} MHz"

    def ch2_range_text(self) -> str:
        return f"{self.ch2_min_khz/1000:.0f} ~ {self.ch2_max_khz/1000:.0f} MHz"


# ─── Protocol builder / parser ────────────────────────────────────────────────

FRAME_HEADER = bytes([0x7E, 0x55])
FRAME_TAIL   = bytes([0x55, 0x7E])


def build_frame(module_num: int, cmd_code: int, data: bytes = b"") -> bytes:
    data_len = len(data)
    len_hi   = (data_len >> 8) & 0xFF
    len_lo   = data_len & 0xFF

    # CRC covers FRAME_HEADER + everything up to (not including) CRC itself
    crc_body = FRAME_HEADER + bytes([module_num, cmd_code, len_hi, len_lo]) + data
    crc = crc16_modbus(crc_body)

    return crc_body + bytes([crc & 0xFF, (crc >> 8) & 0xFF]) + FRAME_TAIL


def parse_response(raw: bytes) -> Optional[bytes]:
    """Validate frame and return payload bytes, or None on error."""
    if len(raw) < 10:
        return None
    if raw[:2] != FRAME_HEADER or raw[-2:] != FRAME_TAIL:
        return None
    data_len = (raw[4] << 8) | raw[5]
    if len(raw) != 10 + data_len:
        return None
    # CRC covers header + module + cmd + datalen + data
    crc_body  = raw[:6 + data_len]
    crc_calc  = crc16_modbus(crc_body)
    crc_frame = raw[6 + data_len] | (raw[7 + data_len] << 8)
    if crc_calc != crc_frame:
        return None
    return raw[6:6 + data_len]


def bytes_to_hex(data: bytes) -> str:
    return " ".join(f"{b:02X}" for b in data)


def _u32_be(data: bytes, offset: int) -> int:
    return (data[offset] << 24 | data[offset+1] << 16 |
            data[offset+2] << 8  | data[offset+3])


# ─── Command builders ─────────────────────────────────────────────────────────

def cmd_config_module_number(new_module_num: int) -> bytes:
    return build_frame(0x00, 0x01, bytes([new_module_num]))

def cmd_get_version(module_num: int) -> bytes:
    return build_frame(module_num, 0x02)

def cmd_get_status(module_num: int) -> bytes:
    return build_frame(module_num, 0x03)

def cmd_set_jamming(module_num: int, sw: JammingSwitch) -> bytes:
    return build_frame(module_num, 0x04, bytes([int(sw)]))

def cmd_get_jamming_code(module_num: int) -> bytes:
    return build_frame(module_num, 0x38)

def cmd_switch_jamming_code(module_num: int, channel: int, code: JammingCode) -> bytes:
    """channel: 0=CH1, 1=CH2"""
    return build_frame(module_num, 0x39, bytes([channel, int(code)]))

def cmd_set_default_jamming_code(module_num: int, channel: int,
                                  ch1: JammingCode, ch2: JammingCode) -> bytes:
    """channel: 0=both, 1=CH1 only, 2=CH2 only"""
    return build_frame(module_num, 0x3A, bytes([channel, int(ch1), int(ch2)]))

def cmd_get_frequency_range(module_num: int) -> bytes:
    return build_frame(module_num, 0x3B)

def _freq_payload(channel: int, ch1_khz: int, ch2_khz: int) -> bytes:
    return bytes([
        channel,
        (ch1_khz >> 24) & 0xFF, (ch1_khz >> 16) & 0xFF,
        (ch1_khz >>  8) & 0xFF,  ch1_khz        & 0xFF,
        (ch2_khz >> 24) & 0xFF, (ch2_khz >> 16) & 0xFF,
        (ch2_khz >>  8) & 0xFF,  ch2_khz        & 0xFF,
    ])

def cmd_set_frequency(module_num: int, channel: int,
                      ch1_khz: int, ch2_khz: int) -> bytes:
    return build_frame(module_num, 0x3C, _freq_payload(channel, ch1_khz, ch2_khz))

def cmd_set_default_frequency(module_num: int, channel: int,
                               ch1_khz: int, ch2_khz: int) -> bytes:
    return build_frame(module_num, 0x45, _freq_payload(channel, ch1_khz, ch2_khz))

def cmd_get_gain(module_num: int) -> bytes:
    return build_frame(module_num, 0x3D)

def cmd_set_gain(module_num: int, channel: int,
                 ch1_gain: int, ch2_gain: int) -> bytes:
    return build_frame(module_num, 0x3E, bytes([channel, ch1_gain, ch2_gain]))

def cmd_save_gain(module_num: int, channel: int,
                  ch1_gain: int, ch2_gain: int) -> bytes:
    return build_frame(module_num, 0x44, bytes([channel, ch1_gain, ch2_gain]))


# ─── Response parsers ─────────────────────────────────────────────────────────

def parse_status(payload: bytes) -> Optional[ModuleStatus]:
    if not payload or len(payload) < 13:
        return None
    temp = payload[4] if payload[4] < 128 else payload[4] - 256
    return ModuleStatus(
        alarm_status        = payload[0],
        init_error_code     = (payload[1] << 8) | payload[2],
        jamming_status      = payload[3],
        temperature         = temp,
        baseband_voltage_mv = _u32_be(payload, 5),
        adc_a_mv            = (payload[9]  << 8) | payload[10],
        adc_b_mv            = (payload[11] << 8) | payload[12],
    )


def parse_frequency_range(payload: bytes) -> Optional[FrequencyRange]:
    if not payload or len(payload) < 24:
        return None
    return FrequencyRange(
        ch1_min_khz     = _u32_be(payload,  0),
        ch1_max_khz     = _u32_be(payload,  4),
        ch2_min_khz     = _u32_be(payload,  8),
        ch2_max_khz     = _u32_be(payload, 12),
        ch1_current_khz = _u32_be(payload, 16),
        ch2_current_khz = _u32_be(payload, 20),
    )


# ─── Self-test ────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    tests = [
        ("Config module #1",  cmd_config_module_number(1),        "7E 55 00 01 00 01 01 48 AE 55 7E"),
        ("Get version mod1",  cmd_get_version(1),                 "7E 55 01 02 00 00 A6 35 55 7E"),
        ("Get status mod1",   cmd_get_status(1),                  "7E 55 01 03 00 00 F7 F5 55 7E"),
        ("Jamming BOTH ON",   cmd_set_jamming(1, JammingSwitch.BOTH_ON),  "7E 55 01 04 00 01 01 75 A2 55 7E"),
        ("Jamming OFF",       cmd_set_jamming(1, JammingSwitch.OFF),      "7E 55 01 04 00 01 00 B4 62 55 7E"),
    ]
    all_ok = True
    for name, got, expected in tests:
        result = bytes_to_hex(got)
        ok = result == expected
        all_ok = all_ok and ok
        print(f"{'OK  ' if ok else 'FAIL'} {name}")
        if not ok:
            print(f"     got:      {result}")
            print(f"     expected: {expected}")
    print()
    print("All tests passed!" if all_ok else "Some tests FAILED.")