import { useCallback, useEffect, useRef, useState } from "react";
import { get, post } from "../api/client";
import type { FreqRange, SdrCodeItem } from "../api/types";
import { GAIN_MAX, GAIN_MIN } from "../config/hardware";
import { runCommand, useCommand } from "../store/commandStore";
import { useStatus } from "../store/statusStore";
import { HelpTip } from "./Tip";
import { khzToMhzText, parseFreqToKhz } from "../utils/freq";

const CHANNEL_ALL = [
  { v: 0, t: "Cả 2 kênh" },
  { v: 1, t: "Chỉ CH1" },
  { v: 2, t: "Chỉ CH2" },
];

/* Cau hinh khoi SDR: ma song, tan so, gain, doc phien ban. Khong tu bat phat xa (chi dat tham so). */
export function SdrAdvanced() {
  const busy = useCommand((s) => s.busy);
  const connected = useStatus((s) => s.status?.board.connected === true);
  const sdrOnline = useStatus((s) => s.status?.sdr.online === true);
  const disabled = !connected || busy;

  const [codes, setCodes] = useState<SdrCodeItem[]>([]);
  const [codeCh, setCodeCh] = useState(0);
  const [codeVal, setCodeVal] = useState<number | "">("");
  const [range, setRange] = useState<FreqRange | null>(null);
  const [freqCh, setFreqCh] = useState(0);
  const [f1, setF1] = useState("");
  const [f2, setF2] = useState("");
  const [gainCh, setGainCh] = useState(0);
  const [g1, setG1] = useState("");
  const [g2, setG2] = useState("");
  const [msg, setMsg] = useState<{ ok: boolean; text: string } | null>(null);
  const [ver, setVer] = useState<string>("");
  const touched = useRef({ f1: false, f2: false });

  useEffect(() => {
    get<SdrCodeItem[]>("/api/sdr/codes").then((c) => { setCodes(c); setCodeVal((v) => (v === "" && c.length ? c[0].value : v)); }).catch(() => {});
  }, []);

  const loadRange = useCallback(async () => {
    try {
      const r = await get<FreqRange>("/api/sdr/frequency-range");
      setRange(r);
      const pre = (cur: number, min: number, max: number) => (cur > 0 ? cur : min === max ? min : 0);
      if (!touched.current.f1) { const k = pre(r.ch1_current_khz, r.ch1_min_khz, r.ch1_max_khz); if (k) setF1(khzToMhzText(k)); }
      if (!touched.current.f2) { const k = pre(r.ch2_current_khz, r.ch2_min_khz, r.ch2_max_khz); if (k) setF2(khzToMhzText(k)); }
    } catch {
      setRange(null);
    }
  }, []);

  // Doc khoang tan so khi khoi SDR bat dau phan hoi (lenh DOC), khong spam khi dang offline.
  useEffect(() => { if (sdrOnline && !range) void loadRange(); }, [sdrOnline, range, loadRange]);

  const fail = (text: string) => setMsg({ ok: false, text });

  const applyCode = async () => {
    if (codeVal === "") return fail("Chọn mã sóng");
    setMsg(null);
    const r = await runCommand("Đặt mã sóng", () => post("/api/sdr/code", { channel: codeCh, code: codeVal }));
    if (r.ok) void loadRange();
  };

  const applyFreq = async () => {
    const k1 = parseFreqToKhz(f1), k2 = parseFreqToKhz(f2);
    if (k1 === null || k2 === null) return fail("Nhập đủ tần số CH1 và CH2 (MHz, vd 2440 hoặc 2.44g)");
    if (range && (k1 < range.ch1_min_khz || k1 > range.ch1_max_khz)) return fail(`CH1 phải trong ${range.ch1_range_text}`);
    if (range && (k2 < range.ch2_min_khz || k2 > range.ch2_max_khz)) return fail(`CH2 phải trong ${range.ch2_range_text}`);
    setMsg(null);
    await runCommand("Đặt tần số", () => post("/api/sdr/frequency", { channel: freqCh, ch1_khz: k1, ch2_khz: k2 }));
  };

  const applyGain = async () => {
    const a = Number(g1), b = Number(g2);
    const okv = (x: number, s: string) => s.trim() !== "" && Number.isInteger(x) && x >= GAIN_MIN && x <= GAIN_MAX;
    if (!okv(a, g1) || !okv(b, g2)) return fail(`Gain phải là số nguyên trong khoảng ${GAIN_MIN}–${GAIN_MAX}`);
    setMsg(null);
    await runCommand("Đặt gain", () => post("/api/sdr/gain", { channel: gainCh, ch1_gain: a, ch2_gain: b }));
  };

  const readVersion = async () => {
    try {
      const r = await get<{ raw: string; ascii: string }>("/api/sdr/version");
      setVer(`${r.ascii}  [${r.raw}]`);
    } catch (e) {
      setVer((e as Error).message);
    }
  };

  const freqHint = (s: string) => {
    if (!s.trim()) return null;
    const k = parseFreqToKhz(s);
    return k === null ? <span className="field-bad">không hợp lệ</span> : <span className="muted">= {khzToMhzText(k)} MHz</span>;
  };

  return (
    <div className="sdr-adv">
      <div className="ctl-row">
        <label>Mã sóng <HelpTip tip="Chọn mã sóng cho từng kênh rồi bấm Áp dụng. Khoảng tần số cho phép phụ thuộc mã sóng đang chọn." /></label>
        <select value={codeCh} onChange={(e) => setCodeCh(+e.target.value)} aria-label="Kênh của mã sóng">
          <option value={0}>CH1</option><option value={1}>CH2</option>
        </select>
        <select value={codeVal} onChange={(e) => setCodeVal(+e.target.value)} aria-label="Mã sóng">
          {codes.map((c) => <option key={c.value} value={c.value}>{c.name}</option>)}
        </select>
        <button className="btn btn-sm" disabled={disabled} onClick={() => void applyCode()}>Áp dụng</button>
      </div>

      <div className="ctl-row">
        <label>Tần số <HelpTip tip="Nhập theo MHz. Hiểu cả các cách viết như “2.44g”, “433,92 M”, “915000k”. Giá trị phải nằm trong khoảng cho phép ghi bên dưới." /></label>
        <select value={freqCh} onChange={(e) => setFreqCh(+e.target.value)} aria-label="Kênh áp dụng tần số">
          {CHANNEL_ALL.map((c) => <option key={c.v} value={c.v}>{c.t}</option>)}
        </select>
        <div className="field">
          <input value={f1} placeholder="CH1 (MHz)" inputMode="decimal" aria-label="Tần số CH1"
                 onChange={(e) => { touched.current.f1 = true; setF1(e.target.value); }} />
          {freqHint(f1)}
        </div>
        <div className="field">
          <input value={f2} placeholder="CH2 (MHz)" inputMode="decimal" aria-label="Tần số CH2"
                 onChange={(e) => { touched.current.f2 = true; setF2(e.target.value); }} />
          {freqHint(f2)}
        </div>
        <button className="btn btn-sm" disabled={disabled} onClick={() => void applyFreq()}>Áp dụng</button>
      </div>
      <div className="hint muted">
        {range ? `Khoảng cho phép: CH1 ${range.ch1_range_text}, CH2 ${range.ch2_range_text}.` : "Chưa đọc được khoảng tần số từ khối SDR."}
      </div>

      <div className="ctl-row">
        <label>Gain <HelpTip tip={`Số nguyên trong khoảng ${GAIN_MIN}–${GAIN_MAX}, đặt riêng cho CH1 và CH2.`} /></label>
        <select value={gainCh} onChange={(e) => setGainCh(+e.target.value)} aria-label="Kênh áp dụng gain">
          {CHANNEL_ALL.map((c) => <option key={c.v} value={c.v}>{c.t}</option>)}
        </select>
        <input className="num" type="number" min={GAIN_MIN} max={GAIN_MAX} value={g1} placeholder="CH1" aria-label="Gain CH1" onChange={(e) => setG1(e.target.value)} />
        <input className="num" type="number" min={GAIN_MIN} max={GAIN_MAX} value={g2} placeholder="CH2" aria-label="Gain CH2" onChange={(e) => setG2(e.target.value)} />
        <button className="btn btn-sm" disabled={disabled} onClick={() => void applyGain()}>Áp dụng</button>
      </div>

      <div className="ctl-row">
        <label />
        <button className="btn btn-sm" disabled={!connected} onClick={() => void readVersion()}>Đọc phiên bản khối SDR</button>
        <span className="muted mono">{ver}</span>
      </div>

      {msg && <div className={`result ${msg.ok ? "result-ok" : "result-fail"}`} role="alert">{msg.ok ? "✓ " : "✗ "}{msg.text}</div>}
    </div>
  );
}
