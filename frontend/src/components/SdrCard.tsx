import { post } from "../api/client";
import { CONFIRM_DELAY_MS, SDR_MODES } from "../config/hardware";
import { useAuth } from "../store/authStore";
import { runCommand, useCommand } from "../store/commandStore";
import { askConfirm } from "../store/confirmStore";
import { useStatus } from "../store/statusStore";
import { bitText } from "../utils/ui";

type Level = "off" | "on" | "unk";

export function SdrCard() {
  const status = useStatus((s) => s.status);
  const stale = useStatus((s) => s.stale);
  const busy = useCommand((s) => s.busy);
  const last = useCommand((s) => s.last);
  const canControl = useAuth((s) => s.canControl);
  const connected = status?.board.connected === true;
  const sd = status?.sdr;
  const ss = sd?.status ?? null;
  // Chi tin trang thai SDR khi du lieu moi, gateway con noi va khoi SDR dang phan hoi.
  const active = !stale && connected && sd?.online === true && ss ? ss.sdr_status : null;
  const canOn = connected && !stale && !busy;

  const level: Level = active === null ? "unk" : active === 0 ? "off" : "on";
  const modeText = SDR_MODES.find((m) => m.sw === active)?.short ?? ss?.sdr_text ?? "";
  const heroText = active === null ? "CHƯA RÕ" : active === 0 ? "ĐANG TẮT" : `ĐANG PHÁT — ${modeText.replace("+", " + ")}`;
  const heroSub = active !== null ? null
    : !connected ? "Chưa kết nối mạch điều khiển."
    : sd?.online === false ? "Khối SDR không phản hồi qua RS422."
    : "Đang chờ phản hồi từ khối SDR…";

  const turnOn = async (sw: number, label: string, short: string) => {
    const g = status?.gpio;
    const ok = await askConfirm({
      title: `BẬT phát xạ RF — ${short}`,
      lines: [
        `Gửi lệnh bật phát xạ tới khối SDR #${sd?.module_num ?? "?"} qua RS422 (${label.toLowerCase()}).`,
        `Phát xạ thực tế còn phụ thuộc phần cứng phía sau. Hiện tại: chuyển mạch RF ${bitText(g?.rf ?? null)}, PA 1 ${bitText(g?.pa1 ?? null)}, PA 2 ${bitText(g?.pa2 ?? null)}.`,
      ],
      warning: "Đây là thao tác điều khiển phần cứng thật.",
      confirmLabel: "Xác nhận BẬT",
      delayMs: CONFIRM_DELAY_MS,
      tone: "danger",
    });
    if (!ok) return;
    await runCommand(`Khối SDR: ${label}`, () => post("/api/sdr/switch", { switch: sw, confirm: true }));
  };

  const turnOff = () => runCommand("Khối SDR: Tắt phát xạ", () => post("/api/sdr/switch", { switch: 0, confirm: false }), { force: true });

  const rows: [string, string, string?][] = ss
    ? [
        ["Nhiệt độ", `${ss.temperature} °C`],
        ["Cảnh báo", ss.has_alarm ? ss.alarm_text : "Không có", ss.has_alarm ? "val-bad" : "val-ok"],
        ["Điện áp băng gốc", `${ss.baseband_voltage_mv} mV`],
        ["ADC A / B", `${ss.adc_a_mv} / ${ss.adc_b_mv} mV`],
        ["Cập nhật", sd?.age_s != null ? `${sd.age_s}s trước` : "—"],
      ]
    : [];

  return (
    <div className="sdr-ctl">
      <div className={`hero hero-${level}`} role="status" aria-live="polite">
        <strong>{heroText}</strong>
        {heroSub && <span>{heroSub}</span>}
      </div>

      {canControl && (
        <>
          <div className="sdr-modes">
            {SDR_MODES.map((m) => (
              <button key={m.sw} className={`btn btn-lg${active === m.sw ? " btn-active" : ""}`} aria-pressed={active === m.sw} disabled={!canOn}
                      onClick={() => void turnOn(m.sw, m.label, m.short)}>{m.label}</button>
            ))}
          </div>
          <button className={`btn btn-lg btn-off sdr-off${active === 0 ? " btn-active-off" : ""}`} disabled={!connected} onClick={() => void turnOff()}>
            TẮT phát xạ
          </button>
          {last && (
            <div className={`result ${last.ok ? "result-ok" : "result-fail"}`} role="status">
              {last.ok ? "✓ " : "✗ "}{last.msg} <span className="muted">({new Date(last.at).toLocaleTimeString("vi-VN", { hour12: false })})</span>
            </div>
          )}
        </>
      )}

      <dl className={`kv kv-sdr${stale ? " kv-stale" : ""}`}>
        {rows.map(([k, v, c]) => (
          <div className="kv-row" key={k}><dt>{k}</dt><dd className={c}>{v}</dd></div>
        ))}
      </dl>
    </div>
  );
}
