import { create } from "zustand";
import { ApiError, api, setUnauthorizedHandler } from "../api/client";
import type { User } from "../api/types";

/* Phien dang nhap chung voi UAV-Tracker (cookie uav_session). Backend nay chi proxy /api/auth/*. */
export type AuthStatus = "checking" | "authed" | "anon" | "unavailable";

interface AuthState {
  status: AuthStatus;
  user: User | null;
  message: string | null;
  canControl: boolean;
  isAdmin: boolean;
  check: (silent?: boolean) => Promise<void>;
  login: (username: string, password: string) => Promise<string | null>;
  logout: () => Promise<void>;
}

const derive = (u: User | null) => ({ canControl: u?.role === "admin" || u?.role === "operator", isAdmin: u?.role === "admin" });

export const useAuth = create<AuthState>((set, get) => ({
  status: "checking",
  user: null,
  message: null,
  canControl: false,
  isAdmin: false,

  // silent=true: kiem tra nen dinh ky; loi tam thoi (503/mang) KHONG dua nguoi dung ra man hinh loi.
  check: async (silent = false) => {
    try {
      const u = await api<User>("GET", "/api/auth/me", undefined, { silent401: true });
      const prev = get().user;
      set({ status: "authed", user: prev && prev.username === u.username && prev.role === u.role ? prev : u, message: null, ...derive(u) });
    } catch (e) {
      const err = e as ApiError;
      if (err.status === 401) set({ status: "anon", user: null, message: null, ...derive(null) });
      else if (!silent || get().status !== "authed") set({ status: "unavailable", message: err.message });
    }
  },

  login: async (username, password) => {
    try {
      await api("POST", "/api/auth/login", { username, password }, { silent401: true });
    } catch (e) {
      const err = e as ApiError;
      return err.status === 401 ? "Sai tài khoản hoặc mật khẩu" : err.message;
    }
    await get().check();
    return get().status === "authed" ? null : get().message ?? "Không xác minh được phiên đăng nhập";
  },

  logout: async () => {
    try { await api("POST", "/api/auth/logout", undefined, { silent401: true }); } catch { /* van thoat phia giao dien */ }
    set({ status: "anon", user: null, message: null, ...derive(null) });
  },
}));

setUnauthorizedHandler(() => {
  if (useAuth.getState().status === "authed") useAuth.setState({ status: "anon", user: null, ...derive(null) });
});
