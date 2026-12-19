"""Automatic Number Plate Recognition: plate detection + OCR (all ONNX, CPU).

1. YOLOv9 plate detector (open-image-models) finds the plate in a vehicle crop.
2. fast-plate-ocr (CCT-S global model) reads the characters.
3. Pakistan format rules + multi-frame voting (see plate_text.py / parking.py)
   turn several per-frame reads into one stable registration.

Tested on Pakistani (Karachi) street footage: plates of ~50 px width and more
are read reliably; voting across frames removes most single-frame errors.
"""
from __future__ import annotations

import logging
import os
import threading

import cv2
import numpy as np

from . import config

log = logging.getLogger("cctv.anpr")

DETECTOR_FILE = "yolo-v9-t-384-license-plates-end2end.onnx"
OCR_DIR = "cct-s-v2-global-model"
OCR_ONNX = "cct_s_v2_global.onnx"
OCR_CFG = "cct_s_v2_global_plate_config.yaml"
MIN_PLATE_W = 40   # px in the original frame; smaller plates give unreliable reads


def _sess_options():
    import onnxruntime as ort

    so = ort.SessionOptions()
    so.intra_op_num_threads = max(1, min(4, (os.cpu_count() or 2) // 2))
    so.inter_op_num_threads = 1
    so.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL
    return so


class PlateReader:
    backend = "onnxruntime"

    def __init__(self):
        from fast_plate_ocr import LicensePlateRecognizer
        from open_image_models.detection.core.yolo_v9.inference import YoloV9Detector

        det_path = config.PLATE_DETECTOR_DIR / DETECTOR_FILE
        self.detector = YoloV9Detector(det_path, ("License Plate",), conf_thresh=0.30,
                                       providers=["CPUExecutionProvider"], sess_options=_sess_options())
        ocr_dir = config.PLATE_OCR_DIR / OCR_DIR
        self.ocr = LicensePlateRecognizer(onnx_model_path=ocr_dir / OCR_ONNX, plate_config_path=ocr_dir / OCR_CFG,
                                          providers=["CPUExecutionProvider"], sess_options=_sess_options())
        self._lock = threading.Lock()
        self.region = "PK"

    def detect_plates(self, frame_bgr: np.ndarray, min_conf: float = 0.45) -> list[tuple[float, float, float, float, float]]:
        """Plates anywhere in the frame (used for webcam demos with a printed plate)."""
        with self._lock:
            dets = self.detector.predict(frame_bgr)
        out = []
        for d in dets or []:
            if d.confidence >= min_conf:
                b = d.bounding_box
                out.append((float(b.x1), float(b.y1), float(b.x2), float(b.y2), float(d.confidence)))
        return out

    def read(self, vehicle_bgr: np.ndarray):
        """Return (plate_text, confidence, plate_box_in_crop) or None.

        plate_text may be empty when a plate was found but could not be read
        (the box is still returned so the plate can be highlighted).
        """
        with self._lock:
            return self._read(vehicle_bgr)

    def _read(self, vehicle_bgr: np.ndarray):
        if vehicle_bgr is None or vehicle_bgr.size == 0 or min(vehicle_bgr.shape[:2]) < 16:
            return None
        dets = self.detector.predict(vehicle_bgr)
        if not dets:
            return None
        d = max(dets, key=lambda r: r.confidence)
        bb = d.bounding_box
        x1, y1, x2, y2 = float(bb.x1), float(bb.y1), float(bb.x2), float(bb.y2)
        H, W = vehicle_bgr.shape[:2]
        pw, ph = x2 - x1, y2 - y1
        if pw < 8 or ph < 4:
            return None
        ex, ey = 0.06 * pw, 0.12 * ph
        cx1, cy1 = int(max(0, x1 - ex)), int(max(0, y1 - ey))
        cx2, cy2 = int(min(W, x2 + ex)), int(min(H, y2 + ey))
        box = (cx1, cy1, cx2, cy2)
        if pw < MIN_PLATE_W:
            return "", 0.0, box
        plate = vehicle_bgr[cy1:cy2, cx1:cx2]
        if plate.size == 0:
            return None
        pred = self.ocr.run_one(cv2.cvtColor(plate, cv2.COLOR_BGR2RGB), return_confidence=True)
        text = (pred.plate or "").replace("_", "")
        probs = np.asarray(pred.char_probs if pred.char_probs is not None else [], dtype=np.float32).reshape(-1)
        probs = probs[: len(text)]
        conf = float(probs.mean()) if probs.size else 0.0
        conf *= float(min(1.0, d.confidence + 0.3))
        if len(text) < 3:
            return "", 0.0, box
        return text, conf, box
