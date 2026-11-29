import { create } from "zustand";

export type ToastKind = "info" | "success" | "error";
export interface Toast { id: number; kind: ToastKind; text: string }

interface ToastState {
  items: Toast[];
  push: (text: string, kind?: ToastKind, ms?: number) => void;
  dismiss: (id: number) => void;
}

let seq = 0;
const MAX = 4;

export const useToasts = create<ToastState>((set, get) => ({
  items: [],
  push: (text, kind = "info", ms) => {
    const id = ++seq;
    set((s) => ({ items: [...s.items, { id, kind, text }].slice(-MAX) }));
    setTimeout(() => get().dismiss(id), ms ?? (kind === "error" ? 7000 : 3000));
  },
  dismiss: (id) => set((s) => ({ items: s.items.filter((t) => t.id !== id) })),
}));

export const toast = (text: string, kind: ToastKind = "info", ms?: number) => useToasts.getState().push(text, kind, ms);
