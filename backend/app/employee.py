"""Employee activity monitoring: posture, movement, idle and workstation presence."""
from __future__ import annotations

import math
from collections import deque
from dataclasses import dataclass, field

import numpy as np

from .employees import initials, short_name
from .zones import PixelZones

ACTIVITIES = ("sitting", "standing", "walking", "idle")
LABEL = {"sitting": "Sitting", "standing": "Standing", "walking": "Walking", "idle": "Idle"}

# COCO keypoint indices
NOSE, L_SH, R_SH, L_EL, R_EL, L_WR, R_WR = 0, 5, 6, 7, 8, 9, 10
L_HIP, R_HIP, L_KNEE, R_KNEE, L_ANK, R_ANK = 11, 12, 13, 14, 15, 16
KP_CONF = 0.35
KP_LEG = 0.50
MOTION_KPTS = (NOSE, L_SH, R_SH, L_WR, R_WR, L_EL, R_EL)


def _angle(a, b, c) -> float:
    """Angle ABC in degrees."""
    ba, bc = a - b, c - b
    n = np.linalg.norm(ba) * np.linalg.norm(bc)
    if n < 1e-6:
        return 180.0
    return math.degrees(math.acos(float(np.clip(np.dot(ba, bc) / n, -1.0, 1.0))))


@dataclass
class PersonTrack:
    id: int
    first_seen: float
    last_seen: float
    box: np.ndarray
    kpts: np.ndarray | None = None
    hist: deque = field(default_factory=lambda: deque(maxlen=900))      # (t, cx, cy, h, rel_kpts)
    raw: deque = field(default_factory=lambda: deque(maxlen=60))        # (t, posture)
    posture: str = "standing"
    posture_since: float = 0.0
    candidate: str | None = None
    candidate_since: float = 0.0
    activity: str = "standing"
    activity_since: float = 0.0
    idle_since: float | None = None
    durations: dict = field(default_factory=lambda: {a: 0.0 for a in ACTIVITIES})
    zone: str | None = None
    zone_counts: dict = field(default_factory=dict)
    zone_time: dict = field(default_factory=dict)   # seconds spent in each workstation zone
    employee: str | None = None                     # employee id once identified at a desk
    seat_time: float = 0.0                          # seconds spent in the usual seat of that desk's employee
    restricted_seen: set = field(default_factory=set)
    speed: float = 0.0
    still_cache: tuple | None = None                # (t, margin, result) of the last stillness check


@dataclass
class EmpStats:
    """Everything known about one employee during the session."""
    id: str
    code: str
    name: str
    role: str
    department: str
    desk_id: str
    desk_name: str
    durations: dict = field(default_factory=lambda: {a: 0.0 for a in ACTIVITIES})
    act_segments: list = field(default_factory=list)   # [start, end, activity]
    first_seen: float | None = None
    last_seen: float | None = None
    track: int | None = None
    seat: tuple | None = None      # usual position at the desk: (cx, cy, box height), learned slowly
    swap_time: float = 0.0         # how long another person has matched the seat better


@dataclass
class DeskState:
    id: str
    name: str
    employee_id: str | None = None
    state: str = "unknown"        # unknown | present | away
    since: float = 0.0
    occupied_since: float | None = None
    empty_since: float | None = None
    occupant: int | None = None
    present_total: float = 0.0
    away_total: float = 0.0
    idle_total: float = 0.0
    breaks: int = 0
    ever_present: bool = False    # the employee has been at this desk at least once
    segments: list = field(default_factory=list)  # [start, end, "present"|"away"|"idle"]


IDENTIFY_AFTER = 1.5   # seconds at a workstation before a person takes that desk's employee name
STILL_BIN = 0.5        # seconds: positions are averaged per step before checking for movement
IDLE_EXIT_MARGIN = 1.5  # an idle person must move 1.5x the idle threshold to become active again
SWAP_AFTER = 0.6       # seconds before a name moves to the person who now sits in the employee's seat
SEAT_MATCH = 0.35      # box distance (in box heights) that counts as "in the usual seat"
SEAT_LEFT = 0.50       # box distance at which the named person has clearly left the seat
SEAT_MEMORY = 20.0     # seconds after the employee was last seen during which only the seat gives the name


