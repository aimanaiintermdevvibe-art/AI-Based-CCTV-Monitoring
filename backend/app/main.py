"""FastAPI application: REST API, WebSocket streaming and the dashboard UI."""
from __future__ import annotations

import asyncio
import csv
import io
import logging
import re
import shutil
import tempfile
import threading
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, File, HTTPException, UploadFile, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, JSONResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from . import __version__, config, videos
from . import employees as employees_mod
from . import walls
from . import zones as zones_mod
from .db import get_db, row_to_public
from .models import hub
from .sessions import FRAME_TOKEN, ClientChannel, camera_label, manager
from .videoout import playable_video

log = logging.getLogger("cctv.api")
_SAFE_NAME = re.compile(r"^[A-Za-z0-9_\-]+\.jpg$")


@asynccontextmanager
async def lifespan(app: FastAPI):
    get_db()
    threading.Thread(target=hub.preload, name="preload-models", daemon=True).start()
    yield
    manager.shutdown()


app = FastAPI(title="AI-Based CCTV Monitoring", version=__version__, lifespan=lifespan)


# ------------------------------------------------------------------- status
@app.get("/api/health")
def health():
    act = manager.active()
    return {"ok": True, "version": __version__, "models": hub.status(),
            "active_session": act.info() if act else None}


@app.get("/api/settings")
def settings():
    return config.DEFAULT_SETTINGS


# ------------------------------------------------------------------- videos
@app.get("/api/videos")
def list_videos():
    return videos.list_videos()


@app.post("/api/videos")
async def upload_video(file: UploadFile = File(...)):
    name = Path(file.filename or "video.mp4").name
    ext = Path(name).suffix.lower()
    if ext not in config.ALLOWED_VIDEO_EXT:
        raise HTTPException(400, f"Unsupported file type '{ext or '?'}'. Please upload MP4, AVI, MOV or MKV.")
    tmp_dir = Path(tempfile.mkdtemp(dir=config.DATA_DIR))
    tmp = tmp_dir / f"upload{ext}"
    try:
        with open(tmp, "wb") as fh:
            while True:
                chunk = await file.read(4 * 1024 * 1024)
                if not chunk:
                    break
                fh.write(chunk)
        meta = await asyncio.to_thread(videos.add_video, tmp, name)
        return meta
    except ValueError as exc:
        raise HTTPException(400, str(exc))
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)


@app.get("/api/videos/{vid}/thumb")
def video_thumb(vid: str):
    p = videos.thumb_path(vid)
    if not p.exists():
        raise HTTPException(404, "Thumbnail not found")
    return FileResponse(p, media_type="image/jpeg", headers={"Cache-Control": "no-cache"})


@app.delete("/api/videos/{vid}")
def delete_video(vid: str):
    if not videos.delete_video(vid):
        raise HTTPException(400, "This video cannot be deleted.")
    return {"ok": True}


# ---------------------------------------------------------------- employees
@app.get("/api/employees")
def get_employees():
    return employees_mod.load()


@app.put("/api/employees")
def put_employees(body: list[dict]):
    try:
        return employees_mod.save(body)
    except ValueError as exc:
        raise HTTPException(400, str(exc))


# -------------------------------------------------------------------- zones
@app.get("/api/zones/{key}")
def get_zones(key: str):
    return zones_mod.load(key)


@app.put("/api/zones/{key}")
def put_zones(key: str, body: dict):
    return zones_mod.save(key, body)


# ----------------------------------------------------------------- sessions
class SessionRequest(BaseModel):
    module: str
    source: str               # file | webcam
    video_id: str | None = None
    settings: dict | None = None


@app.post("/api/sessions")
def create_session(req: SessionRequest):
    if req.module not in ("employee", "parking"):
        raise HTTPException(400, "Unknown module")
    if req.source not in ("file", "webcam"):
        raise HTTPException(400, "Unknown source")
    try:
        s = manager.create(req.module, req.source, req.video_id, config.merged_settings(req.settings))
    except ValueError as exc:
        raise HTTPException(400, str(exc))
    return s.info()


@app.get("/api/sessions")
def list_sessions():
    rows = [row_to_public(r) for r in get_db().list_sessions(60)]
    for r in rows:
        r.pop("settings", None)
        live = manager.get(r["id"])
        if live:
            r["status"] = live.status
            r["progress"] = live.progress
    return rows


@app.get("/api/sessions/{sid}")
def get_session(sid: str):
    live = manager.get(sid)
    if live:
        return live.info()
    row = get_db().get_session(sid)
    if not row:
        raise HTTPException(404, "Session not found")
    return row_to_public(row)


