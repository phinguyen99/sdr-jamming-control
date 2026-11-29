/* Suy ra trang thai phat xa TONG THE de hien thi. Chi de nhin - khong anh huong logic an toan o backend/firmware.
   Nguyen tac: khong biet thi noi la khong biet (xam), khong bao "an toan" khi thieu du lieu. */
import type { Status } from "../api/types";
import { STALE_AFTER_S } from "../config/hardware";

export type TxLevel = "unknown" | "safe" | "partial" | "tx";

export interface TxState {
  level: TxLevel;
  title: string;
  detail: string;
}

const SDR_ON_TEXT: Record<number, string> = { 1: "CH1 + CH2", 2: "CH1", 3: "CH2" };

/** stale = khong lay duoc /api/status, hoac GPIO doc lai da qua cu. */
export function isStale(status: Status | null, fetchFailed: boolean): boolean {
  if (!status) return true;
  if (fetchFailed) return true;
  const age = status.gpio.age_s;
  return status.board.connected && age != null && age > STALE_AFTER_S;
}

export function deriveTxState(status: Status | null, stale: boolean): TxState {
  if (!status || stale) {
    return {
      level: "unknown",
      title: "CHƯA RÕ — dữ liệu không còn cập nhật",
      detail: status ? "Mất liên lạc với dịch vụ điều khiển hoặc trạng thái đã cũ. Không coi là an toàn." : "Đang chờ dữ liệu đầu tiên…",
    };
  }
  const { board, gpio, sdr } = status;
  if (!board.connected) {
    return {
      level: "unknown",
      title: "CHƯA RÕ — mất kết nối mạch điều khiển",
      detail: "Firmware đã tự kéo PA1/PA2 về mức thấp khi mất kết nối. Khối SDR chưa rõ trạng thái phát.",
    };
  }
  const sdrOn = sdr.online === true && sdr.status != null && sdr.status.sdr_status !== 0;
  const active: string[] = [];
  if (status.blink?.running && status.blink.pin === "pa1") active.push(`PA 1 đang NHẤP NHÁY (bật/tắt luân phiên ${status.blink.period_s} s)`);
  else if (gpio.pa1 === 1) active.push("PA 1 đang cấp nguồn");
  if (gpio.pa2 === 1) active.push("PA 2 đang cấp nguồn");
  if (sdrOn) active.push(`Khối SDR đang phát ${SDR_ON_TEXT[sdr.status!.sdr_status] ?? "?"}`);
  if (active.length) return { level: "tx", title: "ĐANG PHÁT / CÓ NGUỒN CÔNG SUẤT", detail: active.join(" · ") };

  if (gpio.pa1 === null || gpio.pa2 === null) {
    return { level: "unknown", title: "CHƯA RÕ — chưa đọc được trạng thái PA", detail: "Đang chờ mạch điều khiển trả trạng thái chân PA1/PA2." };
  }
  const sdrOff = sdr.online === true && sdr.status != null && sdr.status.sdr_status === 0;
  if (sdrOff) return { level: "safe", title: "ĐANG TẮT", detail: "PA 1, PA 2 đã tắt · khối SDR không phát." };
  return {
    level: "partial",
    title: "PA ĐÃ TẮT — khối SDR chưa rõ",
    detail: "Nguồn PA 1/PA 2 đang tắt nhưng chưa xác nhận được trạng thái phát của khối SDR (không phản hồi qua RS422).",
  };
}
