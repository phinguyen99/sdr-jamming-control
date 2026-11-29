import { post } from "../api/client";
import { BLINK_KEYS, BLINK_PERIOD_S, CONFIRM_DELAY_MS, PINS } from "../config/hardware";
import type { GpioKey } from "../api/types";
import { useAuth } from "../store/authStore";
import { runCommand, useCommand } from "../store/commandStore";
import { askConfirm } from "../store/confirmStore";
import { useStatus } from "../store/statusStore";
import { bitText } from "../utils/ui";

/* Dieu khien GPIO cua mach dieu khien, chia 2 buoc cua luong: RfSwitchPanel (chuyen mach RF) va PaPanel (nguon PA1/PA2).
   Tieu de/trang thai tung buoc do FlowStep (ControlTab) hien thi. */

function useGpioActions() {
  const status = useStatus((s) => s.status);
  const stale = useStatus((s) => s.stale);
  const busy = useCommand((s) => s.busy);
  const canControl = useAuth((s) => s.canControl);
  const connected = status?.board.connected === true;
  const canOn = connected && !stale && !busy;     // BAT: chi khi du lieu moi, khong co lenh khac dang chay
  const canOff = connected;                       // TAT: luon cho phep khi con ket noi (huong an toan)
  const blinking = status?.blink?.running === true ? status.blink.pin : null;

  const turnOn = async (k: GpioKey) => {
    const p = PINS[k];
    const g = status?.gpio;
    const ok = await askConfirm({
      title: p.onTitle,
      lines: [p.onEffect, `Trạng thái hiện tại: chuyển mạch RF ${bitText(g?.rf ?? null)}, PA 1 ${bitText(g?.pa1 ?? null)}, PA 2 ${bitText(g?.pa2 ?? null)}.`],
      warning: "Đây là thao tác điều khiển phần cứng thật.",
      confirmLabel: "Xác nhận BẬT",
      delayMs: CONFIRM_DELAY_MS,
      tone: "danger",
    });
    if (!ok) return;
    await runCommand(`${p.name} → BẬT`, () => post(`/api/gpio/${k}`, { value: 1, confirm: true }));
  };

  const turnOff = (k: GpioKey) =>
    runCommand(`${PINS[k].name} → TẮT`, () => post(`/api/gpio/${k}`, { value: 0, confirm: false }), { force: true });

  const startBlink = async (k: GpioKey) => {
    const p = PINS[k];
    const ok = await askConfirm({
      title: `NHẤP NHÁY ${p.name} (${p.pin})`,
      lines: [
        `Chân ${p.pin} sẽ BẬT rồi TẮT luân phiên, mỗi trạng thái ${BLINK_PERIOD_S} giây, cho tới khi bạn bấm "Dừng nhấp nháy".`,
        "Mỗi lần BẬT: " + p.onEffect,
        "Tự dừng và tắt chân khi: bấm Tắt khẩn cấp / Tắt PA, mất kết nối mạch điều khiển, hoặc lỗi đọc lại. Không tự chạy lại sau khi nối lại.",
      ],
      warning: "Đây là thao tác điều khiển phần cứng thật, lặp lại liên tục.",
      confirmLabel: "Xác nhận NHẤP NHÁY",
      delayMs: CONFIRM_DELAY_MS,
      tone: "danger",
    });
    if (!ok) return;
    await runCommand(`${p.name} → nhấp nháy ${BLINK_PERIOD_S} s`, () =>
      post(`/api/gpio/${k}/blink`, { period_s: BLINK_PERIOD_S, confirm: true }));
  };

  const stopBlink = () => runCommand("Dừng nhấp nháy", () => post("/api/blink/stop"), { force: true });
  const paOff = () => runCommand("Tắt cả 2 nguồn PA", () => post("/api/pa/off"), { force: true });

  return { status, stale, canControl, canOn, canOff, blinking, turnOn, turnOff, startBlink, stopBlink, paOff };
}

function GpioRow({ k }: { k: GpioKey }) {
  const a = useGpioActions();
  const p = PINS[k];
  const v = a.status?.gpio[k] ?? null;
  const cls = v === 1 ? (p.power ? "badge-on-power" : "badge-on") : v === 0 ? "badge-off" : "badge-unk";
  return (
    <div className="gpio-row">
      <div>
        <div className="gpio-name">{p.name}</div>
        <div className="gpio-pin">{p.pin}</div>
      </div>
      <span className={`badge ${cls}${a.stale && v !== null ? " badge-stale" : ""}`} title={a.stale && v !== null ? "Dữ liệu cũ" : undefined}>
        {a.blinking === k ? (v === 1 ? "NHẤP NHÁY · BẬT" : "NHẤP NHÁY · TẮT") : v === 1 ? "BẬT" : v === 0 ? "TẮT" : "?"}
      </span>
      {a.canControl && (
        <div className="gpio-btns">
          <button className="btn btn-sm" disabled={!a.canOn || a.blinking === k} onClick={() => void a.turnOn(k)}>Bật</button>
          <button className="btn btn-sm btn-off" disabled={!a.canOff} onClick={() => void a.turnOff(k)}>Tắt</button>
          {BLINK_KEYS.includes(k) && (a.blinking === k ? (
            <button className="btn btn-sm btn-off" disabled={!a.canOff} onClick={() => void a.stopBlink()}>Dừng nhấp nháy</button>
          ) : (
            <button className="btn btn-sm" disabled={!a.canOn || a.blinking !== null} onClick={() => void a.startBlink(k)}>
              Nhấp nháy {BLINK_PERIOD_S} s
            </button>
          ))}
        </div>
      )}
    </div>
  );
}

/** Buoc 2: chuyen mach RF. */
export function RfSwitchPanel() {
  return <div className="gpio"><GpioRow k="rf" /></div>;
}

/** Buoc 3: nguon khuech dai PA1 + PA2 (+ nut tat ca). */
export function PaPanel() {
  const a = useGpioActions();
  return (
    <>
      <div className="gpio">
        <GpioRow k="pa1" />
        <GpioRow k="pa2" />
      </div>
      {a.canControl && (
        <div className="row">
          <button className="btn btn-sm" disabled={!a.canOff} onClick={() => void a.paOff()}>Tắt cả 2 nguồn PA</button>
        </div>
      )}
    </>
  );
}
