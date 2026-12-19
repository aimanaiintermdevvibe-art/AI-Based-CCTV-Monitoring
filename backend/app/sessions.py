"""Processing sessions: uploaded video, live webcam and replay of saved results."""
from __future__ import annotations

import asyncio
import datetime as dt
import json
import logging
import threading
import time
import traceback
import uuid
from pathlib import Path
from types import SimpleNamespace

import cv2
import numpy as np

from . import config, videos
from . import employees as employees_mod
from .videoout import VideoOut
from . import zones as zones_mod
from .db import get_db
from .drawing import draw_employee, draw_parking, osd
from .employee import EmployeeAnalyzer
from .models import hub
from .parking import ParkingAnalyzer
from .sources import FileSource

log = logging.getLogger("cctv.sessions")
FRAME_TOKEN = object()
DEFAULT_GATE = {"p1": [0.04, 0.62], "p2": [0.96, 0.62], "invert": False}


def _json_default(o):
    if isinstance(o, (np.integer,)):
        return int(o)
    if isinstance(o, (np.floating,)):
        return float(o)
    if isinstance(o, np.ndarray):
        return o.tolist()
    if isinstance(o, (set, tuple)):
        return list(o)
    raise TypeError(f"not serialisable: {type(o)}")


def dumps(obj) -> str:
    return json.dumps(obj, default=_json_default, separators=(",", ":"))


def _add_bare_plates(dets, plates):
    """Add number plates that are not on a detected vehicle as their own objects."""
    from .inference import Detections

    extra = []
    for x1, y1, x2, y2, c in plates:
        cx, cy = (x1 + x2) / 2, (y1 + y2) / 2
        inside = any(b[0] <= cx <= b[2] and b[1] <= cy <= b[3] for b in dets.xyxy)
        if not inside:
            extra.append((x1, y1, x2, y2, c))
    if not extra:
        return dets
    ex = np.array(extra, np.float32)
    return Detections(np.vstack([dets.xyxy, ex[:, :4]]).astype(np.float32),
                      np.concatenate([dets.conf, ex[:, 4]]).astype(np.float32),
                      np.concatenate([dets.cls, np.full(len(ex), config.PLATE_CLASS)]).astype(np.int32))


def _drop_nested_people(dets):
    """Remove duplicate person boxes: a box almost entirely inside a bigger one that
    starts at the same head (the pose model sometimes returns both a full-body and an
    upper-body box for one person). A colleague standing behind someone has a
    different head position, so they are kept."""
    from .inference import Detections

    n = len(dets)
    if n < 2:
        return dets
    b = dets.xyxy
    area = (b[:, 2] - b[:, 0]).clip(min=1) * (b[:, 3] - b[:, 1]).clip(min=1)
    keep = np.ones(n, bool)
    for i in range(n):
        for j in range(n):
            if i == j or not keep[j] or area[i] > area[j]:
                continue
            iw = min(b[i, 2], b[j, 2]) - max(b[i, 0], b[j, 0])
            ih = min(b[i, 3], b[j, 3]) - max(b[i, 1], b[j, 1])
            if iw <= 0 or ih <= 0:
                continue
            hj = b[j, 3] - b[j, 1]
            if iw * ih / area[i] > 0.9 and abs(b[i, 1] - b[j, 1]) < 0.15 * hj:
                keep[i] = False   # i is the smaller duplicate of j
                break
    if keep.all():
        return dets
    return Detections(dets.xyxy[keep], dets.conf[keep], dets.cls[keep],
                      dets.kpts[keep] if dets.kpts is not None else None)


def camera_label(video: dict | None) -> str | None:
    """Camera number of a sample video (its order in the sample list)."""
    order = (video or {}).get("order")
    return f"CAM-{int(order):02d}" if order else None


