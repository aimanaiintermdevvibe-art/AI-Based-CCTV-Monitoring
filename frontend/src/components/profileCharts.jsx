/* Charts used in the employee profile: donut, ranked bars, trend area, team columns. */
import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  LabelList,
  Pie,
  PieChart,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { INK } from "./ui.jsx";

function Tip({ title, rows }) {
  return (
    <div className="rounded-lg border border-line bg-white px-3 py-2 text-[12px] shadow-lg min-w-[140px]">
      {title && <div className="text-muted mb-1 num">{title}</div>}
      {rows.map(([color, label, value]) => (
        <div key={label} className="flex items-center gap-2">
          {color && <span className="legend-dot" style={{ background: color }} />}
          <span className="text-ink-2">{label}</span>
          <span className="ml-auto pl-3 font-semibold num text-ink">{value}</span>
        </div>
      ))}
    </div>
  );
}

const axis = { stroke: INK.axis, tick: { fill: INK.muted, fontSize: 11 }, tickLine: false };

/* ------------------------------------------------------------------ donut */
export function DonutChart({ parts, center, centerSub, format = (v) => v, size = 168 }) {
  const shown = parts.filter((p) => p.value > 0);
  const total = shown.reduce((a, p) => a + p.value, 0);
  return (
    <div className="flex items-center gap-5">
      <div className="relative shrink-0" style={{ width: size, height: size }}>
        <ResponsiveContainer width="100%" height="100%">
          <PieChart>
            <Pie
              data={shown}
              dataKey="value"
              nameKey="label"
              innerRadius="70%"
              outerRadius="100%"
              startAngle={90}
              endAngle={-270}
              paddingAngle={shown.length > 1 ? 2 : 0}
              cornerRadius={4}
              stroke="none"
              isAnimationActive={false}
            >
              {shown.map((p) => (
                <Cell key={p.key} fill={p.color} />
              ))}
            </Pie>
            <Tooltip
              content={({ active, payload }) =>
                active && payload?.length ? (
                  <Tip rows={[[payload[0].payload.color, payload[0].payload.label, `${Math.round((100 * payload[0].value) / total)}% · ${format(payload[0].value)}`]]} />
                ) : null
              }
            />
          </PieChart>
        </ResponsiveContainer>
        <div className="pointer-events-none absolute inset-0 flex flex-col items-center justify-center">
          <span className="text-[20px] font-semibold text-ink leading-none num">{center}</span>
          {centerSub && <span className="text-[11px] text-muted mt-1">{centerSub}</span>}
        </div>
      </div>
      <ul className="flex-1 min-w-0 space-y-2.5">
        {parts.map((p) => (
          <li key={p.key} className="flex items-center gap-2 text-[12.5px]">
            <span className="w-2.5 h-2.5 rounded-[3px] shrink-0" style={{ background: p.color }} />
            <span className="text-ink-2">{p.label}</span>
            <span className="ml-auto font-semibold text-ink num">{format(p.value)}</span>
            <span className="w-10 text-right text-muted num">{total > 0 ? `${Math.round((100 * p.value) / total)}%` : "—"}</span>
          </li>
        ))}
      </ul>
    </div>
  );
}

/* ---------------------------------------------- ranked horizontal bars */
export function RankedBars({ rows, format = (v) => v }) {
  const data = [...rows].sort((a, b) => b.value - a.value);
  return (
    <div style={{ height: data.length * 38 + 4 }}>
      <ResponsiveContainer width="100%" height="100%">
        <BarChart data={data} layout="vertical" margin={{ top: 0, right: 52, left: 0, bottom: 0 }} barCategoryGap={9}>
          <XAxis type="number" hide domain={[0, (max) => Math.max(1, max)]} />
          <YAxis type="category" dataKey="label" width={72} axisLine={false} tickLine={false} tick={{ fill: INK.secondary, fontSize: 12 }} />
          <Tooltip
            cursor={{ fill: "#f1f4f8" }}
            content={({ active, payload }) =>
              active && payload?.length ? <Tip rows={[[payload[0].payload.color, payload[0].payload.label, format(payload[0].value)]]} /> : null
            }
          />
          <Bar dataKey="value" radius={[0, 4, 4, 0]} isAnimationActive={false}>
            {data.map((r) => (
              <Cell key={r.key} fill={r.color} />
            ))}
            <LabelList dataKey="value" position="right" formatter={format} style={{ fill: INK.primary, fontSize: 12, fontWeight: 600 }} />
          </Bar>
        </BarChart>
      </ResponsiveContainer>
    </div>
  );
}

