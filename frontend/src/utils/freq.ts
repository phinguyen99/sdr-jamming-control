/* Doc tan so nguoi dung nhap. Khong don vi = MHz. Hieu: "2440", "2.44g", "433,92 M", "915000k", "2440 MHz".
   Tra ve kHz (so nguyen) hoac null neu khong hop le. */
export function parseFreqToKhz(input: string): number | null {
  const s = input.trim().replace(/\s+/g, "").replace(",", ".");
  const m = /^(\d+(?:\.\d+)?|\.\d+)([kmg]?)(?:hz)?$/i.exec(s);
  if (!m) return null;
  const v = parseFloat(m[1]);
  const unit = m[2].toLowerCase();
  const khz = unit === "k" ? v : unit === "g" ? v * 1_000_000 : v * 1000; // mac dinh MHz
  const r = Math.round(khz);
  return Number.isFinite(r) && r > 0 && r <= 0xffffffff ? r : null;
}

export function khzToMhzText(khz: number): string {
  return String(Math.round(khz) / 1000);
}
