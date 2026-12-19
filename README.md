# AI-Based CCTV Monitoring (Proof of Concept)

Employee activity monitoring and parking area monitoring with ANPR, running fully
offline on a CPU-only Windows PC. Delivered as a portable `.zip` (no installation).

## Layout

| Path | Contents |
|---|---|
| `backend/app/` | FastAPI server, processing sessions, AI inference, analytics |
| `backend/static/` | built dashboard (output of `frontend/`) |
| `frontend/` | React + Vite + Tailwind + Recharts dashboard |
| `models/` | ONNX models (YOLO26n pose/detect at 640/480 px, plate detector, plate OCR) |
| `data/` | sample videos, zones, sessions, SQLite database (created at runtime) |
| `scripts/` | model export, benchmarks, sample setup, tests, release build |
| `tests/` | unit tests (plate rules, zones, analyzers) |
| `docs/` | plan documents and the release README |

## How it works

1. **Input** – uploaded video (decoded with PyAV, OpenCV fallback) or browser webcam frames over WebSocket.
2. **Detection** – YOLO26n-pose (people + 17 keypoints) or YOLO26n (vehicles), ONNX Runtime / OpenVINO;
   backend and input size are benchmarked once per PC (`data/runtime_profile.json`).
3. **Tracking** – ByteTrack (Roboflow `trackers`).
4. **Analysis**
   - `employee.py` – sitting/standing from keypoint geometry, walking from height-normalised speed,
     idle from joint stillness, smoothing, workstation presence/absence, restricted areas, statistics.
   - `employees.py` – demo roster (`data/employees.json`, `GET/PUT /api/employees`) and workstation →
     employee assignment. A person at a workstation for 1.5 s takes that employee's name (desk-based
     identity, no face recognition); per-employee report feeds the profile drawer and `employees.csv`.
   - `parking.py` + `anpr.py` + `plate_text.py` – gate-line entry/exit with hysteresis and ID-switch guard,
     YOLOv9 plate detector + fast-plate-ocr (CCT-S), Pakistan format rules, multi-frame voting,
     slot occupancy, parked duration.
5. **Output** – annotated JPEG frames + JSON state over WebSocket, events in SQLite, CSV export,
   annotated MP4 + state log for replay.

## Development

```powershell
py -3.12 -m venv .venv
.venv\Scripts\python -m pip install -r requirements-runtime.txt ultralytics onnx onnxslim playwright
python scripts/export_models.py --imgsz 640 480 --family yolo26     # then copy to models/ (see config.py)
cd frontend; npm install; npm run build; cd ..
python scripts/setup_samples.py          # registers sample videos from samples_raw/
python backend/run.py                    # http://127.0.0.1:8000
```

## Tests

```powershell
python tests/test_logic.py                                 # unit tests
python scripts/run_offline.py VIDEO --module parking       # pipeline without the UI
python scripts/e2e_test.py                                 # server: all samples, webcam simulation, replay, exports
python scripts/ui_test.py OUT_DIR                          # dashboard in Chrome, screenshots
```

## Release

```powershell
python scripts/build_release.py      # -> dist/AI-CCTV-Monitoring.zip
```

The release contains an embedded Python 3.12 with runtime libraries only (no PyTorch/Ultralytics),
the models, sample videos with pre-drawn zones, pre-processed demo sessions and `Start-Demo.bat`.

## Licences

YOLO26 (Ultralytics) is AGPL-3.0 – fine for a PoC; production use needs an Ultralytics licence or an
alternative detector. Sample video credits: `data/videos/CREDITS.txt`.