def camera_title(video: dict | None, source_type: str) -> str:
    """On-screen camera title burned into the result video, e.g. "CAM-03 · Contact centre"."""
    if source_type == "webcam":
        return "Webcam · Live"
    name = ((video or {}).get("name") or "Camera").split(" · ")[0][:28]
    label = camera_label(video)
    return f"{label} · {name}" if label else f"Camera · {name}"


def clock(ts: float) -> str:
    return dt.datetime.fromtimestamp(ts).strftime("%H:%M:%S")


def _base_time(record_start: str | None, now: float) -> float:
    """Clock time of the first video frame (configurable for uploaded videos)."""
    if record_start:
        try:
            hh, mm = [int(x) for x in str(record_start).split(":")[:2]]
            today = dt.datetime.fromtimestamp(now).replace(hour=hh, minute=mm, second=0, microsecond=0)
            return today.timestamp()
        except ValueError:
            pass
    return now


class ClientChannel:
    """One connected browser. Worker threads hand data to the asyncio loop."""

    def __init__(self, loop: asyncio.AbstractEventLoop):
        self.loop = loop
        self.queue: asyncio.Queue = asyncio.Queue()
        self.frame: bytes | None = None
        self.frame_pending = False
        self.closed = False

    def _call(self, fn, *args):
        if self.closed:
            return
        try:
            self.loop.call_soon_threadsafe(fn, *args)
        except RuntimeError:
            self.closed = True

    def send_json(self, text: str):
        self._call(self.queue.put_nowait, text)

    def send_frame(self, jpg: bytes):
        self._call(self._put_frame, jpg)

    def _put_frame(self, jpg: bytes):
        self.frame = jpg
        if not self.frame_pending:
            self.frame_pending = True
            self.queue.put_nowait(FRAME_TOKEN)


