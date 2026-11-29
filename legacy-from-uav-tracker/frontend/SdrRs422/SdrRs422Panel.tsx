import { useEffect, useState, useCallback, useRef, forwardRef, useImperativeHandle } from "react";
import api from "../../utils/api";
import { useStore } from "../../store";
import toast from "react-hot-toast";
import { IconJammingWideband } from "../icons/TabIcons";
import "./SdrRs422Panel.css";

// Nếu đã thêm interface SdrRs422Module vào frontend/src/types/index.ts theo
// hướng dẫn tích hợp, có thể import từ đó thay vì khai báo cục bộ ở đây.
interface SdrModule {
  id: number;
  name: string;
  module_num: number;
  com_port: string;
  baudrate: number;
  is_online: boolean;
}

interface SdrCodeOption {
  name: string;
  value: number;
}

const EMPTY_FORM = {
  name: "",
  module_num: "1",
  com_port: "",
  baudrate: "115200",
};

export default function SdrRs422Panel() {
  const { user } = useStore();
  // Điều khiển (bật/tắt phát xạ, đổi code/tần số/gain, thêm/sửa module): admin+operator.
  // Xóa module: chỉ admin. Viewer chỉ xem trạng thái — khớp quyền backend (sdr_rs422.py).
  const canControl = user?.role === "admin" || user?.role === "operator";
  const canDelete = user?.role === "admin";
  const [modules, setModules] = useState<SdrModule[]>([]);
  const [status, setStatus] = useState<Record<number, any>>({});
  const [codes, setCodes] = useState<SdrCodeOption[]>([]);
  const [showForm, setShowForm] = useState(false);
  const [form, setForm] = useState(EMPTY_FORM);

  const loadModules = useCallback(async () => {
    try {
      const res = await api.get("/sdr-rs422/modules");
      setModules(res.data || []);
    } catch (e: any) {
      toast.error(e?.response?.data?.detail || "Lỗi tải danh sách module SDR");
    }
  }, []);

  const loadCodes = useCallback(async () => {
    try {
      const res = await api.get("/sdr-rs422/codes");
      setCodes(res.data || []);
    } catch {
      /* danh sách code chỉ để tiện chọn — lỗi ở đây không chặn UI chính */
    }
  }, []);

  const refreshStatus = useCallback(async (id: number) => {
    try {
      const res = await api.get(`/sdr-rs422/modules/${id}/status`);
      setStatus((s) => ({ ...s, [id]: res.data }));
    } catch {
      setStatus((s) => ({ ...s, [id]: { online: false } }));
    }
  }, []);

  useEffect(() => {
    loadModules();
    loadCodes();
  }, [loadModules, loadCodes]);

  // Poll trạng thái mỗi 5s cho tất cả module đang có
  useEffect(() => {
    if (modules.length === 0) return;
    modules.forEach((m) => refreshStatus(m.id));
    const t = setInterval(
      () => modules.forEach((m) => refreshStatus(m.id)),
      5000,
    );
    return () => clearInterval(t);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [modules.length]);

  // Cập nhật tức thời khi backend broadcast qua WebSocket
  // (cần thêm case "sdr_rs422_status" vào hooks/useWebSocket.ts — xem hướng dẫn tích hợp)
  useEffect(() => {
    const handler = (e: any) => {
      const data = e.detail;
      if (data?.module_id != null) {
        setStatus((s) => ({
          ...s,
          [data.module_id]: { ...s[data.module_id], ...data },
        }));
      }
    };
    window.addEventListener("sdr_rs422_status", handler);
    return () => window.removeEventListener("sdr_rs422_status", handler);
  }, []);

  const handleCreate = async () => {
    if (!form.name.trim()) {
      toast.error("Vui lòng nhập tên module");
      return;
    }
    if (!form.com_port.trim()) {
      toast.error("Vui lòng nhập cổng COM");
      return;
    }
    try {
      await api.post("/sdr-rs422/modules", {
        name: form.name.trim(),
        module_num: parseInt(form.module_num) || 1,
        com_port: form.com_port.trim(),
        baudrate: parseInt(form.baudrate) || 115200,
      });
      toast.success("Đã thêm module SDR");
      setShowForm(false);
      setForm(EMPTY_FORM);
      loadModules();
    } catch (e: any) {
      toast.error(e?.response?.data?.detail || "Lỗi khi thêm module");
    }
  };

  const handleDelete = async (id: number) => {
    if (!window.confirm("Xóa module SDR này?")) return;
    try {
      await api.delete(`/sdr-rs422/modules/${id}`);
      toast.success("Đã xóa module");
      setModules((ms) => ms.filter((m) => m.id !== id));
    } catch (e: any) {
      toast.error(e?.response?.data?.detail || "Lỗi khi xóa");
    }
  };

  const handleUpdate = async (id: number, data: typeof EMPTY_FORM) => {
    if (!data.name.trim() || !data.com_port.trim()) {
      toast.error("Vui lòng nhập đủ tên và cổng COM");
      return false;
    }
    try {
      const res = await api.patch(`/sdr-rs422/modules/${id}`, {
        name: data.name.trim(),
        module_num: parseInt(data.module_num) || 1,
        com_port: data.com_port.trim(),
        baudrate: parseInt(data.baudrate) || 115200,
      });
      toast.success("Đã cập nhật cấu hình module");
      setModules((ms) => ms.map((m) => (m.id === id ? res.data : m)));
      return true;
    } catch (e: any) {
      toast.error(e?.response?.data?.detail || "Lỗi khi cập nhật module");
      return false;
    }
  };

  return (
    <div className="sdr-rs422-panel">
      <div className="sdr-rs422-header">
        <h2>
          <IconJammingWideband size={20} className="sdr-rs422-title-icon" />
          Gây nhiễu dải tần rộng
        </h2>
        {canControl && (
          <button className="add-btn" onClick={() => setShowForm((v) => !v)}>
            {showForm ? "✕ Đóng" : "+ Thêm module"}
          </button>
        )}
      </div>

      {canControl && showForm && (
        <div className="sdr-rs422-form">
          <div className="form-grid">
            <div className="form-group">
              <label>Tên module *</label>
              <input
                value={form.name}
                onChange={(e) =>
                  setForm((f) => ({ ...f, name: e.target.value }))
                }
                placeholder="SDR-01"
              />
            </div>
            <div className="form-group">
              <label>Địa chỉ module (module_num)</label>
              <input
                type="number"
                value={form.module_num}
                onChange={(e) =>
                  setForm((f) => ({ ...f, module_num: e.target.value }))
                }
              />
            </div>
            <div className="form-group">
              <label>Cổng COM *</label>
              <input
                value={form.com_port}
                onChange={(e) =>
                  setForm((f) => ({ ...f, com_port: e.target.value }))
                }
                placeholder="COM5 hoặc /dev/ttyUSB1"
              />
            </div>
            <div className="form-group">
              <label>Baudrate</label>
              <input
                type="number"
                value={form.baudrate}
                onChange={(e) =>
                  setForm((f) => ({ ...f, baudrate: e.target.value }))
                }
              />
            </div>
          </div>
          <button className="save-btn" onClick={handleCreate}>
            Lưu module
          </button>
        </div>
      )}

      {modules.length === 0 && !showForm && (
        <div className="sdr-rs422-empty">
          Chưa có module SDR nào. Bấm "Thêm module" để bắt đầu.
        </div>
      )}

      {modules.map((m) => (
        <SdrModuleCard
          key={m.id}
          module={m}
          status={status[m.id]}
          codes={codes}
          canControl={canControl}
          canDelete={canDelete}
          onRefresh={() => refreshStatus(m.id)}
          onDelete={() => handleDelete(m.id)}
          onUpdate={(data) => handleUpdate(m.id, data)}
        />
      ))}
    </div>
  );
}

// ── Thẻ điều khiển từng module ───────────────────────────────────────
function SdrModuleCard({
  module,
  status,
  codes,
  canControl,
  canDelete,
  onRefresh,
  onDelete,
  onUpdate,
}: {
  module: SdrModule;
  status: any;
  codes: SdrCodeOption[];
  canControl: boolean;
  canDelete: boolean;
  onRefresh: () => void;
  onDelete: () => void;
  onUpdate: (data: typeof EMPTY_FORM) => Promise<boolean>;
}) {
  const [editing, setEditing] = useState(false);
  const [editForm, setEditForm] = useState(EMPTY_FORM);
  const [lastResult, setLastResult] = useState<
    { ok: boolean; message: string; ts: number } | null
  >(null);
  const commLogRef = useRef<CommLogHandle>(null);

  const openEdit = () => {
    setEditForm({
      name: module.name,
      module_num: String(module.module_num),
      com_port: module.com_port,
      baudrate: String(module.baudrate),
    });
    setEditing(true);
  };

  const saveEdit = async () => {
    const ok = await onUpdate(editForm);
    if (ok) setEditing(false);
  };

  // Ghi kết quả lệnh vừa gửi ngay trong panel (không chỉ toast thoáng qua) +
  // làm mới nhật ký giao tiếp ngay lập tức thay vì đợi vòng poll 3s của nó.
  const report = (ok: boolean, message: string) => {
    setLastResult({ ok, message, ts: Date.now() });
    commLogRef.current?.refresh();
  };

  const [codeChannel, setCodeChannel] = useState("0"); // 0=CH1, 1=CH2
  const [codeValue, setCodeValue] = useState("0");
  const [freqChannel, setFreqChannel] = useState("0"); // 0=cả 2, 1=CH1, 2=CH2
  const [ch1Mhz, setCh1Mhz] = useState("");
  const [ch2Mhz, setCh2Mhz] = useState("");
  const [freqRange, setFreqRange] = useState<{
    ch1_min_khz: number; ch1_max_khz: number;
    ch2_min_khz: number; ch2_max_khz: number;
    ch1_range_text: string; ch2_range_text: string;
  } | null>(null);
  const [gainChannel, setGainChannel] = useState("0"); // 0=cả 2, 1=CH1, 2=CH2
  const [ch1Gain, setCh1Gain] = useState("");
  const [ch2Gain, setCh2Gain] = useState("");

  // Giới hạn gain phần cứng — theo tài liệu protocol V1.0.1 mục 18/19/20:
  // "range: 0x01~0x23" = 1~35. Không có lệnh đọc range từ thiết bị nên khai cứng.
  const GAIN_MIN = 1;
  const GAIN_MAX = 35;

  const loadFreqRange = useCallback(() => {
    api
      .get(`/sdr-rs422/modules/${module.id}/frequency-range`)
      .then((res) => setFreqRange(res.data))
      .catch(() => setFreqRange(null)); // module offline — bỏ qua, chỉ mất phần gợi ý
  }, [module.id]);

  useEffect(() => {
    loadFreqRange();
  }, [loadFreqRange]);

  // Dải tần (0x3B) là của MÃ SÓNG đang chọn trên kênh, không phải dải cứng của
  // phần cứng — nhiều mã (vd băng hẹp/1 điểm) có min===max, tức kênh đó đang cố
  // định 1 tần số duy nhất theo code, KHÔNG chỉnh tự do được. Tự điền + khoá input
  // thay vì để người dùng gặp lỗi "phải trong khoảng X~X MHz" khó hiểu.
  const ch1Fixed = !!freqRange && freqRange.ch1_min_khz === freqRange.ch1_max_khz;
  const ch2Fixed = !!freqRange && freqRange.ch2_min_khz === freqRange.ch2_max_khz;

  useEffect(() => {
    if (ch1Fixed && freqRange) setCh1Mhz((freqRange.ch1_min_khz / 1000).toString());
    if (ch2Fixed && freqRange) setCh2Mhz((freqRange.ch2_min_khz / 1000).toString());
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [freqRange]);

  const toggleSwitch = async (sw: number, label: string) => {
    // Đây là lệnh phát xạ RF thật — bắt buộc xác nhận trước khi bật, tránh bấm nhầm
    if (
      sw !== 0 &&
      !window.confirm(
        `Xác nhận BẬT phát xạ RF (${label}) trên "${module.name}"?`,
      )
    ) {
      return;
    }
    try {
      await api.post(`/sdr-rs422/modules/${module.id}/switch`, { switch: sw });
      toast.success("Đã gửi lệnh");
      report(true, `Đã gửi lệnh "${label}"`);
      onRefresh();
    } catch (e: any) {
      const msg = e?.response?.data?.detail || "Lỗi gửi lệnh";
      toast.error(msg);
      report(false, `Lỗi gửi lệnh "${label}": ${msg}`);
    }
  };

  // Mỗi hàm apply* trả về true/false — dùng chung cho nút riêng lẻ VÀ cho
  // applyAll (chạy tuần tự, dừng ngay khi 1 bước trả về false).
  const applyCode = async (): Promise<boolean> => {
    try {
      await api.post(`/sdr-rs422/modules/${module.id}/code`, {
        channel: parseInt(codeChannel),
        code: parseInt(codeValue),
      });
      toast.success("Đã đặt mã code");
      report(true, "Đã đặt mã code");
      onRefresh();
      // Dải tần cho phép (0x3B) đi theo mã sóng đang chọn trên kênh — đổi code
      // xong phải đọc lại, không thì hint tần số cũ ở dưới sẽ sai.
      loadFreqRange();
      return true;
    } catch (e: any) {
      const msg = e?.response?.data?.detail || "Lỗi đặt code";
      toast.error(msg);
      report(false, `Lỗi đặt mã code: ${msg}`);
      return false;
    }
  };

  const applyFrequency = async (): Promise<boolean> => {
    if (!ch1Mhz.trim() || !ch2Mhz.trim()) {
      const msg = "Nhập đủ tần số CH1 và CH2 (MHz)";
      toast.error(msg);
      report(false, `Lỗi đặt tần số: ${msg}`);
      return false;
    }
    const ch1MhzNum = parseFloat(ch1Mhz);
    const ch2MhzNum = parseFloat(ch2Mhz);
    if (!Number.isFinite(ch1MhzNum) || !Number.isFinite(ch2MhzNum)) {
      const msg = "Tần số không hợp lệ";
      toast.error(msg);
      report(false, `Lỗi đặt tần số: ${msg}`);
      return false;
    }
    const ch1Khz = Math.round(ch1MhzNum * 1000);
    const ch2Khz = Math.round(ch2MhzNum * 1000);
    if (freqRange) {
      if (ch1Khz < freqRange.ch1_min_khz || ch1Khz > freqRange.ch1_max_khz) {
        const msg = `CH1 phải trong khoảng ${freqRange.ch1_range_text}`;
        toast.error(msg);
        report(false, `Lỗi đặt tần số: ${msg}`);
        return false;
      }
      if (ch2Khz < freqRange.ch2_min_khz || ch2Khz > freqRange.ch2_max_khz) {
        const msg = `CH2 phải trong khoảng ${freqRange.ch2_range_text}`;
        toast.error(msg);
        report(false, `Lỗi đặt tần số: ${msg}`);
        return false;
      }
    }
    try {
      await api.post(`/sdr-rs422/modules/${module.id}/frequency`, {
        channel: parseInt(freqChannel),
        ch1_khz: ch1Khz,
        ch2_khz: ch2Khz,
      });
      toast.success("Đã đặt tần số");
      report(true, "Đã đặt tần số");
      onRefresh();
      return true;
    } catch (e: any) {
      const msg = e?.response?.data?.detail || "Lỗi đặt tần số";
      toast.error(msg);
      report(false, `Lỗi đặt tần số: ${msg}`);
      return false;
    }
  };

  const applyGain = async (): Promise<boolean> => {
    if (!ch1Gain.trim() || !ch2Gain.trim()) {
      const msg = "Nhập đủ gain CH1 và CH2";
      toast.error(msg);
      report(false, `Lỗi đặt gain: ${msg}`);
      return false;
    }
    const ch1GainNum = parseInt(ch1Gain);
    const ch2GainNum = parseInt(ch2Gain);
    if (
      !Number.isFinite(ch1GainNum) ||
      !Number.isFinite(ch2GainNum) ||
      ch1GainNum < GAIN_MIN || ch1GainNum > GAIN_MAX ||
      ch2GainNum < GAIN_MIN || ch2GainNum > GAIN_MAX
    ) {
      const msg = `Gain phải trong khoảng ${GAIN_MIN}–${GAIN_MAX}`;
      toast.error(msg);
      report(false, `Lỗi đặt gain: ${msg}`);
      return false;
    }
    try {
      await api.post(`/sdr-rs422/modules/${module.id}/gain`, {
        channel: parseInt(gainChannel),
        ch1_gain: ch1GainNum,
        ch2_gain: ch2GainNum,
      });
      toast.success("Đã đặt gain");
      report(true, "Đã đặt gain");
      onRefresh();
      return true;
    } catch (e: any) {
      const msg = e?.response?.data?.detail || "Lỗi đặt gain";
      toast.error(msg);
      report(false, `Lỗi đặt gain: ${msg}`);
      return false;
    }
  };

  const [applyingAll, setApplyingAll] = useState(false);

  const applyAll = async () => {
    // Gửi tuần tự từng gói serial: mã sóng → tần số → gain — mỗi bước là 1 lượt
    // request/response HTTP riêng, mà backend (SdrRs422Connection) đã tự khoá bus
    // COM bằng asyncio.Lock, nên `await` ở đây tự nhiên đợi đủ round-trip RS422
    // (kể cả timeout 1.5s nếu module không phản hồi) trước khi gửi gói kế tiếp.
    setApplyingAll(true);
    try {
      if (!(await applyCode())) return;
      if (!(await applyFrequency())) return;
      if (!(await applyGain())) return;
      toast.success("Đã áp dụng tất cả: mã sóng → tần số → gain");
      report(true, "Đã áp dụng tất cả: mã sóng → tần số → gain");
    } finally {
      setApplyingAll(false);
    }
  };

  const online = status?.online;

  return (
    <div className="sdr-module-card">
      <div className="sdr-module-header">
        <span className={`dot ${online ? "online" : "offline"}`} />
        <span className="sdr-module-name">{module.name}</span>
        <span className="sdr-module-sub">
          #{module.module_num} — {module.com_port}@{module.baudrate}
        </span>
        <button
          className="icon-btn"
          onClick={onRefresh}
          title="Làm mới trạng thái"
        >
          ⟳
        </button>
        {canControl && (
          <button
            className="icon-btn"
            onClick={editing ? () => setEditing(false) : openEdit}
            title={editing ? "Đóng sửa cấu hình" : "Sửa cấu hình"}
          >
            {editing ? "✕" : "✎"}
          </button>
        )}
        {canDelete && (
          <button
            className="icon-btn danger"
            onClick={onDelete}
            title="Xóa module"
          >
            🗑
          </button>
        )}
      </div>

      {canControl && editing && (
        <div className="sdr-rs422-form">
          <div className="form-grid">
            <div className="form-group">
              <label>Tên module *</label>
              <input
                value={editForm.name}
                onChange={(e) =>
                  setEditForm((f) => ({ ...f, name: e.target.value }))
                }
              />
            </div>
            <div className="form-group">
              <label>Địa chỉ module (module_num)</label>
              <input
                type="number"
                value={editForm.module_num}
                onChange={(e) =>
                  setEditForm((f) => ({ ...f, module_num: e.target.value }))
                }
              />
            </div>
            <div className="form-group">
              <label>Cổng COM *</label>
              <input
                value={editForm.com_port}
                onChange={(e) =>
                  setEditForm((f) => ({ ...f, com_port: e.target.value }))
                }
              />
            </div>
            <div className="form-group">
              <label>Baudrate</label>
              <input
                type="number"
                value={editForm.baudrate}
                onChange={(e) =>
                  setEditForm((f) => ({ ...f, baudrate: e.target.value }))
                }
              />
            </div>
          </div>
          <button className="save-btn" onClick={saveEdit}>
            Lưu thay đổi
          </button>
        </div>
      )}

      {lastResult && (
        <div className={`sdr-result-banner ${lastResult.ok ? "ok" : "fail"}`}>
          {lastResult.ok ? "✓" : "✗"} {lastResult.message}
          <span className="sdr-result-ts">
            {new Date(lastResult.ts).toLocaleTimeString("vi-VN")}
          </span>
        </div>
      )}

      {online && status && (
        <div className="sdr-module-status">
          <span>Nhiệt độ: {status.temperature}°C</span>
          <span>Trạng thái: {status.sdr_text}</span>
          {status.has_alarm && (
            <span className="alarm">⚠ {status.alarm_text}</span>
          )}
        </div>
      )}

      {canControl && (
        <div className="sdr-module-actions">
          <button onClick={() => toggleSwitch(1, "CH1+CH2")}>Bật CH1+CH2</button>
          <button onClick={() => toggleSwitch(2, "CH1")}>Bật CH1</button>
          <button onClick={() => toggleSwitch(3, "CH2")}>Bật CH2</button>
          <button className="off-btn" onClick={() => toggleSwitch(0, "Tắt")}>
            Tắt
          </button>
        </div>
      )}

      {canControl && (
      <details className="sdr-module-advanced">
        <summary>Cấu hình nâng cao</summary>

        <div className="sdr-apply-all-row">
          <button
            className="sdr-apply-all-btn"
            onClick={applyAll}
            disabled={applyingAll}
            title="Gửi tuần tự 3 gói: mã sóng → tần số → gain, dừng ngay nếu 1 gói lỗi"
          >
            {applyingAll ? "Đang áp dụng…" : "⇶ Áp dụng tất cả (code → tần số → gain)"}
          </button>
        </div>

        <div className="sdr-control-row">
          <label>Mã sóng (code)</label>
          <select
            value={codeChannel}
            onChange={(e) => setCodeChannel(e.target.value)}
          >
            <option value="0">CH1</option>
            <option value="1">CH2</option>
          </select>
          <select
            value={codeValue}
            onChange={(e) => setCodeValue(e.target.value)}
          >
            {codes.map((c) => (
              <option key={c.value} value={c.value}>
                {c.name}
              </option>
            ))}
          </select>
          <button onClick={applyCode} disabled={applyingAll}>Áp dụng</button>
        </div>

        <div className="sdr-control-row">
          <label>Tần số (MHz)</label>
          <select
            value={freqChannel}
            onChange={(e) => setFreqChannel(e.target.value)}
          >
            <option value="0">Cả 2 kênh</option>
            <option value="1">Chỉ CH1</option>
            <option value="2">Chỉ CH2</option>
          </select>
          <input
            type="number"
            step="0.001"
            disabled={ch1Fixed}
            placeholder={
              freqRange ? `CH1 MHz (${freqRange.ch1_range_text})` : "CH1 MHz"
            }
            title={
              ch1Fixed
                ? `Mã sóng hiện tại của CH1 chỉ có 1 tần số cố định: ${freqRange!.ch1_range_text} — đổi mã sóng khác để chỉnh được`
                : freqRange
                  ? `Khoảng cho phép: ${freqRange.ch1_range_text}`
                  : undefined
            }
            value={ch1Mhz}
            onChange={(e) => setCh1Mhz(e.target.value)}
          />
          <input
            type="number"
            step="0.001"
            disabled={ch2Fixed}
            placeholder={
              freqRange ? `CH2 MHz (${freqRange.ch2_range_text})` : "CH2 MHz"
            }
            title={
              ch2Fixed
                ? `Mã sóng hiện tại của CH2 chỉ có 1 tần số cố định: ${freqRange!.ch2_range_text} — đổi mã sóng khác để chỉnh được`
                : freqRange
                  ? `Khoảng cho phép: ${freqRange.ch2_range_text}`
                  : undefined
            }
            value={ch2Mhz}
            onChange={(e) => setCh2Mhz(e.target.value)}
          />
          <button onClick={applyFrequency} disabled={applyingAll}>Áp dụng</button>
        </div>
        {(ch1Fixed || ch2Fixed) && (
          <div className="sdr-control-hint">
            {ch1Fixed && `CH1 cố định ${freqRange!.ch1_range_text} theo mã sóng đang chọn. `}
            {ch2Fixed && `CH2 cố định ${freqRange!.ch2_range_text} theo mã sóng đang chọn.`}
          </div>
        )}

        <div className="sdr-control-row">
          <label>{`Gain (${GAIN_MIN}–${GAIN_MAX})`}</label>
          <select
            value={gainChannel}
            onChange={(e) => setGainChannel(e.target.value)}
          >
            <option value="0">Cả 2 kênh</option>
            <option value="1">Chỉ CH1</option>
            <option value="2">Chỉ CH2</option>
          </select>
          <input
            type="number"
            min={GAIN_MIN}
            max={GAIN_MAX}
            placeholder={`CH1 gain (${GAIN_MIN}-${GAIN_MAX})`}
            title={`Khoảng cho phép: ${GAIN_MIN}–${GAIN_MAX}`}
            value={ch1Gain}
            onChange={(e) => setCh1Gain(e.target.value)}
          />
          <input
            type="number"
            min={GAIN_MIN}
            max={GAIN_MAX}
            placeholder={`CH2 gain (${GAIN_MIN}-${GAIN_MAX})`}
            title={`Khoảng cho phép: ${GAIN_MIN}–${GAIN_MAX}`}
            value={ch2Gain}
            onChange={(e) => setCh2Gain(e.target.value)}
          />
          <button onClick={applyGain} disabled={applyingAll}>Áp dụng</button>
        </div>
      </details>
      )}

      <CommLogSection ref={commLogRef} moduleId={module.id} />
    </div>
  );
}

// ── Nhật ký giao tiếp (raw TX/RX) ────────────────────────────────
interface CommLogEntry {
  ts: string;
  tx: string;
  rx: string | null;
  ok: boolean;
  error: string | null;
}

interface CommLogHandle {
  refresh: () => void;
}

const CommLogSection = forwardRef<CommLogHandle, { moduleId: number }>(
  function CommLogSection({ moduleId }, ref) {
  const [open, setOpen] = useState(false);
  const [log, setLog] = useState<CommLogEntry[]>([]);
  const [loading, setLoading] = useState(false);

  const loadLog = useCallback(async () => {
    setLoading(true);
    try {
      const res = await api.get(`/sdr-rs422/modules/${moduleId}/comm-log`);
      setLog(res.data || []);
    } catch {
      /* chỉ là công cụ debug — lỗi ở đây không cần báo toast */
    } finally {
      setLoading(false);
    }
  }, [moduleId]);

  // Cho SdrModuleCard gọi làm mới ngay sau khi gửi 1 lệnh, kể cả khi panel này
  // đang đóng — vậy khi người dùng mở ra sẽ thấy ngay bản ghi mới nhất chứ
  // không phải đợi tới lần loadLog kế tiếp.
  useImperativeHandle(ref, () => ({ refresh: loadLog }), [loadLog]);

  // Chỉ tải khi mở (tránh gọi API thừa cho mọi module đang đóng), và tự làm mới
  // mỗi 3s trong lúc đang mở để theo dõi trực tiếp khi đang thao tác lệnh khác.
  useEffect(() => {
    if (!open) return;
    loadLog();
    const t = setInterval(loadLog, 3000);
    return () => clearInterval(t);
  }, [open, loadLog]);

  return (
    <details
      className="sdr-module-advanced sdr-comm-log"
      onToggle={(e) => setOpen((e.target as HTMLDetailsElement).open)}
    >
      <summary>Nhật ký giao tiếp</summary>
      <div className="sdr-comm-log-toolbar">
        <span>{log.length} bản ghi gần nhất — chỉ lưu tạm, mất khi backend restart</span>
        <button onClick={loadLog} disabled={loading}>
          ⟳ Làm mới
        </button>
      </div>
      {log.length === 0 ? (
        <div className="sdr-comm-log-empty">Chưa có giao tiếp nào được ghi nhận.</div>
      ) : (
        <div className="sdr-comm-log-list">
          {log.map((entry, i) => (
            <div
              key={i}
              className={`sdr-comm-log-entry ${entry.ok ? "ok" : "fail"}`}
            >
              <div className="sdr-comm-log-ts">
                {new Date(entry.ts).toLocaleTimeString("vi-VN")}
                {!entry.ok && <span className="sdr-comm-log-badge">LỖI</span>}
              </div>
              <div className="sdr-comm-log-frame">
                <span className="dir">TX</span> {entry.tx}
              </div>
              {entry.rx && (
                <div className="sdr-comm-log-frame">
                  <span className="dir">RX</span> {entry.rx}
                </div>
              )}
              {entry.error && (
                <div className="sdr-comm-log-error">{entry.error}</div>
              )}
            </div>
          ))}
        </div>
      )}
    </details>
  );
  },
);
