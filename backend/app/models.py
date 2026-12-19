"""Model hub: loads AI models once, picks the fastest setup for this PC, thread safe.

On the first start the hub measures each detector with OpenVINO and ONNX
Runtime at 640 px and 480 px input size and keeps the best combination
(640 px when the computer is fast enough, otherwise 480 px). The decision
is cached in data/runtime_profile.json so later starts are instant.
"""
from __future__ import annotations

import json
import logging
import os
import platform
import threading
import time

from . import config
from .inference import YoloModel

log = logging.getLogger("cctv.models")
PROFILE = config.DATA_DIR / "runtime_profile.json"
FAST_ENOUGH_MS = 140.0   # use 640 px input when one inference is at most this slow


class _Locked:
    """Serialise calls to a model (one inference request per model)."""

    def __init__(self, model):
        self._m = model
        self._lock = threading.Lock()

    def __call__(self, *a, **kw):
        with self._lock:
            return self._m(*a, **kw)

    def __getattr__(self, item):
        return getattr(self._m, item)


def _machine_key() -> str:
    return f"{platform.processor()}|{os.cpu_count()}"


def _load_profile() -> dict:
    try:
        data = json.loads(PROFILE.read_text(encoding="utf-8"))
        if data.get("machine") == _machine_key():
            return data
    except (OSError, ValueError):
        pass
    return {"machine": _machine_key(), "models": {}}


def _save_profile(p: dict) -> None:
    try:
        PROFILE.write_text(json.dumps(p, indent=2), encoding="utf-8")
    except OSError:
        pass


class ModelHub:
    def __init__(self):
        self._lock = threading.Lock()
        self.pose = None
        self.vehicle = None
        self.plates = None
        self.errors: dict[str, str] = {}
        self.info: dict[str, dict] = {}
        self.state = "idle"     # idle | preparing | ready

    # --------------------------------------------------------- selection
    def _select(self, kind: str, pose: bool):
        files = {sz: config.MODELS_DIR / f"{kind}_{sz}.onnx" for sz in (640, 480)}
        files = {sz: p for sz, p in files.items() if p.exists()}
        if not files:
            raise FileNotFoundError(f"Model files for '{kind}' are missing in {config.MODELS_DIR}")
        prof = _load_profile()
        entry = prof["models"].get(kind)
        forced = os.environ.get("CCTV_MODEL_SIZE")
        if entry and entry.get("size") in files and not forced:
            m = YoloModel(files[entry["size"]], pose=pose, prefer=entry["backend"])
            if m.backend == entry["backend"]:
                return m, entry
        # measure every combination once on this computer
        results = []
        for sz, path in sorted(files.items(), reverse=True):
            for backend in ("openvino", "onnxruntime"):
                try:
                    m = YoloModel(path, pose=pose, prefer=backend)
                    if m.backend != backend:
                        continue
                    ms = m.latency_ms()
                    results.append((sz, backend, ms, m))
                    log.info("profile %s %spx %s: %.1f ms", kind, sz, backend, ms)
                except Exception as exc:  # pragma: no cover
                    log.warning("profile %s %s %s failed: %s", kind, sz, backend, exc)
        if not results:
            raise RuntimeError(f"No runtime could load the '{kind}' model")
        best_by_size = {}
        for sz, backend, ms, m in results:
            if sz not in best_by_size or ms < best_by_size[sz][2]:
                best_by_size[sz] = (sz, backend, ms, m)
        if forced and forced.isdigit() and int(forced) in best_by_size:
            pick = best_by_size[int(forced)]
        elif 640 in best_by_size and best_by_size[640][2] <= FAST_ENOUGH_MS:
            pick = best_by_size[640]
        else:
            pick = min(best_by_size.values(), key=lambda r: (r[0] != 480, r[2]))
        entry = {"size": pick[0], "backend": pick[1], "ms": round(pick[2], 1),
                 "measured": {f"{r[0]}-{r[1]}": round(r[2], 1) for r in results}}
        prof["models"][kind] = entry
        _save_profile(prof)
        return pick[3], entry

    # -------------------------------------------------------------- loading
    def ensure(self, module: str) -> None:
        with self._lock:
            if module == "employee" and self.pose is None:
                self.pose = self._load("pose", lambda: self._select("person_pose", True))
            if module == "parking":
                if self.vehicle is None:
                    self.vehicle = self._load("vehicle", lambda: self._select("vehicle_detect", False))
                if self.plates is None:
                    from .anpr import PlateReader
                    self.plates = self._load("plates", lambda: (PlateReader(), {"backend": "onnxruntime"}))
        need = ["pose"] if module == "employee" else ["vehicle", "plates"]
        missing = [n for n in need if getattr(self, n) is None]
        if missing:
            raise RuntimeError("AI model could not be loaded: " + "; ".join(self.errors.get(m, m) for m in missing))

    def _load(self, name, factory):
        t0 = time.time()
        try:
            m, entry = factory()
            self.info[name] = {**entry, "load_s": round(time.time() - t0, 2)}
            self.errors.pop(name, None)
            return _Locked(m)
        except Exception as exc:
            log.exception("loading %s failed", name)
            self.errors[name] = f"{name}: {exc}"
            return None

    def preload(self) -> None:
        self.state = "preparing"
        for module in ("employee", "parking"):
            try:
                self.ensure(module)
            except Exception as exc:
                log.warning("preload %s: %s", module, exc)
        self.state = "ready"

    def status(self) -> dict:
        return {"state": self.state, "loaded": {k: v for k, v in self.info.items()}, "errors": self.errors}


hub = ModelHub()
