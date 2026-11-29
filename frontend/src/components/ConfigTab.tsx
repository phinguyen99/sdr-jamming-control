import { useEffect, useState, type FormEvent } from "react";
import { get, put } from "../api/client";
import type { AppConfig } from "../api/types";
import { DEFAULT_IQ_UI_PORT, DEFAULT_TRACKER_UI_PORT } from "../config/hardware";
import { useConfig } from "../store/configStore";
import { toast } from "../store/toastStore";
import { resolveUiLink } from "../utils/links";
import { HelpTip } from "./Tip";

/* Chi admin (App chi ve tab nay cho admin; backend van kiem tra quyen that). */
export function ConfigTab() {
  const setGlobal = useConfig((s) => s.set);
  const [cfg, setCfg] = useState<AppConfig | null>(null);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);

  useEffect(() => {
    get<AppConfig>("/api/config").then(setCfg).catch((e: Error) => setErr(e.message));
  }, []);

  if (!cfg) return <section className="card"><h2>Cấu hình kết nối</h2>{err ? <div className="result result-fail">{err}</div> : <div className="muted">Đang tải…</div>}</section>;

  const set = <K extends keyof AppConfig>(k: K, v: AppConfig[K]) => setCfg({ ...cfg, [k]: v });
  const num = (k: "board_port" | "module_num" | "poll_interval_s" | "sdr_poll_interval_s", step?: string, min?: number, max?: number, label?: string) => (
    <label>{label}
      <input type="number" step={step} min={min} max={max} required value={Number.isNaN(cfg[k]) ? "" : cfg[k]} onChange={(e) => set(k, e.target.valueAsNumber)} />
    </label>
  );

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setErr(null);
    try {
      const saved = await put<AppConfig>("/api/config", {
        board_host: cfg.board_host.trim(), board_port: cfg.board_port, module_num: cfg.module_num,
        poll_interval_s: cfg.poll_interval_s, sdr_poll_interval_s: cfg.sdr_poll_interval_s,
        tracker_url: cfg.tracker_url.trim(), tracker_ui_url: cfg.tracker_ui_url.trim(), iq_ui_url: cfg.iq_ui_url.trim(),
      });
      setCfg(saved);
      setGlobal(saved);
      toast("Đã lưu cấu hình", "success");
    } catch (ex) {
      setErr((ex as Error).message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="cards">
      <section className="card">
        <h2>Cấu hình kết nối</h2>
        <form className="form" onSubmit={submit}>
          <label><span>IP mạch điều khiển <HelpTip tip="Đổi IP/cổng mạch điều khiển sẽ nối lại kết nối: firmware tự kéo PA 1/PA 2 về mức thấp trong lúc nối lại." /></span><input required value={cfg.board_host} onChange={(e) => set("board_host", e.target.value)} /></label>
          {num("board_port", undefined, 1, 65535, "Cổng TCP")}
          {num("module_num", undefined, 0, 255, "Địa chỉ khối SDR (module)")}
          {num("poll_interval_s", "0.5", 0.5, 60, "Chu kỳ đọc GPIO (s)")}
          {num("sdr_poll_interval_s", "1", 1, 300, "Chu kỳ đọc trạng thái SDR (s)")}
          <label>UAV-Tracker — API đăng nhập chung<input required value={cfg.tracker_url} onChange={(e) => set("tracker_url", e.target.value)} /></label>
          <h3>Liên kết điều hướng ở header <HelpTip tip="Để trống = cùng địa chỉ đang mở trang này, cổng mặc định (ví dụ trong ô nhập)." /></h3>
          <label>Giao diện Theo dõi PTBKNL
            <input value={cfg.tracker_ui_url} placeholder={resolveUiLink("", DEFAULT_TRACKER_UI_PORT)} onChange={(e) => set("tracker_ui_url", e.target.value)} />
          </label>
          <label>Giao diện Phân tích IQ
            <input value={cfg.iq_ui_url} placeholder={resolveUiLink("", DEFAULT_IQ_UI_PORT)} onChange={(e) => set("iq_ui_url", e.target.value)} />
          </label>
          {err && <div className="result result-fail" role="alert">{err}</div>}
          <div className="row"><button className="btn btn-primary" type="submit" disabled={busy}>{busy ? "Đang lưu…" : "Lưu cấu hình"}</button></div>
        </form>
      </section>
    </div>
  );
}
