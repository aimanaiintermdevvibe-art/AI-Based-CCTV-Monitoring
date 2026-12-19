"""End-to-end test against the running server (HTTP + WebSocket).

1. waits for the AI models
2. processes every sample video (also creates the pre-processed demo sessions)
3. simulates a live webcam by streaming JPEG frames over the WebSocket
4. replays a saved session
5. checks CSV exports and snapshots

Usage: python scripts/e2e_test.py [--base http://127.0.0.1:8000] [--only name-substring]
"""
from __future__ import annotations

import argparse
import asyncio
import json
import sys
import time
import urllib.request
from pathlib import Path

import cv2
import websockets

ROOT = Path(__file__).resolve().parents[1]


def http(base, method, path, body=None):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(base + path, data=data, method=method,
                                 headers={"Content-Type": "application/json"} if data else {})
    with urllib.request.urlopen(req, timeout=60) as r:
        raw = r.read()
        ctype = r.headers.get("Content-Type", "")
        return json.loads(raw) if "json" in ctype else raw


async def watch(base, sid, timeout=900, feed=None):
    """Collect messages until the session ends. feed: async fn(ws) sending webcam frames."""
    uri = base.replace("http", "ws") + f"/ws/{sid}"
    stats = {"frames": 0, "states": 0, "events": 0, "status": None, "last": None, "records": []}
    async with websockets.connect(uri, max_size=None) as ws:
        sender = asyncio.create_task(feed(ws)) if feed else None
        t0 = time.time()
        try:
            while time.time() - t0 < timeout:
                try:
                    msg = await asyncio.wait_for(ws.recv(), timeout=60)
                except asyncio.TimeoutError:
                    print("   timeout waiting for messages")
                    break
                if isinstance(msg, bytes):
                    stats["frames"] += 1
                    continue
                m = json.loads(msg)
                if m["type"] in ("snapshot", "status"):
                    stats["status"] = m["session"]["status"]
                    if m["type"] == "status" and stats["status"] in ("completed", "stopped", "error"):
                        if stats["status"] == "error":
                            print("   ERROR:", m["session"].get("error"))
                        break
                elif m["type"] == "state":
                    stats["states"] += 1
                    stats["events"] += len(m.get("events", []))
                    stats["last"] = m
                    if m.get("records") is not None:
                        stats["records"] = m["records"]
                    if m.get("employees") is not None:
                        stats["employees"] = m["employees"]
                elif m["type"] == "error":
                    print("   WS error:", m)
                    break
        finally:
            if sender:
                sender.cancel()
    return stats


