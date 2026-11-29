import json
from datetime import datetime, timezone
from typing import List
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from pydantic import BaseModel

from app.core.database import get_db
from app.core.security import get_current_user
from app.models.user import User
from app.models.sdr_module import SdrRs422Module, SdrRs422CommandLog
from app.services.sdr_rs422.client import sdr_rs422_manager
from app.services.sdr_rs422 import protocol as proto
from app.services.ws_manager import ws_manager

router = APIRouter(prefix="/sdr-rs422", tags=["SDR RS422"])


# ── Schemas ──────────────────────────────────────────────────
class ModuleCreate(BaseModel):
    name: str
    module_num: int = 1
    com_port: str
    baudrate: int = 115200

class ModuleOut(BaseModel):
    id: int
    name: str
    module_num: int
    com_port: str
    baudrate: int
    is_online: bool
    model_config = {"from_attributes": True}

class SwitchRequest(BaseModel):
    switch: int          # 0=OFF,1=CH1+CH2,2=CH1,3=CH2

class CodeRequest(BaseModel):
    channel: int          # 0=CH1,1=CH2
    code: int              # giá trị enum SdrCode

class FrequencyRequest(BaseModel):
    # LƯU Ý: quy ước channel ở đây KHÁC với CodeRequest — xem ghi chú trong
    # SDR_RS422_INTEGRATION.md mục "Quy ước channel". Suy ra bằng cách soi
    # theo cmd_set_default_sdr_code (0=cả 2, 1=CH1, 2=CH2), vì cmd_set_frequency
    # dùng đúng cấu trúc payload channel+ch1+ch2 giống hàm đó. Nên kiểm chứng
    # lại với thiết bị thật trước khi dùng ở môi trường vận hành.
    channel: int
    ch1_khz: int
    ch2_khz: int

GAIN_MIN = 1
GAIN_MAX = 35   # 0x01~0x23 theo tài liệu protocol V1.0.1 (mục 18/19/20) — cố định,
                # không đọc được từ thiết bị (không có lệnh get range)


class GainRequest(BaseModel):
    channel: int          # cùng quy ước 0=cả 2,1=CH1,2=CH2 như FrequencyRequest — xem ghi chú trên
    ch1_gain: int
    ch2_gain: int


def _require_operator(user: User):
    if user.role not in ("admin", "operator"):
        raise HTTPException(status_code=403, detail="Không có quyền điều khiển SDR")


async def _log_command(db, module_id, user_id, command, params, success):
    db.add(SdrRs422CommandLog(
        module_id=module_id, user_id=user_id, command=command,
        params_json=json.dumps(params), success=success,
    ))
    await db.commit()


async def _get_module(db: AsyncSession, module_id: int) -> SdrRs422Module:
    result = await db.execute(select(SdrRs422Module).where(SdrRs422Module.id == module_id))
    module = result.scalar_one_or_none()
    if not module:
        raise HTTPException(status_code=404, detail="Không tìm thấy module SDR")
    return module


