import { memo, useCallback, useEffect, useMemo, useRef, useState } from "react";
import { api, sessionVideoUrl } from "../api.js";
import { StatTile } from "./charts.jsx";
import { Card, Empty, STATUS } from "./ui.jsx";
import {
  IconAlert,
  IconCar,
  IconDesk,
  IconExpand,
  IconGrid,
  IconIn,
  IconOut,
  IconPause,
  IconPlate,
  IconPlay,
  IconReplay,
  IconSpinner,
  IconSwap,
  IconUsers,
} from "./Icons.jsx";

/* sessions shown first when the wall is opened (by sample name) */
const PREFERRED = [
  "Bank branch",
  "Contact centre",
  "Manager's office",
  "Karachi road",
  "Open-plan office",
  "Office · employee idle",
  "Parking garage",
  "Service counter",
  "Office · employees leave",
];
/* events that go to the shared alert feed (posture changes stay on their tile) */
const FEED_TYPES = new Set([
  "desk_left",
  "desk_return",
  "desk_present",
  "restricted",
  "entry",
  "exit",
]);
const LAYOUTS = { "2x2": 4, "3x3": 9 };
const isAlert = (e) => e[2] === "warning" || e[2] === "alert";
const feedWorthy = (e) => isAlert(e) || FEED_TYPES.has(e[4]);

function loadWall() {
  try {
    return JSON.parse(localStorage.getItem("cctv.wall")) || {};
  } catch {
    return {};
  }
}
function saveWall(v) {
  try {
    localStorage.setItem("cctv.wall", JSON.stringify(v));
  } catch {
    /* private mode etc. */
  }
}

function splitName(name) {
  const [title, ...rest] = (name || "Camera").split(" · ");
  return { title, sub: rest.join(" · ") };
}

function pickDefaults(cands, n) {
  const out = [];
  for (const p of PREFERRED) {
    const c = cands.find(
      (x) => (x.video_name || "").startsWith(p) && !out.includes(x.id),
    );
    if (c) out.push(c.id);
  }
  for (const c of cands) if (!out.includes(c.id)) out.push(c.id);
  return out.slice(0, n);
}

const camLabel = (i) => `CAM ${String(i + 1).padStart(2, "0")}`;

