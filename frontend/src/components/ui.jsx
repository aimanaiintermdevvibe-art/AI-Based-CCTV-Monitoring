import { useEffect } from "react";
import { IconX } from "./Icons.jsx";

/* Chart palette - validated (colour-blind safe, scripts/validate_palette.js). Same colours as the video overlays. */
export const ACT_COLORS = { sitting: "#2a78d6", standing: "#1baf7a", walking: "#eda100", idle: "#e34948" };
export const ACT_LABELS = { sitting: "Sitting", standing: "Standing", walking: "Walking", idle: "Idle" };
export const ACTS = ["sitting", "standing", "walking", "idle"];
export const DESK_COLORS = { present: "#2a78d6", idle: "#e34948", away: "#e6ebf1" };
export const VEH_COLORS = { Car: "#2a78d6", Motorcycle: "#eb6834", Bus: "#1baf7a", Truck: "#eda100" };
export const FLOW_COLORS = { entries: "#2a78d6", exits: "#eb6834" };
export const STATUS = { good: "#0ca30c", warning: "#fab219", critical: "#d03b3b" };
export const INK = { primary: "#0f1b2d", secondary: "#4a5a70", muted: "#8794a7", grid: "#e8ecf1", axis: "#cad2dc" };

export function fmtDuration(sec) {
  if (sec === null || sec === undefined || Number.isNaN(sec)) return "—";
  const s = Math.max(0, Math.round(sec));
  const h = Math.floor(s / 3600);
  const m = Math.floor((s % 3600) / 60);
  const r = s % 60;
  if (h) return `${h}h ${String(m).padStart(2, "0")}m`;
  if (m) return `${m}m ${String(r).padStart(2, "0")}s`;
  return `${r}s`;
}

export function Card({ title, sub, right, children, className = "", bodyClass = "" }) {
  return (
    <section className={`card flex flex-col min-w-0 ${className}`}>
      {(title || right) && (
        <header className="flex items-center justify-between gap-3 px-4 pt-3.5 pb-2">
          <div className="min-w-0">
            <h2 className="card-title truncate">{title}</h2>
            {sub && <div className="card-sub truncate">{sub}</div>}
          </div>
          {right && <div className="flex items-center gap-2 shrink-0">{right}</div>}
        </header>
      )}
      <div className={`px-4 pb-4 min-h-0 flex-1 ${bodyClass}`}>{children}</div>
    </section>
  );
}

export function Empty({ children = "No data yet" }) {
  return <div className="h-full min-h-[80px] flex items-center justify-center text-[13px] text-muted">{children}</div>;
}

export function Legend({ items }) {
  return (
    <div className="flex flex-wrap items-center gap-x-4 gap-y-1 text-[12px] text-ink-2">
      {items.map(([label, color]) => (
        <span key={label} className="inline-flex items-center gap-1.5">
          <span className="legend-dot" style={{ background: color, border: color === DESK_COLORS.away ? "1px solid #cfd7e2" : 0 }} />
          {label}
        </span>
      ))}
    </div>
  );
}

export function Modal({ title, onClose, children, footer, width = "max-w-2xl" }) {
  useEffect(() => {
    const onKey = (e) => e.key === "Escape" && onClose();
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose]);
  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-navy-950/40 backdrop-blur-[2px] p-4" onMouseDown={onClose}>
      <div className={`card w-full ${width} max-h-[92vh] flex flex-col shadow-2xl fade-in`} onMouseDown={(e) => e.stopPropagation()}>
        <div className="flex items-center justify-between px-5 py-3.5 border-b border-line">
          <h3 className="text-[15px] font-semibold text-ink">{title}</h3>
          <button className="btn btn-sm btn-ghost" onClick={onClose} aria-label="Close">
            <IconX size={15} />
          </button>
        </div>
        <div className="overflow-auto px-5 py-4 flex-1 min-h-0">{children}</div>
        {footer && <div className="px-5 py-3 border-t border-line flex justify-end gap-2 bg-[#fafbfd] rounded-b-xl">{footer}</div>}
      </div>
    </div>
  );
}

export function Toasts({ toasts, onDismiss }) {
  const bar = { error: "#d03b3b", success: "#0ca30c", info: "#2a64ad" };
  return (
    <div className="fixed bottom-4 right-4 z-[60] flex flex-col gap-2 w-[360px]">
      {toasts.map((t) => (
        <div key={t.id} className="fade-in card px-4 py-3 text-[13px] flex gap-3 items-start shadow-lg" style={{ borderLeft: `4px solid ${bar[t.kind] || bar.info}` }}>
          <div className="flex-1 text-ink">{t.text}</div>
          <button className="text-muted hover:text-ink" onClick={() => onDismiss(t.id)} aria-label="Dismiss">
            <IconX size={14} />
          </button>
        </div>
      ))}
    </div>
  );
}
