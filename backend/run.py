"""Start the AI CCTV Monitoring demo: local web server + open the dashboard."""
from __future__ import annotations

import logging
import os
import socket
import sys
import threading
import time
import webbrowser
from logging.handlers import RotatingFileHandler
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))


def _free_port(start: int) -> int:
    for port in range(start, start + 50):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            try:
                s.bind(("127.0.0.1", port))
                return port
            except OSError:
                continue
    raise RuntimeError("No free port found")


def _open_browser_when_ready(url: str, port: int):
    for _ in range(120):
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=0.5):
                break
        except OSError:
            time.sleep(0.5)
    if os.environ.get("CCTV_NO_BROWSER") != "1":
        webbrowser.open(url)


def main():
    from app.config import DATA_DIR

    log_dir = DATA_DIR / "logs"
    log_dir.mkdir(parents=True, exist_ok=True)
    handlers = [RotatingFileHandler(log_dir / "app.log", maxBytes=2_000_000, backupCount=2, encoding="utf-8"),
                logging.StreamHandler(sys.stdout)]
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s",
                        handlers=handlers)
    port = _free_port(int(os.environ.get("CCTV_PORT", "8000")))
    url = f"http://127.0.0.1:{port}"
    print("=" * 64)
    print("  AI-Based CCTV Monitoring")
    print(f"  Dashboard: {url}")
    print("  Keep this window open while using the dashboard.")
    print("  Close this window (or press Ctrl+C) to stop.")
    print("=" * 64, flush=True)
    threading.Thread(target=_open_browser_when_ready, args=(url, port), daemon=True).start()

    import uvicorn
    from app.main import app

    uvicorn.run(app, host="127.0.0.1", port=port, log_level="warning", ws="websockets-sansio")


if __name__ == "__main__":
    main()
