import { useCallback, useEffect, useId, useLayoutEffect, useRef, useState, type ReactNode } from "react";
import { createPortal } from "react-dom";

/* Goi y noi dung giai thich: hien khi re chuot / focus ban phim / cham (bam de ghim, Esc hoac bam ra ngoai de dong).
   Popover ve bang portal + position:fixed nen khong bi cat boi card, tu lat len tren khi sat day man hinh. */

const POP_W = 300;
const MARGIN = 8;

interface Pos { left: number; width: number; top?: number; bottom?: number }

export function Tip({ tip, children, className = "", label }: { tip: ReactNode; children: ReactNode; className?: string; label?: string }) {
  const id = useId();
  const ref = useRef<HTMLButtonElement>(null);
  const [hover, setHover] = useState(false);
  const [focus, setFocus] = useState(false);
  const [pinned, setPinned] = useState(false);
  const [pos, setPos] = useState<Pos | null>(null);
  const open = hover || focus || pinned;

  const place = useCallback(() => {
    const el = ref.current;
    if (!el) return;
    const r = el.getBoundingClientRect();
    const width = Math.min(POP_W, window.innerWidth - 2 * MARGIN);
    const left = Math.min(Math.max(r.left + r.width / 2 - width / 2, MARGIN), window.innerWidth - width - MARGIN);
    const below = window.innerHeight - r.bottom;
    if (below < 190 && r.top > below) setPos({ left, width, bottom: window.innerHeight - r.top + 6 });
    else setPos({ left, width, top: r.bottom + 6 });
  }, []);

  useLayoutEffect(() => { if (open) place(); }, [open, place]);

  useEffect(() => {
    if (!open) return;
    const close = () => { setHover(false); setFocus(false); setPinned(false); };
    const onKey = (e: KeyboardEvent) => { if (e.key === "Escape") close(); };
    const onDown = (e: PointerEvent) => { if (!ref.current?.contains(e.target as Node)) setPinned(false); };
    window.addEventListener("keydown", onKey);
    window.addEventListener("pointerdown", onDown);
    window.addEventListener("resize", place);
    window.addEventListener("scroll", place, true);
    return () => {
      window.removeEventListener("keydown", onKey);
      window.removeEventListener("pointerdown", onDown);
      window.removeEventListener("resize", place);
      window.removeEventListener("scroll", place, true);
    };
  }, [open, place]);

  return (
    <>
      <button
        ref={ref} type="button" className={`tip-btn ${className}`} aria-label={label} aria-describedby={open ? id : undefined}
        onMouseEnter={() => setHover(true)} onMouseLeave={() => setHover(false)}
        onFocus={() => setFocus(true)} onBlur={() => setFocus(false)}
        onClick={() => setPinned((p) => !p)}
      >
        {children}
      </button>
      {open && pos && createPortal(
        <div id={id} role="tooltip" className="tip-pop" style={{ left: pos.left, width: pos.width, top: pos.top, bottom: pos.bottom }}>{tip}</div>,
        document.body,
      )}
    </>
  );
}

/** Icon "?" nho. corner = dat o goc tren-phai cua khung cha (khung cha can position:relative). */
export function HelpTip({ tip, corner = false }: { tip: ReactNode; corner?: boolean }) {
  return <Tip tip={tip} className={`help-btn${corner ? " help-corner" : ""}`} label="Xem giải thích">?</Tip>;
}
