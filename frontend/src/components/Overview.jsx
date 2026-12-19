import { memo, useCallback, useEffect, useMemo, useRef, useState } from "react";
import { api, sessionVideoUrl } from "../api.js";
import { Card, Empty } from "./ui.jsx";
import { IconSpinner, IconUsers } from "./Icons.jsx";

const PREFERRED = [
  "Office, two desks",
  "Employee cabin 1",
  "Employee cabin 2",
  "Office desks",
  "Bank branch",
  "Contact centre",
  "Manager's office",
  "Open-plan office",
  "Service counter",
];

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

const OverviewTile = memo(function OverviewTile({ sid, cand, onSelect }) {
  const vref = useRef(null);
  const [ready, setReady] = useState(false);
  const [err, setErr] = useState(null);
  const [data, setData] = useState(null);
  const [frame, setFrame] = useState(0);

  useEffect(() => {
    let off = false;
    setData(null);
    setErr(null);
    setReady(false);
    setFrame(0);
    api
      .wall(sid)
      .then((d) => !off && setData(d))
      .catch((e) => !off && setErr(e.message));
    return () => { off = true; };
  }, [sid]);

  useEffect(() => {
    if (!data) return undefined;
    const v = vref.current;
    const id = setInterval(() => {
      if (!v || !(v.duration > 0) || !data.frames) return;
      const idx = Math.min(
        data.frames - 1,
        Math.max(0, Math.floor((v.currentTime / v.duration) * data.frames)),
      );
      setFrame(idx);
    }, 300);
    return () => clearInterval(id);
  }, [data]);

  const people = useMemo(() => {
    if (!data || !data.frames || !data.cols?.p) return 0;
    return data.cols.p[Math.min(frame, data.frames - 1)] || 0;
  }, [data, frame]);

  const title = data?.name || cand?.video_name || "Camera";
  const isSample = cand?.source_type === "file" && cand?.video_name?.includes("sample");

  return (
    <button
      type="button"
      className="card overflow-hidden flex flex-col text-left hover:ring-2 hover:ring-[#2a78d6]/40 transition-shadow cursor-pointer"
      onClick={() => onSelect(sid)}
      title="Select this camera for detailed analysis"
    >
      <div className="relative w-full bg-[#0b1324]" style={{ aspectRatio: "16 / 9" }}>
        <video
          ref={vref}
          src={sessionVideoUrl(sid)}
          muted
          loop
          autoPlay
          playsInline
          preload="auto"
          onCanPlay={() => setReady(true)}
          onError={() => setErr("Video could not be loaded.")}
          className="absolute inset-0 w-full h-full object-contain"
        />
        {!ready && !err && (
          <span className="absolute inset-0 flex items-center justify-center gap-2 text-white/75 text-[12px]">
            <IconSpinner size={14} /> Loading…
          </span>
        )}
        {err && (
          <span className="absolute inset-0 flex items-center justify-center px-4 text-center text-[#ffb4b4] text-[12px]">
            {err}
          </span>
        )}
      </div>
      <div className="px-3.5 pt-2.5 pb-3 grid gap-1">
        <div className="flex items-center justify-between gap-2 min-w-0">
          <span className="text-[13.5px] font-semibold text-ink truncate">
            {title.split(" · ")[0]}
          </span>
          <span className={`shrink-0 text-[10.5px] font-medium px-2 py-0.5 rounded-full border ${
            isSample
              ? "border-[#d5e1f2] text-[#2a78d6] bg-[#eef4fb]"
              : "border-line text-ink-2 bg-[#f6f8fb]"
          }`}>
            {isSample ? "team recording" : "public video"}
          </span>
        </div>
        <div className="flex items-center gap-1.5 text-[12.5px] text-[#2a78d6]">
          <span className="text-muted">In view:</span>
          <IconUsers size={13} />
          <span className="font-semibold">
            {people} {people === 1 ? "person" : "people"} detected
          </span>
        </div>
      </div>
    </button>
  );
});

export default function Overview({ onSelect, notify }) {
  const [cands, setCands] = useState(null);
  const [slots, setSlots] = useState([]);

  useEffect(() => {
    api
      .sessions()
      .then((rows) => {
        const seen = new Set();
        const list = [];
        for (const r of rows) {
          if (!r.has_replay || r.status !== "completed" || r.source_type !== "file") continue;
          const key = r.video_name || r.video_id || r.id;
          if (seen.has(key)) continue;
          seen.add(key);
          list.push(r);
        }
        const rank = (r) => {
          const i = PREFERRED.findIndex((p) => (r.video_name || "").startsWith(p));
          return i < 0 ? PREFERRED.length : i;
        };
        list.sort((a, b) => rank(a) - rank(b));
        setCands(list);
      })
      .catch((e) => {
        setCands([]);
        if (notify) notify(e.message, "error");
      });
  }, [notify]);

  useEffect(() => {
    if (!cands) return;
    setSlots(pickDefaults(cands, 4));
  }, [cands]);

  const handleSelect = useCallback((sid) => {
    if (onSelect) onSelect(sid);
  }, [onSelect]);

  if (cands && !cands.length) return null;

  return (
    <Card
      title="Overview"
      sub="All clips in this view, looping. Each follows its own clock. Select one for the large player. Counts are approximate; far people are often missed."
    >
      {!cands ? (
        <div className="flex items-center justify-center gap-2 py-12 text-muted text-[13px]">
          <IconSpinner size={14} /> Loading cameras…
        </div>
      ) : (
        <div className="grid gap-4 grid-cols-1 sm:grid-cols-2 xl:grid-cols-4">
          {slots.map((sid) => {
            const cand = cands.find((c) => c.id === sid);
            return (
              <OverviewTile
                key={sid}
                sid={sid}
                cand={cand}
                onSelect={handleSelect}
              />
            );
          })}
        </div>
      )}
    </Card>
  );
}
