"""
SDR Jamming Control - dich vu dieu khien khoi tao nhieu bang rong qua gateway STM32 (Ethernet).

  Trinh duyet -> HTTP :8003 -> (service nay) -> TCP 192.168.50.2:5000 -> STM32 -> RS422/MAX490 -> khoi SDR
                                                                          +-> GPIO: chuyen mach RF, nguon PA1, PA2

AN TOAN: moi lenh BAT phat xa (RF=1, PA=1, SDR bat) phai kem "confirm": true, vai tro operator/admin va duoc ghi nhat ky.
Dich vu khong bao gio tu dong bat bat ky dau ra nao; vong poll chi gui lenh DOC.
"""
from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Optional

import httpx
from fastapi import Depends, FastAPI, HTTPException, Request, Response
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from . import protocol as proto
from .auth import COOKIE_NAME, Auth, require_admin, require_operator, require_viewer
from .blink import DEFAULT_PERIOD_S, BlinkController, BlinkError
from .config import ConfigError, ConfigStore
from .db import CommandLog
from .gateway import GatewayClient, GatewayError, SdrTimeout

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("jamming")

STATIC_DIR = Path(__file__).parent / "static"
VERSION = "1.0.0"


@asynccontextmanager
async def lifespan(app: FastAPI):
    app.state.cfg = ConfigStore()
    app.state.auth = Auth(app.state.cfg)
    app.state.cmdlog = CommandLog()
    app.state.gw = GatewayClient(app.state.cfg)
    app.state.blink = BlinkController(app.state.gw, app.state.cmdlog)
    await app.state.gw.start()
    log.info("SDR Jamming Control v%s khoi dong - board %s:%s", VERSION,
             app.state.cfg["board_host"], app.state.cfg["board_port"])
    yield
    await app.state.blink.stop("dịch vụ tắt")      # tat chan truoc khi dong ket noi
    await app.state.gw.stop()
    await app.state.auth.aclose()


app = FastAPI(title="SDR Jamming Control", version=VERSION, lifespan=lifespan)


def gw_of(request: Request) -> GatewayClient:
    return request.app.state.gw


# ───────────────────────── Schemas ─────────────────────────
class GpioReq(BaseModel):
    value: int = Field(ge=0, le=1)
    confirm: bool = False


class BlinkReq(BaseModel):
    period_s: float = DEFAULT_PERIOD_S     # thoi gian moi trang thai BAT / TAT (giay)
    confirm: bool = False


class SwitchReq(BaseModel):
    switch: int = Field(ge=0, le=3)       # 0=OFF 1=CH1+CH2 2=CH1 3=CH2
    confirm: bool = False


class CodeReq(BaseModel):
    channel: int = Field(ge=0, le=1)      # 0=CH1, 1=CH2
    code: int


class FreqReq(BaseModel):
    channel: int = Field(ge=0, le=2)      # 0=ca 2, 1=CH1, 2=CH2
    ch1_khz: int = Field(ge=0, le=0xFFFFFFFF)
    ch2_khz: int = Field(ge=0, le=0xFFFFFFFF)


class GainReq(BaseModel):
    channel: int = Field(ge=0, le=2)
    ch1_gain: int
    ch2_gain: int


class ConfigReq(BaseModel):
    board_host: Optional[str] = None
    board_port: Optional[int] = None
    module_num: Optional[int] = None
    poll_interval_s: Optional[float] = None
    sdr_poll_interval_s: Optional[float] = None
    tracker_url: Optional[str] = None
    tracker_ui_url: Optional[str] = None
    iq_ui_url: Optional[str] = None


def _need_confirm(req_confirm: bool, what: str) -> None:
    if not req_confirm:
        raise HTTPException(400, f'Lệnh BẬT "{what}" cần xác nhận rõ ràng (confirm=true)')


async def _reread_sdr_status(gw: GatewayClient) -> None:
    """Sau lenh bat/tat phat xa: doc lai trang thai SDR NGAY (chi lenh DOC) de giao dien khong hien trang thai cu
    toi 1 chu ky poll. Loi khong lam hong ket qua lenh da gui."""
    try:
        await gw.sdr_get_status()
    except GatewayError:
        pass


