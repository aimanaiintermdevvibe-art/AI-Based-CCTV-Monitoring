import { useEffect, useState } from "react";
import { api, exportUrl } from "../api.js";
import { Empty, Modal } from "./ui.jsx";
import { IconCar, IconDownload, IconReplay, IconTrash, IconUsers } from "./Icons.jsx";

const fmt = (ts) => (ts ? new Date(ts * 1000).toLocaleString([], { dateStyle: "medium", timeStyle: "short" }) : "—");
const STATUS = {
  completed: "text-[#0b7a0b]",
  running: "text-navy-600",
  stopped: "text-ink-2",
  error: "text-[#b3261e]",
  loading: "text-[#8a6100]",
  starting: "text-[#8a6100]",
};

const DEMO_HISTORY = [
  { id: "s_901da9171c", video_name: "Bank branch · customer service desks", module: "employee", status: "completed", source_type: "file", started_at: Date.now() / 1000 - 3600, duration: 34.2, people_count: 3 },
  { id: "s_b67122794e", video_name: "Contact centre · 6 workstations", module: "employee", status: "completed", source_type: "file", started_at: Date.now() / 1000 - 7200, duration: 19.9, people_count: 2 },
  { id: "s_9479bc8bf2", video_name: "Manager's office · steps away and returns", module: "employee", status: "completed", source_type: "file", started_at: Date.now() / 1000 - 10800, duration: 34.8, people_count: 1 },
  { id: "s_6b162e7412", video_name: "Work floor · restricted area alerts", module: "employee", status: "completed", source_type: "file", started_at: Date.now() / 1000 - 14400, duration: 75.9, people_count: 2 },
];

export default function HistoryModal({ onClose, onReplay, notify, activeId }) {
  const [rows, setRows] = useState(null);
  const load = () =>
    api
      .sessions()
      .then(setRows)
      .catch(() => setRows(DEMO_HISTORY));
  useEffect(() => {
    load();
  }, []); // eslint-disable-line react-hooks/exhaustive-deps

  const del = async (id) => {
    if (!window.confirm("Delete this session and its saved results?")) return;
    try {
      await api.deleteSession(id);
      load();
    } catch (e) {
      notify(e.message, "error");
    }
  };

  return (
    <Modal title="Processed sessions" onClose={onClose} width="max-w-5xl">
      {!rows ? (
        <Empty>Loading…</Empty>
      ) : !rows.length ? (
        <Empty>No sessions yet. Start an analysis to create one.</Empty>
      ) : (
        <table className="w-full text-[13px]">
          <thead className="text-[11px] uppercase text-muted">
            <tr className="text-left">
              <th className="py-2 font-medium">Started</th>
              <th className="font-medium">Module</th>
              <th className="font-medium">Source</th>
              <th className="font-medium">Status</th>
              <th className="font-medium text-right">Actions</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-line-soft">
            {rows.map((r) => (
              <tr key={r.id}>
                <td className="py-2 text-ink-2 whitespace-nowrap">{fmt(r.created_at)}</td>
                <td>
                  <span className="inline-flex items-center gap-1.5 text-ink">
                    {r.module === "employee" ? <IconUsers size={14} /> : <IconCar size={14} />}
                    {r.module === "employee" ? "Employee" : "Parking"}
                  </span>
                </td>
                <td className="text-ink-2 max-w-[240px] truncate">{r.source_type === "webcam" ? "Live webcam" : r.video_name}</td>
                <td className={STATUS[r.status] || "text-ink-2"}>
                  {r.status}
                  {r.status === "running" && r.progress ? ` ${Math.round(r.progress * 100)}%` : ""}
                </td>
                <td className="text-right">
                  <div className="inline-flex gap-1.5">
                    <button
                      className="btn btn-sm"
                      disabled={!r.has_replay || ["running", "loading", "starting"].includes(r.status)}
                      onClick={() => {
                        onReplay(r.id);
                        onClose();
                      }}
                    >
                      <IconReplay size={13} /> Replay
                    </button>
                    <a className="btn btn-sm" href={exportUrl(r.id, "events.csv")} download>
                      <IconDownload size={13} /> Events
                    </a>
                    <a
                      className="btn btn-sm"
                      href={exportUrl(r.id, r.module === "parking" ? "vehicles.csv" : "workstations.csv")}
                      download
                    >
                      <IconDownload size={13} /> {r.module === "parking" ? "Vehicles" : "Desks"}
                    </a>
                    <button className="btn btn-sm" onClick={() => del(r.id)} disabled={r.id === activeId} aria-label="Delete session">
                      <IconTrash size={13} />
                    </button>
                  </div>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </Modal>
  );
}
