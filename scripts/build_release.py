"""Build the portable Windows release (.zip) of the AI CCTV Monitoring demo.

Result: dist/AI-CCTV-Monitoring/  and  dist/AI-CCTV-Monitoring.zip
  python/      embedded Python 3.12 + runtime libraries (no installation needed)
  backend/     application code + built dashboard
  models/      ONNX AI models
  data/        sample videos, zones, pre-processed demo sessions
  Start-Demo.bat, README.txt

Usage: python scripts/build_release.py [--skip-python] [--no-zip]
"""
from __future__ import annotations

import argparse
import shutil
import sqlite3
import subprocess
import sys
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DIST = ROOT / "dist"
APP = DIST / "AI-CCTV-Monitoring"
PY_VERSION = "3.12.10"
PY_URL = f"https://www.python.org/ftp/python/{PY_VERSION}/python-{PY_VERSION}-embed-amd64.zip"
VC_DLLS = ["msvcp140.dll", "msvcp140_1.dll", "msvcp140_2.dll", "vcruntime140.dll", "vcruntime140_1.dll", "concrt140.dll"]

MODEL_FILES = [
    "person_pose_640.onnx", "person_pose_480.onnx", "vehicle_detect_640.onnx", "vehicle_detect_480.onnx",
    "plate_detector/yolo-v9-t-384-license-plates-end2end.onnx",
    "plate_ocr/cct-s-v2-global-model/cct_s_v2_global.onnx",
    "plate_ocr/cct-s-v2-global-model/cct_s_v2_global_plate_config.yaml",
]


def run(cmd, **kw):
    print(">", " ".join(str(c) for c in cmd), flush=True)
    subprocess.run(cmd, check=True, **kw)


def build_python():
    py = APP / "python"
    if py.exists():
        shutil.rmtree(py)
    py.mkdir(parents=True)
    cache = DIST / f"python-{PY_VERSION}-embed-amd64.zip"
    if not cache.exists():
        print("downloading", PY_URL)
        urllib.request.urlretrieve(PY_URL, cache)
    with zipfile.ZipFile(cache) as z:
        z.extractall(py)
    # enable site-packages in the embedded interpreter (file is e.g. python312._pth -> python312.zip)
    pth = next(py.glob("python3*._pth"))
    pth.write_text(f"{pth.stem}.zip\n.\nLib\\site-packages\nimport site\n", encoding="ascii")
    site = py / "Lib" / "site-packages"
    site.mkdir(parents=True)
    run([sys.executable, "-m", "pip", "install", "--no-warn-script-location", "--disable-pip-version-check",
         "--target", str(site), "-r", str(ROOT / "requirements-runtime.txt")])
    # Visual C++ runtime (needed by onnxruntime / opencv on PCs without the redistributable)
    for dll in VC_DLLS:
        src = Path(r"C:\Windows\System32") / dll
        if src.exists() and not (py / dll).exists():
            shutil.copy2(src, py / dll)
    trim_python()


# library parts not needed for inference (also keeps file paths short: Windows MAX_PATH)
TRIM_DIRS = ["onnxruntime/tools", "onnxruntime/quantization", "onnxruntime/transformers",
             "openvino/include", "matplotlib/mpl-data/sample_data"]


def trim_python():
    site = APP / "python" / "Lib" / "site-packages"
    for rel in TRIM_DIRS:
        shutil.rmtree(site / rel, ignore_errors=True)
    for pattern in ("**/__pycache__", "**/tests", "**/test"):
        for p in list(site.glob(pattern)):
            if p.is_dir():
                shutil.rmtree(p, ignore_errors=True)
    for torchish in ("torch", "torchvision", "ultralytics"):
        if (site / torchish).exists():
            raise SystemExit(f"{torchish} must not be part of the runtime")
    longest = max((len(str(p.relative_to(APP))) for p in APP.rglob("*") if p.is_file()), default=0)
    print("longest relative path:", longest)
    if longest > 115:
        raise SystemExit("file paths are too long for safe extraction on Windows")


