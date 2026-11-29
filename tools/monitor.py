"""Doc log debug cua firmware qua cong COM ao ST-Link (USART3, 115200).
   python monitor.py [COMx] [giay]"""
import sys
import time

import serial

port = sys.argv[1] if len(sys.argv) > 1 else "COM8"
secs = float(sys.argv[2]) if len(sys.argv) > 2 else 20

t_end = time.time() + secs
ser = None
while time.time() < t_end and ser is None:
    try:
        ser = serial.Serial(port, 115200, timeout=0.2)
    except Exception:
        time.sleep(0.2)
if ser is None:
    sys.exit(f"Khong mo duoc {port}")
print(f"[monitor] {port} mo, doc {secs:.0f}s", flush=True)
while time.time() < t_end:
    try:
        d = ser.read(256)
    except Exception as e:
        print(f"[monitor] loi doc: {e}", flush=True)
        time.sleep(0.3)
        try:
            ser.close()
            ser = serial.Serial(port, 115200, timeout=0.2)
        except Exception:
            pass
        continue
    if d:
        sys.stdout.write(d.decode("utf-8", errors="replace"))
        sys.stdout.flush()
