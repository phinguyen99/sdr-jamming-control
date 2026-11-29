import { useEffect, useState } from "react";
import { get } from "../api/client";
import type { CommLogEntry, CommandLogEntry } from "../api/types";

type Sub = "comm" | "cmd";
const time = (iso: string, full: boolean) => {
  const d = new Date(iso);
  return full ? d.toLocaleString("vi-VN", { hour12: false }) : d.toLocaleTimeString("vi-VN", { hour12: false });
};

/* Chi poll khi tab dang mo (component chi mount khi tab duoc chon). */
export function LogTab() {
  const [sub, setSub] = useState<Sub>("comm");
  const [onlyErr, setOnlyErr] = useState(false);
  const [comm, setComm] = useState<CommLogEntry[] | null>(null);
  const [cmd, setCmd] = useState<CommandLogEntry[] | null>(null);
  const [err, setErr] = useState<string | null>(null);

  useEffect(() => {
    let alive = true;
    const load = async () => {
      try {
        if (sub === "comm") { const d = await get<CommLogEntry[]>("/api/comm-log"); if (alive) setComm(d); }
        else { const d = await get<CommandLogEntry[]>("/api/command-log?limit=100"); if (alive) setCmd(d); }
        if (alive) setErr(null);
      } catch (e) { if (alive) setErr((e as Error).message); }
    };
    void load();
    const id = setInterval(load, 3000);
    return () => { alive = false; clearInterval(id); };
  }, [sub]);

  const commRows = (comm ?? []).filter((e) => !onlyErr || !e.ok);
  const cmdRows = (cmd ?? []).filter((e) => !onlyErr || !e.success);

  return (
    <section className="card card-wide">
      <div className="tabs" role="tablist">
        <button role="tab" aria-selected={sub === "comm"} className={`tab${sub === "comm" ? " tab-active" : ""}`} onClick={() => setSub("comm")}>Nhật ký giao tiếp</button>
        <button role="tab" aria-selected={sub === "cmd"} className={`tab${sub === "cmd" ? " tab-active" : ""}`} onClick={() => setSub("cmd")}>Nhật ký điều khiển</button>
        <label className="tabs-filter"><input type="checkbox" checked={onlyErr} onChange={(e) => setOnlyErr(e.target.checked)} /> Chỉ hiện lỗi</label>
      </div>
      {err && <div className="result result-fail" role="alert">{err}</div>}
      <div className="logbox">
        {sub === "comm" && (comm === null ? <div className="empty">Đang tải…</div> : commRows.length === 0 ? <div className="empty">{onlyErr ? "Không có lỗi giao tiếp." : "Chưa có giao tiếp nào."}</div> :
          commRows.map((e, i) => (
            <div key={`${e.ts}-${i}`} className={`log${e.ok ? "" : " log-fail"}`}>
              <span className="log-ts">{time(e.ts, false)}</span>
              <b>{e.kind.toUpperCase()}</b>
              {!e.ok && <span className="log-tag">LỖI</span>}
              {e.tx && <div><span className="log-dir">TX</span>{e.tx}</div>}
              {e.rx && <div><span className="log-dir">RX</span>{e.rx}</div>}
              {e.error && <div className="log-err">{e.error}</div>}
            </div>
          )))}
        {sub === "cmd" && (cmd === null ? <div className="empty">Đang tải…</div> : cmdRows.length === 0 ? <div className="empty">{onlyErr ? "Không có lệnh lỗi." : "Chưa có lệnh điều khiển nào được ghi."}</div> :
          cmdRows.map((e) => (
            <div key={e.id} className={`log${e.success ? "" : " log-fail"}`}>
              <span className="log-ts">{time(e.ts, true)}</span>
              <b>{e.command}</b> <span className="muted">{JSON.stringify(e.params)}</span> — {e.user ?? "?"} ({e.role ?? "?"}){" "}
              {e.success ? <span className="log-ok">✓</span> : <span className="log-err">✗ {e.detail}</span>}
            </div>
          )))}
      </div>
    </section>
  );
}
