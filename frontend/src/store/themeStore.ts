import { create } from "zustand";

export type Theme = "light" | "dark";
const KEY = "jam_theme";

function current(): Theme {
  return document.documentElement.getAttribute("data-theme") === "dark" ? "dark" : "light"; // index.html da ap san
}

export const useTheme = create<{ theme: Theme; toggle: () => void }>((set, get) => ({
  theme: current(),
  toggle: () => {
    const t: Theme = get().theme === "dark" ? "light" : "dark";
    document.documentElement.setAttribute("data-theme", t);
    try { localStorage.setItem(KEY, t); } catch { /* bo qua */ }
    set({ theme: t });
  },
}));
