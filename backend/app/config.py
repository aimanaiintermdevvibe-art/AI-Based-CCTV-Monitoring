"""Paths and default settings.

Folder layout (identical in development and in the released .zip):

    <ROOT>/backend/app      Python package (this file)
    <ROOT>/backend/static   built dashboard (React)
    <ROOT>/models           AI model files (ONNX)
    <ROOT>/data             videos, zones, sessions, database
"""
from __future__ import annotations

import copy
import os
from pathlib import Path

ROOT = Path(os.environ.get("CCTV_ROOT", Path(__file__).resolve().parents[2]))
BACKEND_DIR = ROOT / "backend"
STATIC_DIR = BACKEND_DIR / "static"
MODELS_DIR = ROOT / "models"
DATA_DIR = Path(os.environ.get("CCTV_DATA", ROOT / "data"))
VIDEOS_DIR = DATA_DIR / "videos"
ZONES_DIR = DATA_DIR / "zones"
SESSIONS_DIR = DATA_DIR / "sessions"
DB_PATH = DATA_DIR / "cctv.db"

for _d in (DATA_DIR, VIDEOS_DIR, ZONES_DIR, SESSIONS_DIR):
    _d.mkdir(parents=True, exist_ok=True)

# Model files (exported once with scripts/export_models.py):
#   person_pose_640.onnx / person_pose_480.onnx      (YOLO26n-pose)
#   vehicle_detect_640.onnx / vehicle_detect_480.onnx (YOLO26n, COCO)
PLATE_DETECTOR_DIR = MODELS_DIR / "plate_detector"
PLATE_OCR_DIR = MODELS_DIR / "plate_ocr"

ALLOWED_VIDEO_EXT = {".mp4", ".avi", ".mov", ".mkv", ".m4v", ".wmv", ".webm"}
MAX_PROCESS_WIDTH = 1280  # frames are analysed/annotated at most this wide

# COCO class ids used for vehicles
VEHICLE_CLASSES = {2: "Car", 3: "Motorcycle", 5: "Bus", 7: "Truck"}
PLATE_CLASS = 99   # a number plate seen without a vehicle (e.g. printed plate held to a webcam)
TRACK_LABELS = {**VEHICLE_CLASSES, PLATE_CLASS: "Plate"}

DEFAULT_SETTINGS: dict = {
    # common
    "analysis_fps": 10.0,         # frames analysed per second of video
    "realtime": True,             # never process an uploaded file faster than real time
    "record_start": None,         # "HH:MM" clock time of the first frame (uploaded videos)
    # employee module
    "person_conf": 0.40,
    "idle_seconds": 15.0,         # no significant movement for this long -> Idle
    "idle_motion": 0.045,         # movement threshold (fraction of body height)
    "walk_speed": 0.32,           # body heights per second -> Walking
    "present_after": 2.0,         # seconds a desk must be occupied to count as Present
    "away_after": 5.0,            # seconds a desk must be empty to count as Away
    "hidden_legs": "auto",        # posture when legs are hidden outside workstations: auto | sitting | standing
    # parking module
    "vehicle_conf": 0.40,
    "plate_region": "PK",         # "PK" (Pakistan format rules) or "GENERIC"
    "slot_overlap": 0.40,         # fraction of a slot covered by a vehicle
    "slot_debounce": 2.0,         # seconds before a slot changes state
    "capacity": 0,                # used when no parking slots are drawn
    "min_vehicle_px": 110,        # min vehicle box width (px, original frame) for ANPR
    "anpr_per_frame": 2,          # plate reads per analysed frame (CPU budget)
    "plates_direct": False,       # also detect plates without a vehicle (auto-on for webcam)
}


def merged_settings(overrides: dict | None) -> dict:
    s = copy.deepcopy(DEFAULT_SETTINGS)
    for k, v in (overrides or {}).items():
        if k in s and v is not None:
            default = DEFAULT_SETTINGS[k]
            try:
                if isinstance(default, bool):
                    v = bool(v)
                elif isinstance(default, float):
                    v = float(v)
                elif isinstance(default, int) and not isinstance(default, bool):
                    v = int(v)
            except (TypeError, ValueError):
                continue
            s[k] = v
    return s
