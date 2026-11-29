"""Test API + client gateway voi board GIA LAP (khong cham phan cung that)."""
import asyncio

import httpx
import pytest

from app import protocol as P
from tests.fake_board import FakeBoard


@pytest.fixture()
async def env(data_dir):
    import app.main as m
    board = FakeBoard()
    port = await board.start(0)
    from app.config import ConfigStore
    ConfigStore().update({"board_host": "127.0.0.1", "board_port": port, "poll_interval_s": 0.5, "sdr_poll_interval_s": 1.0})
    async with m.lifespan(m.app):
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=m.app), base_url="http://test") as c:
            for _ in range(50):
                if m.app.state.gw.connected and m.app.state.gw.fw_version:
                    break
                await asyncio.sleep(0.05)
            yield c, board, m.app
    await board.stop()


async def test_status_and_readonly_poll(env):
    c, board, _ = env
    await asyncio.sleep(1.4)
    s = (await c.get("/api/status")).json()
    assert s["board"]["connected"] is True
    assert s["board"]["fw_version"] == "1.0"
    assert s["gpio"]["rf"] == 0 and s["gpio"]["pa1"] == 0 and s["gpio"]["pa2"] == 0
    assert s["sdr"]["online"] is True and s["sdr"]["status"]["temperature"] == 41
    # vong poll chi duoc gui lenh DOC: khong lenh GPIO ghi, khong khung SDR ghi
    assert all(cmd in (P.GW_CMD_READ_STATE, P.GW_CMD_PING, P.GW_CMD_STATS) for cmd, _ in board.gw_cmds)
    for fr in board.rs422_tx:
        _, cmd, _ = P.parse_sdr_frame(fr)
        assert cmd in P.SDR_READ_ONLY_CMDS


async def test_on_commands_require_confirm(env):
    c, board, _ = env
    for url, body in (("/api/gpio/pa1", {"value": 1}), ("/api/gpio/rf", {"value": 1}), ("/api/sdr/switch", {"switch": 1})):
        r = await c.post(url, json=body)
        assert r.status_code == 400, url
    assert board.pa1 == 0 and board.rf == 0 and board.sdr_switch == 0
    assert not any(cmd in (P.GW_CMD_PA1, P.GW_CMD_RF) for cmd, _ in board.gw_cmds)


async def test_confirmed_control_and_readback(env):
    c, board, _ = env
    r = await c.post("/api/gpio/pa1", json={"value": 1, "confirm": True})
    assert r.status_code == 200 and r.json()["readback"] == 1 and board.pa1 == 1
    r = await c.post("/api/gpio/pa1", json={"value": 0})          # tat khong can confirm
    assert r.status_code == 200 and board.pa1 == 0
    r = await c.post("/api/sdr/switch", json={"switch": 2, "confirm": True})
    assert r.status_code == 200 and board.sdr_switch == 2
    log = (await c.get("/api/command-log")).json()
    assert [e["command"] for e in log[:3]] == ["sdr_switch", "gpio_pa1", "gpio_pa1"]


async def test_pa_off_and_emergency(env):
    c, board, _ = env
    board.pa1 = board.pa2 = 1
    board.sdr_switch = 1
    r = await c.post("/api/emergency-off")
    assert r.status_code == 200 and r.json()["ok"] is True
    assert board.pa1 == 0 and board.pa2 == 0 and board.sdr_switch == 0


async def test_sdr_offline_reports_504(env):
    c, board, _ = env
    board.sdr_online = False
    r = await c.get("/api/sdr/status")
    assert r.status_code == 504
    s = (await c.get("/api/status")).json()
    assert s["board"]["connected"] is True and s["sdr"]["online"] is False


async def test_validation(env):
    c, board, _ = env
    assert (await c.post("/api/gpio/pa1", json={"value": 5})).status_code == 422
    assert (await c.post("/api/gpio/xx", json={"value": 0})).status_code == 404
    assert (await c.post("/api/sdr/gain", json={"channel": 0, "ch1_gain": 99, "ch2_gain": 1})).status_code == 400
    assert (await c.post("/api/sdr/code", json={"channel": 0, "code": 0x7F})).status_code == 400


async def test_config_update_reconnects(env):
    c, board, app = env
    assert (await c.put("/api/config", json={"board_port": 70000})).status_code == 400
    assert (await c.put("/api/config", json={"module_num": 3})).status_code == 200
    assert (await c.get("/api/config")).json()["module_num"] == 3


async def test_status_reflects_switch_immediately(env):
    """Sau lenh bat/tat SDR, /api/status phai phan anh NGAY (khong cho chu ky poll)."""
    c, board, app = env
    await asyncio.sleep(1.2)
    assert (await c.post("/api/sdr/switch", json={"switch": 1, "confirm": True})).status_code == 200
    s = (await c.get("/api/status")).json()["sdr"]
    assert s["status"]["sdr_status"] == 1 and s["age_s"] < 0.5
    assert (await c.post("/api/emergency-off")).json()["ok"] is True
    assert (await c.get("/api/status")).json()["sdr"]["status"]["sdr_status"] == 0


