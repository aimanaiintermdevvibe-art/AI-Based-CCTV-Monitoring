import { useMemo } from "react";
import { exportUrl } from "../api.js";
import EventLog from "./EventLog.jsx";
import { StackedRows, StatTile, TimeAreaChart, TimeLineChart } from "./charts.jsx";
import { makeXFmt } from "./EmployeeDashboard.jsx";
import { Card, Empty, FLOW_COLORS, Legend, STATUS, VEH_COLORS, fmtDuration } from "./ui.jsx";
import { IconCar, IconClock, IconDownload, IconGauge, IconIn, IconOut, IconPlate } from "./Icons.jsx";

const TYPES = ["Car", "Motorcycle", "Bus", "Truck"];
const FLOW_SERIES = [
  { key: "entries", label: "Entries", color: FLOW_COLORS.entries },
  { key: "exits", label: "Exits", color: FLOW_COLORS.exits },
];

function occColor(p) {
  if (p == null) return "#2a64ad";
  return p >= 90 ? STATUS.critical : p >= 70 ? STATUS.warning : "#2a64ad";
}

export default function ParkingDashboard({ view, videoPanel, exportId }) {
  const k = view?.kpis || {};
  const series = view?.series || [];
  const slots = view?.slots || [];
  const records = view?.records || [];
  const xFmt = useMemo(() => makeXFmt(view?.base ?? null), [view?.base]);
  const data = useMemo(() => series.slice(-900), [series]);
  const spark = useMemo(() => series.slice(-60).map((p) => p.in_view), [series]);
  const occ = k.occupancy;
  const types = k.types || {};
  const typeRows = TYPES.filter((t) => types[t]).map((t) => ({
    key: t,
    label: t,
    right: types[t],
    parts: [{ key: t, label: t, value: types[t], color: VEH_COLORS[t] }],
  }));
  const rows = useMemo(() => [...records].reverse(), [records]);
  const recentPlates = useMemo(() => rows.filter((r) => r.plate).slice(0, 4), [rows]);

  return (
    <div className="grid gap-4">
      {/* ---- live view + KPIs */}
      <div className="grid gap-4 grid-cols-1 xl:grid-cols-12">
        <div className="xl:col-span-8 min-w-0">{videoPanel}</div>
        <div className="xl:col-span-4 grid gap-3 content-start min-w-0">
          <div className="grid grid-cols-2 gap-3">
            <StatTile label="Vehicles in view" icon={<IconCar size={14} />} value={k.in_view ?? 0} spark={spark} />
            <StatTile
              label="Occupancy"
              icon={<IconGauge size={14} />}
              value={occ != null ? Math.round(occ) : "—"}
              unit={occ != null ? "%" : null}
              meter={occ != null ? { pct: occ, color: occColor(occ) } : null}
              sub={k.slots_total ? `${k.slots_occupied}/${k.slots_total} slots` : k.capacity ? `${k.inside}/${k.capacity}` : "No slots drawn"}
            />
            <StatTile label="Entries" icon={<IconIn size={14} />} value={k.entries ?? 0} />
            <StatTile label="Exits" icon={<IconOut size={14} />} value={k.exits ?? 0} />
            <StatTile
              label="Plates read"
              icon={<IconPlate size={14} />}
              value={k.plate_rate != null ? Math.round(k.plate_rate) : "—"}
              unit={k.plate_rate != null ? "%" : null}
              meter={k.plate_rate != null ? { pct: k.plate_rate, color: "#2a64ad" } : null}
              sub={`${k.plates_read ?? 0} unique plates`}
            />
            <StatTile label="Avg. parked time" icon={<IconClock size={14} />} value={k.avg_duration != null ? fmtDuration(k.avg_duration) : "—"} />
          </div>
          <Card title="Vehicle types">
            <StackedRows rows={typeRows} format={(v) => v} empty={<Empty />} />
          </Card>
          <Card title="Recent plates">
            {!recentPlates.length ? (
              <Empty />
            ) : (
              <div className="grid grid-cols-2 gap-2">
                {recentPlates.map((r) => (
                  <div key={r.key} className="rounded-lg border border-line-soft bg-[#f8fafc] p-2 flex items-center gap-2 min-w-0">
                    {r.plate_url ? (
                      <img src={r.plate_url} alt="" className="h-8 w-16 object-contain rounded bg-white border border-line" />
                    ) : (
                      <span className="h-8 w-16 rounded bg-white border border-line" />
                    )}
                    <div className="min-w-0">
                      <div className="font-mono text-[13px] font-semibold text-ink truncate">{r.plate}</div>
                      <div className="text-[11px] text-muted num truncate">
                        {r.event === "entry" ? "In" : "Out"} · {r.clock}
                      </div>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </Card>
          {slots.length > 0 && (
            <Card title="Parking slots" right={<Legend items={[["Free", STATUS.good], ["Occupied", STATUS.critical]]} />}>
              <div className="grid grid-cols-4 gap-1.5">
                {slots.map((s) => (
                  <div
                    key={s.id}
                    title={`${s.name}: ${s.occupied ? "Occupied" : "Free"}`}
                    className="rounded-md py-1.5 text-center text-[12px] font-semibold text-white"
                    style={{ background: s.occupied ? STATUS.critical : STATUS.good }}
                  >
                    {s.name}
                  </div>
                ))}
              </div>
            </Card>
          )}
        </div>
      </div>

      {/* ---- trends */}
      <div className="grid gap-4 grid-cols-1 xl:grid-cols-2">
        <Card title={slots.length ? "Occupied slots" : "Vehicles in view"}>
          {data.length < 2 ? (
            <Empty />
          ) : (
            <TimeAreaChart
              data={data}
              series={[slots.length ? { key: "occupied", label: "Occupied slots", color: "#2a78d6" } : { key: "in_view", label: "Vehicles", color: "#2a78d6" }]}
              xFmt={xFmt}
              stacked={false}
              height={200}
            />
          )}
        </Card>
        <Card title="Entries & exits" sub="Cumulative" right={<Legend items={FLOW_SERIES.map((s) => [s.label, s.color])} />}>
          {data.length < 2 ? <Empty /> : <TimeLineChart data={data} series={FLOW_SERIES} xFmt={xFmt} height={200} />}
        </Card>
      </div>

      {/* ---- records + events */}
      <div className="grid gap-4 grid-cols-1 xl:grid-cols-12">
        <Card
          className="xl:col-span-8"
          title="Entry / exit records"
          right={
            exportId && (
              <a className="btn btn-sm" href={exportUrl(exportId, "vehicles.csv")} download title="Export CSV">
                <IconDownload size={13} /> CSV
              </a>
            )
          }
        >
          {!rows.length ? (
            <Empty>No vehicles have crossed the gate yet</Empty>
          ) : (
            <div className="overflow-auto -mx-4" style={{ maxHeight: 340 }}>
              <table className="w-full text-[13px]">
                <thead className="sticky top-0 bg-white text-[11.5px] text-muted">
                  <tr className="text-left border-b border-line">
                    <th className="py-2 pl-4 font-medium">Time</th>
                    <th className="font-medium">Event</th>
                    <th className="font-medium">Vehicle</th>
                    <th className="font-medium">Number plate</th>
                    <th className="font-medium">Snapshot</th>
                    <th className="pr-4 font-medium text-right">Parked</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-line-soft">
                  {rows.map((r) => (
                    <tr key={r.key} className="fade-in hover:bg-[#f8fafc]">
                      <td className="py-2 pl-4 font-mono text-[12px] text-ink-2 num">{r.clock}</td>
                      <td>
                        <span
                          className="inline-flex items-center gap-1.5 px-2 py-0.5 rounded-md text-[11.5px] font-semibold"
                          style={{ background: r.event === "entry" ? "#e8f1fc" : "#fdeee7", color: r.event === "entry" ? "#1c5cab" : "#a8431b" }}
                        >
                          {r.event === "entry" ? <IconIn size={12} /> : <IconOut size={12} />}
                          {r.event === "entry" ? "Entry" : "Exit"}
                        </span>
                      </td>
                      <td className="text-ink-2">
                        <span className="inline-flex items-center gap-1.5">
                          <span className="legend-dot" style={{ background: VEH_COLORS[r.vehicle_type] || "#8794a7" }} />
                          {r.vehicle_type}
                        </span>
                      </td>
                      <td>
                        {r.plate ? (
                          <div className="flex items-center gap-2">
                            {r.plate_url && <img src={r.plate_url} alt="" className="h-6 rounded border border-line bg-white" />}
                            <span className="font-mono font-semibold tracking-wide text-ink">{r.plate}</span>
                            {r.plate_conf != null && <span className="text-[11px] text-muted num">{Math.round(r.plate_conf * 100)}%</span>}
                          </div>
                        ) : (
                          <span className="text-muted text-[12px]">Not readable</span>
                        )}
                      </td>
                      <td>{r.snapshot_url ? <img src={r.snapshot_url} alt="" className="h-9 rounded border border-line" /> : <span className="text-muted">—</span>}</td>
                      <td className="pr-4 text-right text-ink-2 num">{r.duration != null ? fmtDuration(r.duration) : "—"}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </Card>
        <EventLog className="xl:col-span-4" events={view?.events || []} exportHref={exportId ? exportUrl(exportId, "events.csv") : null} maxHeight={340} />
      </div>
    </div>
  );
}
