import { useState, type FormEvent } from "react";
import { useAuth } from "../store/authStore";
import { IconJamming } from "./icons";

export function LoginPage() {
  const login = useAuth((s) => s.login);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);

  const submit = async (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    const f = new FormData(e.currentTarget);
    setBusy(true);
    setErr(null);
    const msg = await login(String(f.get("username") ?? ""), String(f.get("password") ?? ""));
    setBusy(false);
    if (msg) setErr(msg);
  };

  return (
    <div className="login-wrap">
      <form className="login-box" onSubmit={submit} autoComplete="on">
        <div className="login-brand"><IconJamming width={30} height={30} /><h1>Điều khiển gây nhiễu PTBKNL</h1></div>
        <p className="muted">Dùng tài khoản UAV-Tracker (đăng nhập chung cho các phân hệ).</p>
        <label>Tài khoản<input name="username" autoComplete="username" required autoFocus /></label>
        <label>Mật khẩu<input name="password" type="password" autoComplete="current-password" required /></label>
        <div className="form-err" role="alert">{err}</div>
        <button className="btn btn-primary" type="submit" disabled={busy}>{busy ? "Đang đăng nhập…" : "Đăng nhập"}</button>
      </form>
    </div>
  );
}
