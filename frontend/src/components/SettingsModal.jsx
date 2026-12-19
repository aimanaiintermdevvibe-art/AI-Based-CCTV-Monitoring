import { useState } from "react";
import { Modal } from "./ui.jsx";

const FIELDS = {
  common: [
    { key: "analysis_fps", label: "Analysis rate", unit: "frames / s", type: "number", min: 2, max: 15, step: 1,
      help: "Frames analysed per second. Lower values are faster on slow computers." },
    { key: "realtime", label: "Play uploaded videos at real speed", type: "toggle",
      help: "Off = process as fast as the computer allows." },
    { key: "record_start", label: "Recording start time", type: "time",
      help: "Clock time of the first frame of an uploaded video (used for timestamps). Empty = now." },
  ],
  employee: [
    { key: "idle_seconds", label: "Idle after", unit: "seconds", type: "number", min: 5, max: 80, step: 1,
      help: "A person with no significant movement for this long is marked Idle." },
    { key: "away_after", label: "Away after", unit: "seconds", type: "number", min: 2, max: 600, step: 1,
      help: "A workstation empty for this long is marked Away." },
    { key: "present_after", label: "Present after", unit: "seconds", type: "number", min: 1, max: 30, step: 1,
      help: "A workstation occupied for this long is marked Present." },
    { key: "walk_speed", label: "Walking sensitivity", unit: "body heights / s", type: "number", min: 0.15, max: 1, step: 0.01,
      help: "Movement speed above which a person counts as Walking." },
    { key: "hidden_legs", label: "When legs are hidden (outside workstations)", type: "select",
      options: [["auto", "Automatic"], ["sitting", "Sitting (desks)"], ["standing", "Standing (counters)"]],
      help: "Inside a workstation zone hidden legs always mean Sitting. Automatic: Standing when workstations are drawn (e.g. customers at a counter), otherwise Sitting." },
    { key: "person_conf", label: "Person detection confidence", type: "number", min: 0.2, max: 0.8, step: 0.05 },
  ],
  parking: [
    { key: "plate_region", label: "Number plate format", type: "select",
      options: [["PK", "Pakistan (recommended)"], ["GENERIC", "Generic / international"]] },
    { key: "slot_overlap", label: "Slot occupied when covered by", unit: "fraction", type: "number", min: 0.1, max: 0.9, step: 0.05 },
    { key: "capacity", label: "Parking capacity", unit: "vehicles", type: "number", min: 0, max: 5000, step: 1,
      help: "Used for occupancy when no parking slots are drawn (0 = not set)." },
    { key: "vehicle_conf", label: "Vehicle detection confidence", type: "number", min: 0.2, max: 0.8, step: 0.05 },
  ],
};

export default function SettingsModal({ module, settings, defaults, onSave, onClose }) {
  const [s, setS] = useState({ ...defaults, ...settings });
  const set = (k, v) => setS((x) => ({ ...x, [k]: v }));
  const render = (f) => (
    <div key={f.key} className="grid grid-cols-[1fr_180px] gap-3 items-start py-2 border-b border-line-soft">
      <div>
        <div className="text-[13px] text-ink">{f.label}</div>
        {f.help && <div className="text-[12px] text-muted mt-0.5">{f.help}</div>}
      </div>
      <div className="flex items-center gap-2">
        {f.type === "toggle" ? (
          <button
            className={`w-11 h-6 rounded-full transition-colors relative ${s[f.key] ? "bg-navy-600" : "bg-[#cfd7e2]"}`}
            onClick={() => set(f.key, !s[f.key])}
            aria-pressed={!!s[f.key]}
          >
            <span className={`absolute top-0.5 w-5 h-5 rounded-full bg-white transition-all ${s[f.key] ? "left-5.5" : "left-0.5"}`} />
          </button>
        ) : f.type === "select" ? (
          <select className="input w-full" value={s[f.key]} onChange={(e) => set(f.key, e.target.value)}>
            {f.options.map(([v, l]) => (
              <option key={v} value={v}>
                {l}
              </option>
            ))}
          </select>
        ) : f.type === "time" ? (
          <input className="input w-full" type="time" value={s[f.key] || ""} onChange={(e) => set(f.key, e.target.value || null)} />
        ) : (
          <>
            <input
              className="input w-24"
              type="number"
              min={f.min}
              max={f.max}
              step={f.step}
              value={s[f.key] ?? ""}
              onChange={(e) => set(f.key, e.target.value === "" ? "" : Number(e.target.value))}
            />
            {f.unit && <span className="text-[12px] text-muted">{f.unit}</span>}
          </>
        )}
      </div>
    </div>
  );
  const clean = () => {
    const out = { ...s };
    for (const group of Object.values(FIELDS))
      for (const f of group)
        if (f.type === "number") {
          let v = Number(out[f.key]);
          if (Number.isNaN(v) || out[f.key] === "") v = defaults[f.key];
          out[f.key] = Math.min(f.max, Math.max(f.min, v));
        }
    return out;
  };
  return (
    <Modal
      title="Settings"
      onClose={onClose}
      footer={
        <>
          <button className="btn mr-auto" onClick={() => setS({ ...defaults })}>
            Reset to defaults
          </button>
          <button className="btn" onClick={onClose}>
            Cancel
          </button>
          <button
            className="btn btn-primary"
            onClick={() => {
              onSave(clean());
              onClose();
            }}
          >
            Save
          </button>
        </>
      }
    >
      <div className="card-title mb-1">General</div>
      {FIELDS.common.map(render)}
      <div className="card-title mt-5 mb-1">{module === "employee" ? "Employee monitoring" : "Parking monitoring"}</div>
      {FIELDS[module].map(render)}
      <p className="text-[12px] text-muted mt-4">Settings apply the next time you press Start.</p>
    </Modal>
  );
}
