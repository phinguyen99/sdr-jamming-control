import { useMemo } from "react";
import { useStatus } from "../store/statusStore";
import { deriveTxState } from "../utils/txState";
import { IconShield, IconUnknown, IconWarn } from "./icons";

/* Dai trang thai phat xa tong the, dinh duoi header. Chi de HIEN THI (khong dieu khien gi). */
export function TxStateBar() {
  const status = useStatus((s) => s.status);
  const stale = useStatus((s) => s.stale);
  const tx = useMemo(() => deriveTxState(status, stale), [status, stale]);
  const Icon = tx.level === "safe" ? IconShield : tx.level === "unknown" ? IconUnknown : IconWarn;
  return (
    <div className={`txbar txbar-${tx.level}`} role="status" aria-live="polite">
      <Icon />
      <div className="txbar-text">
        <strong>{tx.title}</strong>
        <span>{tx.detail}</span>
      </div>
    </div>
  );
}