async def test_config_ui_links(env):
    c, board, app = env
    cfg = (await c.get("/api/config")).json()
    assert cfg["tracker_ui_url"] == "" and cfg["iq_ui_url"] == ""      # mac dinh: giao dien tu suy ra
    r = await c.put("/api/config", json={"tracker_ui_url": "http://10.0.0.5:5173/", "iq_ui_url": "https://iq.local/app"})
    assert r.status_code == 200
    assert r.json()["tracker_ui_url"] == "http://10.0.0.5:5173"        # bo dau / cuoi
    assert r.json()["iq_ui_url"] == "https://iq.local/app"
    assert (await c.put("/api/config", json={"iq_ui_url": "javascript:alert(1)"})).status_code == 400
    assert (await c.put("/api/config", json={"tracker_ui_url": ""})).json()["tracker_ui_url"] == ""


async def test_disconnect_turns_pa_off_and_service_reconnects(env):
    c, board, app = env
    await c.post("/api/gpio/pa2", json={"value": 1, "confirm": True})
    assert board.pa2 == 1
    for w in list(board.clients):          # board bi rut day / client bi dong
        w.close()
    await asyncio.sleep(0.3)
    assert board.pa2 == 0                   # firmware: mat ket noi -> PA ve LOW
    for _ in range(80):                     # service tu noi lai
        if app.state.gw.connected:
            break
        await asyncio.sleep(0.1)
    assert app.state.gw.connected


# ───────────────────────── che do nhap nhay PA1 (PC11) ─────────────────────────
@pytest.fixture()
def fast_blink(monkeypatch):
    import app.blink as b
    monkeypatch.setattr(b, "MIN_PERIOD_S", 0.1)


async def test_blink_requires_confirm_and_valid_args(env, fast_blink):
    c, board, _ = env
    assert (await c.post("/api/gpio/pa1/blink", json={"period_s": 0.2})).status_code == 400            # thieu confirm
    assert (await c.post("/api/gpio/pa1/blink", json={"period_s": 0.01, "confirm": True})).status_code == 400
    assert (await c.post("/api/gpio/pa2/blink", json={"period_s": 0.2, "confirm": True})).status_code == 400   # chi PA1
    assert (await c.post("/api/gpio/xx/blink", json={"confirm": True})).status_code == 404
    assert board.pa1 == 0 and not any(cmd == P.GW_CMD_PA1 for cmd, _ in board.gw_cmds)


async def test_blink_toggles_then_stop_turns_off(env, fast_blink):
    c, board, _ = env
    r = await c.post("/api/gpio/pa1/blink", json={"period_s": 0.2, "confirm": True})
    assert r.status_code == 200 and r.json()["running"] is True
    assert (await c.post("/api/gpio/pa1/blink", json={"period_s": 0.2, "confirm": True})).status_code == 409
    seen = set()
    for _ in range(40):
        seen.add(board.pa1)
        await asyncio.sleep(0.05)
    assert seen == {0, 1}                                               # that su nhap nhay
    assert (await c.get("/api/status")).json()["blink"]["running"] is True
    r = await c.post("/api/blink/stop")
    assert r.status_code == 200 and r.json()["stopped"] is True
    assert board.pa1 == 0                                               # dung => luon TAT
    await asyncio.sleep(0.5)
    assert board.pa1 == 0                                               # khong con tu bat lai
    assert (await c.get("/api/status")).json()["blink"]["running"] is False
    cmds = [e["command"] for e in (await c.get("/api/command-log")).json()]
    assert "pa1_blink_start" in cmds and "pa1_blink_stop" in cmds
    assert (await c.post("/api/blink/stop")).json()["stopped"] is False  # goi lai an toan


async def test_emergency_off_and_manual_command_stop_blink(env, fast_blink):
    c, board, _ = env
    await c.post("/api/gpio/pa1/blink", json={"period_s": 0.2, "confirm": True})
    await asyncio.sleep(0.3)
    assert (await c.post("/api/emergency-off")).json()["ok"] is True
    await asyncio.sleep(0.5)
    assert board.pa1 == 0 and (await c.get("/api/status")).json()["blink"]["running"] is False
    await c.post("/api/gpio/pa1/blink", json={"period_s": 0.2, "confirm": True})
    await asyncio.sleep(0.3)
    assert (await c.post("/api/gpio/pa1", json={"value": 0})).status_code == 200
    await asyncio.sleep(0.5)
    assert board.pa1 == 0 and (await c.get("/api/status")).json()["blink"]["running"] is False


async def test_blink_stops_on_disconnect_and_does_not_resume(env, fast_blink):
    c, board, app = env
    await c.post("/api/gpio/pa1/blink", json={"period_s": 0.2, "confirm": True})
    await asyncio.sleep(0.3)
    for w in list(board.clients):
        w.close()
    for _ in range(60):
        if not app.state.blink.running:
            break
        await asyncio.sleep(0.1)
    assert app.state.blink.running is False
    for _ in range(80):                                                 # service noi lai
        if app.state.gw.connected:
            break
        await asyncio.sleep(0.1)
    await asyncio.sleep(0.6)
    assert board.pa1 == 0                                               # sau khi noi lai KHONG tu nhap nhay tiep
    assert app.state.blink.last_end["ok"] is False
