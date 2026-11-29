import { create } from "zustand";
import { toast } from "./toastStore";
import { useStatus } from "./statusStore";

/* Chay 1 lenh dieu khien: khoa nut BAT/cau hinh trong luc chay, bao ket qua (toast + khung ket qua cuoi),
   doc lai trang thai. Lenh TAT (huong an toan) dung {force:true}: khong bi chan boi lenh khac dang treo
   (backend van tuan tu hoa qua asyncio.Lock). */
interface CommandState {
  busy: boolean;
  last: { ok: boolean; msg: string; at: number } | null;
}

export const useCommand = create<CommandState>(() => ({ busy: false, last: null }));

let pending = 0;

export async function runCommand<T>(
  label: string,
  fn: () => Promise<T>,
  opt: { force?: boolean } = {},
): Promise<{ ok: true; value: T } | { ok: false }> {
  if (pending > 0 && !opt.force) return { ok: false };
  pending++;
  useCommand.setState({ busy: true });
  try {
    const value = await fn();
    useCommand.setState({ last: { ok: true, msg: label, at: Date.now() } });
    toast(label, "success");
    return { ok: true, value };
  } catch (e) {
    const msg = `${label}: ${(e as Error).message}`;
    useCommand.setState({ last: { ok: false, msg, at: Date.now() } });
    toast(msg, "error");
    return { ok: false };
  } finally {
    pending--;
    useCommand.setState({ busy: pending > 0 });
    void useStatus.getState().poll();
  }
}
