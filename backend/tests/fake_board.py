"""
fake_board.py - gia lap board STM32 gateway + khoi SDR sau RS422 de test backend KHONG can phan cung.
Chay rieng:  python -m tests.fake_board 15000     (trong thu muc backend)
Hanh vi bam sat firmware: 1 client (client moi thay the), mat ket noi -> PA1/PA2 ve 0,
khung SDR truyen nguyen khoi theo do dai, khung GPIO AA 55 co XOR.
"""
from __future__ import annotations

import asyncio
import sys

from app import protocol as P


class FakeBoard:
    def __init__(self, sdr_online: bool = True):
        self.rf = self.pa1 = self.pa2 = 0
        self.sdr_online = sdr_online
        self.sdr_switch = 0
        self.sdr_codes = [0, 0]
        self.freq = [915000, 915000]
        self.gain = [10, 10]
        self.rs422_tx: list[bytes] = []      # khung SDR da "gui xuong RS422"
        self.gw_cmds: list[tuple[int, bytes]] = []
        self.clients: list[asyncio.StreamWriter] = []
        self.server: asyncio.AbstractServer | None = None
        self.port = 0

    async def start(self, port: int = 0):
        self.server = await asyncio.start_server(self._handle, "127.0.0.1", port)
        self.port = self.server.sockets[0].getsockname()[1]
        return self.port

    async def stop(self):
        for w in list(self.clients):
            w.close()
        if self.server:
            self.server.close()
            await self.server.wait_closed()

    def _drop_client(self, w):
        if w in self.clients:
            self.clients.remove(w)
        self.pa1 = self.pa2 = 0          # an toan: ngat ket noi -> tat PA

    async def _handle(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter):
        for old in list(self.clients):   # chi 1 client
            self._drop_client(old)
            old.close()
        self.clients.append(writer)
        buf = bytearray()
        try:
            while True:
                d = await reader.read(4096)
                if not d:
                    break
                buf += d
                await self._process(buf, writer)
        except (ConnectionError, asyncio.CancelledError):
            pass
        finally:
            if writer in self.clients:
                self._drop_client(writer)
            writer.close()

    async def _process(self, b: bytearray, w: asyncio.StreamWriter):
        while b:
            if b[0] == 0xAA:
                if len(b) < 2:
                    return
                if b[1] != 0x55:
                    self.rs422_tx.append(bytes([b.pop(0)]))
                    continue
                if len(b) < 4:
                    return
                n = b[3]
                if n > 8:
                    del b[:2]
                    continue
                if len(b) < 5 + n:
                    return
                frame = bytes(b[:5 + n])
                del b[:5 + n]
                w.write(self._gw(frame))
                await w.drain()
            elif b[0] == 0x7E and len(b) >= 2 and b[1] == 0x55:
                if len(b) < 6:
                    return
                total = 10 + ((b[4] << 8) | b[5])
                if len(b) < total:
                    return
                frame = bytes(b[:total])
                del b[:total]
                self.rs422_tx.append(frame)
                resp = self._sdr(frame)
                if resp:
                    w.write(resp)
                    await w.drain()
            elif b[0] == 0x7E and len(b) < 2:
                return
            else:
                self.rs422_tx.append(bytes([b.pop(0)]))

    def _gw(self, frame: bytes) -> bytes:
        cmd, n = frame[2], frame[3]
        data = frame[4:4 + n]
        if P.gw_xor(cmd, data) != frame[4 + n]:
            return P.build_gw_frame(cmd | 0x80, b"\x01")
        self.gw_cmds.append((cmd, data))
        if cmd in (P.GW_CMD_RF, P.GW_CMD_PA1, P.GW_CMD_PA2):
            if n != 1 or data[0] > 1:
                return P.build_gw_frame(cmd | 0x80, b"\x02")
            attr = {P.GW_CMD_RF: "rf", P.GW_CMD_PA1: "pa1", P.GW_CMD_PA2: "pa2"}[cmd]
            setattr(self, attr, data[0])
            return P.build_gw_frame(cmd, bytes([data[0]]))
        if cmd == P.GW_CMD_READ_STATE:
            return P.build_gw_frame(cmd, bytes([self.rf, self.pa1, self.pa2]))
        if cmd == P.GW_CMD_PING:
            return P.build_gw_frame(cmd, bytes([1, 0]))
        if cmd == P.GW_CMD_STATS:
            return P.build_gw_frame(cmd, (123456).to_bytes(4, "big") + len(self.rs422_tx).to_bytes(4, "big") + bytes(8))
        return P.build_gw_frame(cmd | 0x80, b"\x03")

    def _sdr(self, frame: bytes) -> bytes | None:
        if not self.sdr_online:
            return None
        parsed = P.parse_sdr_frame(frame)
        if parsed is None:
            return None
        mod, cmd, payload = parsed
        if cmd == P.SDR_CMD_GET_STATUS:
            data = bytes([0, 0, 0, self.sdr_switch, 41]) + (12000).to_bytes(4, "big") + (1500).to_bytes(2, "big") + (1600).to_bytes(2, "big")
        elif cmd == P.SDR_CMD_GET_VERSION:
            data = b"FAKE-SDR v1.0"
        elif cmd == P.SDR_CMD_GET_FREQ_RANGE:
            data = (860000).to_bytes(4, "big") + (930000).to_bytes(4, "big") + (860000).to_bytes(4, "big") + \
                   (930000).to_bytes(4, "big") + self.freq[0].to_bytes(4, "big") + self.freq[1].to_bytes(4, "big")
        elif cmd == P.SDR_CMD_SET_SWITCH:
            self.sdr_switch = payload[0]
            data = b"\x00"
        elif cmd == P.SDR_CMD_SET_CODE:
            self.sdr_codes[payload[0]] = payload[1]
            data = b"\x00"
        elif cmd == P.SDR_CMD_SET_FREQ:
            data = b"\x00"
        elif cmd == P.SDR_CMD_SET_GAIN:
            data = b"\x00"
        else:
            data = b"\x00"
        return P.build_sdr_frame(mod, cmd, data)


if __name__ == "__main__":
    async def main():
        fb = FakeBoard()
        port = await fb.start(int(sys.argv[1]) if len(sys.argv) > 1 else 15000)
        print(f"Fake board dang nghe 127.0.0.1:{port}")
        await asyncio.Event().wait()
    asyncio.run(main())
