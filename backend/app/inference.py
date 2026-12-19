"""YOLO inference without PyTorch.

Models are exported once to ONNX (scripts/export_models.py) and executed with
OpenVINO (fastest on Intel CPUs) or ONNX Runtime as a fallback. Both the
classic YOLO output layout (needs NMS) and the end-to-end layout (YOLO26,
already NMS-free) are supported.
"""
from __future__ import annotations

import logging
import os
from dataclasses import dataclass
from pathlib import Path

import cv2
import numpy as np

log = logging.getLogger("cctv.inference")


class Runtime:
    """Thin wrapper around OpenVINO / ONNX Runtime for a single-input model."""

    def __init__(self, path: Path, prefer: str = "openvino"):
        self.path = Path(path)
        self.backend = None
        self.input_shape: tuple[int, ...] | None = None
        errors = []
        order = ["openvino", "onnxruntime"] if prefer == "openvino" else ["onnxruntime", "openvino"]
        for name in order:
            try:
                getattr(self, f"_init_{name}")()
                self.backend = name
                break
            except Exception as exc:  # pragma: no cover - depends on machine
                errors.append(f"{name}: {exc}")
        if self.backend is None:
            raise RuntimeError(f"Could not load model {self.path.name}: {'; '.join(errors)}")
        log.info("Loaded %s with %s (input %s)", self.path.name, self.backend, self.input_shape)

    def _init_openvino(self):
        import openvino as ov

        core = ov.Core()
        model = core.read_model(str(self.path))
        self._compiled = core.compile_model(model, "CPU", {"PERFORMANCE_HINT": "LATENCY"})
        self._request = self._compiled.create_infer_request()
        shape = self._compiled.input(0).get_partial_shape()
        self.input_shape = tuple(int(d.get_length()) if d.is_static else -1 for d in shape)
        self._n_out = len(self._compiled.outputs)

    def _init_onnxruntime(self):
        import onnxruntime as ort

        so = ort.SessionOptions()
        # physical cores work best (hyper-threads slow small models down)
        so.intra_op_num_threads = max(1, min(8, (os.cpu_count() or 2) // 2))
        so.inter_op_num_threads = 1
        so.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL
        self._sess = ort.InferenceSession(str(self.path), so, providers=["CPUExecutionProvider"])
        inp = self._sess.get_inputs()[0]
        self._in_name = inp.name
        self.input_shape = tuple(d if isinstance(d, int) else -1 for d in inp.shape)

    def __call__(self, x: np.ndarray) -> list[np.ndarray]:
        if self.backend == "openvino":
            self._request.infer({0: x})
            return [np.array(self._request.get_output_tensor(i).data) for i in range(self._n_out)]
        return self._sess.run(None, {self._in_name: x})


def letterbox(img: np.ndarray, size: int) -> tuple[np.ndarray, float, tuple[float, float]]:
    h, w = img.shape[:2]
    r = min(size / h, size / w)
    nw, nh = int(round(w * r)), int(round(h * r))
    resized = cv2.resize(img, (nw, nh), interpolation=cv2.INTER_LINEAR) if (nw, nh) != (w, h) else img
    pad_w, pad_h = (size - nw) / 2, (size - nh) / 2
    top, bottom = int(round(pad_h - 0.1)), int(round(pad_h + 0.1))
    left, right = int(round(pad_w - 0.1)), int(round(pad_w + 0.1))
    out = cv2.copyMakeBorder(resized, top, bottom, left, right, cv2.BORDER_CONSTANT, value=(114, 114, 114))
    out = cv2.resize(out, (size, size)) if out.shape[:2] != (size, size) else out
    return out, r, (left, top)


def _to_tensor(img: np.ndarray) -> np.ndarray:
    x = cv2.cvtColor(img, cv2.COLOR_BGR2RGB).transpose(2, 0, 1)[None].astype(np.float32)
    x *= 1.0 / 255.0
    return np.ascontiguousarray(x)


@dataclass
class Detections:
    xyxy: np.ndarray          # (N,4) float32, original image coords
    conf: np.ndarray          # (N,)
    cls: np.ndarray           # (N,) int
    kpts: np.ndarray | None = None  # (N,17,3) x,y,conf for pose models

    def __len__(self):
        return len(self.xyxy)

    @staticmethod
    def empty(pose: bool = False) -> "Detections":
        return Detections(np.zeros((0, 4), np.float32), np.zeros((0,), np.float32),
                          np.zeros((0,), np.int32), np.zeros((0, 17, 3), np.float32) if pose else None)


class YoloModel:
    """YOLO detect / pose model on CPU."""

    def __init__(self, path: Path, pose: bool, imgsz: int | None = None, prefer: str = "openvino"):
        self.rt = Runtime(path, prefer)
        self.pose = pose
        shp = self.rt.input_shape or (1, 3, 640, 640)
        self.imgsz = imgsz or (shp[2] if len(shp) == 4 and shp[2] > 0 else 640)

    @property
    def backend(self) -> str:
        return self.rt.backend

    def latency_ms(self, runs: int = 4) -> float:
        """Median latency of a full inference (used to pick backend / size)."""
        import time

        img = np.full((720, 1280, 3), 100, np.uint8)
        cv2.rectangle(img, (500, 200), (700, 600), (30, 30, 30), -1)
        self(img)
        ts = []
        for _ in range(runs):
            t0 = time.perf_counter()
            self(img)
            ts.append((time.perf_counter() - t0) * 1000)
        ts.sort()
        return ts[len(ts) // 2]

    def __call__(self, img: np.ndarray, conf: float = 0.35, classes: set[int] | None = None,
                 iou: float = 0.5, max_det: int = 100) -> Detections:
        lb, r, (px, py) = letterbox(img, self.imgsz)
        out = self.rt(_to_tensor(lb))[0]
        dets = self._decode(out, conf, classes, iou, max_det)
        if len(dets) == 0:
            return dets
        # undo letterbox
        dets.xyxy[:, [0, 2]] = (dets.xyxy[:, [0, 2]] - px) / r
        dets.xyxy[:, [1, 3]] = (dets.xyxy[:, [1, 3]] - py) / r
        h, w = img.shape[:2]
        dets.xyxy[:, [0, 2]] = dets.xyxy[:, [0, 2]].clip(0, w - 1)
        dets.xyxy[:, [1, 3]] = dets.xyxy[:, [1, 3]].clip(0, h - 1)
        if dets.kpts is not None and len(dets.kpts):
            dets.kpts[..., 0] = (dets.kpts[..., 0] - px) / r
            dets.kpts[..., 1] = (dets.kpts[..., 1] - py) / r
        keep = ((dets.xyxy[:, 2] - dets.xyxy[:, 0]) > 2) & ((dets.xyxy[:, 3] - dets.xyxy[:, 1]) > 2)
        return Detections(dets.xyxy[keep], dets.conf[keep], dets.cls[keep],
                          dets.kpts[keep] if dets.kpts is not None else None)

    # -------------------------------------------------------------- decoding
    def _decode(self, out: np.ndarray, conf: float, classes, iou: float, max_det: int) -> Detections:
        out = out[0] if out.ndim == 3 else out
        nk = 51 if self.pose else 0
        # End-to-end layout: (num_det, 6 + nk) -> x1,y1,x2,y2,score,cls[,kpts]
        if out.shape[-1] == 6 + nk and out.shape[0] <= 1000:
            score = out[:, 4]
            cls = out[:, 5].astype(np.int32)
            m = score >= conf
            if classes is not None:
                m &= np.isin(cls, list(classes))
            sel = out[m][:max_det]
            kp = sel[:, 6:6 + nk].reshape(-1, 17, 3).copy() if self.pose else None
            return Detections(sel[:, :4].astype(np.float32).copy(), sel[:, 4].astype(np.float32),
                              sel[:, 5].astype(np.int32), kp)
        # Classic layout: (4 + nc [+ nk], anchors) -> transpose
        if out.shape[0] < out.shape[1]:
            out = out.T
        boxes = out[:, :4]
        if self.pose:
            scores_all = out[:, 4:5]
            kp_all = out[:, 5:5 + nk]
        else:
            scores_all = out[:, 4:]
            kp_all = None
        cls = scores_all.argmax(1).astype(np.int32)
        score = scores_all[np.arange(len(scores_all)), cls]
        m = score >= conf
        if classes is not None and not self.pose:
            m &= np.isin(cls, list(classes))
        if not m.any():
            return Detections.empty(self.pose)
        boxes, score, cls = boxes[m], score[m], cls[m]
        kp_all = kp_all[m] if kp_all is not None else None
        xyxy = np.empty_like(boxes)
        xyxy[:, 0] = boxes[:, 0] - boxes[:, 2] / 2
        xyxy[:, 1] = boxes[:, 1] - boxes[:, 3] / 2
        xyxy[:, 2] = boxes[:, 0] + boxes[:, 2] / 2
        xyxy[:, 3] = boxes[:, 1] + boxes[:, 3] / 2
        # class-aware NMS via coordinate offset
        offs = cls[:, None].astype(np.float32) * 4096.0
        nb = xyxy + offs
        rects = [[float(b[0]), float(b[1]), float(b[2] - b[0]), float(b[3] - b[1])] for b in nb]
        idx = cv2.dnn.NMSBoxes(rects, score.astype(float).tolist(), conf, iou)
        idx = np.array(idx).reshape(-1)[:max_det] if len(idx) else np.zeros((0,), np.int64)
        kp = kp_all[idx].reshape(-1, 17, 3).copy() if kp_all is not None else None
        return Detections(xyxy[idx].astype(np.float32), score[idx].astype(np.float32), cls[idx], kp)
