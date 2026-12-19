"""Overlay drawing for annotated video (boxes, labels, zones, gate line)."""
from __future__ import annotations

import cv2
import numpy as np

from .zones import PixelZones

FONT = cv2.FONT_HERSHEY_SIMPLEX

# BGR colours - identical to the dashboard chart palette (validated for colour-blind safety)
BLUE, AQUA, AMBER, RED = (214, 120, 42), (122, 175, 27), (0, 161, 237), (72, 73, 227)
ORANGE, VIOLET, GREY = (52, 104, 235), (214, 80, 98), (193, 178, 167)
ACT_COL = {"sitting": BLUE, "standing": AQUA, "walking": AMBER, "idle": RED}
DESK_COL = {"present": BLUE, "away": GREY, "idle": RED, "unknown": GREY}
VEH_COL = {"Car": BLUE, "Motorcycle": ORANGE, "Bus": AQUA, "Truck": AMBER, "Plate": VIOLET}
DARK_TEXT = {AMBER, GREY}   # light fills take dark label text
FREE, OCCUPIED = (12, 163, 12), (59, 59, 208)
GATE = (255, 255, 255)
SKELETON = ((5, 6), (5, 7), (7, 9), (6, 8), (8, 10), (5, 11), (6, 12), (11, 12), (11, 13), (13, 15),
            (12, 14), (14, 16), (0, 5), (0, 6))


def _scale(img) -> float:
    return float(np.clip(img.shape[1] / 1500.0, 0.38, 0.75))


def label(img, text: str, x: int, y: int, bg, fg=(255, 255, 255), scale: float | None = None, above=True):
    s = scale or _scale(img)
    th = max(1, int(round(s * 2)))
    (tw, tht), base = cv2.getTextSize(text, FONT, s, th)
    pad = max(2, int(4 * s))
    h_box = tht + base + 2 * pad
    x = int(np.clip(x, 0, max(0, img.shape[1] - tw - 2 * pad)))
    y0 = y - h_box if above else y
    if y0 < 0:
        y0 = y if above else 0
    y0 = int(np.clip(y0, 0, max(0, img.shape[0] - h_box)))
    cv2.rectangle(img, (x, y0), (x + tw + 2 * pad, y0 + h_box), bg, -1)
    cv2.putText(img, text, (x + pad, y0 + pad + tht), FONT, s, fg, th, cv2.LINE_AA)
    return h_box


def _fill_polys(img, polys_cols, alpha=0.16):
    if not polys_cols:
        return
    overlay = img.copy()
    for pts, col in polys_cols:
        cv2.fillPoly(overlay, [np.round(pts).astype(np.int32)], col)
    cv2.addWeighted(overlay, alpha, img, 1 - alpha, 0, img)