def _seat_dist(box, seat) -> float:
    """Distance between a box and a learned seat position, in seat box heights (+ size change)."""
    cx, cy = (box[0] + box[2]) / 2, (box[1] + box[3]) / 2
    h = max(10.0, float(box[3] - box[1]))
    sh = max(10.0, seat[2])
    return (abs(cx - seat[0]) + abs(cy - seat[1])) / sh + abs(math.log(h / sh))


class EmployeeAnalyzer:
    def __init__(self, zones: PixelZones, settings: dict, frame_size: tuple[int, int] | None = None,
                 roster: list[dict] | None = None, desk_employees: dict[str, str] | None = None):
        self.z = zones
        self.s = settings
        self.frame_h = frame_size[1] if frame_size else None
        self.tracks: dict[int, PersonTrack] = {}
        desk_employees = desk_employees or {}
        self.desks = [DeskState(w.id, w.name, desk_employees.get(w.id)) for w in zones.workstations]
        self.desk_by_id = {d.id: d for d in self.desks}
        people = {e["id"]: e for e in (roster or [])}
        self.emps: dict[str, EmpStats] = {}
        for d in self.desks:
            e = people.get(d.employee_id)
            if e:
                self.emps[e["id"]] = EmpStats(e["id"], e.get("code", ""), e["name"], e.get("role", ""),
                                              e.get("department", ""), d.id, d.name)
        self.t_prev: float | None = None
        self.series: list[dict] = []
        self._next_sample = 0.0
        self.peak_people = 0
        self.archive: dict[int, dict] = {}   # people who left the view (for statistics)
        self._frame_ids: set = set()

    # ------------------------------------------------------------------ helpers
    @staticmethod
    def _vis(k, i):
        return k is not None and k[i, 2] >= KP_CONF

    def _torso(self, k):
        pts = [k[i, :2] for i in (L_SH, R_SH, L_HIP, R_HIP) if k[i, 2] >= KP_CONF]
        return np.mean(pts, axis=0) if len(pts) >= 2 else None

    def _hidden_legs(self, box, in_desk: bool) -> str:
        """Posture when the legs are not visible.

        At a workstation the desk hides the legs of a seated person. A body cut
        off by the bottom of the image is typical of someone seated in front of
        a webcam. A body hidden by an object in the scene (a counter, a railing)
        usually belongs to a standing person.
        """
        if in_desk:
            return "sitting"
        if self.frame_h and box[3] >= 0.96 * self.frame_h:
            return "sitting"
        mode = self.s.get("hidden_legs", "auto")
        if mode == "auto":
            # zones drawn: the operator marked where staff sit, others (e.g. customers at a
            # counter) are standing; no zones: a typical desk / webcam scene -> sitting
            return "standing" if self.z.workstations else "sitting"
        return "sitting" if mode == "sitting" else "standing"

    def _posture(self, box, k, in_desk: bool) -> str:
        x1, y1, x2, y2 = box
        w, h = max(1.0, x2 - x1), max(1.0, y2 - y1)
        aspect = h / w
        if k is None:
            return self._hidden_legs(box, in_desk)
        sh = [k[i, :2] for i in (L_SH, R_SH) if k[i, 2] >= KP_CONF]
        hp = [k[i, :2] for i in (L_HIP, R_HIP) if k[i, 2] >= KP_CONF]
        torso = None
        if sh and hp:
            torso = float(np.linalg.norm(np.mean(sh, 0) - np.mean(hp, 0)))
        ratios, angles = [], []
        for hip, knee, ank in ((L_HIP, L_KNEE, L_ANK), (R_HIP, R_KNEE, R_ANK)):
            # occluded legs are often "guessed" by the pose model with medium confidence
            if k[hip, 2] >= KP_CONF and k[knee, 2] >= KP_LEG and torso and torso > 4:
                ratios.append((k[knee, 1] - k[hip, 1]) / torso)
                if k[ank, 2] >= KP_LEG:
                    angles.append(_angle(k[hip, :2], k[knee, :2], k[ank, :2]))
        if ratios:
            r = float(np.mean(ratios))
            ang = float(np.mean(angles)) if angles else None
            if r < 0.50:
                return "sitting"
            if ang is not None and ang < 125 and r < 0.85:
                return "sitting"
            if ang is not None and ang >= 140:
                return "standing"
            return "standing" if r >= 0.62 or aspect > 2.2 else "sitting"
        # legs not visible (e.g. hidden behind a desk or counter)
        return self._hidden_legs(box, in_desk)

    def _anchor(self, box, k):
        # shoulders are the most reliably visible joints at a desk; hips behind a desk
        # flicker in and out, which would make a torso-based anchor jump
        if k is not None and k[L_SH, 2] >= KP_CONF and k[R_SH, 2] >= KP_CONF:
            return (k[L_SH, :2] + k[R_SH, :2]) / 2
        c = self._torso(k) if k is not None else None
        if c is None:
            c = np.array([(box[0] + box[2]) / 2, (box[1] + box[3]) / 2], np.float32)
        return c

    def _rel_kpts(self, k, center, h):
        if k is None:
            return None
        rel = np.full((len(MOTION_KPTS), 3), np.nan, np.float32)
        for j, i in enumerate(MOTION_KPTS):
            if k[i, 2] >= KP_CONF:
                rel[j, 0] = (k[i, 0] - center[0]) / h
                rel[j, 1] = (k[i, 1] - center[1]) / h
                rel[j, 2] = 1.0
        return rel

    def _speed(self, tr: PersonTrack, t: float) -> float:
        if len(tr.hist) < 2:
            return 0.0
        t_now, cx, cy, h, _ = tr.hist[-1]
        ref = None
        for item in reversed(tr.hist):
            if t_now - item[0] >= 1.0:
                ref = item
                break
        if ref is None:
            ref = tr.hist[0]
        dt = t_now - ref[0]
        if dt < 0.4:
            return tr.speed
        hh = max(10.0, (h + ref[3]) / 2)
        return math.hypot(cx - ref[1], cy - ref[2]) / hh / dt

    def _is_still(self, tr: PersonTrack, t: float, window: float, margin: float = 1.0) -> bool:
        """True when the body and key joints barely moved during `window` seconds.

        Positions are first averaged per STILL_BIN step, so frame-to-frame keypoint
        jitter (e.g. arms folded under the head) does not count as movement, while
        real movement (writing, typing, turning) still does.
        """
        if t - tr.first_seen < window:
            return False
        if tr.still_cache is not None and t - tr.still_cache[0] < 0.25 and tr.still_cache[1] == margin:
            return tr.still_cache[2]
        val = self._still(tr, t, window, margin)
        tr.still_cache = (t, margin, val)
        return val

    def _still(self, tr: PersonTrack, t: float, window: float, margin: float = 1.0) -> bool:
        items = [it for it in tr.hist if t - it[0] <= window]
        if len(items) < 3 or items[0][0] > t - window * 0.9:
            return False
        thr = self.s["idle_motion"] * margin
        ts = np.array([it[0] for it in items])
        h = float(np.median([it[3] for it in items]))
        step = ((ts - ts[0]) / STILL_BIN).astype(int)
        nb = int(step[-1]) + 1
        if nb < 3:
            return False
        onehot = np.zeros((len(items), nb), np.float32)
        onehot[np.arange(len(items)), step] = 1.0

        def spread(v):   # robust range over the steps (ignores a single odd step)
            return float(np.percentile(v, 95) - np.percentile(v, 5)) if len(v) >= 3 else 0.0

        cnt = onehot.sum(0)
        has = cnt > 0
        cs = (onehot.T @ np.array([[it[1], it[2]] for it in items], np.float32))[has] / cnt[has, None]
        if spread(cs[:, 0]) / h > thr * 1.6 or spread(cs[:, 1]) / h > thr * 1.6:
            return False
        rel_idx = [i for i, it in enumerate(items) if it[4] is not None]
        if len(rel_idx) >= 3:
            arr = np.stack([items[i][4] for i in rel_idx])           # (n, K, 3)
            oh = onehot[rel_idx]                                       # (n, steps)
            vis = (arr[:, :, 2] > 0.5).astype(np.float32)              # (n, K)
            n_vis = oh.T @ vis                                         # (steps, K)
            sx = oh.T @ (np.nan_to_num(arr[:, :, 0]) * vis)
            sy = oh.T @ (np.nan_to_num(arr[:, :, 1]) * vis)
            steps_with = (oh.sum(0) > 0).sum()
            for j in range(arr.shape[1]):
                ok = n_vis[:, j] > 0
                if ok.sum() < max(3, 0.4 * steps_with):
                    continue
                if spread(sx[ok, j] / n_vis[ok, j]) > thr or spread(sy[ok, j] / n_vis[ok, j]) > thr:
                    return False
        return True

    # ------------------------------------------------------------------- update
    def update(self, t: float, xyxy: np.ndarray, ids: np.ndarray, kpts: np.ndarray | None) -> list[dict]:
        events: list[dict] = []
        dt = 0.0 if self.t_prev is None else max(0.0, min(1.0, t - self.t_prev))
        self.t_prev = t
        seen = set()
        self._frame_ids = set(ids.tolist())   # everyone detected in this frame

        for i, tid in enumerate(ids.tolist()):
            box = xyxy[i]
            k = kpts[i] if kpts is not None and len(kpts) > i else None
            tr = self.tracks.get(tid)
            if tr is None:
                tr = PersonTrack(tid, t, t, box, k, posture_since=t, activity_since=t)
                self.tracks[tid] = tr
            tr.last_seen, tr.box, tr.kpts = t, box, k
            seen.add(tid)

            h = float(box[3] - box[1])
            center = self._anchor(box, k)
            tr.hist.append((t, float(center[0]), float(center[1]), h, self._rel_kpts(k, center, max(h, 10.0))))

            # which workstation is this person at?
            bx, by = (box[0] + box[2]) / 2, box[3]
            cx, cy = (box[0] + box[2]) / 2, (box[1] + box[3]) / 2
            tr.zone = None
            for w in self.z.workstations:
                if w.contains(bx, by) or w.contains(cx, cy):
                    tr.zone = w.id
                    tr.zone_counts[w.id] = tr.zone_counts.get(w.id, 0) + 1
                    tr.zone_time[w.id] = tr.zone_time.get(w.id, 0.0) + dt
                    break
            self._identify(tr, dt)
            for rz in self.z.restricted:
                if rz.id not in tr.restricted_seen and (rz.contains(bx, by) or rz.contains(cx, cy)):
                    tr.restricted_seen.add(rz.id)
                    who = self._who(tr)
                    events.append(self._event(t, "restricted", "alert", who, rz.name,
                                              f"{who} entered restricted area {rz.name}"))

            # posture + walking (raw), then smoothing
            tr.speed = self._speed(tr, t)
            raw = "walking" if tr.speed > self.s["walk_speed"] else self._posture(box, k, tr.zone is not None)
            tr.raw.append((t, raw))
            recent = [p for (tt, p) in tr.raw if t - tt <= 1.2]
            majority = max(set(recent), key=recent.count) if recent else raw
            if majority != tr.posture:
                if tr.candidate != majority:
                    tr.candidate, tr.candidate_since = majority, t
                elif t - tr.candidate_since >= 0.8 or t - tr.first_seen < 1.0:
                    tr.posture, tr.posture_since = majority, t
                    tr.candidate = None
            else:
                tr.candidate = None

            # idle on top of sitting / standing
            activity = tr.posture
            # hysteresis: someone who is idle needs clearly more movement to count as active again
            margin = IDLE_EXIT_MARGIN if tr.activity == "idle" else 1.0
            if tr.posture != "walking" and self._is_still(tr, t, self.s["idle_seconds"], margin):
                activity = "idle"
                if tr.idle_since is None:
                    tr.idle_since = t - self.s["idle_seconds"]
            else:
                tr.idle_since = None
            if activity != tr.activity:
                if t - tr.first_seen >= 1.0:
                    who = self._who(tr)
                    msg = (f"{who} became idle" if activity == "idle"
                           else f"{who}: {LABEL[tr.activity]} → {LABEL[activity]}")
                    events.append(self._event(
                        t, "activity", "info", who, self._zone_name(tr.zone), msg,
                        level="warning" if activity == "idle" else "info"))
                tr.activity, tr.activity_since = activity, t
            tr.durations[tr.activity] += dt
            if tr.employee:
                self._record_employee(self.emps[tr.employee], t, dt, tr.activity)

        self._check_seats(dt, seen)

        # drop tracks that disappeared (their statistics are kept)
        for tid in [tid for tid, tr in self.tracks.items() if tid not in seen and t - tr.last_seen > 3.0]:
            tr = self.tracks.pop(tid)
            if tr.employee and self.emps[tr.employee].track == tid:
                self.emps[tr.employee].track = None
            if sum(tr.durations.values()) >= 1.0:
                self.archive[tid] = self._person_row(tr)

        events.extend(self._update_desks(t, dt, seen))
        visible = [self.tracks[i] for i in seen]
        self.peak_people = max(self.peak_people, len(visible))
        if t >= self._next_sample:
            self._next_sample = t + 1.0
            counts = {a: 0 for a in ACTIVITIES}
            for tr in visible:
                counts[tr.activity] += 1
            self.series.append({"t": round(t, 1), "people": len(visible), **counts,
                                "present": sum(1 for d in self.desks if d.state == "present")})
        return events

    def _zone_name(self, zid):
        for w in self.z.workstations:
            if w.id == zid:
                return w.name
        return None

    # ------------------------------------------------------------- identity
    def _identify(self, tr: PersonTrack, dt: float) -> None:
        """Give a person the name of the employee assigned to the desk they settle at."""
        if tr.employee or not tr.zone:
            tr.seat_time = 0.0
            return
        desk = self.desk_by_id.get(tr.zone)
        if not desk or desk.employee_id not in self.emps:
            return
        emp = self.emps[desk.employee_id]
        if emp.seat is not None and _seat_dist(tr.box, emp.seat) < SEAT_MATCH:
            tr.seat_time += dt
        else:
            tr.seat_time = max(0.0, tr.seat_time - dt)
        if tr.zone_time.get(tr.zone, 0.0) < IDENTIFY_AFTER:
            return
        holder = self.tracks.get(emp.track) if emp.track is not None else None
        if holder is not None and holder.id != tr.id and holder.id in self._frame_ids:
            return              # the employee is in view: this is someone else
        recently_seen = emp.last_seen is not None and self.t_prev - emp.last_seen < SEAT_MEMORY
        if emp.seat is not None and recently_seen and tr.seat_time < IDENTIFY_AFTER:
            # the employee was only hidden for a moment (e.g. by a colleague standing
            # behind them): only someone settled in the employee's usual seat takes the name
            return
        if holder is not None and holder.id != tr.id:
            holder.employee = None
        tr.employee = emp.id
        emp.track = tr.id

    def _check_seats(self, dt: float, seen: set) -> None:
        """Correct tracker ID switches between people who overlap at a desk.

        When two people overlap (e.g. a colleague standing behind a seated
        employee) the tracker can swap their IDs, which would move the name to
        the wrong person. Each employee's usual seat position is learned; if the
        named track moves off the seat while an unnamed person settles exactly
        there, the name goes back to the person in the seat.
        """
        for e in self.emps.values():
            holder = self.tracks.get(e.track) if e.track is not None else None
            if holder is None or holder.id not in seen or holder.zone != e.desk_id:
                e.swap_time = 0.0
                continue
            b = holder.box
            cur = (float(b[0] + b[2]) / 2, float(b[1] + b[3]) / 2, float(b[3] - b[1]))
            others = [self.tracks[i] for i in seen
                      if i != holder.id and self.tracks[i].zone == e.desk_id and not self.tracks[i].employee]
            if e.seat is None:
                e.seat = cur
                continue
            d_holder = _seat_dist(b, e.seat)
            if not others:
                # alone at the desk: the seat follows the employee (sitting down, moving the chair)
                e.seat = tuple(0.9 * s + 0.1 * c for s, c in zip(e.seat, cur))
                e.swap_time = 0.0
                continue
            if d_holder < SEAT_MATCH:
                e.seat = tuple(0.97 * s + 0.03 * c for s, c in zip(e.seat, cur))
                e.swap_time = max(0.0, e.swap_time - dt)
                continue
            best = min(others, key=lambda o: _seat_dist(o.box, e.seat))
            if d_holder > SEAT_LEFT and _seat_dist(best.box, e.seat) < SEAT_MATCH:
                e.swap_time += dt
                if e.swap_time >= SWAP_AFTER:
                    holder.employee = None
                    best.employee = e.id
                    e.track = best.id
                    e.swap_time = 0.0
            else:
                e.swap_time = max(0.0, e.swap_time - dt)

    def _who(self, tr: PersonTrack) -> str:
        return self.emps[tr.employee].name if tr.employee else f"Person {tr.id}"

    def _desk_who(self, desk: DeskState) -> str:
        e = self.emps.get(desk.employee_id)
        return e.name if e else "Employee"

    @staticmethod
    def _record_employee(e: EmpStats, t: float, dt: float, activity: str) -> None:
        e.durations[activity] += dt
        e.first_seen = t if e.first_seen is None else e.first_seen
        e.last_seen = t
        seg = e.act_segments[-1] if e.act_segments else None
        if seg and seg[2] == activity and t - seg[1] < 2.0:
            seg[1] = t
        else:
            e.act_segments.append([t, t, activity])

    def _event(self, t, typ, category_level, subject, zone, msg, level=None):
        return {"t": t, "category": "employee", "type": typ, "subject": subject, "zone": zone,
                "level": level or ("alert" if category_level == "alert" else "info"), "message": msg}

    def _update_desks(self, t: float, dt: float, seen: set) -> list[dict]:
        events = []
        for desk, zone in zip(self.desks, self.z.workstations):
            occupants = [self.tracks[i] for i in seen if self.tracks[i].zone == zone.id]
            occupied = bool(occupants)
            if occupied:
                desk.empty_since = None
                desk.occupied_since = desk.occupied_since if desk.occupied_since is not None else t
                desk.occupant = occupants[0].id
                if desk.state != "present" and t - desk.occupied_since >= self.s["present_after"]:
                    who = self._desk_who(desk)
                    if desk.state == "away" and desk.ever_present:
                        away = t - desk.since
                        events.append(self._event(t, "desk_return", "info", who, desk.name,
                                                  f"{who} returned to {desk.name} (away {_fmt_dur(away)})"))
                    elif desk.state == "away":
                        events.append(self._event(t, "desk_present", "info", who, desk.name,
                                                  f"{who} arrived at {desk.name}"))
                    else:
                        events.append(self._event(t, "desk_present", "info", who, desk.name,
                                                  f"{who} at {desk.name}"))
                    desk.state, desk.since = "present", desk.occupied_since
                    desk.ever_present = True
            else:
                desk.occupied_since = None
                desk.occupant = None
                desk.empty_since = desk.empty_since if desk.empty_since is not None else t
                if desk.state != "away" and t - desk.empty_since >= self.s["away_after"]:
                    who = self._desk_who(desk)
                    if desk.state == "present":
                        desk.breaks += 1
                        events.append(self._event(t, "desk_left", "warning", who, desk.name,
                                                  f"{who} left {desk.name}", level="warning"))
                    else:
                        events.append(self._event(t, "desk_vacant", "info", who, desk.name,
                                                  f"{desk.name} vacant ({who} not at desk)"))
                    desk.state, desk.since = "away", desk.empty_since
            # totals + timeline
            idle = desk.state == "present" and any(o.activity == "idle" for o in occupants)
            label = "idle" if idle else desk.state
            if desk.state == "present":
                desk.present_total += dt
                if idle:
                    desk.idle_total += dt
            elif desk.state == "away":
                desk.away_total += dt
            if label in ("present", "away", "idle"):
                if desk.segments and desk.segments[-1][2] == label and t - desk.segments[-1][1] < 2.0:
                    desk.segments[-1][1] = t
                else:
                    desk.segments.append([t, t, label])
        return events

    # --------------------------------------------------------------- reporting
    def people(self) -> list[dict]:
        out = []
        for tr in self.tracks.values():
            if tr.last_seen == self.t_prev:
                label = short_name(self.emps[tr.employee].name) if tr.employee else f"Person {tr.id}"
                out.append({"id": tr.id, "activity": tr.activity, "zone": self._zone_name(tr.zone),
                            "box": tr.box, "kpts": tr.kpts, "label": label})
        return out

    def employees_report(self, t: float) -> list[dict]:
        """Per-employee statistics for the dashboard and the employee profiles."""
        out = []
        for e in self.emps.values():
            d = self.desk_by_id[e.desk_id]
            tr = self.tracks.get(e.track) if e.track is not None else None
            visible = tr is not None and tr.last_seen == self.t_prev
            last_label = d.segments[-1][2] if d.segments and t - d.segments[-1][1] < 1.0 else None
            if d.state == "present":
                status = "idle" if last_label == "idle" else "working"
            elif visible:
                status = "walking" if tr.activity == "walking" else "away"
            elif d.state == "away":
                status = "away"
            else:
                status = "not_seen"
            working = max(0.0, d.present_total - d.idle_total)
            total = working + d.idle_total + d.away_total
            # breaks: away periods that follow a period at the desk
            breaks, seen_present = [], False
            for a, b, s in d.segments:
                if s in ("present", "idle"):
                    seen_present = True
                elif s == "away" and seen_present:
                    breaks.append(b - a)
            arrival = next((a for a, _, s in d.segments if s in ("present", "idle")), None)
            seen_times = [x for x in (arrival, e.first_seen) if x is not None]
            first = min(seen_times) if seen_times else None
            last_times = [x for x in (e.last_seen, t if d.state == "present" else None) if x is not None]
            last = max(last_times) if last_times else None
            out.append({
                "id": e.id, "code": e.code, "name": e.name, "initials": initials(e.name), "role": e.role,
                "department": e.department, "desk_id": d.id, "desk": d.name,
                "status": status, "activity": tr.activity if visible else None,
                "working": round(working, 1), "idle": round(d.idle_total, 1), "away": round(d.away_total, 1),
                "walking": round(e.durations["walking"], 1),
                "activity_seconds": {a: round(v, 1) for a, v in e.durations.items()},
                "breaks": d.breaks, "longest_break": round(max(breaks), 1) if breaks else 0.0,
                "utilisation": round(100 * working / total, 1) if total > 0 else 0.0,
                "first_seen": round(first, 1) if first is not None else None,
                "last_seen": round(last, 1) if last is not None else None,
                "status_segments": [[round(a, 1), round(b, 1), {"present": "working", "idle": "idle", "away": "away"}[s]]
                                    for a, b, s in d.segments],
                "activity_segments": [[round(a, 1), round(b, 1), s] for a, b, s in e.act_segments],
            })
        return out

    def _person_row(self, tr: PersonTrack) -> dict:
        desk = max(tr.zone_counts, key=tr.zone_counts.get) if tr.zone_counts else None
        row = {"id": tr.id, "desk": self._zone_name(desk), "live": tr.last_seen == self.t_prev}
        row.update({a: round(tr.durations[a], 1) for a in ACTIVITIES})
        row["total"] = round(sum(tr.durations.values()), 1)
        return row

    def people_stats(self, limit: int = 8) -> list[dict]:
        """Time per activity for each person (current and recently seen), longest first."""
        rows = {pid: dict(r, live=False) for pid, r in self.archive.items()}
        for tr in self.tracks.values():
            if sum(tr.durations.values()) >= 1.0:
                rows[tr.id] = self._person_row(tr)
        return sorted(rows.values(), key=lambda r: -r["total"])[:limit]

    def kpis(self) -> dict:
        visible = [tr for tr in self.tracks.values() if tr.last_seen == self.t_prev]
        counts = {a: 0 for a in ACTIVITIES}
        for tr in visible:
            counts[tr.activity] += 1
        share = {a: 0.0 for a in ACTIVITIES}
        for src in list(self.tracks.values()):
            for a in ACTIVITIES:
                share[a] += src.durations[a]
        for r in self.archive.values():
            for a in ACTIVITIES:
                share[a] += r[a]
        total = sum(share.values())
        share = {a: round(v, 1) for a, v in share.items()}
        return {
            "people": len(visible),
            "peak_people": self.peak_people,
            "desks_total": len(self.desks),
            "desks_present": sum(1 for d in self.desks if d.state == "present"),
            "counts": counts,
            "activity_seconds": share,
            # share of observed time that was not idle
            "active_pct": round(100.0 * (total - share["idle"]) / total, 1) if total > 0 else None,
            "breaks": sum(d.breaks for d in self.desks),
            "tracked": len(self.archive) + sum(1 for tr in self.tracks.values() if sum(tr.durations.values()) >= 1.0),
        }

    def desks_report(self, t: float) -> list[dict]:
        out = []
        for d in self.desks:
            total = d.present_total + d.away_total
            out.append({
                "id": d.id, "name": d.name, "state": d.state,
                "since": round(d.since, 1), "for": round(max(0.0, t - d.since), 1) if d.state != "unknown" else 0,
                "present_total": round(d.present_total, 1), "away_total": round(d.away_total, 1),
                "idle_total": round(d.idle_total, 1), "breaks": d.breaks,
                "utilisation": round(100 * d.present_total / total, 1) if total > 0 else 0.0,
                "occupant": d.occupant,
                "employee_id": d.employee_id if d.employee_id in self.emps else None,
                "employee": self.emps[d.employee_id].name if d.employee_id in self.emps else None,
            })
        return out

    def timeline(self) -> list[dict]:
        return [{"id": d.id, "name": d.name,
                 "employee_id": d.employee_id if d.employee_id in self.emps else None,
                 "employee": self.emps[d.employee_id].name if d.employee_id in self.emps else None,
                 "segments": [[round(a, 1), round(b, 1), s] for a, b, s in d.segments]} for d in self.desks]


def _fmt_dur(sec: float) -> str:
    sec = int(round(sec))
    if sec < 60:
        return f"{sec}s"
    m, s = divmod(sec, 60)
    if m < 60:
        return f"{m}m {s:02d}s"
    h, m = divmod(m, 60)
    return f"{h}h {m:02d}m"
