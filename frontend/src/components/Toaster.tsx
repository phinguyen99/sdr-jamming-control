import { useToasts } from "../store/toastStore";

export function Toaster() {
  const items = useToasts((s) => s.items);
  const dismiss = useToasts((s) => s.dismiss);
  return (
    <div className="toaster" role="region" aria-label="Thông báo" aria-live="polite">
      {items.map((t) => (
        <div key={t.id} className={`toast toast-${t.kind}`} role={t.kind === "error" ? "alert" : "status"} onClick={() => dismiss(t.id)}>
          <span className="toast-ico">{t.kind === "success" ? "✓" : t.kind === "error" ? "✗" : "i"}</span>
          <span>{t.text}</span>
        </div>
      ))}
    </div>
  );
}