def _dashed_poly(img, pts, col, thick=2, dash=12):
    p = np.round(pts).astype(np.int32)
    n = len(p)
    for i in range(n):
        a, b = p[i].astype(float), p[(i + 1) % n].astype(float)
        L = np.linalg.norm(b - a)
        if L < 1:
            continue
        steps = max(1, int(L // dash))
        for k in range(0, steps, 2):
            s0 = a + (b - a) * (k / steps)
            s1 = a + (b - a) * (min(k + 1, steps) / steps)
            cv2.line(img, tuple(s0.astype(int)), tuple(s1.astype(int)), col, thick, cv2.LINE_AA)


def osd(img, title: str, clock: str):
    """CCTV-style on-screen display (camera title + clock)."""
    s = _scale(img) * 0.95
    label(img, title, 8, 8, (30, 30, 30), (230, 230, 230), s, above=False)
    (tw, _), _ = cv2.getTextSize(clock, FONT, s, max(1, int(round(s * 2))))
    label(img, clock, img.shape[1] - tw - 20, 8, (30, 30, 30), (230, 230, 230), s, above=False)


def draw_employee(img, people: list[dict], desks: list[dict], zones: PixelZones, show_skeleton=True):
    th = max(1, int(round(img.shape[1] / 640)))
    desk_state = {d["id"]: d for d in desks}
    fills = []
    idle_desks = {p["zone"] for p in people if p["activity"] == "idle" and p.get("zone")}
    for w in zones.workstations:
        d = desk_state.get(w.id, {})
        st = d.get("state", "unknown")
        if st == "present" and w.name in idle_desks:
            st = "idle"
        fills.append((w.pts, DESK_COL[st]))
    for rz in zones.restricted:
        fills.append((rz.pts, (60, 60, 220)))
    _fill_polys(img, fills)
    for w in zones.workstations:
        d = desk_state.get(w.id, {})
        st = d.get("state", "unknown")
        if st == "present" and w.name in idle_desks:
            st = "idle"
        _dashed_poly(img, w.pts, DESK_COL[st], th)
        txt = {"present": "Present", "away": "Away", "idle": "Present · Idle", "unknown": "—"}[st]
        x, y = int(w.pts[:, 0].min()), int(w.pts[:, 1].max())
        col = DESK_COL[st]
        label(img, f"{w.name} · {txt}", x + 2, y - 2, col, (20, 20, 20) if col in DARK_TEXT else (255, 255, 255))
    for rz in zones.restricted:
        cv2.polylines(img, [np.round(rz.pts).astype(np.int32)], True, (60, 60, 220), th + 1, cv2.LINE_AA)
        x, y = int(rz.pts[:, 0].min()), int(rz.pts[:, 1].min())
        label(img, f"RESTRICTED · {rz.name}", x + 2, y + 2, (60, 60, 220), above=False)

    for p in people:
        col = ACT_COL[p["activity"]]
        x1, y1, x2, y2 = [int(v) for v in p["box"]]
        k = p.get("kpts")
        if show_skeleton and k is not None:
            for a, b in SKELETON:
                if k[a, 2] > 0.35 and k[b, 2] > 0.35:
                    cv2.line(img, (int(k[a, 0]), int(k[a, 1])), (int(k[b, 0]), int(k[b, 1])),
                             (235, 235, 235), max(1, th - 1), cv2.LINE_AA)
            for i in range(5, 17):
                if k[i, 2] > 0.35:
                    cv2.circle(img, (int(k[i, 0]), int(k[i, 1])), max(2, th + 1), col, -1, cv2.LINE_AA)
        cv2.rectangle(img, (x1, y1), (x2, y2), col, th + 1, cv2.LINE_AA)
        name = {"sitting": "Sitting", "standing": "Standing", "walking": "Walking", "idle": "Idle"}[p["activity"]]
        who = p.get("label") or f"Person {p['id']}"
        label(img, f"{who} · {name}", x1, y1, col, (255, 255, 255) if p["activity"] != "walking" else (20, 20, 20))


def draw_parking(img, vehicles: list[dict], slots: list[dict], zones: PixelZones, flash=None, t=0.0):
    th = max(1, int(round(img.shape[1] / 640)))
    occ = {s["id"]: s for s in slots}
    _fill_polys(img, [(sz.pts, OCCUPIED if occ.get(sz.id, {}).get("occupied") else FREE) for sz in zones.slots], 0.18)
    for sz in zones.slots:
        st = occ.get(sz.id, {})
        col = OCCUPIED if st.get("occupied") else FREE
        cv2.polylines(img, [np.round(sz.pts).astype(np.int32)], True, col, th, cv2.LINE_AA)
        x, y = int(sz.pts[:, 0].min()), int(sz.pts[:, 1].max())
        label(img, f"{sz.name}{'' if st.get('occupied') else ' · Free'}", x + 2, y - 2, col,
              (255, 255, 255) if st.get("occupied") else (20, 20, 20), _scale(img) * 0.8)
    g = zones.gate
    if g is not None:
        col = GATE
        if flash and t - flash[0] < 0.8:
            col = BLUE if flash[1] == "entry" else ORANGE   # same colours as the Entries / Exits chart
        p1, p2 = tuple(g.p1.astype(int)), tuple(g.p2.astype(int))
        cv2.line(img, p1, p2, (40, 40, 40), th + 4, cv2.LINE_AA)      # dark outline: visible on bright scenes
        cv2.line(img, p1, p2, col, th + 2 if col != GATE else th + 1, cv2.LINE_AA)
        # arrow showing the entry direction (towards the positive side)
        mid = (g.p1 + g.p2) / 2
        d = g.p2 - g.p1
        n = np.array([-d[1], d[0]], np.float32)
        n = n / (np.linalg.norm(n) + 1e-6)
        if g.invert:
            n = -n
        L = max(25.0, img.shape[0] * 0.06)
        a, b = mid - n * L * 0.6, mid + n * L * 0.6
        cv2.arrowedLine(img, tuple(a.astype(int)), tuple(b.astype(int)), col, th + 1, cv2.LINE_AA, tipLength=0.35)
        label(img, "GATE · ENTRY", int(b[0]) + 6, int(b[1]) + 4, col, (20, 20, 20), _scale(img) * 0.8)
    for v in vehicles:
        col = VEH_COL.get(v["type"], (200, 200, 200))
        x1, y1, x2, y2 = [int(c) for c in v["box"]]
        cv2.rectangle(img, (x1, y1), (x2, y2), col, th + 1, cv2.LINE_AA)
        pb = v.get("plate_box")
        if pb is not None:
            cv2.rectangle(img, (int(pb[0]), int(pb[1])), (int(pb[2]), int(pb[3])), (0, 230, 255), th, cv2.LINE_AA)
        txt = f"{v['type']} #{v['id']}" + (f" · {v['plate']}" if v.get("plate") else "")
        label(img, txt, x1, y1, col, (20, 20, 20) if col in DARK_TEXT else (255, 255, 255))
