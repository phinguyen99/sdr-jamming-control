import { useState } from "react";
import { useStatus } from "../store/statusStore";
import { fmtDur } from "../utils/ui";
import { IconRefresh } from "./icons";
import { HelpTip } from "./Tip";

export function BoardCard() {
  const status = useStatus((s) => s.status);
  const refresh = useStatus((s) => s.refresh);
  const [busy, setBusy] = useState(false);
  const b = status?.board;
  const st = b?.stats;

  const rows: [string, string, string?][] = b
    ? [
        ["Kết nối TCP", b.connected ? `đang kết nối ${fmtDur(b.connected_for_s)}` : "mất kết nối", b.connected ? "val-ok" : "val-bad"],
        ["Phiên bản firmware", b.fw_version ?? "—"],
        ["Uptime board", st ? fmtDur(st.uptime_ms / 1000) : "—"],
        ["RS422 TX / RX", st ? `${st.rs422_tx_bytes} / ${st.rs422_rx_bytes} byte` : "—"],
        ["Lỗi RS422", st ? String(st.rs422_errors) : "—", st && st.rs422_errors ? "val-warn" : ""],
        ["Gói nhận cuối", b.last_rx_age_s != null ? `${b.last_rx_age_s}s trước` : "—"],
        ["Lỗi gần nhất", b.last_error || "không", b.last_error ? "val-warn" : ""],
      ]
    : [];

  return (
    <div className="cards">
      <section className="card">
        <h2>Mạch điều khiển <small className="mono">{b ? `${b.host}:${b.port}` : ""}</small></h2>
        <dl className="kv">
          {rows.length ? rows.map(([k, v, c]) => <div className="kv-row" key={k}><dt>{k}</dt><dd className={c}>{v}</dd></div>) : <div className="muted">Đang chờ dữ liệu…</div>}
        </dl>
        <div className="row">
          <button className="btn btn-sm" disabled={busy} onClick={async () => { setBusy(true); await refresh(); setBusy(false); }}>
            <IconRefresh /> Đọc lại trạng thái
          </button>
          <HelpTip tip={<>
            <p>Nút này chỉ gửi lệnh ĐỌC (ping, trạng thái GPIO, thống kê RS422).</p>
            <p>Mạch điều khiển chỉ nhận một kết nối TCP: phiên khác nối vào sẽ đá dịch vụ ra và PA bị tắt.</p>
          </>} />
        </div>
      </section>
    </div>
  );
}
