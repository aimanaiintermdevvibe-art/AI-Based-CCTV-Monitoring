import { useEffect, useMemo } from "react";
import { exportUrl } from "../api.js";
import { Lanes, RingGauge, ShareColumns, StatTile, binSegments } from "./charts.jsx";
import { DonutChart, RankedBars, RefKey, TeamColumns, TrendArea, utilisationTrend } from "./profileCharts.jsx";
import { ACTS, ACT_COLORS, ACT_LABELS, Card, DESK_COLORS, Empty, Legend, STATUS, fmtDuration } from "./ui.jsx";
import { Avatar, EMP_STATE_COLORS, StatusPill } from "./people.jsx";
import { IconAlert, IconClock, IconDesk, IconDownload, IconPulse, IconWalk, IconX } from "./Icons.jsx";

const LANE_COLORS = { ...ACT_COLORS, working: EMP_STATE_COLORS.working, away: DESK_COLORS.away };
const LANE_LABELS = { ...ACT_LABELS, working: "Working", away: "Away" };
/* "away" needs a visible mark colour when drawn as a bar (the lane track is lighter) */
const AWAY_MARK = "#b8c2cf";
const PATTERN_KEYS = ["working", "idle", "away"];
const PATTERN_COLORS = { working: EMP_STATE_COLORS.working, idle: EMP_STATE_COLORS.idle, away: AWAY_MARK };
const PATTERN_LABELS = { working: "Working", idle: "Idle", away: "Away" };
const PATTERN_LEGEND = PATTERN_KEYS.map((k) => [PATTERN_LABELS[k], PATTERN_COLORS[k]]);
const ACT_LEGEND = ACTS.map((a) => [ACT_LABELS[a], ACT_COLORS[a]]);

