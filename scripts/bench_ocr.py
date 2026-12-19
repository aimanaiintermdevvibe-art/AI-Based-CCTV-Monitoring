"""Compare OCR options on real plate crops from a video (speed + readings)."""
import sys
import time
from pathlib import Path

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
from app import config, plate_text  # noqa: E402
from app.anpr import PlateReader, _sess_options  # noqa: E402
from app.inference import YoloModel  # noqa: E402

VIDEO = sys.argv[1] if len(sys.argv) > 1 else str(ROOT / "samples_raw" / "park_karachi_road.mp4")
OUT = Path(sys.argv[2]) if len(sys.argv) > 2 else Path.cwd() / "plate_crops"
OUT.mkdir(parents=True, exist_ok=True)

r = PlateReader()
veh = YoloModel(config.MODELS_DIR / "vehicle_detect_640.onnx", pose=False, prefer="onnxruntime")
from fast_plate_ocr import LicensePlateRecognizer  # noqa: E402

xs_dir = config.PLATE_OCR_DIR / "cct-xs-v2-global-model"
ocr_xs = LicensePlateRecognizer(onnx_model_path=xs_dir / "cct_xs_v2_global.onnx",
                                plate_config_path=xs_dir / "cct_xs_v2_global_plate_config.yaml",
                                providers=["CPUExecutionProvider"], sess_options=_sess_options())
from rapidocr_onnxruntime import RapidOCR  # noqa: E402

rapid_small = RapidOCR(det_limit_side_len=320, det_limit_type="max", use_cls=False)

cap = cv2.VideoCapture(VIDEO)
fps = cap.get(cv2.CAP_PROP_FPS)
crops = []
for sec in np.arange(0.5, 13, 0.75):
    cap.set(cv2.CAP_PROP_POS_MSEC, sec * 1000)
    ok, frame = cap.read()
    if not ok:
        break
    d = veh(frame, conf=0.4, classes={2, 5, 7})
    for b in d.xyxy:
        x1, y1, x2, y2 = b.astype(int)
        if x2 - x1 < 150:
            continue
        vc = frame[y1:y2, x1:x2]
        dets = r.detector.predict(vc)
        if not dets:
            continue
        bb = max(dets, key=lambda q: q.confidence).bounding_box
        pc = vc[max(0, bb.y1 - 4):bb.y2 + 4, max(0, bb.x1 - 4):bb.x2 + 4]
        if pc.size and pc.shape[1] >= 30:
            crops.append(pc)
print("plate crops:", len(crops))
tim = {"s": [], "xs": [], "rapid_rec": [], "rapid_small": []}
for i, pc in enumerate(crops):
    cv2.imwrite(str(OUT / f"plate_{i:02d}.jpg"), pc)
    rgb = cv2.cvtColor(pc, cv2.COLOR_BGR2RGB)
    t0 = time.perf_counter(); ps = r.ocr.run_one(rgb, return_confidence=True); tim["s"].append(time.perf_counter() - t0)
    t0 = time.perf_counter(); px = ocr_xs.run_one(rgb, return_confidence=True); tim["xs"].append(time.perf_counter() - t0)
    big = cv2.resize(pc, None, fx=max(1, 160 / pc.shape[1]), fy=max(1, 160 / pc.shape[1]), interpolation=cv2.INTER_CUBIC)
    t0 = time.perf_counter(); rr, _ = r._rapid_ocr()(big, use_det=False, use_cls=False); tim["rapid_rec"].append(time.perf_counter() - t0)
    t0 = time.perf_counter(); rs, _ = rapid_small(cv2.copyMakeBorder(big, 10, 10, 10, 10, cv2.BORDER_REPLICATE)); tim["rapid_small"].append(time.perf_counter() - t0)
    rec_txt = rr[0][0] if rr else ""
    small_txt = " | ".join(x[1] for x in rs) if rs else ""
    print(f"{i:02d} {pc.shape[1]:3d}px  S={ps.plate.replace('_',''):11s} {np.mean(ps.char_probs[:len(ps.plate.replace('_',''))]):.2f}"
          f"  XS={px.plate.replace('_',''):11s}  rapidRec={rec_txt:14s} rapidDet={small_txt}  -> PK {plate_text.normalise(ps.plate)}")
for k, v in tim.items():
    print(f"{k:12s} median {np.median(v) * 1000:6.1f} ms")
