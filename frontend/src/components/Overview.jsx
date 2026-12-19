import { useState } from "react";
import { Card } from "./ui.jsx";
import { IconUsers } from "./Icons.jsx";
import { DEMO_OVERVIEW } from "../demoData.js";

function OverviewTile({ item, selected, onSelect }) {
  const [hovered, setHovered] = useState(false);
  return (
    <button
      type="button"
      className={`card overflow-hidden flex flex-col text-left transition-shadow cursor-pointer ${selected ? "ring-2 ring-[#2a78d6]" : "hover:ring-2 hover:ring-[#2a78d6]/40"}`}
      onClick={() => onSelect(item.id)}
      onMouseEnter={() => setHovered(true)}
      onMouseLeave={() => setHovered(false)}
      title="Select this camera for detailed analysis"
    >
      <div className="relative w-full bg-[#0b1324]" style={{ aspectRatio: "16 / 9" }}>
        <img
          src={hovered || selected ? item.annotated : item.frame}
          alt={item.name}
          className="absolute inset-0 w-full h-full object-cover"
        />
        {(hovered || selected) && (
          <span className="absolute top-2 left-2 px-2 py-0.5 rounded bg-[#d03b3b] text-white text-[10.5px] font-semibold tracking-wider flex items-center gap-1.5">
            <span className="w-1.5 h-1.5 rounded-full bg-white animate-pulse" />
            LIVE
          </span>
        )}
      </div>
      <div className="px-3.5 pt-2.5 pb-3 grid gap-1">
        <div className="flex items-center justify-between gap-2 min-w-0">
          <span className="text-[13.5px] font-semibold text-ink truncate">
            {item.name}
          </span>
          <span className={`shrink-0 text-[10.5px] font-medium px-2 py-0.5 rounded-full border ${
            item.badge === "team recording"
              ? "border-[#d5e1f2] text-[#2a78d6] bg-[#eef4fb]"
              : "border-line text-ink-2 bg-[#f6f8fb]"
          }`}>
            {item.badge}
          </span>
        </div>
        <div className="flex items-center gap-1.5 text-[12.5px] text-[#2a78d6]">
          <span className="text-muted">In view:</span>
          <IconUsers size={13} />
          <span className="font-semibold">
            {item.people} {item.people === 1 ? "person" : "people"} detected
          </span>
        </div>
      </div>
    </button>
  );
}

export default function Overview({ onSelect }) {
  const [selectedId, setSelectedId] = useState(null);

  const handleSelect = (id) => {
    setSelectedId(id);
    if (onSelect) onSelect(id);
  };

  return (
    <Card
      title="Overview"
      sub="All clips in this view, looping. Each follows its own clock. Select one for the large player. Counts are approximate; far people are often missed."
    >
      <div className="grid gap-4 grid-cols-1 sm:grid-cols-2 xl:grid-cols-4">
        {DEMO_OVERVIEW.map((item) => (
          <OverviewTile
            key={item.id}
            item={item}
            selected={selectedId === item.id}
            onSelect={handleSelect}
          />
        ))}
      </div>
    </Card>
  );
}
