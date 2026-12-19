"""Video file reading.

PyAV (FFmpeg) with multi-threaded decoding is ~6x faster than OpenCV on
low-end CPUs, so it is used when available; OpenCV is the fallback. Phone
videos with a rotation flag are turned upright automatically.
"""
from __future__ import annotations

import logging

import cv2
import numpy as np

log = logging.getLogger("cctv.sources")

_ROTATIONS = {
    0: lambda f: f,
    90: lambda f: cv2.rotate(f, cv2.ROTATE_90_CLOCKWISE),
    270: lambda f: cv2.rotate(f, cv2.ROTATE_90_COUNTERCLOCKWISE),
    180: lambda f: cv2.rotate(f, cv2.ROTATE_180),
}


def _small(img, size=(64, 64)):
    return cv2.resize(cv2.cvtColor(img, cv2.COLOR_BGR2GRAY), size, interpolation=cv2.INTER_AREA).astype(np.float32)


class FileSource:
    """Yields (frame_index, time_seconds, bgr_frame) for every `step`-th frame."""

    def __init__(self, path: str, step: int, fps: float):
        self.path = path
        self.step = max(1, int(step))
        self.fps = fps or 25.0
        self.backend = None
        self._idx = -1
        self._rot = 0
        try:
            self._open_av()
            self.backend = "pyav"
        except Exception as exc:  # pragma: no cover - depends on file / install
            log.info("PyAV unavailable for %s (%s), using OpenCV", path, exc)
            self._open_cv()
            self.backend = "opencv"

    # ---------------------------------------------------------------- PyAV
    def _open_av(self):
        import av

        self._container = av.open(self.path)
        stream = self._container.streams.video[0]
        try:
            stream.codec_context.thread_type = "AUTO"
        except Exception:
            pass
        self._stream = stream
        self._iter = self._container.decode(stream)
        first = next(self._iter)
        img = first.to_ndarray(format="bgr24")
        # match OpenCV's orientation (it applies the rotation flag)
        cap = cv2.VideoCapture(self.path)
        ok, ref = cap.read()
        cap.release()
        if ok and ref is not None:
            best, best_d = 0, None
            for rot, fn in _ROTATIONS.items():
                cand = fn(img)
                if cand.shape[:2] != ref.shape[:2]:
                    continue
                d = float(np.abs(_small(cand) - _small(ref)).mean())
                if best_d is None or d < best_d:
                    best, best_d = rot, d
            self._rot = best
        self._pending = (first, img)

    def _next_av(self):
        while True:
            if self._pending is not None:
                frame, img = self._pending
                self._pending = None
            else:
                try:
                    frame = next(self._iter)
                except StopIteration:
                    return None
                img = None
            self._idx += 1
            if self._idx % self.step:
                continue
            if img is None:
                img = frame.to_ndarray(format="bgr24")
            t = float(frame.time) if frame.time is not None else self._idx / self.fps
            return self._idx, t, _ROTATIONS[self._rot](img)

    # -------------------------------------------------------------- OpenCV
    def _open_cv(self):
        self._cap = cv2.VideoCapture(self.path)
        if not self._cap.isOpened():
            raise RuntimeError("The video file could not be opened.")

    def _next_cv(self):
        while True:
            self._idx += 1
            if self._idx % self.step == 0:
                ok, frame = self._cap.read()
                if not ok or frame is None:
                    return None
                return self._idx, self._idx / self.fps, frame
            if not self._cap.grab():
                return None

    # ----------------------------------------------------------------- API
    def next(self):
        for attempt in range(3):
            try:
                return self._next_av() if self.backend == "pyav" else self._next_cv()
            except Exception as exc:
                log.warning("decode error at frame %s (%s): %s", self._idx, self.backend, exc)
                if self.backend == "pyav":
                    # continue with OpenCV from the same position
                    try:
                        self._container.close()
                    except Exception:
                        pass
                    try:
                        self._open_cv()
                        self._cap.set(cv2.CAP_PROP_POS_FRAMES, max(0, self._idx + 1))
                        self.backend = "opencv"
                        continue
                    except Exception as exc2:  # pragma: no cover
                        log.warning("OpenCV fallback failed: %s", exc2)
                        return None
                import time

                time.sleep(0.3)  # transient (e.g. low memory): retry
        return None

    def close(self):
        try:
            if self.backend == "pyav":
                self._container.close()
            elif self.backend == "opencv":
                self._cap.release()
        except Exception:
            pass
