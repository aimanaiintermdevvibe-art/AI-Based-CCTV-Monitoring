"""Zone configuration (workstations, restricted areas, parking slots, gate line).

Zones are stored with normalised coordinates (0..1) so they work for any
resolution. One JSON file per video (or "webcam").
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field

import cv2
import numpy as np

from .config import ZONES_DIR

EMPTY_ZONES = {"workstations": [], "restricted": [], "slots": [], "gate": None}
_SAFE = re.compile(r"[^A-Za-z0-9_\-]")


def _path(key: str):
    return ZONES_DIR / f"{_SAFE.sub('_', key)}.json"


def _clean_polygons(items, prefix: str) -> list[dict]:
    out = []
    for i, z in enumerate(items or []):
        pts = [[float(min(max(p[0], 0.0), 1.0)), float(min(max(p[1], 0.0), 1.0))] for p in z.get("points", [])]
        if len(pts) < 3:
            continue
        item = {
            "id": str(z.get("id") or f"{prefix}{i + 1}"),
            "name": str(z.get("name") or f"{prefix.upper()}{i + 1}")[:40],
            "points": pts,
        }
        if z.get("employee_id"):   # workstation assigned to an employee (or "none")
            item["employee_id"] = str(z["employee_id"])[:24]
        out.append(item)
    return out


def validate(data: dict) -> dict:
    data = data or {}
    gate = data.get("gate")
    clean_gate = None
    if gate and gate.get("p1") and gate.get("p2"):
        p1 = [float(min(max(v, 0.0), 1.0)) for v in gate["p1"][:2]]
        p2 = [float(min(max(v, 0.0), 1.0)) for v in gate["p2"][:2]]
        if abs(p1[0] - p2[0]) + abs(p1[1] - p2[1]) > 0.01:
            clean_gate = {"p1": p1, "p2": p2, "invert": bool(gate.get("invert", False))}
    return {
        "workstations": _clean_polygons(data.get("workstations"), "desk"),
        "restricted": _clean_polygons(data.get("restricted"), "area"),
        "slots": _clean_polygons(data.get("slots"), "s"),
        "gate": clean_gate,
    }


def load(key: str) -> dict:
    p = _path(key)
    if p.exists():
        try:
            return validate(json.loads(p.read_text(encoding="utf-8")))
        except (ValueError, OSError):
            pass
    return json.loads(json.dumps(EMPTY_ZONES))


def save(key: str, data: dict) -> dict:
    clean = validate(data)
    _path(key).write_text(json.dumps(clean, indent=2), encoding="utf-8")
    return clean


# ---------------------------------------------------------------- pixel space
@dataclass
class PolyZone:
    id: str
    name: str
    pts: np.ndarray  # (N,2) float32 pixel coords
    mask: np.ndarray | None = None
    integral: np.ndarray | None = None
    area: float = 0.0
    scale: float = 1.0

    def contains(self, x: float, y: float) -> bool:
        return cv2.pointPolygonTest(self.pts, (float(x), float(y)), False) >= 0

    def build_mask(self, w: int, h: int, scale: float = 0.25) -> None:
        sw, sh = max(1, int(w * scale)), max(1, int(h * scale))
        m = np.zeros((sh, sw), np.uint8)
        cv2.fillPoly(m, [np.round(self.pts * scale).astype(np.int32)], 1)
        self.mask = m
        self.integral = cv2.integral(m)
        self.area = float(m.sum())
        self.scale = scale

    def box_coverage(self, x1: float, y1: float, x2: float, y2: float) -> float:
        """Fraction of the zone area covered by an axis-aligned box."""
        if self.integral is None or self.area <= 0:
            return 0.0
        s = self.scale
        h, w = self.mask.shape
        ix1 = int(np.clip(x1 * s, 0, w)); ix2 = int(np.clip(x2 * s, 0, w))
        iy1 = int(np.clip(y1 * s, 0, h)); iy2 = int(np.clip(y2 * s, 0, h))
        if ix2 <= ix1 or iy2 <= iy1:
            return 0.0
        I = self.integral
        inside = I[iy2, ix2] - I[iy1, ix2] - I[iy2, ix1] + I[iy1, ix1]
        return float(inside) / self.area


@dataclass
class GateLine:
    p1: np.ndarray
    p2: np.ndarray
    invert: bool = False

    def side(self, x: float, y: float) -> float:
        d = self.p2 - self.p1
        return float(d[0] * (y - self.p1[1]) - d[1] * (x - self.p1[0]))

    def signed_dist(self, x: float, y: float) -> float:
        """Signed distance (px) of a point from the gate line (positive = entry side)."""
        L = float(np.linalg.norm(self.p2 - self.p1)) or 1.0
        return self.side(x, y) / L

    def along(self, x: float, y: float) -> float:
        """Position of the point's projection along the gate (0 = p1, 1 = p2)."""
        d = self.p2 - self.p1
        L2 = float(d @ d) or 1.0
        return float(((x - self.p1[0]) * d[0] + (y - self.p1[1]) * d[1]) / L2)

    def direction_for(self, new_side: int) -> str:
        direction = "entry" if new_side > 0 else "exit"
        if self.invert:
            direction = "exit" if direction == "entry" else "entry"
        return direction

    def crossed(self, a: tuple[float, float], b: tuple[float, float]) -> str | None:
        """Return 'entry' / 'exit' if the movement a->b crosses the segment."""
        sa, sb = self.side(*a), self.side(*b)
        if sa == 0 or sb == 0 or (sa > 0) == (sb > 0):
            return None
        # check the movement segment intersects the gate segment (not just its line)
        p, r = self.p1, self.p2 - self.p1
        q = np.array(a, np.float32)
        s = np.array(b, np.float32) - q
        denom = r[0] * s[1] - r[1] * s[0]
        if abs(denom) < 1e-9:
            return None
        qp = q - p
        tt = (qp[0] * s[1] - qp[1] * s[0]) / denom
        if tt < -0.02 or tt > 1.02:
            return None
        direction = "entry" if sb > 0 else "exit"  # negative -> positive side = entry
        if self.invert:
            direction = "exit" if direction == "entry" else "entry"
        return direction


@dataclass
class PixelZones:
    workstations: list[PolyZone] = field(default_factory=list)
    restricted: list[PolyZone] = field(default_factory=list)
    slots: list[PolyZone] = field(default_factory=list)
    gate: GateLine | None = None


def to_pixels(zones: dict, w: int, h: int) -> PixelZones:
    def polys(items):
        out = []
        for z in items or []:
            pts = np.array([[p[0] * w, p[1] * h] for p in z["points"]], np.float32)
            pz = PolyZone(z["id"], z["name"], pts)
            pz.build_mask(w, h)
            out.append(pz)
        return out

    gate = None
    g = zones.get("gate")
    if g:
        gate = GateLine(
            np.array([g["p1"][0] * w, g["p1"][1] * h], np.float32),
            np.array([g["p2"][0] * w, g["p2"][1] * h], np.float32),
            bool(g.get("invert", False)),
        )
    return PixelZones(polys(zones.get("workstations")), polys(zones.get("restricted")),
                      polys(zones.get("slots")), gate)
