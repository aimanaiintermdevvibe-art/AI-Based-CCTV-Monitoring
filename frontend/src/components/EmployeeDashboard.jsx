import { useMemo, useState } from "react";
import { exportUrl } from "../api.js";
import EventLog from "./EventLog.jsx";
import EmployeeProfile from "./EmployeeProfile.jsx";
import Overview from "./Overview.jsx";
import { Lanes, Meter, SegmentedBar, StackedRows, StatTile, TimeAreaChart } from "./charts.jsx";
import { ACTS, ACT_COLORS, ACT_LABELS, Card, DESK_COLORS, Empty, Legend, STATUS, fmtDuration } from "./ui.jsx";
import { Avatar, EMP_STATE_COLORS, StatusPill } from "./people.jsx";
import { IconAlert, IconCoffee, IconDesk, IconDownload, IconPulse, IconShield, IconUsers } from "./Icons.jsx";

export function makeXFmt(base) {
  return (t) => {
    const s = Math.max(0, Math.round((base ?? 0) + (t || 0)));
    const hh = String(Math.floor(s / 3600) % 24).padStart(2, "0");
    const mm = String(Math.floor((s % 3600) / 60)).padStart(2, "0");
    const ss = String(s % 60).padStart(2, "0");
    return base == null ? `${mm}:${ss}` : `${hh}:${mm}:${ss}`;
  };
}

const ACT_SERIES = ACTS.map((k) => ({ key: k, label: ACT_LABELS[k], color: ACT_COLORS[k] }));
const ACT_LEGEND = ACTS.map((k) => [ACT_LABELS[k], ACT_COLORS[k]]);
const EMP_LEGEND = [["Working", EMP_STATE_COLORS.working], ["Idle", EMP_STATE_COLORS.idle], ["Away", EMP_STATE_COLORS.away]];

