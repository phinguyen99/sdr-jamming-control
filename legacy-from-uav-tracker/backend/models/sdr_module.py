from sqlalchemy import Column, Integer, String, Boolean, DateTime, Text
from sqlalchemy.sql import func
from app.core.database import Base


class SdrRs422Module(Base):
    """Module SDR điều khiển qua RS422 — KHÔNG dùng chung bảng `devices`."""
    __tablename__ = "sdr_rs422_modules"

    id                = Column(Integer, primary_key=True, index=True)
    name              = Column(String(100), nullable=False)
    module_num        = Column(Integer, nullable=False, default=1)   # địa chỉ trên bus
    com_port          = Column(String(50), nullable=False)           # COM5 | /dev/ttyUSB1
    baudrate          = Column(Integer, default=115200)
    is_online         = Column(Boolean, default=False)
    last_status_json  = Column(Text, nullable=True)
    last_seen         = Column(DateTime(timezone=True), nullable=True)
    created_at        = Column(DateTime(timezone=True), server_default=func.now())
    created_by        = Column(Integer, nullable=True)


class SdrRs422CommandLog(Base):
    """Nhật ký lệnh — bắt buộc nên có vì đây là kênh điều khiển phát xạ RF."""
    __tablename__ = "sdr_rs422_command_log"

    id          = Column(Integer, primary_key=True, index=True)
    module_id   = Column(Integer, nullable=False, index=True)
    user_id     = Column(Integer, nullable=True)
    command     = Column(String(50), nullable=False)   # switch | code | frequency | gain
    params_json = Column(Text, nullable=True)
    success     = Column(Boolean, default=False)
    created_at  = Column(DateTime(timezone=True), server_default=func.now())