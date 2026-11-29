"""Doc trang thai/cau hinh khoi SDR qua gateway (CHI LENH DOC; khong bat/tat phat xa).
   Them --rewrite-same de kiem tra co GHI duoc cau hinh: ghi lai CHINH XAC gia tri hien tai (tan so, gain),
   khong doi trang thai phat. Khong bao gio gui lenh 0x04 (bat/tat phat).
   python sdr_check.py [--module 1] [--rewrite-same]"""
import argparse
import socket
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
from app import protocol as P  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("--host", default="192.168.50.2")
ap.add_argument("--port", type=int, default=5000)
ap.add_argument("--module", type=int, default=1)
ap.add_argument("--rewrite-same", action="store_true")
a = ap.parse_args()

s = socket.create_connection((a.host, a.port), timeout=2)
dm = P.StreamDemux()


def sdr(cmd, data=b""):
    f = P.build_sdr_frame(a.module, cmd, data)
    s.sendall(f)
    end = time.time() + 2
    while time.time() < end:
        s.settimeout(max(0.05, end - time.time()))
        try:
            chunk = s.recv(4096)
        except socket.timeout:
            break
        for k, raw in dm.feed(chunk):
            if k == "sdr":
                r = P.parse_sdr_frame(raw)
                print(f"   RX {P.hex_str(raw)}" + ("" if r else "  (CRC/dinh dang SAI)"))
                return r[2] if r else None
    print("   (het gio - khong phan hoi)")
    return None


print("1) Trang thai (0x03)")
p = sdr(P.SDR_CMD_GET_STATUS)
st = P.parse_status(p) if p else None
if st:
    print(f"   -> phat: {st.sdr_text} | nhiet do {st.temperature}C | canh bao: {st.alarm_text} | "
          f"BB {st.baseband_voltage_mv}mV | ADC A/B {st.adc_a_mv}/{st.adc_b_mv}mV | loi khoi tao 0x{st.init_error_code:04X}")
print("2) Phien ban (0x02)")
p = sdr(P.SDR_CMD_GET_VERSION)
if p:
    print("   ->", "".join(chr(c) if 32 <= c < 127 else "." for c in p))
print("3) Dai tan / tan so hien tai (0x3B)")
p = sdr(P.SDR_CMD_GET_FREQ_RANGE)
fr = P.parse_frequency_range(p) if p else None
if fr:
    print(f"   -> CH1 {fr.ch1_range_text()} (hien tai {fr.ch1_current_khz / 1000} MHz) | CH2 {fr.ch2_range_text()} (hien tai {fr.ch2_current_khz / 1000} MHz)")
print("4) Ma song (0x38)")
p = sdr(P.SDR_CMD_GET_CODE)
if p:
    names = {c.value: c.name for c in P.SdrCode}
    print("   -> payload", P.hex_str(p), "|", ", ".join(f"CH{i+1}={names.get(b, hex(b))}" for i, b in enumerate(p[:2])))
print("5) Gain (0x3D)")
gp = sdr(P.SDR_CMD_GET_GAIN)
if gp:
    print("   -> payload", P.hex_str(gp))

if a.rewrite_same:
    print("\n== GHI LAI GIA TRI HIEN TAI (khong doi cau hinh) ==")
    if fr:
        print("6) Dat tan so = gia tri hien tai (0x3C)")
        r = sdr(P.SDR_CMD_SET_FREQ, bytes([0]) + fr.ch1_current_khz.to_bytes(4, "big") + fr.ch2_current_khz.to_bytes(4, "big"))
        print("   ->", "chap nhan" if r is not None else "KHONG chap nhan")
    print("7) Doc lai trang thai de chac chan van TAT phat")
    p = sdr(P.SDR_CMD_GET_STATUS)
    st2 = P.parse_status(p) if p else None
    if st2:
        print(f"   -> phat: {st2.sdr_text}")
s.close()
