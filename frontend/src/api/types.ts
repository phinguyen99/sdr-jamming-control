/* Kieu du lieu khop JSON cua backend (backend/app/main.py, gateway.py::snapshot). */

export type Role = "admin" | "operator" | "viewer";

export interface User {
  id: number | null;
  username: string;
  full_name?: string | null;
  role: Role;
}

export type Bit = 0 | 1 | null;
export type GpioKey = "rf" | "pa1" | "pa2";

export interface BoardStats {
  uptime_ms: number;
  rs422_tx_bytes: number;
  rs422_rx_bytes: number;
  rs422_errors: number;
}

export interface BoardState {
  host: string;
  port: number;
  connected: boolean;
  connected_for_s: number | null;
  last_rx_age_s: number | null;
  fw_version: string | null;
  stats: BoardStats | null;
  last_error: string | null;
}

export interface GpioState {
  rf: Bit;
  pa1: Bit;
  pa2: Bit;
  age_s: number | null;
}

export interface SdrStatus {
  temperature: number;
  sdr_status: number; // 0 OFF, 1 CH1+CH2, 2 CH1, 3 CH2
  sdr_text: string;
  alarm_status: number;
  alarm_text: string;
  has_alarm: boolean;
  baseband_voltage_mv: number;
  adc_a_mv: number;
  adc_b_mv: number;
  init_error_code: number;
}

export interface SdrState {
  online: boolean | null;
  status: SdrStatus | null;
  ts: number | null;
  error: string | null;
  module_num: number;
  age_s: number | null;
}

export interface BlinkLastEnd {
  ts: number;
  reason: string;
  ok: boolean;
  toggles: number;
}

export interface BlinkState {
  running: boolean;
  pin: GpioKey | null;
  period_s: number;
  toggles: number;
  since: number | null;
  started_by: string | null;
  last_end: BlinkLastEnd | null;
}

export interface Status {
  board: BoardState;
  gpio: GpioState;
  sdr: SdrState;
  blink?: BlinkState;
  counters: Record<string, number>;
  user: User;
}

export interface FreqRange {
  ch1_min_khz: number;
  ch1_max_khz: number;
  ch2_min_khz: number;
  ch2_max_khz: number;
  ch1_current_khz: number;
  ch2_current_khz: number;
  ch1_range_text: string;
  ch2_range_text: string;
}

export interface SdrCodeItem {
  value: number;
  name: string;
}

export interface AppConfig {
  board_host: string;
  board_port: number;
  module_num: number;
  poll_interval_s: number;
  sdr_poll_interval_s: number;
  tracker_url: string;
  tracker_ui_url: string;
  iq_ui_url: string;
}

export interface CommLogEntry {
  ts: string;
  kind: string;
  tx: string | null;
  rx: string | null;
  ok: boolean;
  error: string | null;
}

export interface CommandLogEntry {
  id: number;
  ts: string;
  user: string | null;
  role: string | null;
  command: string;
  params: Record<string, unknown>;
  success: boolean;
  detail: string;
}

export interface EmergencyResult {
  ok: boolean;
  steps: Record<string, string>;
  gpio: Record<string, Bit>;
}
