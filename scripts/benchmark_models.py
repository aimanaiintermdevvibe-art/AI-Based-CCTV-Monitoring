"""Benchmark exported ONNX models (OpenVINO vs ONNX Runtime) and verify decoding.

Compares our PyTorch-free decoding with Ultralytics' own predictions on the
bundled test image so we know the runtime pipeline is correct.
"""
from __future__ import annotations

import statistics
import sys
import time
from pathlib import Path

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
from app.inference import YoloModel  # noqa: E402

CAND = ROOT / "models" / "candidates"


def bench(model, img, n=15):
    for _ in range(3):
        model(img)
    ts = []
    for _ in range(n):
        t0 = time.perf_counter()
        model(img)
        ts.append((time.perf_counter() - t0) * 1000)
    return statistics.median(ts)


def main():
    import ultralytics

    img_path = Path(ultralytics.__file__).parent / "assets" / "bus.jpg"
    img = cv2.imread(str(img_path))
    print("test image", img.shape)
    from ultralytics import YOLO

    for onnx in sorted(CAND.glob("*.onnx")):
        pose = "pose" in onnx.name
        row = [onnx.name]
        for backend in ("openvino", "onnxruntime"):
            m = YoloModel(onnx, pose=pose, prefer=backend)
            d = m(img, conf=0.4, classes=None if pose else {0, 2, 3, 5, 7})
            ms = bench(m, img)
            row.append(f"{m.backend}: {ms:6.1f} ms ({len(d)} det)")
        print(" | ".join(row))
    # correctness check against ultralytics (pytorch weights)
    for name in ("yolo26n-pose", "yolo26n", "yolo11n-pose", "yolo11n"):
        pt = CAND / f"{name}.pt"
        onnx = CAND / f"{name}_640.onnx"
        if not pt.exists() or not onnx.exists():
            continue
        ref = YOLO(str(pt)).predict(str(img_path), conf=0.4, verbose=False, imgsz=640)[0]
        ours = YoloModel(onnx, pose="pose" in name)(img, conf=0.4)
        rb = ref.boxes.xyxy.cpu().numpy()
        ob = ours.xyxy
        # match boxes by IoU
        def iou(a, b):
            x1, y1 = max(a[0], b[0]), max(a[1], b[1])
            x2, y2 = min(a[2], b[2]), min(a[3], b[3])
            inter = max(0, x2 - x1) * max(0, y2 - y1)
            ua = (a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - inter
            return inter / ua if ua > 0 else 0
        matched = sum(1 for a in rb if any(iou(a, b) > 0.9 for b in ob))
        msg = f"{name}: ultralytics {len(rb)} boxes, ours {len(ob)}, matched(IoU>0.9) {matched}"
        if "pose" in name and len(rb) and len(ob):
            rk = ref.keypoints.data.cpu().numpy()
            # nearest pairs
            errs = []
            for i, a in enumerate(rb):
                j = int(np.argmax([iou(a, b) for b in ob]))
                vis = rk[i, :, 2] > 0.5
                if vis.any():
                    errs.append(float(np.abs(rk[i, vis, :2] - ours.kpts[j, vis, :2]).mean()))
            msg += f", keypoint mean abs err {np.mean(errs):.2f}px"
        print(msg)


if __name__ == "__main__":
    main()