async def _run(request: Request, user: dict, command: str, params: dict, coro):
    """Chay 1 lenh dieu khien: ghi nhat ky ket qua, doi loi gateway thanh HTTP 502/504."""
    try:
        result = await coro
    except SdrTimeout as e:
        await request.app.state.cmdlog.add(user, command, params, False, str(e))
        raise HTTPException(504, str(e))
    except GatewayError as e:
        await request.app.state.cmdlog.add(user, command, params, False, str(e))
        raise HTTPException(502, str(e))
    await request.app.state.cmdlog.add(user, command, params, True, "")
    return result


# ───────────────────────── He thong / dang nhap ─────────────────────────
@app.get("/api/health")
async def health(request: Request):
    gw = gw_of(request)
    return {"service": "sdr-jamming-control", "version": VERSION, "board_connected": gw.connected}


async def _tracker_call(request: Request, method: str, path: str, **kw) -> httpx.Response:
    auth: Auth = request.app.state.auth
    try:
        return await auth.client().request(method, f"{auth.base_url()}{path}", **kw)
    except httpx.HTTPError as e:
        raise HTTPException(503, f"Không kết nối được UAV-Tracker: {type(e).__name__}")


def _relay(resp: httpx.Response) -> Response:
    out = Response(content=resp.content, status_code=resp.status_code, media_type=resp.headers.get("content-type"))
    for c in resp.headers.get_list("set-cookie"):
        out.headers.append("set-cookie", c)
    return out


class LoginReq(BaseModel):
    username: str
    password: str


@app.post("/api/auth/login")
async def auth_login(request: Request, body: LoginReq):
    return _relay(await _tracker_call(request, "POST", "/api/auth/login", json=body.model_dump()))


@app.get("/api/auth/session")
async def auth_session(request: Request):
    cookie = request.cookies.get(COOKIE_NAME)
    if not cookie:
        raise HTTPException(401, "Chưa đăng nhập")
    return _relay(await _tracker_call(request, "GET", "/api/auth/session", headers={"Cookie": f"{COOKIE_NAME}={cookie}"}))


@app.post("/api/auth/logout")
async def auth_logout(request: Request):
    cookie = request.cookies.get(COOKIE_NAME)
    if cookie:
        request.app.state.auth.forget(cookie)
    headers = {"Cookie": f"{COOKIE_NAME}={cookie}"} if cookie else {}
    try:
        return _relay(await _tracker_call(request, "POST", "/api/auth/logout", headers=headers))
    except HTTPException:
        r = JSONResponse({"detail": "ok"})
        r.delete_cookie(COOKIE_NAME, path="/")
        return r


@app.get("/api/auth/me")
async def auth_me(user: dict = Depends(require_viewer)):
    return user


# ───────────────────────── Trang thai / cau hinh ─────────────────────────
@app.get("/api/status")
async def status(request: Request, user: dict = Depends(require_viewer)):
    return {**gw_of(request).snapshot(), "blink": request.app.state.blink.snapshot(), "user": user}


@app.get("/api/config")
async def get_config(request: Request, user: dict = Depends(require_viewer)):
    return request.app.state.cfg.get()


@app.put("/api/config")
async def put_config(request: Request, body: ConfigReq, user: dict = Depends(require_admin)):
    changes = body.model_dump(exclude_none=True)
    old = request.app.state.cfg.get()
    try:
        new = request.app.state.cfg.update(changes)
    except ConfigError as e:
        raise HTTPException(400, str(e))
    await request.app.state.cmdlog.add(user, "config", changes, True, "")
    if (old["board_host"], old["board_port"]) != (new["board_host"], new["board_port"]):
        gw_of(request).reconnect()
    return new


@app.get("/api/comm-log")
async def comm_log(request: Request, user: dict = Depends(require_viewer)):
    return list(reversed(gw_of(request).comm_log))


@app.get("/api/command-log")
async def command_log(request: Request, limit: int = 100, user: dict = Depends(require_viewer)):
    return await request.app.state.cmdlog.recent(limit)


@app.post("/api/gateway/refresh")
async def gateway_refresh(request: Request, user: dict = Depends(require_viewer)):
    """Doc lai ping + trang thai GPIO + thong ke board (chi lenh DOC)."""
    gw = gw_of(request)
    try:
        await gw.refresh_gateway(full=True)
    except GatewayError as e:
        raise HTTPException(502, str(e))
    return gw.snapshot()


# ───────────────────────── Dieu khien GPIO RF / PA ─────────────────────────
_GPIO = {"rf": (proto.GW_CMD_RF, "Chuyển mạch RF"), "pa1": (proto.GW_CMD_PA1, "Nguồn PA 1"), "pa2": (proto.GW_CMD_PA2, "Nguồn PA 2")}