async def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="http://127.0.0.1:8000")
    ap.add_argument("--only", default=None)
    ap.add_argument("--skip-files", action="store_true")
    a = ap.parse_args()
    base = a.base
    ok_all = True

    print("waiting for models…")
    for _ in range(300):
        h = http(base, "GET", "/api/health")
        if h["models"]["state"] == "ready":
            break
        time.sleep(2)
    print("models:", json.dumps(h["models"]["loaded"]), "errors:", h["models"]["errors"])
    if h["models"]["errors"]:
        ok_all = False

    vids = http(base, "GET", "/api/videos")
    samples = [v for v in vids if v.get("sample") and (not a.only or a.only.lower() in v["name"].lower())]
    done_sessions = []
    if not a.skip_files:
        for v in samples:
            t0 = time.time()
            info = http(base, "POST", "/api/sessions", {"module": v["module"], "source": "file", "video_id": v["id"],
                                                        "settings": {"realtime": False,
                                                                     "record_start": "09:00" if v["module"] == "employee" else "08:30"}})
            st = await watch(base, info["id"])
            el = time.time() - t0
            k = (st["last"] or {}).get("kpis", {})
            print(f"[{st['status']}] {v['name']}: {st['states']} states, {st['frames']} frames, {st['events']} events,"
                  f" {el:.0f}s ({st['states'] / max(el, 1):.1f} fps)")
            print("    kpis:", json.dumps(k))
            if v["module"] == "parking":
                for r in st["records"]:
                    print(f"    {r['clock']} {r['event']:5s} {r['vehicle_type']:10s} {r['plate']} {r['plate_conf']}")
            else:
                for d in (st["last"] or {}).get("desks", []):
                    print(f"    {d['name']}: {d['state']} present={d['present_total']}s away={d['away_total']}s breaks={d['breaks']}")
                for e in st.get("employees", []):
                    print(f"    {e['name']:14s} ({e['desk']}): {e['status']:8s} working={e['working']}s idle={e['idle']}s "
                          f"away={e['away']}s util={e['utilisation']}%")
            if st["status"] != "completed" or st["states"] == 0:
                ok_all = False
            done_sessions.append((info["id"], v["module"], st))

        # exports + snapshots
        for sid, module, st in done_sessions:
            ev = http(base, "GET", f"/api/sessions/{sid}/export/events.csv")
            kind = "vehicles.csv" if module == "parking" else "workstations.csv"
            ex = http(base, "GET", f"/api/sessions/{sid}/export/{kind}")
            snaps = 0
            for r in st["records"]:
                for u in (r.get("snapshot_url"), r.get("plate_url")):
                    if u:
                        try:
                            http(base, "GET", u)
                            snaps += 1
                        except Exception as exc:  # noqa: BLE001
                            print("    SNAPSHOT FAILED", u, exc)
                            ok_all = False
            print(f"    exports {sid}: events.csv {len(ev)} bytes, {kind} {len(ex)} bytes, {snaps} snapshots OK")
            # camera wall: compact timeline + browser-playable video (byte ranges)
            try:
                wall = http(base, "GET", f"/api/sessions/{sid}/wall")
                req = urllib.request.Request(base + f"/api/sessions/{sid}/video", headers={"Range": "bytes=0-1023"})
                with urllib.request.urlopen(req, timeout=120) as r:
                    code, head = r.status, r.read(16)
                ok_wall = wall["frames"] == st["states"] and code == 206 and b"ftyp" in head
                print(f"    wall {sid}: {wall['frames']} frames, {len(wall['events'])} events, video range {code} -> {'OK' if ok_wall else 'FAIL'}")
                if not ok_wall:
                    ok_all = False
            except Exception as exc:  # noqa: BLE001
                print("    WALL FAILED", sid, exc)
                ok_all = False

    # ------------------------------------------------------------ webcam
    print("webcam simulation…")
    info = http(base, "POST", "/api/sessions", {"module": "employee", "source": "webcam", "settings": {}})
    cap = cv2.VideoCapture(str(ROOT / "samples_raw" / "emp_coworkers.mp4"))

    async def feed(ws):
        n = 0
        while n < 70:
            ok, f = cap.read()
            if not ok:
                break
            for _ in range(2):
                cap.grab()
            f = cv2.resize(f, (960, 540))
            ok, buf = cv2.imencode(".jpg", f, [cv2.IMWRITE_JPEG_QUALITY, 80])
            await ws.send(buf.tobytes())
            n += 1
            await asyncio.sleep(0.1)
        http(base, "POST", f"/api/sessions/{info['id']}/stop")

    t0 = time.time()
    st = await watch(base, info["id"], timeout=120, feed=feed)
    el = time.time() - t0
    print(f"[{st['status']}] webcam employee: {st['states']} processed frames in {el:.0f}s ({st['states'] / el:.1f} fps),"
          f" kpis {json.dumps((st['last'] or {}).get('kpis', {}).get('counts'))}")
    if st["states"] < 10:
        ok_all = False

    # parking webcam with a plate image (no vehicle) -> direct plate detection
    info = http(base, "POST", "/api/sessions", {"module": "parking", "source": "webcam", "settings": {}})
    cap2 = cv2.VideoCapture(str(ROOT / "samples_raw" / "park_gate_exit.mp4"))
    cap2.set(cv2.CAP_PROP_POS_MSEC, 4000)
    ok, frame = cap2.read()
    plate_only = frame[780:1000, 300:900].copy()   # crop around the plate, no full car visible

    async def feed2(ws):
        for i in range(40):
            canvas = cv2.resize(plate_only, (960, 352))
            ok, buf = cv2.imencode(".jpg", canvas, [cv2.IMWRITE_JPEG_QUALITY, 85])
            await ws.send(buf.tobytes())
            await asyncio.sleep(0.12)
        http(base, "POST", f"/api/sessions/{info['id']}/stop")

    st = await watch(base, info["id"], timeout=90, feed=feed2)
    print(f"[{st['status']}] webcam parking (plate held to camera): {st['states']} frames, events {st['events']}")

    # ------------------------------------------------------------ replay
    if done_sessions:
        sid = done_sessions[0][0]
        t0 = time.time()
        rp = http(base, "POST", f"/api/sessions/{sid}/replay")
        st = await watch(base, rp["id"], timeout=300)
        print(f"[{st['status']}] replay of {sid}: {st['frames']} frames, {st['states']} states in {time.time() - t0:.0f}s")
        if st["status"] != "completed":
            ok_all = False

    print("\nE2E RESULT:", "PASS" if ok_all else "FAIL")
    return 0 if ok_all else 1


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