@app.post("/api/sessions/{sid}/stop")
def stop_session(sid: str):
    if not manager.stop(sid):
        raise HTTPException(404, "Session not running")
    return {"ok": True}


@app.post("/api/sessions/{sid}/replay")
def replay_session(sid: str):
    try:
        return manager.replay(sid).info()
    except ValueError as exc:
        raise HTTPException(400, str(exc))


@app.delete("/api/sessions/{sid}")
def delete_session(sid: str):
    live = manager.get(sid)
    if live and live.active:
        raise HTTPException(400, "Stop the session before deleting it.")
    get_db().delete_session(sid)
    shutil.rmtree(config.SESSIONS_DIR / sid, ignore_errors=True)
    return {"ok": True}


@app.get("/api/sessions/{sid}/snaps/{name}")
def session_snapshot(sid: str, name: str):
    if not _SAFE_NAME.match(name) or "/" in sid or "\\" in sid or ".." in sid:
        raise HTTPException(400, "Bad name")
    p = config.SESSIONS_DIR / sid / "snaps" / name
    if not p.exists():
        raise HTTPException(404, "Not found")
    return FileResponse(p, media_type="image/jpeg")


def _session_dir(sid: str):
    if not sid or "/" in sid or "\\" in sid or ".." in sid:
        raise HTTPException(400, "Bad session id")
    return config.SESSIONS_DIR / sid


@app.get("/api/sessions/{sid}/video")
def session_video(sid: str):
    """Result video of a finished session (H.264, playable in the browser)."""
    d = _session_dir(sid)
    live = manager.get(sid)
    if live and live.active and live.source_type != "replay":
        raise HTTPException(409, "The session is still running.")
    path = playable_video(d)
    if path is None:
        raise HTTPException(404, "No result video for this session.")
    return FileResponse(path, media_type="video/mp4", headers={"Cache-Control": "no-cache"})


@app.get("/api/sessions/{sid}/wall")
def session_wall(sid: str):
    """Compact per-frame statistics and events for the camera wall."""
    d = _session_dir(sid)
    row = get_db().get_session(sid)
    if not row or not row.get("has_replay"):
        raise HTTPException(404, "This session has no saved results.")
    data = walls.wall_data(d, row)
    if data is None:
        raise HTTPException(404, "This session has no saved results.")
    video = videos.get_video(row["video_id"]) if row.get("video_id") else None
    return {**data, "camera": camera_label(video)}


def _csv_response(rows: list[dict], cols: list[tuple[str, str]], filename: str) -> Response:
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow([c[1] for c in cols])
    for r in rows:
        w.writerow([r.get(c[0], "") if r.get(c[0]) is not None else "" for c in cols])
    data = "﻿" + buf.getvalue()  # BOM so Excel shows Unicode correctly
    return Response(data, media_type="text/csv; charset=utf-8",
                    headers={"Content-Disposition": f'attachment; filename="{filename}"'})


def _fmt_dur(v):
    if v is None or v == "":
        return ""
    v = int(round(float(v)))
    h, rem = divmod(v, 3600)
    m, s = divmod(rem, 60)
    return f"{h:d}:{m:02d}:{s:02d}"


