"use strict";
/* Giao dien dieu khien khoi tao nhieu qua gateway STM32. Khong phu thuoc thu vien ngoai. */
const $ = (s, r = document) => r.querySelector(s);
const esc = (v) => String(v ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

let me = null;          // {username, role}
let canControl = false;
let isAdmin = false;
let lastStatus = null;
let freqRange = null;
let logTab = "comm";
let cfgDirty = false;

const GPIO = [
  { key: "rf", name: "Chuyển mạch RF", pin: "PC9", on: "BẬT chuyển mạch RF" },
  { key: "pa1", name: "Nguồn PA 1", pin: "PC11", on: "BẬT nguồn khuếch đại PA 1" },
  { key: "pa2", name: "Nguồn PA 2", pin: "PC10", on: "BẬT nguồn khuếch đại PA 2" },
];

async function api(method, url, body) {
  const opt = { method, headers: {}, credentials: "same-origin" };
  if (body !== undefined) { opt.headers["Content-Type"] = "application/json"; opt.body = JSON.stringify(body); }
  let r;
  try { r = await fetch(url, opt); } catch (e) { throw new Error("Không kết nối được dịch vụ điều khiển"); }
  if (r.status === 401) { showLogin(); throw new Error("Chưa đăng nhập"); }
  let data = null;
  try { data = await r.json(); } catch (_) { /* không phải JSON */ }
  if (!r.ok) {
    const d = data && data.detail;
    throw new Error(typeof d === "string" ? d : Array.isArray(d) ? d.map((x) => x.msg).join("; ") : `Lỗi HTTP ${r.status}`);
  }
  return data;
}

/* ───── đăng nhập ───── */
function showLogin() { $("#login").classList.remove("hidden"); }
function hideLogin() { $("#login").classList.add("hidden"); }
$("#loginForm").addEventListener("submit", async (e) => {
  e.preventDefault();
  const f = new FormData(e.target);
  $("#loginErr").textContent = "";
  try {
    await api("POST", "/api/auth/login", { username: f.get("username"), password: f.get("password") });
    e.target.reset(); hideLogin(); await init();
  } catch (err) { $("#loginErr").textContent = err.message === "Chưa đăng nhập" ? "Sai tài khoản hoặc mật khẩu" : err.message; }
});
$("#btnLogout").addEventListener("click", async () => {
  try { await api("POST", "/api/auth/logout"); } catch (_) {}
  location.reload();
});

/* ───── hiển thị trạng thái ───── */
function fmtDur(s) {
  if (s == null) return "—";
  s = Math.round(s);
  const h = Math.floor(s / 3600), m = Math.floor((s % 3600) / 60);
  return h ? `${h}h ${m}m` : m ? `${m}m ${s % 60}s` : `${s}s`;
}
function kv(el, rows) {
  el.innerHTML = rows.map(([k, v, cls]) => `<dt>${esc(k)}</dt><dd class="${cls || ""}">${v}</dd>`).join("");
}

function render(s) {
  lastStatus = s;
  const b = s.board, g = s.gpio, sd = s.sdr;
  const chipGw = $("#chipGw"), chipSdr = $("#chipSdr");
  chipGw.className = "chip " + (b.connected ? "ok" : "bad");
  chipGw.lastElementChild.textContent = b.connected ? "Gateway: đã kết nối" : "Gateway: mất kết nối";
  chipSdr.className = "chip " + (sd.online === true ? "ok" : sd.online === false ? "bad" : "");
  chipSdr.lastElementChild.textContent = sd.online === true ? "Khối SDR: phản hồi" : sd.online === false ? "Khối SDR: không phản hồi" : "Khối SDR: chưa rõ";

  const bn = $("#banner");
  if (!b.connected) { bn.textContent = `Không kết nối được gateway ${b.host}:${b.port}. ${b.last_error || ""} — PA1/PA2 do firmware giữ ở mức TẮT khi mất kết nối.`; bn.classList.remove("hidden"); }
  else bn.classList.add("hidden");

  $("#gwAddr").textContent = `${b.host}:${b.port}`;
  const st = b.stats;
  kv($("#gwKv"), [
    ["Kết nối TCP", b.connected ? `đang kết nối ${fmtDur(b.connected_for_s)}` : "mất kết nối", b.connected ? "ok" : "bad"],
    ["Phiên bản firmware", esc(b.fw_version || "—")],
    ["Uptime board", st ? fmtDur(st.uptime_ms / 1000) : "—"],
    ["RS422 TX / RX", st ? `${st.rs422_tx_bytes} / ${st.rs422_rx_bytes} byte` : "—"],
    ["Lỗi RS422", st ? String(st.rs422_errors) : "—", st && st.rs422_errors ? "warn" : ""],
    ["Gói nhận cuối", b.last_rx_age_s != null ? `${b.last_rx_age_s}s trước` : "—"],
    ["Lỗi gần nhất", esc(b.last_error || "không"), b.last_error ? "warn" : ""],
  ]);

  $("#gpioRows").innerHTML = GPIO.map((x) => {
    const v = g[x.key];
    const badge = v === 1 ? '<span class="badge on">BẬT</span>' : v === 0 ? '<span class="badge off">TẮT</span>' : '<span class="badge unk">?</span>';
    return `<div class="gpio-row"><div><div class="name">${esc(x.name)}</div><div class="pin">${x.pin}</div></div>${badge}
      <button class="btn small" data-ctl data-gpio="${x.key}" data-v="1">Bật</button>
      <button class="btn small off" data-ctl data-gpio="${x.key}" data-v="0">Tắt</button></div>`;
  }).join("");

  $("#sdrAddr").textContent = `module #${sd.module_num} qua RS422`;
  const ss = sd.status;
  if (ss) {
    kv($("#sdrStatus"), [
      ["Trạng thái phát", esc(ss.sdr_text), ss.sdr_status ? "warn" : ""],
      ["Nhiệt độ", `${ss.temperature} °C`],
      ["Cảnh báo", esc(ss.alarm_text), ss.has_alarm ? "bad" : "ok"],
      ["Điện áp băng gốc", `${ss.baseband_voltage_mv} mV`],
      ["ADC A / B", `${ss.adc_a_mv} / ${ss.adc_b_mv} mV`],
      ["Cập nhật", sd.age_s != null ? `${sd.age_s}s trước` : "—"],
    ]);
  } else {
    kv($("#sdrStatus"), [["Trạng thái", esc(sd.error || (b.connected ? "đang chờ phản hồi từ khối SDR…" : "chưa kết nối gateway")), sd.online === false ? "bad" : ""]]);
  }
  applyPerm();
}

function applyPerm() {
  const connected = lastStatus && lastStatus.board.connected;
  document.querySelectorAll("[data-ctl]").forEach((el) => {
    if (el.tagName === "DETAILS") { el.hidden = !canControl; return; }
    if (el.classList.contains("row")) { el.hidden = !canControl; return; }
    el.hidden = !canControl;
    if (el.tagName === "BUTTON") el.disabled = !connected;
  });
  $("#cardCfg").hidden = !isAdmin;
}

/* ───── điều khiển ───── */
function showResult(ok, msg) {
  const el = $("#sdrResult");
  el.className = "result " + (ok ? "ok" : "fail");
  el.textContent = (ok ? "✓ " : "✗ ") + msg + "  (" + new Date().toLocaleTimeString("vi-VN") + ")";
}

async function act(label, fn) {
  try { const r = await fn(); showResult(true, label); await poll(); return r; }
  catch (e) { showResult(false, `${label}: ${e.message}`); alert(`${label}\n\n${e.message}`); await poll(); }
}

document.addEventListener("click", async (e) => {
  const t = e.target.closest("button"); if (!t) return;
  if (t.dataset.gpio) {
    const x = GPIO.find((g) => g.key === t.dataset.gpio), v = Number(t.dataset.v);
    if (v === 1 && !confirm(`Xác nhận ${x.on}?\n\nThao tác này cấp nguồn/chuyển mạch phần cứng thật.`)) return;
    act(`${x.name} → ${v ? "BẬT" : "TẮT"}`, () => api("POST", `/api/gpio/${x.key}`, { value: v, confirm: v === 1 }));
  } else if (t.dataset.sw !== undefined) {
    const sw = Number(t.dataset.sw);
    if (sw !== 0 && !confirm(`Xác nhận BẬT phát xạ RF (${t.textContent.replace("Bật ", "")}) trên khối SDR?`)) return;
    act(`Khối SDR: ${t.textContent}`, () => api("POST", "/api/sdr/switch", { switch: sw, confirm: sw !== 0 }));
  }
});

$("#btnPaOff").addEventListener("click", () => act("Tắt cả 2 nguồn PA", () => api("POST", "/api/pa/off")));
$("#btnEmergency").addEventListener("click", () => {
  if (!confirm("TẮT KHẨN CẤP: tắt PA1, PA2 và gửi lệnh TẮT tới khối SDR?")) return;
  act("TẮT KHẨN CẤP", async () => {
    const r = await api("POST", "/api/emergency-off");
    if (!r.ok) throw new Error(JSON.stringify(r.steps));
    return r;
  });
});
$("#btnRefresh").addEventListener("click", async () => {
  try { render(await api("POST", "/api/gateway/refresh")); } catch (e) { alert(e.message); }
});

$("#btnCode").addEventListener("click", async () => {
  await act("Đặt mã sóng", () => api("POST", "/api/sdr/code", { channel: +$("#codeCh").value, code: +$("#codeVal").value }));
  loadFreqRange();
});
$("#btnFreq").addEventListener("click", () => {
  const a = parseFloat($("#freq1").value), b = parseFloat($("#freq2").value);
  if (!isFinite(a) || !isFinite(b)) return showResult(false, "Nhập đủ tần số CH1 và CH2 (MHz)");
  const k1 = Math.round(a * 1000), k2 = Math.round(b * 1000);
  if (freqRange && (k1 < freqRange.ch1_min_khz || k1 > freqRange.ch1_max_khz)) return showResult(false, `CH1 phải trong ${freqRange.ch1_range_text}`);
  if (freqRange && (k2 < freqRange.ch2_min_khz || k2 > freqRange.ch2_max_khz)) return showResult(false, `CH2 phải trong ${freqRange.ch2_range_text}`);
  act("Đặt tần số", () => api("POST", "/api/sdr/frequency", { channel: +$("#freqCh").value, ch1_khz: k1, ch2_khz: k2 }));
});
$("#btnGain").addEventListener("click", () => {
  const a = parseInt($("#gain1").value, 10), b = parseInt($("#gain2").value, 10);
  if (!(a >= 1 && a <= 35 && b >= 1 && b <= 35)) return showResult(false, "Gain phải trong khoảng 1–35");
  act("Đặt gain", () => api("POST", "/api/sdr/gain", { channel: +$("#gainCh").value, ch1_gain: a, ch2_gain: b }));
});
$("#btnVersion").addEventListener("click", async () => {
  try { const r = await api("GET", "/api/sdr/version"); $("#verOut").textContent = `${r.ascii}  [${r.raw}]`; }
  catch (e) { $("#verOut").textContent = e.message; }
});

async function loadFreqRange() {
  try {
    freqRange = await api("GET", "/api/sdr/frequency-range");
    $("#freqHint").textContent = `Khoảng cho phép: CH1 ${freqRange.ch1_range_text}, CH2 ${freqRange.ch2_range_text} (theo mã sóng đang chọn)`;
    if (freqRange.ch1_min_khz === freqRange.ch1_max_khz) $("#freq1").value = freqRange.ch1_min_khz / 1000;
    if (freqRange.ch2_min_khz === freqRange.ch2_max_khz) $("#freq2").value = freqRange.ch2_min_khz / 1000;
  } catch (_) { freqRange = null; $("#freqHint").textContent = ""; }
}

/* ───── cấu hình ───── */
async function loadConfig() {
  const c = await api("GET", "/api/config");
  const f = $("#cfgForm");
  for (const [k, v] of Object.entries(c)) if (f.elements[k]) f.elements[k].value = v;
  cfgDirty = false;
}
$("#cfgForm").addEventListener("input", () => { cfgDirty = true; });
$("#cfgForm").addEventListener("submit", async (e) => {
  e.preventDefault();
  const f = e.target.elements;
  const body = {
    board_host: f.board_host.value.trim(), board_port: +f.board_port.value, module_num: +f.module_num.value,
    poll_interval_s: +f.poll_interval_s.value, sdr_poll_interval_s: +f.sdr_poll_interval_s.value, tracker_url: f.tracker_url.value.trim(),
  };
  try { await api("PUT", "/api/config", body); $("#cfgMsg").textContent = "Đã lưu"; cfgDirty = false; setTimeout(() => ($("#cfgMsg").textContent = ""), 3000); }
  catch (err) { $("#cfgMsg").textContent = err.message; }
});

/* ───── nhật ký ───── */
document.querySelectorAll(".tab").forEach((t) => t.addEventListener("click", () => {
  document.querySelectorAll(".tab").forEach((x) => x.classList.toggle("active", x === t));
  logTab = t.dataset.tab; loadLog();
}));
async function loadLog() {
  const box = $("#logBox");
  try {
    if (logTab === "comm") {
      const d = await api("GET", "/api/comm-log");
      box.innerHTML = d.length ? d.map((e) => `<div class="log ${e.ok ? "" : "fail"}"><span class="ts">${new Date(e.ts).toLocaleTimeString("vi-VN")}</span>
        <b>${esc(e.kind.toUpperCase())}</b>${e.tx ? `<div><span class="dir">TX</span>${esc(e.tx)}</div>` : ""}${e.rx ? `<div><span class="dir">RX</span>${esc(e.rx)}</div>` : ""}${e.error ? `<div class="e">${esc(e.error)}</div>` : ""}</div>`).join("")
        : '<div class="empty">Chưa có giao tiếp nào.</div>';
    } else {
      const d = await api("GET", "/api/command-log?limit=100");
      box.innerHTML = d.length ? d.map((e) => `<div class="log ${e.success ? "" : "fail"}"><span class="ts">${new Date(e.ts).toLocaleString("vi-VN")}</span>
        <b>${esc(e.command)}</b> ${esc(JSON.stringify(e.params))} — ${esc(e.user || "?")} (${esc(e.role || "?")}) ${e.success ? "✓" : `<span class="e">✗ ${esc(e.detail)}</span>`}</div>`).join("")
        : '<div class="empty">Chưa có lệnh điều khiển nào được ghi.</div>';
    }
  } catch (_) { /* bỏ qua lỗi tạm thời */ }
}

/* ───── vòng cập nhật ───── */
async function poll() {
  try { render(await api("GET", "/api/status")); }
  catch (e) {
    if (e.message !== "Chưa đăng nhập") {
      const bn = $("#banner"); bn.textContent = `Mất liên lạc với dịch vụ điều khiển: ${e.message}`; bn.classList.remove("hidden");
    }
  }
}

async function init() {
  try { me = await api("GET", "/api/auth/me"); } catch (_) { return; }
  hideLogin();
  canControl = me.role === "admin" || me.role === "operator";
  isAdmin = me.role === "admin";
  $("#userName").textContent = `${me.full_name || me.username} (${me.role})`;
  $("#btnLogout").hidden = false;
  try {
    const codes = await api("GET", "/api/sdr/codes");
    $("#codeVal").innerHTML = codes.map((c) => `<option value="${c.value}">${esc(c.name)}</option>`).join("");
  } catch (_) {}
  if (isAdmin) await loadConfig().catch(() => {});
  await poll();
  if (canControl) loadFreqRange();
  loadLog();
  if (!init.timer) {
    init.timer = setInterval(poll, 1500);
    setInterval(loadLog, 3000);
    setInterval(() => { if (isAdmin && !cfgDirty && document.activeElement && !$("#cfgForm").contains(document.activeElement)) loadConfig().catch(() => {}); }, 10000);
  }
}
init();
