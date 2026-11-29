"""
test_gateway.py - kiem tra gateway STM32 (NUCLEO-F767ZI) tu may tinh (IP may: 192.168.50.x).

MAC DINH CHI DOC - khong bao gio bat/tat RF, PA hay phat xa:
  1) ping ICMP toi board
  2) mo TCP toi board:5000
  3) lenh gateway: PING (phien ban), READ_STATE (trang thai RF/PA1/PA2), STATS (thong ke board)
  4) kiem tra tinh toan ven phan tich goi: sai XOR / lenh la -> board phai bao loi, KHONG thuc hien gi
  5) duong RS422: gui khung SDR DOC (get_version, get_status, get_frequency_range) xuong khoi SDR,
     doi chieu bo dem TX/RX RS422 cua board de biet byte co that su ra day hay khong

Lenh DIEU KHIEN (bat/tat) chi chay khi ban tu chi dinh ro rang:
  python test_gateway.py --set pa1=1 --i-confirm-hardware-action

LUU Y: board chi nhan 1 client TCP. Khi script nay ket noi, no THAY THE ket noi cua dich vu
SdrJamming-Control (va firmware tat PA1/PA2 luc do). Hay dung dich vu truoc khi chay thu cong,
hoac dung giao dien web thay vi script nay khi dich vu dang chay.
"""
from __future__ import annotations

import argparse
import platform
import socket
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
from app import protocol as P  # noqa: E402

OK, FAIL, WARN, INFO = "[ OK ]", "[FAIL]", "[WARN]", "[ .. ]"
results: list[tuple[str, bool]] = []


def report(tag: str, name: str, detail: str = "") -> None:
    print(f"{tag} {name}" + (f" - {detail}" if detail else ""))
    if tag in (OK, FAIL):
        results.append((name, tag == OK))


class Board:
    def __init__(self, host: str, port: int, timeout: float = 2.0):
        self.s = socket.create_connection((host, port), timeout=timeout)
        self.s.settimeout(timeout)
        self.demux = P.StreamDemux()
        self.pending: list[tuple[str, bytes]] = []

    def close(self):
        self.s.close()

    def _read_until(self, kind: str, timeout: float):
        end = time.time() + timeout
        while time.time() < end:
            for i, (k, raw) in enumerate(self.pending):
                if k == kind:
                    return self.pending.pop(i)[1]
            self.s.settimeout(max(0.05, end - time.time()))
            try:
                d = self.s.recv(4096)
            except socket.timeout:
                break
            if not d:
                raise ConnectionError("board dong ket noi")
            self.pending += self.demux.feed(d)
        return None

    def gw(self, cmd: int, value: bytes = b"\x00", raw: bytes | None = None, timeout: float = 1.5):
        """Gui khung gateway, tra (cmd_phan_hoi, data) hoac None neu het gio."""
        self.pending.clear()
        self.s.sendall(raw if raw is not None else P.build_gw_frame(cmd, value))
        r = self._read_until("gw", timeout)
        return P.parse_gw_frame(r) if r else None

    def sdr(self, frame: bytes, timeout: float = 2.0):
        self.pending.clear()
        self.s.sendall(frame)
        r = self._read_until("sdr", timeout)
        return r


