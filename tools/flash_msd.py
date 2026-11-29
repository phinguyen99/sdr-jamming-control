"""
Nap firmware .bin vao NUCLEO qua o dia mass-storage cua ST-Link (kieu keo-tha).
Khong can driver, khong can quyen admin.

  python flash_msd.py firmware/build/jamming_gateway.bin [--drive E:]

Sau khi chep, ST-Link tu lap trinh chip va khoi dong lai o dia; neu that bai se co FAIL.TXT.
"""
import argparse
import ctypes
import os
import shutil
import sys
import time


def find_nucleo_drive():
    """Tim o dia FAT co nhan STLINK*/NODE_*/NUCLEO* (ST-Link V2-1 mbed MSD)."""
    buf = ctypes.create_unicode_buffer(261)
    for letter in "DEFGHIJKLMNOPQRSTUVWXYZ":
        root = f"{letter}:\\"
        if not os.path.exists(root):
            continue
        ctypes.windll.kernel32.GetVolumeInformationW(root, buf, 261, None, None, None, None, 0)
        label = buf.value.upper()
        if label.startswith(("STLINK", "NODE_", "NUCLEO")) and os.path.exists(os.path.join(root, "DETAILS.TXT")):
            return f"{letter}:"
    return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("bin")
    ap.add_argument("--drive", default=None)
    a = ap.parse_args()

    if not os.path.isfile(a.bin):
        sys.exit(f"Khong thay file {a.bin}")
    drive = a.drive or find_nucleo_drive()
    if not drive:
        sys.exit("Khong tim thay o dia ST-Link (STLINKV2-1 / NODE_F767ZI). Kiem tra cap USB ST-Link.")
    root = drive.rstrip("\\") + "\\"
    size = os.path.getsize(a.bin)
    print(f"Nap {a.bin} ({size} byte) -> {root}")

    dst = os.path.join(root, os.path.basename(a.bin))
    shutil.copyfile(a.bin, dst)

    # ST-Link lap trinh xong thi xoa file .bin khoi o dia roi khoi dong lai chip (o dia co the nhay mat ngan)
    t0 = time.time()
    consumed = False
    while time.time() - t0 < 40:
        try:
            if not os.path.exists(dst):
                consumed = True
                break
        except OSError:
            consumed = True      # o dia dang khoi dong lai
            break
        if os.path.exists(os.path.join(root, "FAIL.TXT")):
            break
        time.sleep(0.25)
    time.sleep(1.5)

    fail = os.path.join(root, "FAIL.TXT")
    if os.path.exists(fail):
        print("THAT BAI:\n" + open(fail, errors="replace").read())
        sys.exit(2)
    if not consumed:
        print("Canh bao: ST-Link chua xoa file .bin sau 40s - chua chac da nap xong.")
        sys.exit(3)
    print("Nap xong, chip da reset va chay firmware moi.")


if __name__ == "__main__":
    main()