# ── CRUD module ──────────────────────────────────────────────
@router.get("/modules", response_model=List[ModuleOut])
async def list_modules(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    result = await db.execute(select(SdrRs422Module).order_by(SdrRs422Module.name))
    return result.scalars().all()


@router.post("/modules", response_model=ModuleOut)
async def create_module(
    data: ModuleCreate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    _require_operator(current_user)
    module = SdrRs422Module(**data.model_dump(), created_by=current_user.id)
    db.add(module)
    await db.commit()
    await db.refresh(module)
    return module


@router.patch("/modules/{module_id}", response_model=ModuleOut)
async def update_module(
    module_id: int,
    data: ModuleCreate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    _require_operator(current_user)
    module = await _get_module(db, module_id)
    old_com_port = module.com_port
    module.name = data.name
    module.module_num = data.module_num
    module.com_port = data.com_port
    module.baudrate = data.baudrate
    await db.commit()
    await db.refresh(module)
    # Đổi cổng COM/baudrate mà không đóng connection cache cũ (key theo com_port
    # trong SdrRs422Manager) sẽ khiến lệnh tiếp theo vẫn dùng cấu hình cũ — đóng
    # cổng cũ (và cổng mới nếu khác, phòng khi có connection tồn dư) để lệnh kế
    # tiếp tự mở lại đúng thông số hiện tại.
    await sdr_rs422_manager.close_port(old_com_port)
    if module.com_port != old_com_port:
        await sdr_rs422_manager.close_port(module.com_port)
    return module


@router.delete("/modules/{module_id}")
async def delete_module(
    module_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    if current_user.role != "admin":
        raise HTTPException(status_code=403, detail="Không có quyền")
    module = await _get_module(db, module_id)
    await db.delete(module)
    await db.commit()
    return {"detail": "Đã xóa module"}


# ── Trạng thái / thông tin đọc ───────────────────────────────
@router.get("/modules/{module_id}/status")
async def get_status(
    module_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    module = await _get_module(db, module_id)
    payload = await sdr_rs422_manager.send(module, proto.cmd_get_status)
    if payload is None:
        module.is_online = False
        await db.commit()
        raise HTTPException(status_code=502, detail="Module không phản hồi")

    status = proto.parse_status(payload)
    if status is None:
        raise HTTPException(status_code=502, detail="Dữ liệu trạng thái lỗi (CRC/format)")

    module.is_online = True
    module.last_status_json = json.dumps(status.__dict__)
    module.last_seen = datetime.now(timezone.utc)
    await db.commit()

    data = {
        "module_id":            module.id,
        "online":               True,
        "temperature":          status.temperature,
        "sdr_status":           status.sdr_status,
        "sdr_text":             status.sdr_text,
        "alarm_status":         status.alarm_status,
        "alarm_text":           status.alarm_text,
        "has_alarm":            status.has_alarm,
        "baseband_voltage_mv":  status.baseband_voltage_mv,
        "adc_a_mv":             status.adc_a_mv,
        "adc_b_mv":             status.adc_b_mv,
    }
    await ws_manager.broadcast("sdr_rs422_status", data)
    return data


@router.get("/modules/{module_id}/frequency-range")
async def get_frequency_range(
    module_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    module = await _get_module(db, module_id)
    payload = await sdr_rs422_manager.send(module, proto.cmd_get_frequency_range)
    if payload is None:
        raise HTTPException(status_code=502, detail="Module không phản hồi")

    freq = proto.parse_frequency_range(payload)
    if freq is None:
        raise HTTPException(status_code=502, detail="Dữ liệu tần số lỗi (CRC/format)")

    return {
        "ch1_min_khz":     freq.ch1_min_khz,
        "ch1_max_khz":     freq.ch1_max_khz,
        "ch2_min_khz":     freq.ch2_min_khz,
        "ch2_max_khz":     freq.ch2_max_khz,
        "ch1_current_khz": freq.ch1_current_khz,
        "ch2_current_khz": freq.ch2_current_khz,
        "ch1_range_text":  freq.ch1_range_text(),
        "ch2_range_text":  freq.ch2_range_text(),
    }


@router.get("/codes")
async def list_codes(current_user: User = Depends(get_current_user)):
    return [{"name": name, "value": value} for name, value in proto.SdrCode.display_list()]


@router.get("/modules/{module_id}/comm-log")
async def get_comm_log(
    module_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Log TX/RX raw gần nhất trên cổng COM của module — chỉ trong bộ nhớ (mất khi
    backend restart), phục vụ debug kết nối (vd COM báo lỗi Access denied/Timeout)."""
    module = await _get_module(db, module_id)
    log = sdr_rs422_manager.get_log(module.com_port)
    return list(reversed(log))   # mới nhất trước


# ── Lệnh điều khiển (ghi log — đây là kênh phát xạ RF thật) ──
@router.post("/modules/{module_id}/switch")
async def switch_sdr(
    module_id: int,
    data: SwitchRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    _require_operator(current_user)
    module = await _get_module(db, module_id)
    try:
        sw = proto.SdrSwitch(data.switch)
    except ValueError:
        raise HTTPException(status_code=400, detail="Giá trị switch không hợp lệ")

    payload = await sdr_rs422_manager.send(module, proto.cmd_set_sdr, sw)
    success = payload is not None
    await _log_command(db, module_id, current_user.id, "switch", data.model_dump(), success)
    if not success:
        raise HTTPException(status_code=502, detail="Module không phản hồi")

    await ws_manager.broadcast("sdr_rs422_status", {"module_id": module_id, "sdr_status": int(sw)})
    return {"detail": "Đã gửi lệnh", "switch": int(sw)}


@router.post("/modules/{module_id}/code")
async def set_code(
    module_id: int,
    data: CodeRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    _require_operator(current_user)
    module = await _get_module(db, module_id)
    if data.channel not in (0, 1):
        raise HTTPException(status_code=400, detail="channel phải là 0 (CH1) hoặc 1 (CH2)")
    try:
        code = proto.SdrCode(data.code)
    except ValueError:
        raise HTTPException(status_code=400, detail="Mã code không hợp lệ")

    payload = await sdr_rs422_manager.send(module, proto.cmd_switch_sdr_code, data.channel, code)
    success = payload is not None
    await _log_command(db, module_id, current_user.id, "code", data.model_dump(), success)
    if not success:
        raise HTTPException(status_code=502, detail="Module không phản hồi")
    return {"detail": "Đã đặt mã code", "channel": data.channel, "code": code.name}


@router.post("/modules/{module_id}/frequency")
async def set_frequency(
    module_id: int,
    data: FrequencyRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    _require_operator(current_user)
    module = await _get_module(db, module_id)
    if data.channel not in (0, 1, 2):
        raise HTTPException(status_code=400, detail="channel phải là 0 (cả 2), 1 (CH1) hoặc 2 (CH2)")

    payload = await sdr_rs422_manager.send(
        module, proto.cmd_set_frequency, data.channel, data.ch1_khz, data.ch2_khz,
    )
    success = payload is not None
    await _log_command(db, module_id, current_user.id, "frequency", data.model_dump(), success)
    if not success:
        raise HTTPException(status_code=502, detail="Module không phản hồi")
    return {"detail": "Đã đặt tần số"}


@router.post("/modules/{module_id}/gain")
async def set_gain(
    module_id: int,
    data: GainRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    _require_operator(current_user)
    module = await _get_module(db, module_id)
    if data.channel not in (0, 1, 2):
        raise HTTPException(status_code=400, detail="channel phải là 0 (cả 2), 1 (CH1) hoặc 2 (CH2)")
    if not (GAIN_MIN <= data.ch1_gain <= GAIN_MAX) or not (GAIN_MIN <= data.ch2_gain <= GAIN_MAX):
        raise HTTPException(status_code=400, detail=f"Gain phải trong khoảng {GAIN_MIN}–{GAIN_MAX}")

    payload = await sdr_rs422_manager.send(
        module, proto.cmd_set_gain, data.channel, data.ch1_gain, data.ch2_gain,
    )
    success = payload is not None
    await _log_command(db, module_id, current_user.id, "gain", data.model_dump(), success)
    if not success:
        raise HTTPException(status_code=502, detail="Module không phản hồi")
    return {"detail": "Đã đặt gain"}