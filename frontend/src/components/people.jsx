import { ACT_COLORS, DESK_COLORS } from "./ui.jsx";

/* Employee status - same hues as the charts (working = present blue, idle red, walking amber). */
export const STATUS_META = {
  working: { label: "Working", dot: ACT_COLORS.sitting, bg: "#e8f1fc", fg: "#1c5cab" },
  idle: { label: "Idle", dot: ACT_COLORS.idle, bg: "#fdeceb", fg: "#b3261e" },
  walking: { label: "Walking", dot: ACT_COLORS.walking, bg: "#fff4d6", fg: "#7a5600" },
  away: { label: "Away", dot: "#8794a7", bg: "#eef1f5", fg: "#4a5a70" },
  not_seen: { label: "Not seen", dot: "#b8c2cf", bg: "#f6f8fb", fg: "#8794a7" },
};

export const EMP_STATE_COLORS = { working: DESK_COLORS.present, idle: DESK_COLORS.idle, away: DESK_COLORS.away };

export function Avatar({ name, initials, size = 36 }) {
  const text = initials || (name || "?").split(" ").map((p) => p[0]).slice(0, 2).join("").toUpperCase();
  return (
    <span
      className="inline-flex items-center justify-center rounded-full bg-navy-50 text-navy-700 font-semibold ring-1 ring-[#d5e1f2] shrink-0"
      style={{ width: size, height: size, fontSize: Math.round(size * 0.38) }}
      aria-hidden="true"
    >
      {text}
    </span>
  );
}

export function StatusPill({ status }) {
  const m = STATUS_META[status] || STATUS_META.not_seen;
  return (
    <span className="inline-flex items-center gap-1.5 px-2 py-0.5 rounded-full text-[11.5px] font-semibold whitespace-nowrap" style={{ background: m.bg, color: m.fg }}>
      <span className="inline-block w-1.5 h-1.5 rounded-full" style={{ background: m.dot }} />
      {m.label}
    </span>
  );
}
