"""Run the real session pipeline on a video without the web UI (for testing / tuning).

Saves annotated frames as JPG every N seconds and prints KPIs and events.

Usage: python scripts/run_offline.py VIDEO --module employee|parking [--zones zones.json]
       [--seconds 30] [--out folder] [--every 3] [--set key=value ...]
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
os.environ.setdefault("CCTV_DATA", str(Path(tempfile.gettempdir()) / "cctv_offline_data"))
sys.path.insert(0, str(ROOT / "backend"))

from app import config, videos  # noqa: E402
from app import zones as zones_mod  # noqa: E402
from app.sessions import Session  # noqa: E402


class CaptureSession(Session):
    def __init__(self, *a, out: Path, every: float, max_t: float, **kw):
        super().__init__(*a, **kw)
        self.out, self.every, self.max_t = out, every, max_t
        self.next_save = 0.0
        self.last = None
        self.all_events = []
        self.frames = 0

    def _publish(self, msg, jpg):
        super()._publish(msg, None)
        self.frames += 1
        self.last = msg
        for e in msg.get("events", []):
            self.all_events.append(e)
            print(f"  [{e['clock']}] {e['message']}", flush=True)
        t = msg.get("t", 0)
        if jpg and t >= self.next_save:
            self.next_save = t + self.every
            (self.out / f"frame_{t:06.1f}.jpg").write_bytes(jpg)
        if t >= self.max_t:
            self.stop_event.set()

    def _broadcast(self, text=None, jpg=None):
        pass


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("video")
    ap.add_argument("--module", default="employee")
    ap.add_argument("--zones")
    ap.add_argument("--seconds", type=float, default=30)
    ap.add_argument("--every", type=float, default=3)
    ap.add_argument("--out", default=None)
    ap.add_argument("--set", nargs="*", default=[])
    a = ap.parse_args()
    out = Path(a.out or (Path(tempfile.gettempdir()) / "cctv_offline_out" / Path(a.video).stem))
    out.mkdir(parents=True, exist_ok=True)
    for f in out.glob("frame_*.jpg"):
        f.unlink()
    info = videos.probe(Path(a.video))
    info.pop("_thumb")
    video = {"id": "offline", "name": Path(a.video).stem, "path": str(Path(a.video).resolve()), **info}
    key = "offline_" + Path(a.video).stem
    if a.zones:
        zones_mod.save(key, json.loads(Path(a.zones).read_text()))
    else:
        zones_mod.save(key, {})
    overrides = {"realtime": False}
    for kv in a.set:
        k, v = kv.split("=", 1)
        overrides[k] = json.loads(v) if v[:1] in "0123456789-[{tf\"" else v
    settings = config.merged_settings(overrides)
    from app.db import get_db
    sid = f"offline-{int(time.time())}"
    get_db().create_session({"id": sid, "module": a.module, "source_type": "file", "video_id": "offline",
                             "video_name": video["name"], "status": "starting", "created_at": time.time()})
    s = CaptureSession(sid, a.module, "file", video, settings, key, out=out, every=a.every, max_t=a.seconds)
    t0 = time.time()
    s._run_analysis()
    el = time.time() - t0
    print(f"\nstatus={s.status} error={s.error} frames={s.frames} wall={el:.1f}s "
          f"fps={s.frames / max(el, 1e-6):.1f} video={info['width']}x{info['height']}@{info['fps']}")
    if s.last:
        print("KPIs:", json.dumps(s.last.get("kpis")))
        if s.last.get("desks"):
            print("Desks:", json.dumps(s.last["desks"]))
    if s.store.get("records"):
        print("Records:")
        for r in s.store["records"]:
            print("  ", r["clock"], r["event"], r["plate"], r["plate_conf"], r["vehicle_type"])
    print("frames saved in", out)


if __name__ == "__main__":
    main()