def ping(host: str) -> bool:
    cmd = ["ping", "-n", "3", "-w", "1000", host] if platform.system() == "Windows" else ["ping", "-c", "3", host]
    out = subprocess.run(cmd, capture_output=True, text=True).stdout.lower()
    # Windows tra returncode 0 ca khi 'Destination host unreachable' -> bat buoc phai co 'ttl='
    return "ttl=" in out and "unreachable" not in out


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--host", default="192.168.50.2")
    ap.add_argument("--port", type=int, default=5000)
    ap.add_argument("--module", type=int, default=1, help="dia chi khoi SDR tren RS422 (module_num)")
    ap.add_argument("--set", action="append", default=[], metavar="rf|pa1|pa2=0|1",
                    help="DIEU KHIEN GPIO (chi chay kem --i-confirm-hardware-action)")
    ap.add_argument("--i-confirm-hardware-action", action="store_true")
    a = ap.parse_args()

    print(f"== Kiem tra gateway {a.host}:{a.port} ==\n")

    # 1) ICMP
    if ping(a.host):
        report(OK, "Ping ICMP", a.host)
    else:
        report(FAIL, "Ping ICMP", f"khong thay {a.host} - kiem tra cap, IP may (192.168.50.x/24), firmware")
        return 1

    # 2) TCP
    try:
        b = Board(a.host, a.port)
        report(OK, "Mo ket noi TCP", f"{a.host}:{a.port}")
    except OSError as e:
        report(FAIL, "Mo ket noi TCP", str(e))
        return 1

    try:
        # 3) lenh gateway (DOC)
        r = b.gw(P.GW_CMD_PING)
        if r and r[0] == P.GW_CMD_PING and len(r[1]) == 2:
            report(OK, "Gateway PING", f"firmware v{r[1][0]}.{r[1][1]}")
        else:
            report(FAIL, "Gateway PING", f"phan hoi khong dung: {r}")

        r = b.gw(P.GW_CMD_READ_STATE)
        if r and r[0] == P.GW_CMD_READ_STATE and len(r[1]) == 3:
            rf, pa1, pa2 = r[1]
            report(OK, "Doc trang thai GPIO", f"RF(PC9)={rf}  PA1(PC11)={pa1}  PA2(PC10)={pa2}")
            if pa1 or pa2:
                report(WARN, "Nguon PA dang BAT", "chi bao thong tin - script khong tu tat")
        else:
            report(FAIL, "Doc trang thai GPIO", f"phan hoi khong dung: {r}")

        stats0 = b.gw(0x32)
        if stats0 and len(stats0[1]) == 16:
            d = stats0[1]
            be = lambda o: int.from_bytes(d[o:o + 4], "big")  # noqa: E731
            tx0, rx0, err0 = be(4), be(8), be(12)
            report(OK, "Doc thong ke board", f"uptime={be(0) / 1000:.1f}s  RS422 TX={tx0} RX={rx0} loi={err0}")
        else:
            report(FAIL, "Doc thong ke board", f"phan hoi khong dung: {stats0}")
            tx0 = rx0 = 0

        # 4) tinh toan ven phan tich goi (chi dung lenh DOC de khong the gay tac dong phan cung)
        bad = bytearray(P.build_gw_frame(P.GW_CMD_READ_STATE))
        bad[-1] ^= 0xFF
        r = b.gw(0, raw=bytes(bad))
        if r and r[0] == (P.GW_CMD_READ_STATE | 0x80) and r[1][:1] == b"\x01":
            report(OK, "Goi sai XOR bi tu choi", "board tra loi 'sai checksum'")
        else:
            report(FAIL, "Goi sai XOR bi tu choi", f"phan hoi: {r}")
        r = b.gw(0x7F)
        if r and r[0] == (0x7F | 0x80) and r[1][:1] == b"\x03":
            report(OK, "Lenh la bi tu choi", "board tra loi 'lenh khong ho tro'")
        else:
            report(FAIL, "Lenh la bi tu choi", f"phan hoi: {r}")

        # 5) duong RS422 -> khoi SDR (chi lenh DOC)
        print(f"\n{INFO} RS422: gui lenh DOC xuong khoi SDR (module #{a.module}) qua MAX490...")
        got_any = False
        for name, frame in (("get_version", P.build_sdr_frame(a.module, P.SDR_CMD_GET_VERSION)),
                            ("get_status", P.build_sdr_frame(a.module, P.SDR_CMD_GET_STATUS)),
                            ("get_frequency_range", P.build_sdr_frame(a.module, P.SDR_CMD_GET_FREQ_RANGE))):
            raw = b.sdr(frame)
            if raw is None:
                report(WARN, f"SDR {name}", "khong co phan hoi tu khoi SDR (het gio 2s)")
                continue
            parsed = P.parse_sdr_frame(raw)
            if parsed is None:
                report(FAIL, f"SDR {name}", f"khung tra ve loi CRC/dinh dang: {P.hex_str(raw)}")
                continue
            got_any = True
            _, cmd, payload = parsed
            extra = ""
            if cmd == P.SDR_CMD_GET_STATUS and (st := P.parse_status(payload)):
                extra = f"{st.sdr_text}, {st.temperature}C, canh bao={st.alarm_text}, {st.baseband_voltage_mv}mV"
            elif cmd == P.SDR_CMD_GET_FREQ_RANGE and (fr := P.parse_frequency_range(payload)):
                extra = f"CH1 {fr.ch1_range_text()}, CH2 {fr.ch2_range_text()}"
            elif cmd == P.SDR_CMD_GET_VERSION:
                extra = "".join(chr(c) if 32 <= c < 127 else "." for c in payload) + f"  [{P.hex_str(payload)}]"
            report(OK, f"SDR {name}", extra)

        s1 = b.gw(0x32)
        if s1 and len(s1[1]) == 16:
            d = s1[1]
            tx1 = int.from_bytes(d[4:8], "big"); rx1 = int.from_bytes(d[8:12], "big"); err1 = int.from_bytes(d[12:16], "big")
            sent = tx1 - tx0
            report(OK if sent >= 30 else FAIL, "Byte ra cong RS422 (USART6/DMA)", f"TX +{sent} byte (can >= 30)")
            report(OK if rx1 > rx0 else WARN, "Byte vao cong RS422", f"RX +{rx1 - rx0} byte" +
                   ("" if rx1 > rx0 else "  -> khoi SDR chua noi/ chua cap nguon/ sai day RO-DI MAX490/ sai dia chi module"))
            if err1 > err0:
                report(WARN, "Loi khung RS422", f"+{err1 - err0} (sai baudrate/ nhieu day)")
        if not got_any:
            print(f"{INFO} Khong nhan duoc khung SDR nao: kiem tra day RS422 (A/B/Y/Z), nguon khoi SDR, MAX490 va dia chi --module.")

        # 6) lenh DIEU KHIEN (chi khi duoc yeu cau tuong minh)
        if a.set:
            if not a.i_confirm_hardware_action:
                report(WARN, "Bo qua --set", "can them --i-confirm-hardware-action de xac nhan day la thao tac phan cung that")
            else:
                names = {"rf": P.GW_CMD_RF, "pa1": P.GW_CMD_PA1, "pa2": P.GW_CMD_PA2}
                for item in a.set:
                    k, _, v = item.partition("=")
                    if k not in names or v not in ("0", "1"):
                        report(FAIL, f"--set {item}", "cu phap: rf|pa1|pa2=0|1")
                        continue
                    r = b.gw(names[k], bytes([int(v)]))
                    ok = bool(r and r[0] == names[k] and r[1] == bytes([int(v)]))
                    report(OK if ok else FAIL, f"DIEU KHIEN {k}={v}", f"doc lai: {r}")
    except (ConnectionError, OSError) as e:
        report(FAIL, "Ket noi bi ngat giua chung", str(e))
    finally:
        b.close()

    bad = [n for n, ok in results if not ok]
    print(f"\n== Ket qua: {len(results) - len(bad)}/{len(results)} dat" + (f"; loi: {', '.join(bad)}" if bad else "") + " ==")
    return 0 if not bad else 2


if __name__ == "__main__":
    sys.exit(main())
