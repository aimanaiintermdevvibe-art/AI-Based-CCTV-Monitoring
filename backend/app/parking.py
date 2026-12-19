"""Parking area monitoring: vehicles, ANPR, entry/exit records and slot occupancy."""
from __future__ import annotations

import logging
from collections import deque
from dataclasses import dataclass, field

import cv2
import numpy as np

from . import plate_text
from .config import PLATE_CLASS, TRACK_LABELS
from .zones import PixelZones

log = logging.getLogger("cctv.parking")


@dataclass
class VehicleTrack:
    id: int
    cls: int
    first_seen: float
    last_seen: float
    box: np.ndarray
    centers: deque = field(default_factory=lambda: deque(maxlen=50))
    hist: deque = field(default_factory=lambda: deque(maxlen=60))   # (t, cx, cy)
    reads: list = field(default_factory=list)       # (plate, conf)
    plate: str | None = None
    plate_conf: float = 0.0
    last_ocr: float = -1e9
    ocr_attempts: int = 0
    locked: bool = False
    best_score: float = 0.0
    snapshot: bytes | None = None      # jpeg of the vehicle
    plate_img: bytes | None = None     # jpeg of the plate
    snap_version: int = 0
    plate_rel: np.ndarray | None = None  # plate box relative to the vehicle box (for drawing)
    plate_box_t: float = -1e9
    misses: int = 0
    crossings: dict = field(default_factory=dict)  # direction -> record key
    side: int | None = None          # committed side of the gate line (+1 / -1)
    last_cross: float = -1e9
    cls_votes: dict = field(default_factory=dict)

    @property
    def vtype(self) -> str:
        if self.cls_votes:
            c = max(self.cls_votes, key=self.cls_votes.get)
            return TRACK_LABELS.get(c, "Vehicle")
        return TRACK_LABELS.get(self.cls, "Vehicle")


@dataclass
class SlotState:
    id: str
    name: str
    occupied: bool = False
    since: float = 0.0
    candidate: bool | None = None
    candidate_since: float = 0.0
    coverage: float = 0.0


def _jpg(img: np.ndarray, max_w: int = 240, quality: int = 80) -> bytes | None:
    if img is None or img.size == 0:
        return None
    h, w = img.shape[:2]
    if w > max_w:
        img = cv2.resize(img, (max_w, max(1, int(h * max_w / w))), interpolation=cv2.INTER_AREA)
    elif w < max_w // 2:
        img = cv2.resize(img, (max_w // 2, max(1, int(h * (max_w // 2) / w))), interpolation=cv2.INTER_CUBIC)
    ok, buf = cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, quality])
    return buf.tobytes() if ok else None


