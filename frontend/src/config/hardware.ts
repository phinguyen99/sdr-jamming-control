/* MOT CHO DUY NHAT dinh nghia chan phan cung hien thi tren giao dien.
   PHAI khop firmware/include/config.h (RF_SW_PIN / PA1_PIN / PA2_PIN) - doi chan o do thi sua o day. */
import type { GpioKey } from "../api/types";

export interface PinInfo {
  key: GpioKey;
  name: string;          // ten hien thi
  short: string;         // ten ngan cho so do
  pin: string;           // chan STM32
  onTitle: string;       // tieu de hop xac nhan khi BAT
  onEffect: string;      // mo ta tac dong that
  power: boolean;        // true = cap nguon cong suat (PA); false = chi chuyen mach
}

export const PINS: Record<GpioKey, PinInfo> = {
  rf: {
    key: "rf", name: "Chuyển mạch RF", short: "Chuyển mạch RF", pin: "PC9",
    onTitle: "BẬT chuyển mạch RF", onEffect: "Kéo chân PC9 lên mức cao: đóng chuyển mạch RF trên mạch.", power: false,
  },
  pa1: {
    key: "pa1", name: "Nguồn PA 1", short: "Nguồn PA 1", pin: "PC11",
    onTitle: "BẬT nguồn khuếch đại PA 1", onEffect: "Kéo chân PC11 lên mức cao: cấp nguồn cho bộ khuếch đại công suất PA 1.", power: true,
  },
  pa2: {
    key: "pa2", name: "Nguồn PA 2", short: "Nguồn PA 2", pin: "PC10",
    onTitle: "BẬT nguồn khuếch đại PA 2", onEffect: "Kéo chân PC10 lên mức cao: cấp nguồn cho bộ khuếch đại công suất PA 2.", power: true,
  },
};

export const GPIO_KEYS: GpioKey[] = ["rf", "pa1", "pa2"];

/** Chan co che do BAT/TAT luan phien (khop BLINKABLE o backend/app/blink.py) va chu ky mac dinh (giay). */
export const BLINK_KEYS: GpioKey[] = ["pa1"];
export const BLINK_PERIOD_S = 2;

/** Nut Xac nhan cua hop thoai BAT bi khoa trong khoang nay (chong bam nham). */
export const CONFIRM_DELAY_MS = 1500;
/** Trang thai GPIO cu hon nguong nay (giay) -> coi la du lieu cu, khoa nut BAT. */
export const STALE_AFTER_S = 15;
/** Chu ky lay /api/status (ms). */
export const POLL_MS = 1500;

export const GAIN_MIN = 1;
export const GAIN_MAX = 35;

/** Cong mac dinh cua giao dien hai app anh em (dung khi cau hinh de trong). */
export const DEFAULT_TRACKER_UI_PORT = 5173;
export const DEFAULT_IQ_UI_PORT = 5174;

/** Che do phat xa cua khoi SDR (lenh 0x04). */
export const SDR_MODES = [
  { sw: 1, label: "Bật CH1 + CH2", short: "CH1+CH2" },
  { sw: 2, label: "Bật CH1", short: "CH1" },
  { sw: 3, label: "Bật CH2", short: "CH2" },
] as const;

export const ROLE_LABEL: Record<string, string> = {
  admin: "Quản trị",
  operator: "Vận hành viên",
  viewer: "Người xem",
};