/* ----------------------------------------------------------------- one tile */
const WallTile = memo(function WallTile({
  index,
  sid,
  cands,
  playing,
  compact,
  onPick,
  onOpen,
  onStats,
  onEvents,
}) {
  const [data, setData] = useState(null);
  const [err, setErr] = useState(null);
  const [frame, setFrame] = useState(0);
  const [ready, setReady] = useState(false);
  const [flash, setFlash] = useState(null);
  const vref = useRef(null);
  const lastStats = useRef("");
  const cand = cands.find((c) => c.id === sid);
  const { title, sub } = splitName(data?.name || cand?.video_name);

  useEffect(() => {
    let off = false;
    setData(null);
    setErr(null);
    setReady(false);
    setFrame(0);
    setFlash(null);
    api
      .wall(sid)
      .then((d) => !off && setData(d))
      .catch((e) => !off && setErr(e.message));
    return () => {
      off = true;
    };
  }, [sid]);

  useEffect(() => {
    const v = vref.current;
    if (!v) return;
    if (playing) v.play().catch(() => {});
    else v.pause();
  }, [playing, ready]);

  // follow the video clock: video time -> frame -> statistics and events
  useEffect(() => {
    if (!data) return undefined;
    const v = vref.current;
    const evs = data.events;
    let last = -1;
    let ptr = 0;
    const id = setInterval(() => {
      if (!v || !(v.duration > 0) || !data.frames) return;
      const idx = Math.min(
        data.frames - 1,
        Math.max(0, Math.floor((v.currentTime / v.duration) * data.frames)),
      );
      if (idx === last) return;
      if (idx < last) ptr = 0; // the clip looped
      const fresh = [];
      while (ptr < evs.length && evs[ptr][0] <= idx) fresh.push(evs[ptr++]);
      last = idx;
      setFrame(idx);
      const shared = fresh.filter(feedWorthy);
      if (shared.length) onEvents(index, data, shared);
      const alerts = fresh.filter(isAlert);
      if (alerts.length)
        setFlash({ text: alerts[alerts.length - 1][3], key: Date.now() });
    }, 200);
    return () => clearInterval(id);
  }, [data, index, onEvents]);

  useEffect(() => {
    if (!flash) return undefined;
    const id = setTimeout(() => setFlash(null), 4500);
    return () => clearTimeout(id);
  }, [flash]);

  const stats = useMemo(() => {
    if (!data || !data.frames) return null;
    const c = data.cols;
    const f = Math.min(frame, data.frames - 1);
    if (data.module === "employee") {
      return {
        module: "employee",
        people: c.p[f] || 0,
        dp: c.dp[f] || 0,
        dt: data.desks_total || 0,
        idle: c.i[f] || 0,
      };
    }
    let plate = null;
    for (const p of data.plates) if (p[0] <= f) plate = p;
    return {
      module: "parking",
      iv: c.iv[f] || 0,
      en: c.en[f] || 0,
      ex: c.ex[f] || 0,
      plate: plate ? plate[1] : null,
    };
  }, [data, frame]);

  useEffect(() => {
    if (!stats) return;
    const key = JSON.stringify(stats);
    if (key !== lastStats.current) {
      lastStats.current = key;
      onStats(index, stats);
    }
  }, [stats, index, onStats]);

  const lastEvent = useMemo(() => {
    if (!data) return null;
    let e = null;
    for (const x of data.events) {
      if (x[0] > frame) break;
      e = x;
    }
    return e;
  }, [data, frame]);

  const alertOn = !!flash;
  const cam = data?.camera ? data.camera.replace("-", " ") : camLabel(index);
  const clockNow =
    data && data.frames ? data.cols.c[Math.min(frame, data.frames - 1)] : null;
  return (
    <div
      className={`card overflow-hidden flex flex-col min-w-0 transition-shadow ${alertOn ? "ring-2 ring-[#d03b3b]" : ""}`}
    >
      <button
        type="button"
        className="relative block w-full bg-[#0d1626] aspect-video group"
        onClick={() => onOpen(sid)}
        title="Open this camera with full analytics"
        aria-label={`${cam} ${title}: open with full analytics`}
      >
        <video
          ref={vref}
          src={sessionVideoUrl(sid)}
          muted
          loop
          autoPlay={playing}
          playsInline
          preload="auto"
          onCanPlay={() => setReady(true)}
          onError={() => setErr("This camera's video could not be loaded.")}
          className="absolute inset-0 w-full h-full object-contain"
        />
        {!ready && !err && (
          <span className="absolute inset-0 flex items-center justify-center gap-2 text-white/75 text-[12px]">
            <IconSpinner size={14} /> Loading camera…
          </span>
        )}
        {err && (
          <span className="absolute inset-0 flex items-center justify-center px-6 text-center text-[#ffb4b4] text-[12px]">
            {err}
          </span>
        )}
        {/* title bar (also covers the camera stamp burned into the video) */}
        <span className="absolute inset-x-0 top-0 h-7 px-2 bg-[#0d1626] flex items-center gap-1.5 text-left">
          <span className="px-1.5 py-px rounded bg-white/15 text-white text-[11px] font-semibold tracking-wide num">
            {cam}
          </span>
          {data && (
            <span className="px-1.5 py-px rounded bg-white/90 text-navy-900 text-[10.5px] font-semibold">
              {data.module === "employee" ? "Employee" : "Parking"}
            </span>
          )}
          <span className="ml-auto flex items-center gap-2 text-white/85 text-[11px]">
            {clockNow && <span className="font-mono num">{clockNow}</span>}
            <span className="flex items-center gap-1 font-semibold tracking-wider text-[10.5px]">
              <span
                className={`w-1.5 h-1.5 rounded-full ${playing ? "bg-[#ff5a5a]" : "bg-white/50"}`}
              />
              {playing ? "REPLAY" : "PAUSED"}
            </span>
          </span>
        </span>
        {alertOn && (
          <span className="absolute inset-x-2 bottom-2 rounded-md bg-[#b3261e]/90 text-white text-[12px] px-2.5 py-1.5 flex items-center gap-2 text-left fade-in">
            <IconAlert size={13} className="shrink-0" />
            <span className="truncate">{flash.text}</span>
          </span>
        )}
        {!alertOn && (
          <span className="absolute bottom-2 right-2 px-2 py-1 rounded-md bg-white/90 text-navy-900 text-[11.5px] font-medium flex items-center gap-1.5 opacity-0 group-hover:opacity-100 group-focus-visible:opacity-100 transition-opacity">
            <IconExpand size={12} /> Open
          </span>
        )}
      </button>

      <div
        className={`px-3.5 ${compact ? "pt-2 pb-2.5" : "pt-2.5 pb-3"} grid gap-1.5`}
      >
        <div className="flex items-center gap-2 min-w-0">
          <div className="min-w-0 flex-1">
            <div className="text-[13.5px] font-semibold text-ink truncate">
              {title}
            </div>
            {!compact && (
              <div className="text-[11.5px] text-muted truncate">
                {sub || "Recorded session"}
              </div>
            )}
          </div>
          <label
            className="btn btn-sm relative shrink-0 cursor-pointer"
            title="Choose the video for this camera tile"
          >
            <IconSwap size={13} /> Change
            <select
              className="absolute inset-0 w-full h-full opacity-0 cursor-pointer"
              value={sid}
              onChange={(e) => onPick(index, e.target.value)}
              aria-label={`Video shown on ${cam}`}
            >
              {cands.map((c) => (
                <option key={c.id} value={c.id}>
                  {c.video_name}
                </option>
              ))}
            </select>
          </label>
        </div>
        {stats && (
          <div className="flex flex-wrap items-center gap-x-3.5 gap-y-1 text-[12px] text-ink-2">
            {stats.module === "employee" ? (
              <>
                <Stat
                  icon={<IconUsers size={13} />}
                  value={stats.people}
                  label="in view"
                />
                {stats.dt > 0 && (
                  <Stat
                    icon={<IconDesk size={13} />}
                    value={`${stats.dp}/${stats.dt}`}
                    label="at desk"
                  />
                )}
                <Stat
                  icon={<IconAlert size={13} />}
                  value={stats.idle}
                  label="idle"
                  warn={stats.idle > 0}
                />
              </>
            ) : (
              <>
                <Stat
                  icon={<IconCar size={13} />}
                  value={stats.iv}
                  label="in view"
                />
                <Stat icon={<IconIn size={13} />} value={stats.en} label="in" />
                <Stat
                  icon={<IconOut size={13} />}
                  value={stats.ex}
                  label="out"
                />
                {stats.plate && (
                  <Stat
                    icon={<IconPlate size={13} />}
                    value={stats.plate}
                    label=""
                    mono
                  />
                )}
              </>
            )}
          </div>
        )}
        <div className="text-[11.5px] text-muted truncate">
          {lastEvent ? (
            <>
              <span className="font-mono num">{lastEvent[1]}</span> ·{" "}
              {lastEvent[3]}
            </>
          ) : (
            "No events yet"
          )}
        </div>
      </div>
    </div>
  );
});

