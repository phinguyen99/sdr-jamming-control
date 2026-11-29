from app import protocol as P


def test_sdr_known_vectors():
    cases = [
        (P.build_sdr_frame(0, 0x01, bytes([1])), "7E 55 00 01 00 01 01 48 AE 55 7E"),
        (P.build_sdr_frame(1, P.SDR_CMD_GET_VERSION), "7E 55 01 02 00 00 A6 35 55 7E"),
        (P.build_sdr_frame(1, P.SDR_CMD_GET_STATUS), "7E 55 01 03 00 00 F7 F5 55 7E"),
        (P.build_sdr_frame(1, P.SDR_CMD_SET_SWITCH, bytes([1])), "7E 55 01 04 00 01 01 75 A2 55 7E"),
        (P.build_sdr_frame(1, P.SDR_CMD_SET_SWITCH, bytes([0])), "7E 55 01 04 00 01 00 B4 62 55 7E"),
    ]
    for got, exp in cases:
        assert P.hex_str(got) == exp
        assert P.parse_sdr_frame(got) is not None


def test_sdr_bad_crc():
    f = bytearray(P.build_sdr_frame(1, 3))
    f[-3] ^= 0xFF
    assert P.parse_sdr_frame(bytes(f)) is None


def test_gw_frame_roundtrip():
    f = P.build_gw_frame(P.GW_CMD_PA1, b"\x01")
    assert f[:2] == b"\xAA\x55"
    assert f[-1] == P.GW_CMD_PA1 ^ 1 ^ 1
    assert P.parse_gw_frame(f) == (P.GW_CMD_PA1, b"\x01")
    bad = f[:-1] + bytes([f[-1] ^ 1])
    assert P.parse_gw_frame(bad) is None


def test_demux_splits_stream_and_aa55_inside_sdr():
    # khung SDR co du lieu chua AA 55 -> khong duoc tach nham thanh khung gateway
    sdr = P.build_sdr_frame(1, 0x3B, bytes([0xAA, 0x55, 0x00, 0x01]))
    gw = P.build_gw_frame(P.GW_CMD_READ_STATE, b"\x00")
    d = P.StreamDemux()
    out = []
    stream = sdr + gw + sdr
    for i in range(0, len(stream), 3):              # cat nho tung 3 byte
        out += d.feed(stream[i:i + 3])
    assert [k for k, _ in out] == ["sdr", "gw", "sdr"]
    assert out[0][1] == sdr and out[1][1] == gw


def test_demux_resync_after_junk():
    gw = P.build_gw_frame(P.GW_CMD_PING)
    d = P.StreamDemux()
    out = d.feed(b"\x00\x11\x22" + gw)
    assert out == [("gw", gw)]
    assert d.junk == 3
