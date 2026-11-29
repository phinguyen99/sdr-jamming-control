import { create } from "zustand";

/* Hop xac nhan tu viet (thay window.confirm). Goi: if (!(await askConfirm({...}))) return; */
export interface ConfirmOptions {
  title: string;
  lines?: string[];            // moi dong 1 y: tac dong cu the
  warning?: string;            // dong canh bao dam (vd "cap nguon phan cung that")
  confirmLabel: string;
  delayMs?: number;            // khoa nut Xac nhan trong khoang nay (0 = khong khoa)
  tone?: "danger" | "safe";    // danger = bat phat xa; safe = tat khan cap (huong an toan)
}

interface ConfirmState {
  opts: ConfirmOptions | null;
  seq: number;                 // moi lan mo +1: component con dung lam key de khoi tao lai bo dem
  resolve: ((ok: boolean) => void) | null;
  ask: (o: ConfirmOptions) => Promise<boolean>;
  answer: (ok: boolean) => void;
}

export const useConfirm = create<ConfirmState>((set, get) => ({
  opts: null,
  seq: 0,
  resolve: null,
  ask: (o) =>
    new Promise<boolean>((resolve) => {
      get().resolve?.(false); // dang co hop khac mo -> huy no
      set({ opts: o, resolve, seq: get().seq + 1 });
    }),
  answer: (ok) => {
    const r = get().resolve;
    set({ opts: null, resolve: null });
    r?.(ok);
  },
}));

export const askConfirm = (o: ConfirmOptions) => useConfirm.getState().ask(o);