@app.post("/api/gpio/{name}")
async def gpio_set(name: str, request: Request, body: GpioReq, user: dict = Depends(require_operator)):
    if name not in _GPIO:
        raise HTTPException(404, "Chỉ có rf | pa1 | pa2")
    cmd, label = _GPIO[name]
    if body.value == 1:
        _need_confirm(body.confirm, label)
    gw = gw_of(request)
    if request.app.state.blink.pin == name:          # lenh tay thay the che do nhap nhay
        await request.app.state.blink.stop("lệnh GPIO thủ công", user)

    async def go():
        d = await gw.gw_request(cmd, bytes([body.value]))
        await gw.gw_read_state()
        return {"name": name, "requested": body.value, "readback": d[0] if d else None, "gpio": dict(gw.gpio)}

    res = await _run(request, user, f"gpio_{name}", {"value": body.value}, go())
    if res["readback"] != body.value:
        raise HTTPException(502, f"Chân {name} đọc lại = {res['readback']}, khác giá trị yêu cầu {body.value}")
    return res


@app.post("/api/gpio/{name}/blink")
async def gpio_blink_start(name: str, request: Request, body: BlinkReq, user: dict = Depends(require_operator)):
    """BAT/TAT luan phien chan GPIO (mac dinh moi 2 s) cho toi khi goi /api/blink/stop. Lenh BAT => can confirm."""
    if name not in _GPIO:
        raise HTTPException(404, "Chỉ có rf | pa1 | pa2")
    _need_confirm(body.confirm, f"{_GPIO[name][1]} (nhấp nháy {body.period_s:g} s)")
    try:
        await request.app.state.blink.start(user, name, body.period_s)
    except BlinkError as e:
        raise HTTPException(409 if "đang chạy" in str(e) else 400, str(e))
    except GatewayError as e:
        raise HTTPException(502, str(e))
    return request.app.state.blink.snapshot()


@app.post("/api/blink/stop")
async def gpio_blink_stop(request: Request, user: dict = Depends(require_operator)):
    """Dung nhap nhay va TAT chan (huong AN TOAN - khong can confirm). An toan khi goi nhieu lan."""
    stopped = await request.app.state.blink.stop("người dùng dừng", user)
    return {"stopped": stopped, **request.app.state.blink.snapshot()}


@app.post("/api/pa/off")
async def pa_off(request: Request, user: dict = Depends(require_operator)):
    """Tat ca 2 nguon PA (huong AN TOAN - khong can confirm)."""
    gw = gw_of(request)
    await request.app.state.blink.stop("lệnh tắt PA", user)

    async def go():
        for cmd in (proto.GW_CMD_PA1, proto.GW_CMD_PA2):
            await gw.gw_request(cmd, b"\x00")
        return await gw.gw_read_state()

    return await _run(request, user, "pa_off", {}, go())


@app.post("/api/emergency-off")
async def emergency_off(request: Request, user: dict = Depends(require_operator)):
    """TAT KHAN CAP: PA1=0, PA2=0, roi lenh SDR OFF. Moi buoc chay doc lap, bao ket qua tung buoc."""
    gw = gw_of(request)
    await request.app.state.blink.stop("tắt khẩn cấp", user)
    steps: dict[str, str] = {}
    for key, cmd in (("pa1", proto.GW_CMD_PA1), ("pa2", proto.GW_CMD_PA2)):
        try:
            await gw.gw_request(cmd, b"\x00")
            steps[key] = "ok"
        except GatewayError as e:
            steps[key] = f"loi: {e}"
    try:
        await gw.sdr_request(proto.build_sdr_frame(gw.cfg["module_num"], proto.SDR_CMD_SET_SWITCH, bytes([0])))
        steps["sdr_off"] = "ok"
    except GatewayError as e:
        steps["sdr_off"] = f"loi: {e}"
    ok = all(v == "ok" for v in steps.values())
    await request.app.state.cmdlog.add(user, "emergency_off", {}, ok, str(steps))
    try:
        await gw.gw_read_state()
    except GatewayError:
        pass
    await _reread_sdr_status(gw)
    return {"ok": ok, "steps": steps, "gpio": dict(gw.gpio)}


# ───────────────────────── Khoi SDR (qua RS422) ─────────────────────────
@app.get("/api/sdr/codes")
async def sdr_codes(user: dict = Depends(require_viewer)):
    return proto.SdrCode.display_list()


