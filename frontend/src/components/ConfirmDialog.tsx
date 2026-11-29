import { useEffect, useRef, useState } from "react";
import { useConfirm, type ConfirmOptions } from "../store/confirmStore";

/* Hop xac nhan tu viet. Lenh BAT: nut Xac nhan khoa delayMs (mac dinh 1,5 s), focus mac dinh o "Huy", Esc = Huy.
   Tat khan cap (tone "safe"): khong khoa, focus o nut Xac nhan. Click ra ngoai KHONG dong hop (chong bam nham). */
export function ConfirmDialog() {
  const opts = useConfirm((s) => s.opts);
  const seq = useConfirm((s) => s.seq);
  return opts ? <Dialog key={seq} opts={opts} /> : null;
}

function Dialog({ opts }: { opts: ConfirmOptions }) {
  const answer = useConfirm((s) => s.answer);
  const delay = opts.delayMs ?? 0;
  const [left, setLeft] = useState(delay);   // khoi tao = delay => khoa ngay tu lan render dau
  const okRef = useRef<HTMLButtonElement>(null);
  const cancelRef = useRef<HTMLButtonElement>(null);

  useEffect(() => {
    const prev = document.activeElement as HTMLElement | null;
    const end = Date.now() + delay;
    const id = delay > 0 ? setInterval(() => setLeft(Math.max(0, end - Date.now())), 100) : null;
    (opts.tone === "safe" ? okRef : cancelRef).current?.focus();
    return () => {
      if (id) clearInterval(id);
      prev?.focus?.();
    };
  }, [delay, opts.tone]);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") { e.preventDefault(); answer(false); return; }
      if (e.key !== "Tab") return;
      const els = [cancelRef.current, okRef.current].filter((x): x is HTMLButtonElement => !!x && !x.disabled);
      e.preventDefault();
      if (!els.length) return;
      const i = els.indexOf(document.activeElement as HTMLButtonElement);
      els[(i + (e.shiftKey ? -1 : 1) + els.length) % els.length].focus();
    };
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, [answer]);

  const tone = opts.tone ?? "danger";
  const locked = left > 0;
  return (
    <div className="overlay" role="presentation">
      <div className={`dialog dialog-${tone}`} role="alertdialog" aria-modal="true" aria-labelledby="dlg-title" aria-describedby="dlg-body">
        <h2 id="dlg-title">{opts.title}</h2>
        <div id="dlg-body">
          {opts.lines?.map((l, i) => <p key={i} className="dialog-line">{l}</p>)}
          {opts.warning && <p className="dialog-warn">{opts.warning}</p>}
        </div>
        <div className="dialog-actions">
          <button ref={cancelRef} className="btn" onClick={() => answer(false)}>Huỷ</button>
          <button ref={okRef} className={`btn ${tone === "danger" ? "btn-danger" : "btn-primary"}`} disabled={locked} onClick={() => answer(true)}>
            {locked ? `${opts.confirmLabel} (${(left / 1000).toFixed(1)} s)` : opts.confirmLabel}
          </button>
        </div>
      </div>
    </div>
  );
}
