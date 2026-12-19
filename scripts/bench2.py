"""Careful latency benchmark: interleaved runs, several thread settings."""
import statistics
import sys
import time
from pathlib import Path

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
CAND = ROOT / "models" / "candidates"


def make_ov(path, threads=None, hint="LATENCY"):
    import openvino as ov
    core = ov.Core()
    cfg = {"PERFORMANCE_HINT": hint}
    if threads:
        cfg["INFERENCE_NUM_THREADS"] = threads
    c = core.compile_model(core.read_model(str(path)), "CPU", cfg)
    r = c.create_infer_request()
    return lambda x: r.infer({0: x})


def make_ort(path, threads):
    import onnxruntime as ort
    so = ort.SessionOptions()
    so.intra_op_num_threads = threads
    so.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL
    s = ort.InferenceSession(str(path), so, providers=["CPUExecutionProvider"])
    n = s.get_inputs()[0].name
    return lambda x: s.run(None, {n: x})


def main(names):
    for name in names:
        p = CAND / name
        sz = int(name.split("_")[-1].split(".")[0])
        x = np.random.rand(1, 3, sz, sz).astype(np.float32)
        runners = {
            "ov-latency": make_ov(p),
            "ov-2thr": make_ov(p, 2),
            "ov-4thr": make_ov(p, 4),
            "ort-2thr": make_ort(p, 2),
            "ort-4thr": make_ort(p, 4),
        }
        res = {k: [] for k in runners}
        for f in runners.values():
            for _ in range(3):
                f(x)
        for _ in range(12):
            for k, f in runners.items():
                t0 = time.perf_counter()
                f(x)
                res[k].append((time.perf_counter() - t0) * 1000)
        print(name.ljust(24), " ".join(f"{k}={statistics.median(v):6.1f}" for k, v in res.items()), flush=True)


if __name__ == "__main__":
    main(sys.argv[1:] or ["yolo26n-pose_640.onnx", "yolo26n-pose_480.onnx", "yolo26n_640.onnx",
                          "yolo26n_480.onnx", "yolo11n-pose_640.onnx", "yolo11n_640.onnx"])
