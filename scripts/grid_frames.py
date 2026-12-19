"""Save frames with a labelled 10% grid (helps placing zones for sample videos)."""
import sys
from pathlib import Path

import cv2

out = Path(sys.argv[1])
out.mkdir(parents=True, exist_ok=True)
for spec in sys.argv[2:]:
    path, *secs = spec.split("@")
    secs = [float(s) for s in (secs[0].split(",") if secs else ["1"])]
    cap = cv2.VideoCapture(path)
    for s in secs:
        cap.set(cv2.CAP_PROP_POS_MSEC, s * 1000)
        ok, f = cap.read()
        if not ok:
            continue
        f = cv2.resize(f, (1280, int(f.shape[0] * 1280 / f.shape[1])))
        h, w = f.shape[:2]
        for i in range(1, 10):
            x, y = int(w * i / 10), int(h * i / 10)
            cv2.line(f, (x, 0), (x, h), (0, 255, 255), 1)
            cv2.line(f, (0, y), (w, y), (0, 255, 255), 1)
            cv2.putText(f, f".{i}", (x + 2, 14), cv2.FONT_HERSHEY_SIMPLEX, 0.45, (0, 255, 255), 1)
            cv2.putText(f, f".{i}", (2, y - 3), cv2.FONT_HERSHEY_SIMPLEX, 0.45, (0, 255, 255), 1)
        name = f"{Path(path).stem}_{s:04.1f}.jpg"
        cv2.imwrite(str(out / name), f, [cv2.IMWRITE_JPEG_QUALITY, 80])
        print(name)