@app.get("/api/sdr/status")
async def sdr_status(request: Request, user: dict = Depends(require_viewer)):
    gw = gw_of(request)
    try:
        await gw.sdr_get_status()
    except SdrTimeout as e:
        raise HTTPException(504, str(e))
    except GatewayError as e:
        raise HTTPException(502, str(e))
    return gw.snapshot()["sdr"]


@app.get("/api/sdr/version")
async def sdr_version(request: Request, user: dict = Depends(require_viewer)):
    gw = gw_of(request)
    try:
        p = await gw.sdr_request(proto.build_sdr_frame(gw.cfg["module_num"], proto.SDR_CMD_GET_VERSION))
    except SdrTimeout as e:
        raise HTTPException(504, str(e))
    except GatewayError as e:
        raise HTTPException(502, str(e))
    return {"raw": proto.hex_str(p), "ascii": "".join(chr(b) if 32 <= b < 127 else "." for b in p)}


@app.get("/api/sdr/frequency-range")
async def sdr_freq_range(request: Request, user: dict = Depends(require_viewer)):
    gw = gw_of(request)
    try:
        p = await gw.sdr_request(proto.build_sdr_frame(gw.cfg["module_num"], proto.SDR_CMD_GET_FREQ_RANGE))
    except SdrTimeout as e:
        raise HTTPException(504, str(e))
    except GatewayError as e:
        raise HTTPException(502, str(e))
    fr = proto.parse_frequency_range(p)
    if fr is None:
        raise HTTPException(502, "Dữ liệu tần số sai định dạng")
    return {**fr.__dict__, "ch1_range_text": fr.ch1_range_text(), "ch2_range_text": fr.ch2_range_text()}


@app.post("/api/sdr/switch")
async def sdr_switch(request: Request, body: SwitchReq, user: dict = Depends(require_operator)):
    if body.switch != 0:
        _need_confirm(body.confirm, "phát xạ SDR")
    gw = gw_of(request)
    frame = proto.build_sdr_frame(gw.cfg["module_num"], proto.SDR_CMD_SET_SWITCH, bytes([int(proto.SdrSwitch(body.switch))]))
    await _run(request, user, "sdr_switch", {"switch": body.switch}, gw.sdr_request(frame))
    await _reread_sdr_status(gw)
    return {"detail": "Đã gửi lệnh", "switch": body.switch}


@app.post("/api/sdr/code")
async def sdr_code(request: Request, body: CodeReq, user: dict = Depends(require_operator)):
    try:
        code = proto.SdrCode(body.code)
    except ValueError:
        raise HTTPException(400, "Mã code không hợp lệ")
    gw = gw_of(request)
    frame = proto.build_sdr_frame(gw.cfg["module_num"], proto.SDR_CMD_SET_CODE, bytes([body.channel, int(code)]))
    await _run(request, user, "sdr_code", body.model_dump(), gw.sdr_request(frame))
    return {"detail": "Đã đặt mã code", "channel": body.channel, "code": code.name}


@app.post("/api/sdr/frequency")
async def sdr_frequency(request: Request, body: FreqReq, user: dict = Depends(require_operator)):
    gw = gw_of(request)
    payload = bytes([body.channel]) + body.ch1_khz.to_bytes(4, "big") + body.ch2_khz.to_bytes(4, "big")
    frame = proto.build_sdr_frame(gw.cfg["module_num"], proto.SDR_CMD_SET_FREQ, payload)
    await _run(request, user, "sdr_frequency", body.model_dump(), gw.sdr_request(frame))
    return {"detail": "Đã đặt tần số"}


@app.post("/api/sdr/gain")
async def sdr_gain(request: Request, body: GainReq, user: dict = Depends(require_operator)):
    for g in (body.ch1_gain, body.ch2_gain):
        if not proto.GAIN_MIN <= g <= proto.GAIN_MAX:
            raise HTTPException(400, f"Gain phải trong khoảng {proto.GAIN_MIN}-{proto.GAIN_MAX}")
    gw = gw_of(request)
    frame = proto.build_sdr_frame(gw.cfg["module_num"], proto.SDR_CMD_SET_GAIN, bytes([body.channel, body.ch1_gain, body.ch2_gain]))
    await _run(request, user, "sdr_gain", body.model_dump(), gw.sdr_request(frame))
    return {"detail": "Đã đặt gain"}


# ───────────────────────── Giao dien (tinh) ─────────────────────────
if STATIC_DIR.exists():
    app.mount("/", StaticFiles(directory=STATIC_DIR, html=True), name="ui")
