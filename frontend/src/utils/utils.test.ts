import { describe, expect, it } from "vitest";
import { parseFreqToKhz } from "./freq";
import { resolveUiLink } from "./links";
import { deriveFlow, linkLive } from "./flowState";
import { deriveTxState, isStale } from "./txState";
import type { Status } from "../api/types";

function mk(over: Partial<{ connected: boolean; pa1: 0 | 1 | null; pa2: 0 | 1 | null; online: boolean | null; sw: number | null; age: number | null }> = {}): Status {
  const o = { connected: true, pa1: 0 as 0 | 1 | null, pa2: 0 as 0 | 1 | null, online: true as boolean | null, sw: 0 as number | null, age: 1 as number | null, ...over };
  return {
    board: { host: "h", port: 1, connected: o.connected, connected_for_s: 1, last_rx_age_s: 0, fw_version: "1.0", stats: null, last_error: null },
    gpio: { rf: 0, pa1: o.pa1, pa2: o.pa2, age_s: o.age },
    sdr: {
      online: o.online, ts: 1, error: null, module_num: 1, age_s: 1,
      status: o.sw == null ? null : { temperature: 30, sdr_status: o.sw, sdr_text: "x", alarm_status: 0, alarm_text: "", has_alarm: false, baseband_voltage_mv: 0, adc_a_mv: 0, adc_b_mv: 0, init_error_code: 0 },
    },
    counters: {}, user: { id: 1, username: "u", role: "operator" },
  };
}

describe("parseFreqToKhz", () => {
  it("hieu cac cach viet", () => {
    expect(parseFreqToKhz("2440")).toBe(2_440_000);
    expect(parseFreqToKhz("2.44g")).toBe(2_440_000);
    expect(parseFreqToKhz("433,92 M")).toBe(433_920);
    expect(parseFreqToKhz("915000k")).toBe(915_000);
    expect(parseFreqToKhz(" 2440 MHz ")).toBe(2_440_000);
  });
  it("tu choi gia tri sai", () => {
    for (const s of ["", "abc", "-5", "0", "1e3", "12x", "9999999g"]) expect(parseFreqToKhz(s)).toBeNull();
  });
});

describe("resolveUiLink", () => {
  it("dung gia tri cau hinh neu co, neu khong tu suy ra", () => {
    const loc = { protocol: "http:", hostname: "10.0.0.7" };
    expect(resolveUiLink("http://x:9", 5173, loc)).toBe("http://x:9");
    expect(resolveUiLink("", 5173, loc)).toBe("http://10.0.0.7:5173");
    expect(resolveUiLink(undefined, 5174, { protocol: "https:", hostname: "::1" })).toBe("https://[::1]:5174");
  });
});

describe("deriveTxState - khong bao an toan khi thieu du lieu", () => {
  it("an toan chi khi PA tat va SDR xac nhan tat", () => {
    expect(deriveTxState(mk(), false).level).toBe("safe");
  });
  it("PA tat nhung SDR khong phan hoi => partial, khong phai safe", () => {
    expect(deriveTxState(mk({ online: false, sw: null }), false).level).toBe("partial");
    expect(deriveTxState(mk({ online: null, sw: null }), false).level).toBe("partial");
  });
  it("PA bat hoac SDR dang phat => tx", () => {
    expect(deriveTxState(mk({ pa1: 1 }), false).level).toBe("tx");
    expect(deriveTxState(mk({ sw: 2 }), false).level).toBe("tx");
    expect(deriveTxState(mk({ pa2: 1, online: false, sw: null }), false).level).toBe("tx");
  });
  it("dang nhap nhay PA1 => luon tx, ke ca luc chan dang o nua chu ky TAT", () => {
    const s = mk({ pa1: 0 });
    s.blink = { running: true, pin: "pa1", period_s: 2, toggles: 3, since: 1, started_by: "u", last_end: null };
    expect(deriveTxState(s, false).level).toBe("tx");
  });
  it("mat ket noi / stale / chua doc => unknown", () => {
    expect(deriveTxState(mk({ connected: false }), false).level).toBe("unknown");
    expect(deriveTxState(mk(), true).level).toBe("unknown");
    expect(deriveTxState(null, true).level).toBe("unknown");
    expect(deriveTxState(mk({ pa1: null }), false).level).toBe("unknown");
  });
});

describe("deriveFlow - trang thai tung buoc cua luong dieu khien", () => {
  it("tat het + SDR phan hoi: cau hinh san sang, cac buoc con lai tat", () => {
    const f = deriveFlow(mk(), false);
    expect([f.cfg.tone, f.rf.tone, f.pa.tone, f.tx.tone]).toEqual(["ok", "off", "off", "off"]);
  });
  it("PA bat / SDR dang phat => tx; RF bat => on", () => {
    const s = mk({ pa2: 1, sw: 1 });
    s.gpio.rf = 1;
    const f = deriveFlow(s, false);
    expect([f.rf.tone, f.pa.tone, f.tx.tone]).toEqual(["on", "tx", "tx"]);
    expect(f.pa.detail).toContain("PA 2");
    expect(f.tx.detail).toBe("CH1 + CH2");
  });
  it("nhap nhay PA1 => buoc PA la tx ke ca luc chan dang TAT", () => {
    const s = mk({ pa1: 0 });
    s.blink = { running: true, pin: "pa1", period_s: 2, toggles: 1, since: 1, started_by: "u", last_end: null };
    expect(deriveFlow(s, false).pa.text).toBe("NHẤP NHÁY");
  });
  it("khong biet thi unk, SDR im lang thi bad o buoc cau hinh", () => {
    expect(deriveFlow(mk({ connected: false }), false).pa.tone).toBe("unk");
    expect(deriveFlow(mk(), true).tx.tone).toBe("unk");
    expect(deriveFlow(null, true).cfg.tone).toBe("unk");
    expect(deriveFlow(mk({ pa1: null }), false).pa.tone).toBe("unk");
    const f = deriveFlow(mk({ online: false, sw: null }), false);
    expect([f.cfg.tone, f.tx.tone]).toEqual(["bad", "unk"]);
  });
  it("duong noi chi sang khi ca 2 buoc hoat dong", () => {
    const f = deriveFlow(mk({ pa1: 1, sw: 2 }), false);
    expect(linkLive(f.pa, f.tx)).toBe(true);
    expect(linkLive(f.cfg, f.rf)).toBe(false);
  });
});

describe("isStale", () => {
  it("loi fetch, khong co du lieu hoac GPIO qua cu", () => {
    expect(isStale(null, false)).toBe(true);
    expect(isStale(mk(), true)).toBe(true);
    expect(isStale(mk({ age: 60 }), false)).toBe(true);
    expect(isStale(mk({ age: 2 }), false)).toBe(false);
    expect(isStale(mk({ connected: false, age: 60 }), false)).toBe(false);
  });
});
