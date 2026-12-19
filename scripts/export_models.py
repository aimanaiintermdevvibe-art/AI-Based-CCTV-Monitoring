"""Export pretrained YOLO models to ONNX (run once on the development machine).

The released app runs these ONNX files with OpenVINO / ONNX Runtime, so
PyTorch and Ultralytics are not needed at runtime.

Usage:  python scripts/export_models.py [--imgsz 640] [--family yolo26|yolo11|both]
"""
from __future__ import annotations

import argparse
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CAND = ROOT / "models" / "candidates"


def export(name: str, imgsz: int) -> Path:
    from ultralytics import YOLO

    CAND.mkdir(parents=True, exist_ok=True)
    weights = CAND / f"{name}.pt"
    model = YOLO(str(weights) if weights.exists() else f"{name}.pt")
    src = Path(model.ckpt_path) if getattr(model, "ckpt_path", None) else None
    if src and src.exists() and src.resolve() != weights.resolve():
        shutil.copy(src, weights)
    out = model.export(format="onnx", imgsz=imgsz, dynamic=False, simplify=True, opset=17)
    dst = CAND / f"{name}_{imgsz}.onnx"
    shutil.move(out, dst)
    print("exported", dst)
    return dst


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--imgsz", type=int, nargs="+", default=[640])
    ap.add_argument("--family", default="both")
    a = ap.parse_args()
    fams = ["yolo26", "yolo11"] if a.family == "both" else [a.family]
    for fam in fams:
        for sz in a.imgsz:
            for kind in ("n-pose", "n"):
                try:
                    export(f"{fam}{kind}", sz)
                except Exception as exc:  # keep going with other variants
                    print("FAILED", fam + kind, sz, exc)
