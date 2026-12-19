"""Camera wall: compact per-frame data so saved sessions can play side by side in the browser.

Each line of a session's states.jsonl belongs to the same frame of its result video,
so the browser maps video time -> frame index -> these columns.
"""
from __future__ import annotations

import json
from pathlib import Path

WALL_NAME = "wall.json"
VERSION = 2


def wall_data(session_dir: Path, row: dict) -> dict | None:
    states = session_dir / "states.jsonl"
    if not states.exists():
        return None
    cache = session_dir / WALL_NAME
    if cache.exists() and cache.stat().st_mtime >= states.stat().st_mtime:
        try:
            data = json.loads(cache.read_text(encoding="utf-8"))
            if data.get("v") == VERSION and data.get("id") == row["id"]:
                return data
        except (OSError, ValueError):
            pass
    data = _build(states, row)
    try:
        cache.write_text(json.dumps(data, separators=(",", ":")), encoding="utf-8")
    except OSError:
        pass
    return data


def _build(states: Path, row: dict) -> dict:
    module = row.get("module") or "employee"
    cols: dict[str, list] = {"c": []}
    if module == "employee":
        cols.update({"p": [], "dp": [], "i": [], "w": [], "a": []})
    else:
        cols.update({"iv": [], "en": [], "ex": [], "oc": [], "pl": []})
    events, plates = [], []
    desks_total = slots_total = 0
    names: list[str] = []
    last_plate_key = None
    with open(states, encoding="utf-8") as f:
        for i, line in enumerate(f):
            try:
                m = json.loads(line)
            except ValueError:
                continue
            k = m.get("kpis") or {}
            cols["c"].append(m.get("clock", ""))
            if module == "employee":
                counts = k.get("counts") or {}
                desks_total = k.get("desks_total") or desks_total
                cols["p"].append(k.get("people", 0))
                cols["dp"].append(k.get("desks_present", 0))
                cols["i"].append(counts.get("idle", 0))
                cols["w"].append(counts.get("walking", 0))
                a = k.get("active_pct")
                cols["a"].append(round(a) if a is not None else None)
                if m.get("employees") and not names:
                    names = [e["name"] for e in m["employees"]]
            else:
                slots_total = k.get("slots_total") or slots_total
                cols["iv"].append(k.get("in_view", 0))
                cols["en"].append(k.get("entries", 0))
                cols["ex"].append(k.get("exits", 0))
                cols["oc"].append(k.get("slots_occupied", 0))
                cols["pl"].append(k.get("plates_read", 0))
                recs = [r for r in (m.get("records") or []) if r.get("plate")]
                if recs:
                    r = max(recs, key=lambda r: r.get("t", 0))
                    key = (r["key"], r["plate"])
                    if key != last_plate_key:
                        last_plate_key = key
                        plates.append([i, r["plate"], r.get("event"), r.get("vehicle_type"), r.get("clock"),
                                       r.get("plate_url")])
            for e in m.get("events") or []:
                if e.get("category") == "system":
                    continue
                events.append([i, e.get("clock", ""), e.get("level", "info"), e.get("message", ""), e.get("type", "")])
    n = len(cols["c"])
    return {
        "v": VERSION, "id": row["id"], "module": module, "name": row.get("video_name") or "Camera",
        "fps": float(row.get("fps") or 10.0), "frames": n, "desks_total": desks_total,
        "slots_total": slots_total, "employees": names, "events": events, "plates": plates, "cols": cols,
    }
