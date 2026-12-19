"""Annotated result video: H.264 MP4 (plays in the browser), with an OpenCV fallback."""
from __future__ import annotations

import logging
import threading
from fractions import Fraction
from pathlib import Path

import cv2
import numpy as np

log = logging.getLogger("cctv")

WEB_NAME = "annotated_web.mp4"     # browser-playable copy of an older (MPEG-4 part 2) result video


class VideoOut:
    """Write BGR frames to an MP4 file at a constant frame rate.

    Uses libx264 through PyAV so the file can be played directly by the
    dashboard's camera wall; falls back to OpenCV's MPEG-4 writer.
    """

    def __init__(self, path: Path, fps: float, width: int, height: int):
        self.path = Path(path)
        self.w, self.h = width - width % 2, height - height % 2   # H.264 / yuv420p needs even sizes
        self.n = 0
        self._av = None
        self._cv = None
        try:
            import av

            rate = Fraction(fps).limit_denominator(1000) if fps > 0 else Fraction(10, 1)
            self._av = av.open(str(self.path), "w", format="mp4", options={"movflags": "+faststart"})
            st = self._av.add_stream("libx264", rate=rate)
            st.codec_context.width, st.codec_context.height = self.w, self.h
            st.codec_context.pix_fmt = "yuv420p"
            st.codec_context.options = {"preset": "veryfast", "crf": "25"}
            self._st = st
            self._av_mod = av
        except Exception as exc:  # pragma: no cover - depends on the PyAV build
            log.warning("H.264 writer unavailable (%s); using MPEG-4", exc)
            if self._av is not None:
                try:
                    self._av.close()
                except Exception:
                    pass
            self._av = None
            self._cv = cv2.VideoWriter(str(self.path), cv2.VideoWriter_fourcc(*"mp4v"), max(1.0, fps),
                                       (self.w, self.h))

    def write(self, bgr: np.ndarray) -> None:
        img = bgr[: self.h, : self.w]
        if self._av is not None:
            frame = self._av_mod.VideoFrame.from_ndarray(np.ascontiguousarray(img), format="bgr24")
            frame = frame.reformat(format="yuv420p")
            frame.pts = self.n
            for pkt in self._st.encode(frame):
                self._av.mux(pkt)
        else:
            self._cv.write(img)
        self.n += 1

    def release(self) -> None:
        if self._av is not None:
            try:
                for pkt in self._st.encode():
                    self._av.mux(pkt)
            finally:
                self._av.close()
                self._av = None
        if self._cv is not None:
            self._cv.release()
            self._cv = None


# ------------------------------------------------------------------ browser copies
_locks: dict[str, threading.Lock] = {}
_locks_guard = threading.Lock()


def _is_h264(path: Path) -> bool:
    try:
        import av

        with av.open(str(path)) as c:
            return c.streams.video[0].codec_context.name == "h264"
    except Exception:
        return False


def _fresh(dst: Path, src: Path) -> bool:
    return dst.exists() and dst.stat().st_size > 1024 and dst.stat().st_mtime >= src.stat().st_mtime


def playable_video(session_dir: Path) -> Path | None:
    """Path of a browser-playable (H.264) version of the session's result video.

    New sessions are written in H.264 already. Older sessions are converted
    once and the copy is kept next to the original.
    """
    src = session_dir / "annotated.mp4"
    if not src.exists():
        return None
    if _is_h264(src):
        return src
    dst = session_dir / WEB_NAME
    if _fresh(dst, src):
        return dst
    with _locks_guard:
        lock = _locks.setdefault(str(session_dir), threading.Lock())
    with lock:
        if _fresh(dst, src):
            return dst
        tmp = session_dir / "annotated_web.tmp.mp4"
        cap = cv2.VideoCapture(str(src))
        fps = cap.get(cv2.CAP_PROP_FPS) or 10.0
        out = None
        try:
            while True:
                ok, frame = cap.read()
                if not ok:
                    break
                if out is None:
                    out = VideoOut(tmp, fps, frame.shape[1], frame.shape[0])
                out.write(frame)
        finally:
            cap.release()
            if out is not None:
                out.release()
        if out is None or out.n == 0:
            tmp.unlink(missing_ok=True)
            return None
        tmp.replace(dst)
        log.info("converted %s for the browser (%d frames)", session_dir.name, out.n)
        return dst