export default function EmployeeDashboard({ view, videoPanel, exportId, onReplay, notify }) {
  const [openId, setOpenId] = useState(null);
  const k = view?.kpis || {};
  const series = view?.series || [];
  const counts = k.counts || {};
  const secs = k.activity_seconds || {};
  const xFmt = useMemo(() => makeXFmt(view?.base ?? null), [view?.base]);
  const data = useMemo(() => series.slice(-900), [series]);
  const spark = useMemo(() => series.slice(-60).map((p) => p.people), [series]);
  const deskPct = k.desks_total ? (100 * (k.desks_present || 0)) / k.desks_total : null;
  const active = k.active_pct;
  const events = view?.events || [];
  const idleAlerts = events.filter((e) => e.type === "activity" && e.level === "warning").length;
  const securityAlerts = events.filter((e) => e.type === "restricted").length;
  const employees = view?.employees || [];
  const working = employees.filter((e) => e.status === "working").length;
  const openIdx = employees.findIndex((e) => e.id === openId);
  const openEmp = openIdx >= 0 ? employees[openIdx] : null;

  const people = (view?.people_stats || []).map((p) => ({
    key: p.id,
    label: `Person ${p.id}`,
    sub: p.desk || (p.live ? "In view" : "Left"),
    parts: ACTS.map((a) => ({ key: a, label: ACT_LABELS[a], value: p[a], color: ACT_COLORS[a] })),
  }));
  const empRows = employees.map((e) => ({
    key: e.id,
    label: e.name,
    sub: e.desk,
    right: `${Math.round(e.utilisation)}%`,
    parts: [
      { key: "working", label: "Working", value: e.working, color: EMP_STATE_COLORS.working },
      { key: "idle", label: "Idle", value: e.idle, color: EMP_STATE_COLORS.idle },
      { key: "away", label: "Away", value: e.away, color: EMP_STATE_COLORS.away },
    ],
  }));
  const lanes = (view?.timeline || []).map((d) => ({ ...d, name: d.employee || d.name }));

  return (
    <div className="grid gap-4">
      {/* ---- overview: 4 video tiles */}
      <Overview onSelect={onReplay} notify={notify} />

      {/* ---- live view + KPIs */}
      <div className="grid gap-4 grid-cols-1 xl:grid-cols-12">
        <div className="xl:col-span-8 min-w-0">{videoPanel}</div>
        <div className="xl:col-span-4 grid gap-3 content-start min-w-0">
          <div className="grid grid-cols-2 gap-3">
            <StatTile label="People in view" icon={<IconUsers size={14} />} value={k.people ?? 0} spark={spark} sub={`Peak ${k.peak_people ?? 0}`} />
            <StatTile
              label="Employees at desk"
              icon={<IconDesk size={14} />}
              value={k.desks_total ? `${k.desks_present ?? 0}/${k.desks_total}` : "—"}
              meter={deskPct != null ? { pct: deskPct, color: EMP_STATE_COLORS.working } : null}
              sub={k.desks_total ? `${working} working now` : "No workstations"}
            />
            <StatTile
              label="Active time"
              icon={<IconPulse size={14} />}
              value={active != null ? Math.round(active) : "—"}
              unit={active != null ? "%" : null}
              meter={active != null ? { pct: active, color: active < 60 ? STATUS.warning : STATUS.good } : null}
            />
            <StatTile label="Breaks" icon={<IconCoffee size={14} />} value={k.breaks ?? 0} sub="Desk departures" />
            <StatTile label="Idle alerts" icon={<IconAlert size={14} />} value={idleAlerts} sub="Became idle" />
            <StatTile label="Security alerts" icon={<IconShield size={14} />} value={securityAlerts} sub="Restricted areas" />
          </div>
          <Card title="Activity now">
            <div className="grid grid-cols-4 gap-2">
              {ACTS.map((a) => (
                <div key={a} className="rounded-lg bg-[#f6f8fb] px-2 py-2 text-center">
                  <div className="text-[22px] font-semibold leading-tight text-ink">{counts[a] ?? 0}</div>
                  <div className="flex items-center justify-center gap-1.5 text-[11.5px] text-ink-2 mt-0.5">
                    <span className="legend-dot" style={{ background: ACT_COLORS[a] }} />
                    {ACT_LABELS[a]}
                  </div>
                </div>
              ))}
            </div>
          </Card>
          <Card title="Time share" sub="All people, this session">
            {Object.values(secs).some((v) => v > 0) ? (
              <div className="space-y-2.5">
                <SegmentedBar
                  format={fmtDuration}
                  parts={ACTS.map((a) => ({ key: a, label: ACT_LABELS[a], value: secs[a] || 0, color: ACT_COLORS[a], darkText: a === "walking" }))}
                />
                <Legend items={ACT_LEGEND} />
              </div>
            ) : (
              <Empty />
            )}
          </Card>
        </div>
      </div>

      {/* ---- employees + behaviour over time */}
      <div className="grid gap-4 grid-cols-1 xl:grid-cols-12">
        <Card className="xl:col-span-8" title="Activity over time" right={<Legend items={ACT_LEGEND} />}>
          {data.length < 2 ? <Empty /> : <TimeAreaChart data={data} series={ACT_SERIES} xFmt={xFmt} height={250} />}
        </Card>
        {employees.length ? (
          <Card
            className="xl:col-span-4"
            title="Employees"
            sub="Select an employee to open the profile"
            right={
              exportId && (
                <a className="btn btn-sm" href={exportUrl(exportId, "employees.csv")} download title="Export employee report">
                  <IconDownload size={13} /> Report
                </a>
              )
            }
          >
            <ul className="divide-y divide-line-soft -mx-2">
              {employees.map((e) => (
                <li key={e.id}>
                  <button className="w-full flex items-center gap-3 px-2 py-2.5 rounded-lg hover:bg-[#f4f7fb] text-left" onClick={() => setOpenId(e.id)}>
                    <Avatar name={e.name} initials={e.initials} size={34} />
                    <span className="min-w-0 flex-1">
                      <span className="block text-[13px] font-semibold text-ink truncate">{e.name}</span>
                      <span className="block text-[11.5px] text-muted truncate">
                        {e.role} · {e.desk}
                      </span>
                    </span>
                    <span className="flex flex-col items-end gap-1 shrink-0 w-[92px]">
                      <StatusPill status={e.status} />
                      <span className="w-full flex items-center gap-1.5">
                        <span className="flex-1">
                          <Meter pct={e.utilisation} color={EMP_STATE_COLORS.working} />
                        </span>
                        <span className="text-[11px] text-ink-2 num w-8 text-right">{Math.round(e.utilisation)}%</span>
                      </span>
                    </span>
                  </button>
                </li>
              ))}
            </ul>
          </Card>
        ) : (
          <Card className="xl:col-span-4" title="Activity by person" sub="Time per activity">
            <StackedRows rows={people} format={fmtDuration} empty={<Empty />} />
          </Card>
        )}
      </div>

      {/* ---- workstations */}
      <div className="grid gap-4 grid-cols-1 xl:grid-cols-12">
        <Card className="xl:col-span-8" title="Workstation timeline" right={<Legend items={[["Present", DESK_COLORS.present], ["Idle", DESK_COLORS.idle], ["Away", DESK_COLORS.away]]} />}>
          {lanes.length ? (
            <Lanes lanes={lanes} end={Math.max(view.t || 0, 1)} colors={DESK_COLORS} labels={{ present: "Present", idle: "Idle", away: "Away" }} xFmt={xFmt} />
          ) : (
            <Empty>Draw workstations in Zones</Empty>
          )}
        </Card>
        <Card className="xl:col-span-4" title="Employee time" sub="Working · idle · away" right={empRows.length ? <Legend items={EMP_LEGEND} /> : null}>
          <StackedRows rows={empRows} format={fmtDuration} empty={<Empty>Draw workstations in Zones</Empty>} onRowClick={setOpenId} />
        </Card>
      </div>

      <EventLog events={events} exportHref={exportId ? exportUrl(exportId, "events.csv") : null} maxHeight={260} />

      {openEmp && (
        <EmployeeProfile
          employee={openEmp}
          team={employees}
          onSelect={setOpenId}
          events={events}
          xFmt={xFmt}
          end={view?.t || 0}
          exportId={exportId}
          onClose={() => setOpenId(null)}
          onPrev={employees.length > 1 ? () => setOpenId(employees[(openIdx - 1 + employees.length) % employees.length].id) : null}
          onNext={employees.length > 1 ? () => setOpenId(employees[(openIdx + 1) % employees.length].id) : null}
        />
      )}
    </div>
  );
}
