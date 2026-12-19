"""Video library: bundled sample videos and user uploads."""
from __future__ import annotations

import json
import shutil
import time
import uuid
from pathlib import Path

import cv2

from .config import ALLOWED_VIDEO_EXT, VIDEOS_DIR


def _meta_path(vid: str) -> Path:
    return VIDEOS_DIR / vid / "meta.json"


def probe(path: Path) -> dict:
    cap = cv2.VideoCapture(str(path))
    if not cap.isOpened():
        raise ValueError("The video could not be opened. Please use MP4, AVI, MOV or MKV.")
    fps = cap.get(cv2.CAP_PROP_FPS) or 0.0
    frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
    w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH) or 0)
    h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT) or 0)
    ok, frame = cap.read()
    if ok and frames > 30:
        cap.set(cv2.CAP_PROP_POS_FRAMES, min(frames - 1, int((fps or 25) * 1)))
        ok2, f2 = cap.read()
        if ok2:
            frame = f2
    cap.release()
    if not ok or frame is None:
        raise ValueError("No frames could be read from this video.")
    if not fps or fps != fps or fps > 240:
        fps = 25.0
    return {"fps": round(float(fps), 3), "frames": frames, "width": w or frame.shape[1],
            "height": h or frame.shape[0], "duration": round(frames / fps, 1) if frames else None,
            "_thumb": frame}


def _write_meta(vid: str, meta: dict) -> dict:
    meta = {k: v for k, v in meta.items() if not k.startswith("_")}
    _meta_path(vid).write_text(json.dumps(meta, indent=2), encoding="utf-8")
    return meta


def _save_thumb(vid: str, frame) -> None:
    h, w = frame.shape[:2]
    if w > 1280:
        frame = cv2.resize(frame, (1280, int(h * 1280 / w)), interpolation=cv2.INTER_AREA)
    cv2.imwrite(str(VIDEOS_DIR / vid / "thumb.jpg"), frame, [cv2.IMWRITE_JPEG_QUALITY, 88])


def add_video(src_path: Path, original_name: str, sample: bool = False, module: str | None = None,
              move: bool = True) -> dict:
    ext = Path(original_name).suffix.lower()
    if ext not in ALLOWED_VIDEO_EXT:
        raise ValueError(f"Unsupported file type '{ext}'. Please use MP4, AVI, MOV or MKV.")
    vid = ("s_" if sample else "u_") + uuid.uuid4().hex[:10]
    folder = VIDEOS_DIR / vid
    folder.mkdir(parents=True, exist_ok=True)
    dst = folder / f"video{ext}"
    try:
        (shutil.move if move else shutil.copyfile)(str(src_path), str(dst))
        info = probe(dst)
    except Exception:
        shutil.rmtree(folder, ignore_errors=True)
        raise
    _save_thumb(vid, info["_thumb"])
    meta = {"id": vid, "name": Path(original_name).stem[:80], "file": dst.name, "sample": sample,
            "module": module, "created": time.time(), **{k: v for k, v in info.items() if not k.startswith("_")}}
    return _write_meta(vid, meta)


def get_video(vid: str) -> dict | None:
    p = _meta_path(vid)
    if not p.exists():
        return None
    meta = json.loads(p.read_text(encoding="utf-8"))
    meta["path"] = str(VIDEOS_DIR / vid / meta["file"])
    return meta


def list_videos() -> list[dict]:
    out = []
    for p in VIDEOS_DIR.glob("*/meta.json"):
        try:
            m = json.loads(p.read_text(encoding="utf-8"))
            out.append(m)
        except (ValueError, OSError):
            continue
    samples = sorted((m for m in out if m.get("sample")), key=lambda m: (m.get("order", 0), m.get("name", "")))
    uploads = sorted((m for m in out if not m.get("sample")), key=lambda m: -(m.get("created") or 0))
    return samples + uploads


def thumb_path(vid: str) -> Path:
    return VIDEOS_DIR / vid / "thumb.jpg"


def delete_video(vid: str) -> bool:
    meta = get_video(vid)
    if not meta or meta.get("sample"):
        return False
    shutil.rmtree(VIDEOS_DIR / vid, ignore_errors=True)
    return True