function Stat({ icon, value, label, warn, mono }) {
  return (
    <span className="inline-flex items-center gap-1.5 whitespace-nowrap">
      <span className={warn ? "text-[#b3261e]" : "text-muted"}>{icon}</span>
      <span
        className={`font-semibold num ${warn ? "text-[#b3261e]" : "text-ink"} ${mono ? "font-mono" : ""}`}
      >
        {value}
      </span>
      {label && <span className="text-muted">{label}</span>}
    </span>
  );
}

/* ----------------------------------------------------------------- the wall */
export default function CameraWall({ onOpen, notify }) {
  const saved = useMemo(loadWall, []);
  const [layout, setLayout] = useState(saved.layout === "3x3" ? "3x3" : "2x2");
  const [cands, setCands] = useState(null);
  const [slots, setSlots] = useState([]);
  const [playing, setPlaying] = useState(true);
  const [stats, setStats] = useState({});
  const [feed, setFeed] = useState([]);
  const n = LAYOUTS[layout];

  useEffect(() => {
    api
      .sessions()
      .then((rows) => {
        const seen = new Set();
        const list = [];
        for (const r of rows) {
          if (
            !r.has_replay ||
            r.status !== "completed" ||
            r.source_type !== "file"
          )
            continue;
          const key = r.video_name || r.video_id || r.id; // newest session per camera
          if (seen.has(key)) continue;
          seen.add(key);
          list.push(r);
        }
        const rank = (r) => {
          const i = PREFERRED.findIndex((p) =>
            (r.video_name || "").startsWith(p),
          );
          return i < 0 ? PREFERRED.length : i;
        };
        list.sort((a, b) => rank(a) - rank(b));
        setCands(list);
      })
      .catch((e) => {
        setCands([]);
        notify(e.message, "error");
      });
  }, [notify]);

  useEffect(() => {
    if (!cands) return;
    const ids = new Set(cands.map((c) => c.id));
    setSlots((prev) => {
      const base = (prev.length ? prev : saved.slots || []).filter((id) =>
        ids.has(id),
      );
      const out = base.slice(0, n);
      for (const id of pickDefaults(cands, 9)) {
        if (out.length >= n) break;
        if (!out.includes(id)) out.push(id);
      }
      return out;
    });
  }, [cands, n]); // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => {
    if (slots.length) saveWall({ layout, slots });
  }, [layout, slots]);

  const onStats = useCallback(
    (i, st) => setStats((s) => ({ ...s, [i]: st })),
    [],
  );
  const onEvents = useCallback((i, data, evs) => {
    const cam = data.camera ? data.camera.replace("-", " ") : camLabel(i);
    const { title } = splitName(data.name);
    const now = Date.now();
    setFeed((f) =>
      [
        ...evs
          .map((e, k) => ({
            key: `${now}-${i}-${k}-${e[0]}`,
            cam,
            title,
            clock: e[1],
            level: e[2],
            message: e[3],
          }))
          .reverse(),
        ...f,
      ].slice(0, 80),
    );
  }, []);
  const pick = useCallback(
    (i, id) => {
      setSlots((s) => s.map((x, k) => (k === i ? id : x)));
      setStats((s) => ({ ...s, [i]: undefined }));
    },
    [setSlots],
  );
  const reset = () => {
    if (!cands) return;
    setSlots(pickDefaults(cands, n));
    setStats({});
    setFeed([]);
  };

  const shown = slots.map((_, i) => stats[i]).filter(Boolean);
  const emp = shown.filter((s) => s.module === "employee");
  const park = shown.filter((s) => s.module === "parking");
  const sum = (arr, k) => arr.reduce((a, s) => a + (s[k] || 0), 0);
  const deskTotal = sum(emp, "dt");
  const alerts = feed.filter(
    (x) => x.level === "warning" || x.level === "alert",
  ).length;

  if (cands && !cands.length) {
    return (
      <Card title="Camera wall">
        <Empty>
          No analysed sessions yet. Analyse a video first, then it can be shown
          here.
        </Empty>
      </Card>
    );
  }

  return (
    <div className="grid gap-4">
      {/* toolbar */}
      <div className="card px-4 py-2.5 flex flex-wrap items-center gap-3">
        <div className="flex items-center gap-2.5 mr-2">
          <span className="w-8 h-8 rounded-lg bg-navy-50 text-navy-700 flex items-center justify-center ring-1 ring-[#d5e1f2]">
            <IconGrid size={16} />
          </span>
          <div className="leading-tight">
            <div className="text-[14px] font-semibold text-ink">
              Camera wall
            </div>
            <div className="text-[11.5px] text-muted">
              Recorded sessions play side by side with their analytics · select
              a camera to open it
            </div>
          </div>
        </div>
        <div className="ml-auto flex items-center gap-2">
          <div className="seg" role="group" aria-label="Layout">
            {Object.keys(LAYOUTS).map((k) => (
              <button
                key={k}
                aria-pressed={layout === k}
                onClick={() => setLayout(k)}
              >
                {k === "2x2" ? "2 × 2" : "3 × 3"}
              </button>
            ))}
          </div>
          <button className="btn" onClick={() => setPlaying((p) => !p)}>
            {playing ? <IconPause size={13} /> : <IconPlay size={13} />}{" "}
            {playing ? "Pause all" : "Play all"}
          </button>
          <button
            className="btn btn-ghost"
            onClick={reset}
            title="Show the default cameras"
          >
            <IconReplay size={14} /> Reset
          </button>
        </div>
      </div>

      {/* totals */}
      <div className="grid gap-3 grid-cols-2 md:grid-cols-3 xl:grid-cols-6">
        <StatTile
          label="Cameras"
          icon={<IconGrid size={14} />}
          value={slots.length}
          sub={playing ? "Playing" : "Paused"}
        />
        <StatTile
          label="People in view"
          icon={<IconUsers size={14} />}
          value={sum(emp, "people")}
          sub={`${emp.length} employee camera${emp.length === 1 ? "" : "s"}`}
        />
        <StatTile
          label="Employees at desk"
          icon={<IconDesk size={14} />}
          value={deskTotal ? `${sum(emp, "dp")}/${deskTotal}` : "—"}
          meter={
            deskTotal
              ? { pct: (100 * sum(emp, "dp")) / deskTotal, color: "#2a78d6" }
              : null
          }
        />
        <StatTile
          label="Idle now"
          icon={<IconAlert size={14} />}
          value={sum(emp, "idle")}
          sub="No movement"
        />
        <StatTile
          label="Vehicles in view"
          icon={<IconCar size={14} />}
          value={sum(park, "iv")}
          sub={`${sum(park, "en")} in · ${sum(park, "ex")} out`}
        />
        <StatTile
          label="Alerts"
          icon={<IconAlert size={14} />}
          value={alerts}
          sub="On this wall"
        />
      </div>

      {/* tiles + shared alert feed */}
      <div className="grid gap-4 grid-cols-1 xl:grid-cols-12 items-start">
        <div
          className={`xl:col-span-9 grid gap-4 grid-cols-1 md:grid-cols-2 ${layout === "3x3" ? "2xl:grid-cols-3 gap-3" : ""}`}
        >
          {!cands &&
            Array.from({ length: n }, (_, i) => (
              <div
                key={i}
                className="card aspect-video flex items-center justify-center text-muted text-[12px] gap-2"
              >
                <IconSpinner size={14} /> Loading…
              </div>
            ))}
          {cands &&
            slots.map((sid, i) => (
              <WallTile
                key={`${i}-${sid}`}
                index={i}
                sid={sid}
                cands={cands}
                playing={playing}
                compact={layout === "3x3"}
                onPick={pick}
                onOpen={onOpen}
                onStats={onStats}
                onEvents={onEvents}
              />
            ))}
        </div>
        <Card
          className="xl:col-span-3 xl:sticky xl:top-4"
          title="Alerts & events"
          sub="All cameras, as they happen"
        >
          {!feed.length ? (
            <Empty>
              Desk, gate and idle events appear here while the cameras play.
            </Empty>
          ) : (
            <ul className="divide-y divide-line-soft max-h-[640px] overflow-auto -mr-1 pr-1">
              {feed.map((x) => {
                const warn = x.level === "warning" || x.level === "alert";
                return (
                  <li
                    key={x.key}
                    className="py-2 flex items-start gap-2.5 text-[12.5px] fade-in"
                  >
                    {warn ? (
                      <IconAlert
                        size={14}
                        className="shrink-0 mt-0.5"
                        style={{
                          color:
                            x.level === "alert"
                              ? STATUS.critical
                              : STATUS.warning,
                        }}
                      />
                    ) : (
                      <span className="mt-1.5 inline-block w-1.5 h-1.5 rounded-full shrink-0 bg-[#8794a7]" />
                    )}
                    <span className="min-w-0">
                      <span className="block text-ink">{x.message}</span>
                      <span className="block text-[11px] text-muted">
                        <span className="font-semibold text-ink-2">
                          {x.cam}
                        </span>{" "}
                        · {x.title} ·{" "}
                        <span className="font-mono num">{x.clock}</span>
                      </span>
                    </span>
                  </li>
                );
              })}
            </ul>
          )}
        </Card>
      </div>
    </div>
  );
}