export default function EmployeeProfile({ employee: e, team = [], events, xFmt, end, exportId, onClose, onPrev, onNext, onSelect }) {
  useEffect(() => {
    const onKey = (ev) => {
      if (ev.key === "Escape") onClose();
      if (ev.key === "ArrowLeft" && onPrev) onPrev();
      if (ev.key === "ArrowRight" && onNext) onNext();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose, onPrev, onNext]);

  const own = useMemo(() => events.filter((x) => x.subject === e.name).slice(-200).reverse(), [events, e.name]);
  const acts = e.activity_seconds || {};
  const util = e.utilisation || 0;
  const tracked = e.working + e.idle + e.away;
  const share = (v) => (tracked > 0 ? Math.round((100 * v) / tracked) : 0);
  const idleAlerts = own.filter((x) => x.type === "activity" && x.level === "warning").length;
  const span = Math.max(end, 1);
  const bins = useMemo(() => binSegments(e.status_segments, span), [e.status_segments, span]);
  const trend = useMemo(() => utilisationTrend(e.status_segments, span), [e.status_segments, span]);

  const teamRows = team
    .filter((m) => m.working + m.idle + m.away > 0)
    .map((m) => ({ id: m.id, name: m.name, label: m.name.split(" ")[0], value: m.utilisation }));
  const teamAvg = teamRows.length ? teamRows.reduce((a, r) => a + r.value, 0) / teamRows.length : null;
  const timeParts = PATTERN_KEYS.map((k) => ({ key: k, label: PATTERN_LABELS[k], value: e[k] || 0, color: PATTERN_COLORS[k] }));
  const actRows = ACTS.map((a) => ({ key: a, label: ACT_LABELS[a], value: acts[a] || 0, color: ACT_COLORS[a] }));
  const hasActs = actRows.some((r) => r.value > 0);

  return (
    <div className="fixed inset-0 z-50 flex justify-end bg-navy-950/30 backdrop-blur-[1px]" onMouseDown={onClose}>
      <aside
        className="h-full w-full max-w-[860px] bg-page shadow-2xl flex flex-col fade-in"
        onMouseDown={(ev) => ev.stopPropagation()}
        aria-label={`Employee profile: ${e.name}`}
      >
        {/* ---- header */}
        <header className="bg-white border-b border-line px-6 pt-5 pb-4">
          <div className="flex items-start gap-4">
            <Avatar name={e.name} initials={e.initials} size={56} />
            <div className="min-w-0 flex-1">
              <div className="flex items-center gap-3 flex-wrap">
                <h2 className="text-[20px] font-semibold text-ink leading-tight">{e.name}</h2>
                <StatusPill status={e.status} />
              </div>
              <div className="text-[13px] text-ink-2 mt-0.5">
                {e.role}
                {e.department ? ` · ${e.department}` : ""}
              </div>
              <div className="flex flex-wrap gap-2 mt-2.5 text-[12px]">
                <span className="px-2 py-0.5 rounded-md bg-[#f1f4f8] text-ink-2 font-mono">{e.code}</span>
                <span className="px-2 py-0.5 rounded-md bg-[#f1f4f8] text-ink-2 inline-flex items-center gap-1.5">
                  <IconDesk size={12} /> {e.desk}
                </span>
                {e.first_seen != null && <span className="px-2 py-0.5 rounded-md bg-[#f1f4f8] text-ink-2 num">Arrived {xFmt(e.first_seen)}</span>}
              </div>
            </div>
            <RingGauge pct={util} color={EMP_STATE_COLORS.working} label="Utilisation" />
            <div className="flex items-center gap-1 self-start">
              {onPrev && (
                <button className="btn btn-sm btn-ghost" onClick={onPrev} aria-label="Previous employee" title="Previous employee">
                  ‹
                </button>
              )}
              {onNext && (
                <button className="btn btn-sm btn-ghost" onClick={onNext} aria-label="Next employee" title="Next employee">
                  ›
                </button>
              )}
              <button className="btn btn-sm btn-ghost" onClick={onClose} aria-label="Close">
                <IconX size={16} />
              </button>
            </div>
          </div>
        </header>

        {/* ---- body */}
        <div className="flex-1 overflow-auto p-6 grid gap-4 content-start">
          <div className="grid grid-cols-4 gap-3">
            <StatTile label="Working" icon={<IconPulse size={14} />} value={fmtDuration(e.working)} sub={`${share(e.working)}% of tracked time`} />
            <StatTile label="Idle" icon={<IconAlert size={14} />} value={fmtDuration(e.idle)} sub={idleAlerts ? `Became idle ${idleAlerts}×` : "No idle alerts"} />
            <StatTile
              label="Away from desk"
              icon={<IconClock size={14} />}
              value={fmtDuration(e.away)}
              sub={e.breaks ? `${e.breaks} break${e.breaks === 1 ? "" : "s"} · longest ${fmtDuration(e.longest_break)}` : "No breaks"}
            />
            <StatTile label="Walking" icon={<IconWalk size={14} />} value={fmtDuration(e.walking)} sub={e.last_seen != null ? `Last seen ${xFmt(e.last_seen)}` : "Not seen"} />
          </div>

          {/* donut + ranked bars */}
          <div className="grid grid-cols-2 gap-4">
            <Card title="Time split" sub="Working · idle · away">
              {tracked > 0 ? <DonutChart parts={timeParts} center={fmtDuration(tracked)} centerSub="tracked" format={fmtDuration} /> : <Empty />}
            </Card>
            <Card title="Activity breakdown" sub="Time per posture">
              {hasActs ? <RankedBars rows={actRows} format={fmtDuration} /> : <Empty />}
            </Card>
          </div>

          {/* trend (area) */}
          <Card
            title="Utilisation trend"
            sub="Working share of tracked time, cumulative"
            right={teamRows.length > 1 && teamAvg != null ? <RefKey label={`Team average ${Math.round(teamAvg)}%`} /> : null}
          >
            {trend.length > 2 ? (
              <TrendArea
                data={trend}
                xFmt={xFmt}
                color={EMP_STATE_COLORS.working}
                reference={teamRows.length > 1 ? teamAvg : null}
              />
            ) : (
              <Empty>Not seen yet</Empty>
            )}
          </Card>

          {/* stacked columns */}
          <Card title="Work pattern" sub="Share of each interval" right={<Legend items={PATTERN_LEGEND} />}>
            {e.status_segments.length ? (
              <ShareColumns bins={bins} keys={PATTERN_KEYS} colors={PATTERN_COLORS} labels={PATTERN_LABELS} xFmt={xFmt} format={fmtDuration} />
            ) : (
              <Empty>Not seen yet</Empty>
            )}
          </Card>

          {/* gantt lanes */}
          <Card title="Timeline" right={<Legend items={[["Working", LANE_COLORS.working], ["Idle", LANE_COLORS.idle], ["Away", LANE_COLORS.away]]} />}>
            {e.status_segments.length || e.activity_segments.length ? (
              <div className="space-y-3">
                <Lanes
                  lanes={[
                    { id: "status", name: "Desk status", segments: e.status_segments },
                    { id: "activity", name: "Posture", segments: e.activity_segments },
                  ]}
                  end={span}
                  colors={LANE_COLORS}
                  labels={LANE_LABELS}
                  xFmt={xFmt}
                />
                <Legend items={ACT_LEGEND} />
              </div>
            ) : (
              <Empty>Not seen yet</Empty>
            )}
          </Card>

          {/* team comparison (emphasis) */}
          {teamRows.length > 1 && (
            <Card title="Compared with team" sub="Utilisation · select a column to open that profile" right={<RefKey label={`Team average ${Math.round(teamAvg)}%`} />}>
              <TeamColumns rows={teamRows} highlight={e.id} color={EMP_STATE_COLORS.working} average={teamAvg} onSelect={onSelect} />
            </Card>
          )}

          <Card
            title="Activity log"
            right={
              exportId && (
                <a className="btn btn-sm" href={exportUrl(exportId, "employees.csv")} download title="Export employee report">
                  <IconDownload size={13} /> Report
                </a>
              )
            }
          >
            {!own.length ? (
              <Empty>No events yet</Empty>
            ) : (
              <ul className="divide-y divide-line-soft max-h-[260px] overflow-auto -mr-1 pr-1">
                {own.map((x) => (
                  <li key={x.id} className="py-2 flex items-start gap-3 text-[13px]">
                    <span className="font-mono text-[12px] text-muted num shrink-0 pt-px">{x.clock}</span>
                    {x.level === "warning" || x.level === "alert" ? (
                      <IconAlert size={14} className="shrink-0 mt-0.5" style={{ color: x.level === "alert" ? STATUS.critical : STATUS.warning }} />
                    ) : (
                      <span className="mt-1.5 inline-block w-1.5 h-1.5 rounded-full shrink-0 bg-[#8794a7]" />
                    )}
                    <span className="text-ink">{x.message}</span>
                  </li>
                ))}
              </ul>
            )}
          </Card>
        </div>
      </aside>
    </div>
  );
}