class ParkingAnalyzer:
    def __init__(self, zones: PixelZones, settings: dict, plate_reader=None):
        self.z = zones
        self.s = settings
        self.reader = plate_reader
        if plate_reader is not None:
            plate_reader.region = settings.get("plate_region", "PK")
        self.tracks: dict[int, VehicleTrack] = {}
        self.slots = [SlotState(sz.id, sz.name) for sz in zones.slots]
        self.records: dict[str, dict] = {}
        self.records_version = 0
        self.entries = 0
        self.exits = 0
        self.unique_plates: set[str] = set()
        self.t_prev: float | None = None
        self.series: list[dict] = []
        self._next_sample = 0.0
        self._rec_seq = 0
        self.gate_flash: tuple[float, str] | None = None
        self._slots_initialised = False
        self._t0: float | None = None
        self.type_counts: dict[str, int] = {}   # unique vehicles seen, by type
        self._counted: set[int] = set()

    # ------------------------------------------------------------------ update
    def update(self, t: float, frame_full: np.ndarray, scale: float,
               xyxy: np.ndarray, ids: np.ndarray, cls: np.ndarray) -> list[dict]:
        """xyxy are in processing-frame coordinates; `scale` maps them to frame_full."""
        events: list[dict] = []
        self.t_prev = t
        seen = set()
        for i, tid in enumerate(ids.tolist()):
            box = xyxy[i]
            tr = self.tracks.get(tid)
            if tr is None:
                tr = VehicleTrack(tid, int(cls[i]), t, t, box)
                self.tracks[tid] = tr
            tr.last_seen, tr.box = t, box
            tr.cls_votes[int(cls[i])] = tr.cls_votes.get(int(cls[i]), 0) + 1
            c = ((box[0] + box[2]) / 2, (box[1] + box[3]) / 2)
            prev = tr.centers[-1] if tr.centers else None
            tr.centers.append(c)
            tr.hist.append((t, c[0], c[1]))
            seen.add(tid)
            if prev is not None:
                jump = ((c[0] - prev[0]) ** 2 + (c[1] - prev[1]) ** 2) ** 0.5
                frame_w = frame_full.shape[1] / scale
                if jump > max(0.6 * float(box[2] - box[0]), 0.18 * frame_w):
                    # the tracker switched to another object: never count this as a crossing
                    tr.side = None
                    continue
            # gate line crossing with hysteresis: the centre must move clearly from
            # one side to the other (margin) and within the gate's extent
            g = self.z.gate
            if g is not None:
                margin = max(4.0, 0.12 * float(box[3] - box[1]))
                dist = g.signed_dist(*c)
                side = 1 if dist > margin else -1 if dist < -margin else 0
                if side:
                    if tr.side is None:
                        tr.side = side
                    elif side != tr.side:
                        tr.side = side
                        u = g.along(*c)
                        d = g.direction_for(side)
                        # a real crossing needs real movement across the line (not box jitter of a parked vehicle)
                        old = next((h for h in tr.hist if t - h[0] <= 1.5), tr.hist[0] if tr.hist else None)
                        moved = abs(dist - g.signed_dist(old[1], old[2])) if old else 0.0
                        if (moved >= 0.3 * float(box[3] - box[1]) and -0.05 <= u <= 1.05
                                and d not in tr.crossings and t - tr.last_cross > 2.0):
                            tr.last_cross = t
                            events.extend(self._on_cross(t, tr, d))

        # number plate recognition (a few vehicles per frame, largest first)
        if self.reader is not None:
            self._run_anpr(t, frame_full, scale, seen)

        # refresh records whose plate improved after the crossing
        for tr in self.tracks.values():
            for key in tr.crossings.values():
                rec = self.records.get(key)
                if not rec:
                    continue
                changed = False
                if tr.plate and (rec["plate"] != tr.plate or abs((rec["plate_conf"] or 0) - tr.plate_conf) > 0.05):
                    rec["plate"], rec["plate_conf"] = tr.plate, round(tr.plate_conf, 2)
                    changed = True
                if tr.snap_version != rec.get("snap_version") or (tr.snapshot and not rec.get("snapshot")):
                    rec["snapshot"], rec["plate_snapshot"] = tr.snapshot, tr.plate_img
                    rec["snap_version"] = tr.snap_version
                    changed = True
                if rec["vehicle_type"] != tr.vtype:
                    rec["vehicle_type"] = tr.vtype
                    changed = True
                if changed:
                    self._match_duration(rec)
                    self.records_version += 1

        events.extend(self._update_slots(t, seen))

        # remove stale tracks
        for tid in [k for k, tr in self.tracks.items() if k not in seen and t - tr.last_seen > 4.0]:
            tr = self.tracks.pop(tid)
            if tr.plate:
                self.unique_plates.add(tr.plate)
            if tr.cls != PLATE_CLASS and len(tr.centers) >= 3 and tid not in self._counted:
                self._counted.add(tid)
                self.type_counts[tr.vtype] = self.type_counts.get(tr.vtype, 0) + 1

        if t >= self._next_sample:
            self._next_sample = t + 1.0
            occ = sum(1 for s in self.slots if s.occupied)
            self.series.append({"t": round(t, 1), "in_view": len(seen), "occupied": occ,
                                "free": len(self.slots) - occ, "entries": self.entries, "exits": self.exits})
        return events

    def _on_cross(self, t: float, tr: VehicleTrack, direction: str) -> list[dict]:
        log.info("gate %s: track %s (%s) box=%s centers=%s", direction, tr.id, tr.vtype,
                 [int(v) for v in tr.box], [(int(a), int(b)) for a, b in list(tr.centers)[-4:]])
        self._rec_seq += 1
        key = f"r{self._rec_seq}"
        tr.crossings[direction] = key
        if direction == "entry":
            self.entries += 1
        else:
            self.exits += 1
        rec = {"key": key, "track_id": tr.id, "event": direction, "plate": tr.plate,
               "plate_conf": round(tr.plate_conf, 2), "vehicle_type": tr.vtype, "t": t,
               "duration": None, "snapshot": tr.snapshot, "plate_snapshot": tr.plate_img,
               "snap_version": tr.snap_version}
        self.records[key] = rec
        self._match_duration(rec)
        self.records_version += 1
        self.gate_flash = (t, direction)
        plate = tr.plate or "plate not read yet"
        word = "entered" if direction == "entry" else "exited"
        return [{"t": t, "category": "parking", "type": direction, "subject": f"{tr.vtype} #{tr.id}",
                 "zone": "Gate", "level": "info", "message": f"{tr.vtype} {word} · {plate}",
                 "data": {"record": key}}]

    def _match_duration(self, rec: dict) -> None:
        if rec["event"] != "exit" or not rec.get("plate"):
            return
        best = None
        for other in self.records.values():
            if other["event"] == "entry" and other["t"] < rec["t"] and plate_text.similar(other.get("plate"), rec["plate"]):
                if best is None or other["t"] > best["t"]:
                    best = other
        if best is not None:
            rec["duration"] = round(rec["t"] - best["t"], 1)

    # -------------------------------------------------------------------- ANPR
    def _run_anpr(self, t: float, frame_full: np.ndarray, scale: float, seen: set) -> None:
        """Read plates for at most `anpr_per_frame` vehicles (keeps the CPU budget fixed)."""
        H, W = frame_full.shape[:2]
        cands = []
        for tid in seen:
            tr = self.tracks[tid]
            if tr.locked:
                continue
            x1, y1, x2, y2 = (tr.box * scale).tolist()
            bw = x2 - x1
            if bw < self.s["min_vehicle_px"] and tr.cls != PLATE_CLASS:
                continue
            n = len(tr.reads)
            if t - tr.last_ocr < (0.2 if n < 3 else 0.5):
                continue
            # vehicles without a (confident) plate first, cars before motorcycles, bigger first
            pri = (0 if not tr.plate else 1 if tr.plate_conf < 0.6 else 2, 1 if tr.cls == 3 else 0, -bw * (y2 - y1))
            cands.append((pri, tr, (x1, y1, x2, y2)))
        cands.sort(key=lambda c: c[0])
        for _, tr, (x1, y1, x2, y2) in cands[: int(self.s.get("anpr_per_frame", 1))]:
            tr.last_ocr = t
            tr.ocr_attempts += 1
            # a bare plate gets a wide margin so the plate detector sees its context
            m = 0.45 if tr.cls == PLATE_CLASS else 0.04
            mx, my = m * (x2 - x1), m * 2.0 * (y2 - y1) if tr.cls == PLATE_CLASS else m * (y2 - y1)
            ax1, ay1 = int(max(0, x1 - mx)), int(max(0, y1 - my))
            ax2, ay2 = int(min(W, x2 + mx)), int(min(H, y2 + my))
            crop = frame_full[ay1:ay2, ax1:ax2]
            if crop.size == 0:
                continue
            if tr.snapshot is None:
                tr.snapshot = _jpg(crop, 260)
            res = self.reader.read(crop)
            if res is None:
                tr.misses += 1
                # stop spending time on vehicles whose plate is never visible
                if not tr.reads and tr.misses > (8 if tr.cls == 3 else 25):
                    tr.locked = True
                continue
            raw, conf, pbox = res
            px1, py1, px2, py2 = pbox
            fb = np.array([ax1 + px1, ay1 + py1, ax1 + px2, ay1 + py2], np.float32) / scale
            vb = tr.box
            vw, vh = max(1.0, float(vb[2] - vb[0])), max(1.0, float(vb[3] - vb[1]))
            tr.plate_rel = np.array([(fb[0] - vb[0]) / vw, (fb[1] - vb[1]) / vh,
                                     (fb[2] - vb[0]) / vw, (fb[3] - vb[1]) / vh], np.float32)
            tr.plate_box_t = t
            if not raw:
                continue
            plate, region_ok = plate_text.normalise(raw, self.s["plate_region"])
            if plate is None:
                continue
            # bigger (closer) plates are far more reliable than small ones
            weight = conf * (1.0 if region_ok else 0.6) * float(np.clip((px2 - px1) / 70.0, 0.3, 1.6))
            tr.reads.append((plate, weight))
            best, agree = plate_text.vote(tr.reads[-15:])
            tr.plate, tr.plate_conf = best, agree
            score = weight * (px2 - px1)
            if score > tr.best_score:
                tr.best_score = score
                pc = crop[max(0, int(py1) - 2):int(py2) + 2, max(0, int(px1) - 2):int(px2) + 2]
                tr.plate_img = _jpg(pc, 200, 90)
                tr.snapshot = _jpg(crop, 260)
                tr.snap_version += 1
            if (len(tr.reads) >= 6 and agree >= 0.85) or len(tr.reads) >= 15:
                tr.locked = True  # plate confirmed: free the CPU for other vehicles

    # ------------------------------------------------------------------- slots
    def _update_slots(self, t: float, seen: set) -> list[dict]:
        events = []
        boxes = [self.tracks[i].box for i in seen if self.tracks[i].cls != PLATE_CLASS]
        for st, sz in zip(self.slots, self.z.slots):
            cov = 0.0
            for b in boxes:
                cov = max(cov, sz.box_coverage(*b))
                cx, cy = (b[0] + b[2]) / 2, b[1] + 0.6 * (b[3] - b[1])
                if sz.contains(cx, cy):
                    cov = max(cov, self.s["slot_overlap"])
            st.coverage = cov
            occ = cov >= self.s["slot_overlap"]
            if not self._slots_initialised:
                # initial state is taken after a short warm-up (tracks need a few frames to start)
                if occ:
                    st.occupied = True
                st.since = t
                continue
            if occ == st.occupied:
                st.candidate = None
                continue
            if st.candidate != occ:
                st.candidate, st.candidate_since = occ, t
            elif t - st.candidate_since >= self.s["slot_debounce"]:
                st.occupied, st.since, st.candidate = occ, st.candidate_since, None
                events.append({"t": t, "category": "parking", "type": "slot_occupied" if occ else "slot_free",
                               "subject": st.name, "zone": st.name, "level": "info",
                               "message": f"Slot {st.name} {'occupied' if occ else 'now free'}"})
        if self._t0 is None:
            self._t0 = t
        if t - self._t0 >= 1.0:
            self._slots_initialised = True
        return events

    # --------------------------------------------------------------- reporting
    def vehicles(self) -> list[dict]:
        out = []
        for tr in self.tracks.values():
            if tr.last_seen != self.t_prev:
                continue
            pb = None
            if tr.plate_rel is not None and (self.t_prev or 0) - tr.plate_box_t < 3.0:
                b, r = tr.box, tr.plate_rel
                w, h = b[2] - b[0], b[3] - b[1]
                pb = np.array([b[0] + r[0] * w, b[1] + r[1] * h, b[0] + r[2] * w, b[1] + r[3] * h], np.float32)
            out.append({"id": tr.id, "type": tr.vtype, "box": tr.box, "plate": tr.plate,
                        "conf": tr.plate_conf, "plate_box": pb})
        return out

    def kpis(self) -> dict:
        occ = sum(1 for s in self.slots if s.occupied)
        total = len(self.slots)
        cap = int(self.s.get("capacity") or 0)
        inside = max(0, self.entries - self.exits)
        if total:
            occupancy = round(100 * occ / total, 1)
        elif cap:
            occupancy = round(100 * min(inside, cap) / cap, 1)
        else:
            occupancy = None
        plates = set(self.unique_plates) | {tr.plate for tr in self.tracks.values() if tr.plate}
        recs = list(self.records.values())
        with_plate = sum(1 for r in recs if r.get("plate"))
        durs = [r["duration"] for r in recs if r.get("duration")]
        types = dict(self.type_counts)
        for tr in self.tracks.values():  # vehicles still in view count with their current type
            if tr.cls != PLATE_CLASS and len(tr.centers) >= 3 and tr.id not in self._counted:
                types[tr.vtype] = types.get(tr.vtype, 0) + 1
        return {"in_view": sum(1 for tr in self.tracks.values() if tr.last_seen == self.t_prev and tr.cls != PLATE_CLASS),
                "entries": self.entries, "exits": self.exits, "inside": inside,
                "slots_total": total, "slots_occupied": occ, "occupancy": occupancy,
                "capacity": cap, "plates_read": len(plates),
                "plate_rate": round(100.0 * with_plate / len(recs), 1) if recs else None,
                "avg_duration": round(sum(durs) / len(durs), 1) if durs else None,
                "types": types}

    def slots_report(self) -> list[dict]:
        return [{"id": s.id, "name": s.name, "occupied": s.occupied, "since": round(s.since, 1),
                 "coverage": round(s.coverage, 2)} for s in self.slots]

    def records_list(self) -> list[dict]:
        return sorted(self.records.values(), key=lambda r: r["t"])