class Session:
    def __init__(self, sid: str, module: str, source_type: str, video: dict | None,
                 settings: dict, zones_key: str, replay_of: str | None = None):
        self.id = sid
        self.module = module
        self.source_type = source_type        # file | webcam | replay
        self.video = video
        self.settings = settings
        self.zones_key = zones_key
        self.replay_of = replay_of
        self.dir = config.SESSIONS_DIR / (replay_of or sid)
        self.status = "starting"
        self.error: str | None = None
        self.progress = 0.0
        self.fps = 0.0
        self.width = self.height = None
        self.created = time.time()
        self.base_time = time.time()
        self.stop_event = threading.Event()
        self.clients: set[ClientChannel] = set()
        self._clients_lock = threading.Lock()
        self._input: bytes | None = None
        self._input_lock = threading.Lock()
        self.input_event = threading.Event()
        self.last_input = time.time()
        self.thread: threading.Thread | None = None
        self._event_seq = 0
        self._reset_store()

    # ----------------------------------------------------------------- clients
    def _reset_store(self):
        self.store = {"events": [], "series": [], "kpis": {}, "desks": [], "timeline": [], "slots": [],
                      "records": [], "people_stats": [], "employees": [], "t": 0.0, "clock": "", "frame": 0}

    def info(self) -> dict:
        return {"id": self.id, "module": self.module, "source_type": self.source_type,
                "video_id": (self.video or {}).get("id"), "video_name": (self.video or {}).get("name"),
                "status": self.status, "error": self.error, "progress": round(self.progress, 4),
                "fps": round(self.fps, 1), "width": self.width, "height": self.height,
                "replay_of": self.replay_of, "created": self.created}

    def attach(self, ch: ClientChannel):
        with self._clients_lock:
            self.clients.add(ch)
            ch.send_json(dumps({"type": "snapshot", "session": self.info(), **self.store}))

    def detach(self, ch: ClientChannel):
        ch.closed = True
        with self._clients_lock:
            self.clients.discard(ch)

    def _broadcast(self, text: str | None = None, jpg: bytes | None = None):
        with self._clients_lock:
            clients = list(self.clients)
        for c in clients:
            if text is not None:
                c.send_json(text)
            if jpg is not None:
                c.send_frame(jpg)

    def _set_status(self, status: str, error: str | None = None):
        self.status = status
        if error:
            self.error = error
        self._broadcast(dumps({"type": "status", "session": self.info()}))

    def push_input(self, data: bytes):
        with self._input_lock:
            self._input = data
        self.last_input = time.time()
        self.input_event.set()

    def _take_input(self) -> bytes | None:
        with self._input_lock:
            d, self._input = self._input, None
        self.input_event.clear()
        return d

    def _publish(self, msg: dict, jpg: bytes | None):
        st = self.store
        if msg.get("events"):
            st["events"].extend(msg["events"])
            if len(st["events"]) > 3000:
                del st["events"][:-3000]
        if msg.get("series_points"):
            st["series"].extend(msg["series_points"])
        for k in ("kpis", "desks", "timeline", "slots", "records", "people_stats", "employees"):
            if k in msg:
                st[k] = msg[k]
        st["t"], st["clock"], st["frame"] = msg.get("t", 0), msg.get("clock", ""), msg.get("frame", 0)
        self._broadcast(dumps(msg), jpg)

    # --------------------------------------------------------------- lifecycle
    def start(self):
        target = self._run_replay if self.source_type == "replay" else self._run_analysis
        self.thread = threading.Thread(target=target, name=f"session-{self.id}", daemon=True)
        self.thread.start()

    def stop(self):
        self.stop_event.set()
        self.input_event.set()

    @property
    def active(self) -> bool:
        return self.status in ("starting", "loading", "running", "replay")

    # ---------------------------------------------------------------- analysis
    def _run_analysis(self):
        db = get_db()
        cap = None
        run = None
        try:
            self._set_status("loading")
            hub.ensure(self.module)
            s = self.settings
            if self.source_type == "file":
                src_fps = float(self.video.get("fps") or 25.0)
                total = int(self.video.get("frames") or 0)
                step = max(1, int(round(src_fps / max(1.0, s["analysis_fps"]))))
                eff_fps = src_fps / step
                cap = FileSource(self.video["path"], step, src_fps)
                self.base_time = _base_time(s.get("record_start"), self.created)
            else:
                total = 0
                eff_fps = s["analysis_fps"]
                self.base_time = self.created
            run = self._new_run(eff_fps)
            self.dir.mkdir(parents=True, exist_ok=True)
            (self.dir / "snaps").mkdir(exist_ok=True)
            db.update_session(self.id, base_time=self.base_time, status="running")
            self._set_status("running")

            wall_start = time.time()
            t_first = None
            proc_time_ema = None
            mem_failures = 0
            frame_idx = -1
            self.last_input = time.time()   # model loading may take a while on the first start

            while not self.stop_event.is_set():
                # ---------------- acquire a frame
                if self.source_type == "file":
                    item = cap.next()
                    if item is None:
                        break
                    frame_idx, t, frame = item
                    if t_first is None:
                        t_first = t
                    t = max(0.0, t - t_first)   # some files start at a non-zero timestamp
                    if s.get("realtime", True):
                        delay = (wall_start + t) - time.time()
                        while delay > 0 and not self.stop_event.is_set():
                            time.sleep(min(delay, 0.05))
                            delay = (wall_start + t) - time.time()
                    if total:
                        self.progress = min(1.0, (frame_idx + 1) / total)
                else:
                    if not self.input_event.wait(0.5):
                        if time.time() - self.last_input > 20:
                            log.info("webcam session %s: no frames for 20 s, stopping", self.id)
                            break
                        continue
                    data = self._take_input()
                    if not data:
                        continue
                    frame = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR)
                    if frame is None:
                        continue
                    t = time.time() - self.created

                # ---------------- process (robust against temporary low memory)
                t0 = time.perf_counter()
                try:
                    self._process_frame(run, frame, t, db)
                    mem_failures = 0
                except MemoryError as exc:
                    mem_failures += 1
                    log.warning("session %s: out of memory on a frame (%s), skipping", self.id, exc)
                    if mem_failures > 25:
                        raise RuntimeError("The computer is out of memory. Close other programs and try again.")
                    time.sleep(0.5)
                    continue
                except SystemError as exc:  # OpenCV wraps allocation failures in SystemError
                    if "memory" not in repr(exc.__cause__ or exc).lower() and "allocate" not in repr(exc.__cause__ or exc).lower():
                        raise
                    mem_failures += 1
                    log.warning("session %s: out of memory on a frame (%s), skipping", self.id, exc)
                    if mem_failures > 25:
                        raise RuntimeError("The computer is out of memory. Close other programs and try again.")
                    time.sleep(0.5)
                    continue
                dt_proc = time.perf_counter() - t0
                proc_time_ema = dt_proc if proc_time_ema is None else 0.85 * proc_time_ema + 0.15 * dt_proc
                self.fps = min(eff_fps if self.source_type == "file" and s.get("realtime", True) else 99.0,
                               1.0 / max(1e-3, proc_time_ema))

            if self.source_type == "file" and run.n_out == 0 and not self.stop_event.is_set():
                raise RuntimeError("No frames could be read from this video (unsupported codec or damaged file).")

            # ---------------- finished
            stopped = self.stop_event.is_set()
            summary = {}
            ana = run.ana
            if ana is not None:
                t_end = self.store.get("t", 0.0)
                summary = {"kpis": ana.kpis(), "duration": t_end}
                if self.module == "employee":
                    summary["desks"] = ana.desks_report(t_end)
                    summary["timeline"] = ana.timeline()
                    summary["employees"] = ana.employees_report(t_end)
                else:
                    summary["slots"] = ana.slots_report()
            if self.source_type == "file" and not stopped:
                self.progress = 1.0
            if run.writer is not None:      # finish the result video before it is offered for replay
                run.writer.release()
                run.writer = None
            db.update_session(self.id, status="stopped" if stopped else "completed", finished_at=time.time(),
                              frames=run.n_out, has_replay=1 if run.n_out > 0 else 0, summary_json=dumps(summary))
            self._set_status("stopped" if stopped else "completed")
        except Exception as exc:  # runtime failures are reported to the UI
            log.error("session %s failed: %s\n%s", self.id, exc, traceback.format_exc())
            db.update_session(self.id, status="error", finished_at=time.time())
            self._set_status("error", str(exc))
        finally:
            if cap is not None:
                cap.close()
            if run is not None:
                if run.writer is not None:
                    run.writer.release()
                if run.states is not None:
                    run.states.close()

    def _new_run(self, eff_fps: float):
        """Per-session processing state (tracker, analyzer, outputs)."""
        import supervision as sv
        from trackers import ByteTrackTracker

        s = self.settings
        conf_thr = s["person_conf"] if self.module == "employee" else s["vehicle_conf"]
        zones_cfg = zones_mod.load(self.zones_key)
        gate_default = False
        if self.module == "parking" and not zones_cfg.get("gate"):
            zones_cfg["gate"] = dict(DEFAULT_GATE)
            gate_default = True
        title = camera_title(self.video, self.source_type)
        if self.source_type == "webcam":
            title = "LIVE WEBCAM · " + ("Employee" if self.module == "employee" else "Parking")
        return SimpleNamespace(
            sv=sv,
            tracker=ByteTrackTracker(
                lost_track_buffer=max(10, int(round(3.0 * eff_fps))),   # keep lost tracks ~3 s
                frame_rate=max(1.0, eff_fps),
                track_activation_threshold=conf_thr + 0.05,
                high_conf_det_threshold=conf_thr,
                minimum_consecutive_frames=2,
                minimum_iou_threshold=0.2,   # stricter than default: avoids ID swaps between overlapping objects
            ),
            low_thr=max(0.15, conf_thr - 0.15),   # weaker detections only help keep existing tracks
            eff_fps=eff_fps, zones_cfg=zones_cfg, gate_default=gate_default, title=title,
            ana=None, pz=None, writer=None, states=None, n_out=0,
            last_series=0, last_records_v=-1, last_timeline=-10.0, saved_snap={},
        )

    def _process_frame(self, run, frame: np.ndarray, t: float, db) -> None:
        """Detect, track, analyse, draw, publish and record one frame."""
        s = self.settings
        sv = run.sv
        H, W = frame.shape[:2]
        scale = 1.0
        proc = frame
        if W > config.MAX_PROCESS_WIDTH:
            scale = W / config.MAX_PROCESS_WIDTH
            proc = cv2.resize(frame, (config.MAX_PROCESS_WIDTH, int(round(H / scale))), interpolation=cv2.INTER_AREA)
        ph, pw = proc.shape[:2]
        intro = []
        if run.ana is None:
            self.width, self.height = pw, ph
            db.update_session(self.id, width=pw, height=ph, fps=run.eff_fps)
            run.pz = zones_mod.to_pixels(run.zones_cfg, pw, ph)
            if self.module == "employee":
                roster = employees_mod.load()
                desk_emp = employees_mod.desk_assignments(run.zones_cfg.get("workstations", []), roster)
                run.ana = EmployeeAnalyzer(run.pz, s, (pw, ph), roster, desk_emp)
            else:
                run.ana = ParkingAnalyzer(run.pz, s, hub.plates)
            run.writer = VideoOut(self.dir / "annotated.mp4", max(1.0, run.eff_fps), pw, ph)
            run.states = open(self.dir / "states.jsonl", "w", encoding="utf-8")
            if self.module == "employee" and not run.pz.workstations:
                intro.append("No workstations drawn: activities are detected, presence needs workstation zones (Zone Editor).")
            if run.gate_default:
                intro.append("No gate line drawn: a default line across the frame is used (draw your own in Zone Editor).")
            if self.module == "parking" and not run.pz.slots:
                intro.append("No parking slots drawn: occupancy uses entries minus exits.")
        ana, pz = run.ana, run.pz

        # ---------------- detection + tracking
        if self.module == "employee":
            dets = _drop_nested_people(hub.pose(proc, conf=run.low_thr))
        else:
            dets = hub.vehicle(proc, conf=run.low_thr, classes=set(config.VEHICLE_CLASSES))
            if self.source_type == "webcam" or s.get("plates_direct"):
                dets = _add_bare_plates(dets, hub.plates.detect_plates(proc))
        sv_d = sv.Detections(xyxy=dets.xyxy.astype(np.float32), confidence=dets.conf.astype(np.float32),
                             class_id=dets.cls.astype(int), data={"idx": np.arange(len(dets))})
        tracked = run.tracker.update(sv_d, timestamp=t)
        if len(tracked) and tracked.tracker_id is not None:
            tracked = tracked[tracked.tracker_id >= 0]
        if len(tracked) == 0 or tracked.tracker_id is None:
            tracked = sv.Detections(xyxy=np.zeros((0, 4), np.float32), confidence=np.zeros((0,), np.float32),
                                    class_id=np.zeros((0,), int), tracker_id=np.zeros((0,), int),
                                    data={"idx": np.zeros((0,), int)})
        ids = tracked.tracker_id.astype(int) + 1   # show IDs starting at 1
        idx = np.asarray(tracked.data.get("idx", np.zeros((0,), int))).astype(int)

        # ---------------- analysis
        if self.module == "employee":
            kp = dets.kpts[idx] if dets.kpts is not None and len(idx) else None
            events = ana.update(t, tracked.xyxy, ids, kp)
        else:
            events = ana.update(t, frame, scale, tracked.xyxy, ids, tracked.class_id)

        # ---------------- overlay
        vis = proc.copy() if proc is frame else proc
        if self.module == "employee":
            draw_employee(vis, ana.people(), ana.desks_report(t), pz)
        else:
            draw_parking(vis, ana.vehicles(), ana.slots_report(), pz, ana.gate_flash, t)
        osd(vis, run.title, clock(self.base_time + t) if self.source_type == "file" else clock(time.time()))
        ok, buf = cv2.imencode(".jpg", vis, [cv2.IMWRITE_JPEG_QUALITY, 80])
        jpg = buf.tobytes() if ok else None

        # ---------------- events, records, state message
        for m in reversed(intro):
            events.insert(0, {"t": t, "category": "system", "type": "notice", "subject": "System",
                              "zone": None, "level": "info", "message": m})
        pub_events = []
        for e in events:
            self._event_seq += 1
            e["id"] = self._event_seq
            e["t_wall"] = self.base_time + e["t"]
            e["clock"] = clock(e["t_wall"])
            e["frame"] = run.n_out
            pub_events.append({k: e.get(k) for k in ("id", "t", "clock", "category", "type", "subject",
                                                     "zone", "level", "message")})
        if events:
            db.add_events(self.id, events)

        msg = {"type": "state", "frame": run.n_out, "t": round(t, 2),
               "clock": clock(self.base_time + t), "progress": round(self.progress, 4),
               "fps": round(self.fps, 1), "kpis": ana.kpis(), "events": pub_events}
        if len(ana.series) > run.last_series:
            msg["series_points"] = ana.series[run.last_series:]
            run.last_series = len(ana.series)
        if self.module == "employee":
            msg["desks"] = ana.desks_report(t)
            if t - run.last_timeline >= 1.0:
                msg["timeline"] = ana.timeline()
                msg["people_stats"] = ana.people_stats()
                msg["employees"] = ana.employees_report(t)
                run.last_timeline = t
        else:
            msg["slots"] = ana.slots_report()
            if ana.records_version != run.last_records_v:
                run.last_records_v = ana.records_version
                msg["records"] = self._public_records(ana, run.saved_snap, db)
        self._publish(msg, jpg)

        # ---------------- replay recording
        run.writer.write(vis)
        run.states.write(dumps(msg) + "\n")
        run.n_out += 1

    def _public_records(self, ana: ParkingAnalyzer, saved: dict, db) -> list[dict]:
        out = []
        for r in ana.records_list():
            key = r["key"]
            ver = r.get("snap_version", 0)
            # write the images whenever they appear or change (not only on version changes)
            sig = (ver, len(r.get("snapshot") or b""), len(r.get("plate_snapshot") or b""))
            if saved.get(key) != sig:
                if r.get("snapshot"):
                    (self.dir / "snaps" / f"{key}_v.jpg").write_bytes(r["snapshot"])
                if r.get("plate_snapshot"):
                    (self.dir / "snaps" / f"{key}_p.jpg").write_bytes(r["plate_snapshot"])
                saved[key] = sig
            ver = f"{ver}-{sig[1]}-{sig[2]}"
            sid = self.replay_of or self.id
            pub = {"key": key, "track_id": r["track_id"], "event": r["event"], "plate": r.get("plate"),
                   "plate_conf": r.get("plate_conf"), "vehicle_type": r.get("vehicle_type"),
                   "t": round(r["t"], 2), "clock": clock(self.base_time + r["t"]), "duration": r.get("duration"),
                   "snapshot_url": f"/api/sessions/{sid}/snaps/{key}_v.jpg?v={ver}" if r.get("snapshot") else None,
                   "plate_url": f"/api/sessions/{sid}/snaps/{key}_p.jpg?v={ver}" if r.get("plate_snapshot") else None}
            out.append(pub)
            db.upsert_vehicle(self.id, {**pub, "t_wall": self.base_time + r["t"],
                                        "snapshot": pub["snapshot_url"], "plate_snapshot": pub["plate_url"]})
        return out

    # ------------------------------------------------------------------ replay
    def _run_replay(self):
        cap = None
        try:
            video_path = self.dir / "annotated.mp4"
            states_path = self.dir / "states.jsonl"
            if not video_path.exists() or not states_path.exists():
                raise RuntimeError("No saved results for this session.")
            lines = states_path.read_text(encoding="utf-8").splitlines()
            cap = cv2.VideoCapture(str(video_path))
            total = len(lines)
            self._set_status("replay")
            start = time.time()
            t0 = None
            for i, line in enumerate(lines):
                if self.stop_event.is_set():
                    break
                ok, frame = cap.read()
                if not ok:
                    break
                msg = json.loads(line)
                t = float(msg.get("t", 0.0))
                if t0 is None:
                    t0 = t
                if self.width is None:
                    self.height, self.width = frame.shape[:2]
                delay = start + (t - t0) - time.time()
                while delay > 0 and not self.stop_event.is_set():
                    time.sleep(min(delay, 0.05))
                    delay = start + (t - t0) - time.time()
                self.progress = (i + 1) / total
                msg["progress"] = round(self.progress, 4)
                ok, buf = cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, 82])
                self._publish(msg, buf.tobytes() if ok else None)
            self._set_status("stopped" if self.stop_event.is_set() else "completed")
        except Exception as exc:  # pragma: no cover
            log.error("replay %s failed: %s", self.id, exc)
            self._set_status("error", str(exc))
        finally:
            if cap is not None:
                cap.release()