/* ------------------------------------------------------ trend (area) */
export function TrendArea({ data, xFmt, color, reference, height = 170, valueLabel = "Utilisation" }) {
  const id = `grad-${color.replace("#", "")}`;
  return (
    <div style={{ height }}>
      <ResponsiveContainer width="100%" height="100%">
        <AreaChart data={data} margin={{ top: 10, right: 12, left: 0, bottom: 0 }}>
          <defs>
            <linearGradient id={id} x1="0" y1="0" x2="0" y2="1">
              <stop offset="0%" stopColor={color} stopOpacity={0.28} />
              <stop offset="100%" stopColor={color} stopOpacity={0.02} />
            </linearGradient>
          </defs>
          <CartesianGrid stroke={INK.grid} vertical={false} />
          <XAxis dataKey="t" type="number" domain={["dataMin", "dataMax"]} tickFormatter={xFmt} minTickGap={56} {...axis} />
          <YAxis domain={[0, 100]} ticks={[0, 50, 100]} tickFormatter={(v) => `${v}%`} axisLine={false} width={40} {...axis} />
          <Tooltip
            cursor={{ stroke: INK.axis, strokeWidth: 1 }}
            content={({ active, payload, label }) =>
              active && payload?.length && payload[0].value != null ? (
                <Tip title={xFmt(label)} rows={[[color, valueLabel, `${payload[0].value}%`]]} />
              ) : null
            }
          />
          {reference != null && (
            <ReferenceLine y={reference} stroke={INK.secondary} strokeDasharray="4 4" ifOverflow="extendDomain" />
          )}
          <Area
            type="monotone"
            dataKey="util"
            stroke={color}
            strokeWidth={2}
            fill={`url(#${id})`}
            connectNulls
            isAnimationActive={false}
            activeDot={{ r: 4, stroke: "#fff", strokeWidth: 2 }}
          />
        </AreaChart>
      </ResponsiveContainer>
    </div>
  );
}

/* -------------------------------------- team comparison (emphasis columns) */
export function TeamColumns({ rows, highlight, color, muted = "#c9d2dd", average, onSelect, height = 190 }) {
  return (
    <div style={{ height }}>
      <ResponsiveContainer width="100%" height="100%">
        <BarChart data={rows} margin={{ top: 20, right: 12, left: 0, bottom: 0 }} barCategoryGap="28%">
          <CartesianGrid stroke={INK.grid} vertical={false} />
          <XAxis dataKey="label" interval={0} {...axis} tick={{ fill: INK.secondary, fontSize: 11.5 }} />
          <YAxis domain={[0, 100]} ticks={[0, 50, 100]} tickFormatter={(v) => `${v}%`} axisLine={false} width={40} {...axis} />
          <Tooltip
            cursor={{ fill: "#f1f4f8" }}
            content={({ active, payload }) =>
              active && payload?.length ? (
                <Tip title={payload[0].payload.name} rows={[[payload[0].payload.id === highlight ? color : muted, "Utilisation", `${payload[0].value}%`]]} />
              ) : null
            }
          />
          {average != null && (
            <ReferenceLine y={average} stroke={INK.secondary} strokeDasharray="4 4" />
          )}
          <Bar
            dataKey="value"
            radius={[4, 4, 0, 0]}
            maxBarSize={44}
            isAnimationActive={false}
            onClick={onSelect ? (d) => onSelect(d.id) : undefined}
            cursor={onSelect ? "pointer" : undefined}
          >
            {rows.map((r) => (
              <Cell key={r.id} fill={r.id === highlight ? color : muted} />
            ))}
            <LabelList dataKey="value" position="top" formatter={(v) => `${Math.round(v)}%`} style={{ fill: INK.primary, fontSize: 11.5, fontWeight: 600 }} />
          </Bar>
        </BarChart>
      </ResponsiveContainer>
    </div>
  );
}

/* ----------------------------------------------------------- helpers */
/** Running utilisation (working share of tracked time) sampled over the session. */
export function utilisationTrend(segments, end, n = 60) {
  if (!segments?.length) return [];
  const start = segments[0][0];
  const span = Math.max(1, end - start);
  const out = [{ t: start, util: null }];
  for (let i = 1; i <= n; i++) {
    const ts = start + (span * i) / n;
    let working = 0;
    let total = 0;
    for (const [a, b, s] of segments) {
      if (a >= ts) break;
      const d = Math.min(b, ts) - a;
      if (d <= 0) continue;
      total += d;
      if (s === "working") working += d;
    }
    out.push({ t: Math.round(ts * 10) / 10, util: total > 0.5 ? Math.round((1000 * working) / total) / 10 : null });
  }
  return out;
}

/** Legend key for a dashed reference line (e.g. team average). */
export function RefKey({ label }) {
  return (
    <span className="inline-flex items-center gap-1.5 text-[12px] text-ink-2 whitespace-nowrap">
      <svg width="18" height="6" aria-hidden="true">
        <line x1="0" y1="3" x2="18" y2="3" stroke={INK.secondary} strokeWidth="1.5" strokeDasharray="4 3" />
      </svg>
      {label}
    </span>
  );
}
