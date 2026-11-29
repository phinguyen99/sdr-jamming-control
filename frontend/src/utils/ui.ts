import type { Bit } from "../api/types";

export const bitText = (v: Bit): string => (v === 1 ? "BẬT" : v === 0 ? "TẮT" : "chưa rõ");

export function fmtDur(s: number | null | undefined): string {
  if (s == null) return "—";
  s = Math.round(s);
  const h = Math.floor(s / 3600);
  const m = Math.floor((s % 3600) / 60);
  return h ? `${h}h ${m}m` : m ? `${m}m ${s % 60}s` : `${s}s`;
}
