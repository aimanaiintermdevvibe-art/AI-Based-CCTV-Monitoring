"""Micro-benchmarks: video decoding options and each ANPR model."""
import os
import sys
import time
from pathlib import Path

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
VIDEO = sys.argv[1] if len(sys.argv) > 1 else str(ROOT / "samples_raw" / "park_karachi_road.mp4")


def decode(label, cap, n=60, step=3):
    t0 = time.perf_counter()
    got = 0
    for i in range(n * step):
        if i % step == 0:
            ok, f = cap.read()
            got += ok
        else:
            cap.grab()
    dt = time.perf_counter() - t0
    print(f"{label:38s} {dt / max(got, 1) * 1000:7.1f} ms per analysed frame (step {step})")
    cap.release()


decode("default", cv2.VideoCapture(VIDEO))
try:
    decode("hw accel ANY", cv2.VideoCapture(VIDEO, cv2.CAP_FFMPEG,
                                            [cv2.CAP_PROP_HW_ACCELERATION, cv2.VIDEO_ACCELERATION_ANY]))
except Exception as e:
    print("hw accel failed", e)
try:
    decode("hw accel D3D11", cv2.VideoCapture(VIDEO, cv2.CAP_FFMPEG,
                                              [cv2.CAP_PROP_HW_ACCELERATION, cv2.VIDEO_ACCELERATION_D3D11]))
except Exception as e:
    print("d3d11 failed", e)
try:
    import av

    t0 = time.perf_counter()
    c = av.open(VIDEO)
    s = c.streams.video[0]
    s.thread_type = "AUTO"
    got = 0
    for i, fr in enumerate(c.decode(s)):
        if i % 3 == 0:
            fr.to_ndarray(format="bgr24")
            got += 1
        if got >= 60:
            break
    print(f"{'pyav threads AUTO':38s} {(time.perf_counter() - t0) / got * 1000:7.1f} ms per analysed frame (step 3)")
except Exception as e:
    print("pyav failed", e)

# ----------------------------------------------------------------- models
from app.anpr import PlateReader  # noqa: E402

r = PlateReader()
cap = cv2.VideoCapture(VIDEO)
cap.set(cv2.CAP_PROP_POS_FRAMES, 200)
ok, frame = cap.read()
crop = frame[600:1000, 0:700]
for name, fn in (("plate detector", lambda: r.detector.predict(crop)),
                 ("fast OCR", lambda: r.ocr.run_one(cv2.resize(crop[200:300, 100:300], (128, 64)), return_confidence=True)),
                 ("rapid OCR", lambda: r._read_lines(crop[250:330, 150:330]))):
    fn()
    ts = []
    for _ in range(8):
        t0 = time.perf_counter()
        fn()
        ts.append((time.perf_counter() - t0) * 1000)
    print(f"{name:20s} median {sorted(ts)[4]:7.1f} ms")
