/* Trang thai tung BUOC cua luong dieu khien (cau hinh SDR -> chuyen mach RF -> nguon PA -> phat xa SDR).
   Chi de hien thi - khong anh huong logic an toan o backend/firmware.
   Nguyen tac nhu txState.ts: khong biet thi noi la khong biet (unk), khong bao "tat/an toan" khi thieu du lieu. */
import type { Status } from "../api/types";

/** tx = dang phat / co nguon cong suat (do, nhap nhay) · on = dang bat (hoi) · ok = san sang · off = tat · unk = chua ro · bad = loi */
export type StepTone = "tx" | "on" | "ok" | "off" | "unk" | "bad";

export interface StepState {
  tone: StepTone;
  text: string;
  detail?: string;
}

export interface FlowState {
  cfg: StepState;
  rf: StepState;
  pa: StepState;
  tx: StepState;
}

const SDR_ON_TEXT: Record<number, string> = { 1: "CH1 + CH2", 2: "CH1", 3: "CH2" };
const UNK: StepState = { tone: "unk", text: "CHƯA RÕ" };

export function deriveFlow(status: Status | null, stale: boolean): FlowState {
  if (!status || stale || !status.board.connected) return { cfg: UNK, rf: UNK, pa: UNK, tx: UNK };
  const { gpio, sdr } = status;

  const cfg: StepState =
    sdr.online === true ? { tone: "ok", text: "SẴN SÀNG" }
    : sdr.online === false ? { tone: "bad", text: "KHỐI SDR KHÔNG PHẢN HỒI" }
    : UNK;

  const rf: StepState =
    gpio.rf === 1 ? { tone: "on", text: "ĐANG BẬT" }
    : gpio.rf === 0 ? { tone: "off", text: "TẮT" }
    : UNK;

  const paOn = [gpio.pa1 === 1 ? "PA 1" : null, gpio.pa2 === 1 ? "PA 2" : null].filter(Boolean) as string[];
  let pa: StepState;
  if (status.blink?.running && status.blink.pin === "pa1") {
    pa = { tone: "tx", text: "NHẤP NHÁY", detail: `PA 1 bật/tắt luân phiên mỗi ${status.blink.period_s} s` };
  } else if (paOn.length) {
    pa = { tone: "tx", text: "ĐANG CẤP NGUỒN", detail: `${paOn.join(" + ")} đang bật` };
  } else if (gpio.pa1 === null || gpio.pa2 === null) {
    pa = UNK;
  } else {
    pa = { tone: "off", text: "TẮT" };
  }

  const sw = sdr.online === true && sdr.status ? sdr.status.sdr_status : null;
  const tx: StepState =
    sw === null ? UNK
    : sw === 0 ? { tone: "off", text: "TẮT" }
    : { tone: "tx", text: "ĐANG PHÁT", detail: SDR_ON_TEXT[sw] ?? "?" };

  return { cfg, rf, pa, tx };
}

/** Doan noi giua 2 buoc "sang" khi ca hai deu dang hoat dong (san sang / bat / phat). */
export function linkLive(a: StepState, b: StepState): boolean {
  const live = (s: StepState) => s.tone === "tx" || s.tone === "on" || s.tone === "ok";
  return live(a) && live(b);
}
