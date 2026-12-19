import { useCallback, useEffect, useLayoutEffect, useRef, useState } from "react";
import { api } from "../api.js";
import { Modal } from "./ui.jsx";
import { IconSwap, IconTrash } from "./Icons.jsx";

const TYPES = {
  workstations: { label: "Workstation", color: "#2dd4bf", prefix: "Desk", module: "employee" },
  restricted: { label: "Restricted area", color: "#ef4444", prefix: "Area", module: "employee" },
  slots: { label: "Parking slot", color: "#22c55e", prefix: "S", module: "parking" },
  gate: { label: "Gate line", color: "#facc15", module: "parking" },
};
const HELP = {
  workstations: "Click around each desk / chair area (or counter) to outline it. Close the shape by clicking the first point or pressing Enter.",
  restricted: "Outline an area where staff entry should raise an alert (vault, server room…).",
  slots: "Outline each parking bay. A bay is occupied when a vehicle covers at least 40% of it.",
  gate: "Click two points across the entrance. Vehicles crossing in the arrow direction are entries, the other way exits.",
};

let uid = 0;
const newId = (p) => `${p}${Date.now().toString(36)}${(uid++).toString(36)}`;

export default function ZoneEditor({ module, zonesKey, imageUrl, onClose, onSaved, notify }) {
  const [zones, setZones] = useState(null);
  const [tool, setTool] = useState(module === "employee" ? "workstations" : "slots");
  const [draft, setDraft] = useState([]);
  const [hover, setHover] = useState(null);
  const [size, setSize] = useState({ w: 0, h: 0 });
  const [saving, setSaving] = useState(false);
  const wrapRef = useRef(null);
  const imgRef = useRef(null);

  const [roster, setRoster] = useState(null);
  useEffect(() => {
    api
      .zones(zonesKey)
      .then(setZones)
      .catch(() => setZones({ workstations: [], restricted: [], slots: [], gates: [] }));
    api
      .employees()
      .then(setRoster)
      .catch(() => setRoster([]));
  }, [zonesKey, notify]);
  const assign = (zid, eid) =>
    setZones((z) => ({
      ...z,
      workstations: z.workstations.map((w) => {
        if (w.id === zid) {
          const nw = { ...w };
          if (eid) nw.employee_id = eid;
          else delete nw.employee_id;
          return nw;
        }
        // one employee per workstation
        return eid && eid !== "none" && w.employee_id === eid ? (({ employee_id, ...rest }) => rest)(w) : w;
      }),
    }));

  const measure = useCallback(() => {
    const img = imgRef.current;
    if (img) setSize({ w: img.clientWidth, h: img.clientHeight });
  }, []);
  useLayoutEffect(() => {
    measure();
    const ro = new ResizeObserver(measure);
    if (imgRef.current) ro.observe(imgRef.current);
    return () => ro.disconnect();
  }, [measure, zones]);

  const toNorm = (e) => {
    const r = imgRef.current.getBoundingClientRect();
    return [Math.min(1, Math.max(0, (e.clientX - r.left) / r.width)), Math.min(1, Math.max(0, (e.clientY - r.top) / r.height))];
  };

  const finishPolygon = useCallback(
    (raw) => {
      // drop near-duplicate points (a double-click also fires two clicks)
      const pts = raw.filter((p, i) => i === 0 || Math.hypot(p[0] - raw[i - 1][0], p[1] - raw[i - 1][1]) > 0.004);
      if (pts.length < 3) return;
      setZones((z) => {
        const list = z[tool] || [];
        const name = `${TYPES[tool].prefix} ${list.length + 1}`;
        return { ...z, [tool]: [...list, { id: newId(tool[0]), name, points: pts }] };
      });
      setDraft([]);
    },
    [tool]
  );

  const onClick = (e) => {
    if (!zones) return;
    const p = toNorm(e);
    if (tool === "gate") {
      if (draft.length === 0) setDraft([p]);
      else {
        setZones((z) => ({ ...z, gate: { p1: draft[0], p2: p, invert: false } }));
        setDraft([]);
      }
      return;
    }
    if (draft.length >= 3) {
      const [fx, fy] = draft[0];
      if (Math.hypot((fx - p[0]) * size.w, (fy - p[1]) * size.h) < 12) {
        finishPolygon(draft);
        return;
      }
    }
    setDraft((d) => [...d, p]);
  };

  useEffect(() => {
    const onKey = (e) => {
      if (e.key === "Enter") finishPolygon(draft);
      else if (e.key === "Backspace" && draft.length) {
        e.preventDefault();
        setDraft((d) => d.slice(0, -1));
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [draft, finishPolygon]);

  const save = async () => {
    setSaving(true);
    try {
      const saved = await api.saveZones(zonesKey, zones);
      notify("Zones saved. They are used the next time you press Start.", "success");
      onSaved && onSaved(saved);
      onClose();
    } catch (e) {
      notify(e.message, "error");
    } finally {
      setSaving(false);
    }
  };

  const px = (p) => [p[0] * size.w, p[1] * size.h];
  const tools = Object.entries(TYPES).filter(([, v]) => v.module === module);
  const rename = (type, id, name) =>
    setZones((z) => ({ ...z, [type]: z[type].map((it) => (it.id === id ? { ...it, name } : it)) }));
  const remove = (type, id) => setZones((z) => ({ ...z, [type]: z[type].filter((it) => it.id !== id) }));

  const gate = zones && zones.gate;
  let arrow = null;
  if (gate && size.w) {
    const [x1, y1] = px(gate.p1);
    const [x2, y2] = px(gate.p2);
    const mx = (x1 + x2) / 2;
    const my = (y1 + y2) / 2;
    let nx = -(y2 - y1);
    let ny = x2 - x1;
    const L = Math.hypot(nx, ny) || 1;
    nx /= L;
    ny /= L;
    if (gate.invert) {
      nx = -nx;
      ny = -ny;
    }
    arrow = { x1, y1, x2, y2, ax: mx - nx * 22, ay: my - ny * 22, bx: mx + nx * 22, by: my + ny * 22 };
  }

  return (
    <Modal
      title="Zone editor"
      onClose={onClose}
      width="max-w-6xl"
      footer={
        <>
          <span className="text-[12px] text-muted mr-auto self-center">
            Zones are saved per video{zonesKey === "webcam" ? " (this layout is used for the webcam)" : ""}.
          </span>
          <button className="btn" onClick={onClose}>
            Cancel
          </button>
          <button className="btn btn-primary" onClick={save} disabled={!zones || saving}>
            {saving ? "Saving…" : "Save zones"}
          </button>
        </>
      }
    >
      <div className="flex gap-4">
        <div className="flex-1 min-w-0">
          <div className="flex flex-wrap gap-2 mb-3">
            {tools.map(([k, v]) => (
              <button
                key={k}
                className={`btn btn-sm ${tool === k ? "btn-primary" : ""}`}
                onClick={() => {
                  setTool(k);
                  setDraft([]);
                }}
              >
                <span className="w-2.5 h-2.5 rounded-sm" style={{ background: v.color }} />
                {v.label}
              </button>
            ))}
            {draft.length > 0 && (
              <>
                {tool !== "gate" && (
                  <button className="btn btn-sm" disabled={draft.length < 3} onClick={() => finishPolygon(draft)}>
                    Finish shape
                  </button>
                )}
                <button className="btn btn-sm" onClick={() => setDraft([])}>
                  Cancel drawing
                </button>
              </>
            )}
          </div>
          <p className="text-[12px] text-muted mb-2">{HELP[tool]}</p>
          <div ref={wrapRef} className="relative inline-block max-w-full select-none">
            {imageUrl ? (
              <img
                ref={imgRef}
                src={imageUrl}
                alt="Frame"
                onLoad={measure}
                className="block max-w-full max-h-[62vh] rounded-lg"
                draggable={false}
              />
            ) : (
              <div className="w-[720px] h-[405px] bg-black rounded-lg flex items-center justify-center text-muted">No frame available</div>
            )}
            {zones && size.w > 0 && (
              <svg
                className="absolute inset-0 cursor-crosshair"
                width={size.w}
                height={size.h}
                onClick={onClick}
                onMouseMove={(e) => setHover(toNorm(e))}
                onMouseLeave={() => setHover(null)}
                onDoubleClick={(e) => {
                  e.preventDefault();
                  finishPolygon(draft);
                }}
              >
                {["workstations", "restricted", "slots"].map((type) =>
                  (zones[type] || []).map((z) => {
                    const pts = z.points.map(px);
                    const cx = pts.reduce((a, p) => a + p[0], 0) / pts.length;
                    const cy = pts.reduce((a, p) => a + p[1], 0) / pts.length;
                    const faded = TYPES[type].module !== module;
                    return (
                      <g key={z.id} opacity={faded ? 0.35 : 1}>
                        <polygon
                          points={pts.map((p) => p.join(",")).join(" ")}
                          fill={TYPES[type].color}
                          fillOpacity="0.18"
                          stroke={TYPES[type].color}
                          strokeWidth="2"
                        />
                        <text x={cx} y={cy} textAnchor="middle" dominantBaseline="middle" fontSize="13" fontWeight="600" fill="#fff" stroke="#000" strokeWidth="3" paintOrder="stroke">
                          {z.name}
                        </text>
                      </g>
                    );
                  })
                )}
                {arrow && (
                  <g>
                    <line x1={arrow.x1} y1={arrow.y1} x2={arrow.x2} y2={arrow.y2} stroke="#facc15" strokeWidth="3" />
                    <defs>
                      <marker id="arrowhead" markerWidth="8" markerHeight="8" refX="4" refY="4" orient="auto">
                        <path d="M0,0 L8,4 L0,8 z" fill="#facc15" />
                      </marker>
                    </defs>
                    <line x1={arrow.ax} y1={arrow.ay} x2={arrow.bx} y2={arrow.by} stroke="#facc15" strokeWidth="2.5" markerEnd="url(#arrowhead)" />
                    <text x={arrow.bx + 8} y={arrow.by + 4} fontSize="12" fontWeight="700" fill="#facc15" stroke="#000" strokeWidth="3" paintOrder="stroke">
                      ENTRY
                    </text>
                  </g>
                )}
                {draft.length > 0 && (
                  <g>
                    <polyline
                      points={[...draft, ...(hover ? [hover] : [])].map((p) => px(p).join(",")).join(" ")}
                      fill="none"
                      stroke={TYPES[tool].color}
                      strokeWidth="2"
                      strokeDasharray="6 4"
                    />
                    {draft.map((p, i) => {
                      const [x, y] = px(p);
                      return <circle key={i} cx={x} cy={y} r={i === 0 ? 6 : 4} fill={i === 0 ? "#fff" : TYPES[tool].color} stroke="#000" />;
                    })}
                  </g>
                )}
              </svg>
            )}
          </div>
        </div>
        <aside className="w-72 shrink-0 space-y-4">
          {!zones ? (
            <div className="text-[13px] text-muted">Loading…</div>
          ) : (
            tools.map(([type, v]) =>
              type === "gate" ? (
                <div key={type}>
                  <div className="card-title mb-2">Gate line</div>
                  {zones.gate ? (
                    <div className="flex gap-2">
                      <button className="btn btn-sm flex-1" onClick={() => setZones((z) => ({ ...z, gate: { ...z.gate, invert: !z.gate.invert } }))}>
                        <IconSwap size={13} /> Swap entry / exit
                      </button>
                      <button className="btn btn-sm" onClick={() => setZones((z) => ({ ...z, gate: null }))} aria-label="Delete gate line">
                        <IconTrash size={13} />
                      </button>
                    </div>
                  ) : (
                    <div className="text-[12px] text-muted">Not drawn — a default line across the frame will be used.</div>
                  )}
                </div>
              ) : (
                <div key={type}>
                  <div className="card-title mb-2">
                    {v.label}s ({(zones[type] || []).length})
                  </div>
                  <div className="space-y-2 max-h-72 overflow-auto pr-1">
                    {(zones[type] || []).map((z) => (
                      <div key={z.id} className={type === "workstations" ? "rounded-lg border border-line-soft p-1.5 space-y-1.5" : ""}>
                        <div className="flex gap-1.5">
                          <input className="input flex-1 h-8" value={z.name} maxLength={40} onChange={(e) => rename(type, z.id, e.target.value)} />
                          <button className="btn btn-sm h-8" onClick={() => remove(type, z.id)} aria-label="Delete zone">
                            <IconTrash size={13} />
                          </button>
                        </div>
                        {type === "workstations" && roster && (
                          <select
                            className="input w-full h-8 text-[12.5px]"
                            value={z.employee_id || ""}
                            onChange={(e) => assign(z.id, e.target.value)}
                            aria-label={`Employee at ${z.name}`}
                          >
                            <option value="">Auto-assign employee</option>
                            {roster.map((p) => (
                              <option key={p.id} value={p.id}>
                                {p.name}
                                {p.role ? ` · ${p.role}` : ""}
                              </option>
                            ))}
                            <option value="none">No employee</option>
                          </select>
                        )}
                      </div>
                    ))}
                    {!(zones[type] || []).length && <div className="text-[12px] text-muted">None yet.</div>}
                  </div>
                </div>
              )
            )
          )}
          {zones && (
            <button
              className="btn btn-sm w-full justify-center"
              onClick={() =>
                setZones((z) =>
                  module === "employee" ? { ...z, workstations: [], restricted: [] } : { ...z, slots: [], gate: null }
                )
              }
            >
              <IconTrash size={13} /> Clear all {module === "employee" ? "employee" : "parking"} zones
            </button>
          )}
        </aside>
      </div>
    </Modal>
  );
}
