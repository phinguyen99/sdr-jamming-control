import { post } from "../api/client";
import type { EmergencyResult } from "../api/types";
import { PINS } from "../config/hardware";
import { runCommand } from "../store/commandStore";
import { askConfirm } from "../store/confirmStore";
import { useStatus } from "../store/statusStore";
import { IconPower } from "./icons";

/* Nut TAT KHAN CAP: co dinh tren header (luon thay khi cuon). Chay doc lap voi lenh khac (force). */
export function EmergencyButton() {
  const connected = useStatus((s) => s.status?.board.connected === true);

  const onClick = async () => {
    const ok = await askConfirm({
      title: "TẮT KHẨN CẤP",
      lines: [
        `Tắt nguồn PA 1 (${PINS.pa1.pin}) và PA 2 (${PINS.pa2.pin}).`,
        "Gửi lệnh TẮT phát xạ tới khối SDR.",
      ],
      confirmLabel: "TẮT KHẨN CẤP",
      delayMs: 0,
      tone: "safe",
    });
    if (!ok) return;
    await runCommand("TẮT KHẨN CẤP", async () => {
      const r = await post<EmergencyResult>("/api/emergency-off");
      if (!r.ok) {
        const bad = Object.entries(r.steps).filter(([, v]) => v !== "ok").map(([k, v]) => `${k}: ${v}`);
        throw new Error(`Chưa tắt hết — ${bad.join("; ")}`);
      }
      return r;
    }, { force: true });
  };

  return (
    <button className="btn btn-emergency" onClick={onClick} disabled={!connected}
            title={connected ? "Tắt PA 1, PA 2 và lệnh TẮT tới khối SDR" : "Chưa kết nối mạch điều khiển — firmware đã tự tắt PA"}>
      <IconPower /> <span>TẮT KHẨN CẤP</span>
    </button>
  );
}