def copy_app():
    # backend (code + built UI)
    dst = APP / "backend"
    if dst.exists():
        shutil.rmtree(dst)
    shutil.copytree(ROOT / "backend", dst, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
    # models
    mdst = APP / "models"
    if mdst.exists():
        shutil.rmtree(mdst)
    for rel in MODEL_FILES:
        src = ROOT / "models" / rel
        (mdst / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, mdst / rel)
    # data: samples + zones + pre-processed sample sessions only
    ddst = APP / "data"
    if ddst.exists():
        shutil.rmtree(ddst)
    (ddst / "videos").mkdir(parents=True)
    (ddst / "zones").mkdir()
    (ddst / "sessions").mkdir()
    sample_ids = []
    for meta in (ROOT / "data" / "videos").glob("*/meta.json"):
        if meta.parent.name.startswith("s_"):
            shutil.copytree(meta.parent, ddst / "videos" / meta.parent.name)
            sample_ids.append(meta.parent.name)
    shutil.copy2(ROOT / "data" / "videos" / "CREDITS.txt", ddst / "videos" / "CREDITS.txt")
    for vid in sample_ids:
        z = ROOT / "data" / "zones" / f"{vid}.json"
        if z.exists():
            shutil.copy2(z, ddst / "zones" / z.name)
    src_db = ROOT / "data" / "cctv.db"
    keep = []
    if src_db.exists():
        con = sqlite3.connect(src_db)
        con.row_factory = sqlite3.Row
        rows = con.execute("SELECT * FROM sessions WHERE status='completed' AND has_replay=1 AND source_type='file' "
                           "ORDER BY created_at DESC").fetchall()
        seen = set()
        for r in rows:  # newest completed session per sample video
            if r["video_id"] in sample_ids and r["video_id"] not in seen:
                seen.add(r["video_id"])
                keep.append(r["id"])
        con.close()
        out_db = ddst / "cctv.db"
        # backup API includes data still in the WAL file (a plain copy would miss it)
        src_con = sqlite3.connect(src_db)
        dst_con = sqlite3.connect(out_db)
        src_con.backup(dst_con)
        src_con.close()
        dst_con.close()
        con = sqlite3.connect(out_db)
        con.execute("PRAGMA journal_mode=DELETE")
        q = ",".join("?" for _ in keep) or "''"
        con.execute(f"DELETE FROM sessions WHERE id NOT IN ({q})", keep)
        con.execute(f"DELETE FROM events WHERE session_id NOT IN ({q})", keep)
        con.execute(f"DELETE FROM vehicles WHERE session_id NOT IN ({q})", keep)
        con.commit()
        con.execute("VACUUM")
        con.close()
    for sid in keep:
        shutil.copytree(ROOT / "data" / "sessions" / sid, ddst / "sessions" / sid)
    print(f"included {len(sample_ids)} sample videos and {len(keep)} pre-processed sessions")
    # launcher + readme
    (APP / "Start-Demo.bat").write_text(
        "@echo off\r\n"
        "title AI CCTV Monitoring\r\n"
        "cd /d \"%~dp0\"\r\n"
        "echo Starting AI CCTV Monitoring... the dashboard opens in your browser.\r\n"
        "\"%~dp0python\\python.exe\" \"%~dp0backend\\run.py\"\r\n"
        "if errorlevel 1 (\r\n"
        "  echo.\r\n"
        "  echo The application stopped with an error. See data\\logs\\app.log\r\n"
        "  pause\r\n"
        ")\r\n",
        encoding="ascii",
    )
    shutil.copy2(ROOT / "docs" / "README-release.txt", APP / "README.txt")


def make_zip():
    out = DIST / "AI-CCTV-Monitoring.zip"
    if out.exists():
        out.unlink()
    files = [p for p in APP.rglob("*") if p.is_file()]
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as z:
        for p in files:
            arc = Path("AI-CCTV-Monitoring") / p.relative_to(APP)
            if p.suffix.lower() in (".mp4", ".onnx", ".zip", ".jpg", ".pyd", ".dll"):
                z.write(p, arc, compress_type=zipfile.ZIP_STORED if p.suffix.lower() in (".mp4", ".jpg", ".zip") else zipfile.ZIP_DEFLATED)
            else:
                z.write(p, arc)
    print("zip:", out, f"{out.stat().st_size / 1e6:.0f} MB")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--skip-python", action="store_true")
    ap.add_argument("--no-zip", action="store_true")
    a = ap.parse_args()
    APP.mkdir(parents=True, exist_ok=True)
    run(["npm", "run", "build"], cwd=ROOT / "frontend", shell=True)
    if not a.skip_python or not (APP / "python").exists():
        build_python()
    copy_app()
    trim_python()
    if not a.no_zip:
        make_zip()
