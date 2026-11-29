import { useEffect, useRef, useState } from "react";
import { DEFAULT_IQ_UI_PORT, DEFAULT_TRACKER_UI_PORT, ROLE_LABEL } from "../config/hardware";
import { useAuth } from "../store/authStore";
import { useConfig } from "../store/configStore";
import { useStatus } from "../store/statusStore";
import { useTheme } from "../store/themeStore";
import { resolveUiLink } from "../utils/links";
import { EmergencyButton } from "./EmergencyButton";
import { IconExternal, IconJamming, IconLogout, IconMoon, IconSun } from "./icons";

function Clock() {
  const [now, setNow] = useState(() => new Date());
  useEffect(() => {
    const id = setInterval(() => setNow(new Date()), 1000);
    return () => clearInterval(id);
  }, []);
  return (
    <div className="clock" aria-label="Thời gian hiện tại">
      <div className="clock-time">{now.toLocaleTimeString("vi-VN", { hour12: false })}</div>
      <div className="clock-date">{now.toLocaleDateString("vi-VN")}</div>
    </div>
  );
}

function StatusChips() {
  const status = useStatus((s) => s.status);
  const stale = useStatus((s) => s.stale);
  const b = status?.board;
  const sd = status?.sdr;

  const gwCls = !b || stale ? "off" : b.connected ? "ok" : "bad";
  const gwTxt = !b ? "chờ dữ liệu" : stale ? "chưa rõ" : b.connected ? "đã kết nối" : "mất kết nối";
  const sdCls = !sd || stale || !b?.connected ? "off" : sd.online === true ? "ok" : sd.online === false ? "bad" : "off";
  const sdTxt = !sd || stale || !b?.connected ? "chưa rõ" : sd.online === true ? "phản hồi" : sd.online === false ? "không phản hồi" : "chưa rõ";
  // Man hinh hep: chi hien ten + cham mau (CSS an .chip-state); noi dung day du nam trong title.
  return (
    <div className="chips">
      <span className={`chip chip-${gwCls}`} title={`Mạch điều khiển: ${gwTxt}`}><i className="dot" /><span>Mạch điều khiển<span className="chip-state">: {gwTxt}</span></span></span>
      <span className={`chip chip-${sdCls}`} title={`Khối SDR: ${sdTxt}`}><i className="dot" /><span>Khối SDR<span className="chip-state">: {sdTxt}</span></span></span>
    </div>
  );
}

function NavLinks() {
  const config = useConfig((s) => s.config);
  const tracker = resolveUiLink(config?.tracker_ui_url, DEFAULT_TRACKER_UI_PORT);
  const iq = resolveUiLink(config?.iq_ui_url, DEFAULT_IQ_UI_PORT);
  return (
    <nav className="hdr-links" aria-label="Chuyển sang phân hệ khác">
      <a className="hdr-btn" href={tracker} target="_blank" rel="noopener noreferrer" title="Mở giao diện Theo dõi PTBKNL (tab mới)">
        Theo dõi <IconExternal />
      </a>
      <a className="hdr-btn" href={iq} target="_blank" rel="noopener noreferrer" title="Mở giao diện Phân tích IQ / phổ (tab mới)">
        Phân tích IQ <IconExternal />
      </a>
    </nav>
  );
}

function AccountMenu() {
  const user = useAuth((s) => s.user);
  const logout = useAuth((s) => s.logout);
  const [open, setOpen] = useState(false);
  const ref = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!open) return;
    const onDown = (e: MouseEvent) => { if (!ref.current?.contains(e.target as Node)) setOpen(false); };
    const onKey = (e: KeyboardEvent) => { if (e.key === "Escape") setOpen(false); };
    document.addEventListener("mousedown", onDown);
    document.addEventListener("keydown", onKey);
    return () => { document.removeEventListener("mousedown", onDown); document.removeEventListener("keydown", onKey); };
  }, [open]);

  if (!user) return null;
  const name = user.full_name || user.username;
  return (
    <div className="acct" ref={ref}>
      <button className="acct-btn" aria-haspopup="menu" aria-expanded={open} onClick={() => setOpen((o) => !o)}>
        <span className="acct-avatar" aria-hidden="true">{name.trim().charAt(0).toUpperCase() || "?"}</span>
        <span className="acct-name">{name}</span>
      </button>
      {open && (
        <div className="acct-menu" role="menu">
          <div className="acct-who">
            <strong>{name}</strong>
            <span className={`role-badge role-${user.role}`}>{ROLE_LABEL[user.role] ?? user.role}</span>
          </div>
          <button className="acct-item" role="menuitem" onClick={() => void logout()}><IconLogout /> Đăng xuất</button>
        </div>
      )}
    </div>
  );
}

export function Header() {
  const theme = useTheme((s) => s.theme);
  const toggle = useTheme((s) => s.toggle);
  const canControl = useAuth((s) => s.canControl);
  return (
    <header className="hdr">
      <Clock />
      <h1 className="hdr-title"><IconJamming width={22} height={22} />
        <span className="hdr-title-text">
          <small>Phân hệ gây nhiễu</small>
          <span>HỆ THỐNG CHẶN THU, GIÁM SÁT VÀ GÂY NHIỄU PTBKNL DẢI TẦN RỘNG</span>
        </span>
      </h1>
      <div className="hdr-right">
        <StatusChips />
        <NavLinks />
        <button className="hdr-btn hdr-icon" onClick={toggle} aria-label={theme === "dark" ? "Chuyển sang giao diện sáng" : "Chuyển sang giao diện tối"}
                title={theme === "dark" ? "Giao diện sáng" : "Giao diện tối"}>
          {theme === "dark" ? <IconSun /> : <IconMoon />}
        </button>
        {canControl && <EmergencyButton />}
        <AccountMenu />
      </div>
    </header>
  );
}
