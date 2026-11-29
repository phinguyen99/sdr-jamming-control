"""Doc trang thai + thong ke board (CHI LENH DOC). Chu y: board chi nhan 1 client -> dung service truoc khi chay.
   python board_stats.py [host] [port] [so_lan]"""
import socket
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
from app import protocol as P  # noqa: E402

host = sys.argv[1] if len(sys.argv) > 1 else "192.168.50.2"
port = int(sys.argv[2]) if len(sys.argv) > 2 else 5000
n = int(sys.argv[3]) if len(sys.argv) > 3 else 3

s = socket.create_connection((host, port), timeout=2)
dm = P.StreamDemux()


def ask(cmd):
    s.sendall(P.build_gw_frame(cmd))
    end = time.time() + 1.5
    while time.time() < end:
        for kind, raw in dm.feed(s.recv(4096)):
            if kind == "gw":
                return P.parse_gw_frame(raw)[1]


for _ in range(n):
    st = ask(P.GW_CMD_READ_STATE)
    d = ask(P.GW_CMD_STATS)
    be = lambda o: int.from_bytes(d[o:o + 4], "big")  # noqa: E731
    print(f"RF={st[0]} PA1={st[1]} PA2={st[2]} | uptime={be(0) / 1000:.1f}s RS422 tx={be(4)} rx={be(8)} err={be(12)}")
    time.sleep(1)
s.close()
