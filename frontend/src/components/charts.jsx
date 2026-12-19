import { useRef, useState } from "react";
import { Area, AreaChart, CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { INK } from "./ui.jsx";

/* ------------------------------------------------------------ hover tooltip */
function useTip() {
  const ref = useRef(null);
  const [tip, setTip] = useState(null);
  const show = (e, content) => {
    const r = ref.current?.getBoundingClientRect();
    if (!r) return;
    setTip({ x: e.clientX - r.left, y: e.clientY - r.top, content });
  };
  const hide = () => setTip(null);
  const node = tip && (
    <div
      className="pointer-events-none absolute z-20 rounded-lg border border-line bg-white px-3 py-2 text-[12px] text-ink shadow-lg whitespace-nowrap"
      style={{ left: tip.x + 12, top: tip.y + 12 }}
    >
      {tip.content}
    </div>
  );
  return { ref, show, hide, node };
}

function TipRow({ color, label, value }) {
  return (
    <div className="flex items-center gap-2">
      <span className="legend-dot" style={{ background: color }} />
      <span className="text-ink-2">{label}</span>
      <span className="ml-auto pl-3 font-semibold num">{value}</span>
    </div>
  );
}

/* ---------------------------------------------------------------- sparkline */
export function Sparkline({ data, color = "#2a78d6", width = 84, height = 28 }) {
  if (!data || data.length < 2) return <div style={{ width, height }} />;
  const max = Math.max(1, ...data);
  const min = Math.min(0, ...data);
  const step = width / (data.length - 1);
  const y = (v) => height - 3 - ((v - min) / (max - min || 1)) * (height - 6);
  const pts = data.map((v, i) => `${(i * step).toFixed(1)},${y(v).toFixed(1)}`).join(" ");
  const last = data[data.length - 1];
  return (
    <svg width={width} height={height} aria-hidden="true">
      <polyline points={pts} fill="none" stroke="#c9d2dd" strokeWidth="2" strokeLinejoin="round" strokeLinecap="round" />
      <circle cx={width - 1 - 3} cy={y(last)} r="3.5" fill={color} stroke="#fff" strokeWidth="2" />
    </svg>
  );
}

/* ------------------------------------------------------------------- meter */
export function Meter({ pct, color = "#2a64ad", track = "#e6ebf1" }) {
  const p = Math.max(0, Math.min(100, pct || 0));
  return (
    <div className="h-1.5 rounded-full overflow-hidden" style={{ background: track }}>
      <div className="h-full rounded-full transition-[width] duration-500" style={{ width: `${p}%`, background: color }} />
    </div>
  );
}

/* ---------------------------------------------------------------- stat tile */
export function StatTile({ label, value, unit, sub, spark, sparkColor, meter, icon }) {
  return (
    <div className="card px-4 py-3 flex flex-col justify-between min-w-0">
      <div className="flex items-center gap-2 text-[12px] text-ink-2">
        {icon && <span className="text-muted">{icon}</span>}
        <span className="truncate">{label}</span>
      </div>
      <div className="flex items-end justify-between gap-2 mt-1">
        <div className="min-w-0">
          <span className="text-[26px] leading-none font-semibold text-ink">{value}</span>
          {unit && <span className="ml-1 text-[13px] text-muted">{unit}</span>}
        </div>
        {spark && <Sparkline data={spark} color={sparkColor} />}
      </div>
      {meter != null && (
        <div className="mt-2.5">
          <Meter pct={meter.pct} color={meter.color} />
        </div>
      )}
      {sub && <div className="mt-1.5 text-[11.5px] text-muted truncate">{sub}</div>}
    </div>
  );
}

/* ---------------------------------------------- tall segmented bar (shares) */
export function SegmentedBar({ parts, format = (v) => v }) {
  const tip = useTip();
  const total = parts.reduce((a, p) => a + (p.value || 0), 0);
  if (total <= 0) return null;
  return (
    <div ref={tip.ref} className="relative">
      <div className="flex gap-[2px] h-7" role="img" aria-label={parts.map((p) => `${p.label} ${Math.round((100 * p.value) / total)}%`).join(", ")}>
        {parts
          .filter((p) => p.value > 0)
          .map((p) => {
            const share = (100 * p.value) / total;
            const dark = p.darkText;
            return (
              <div
                key={p.key}
                className="h-full rounded-[4px] flex items-center px-2 text-[12px] font-semibold overflow-visible"
                style={{ width: `${share}%`, background: p.color, color: dark ? "#0b0b0b" : "#fff", minWidth: 3 }}
                onMouseMove={(e) => tip.show(e, <TipRow color={p.color} label={p.label} value={`${Math.round(share)}% · ${format(p.value)}`} />)}
                onMouseLeave={tip.hide}
              >
                {share >= 11 ? `${Math.round(share)}%` : ""}
              </div>
            );
          })}
      </div>
      {tip.node}
    </div>
  );
}

/* -------------------------------------------- one stacked bar per row (HTML) */
export function StackedRows({ rows, format = (v) => v, max, empty, onRowClick }) {
  const tip = useTip();
  if (!rows.length) return empty || null;
  const top = max || Math.max(1, ...rows.map((r) => r.parts.reduce((a, p) => a + (p.value || 0), 0)));
  return (
    <div ref={tip.ref} className="relative space-y-2.5">
      {rows.map((r) => {
        const sum = r.parts.reduce((a, p) => a + (p.value || 0), 0);
        return (
          <div
            key={r.key}
            className={`flex items-center gap-3 ${onRowClick ? "cursor-pointer rounded-md -mx-1.5 px-1.5 py-0.5 hover:bg-[#f4f7fb]" : ""}`}
            onClick={onRowClick ? () => onRowClick(r.key) : undefined}
          >
            <div className="w-24 shrink-0 min-w-0">
              <div className="text-[12.5px] font-medium text-ink truncate">{r.label}</div>
              {r.sub && <div className="text-[11px] text-muted truncate">{r.sub}</div>}
            </div>
            <div className="flex-1 h-3.5 flex gap-[2px] rounded-[4px] overflow-hidden" style={{ background: r.track || "transparent" }}>
              {r.parts
                .filter((p) => p.value > 0)
                .map((p) => (
                  <div
                    key={p.key}
                    className="h-full first:rounded-l-[4px] last:rounded-r-[4px]"
                    style={{ width: `${(100 * p.value) / top}%`, background: p.color }}
                    onMouseMove={(e) => tip.show(e, <><div className="font-semibold mb-1">{r.label}</div><TipRow color={p.color} label={p.label} value={format(p.value)} /></>)}
                    onMouseLeave={tip.hide}
                  />
                ))}
            </div>
            <div className="w-14 shrink-0 text-right text-[12.5px] font-semibold text-ink num">{r.right ?? format(sum)}</div>
          </div>
        );
      })}
      {tip.node}
    </div>
  );
}

/* ----------------------------------------------------- recharts over time */
function TimeTooltip({ active, payload, label, xFmt, series }) {
  if (!active || !payload || !payload.length) return null;
  return (
    <div className="rounded-lg border border-line bg-white px-3 py-2 text-[12px] shadow-lg min-w-[150px]">
      <div className="text-muted mb-1 num">{xFmt(label)}</div>
      {series.map((s) => {
        const p = payload.find((x) => x.dataKey === s.key);
        return p ? <TipRow key={s.key} color={s.color} label={s.label} value={p.value} /> : null;
      })}
    </div>
  );
}

const axisProps = { stroke: INK.axis, tick: { fill: INK.muted, fontSize: 11 }, tickLine: false };

export function TimeAreaChart({ data, series, xFmt, stacked = true, height = 200 }) {
  return (
    <div style={{ height }}>
      <ResponsiveContainer width="100%" height="100%">
        <AreaChart data={data} margin={{ top: 8, right: 8, left: -18, bottom: 0 }}>
          <CartesianGrid stroke={INK.grid} vertical={false} />
          <XAxis dataKey="t" tickFormatter={xFmt} minTickGap={48} {...axisProps} />
          <YAxis allowDecimals={false} axisLine={false} width={40} {...axisProps} />
          <Tooltip content={<TimeTooltip xFmt={xFmt} series={series} />} cursor={{ stroke: INK.axis, strokeWidth: 1 }} />
          {series.map((s) => (
            <Area
              key={s.key}
              type="monotone"
              dataKey={s.key}
              name={s.label}
              stackId={stacked ? "1" : undefined}
              /* stacked layers are separated by a thin surface gap instead of coloured edges */
              stroke={stacked ? "#ffffff" : s.color}
              strokeWidth={stacked ? 1.5 : 2}
              fill={s.color}
              fillOpacity={stacked ? 0.5 : 0.1}
              isAnimationActive={false}
              activeDot={{ r: 4, stroke: "#fff", strokeWidth: 2 }}
            />
          ))}
        </AreaChart>
      </ResponsiveContainer>
    </div>
  );
}

export function TimeLineChart({ data, series, xFmt, height = 200 }) {
  return (
    <div style={{ height }}>
      <ResponsiveContainer width="100%" height="100%">
        <LineChart data={data} margin={{ top: 8, right: 8, left: -18, bottom: 0 }}>
          <CartesianGrid stroke={INK.grid} vertical={false} />
          <XAxis dataKey="t" tickFormatter={xFmt} minTickGap={48} {...axisProps} />
          <YAxis allowDecimals={false} axisLine={false} width={40} {...axisProps} />
          <Tooltip content={<TimeTooltip xFmt={xFmt} series={series} />} cursor={{ stroke: INK.axis, strokeWidth: 1 }} />
          {series.map((s) => (
            <Line
              key={s.key}
              type="stepAfter"
              dataKey={s.key}
              name={s.label}
              stroke={s.color}
              strokeWidth={2}
              dot={false}
              isAnimationActive={false}
              activeDot={{ r: 4, stroke: "#fff", strokeWidth: 2 }}
            />
          ))}
        </LineChart>
      </ResponsiveContainer>
    </div>
  );
}

/* ------------------------------------------------------------- ring gauge */
export function RingGauge({ pct, color = "#2a78d6", size = 84, stroke = 8, label }) {
  const p = Math.max(0, Math.min(100, pct || 0));
  const r = (size - stroke) / 2;
  const c = 2 * Math.PI * r;
  return (
    <div className="relative shrink-0" style={{ width: size, height: size }} role="img" aria-label={`${label} ${Math.round(p)}%`}>
      <svg width={size} height={size} style={{ transform: "rotate(-90deg)" }}>
        <circle cx={size / 2} cy={size / 2} r={r} fill="none" stroke="#e6ebf1" strokeWidth={stroke} />
        {p > 0 && (
          <circle
            cx={size / 2}
            cy={size / 2}
            r={r}
            fill="none"
            stroke={color}
            strokeWidth={stroke}
            strokeLinecap="round"
            strokeDasharray={`${(c * p) / 100} ${c}`}
            style={{ transition: "stroke-dasharray .5s" }}
          />
        )}
      </svg>
      <div className="absolute inset-0 flex flex-col items-center justify-center">
        <span className="text-[18px] font-semibold text-ink leading-none num">{Math.round(p)}%</span>
        {label && <span className="text-[10px] text-muted mt-1">{label}</span>}
      </div>
    </div>
  );
}

/* ------------------------------- 100% stacked columns over time (bins) */
const NICE_STEPS = [2, 5, 10, 15, 30, 60, 120, 300, 600, 900, 1800, 3600, 7200];

/** Split [start, end, state] segments into equal time bins: [{a, b, v: {state: seconds}}]. */
export function binSegments(segments, end, target = 18) {
  const step = NICE_STEPS.find((s) => end / s <= target) || NICE_STEPS[NICE_STEPS.length - 1];
  const n = Math.max(1, Math.ceil(end / step));
  const bins = Array.from({ length: n }, (_, i) => ({ a: i * step, b: Math.min(end, (i + 1) * step), v: {} }));
  for (const [a, b, s] of segments || []) {
    for (let i = Math.max(0, Math.floor(a / step)); i <= Math.min(n - 1, Math.floor(b / step)); i++) {
      const bin = bins[i];
      const ov = Math.min(b, bin.b) - Math.max(a, bin.a);
      if (ov > 0) bin.v[s] = (bin.v[s] || 0) + ov;
    }
  }
  return bins;
}

export function ShareColumns({ bins, keys, colors, labels, xFmt, format = (v) => v, height = 150 }) {
  const tip = useTip();
  const n = bins.length;
  const every = Math.max(1, Math.ceil(n / 6));
  return (
    <div ref={tip.ref} className="relative">
      <div className="flex gap-2">
        <div className="relative w-9 shrink-0 text-[11px] text-muted num" style={{ height }}>
          {[100, 50, 0].map((g) => (
            <span key={g} className="absolute right-0 -translate-y-1/2" style={{ top: `${100 - g}%` }}>
              {g}%
            </span>
          ))}
        </div>
        <div className="relative flex-1" style={{ height }}>
          {[0, 50, 100].map((g) => (
            <div key={g} className="absolute left-0 right-0 border-t" style={{ top: `${100 - g}%`, borderColor: g === 0 ? INK.axis : INK.grid }} />
          ))}
          <div className="absolute inset-0 flex gap-[3px]">
            {bins.map((bin, i) => {
              const w = bin.b - bin.a || 1;
              const parts = keys.filter((k) => bin.v[k] > 0);
              let cum = 0;
              return (
                <div
                  key={i}
                  className="relative flex-1 h-full rounded-t-[4px] hover:bg-[#eef3f9]"
                  onMouseMove={(e) =>
                    tip.show(
                      e,
                      <>
                        <div className="text-muted mb-1 num">{`${xFmt(bin.a)} – ${xFmt(bin.b)}`}</div>
                        {parts.length ? (
                          parts.map((k) => <TipRow key={k} color={colors[k]} label={labels[k]} value={format(bin.v[k])} />)
                        ) : (
                          <div className="text-ink-2">Not seen</div>
                        )}
                      </>
                    )
                  }
                  onMouseLeave={tip.hide}
                >
                  {parts.map((k, j) => {
                    const h = (Math.min(1, bin.v[k] / w) * height);
                    const gap = j > 0 ? 2 : 0;
                    const el = (
                      <div
                        key={k}
                        className="absolute left-0 right-0"
                        style={{
                          bottom: cum + gap,
                          height: Math.max(1, h - gap),
                          background: colors[k],
                          borderRadius: j === parts.length - 1 ? "4px 4px 0 0" : 0,
                        }}
                      />
                    );
                    cum += h;
                    return el;
                  })}
                </div>
              );
            })}
          </div>
        </div>
      </div>
      <div className="flex gap-2 mt-1.5">
        <div className="w-9 shrink-0" />
        <div className="relative flex-1 h-4 text-[11px] text-muted num">
          {bins.map((bin, i) =>
            i % every === 0 ? (
              <span key={i} className={`absolute ${i === 0 ? "" : "-translate-x-1/2"}`} style={{ left: `${(100 * i) / n}%` }}>
                {xFmt(bin.a)}
              </span>
            ) : null
          )}
        </div>
      </div>
      {tip.node}
    </div>
  );
}

/* -------------------------------------------------------- timeline (lanes) */
export function Lanes({ lanes, end, colors, labels, xFmt }) {
  const tip = useTip();
  const ticks = Array.from({ length: 6 }, (_, i) => (end * i) / 5);
  return (
    <div ref={tip.ref} className="relative">
      <div className="space-y-2">
        {lanes.map((d) => (
          <div key={d.id} className="flex items-center gap-3">
            <div className="w-24 shrink-0 text-[12.5px] font-medium text-ink truncate">{d.name}</div>
            <div className="relative flex-1 h-3.5 rounded-[4px] overflow-hidden" style={{ background: colors.away }}>
              {d.segments
                .filter(([, , s]) => s !== "away")
                .map(([a, b, s], i) => (
                  <div
                    key={i}
                    className="absolute top-0 bottom-0 rounded-[3px]"
                    style={{ left: `${(100 * a) / end}%`, width: `max(3px, calc(${(100 * (b - a)) / end}% - 2px))`, background: colors[s] }}
                    onMouseMove={(e) => tip.show(e, <><div className="font-semibold mb-1">{d.name}</div><TipRow color={colors[s]} label={labels[s]} value={`${xFmt(a)} – ${xFmt(b)}`} /></>)}
                    onMouseLeave={tip.hide}
                  />
                ))}
            </div>
          </div>
        ))}
      </div>
      <div className="flex items-center gap-3 mt-1.5">
        <div className="w-24 shrink-0" />
        <div className="relative flex-1 h-4 text-[11px] text-muted num">
          {ticks.map((tk, i) => (
            <span key={i} className={`absolute ${i === 0 ? "" : i === ticks.length - 1 ? "-translate-x-full" : "-translate-x-1/2"}`} style={{ left: `${(100 * tk) / end}%` }}>
              {xFmt(tk)}
            </span>
          ))}
        </div>
      </div>
      {tip.node}
    </div>
  );
}
