import { create } from "zustand";
import { get as apiGet } from "../api/client";
import type { AppConfig } from "../api/types";

/* Cau hinh dich vu (moi vai tro doc duoc). Header dung 2 khoa *_ui_url de ve link dieu huong. */
export const useConfig = create<{ config: AppConfig | null; load: () => Promise<void>; set: (c: AppConfig) => void }>((set) => ({
  config: null,
  load: async () => {
    try { set({ config: await apiGet<AppConfig>("/api/config") }); } catch { /* header tu suy link mac dinh */ }
  },
  set: (config) => set({ config }),
}));
