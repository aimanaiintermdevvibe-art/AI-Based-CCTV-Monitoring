import { useMemo, useState } from "react";
import { Card, Empty, STATUS } from "./ui.jsx";
import { IconAlert, IconDownload } from "./Icons.jsx";

const LEVEL = { alert: STATUS.critical, warning: STATUS.warning, info: "#8794a7" };

export default function EventLog({ events, exportHref, className = "", maxHeight = 300 }) {
  const [filter, setFilter] = useState("all");
  const alerts = events.filter((e) => e.level === "alert" || e.level === "warning").length;
  const list = useMemo(() => {
    const src = filter === "all" ? events : events.filter((e) => e.level === "alert" || e.level === "warning");
    return src.slice(-300).reverse();
  }, [events, filter]);

  return (
    <Card
      title="Events"
      className={className}
      right={
        <>
          <div className="seg">
            <button aria-pressed={filter === "all"} onClick={() => setFilter("all")}>
              All <span className="text-muted num">{events.length}</span>
            </button>
            <button aria-pressed={filter === "alerts"} onClick={() => setFilter("alerts")}>
              Alerts <span className="text-muted num">{alerts}</span>
            </button>
          </div>
          {exportHref && (
            <a className="btn btn-sm" href={exportHref} download title="Export CSV">
              <IconDownload size={13} /> CSV
            </a>
          )}
        </>
      }
    >
      {list.length === 0 ? (
        <Empty>No events yet</Empty>
      ) : (
        <ul className="overflow-auto pr-1 -mr-1 divide-y divide-line-soft" style={{ maxHeight }}>
          {list.map((e) => (
            <li key={e.id} className="py-2 flex items-start gap-3 text-[13px] fade-in">
              <span className="font-mono text-[12px] text-muted num shrink-0 pt-px">{e.clock}</span>
              {e.level === "alert" || e.level === "warning" ? (
                <IconAlert size={14} className="shrink-0 mt-0.5" style={{ color: LEVEL[e.level] }} />
              ) : (
                <span className="mt-1.5 inline-block w-1.5 h-1.5 rounded-full shrink-0" style={{ background: LEVEL.info }} />
              )}
              <span className="text-ink">{e.message}</span>
            </li>
          ))}
        </ul>
      )}
    </Card>
  );
}
