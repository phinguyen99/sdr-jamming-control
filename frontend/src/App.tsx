import { useEffect, useState } from "react";
import { Banners } from "./components/Banners";
import { ConfigTab } from "./components/ConfigTab";
import { GatewayTab } from "./components/GatewayTab";
import { ConfirmDialog } from "./components/ConfirmDialog";
import { ControlTab } from "./components/ControlTab";
import { Header } from "./components/Header";
import { IconGear, IconLog, IconNetwork, IconSliders } from "./components/icons";
import { LoginPage } from "./components/LoginPage";
import { LogTab } from "./components/LogTab";
import { Toaster } from "./components/Toaster";
import { TxStateBar } from "./components/TxStateBar";
import { useAuth } from "./store/authStore";
import { useConfig } from "./store/configStore";
import { useStatus } from "./store/statusStore";

type Tab = "control" | "log" | "config" | "gateway";
const TABS: { id: Tab; label: string; admin?: boolean; Icon: typeof IconLog }[] = [
  { id: "control", label: "Điều khiển", Icon: IconSliders },
  { id: "log", label: "Nhật ký", Icon: IconLog },
  { id: "config", label: "Cấu hình", admin: true, Icon: IconGear },
  { id: "gateway", label: "Mạch điều khiển", Icon: IconNetwork },
];
const HASHES: Tab[] = ["log", "config", "gateway"];   // #hardware (cu) -> roi ve "control"

function tabFromHash(): Tab {
  const h = window.location.hash.replace("#", "");
  return (HASHES as string[]).includes(h) ? (h as Tab) : "control";
}

function Splash({ text, retry }: { text: string; retry?: () => void }) {
  return (
    <div className="login-wrap">
      <div className="login-box">
        <p>{text}</p>
        {retry && <button className="btn" onClick={retry}>Thử lại</button>}
      </div>
    </div>
  );
}

function MainApp() {
  const isAdmin = useAuth((s) => s.isAdmin);
  const [tab, setTab] = useState<Tab>(tabFromHash);

  useEffect(() => {
    const on = () => setTab(tabFromHash());
    window.addEventListener("hashchange", on);
    return () => window.removeEventListener("hashchange", on);
  }, []);

  const active: Tab = tab === "config" && !isAdmin ? "control" : tab;
  const go = (t: Tab) => { window.location.hash = t === "control" ? "" : t; setTab(t); };

  return (
    <div className="app">
      <div className="sticky-top">
        <Header />
        <TxStateBar />
      </div>
      <Banners />
      <div className="shell">
        <nav className="side" aria-label="Các mục">
          {TABS.filter((t) => !t.admin || isAdmin).map(({ id, label, Icon }) => (
            <button key={id} className={`side-btn${active === id ? " side-active" : ""}`} aria-current={active === id ? "page" : undefined} onClick={() => go(id)}>
              <Icon /> <span>{label}</span>
            </button>
          ))}
        </nav>
        <main className="content">
          {active === "control" && <ControlTab />}
          {active === "log" && <LogTab />}
          {active === "config" && isAdmin && <ConfigTab />}
          {active === "gateway" && <GatewayTab />}
        </main>
      </div>
    </div>
  );
}

export default function App() {
  const status = useAuth((s) => s.status);
  const message = useAuth((s) => s.message);
  const check = useAuth((s) => s.check);

  // Kiem tra phien luc mo trang, roi dinh ky 30 s + khi quay lai tab (phien chung voi UAV-Tracker co the het han/doi nguoi).
  useEffect(() => {
    void check();
    const silent = () => void check(true);
    const onVis = () => { if (document.visibilityState === "visible") silent(); };
    const id = setInterval(silent, 30_000);
    window.addEventListener("focus", silent);
    document.addEventListener("visibilitychange", onVis);
    return () => { clearInterval(id); window.removeEventListener("focus", silent); document.removeEventListener("visibilitychange", onVis); };
  }, [check]);

  // Dich vu/tracker chua san sang -> tu thu lai sau 5 s.
  useEffect(() => {
    if (status !== "unavailable") return;
    const id = setInterval(() => void check(), 5000);
    return () => clearInterval(id);
  }, [status, check]);

  // Chi lay trang thai khi da dang nhap.
  useEffect(() => {
    if (status === "authed") { useStatus.getState().start(); void useConfig.getState().load(); }
    else useStatus.getState().stop();
  }, [status]);

  return (
    <>
      {status === "checking" && <Splash text="Đang kiểm tra phiên đăng nhập…" />}
      {status === "unavailable" && <Splash text={`Chưa xác minh được phiên đăng nhập: ${message ?? ""}`} retry={() => void check()} />}
      {status === "anon" && <LoginPage />}
      {status === "authed" && <MainApp />}
      <Toaster />
      <ConfirmDialog />
    </>
  );
}