@app.get("/api/sessions/{sid}/export/{kind}")
def export(sid: str, kind: str):
    import datetime as dt

    db = get_db()
    row = db.get_session(sid)
    if not row:
        raise HTTPException(404, "Session not found")
    stamp = sid[:15]
    if kind == "events.csv":
        rows = db.get_events(sid)
        for r in rows:
            r["date"] = dt.datetime.fromtimestamp(r["t_wall"]).strftime("%Y-%m-%d")
            r["time"] = dt.datetime.fromtimestamp(r["t_wall"]).strftime("%H:%M:%S")
            r["video_time"] = _fmt_dur(r["t_video"])
        return _csv_response(rows, [("date", "Date"), ("time", "Time"), ("video_time", "Video time"),
                                    ("category", "Module"), ("type", "Event type"), ("subject", "Subject"),
                                    ("zone", "Zone"), ("level", "Level"), ("message", "Message")],
                             f"events_{stamp}.csv")
    if kind == "vehicles.csv":
        rows = db.get_vehicles(sid)
        for r in rows:
            r["date"] = dt.datetime.fromtimestamp(r["t_wall"]).strftime("%Y-%m-%d") if r["t_wall"] else ""
            r["time"] = dt.datetime.fromtimestamp(r["t_wall"]).strftime("%H:%M:%S") if r["t_wall"] else ""
            r["event"] = (r.get("event") or "").upper()
            r["dur"] = _fmt_dur(r.get("duration"))
            r["plate"] = r.get("plate") or "Not read"
        return _csv_response(rows, [("date", "Date"), ("time", "Time"), ("event", "Event"), ("plate", "Number plate"),
                                    ("plate_conf", "Plate confidence"), ("vehicle_type", "Vehicle type"),
                                    ("dur", "Parked duration"), ("track_id", "Track ID")],
                             f"vehicle_records_{stamp}.csv")
    if kind == "workstations.csv":
        pub = row_to_public(row)
        desks = (pub.get("summary") or {}).get("desks") or []
        live = manager.get(sid)
        if live and live.store.get("desks"):
            desks = live.store["desks"]
        for d in desks:
            d["present"] = _fmt_dur(d.get("present_total"))
            d["away"] = _fmt_dur(d.get("away_total"))
            d["idle"] = _fmt_dur(d.get("idle_total"))
        return _csv_response(desks, [("name", "Workstation"), ("state", "Last state"), ("present", "Time present"),
                                     ("away", "Time away"), ("idle", "Time idle"), ("utilisation", "Utilisation %"),
                                     ("breaks", "Breaks")], f"workstations_{stamp}.csv")
    if kind == "employees.csv":
        pub = row_to_public(row)
        emps = (pub.get("summary") or {}).get("employees") or []
        live = manager.get(sid)
        if live and live.store.get("employees"):
            emps = live.store["employees"]
        emps = [dict(e) for e in emps]   # never modify the live session's data
        base = pub.get("base_time") or pub.get("created_at") or 0
        status_names = {"working": "Working", "idle": "Idle", "away": "Away", "walking": "Walking", "not_seen": "Not seen"}
        for e in emps:
            e["working_f"] = _fmt_dur(e.get("working"))
            e["idle_f"] = _fmt_dur(e.get("idle"))
            e["away_f"] = _fmt_dur(e.get("away"))
            e["walking_f"] = _fmt_dur(e.get("walking"))
            e["longest_f"] = _fmt_dur(e.get("longest_break"))
            e["status_f"] = status_names.get(e.get("status"), e.get("status"))
            for k in ("first_seen", "last_seen"):
                e[k + "_f"] = (dt.datetime.fromtimestamp(base + e[k]).strftime("%H:%M:%S") if e.get(k) is not None else "")
        return _csv_response(emps, [("code", "Employee code"), ("name", "Name"), ("role", "Role"),
                                    ("department", "Department"), ("desk", "Workstation"), ("status_f", "Last status"),
                                    ("working_f", "Working time"), ("idle_f", "Idle time"), ("away_f", "Away time"),
                                    ("walking_f", "Walking time"), ("breaks", "Breaks"), ("longest_f", "Longest break"),
                                    ("utilisation", "Utilisation %"), ("first_seen_f", "First seen"),
                                    ("last_seen_f", "Last seen")], f"employees_{stamp}.csv")
    raise HTTPException(404, "Unknown export")


# ---------------------------------------------------------------- websocket
@app.websocket("/ws/{sid}")
async def ws_session(websocket: WebSocket, sid: str):
    await websocket.accept()
    sess = manager.get(sid)
    if sess is None:
        await websocket.send_json({"type": "error", "message": "Session not found or finished."})
        await websocket.close()
        return
    ch = ClientChannel(asyncio.get_running_loop())
    sess.attach(ch)

    async def sender():
        while True:
            item = await ch.queue.get()
            if item is FRAME_TOKEN:
                ch.frame_pending = False
                if ch.frame is not None:
                    await websocket.send_bytes(ch.frame)
            else:
                await websocket.send_text(item)

    async def receiver():
        while True:
            msg = await websocket.receive()
            if msg.get("type") == "websocket.disconnect":
                return
            data = msg.get("bytes")
            if data:
                sess.push_input(data)

    tasks = [asyncio.create_task(sender()), asyncio.create_task(receiver())]
    try:
        await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
    except WebSocketDisconnect:
        pass
    finally:
        for t in tasks:
            t.cancel()
        sess.detach(ch)


# ------------------------------------------------------------------ static UI
if config.STATIC_DIR.exists():
    app.mount("/", StaticFiles(directory=config.STATIC_DIR, html=True), name="ui")
else:  # pragma: no cover
    @app.get("/")
    def no_ui():
        return JSONResponse({"error": "Dashboard not built. Run: npm run build (in frontend/)"}, 500)