class SessionManager:
    def __init__(self):
        self.sessions: dict[str, Session] = {}
        self._lock = threading.Lock()

    def _stop_active(self):
        for s in list(self.sessions.values()):
            if s.active:
                s.stop()
        for s in list(self.sessions.values()):
            if s.thread and s.thread.is_alive():
                s.thread.join(timeout=5)

    def _gc(self):
        done = [s for s in self.sessions.values() if not s.active]
        done.sort(key=lambda s: s.created)
        for s in done[:-6]:
            self.sessions.pop(s.id, None)

    def create(self, module: str, source_type: str, video_id: str | None, settings: dict) -> Session:
        with self._lock:
            video = None
            if source_type == "file":
                video = videos.get_video(video_id or "")
                if not video:
                    raise ValueError("Video not found.")
                zones_key = video["id"]
            else:
                zones_key = "webcam"
            self._stop_active()
            self._gc()
            sid = dt.datetime.now().strftime("%Y%m%d-%H%M%S-") + uuid.uuid4().hex[:4]
            sess = Session(sid, module, source_type, video, settings, zones_key)
            get_db().create_session({
                "id": sid, "module": module, "source_type": source_type,
                "video_id": (video or {}).get("id"), "video_name": (video or {}).get("name") or "Live webcam",
                "status": "starting", "created_at": sess.created, "settings_json": dumps(settings),
            })
            self.sessions[sid] = sess
            sess.start()
            return sess

    def replay(self, sid: str) -> Session:
        with self._lock:
            row = get_db().get_session(sid)
            if not row or not row.get("has_replay"):
                raise ValueError("This session has no saved results to replay.")
            self._stop_active()
            self._gc()
            video = videos.get_video(row["video_id"]) if row.get("video_id") else None
            rid = f"replay-{sid}-{uuid.uuid4().hex[:4]}"
            sess = Session(rid, row["module"], "replay", video or {"id": None, "name": row.get("video_name")},
                           {}, "", replay_of=sid)
            sess.base_time = row.get("base_time") or row["created_at"]
            self.sessions[rid] = sess
            sess.start()
            return sess

    def get(self, sid: str) -> Session | None:
        return self.sessions.get(sid)

    def stop(self, sid: str) -> bool:
        s = self.sessions.get(sid)
        if not s:
            return False
        s.stop()
        return True

    def active(self) -> Session | None:
        for s in self.sessions.values():
            if s.active:
                return s
        return None

    def shutdown(self):
        for s in list(self.sessions.values()):
            s.stop()


manager = SessionManager()
