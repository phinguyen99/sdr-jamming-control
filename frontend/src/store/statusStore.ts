import { create } from "zustand";
import { get as apiGet, post } from "../api/client";
import type { Status } from "../api/types";
import { POLL_MS } from "../config/hardware";
import { isStale } from "../utils/txState";

interface StatusState {
  status: Status | null;
  fetchFailed: boolean;
  error: string | null;
  stale: boolean;
  poll: () => Promise<void>;
  refresh: () => Promise<void>;
  start: () => void;
  stop: () => void;
}

let timer: ReturnType<typeof setTimeout> | null = null;
let running = false;
let inflight = false;

export const useStatus = create<StatusState>((set, get) => ({
  status: null,
  fetchFailed: false,
  error: null,
  stale: true,

  poll: async () => {
    if (inflight) return;
    inflight = true;
    try {
      const s = await apiGet<Status>("/api/status");
      set({ status: s, fetchFailed: false, error: null, stale: isStale(s, false) });
    } catch (e) {
      set({ fetchFailed: true, error: (e as Error).message, stale: true });
    } finally {
      inflight = false;
    }
  },

  // Nut "Doc lai trang thai": gateway doc lai ping + GPIO + thong ke (chi lenh DOC).
  refresh: async () => {
    try {
      const s = await post<Status>("/api/gateway/refresh");
      set({ status: s, fetchFailed: false, error: null, stale: isStale(s, false) });
    } catch (e) {
      set({ fetchFailed: true, error: (e as Error).message, stale: true });
    }
  },

  start: () => {
    if (running) return;
    running = true;
    const loop = async () => {
      await get().poll();
      if (running) timer = setTimeout(loop, POLL_MS);
    };
    void loop();
  },

  stop: () => {
    running = false;
    if (timer) clearTimeout(timer);
    timer = null;
    set({ status: null, fetchFailed: false, error: null, stale: true });
  },
}));
