/* Lop goi API: cookie phien (uav_session) di kem moi request; 401 -> bao cho authStore. */

export class ApiError extends Error {
  status: number;
  constructor(message: string, status: number) {
    super(message);
    this.status = status;
  }
}

let onUnauthorized: () => void = () => {};
/** authStore dang ky ham nay de tranh import vong tron. */
export function setUnauthorizedHandler(fn: () => void): void {
  onUnauthorized = fn;
}

function detailOf(data: unknown, status: number): string {
  const d = (data as { detail?: unknown } | null)?.detail;
  if (typeof d === "string") return d;
  if (Array.isArray(d)) return d.map((x) => (x as { msg?: string }).msg ?? "").filter(Boolean).join("; ");
  return `Lỗi HTTP ${status}`;
}

export async function api<T>(method: string, url: string, body?: unknown, opt: { silent401?: boolean } = {}): Promise<T> {
  const init: RequestInit = { method, credentials: "same-origin", headers: {} };
  if (body !== undefined) {
    (init.headers as Record<string, string>)["Content-Type"] = "application/json";
    init.body = JSON.stringify(body);
  }
  let r: Response;
  try {
    r = await fetch(url, init);
  } catch {
    throw new ApiError("Không kết nối được dịch vụ điều khiển", 0);
  }
  let data: unknown = null;
  try {
    data = await r.json();
  } catch {
    /* khong phai JSON */
  }
  if (r.status === 401 && !opt.silent401) onUnauthorized();
  if (!r.ok) throw new ApiError(detailOf(data, r.status), r.status);
  return data as T;
}

export const get = <T>(url: string) => api<T>("GET", url);
export const post = <T>(url: string, body?: unknown) => api<T>("POST", url, body);
export const put = <T>(url: string, body?: unknown) => api<T>("PUT", url, body);
