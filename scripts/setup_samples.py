"""Register the bundled sample videos (with pre-drawn zones) in the video library.

Sources (all free to use / redistribute):
  Intel IoT DevKit sample-videos  - CC BY 4.0 (attribution below)
  Pexels                          - Pexels License (free to use, no attribution required)
"""
from __future__ import annotations

import json
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
from app import config, videos  # noqa: E402
from app import zones as zones_mod  # noqa: E402

RAW = ROOT / "samples_raw"


def rect(x1, y1, x2, y2):
    return [[x1, y1], [x2, y1], [x2, y2], [x1, y2]]


SAMPLES = [
    {
        "file": "emp_bank_branch.mp4", "name": "Bank branch · customer service desks", "module": "employee", "order": 1,
        "credit": "Pixabay video 40811 by AlexKopeykin (Pixabay Content License); cropped, signage blurred, looped",
        "zones": {"workstations": [
            {"id": "d1", "name": "Desk 1", "employee_id": "e6", "points": rect(0.35, 0.37, 0.53, 0.66)},
            {"id": "d2", "name": "Desk 2", "employee_id": "e8", "points": rect(0.75, 0.42, 0.97, 0.78)},
        ]},
    },
    {
        "file": "emp_contact_centre.mp4", "name": "Contact centre · 6 workstations", "module": "employee", "order": 2,
        "credit": "Pexels video 5452720 by Tima Miroshnichenko (Pexels License)",
        "zones": {"workstations": [
            {"id": "d1", "name": "Desk 1", "employee_id": "e11", "points": rect(0.415, 0.246, 0.537, 0.448)},
            {"id": "d2", "name": "Desk 2", "employee_id": "e12", "points": rect(0.605, 0.266, 0.759, 0.600)},
            {"id": "d3", "name": "Desk 3", "employee_id": "e13", "points": rect(0.823, 0.310, 0.964, 0.536)},
            {"id": "d4", "name": "Desk 4", "employee_id": "e16", "points": rect(0.045, 0.521, 0.220, 0.756)},
            {"id": "d5", "name": "Desk 5", "employee_id": "e14", "points": rect(0.364, 0.451, 0.587, 0.808)},
            {"id": "d6", "name": "Desk 6", "employee_id": "e15", "points": rect(0.639, 0.620, 0.937, 1.000)},
        ]},
    },
    {
        "file": "emp_openplan.mp4", "name": "Open-plan office · employee arrives", "module": "employee", "order": 3,
        "credit": "Pexels video 5484894 by cottonbro studio (Pexels License); trimmed",
        "zones": {"workstations": [
            {"id": "d1", "name": "Desk 1", "employee_id": "e17", "points": rect(0.013, 0.462, 0.295, 1.000)},
            {"id": "d2", "name": "Desk 2", "employee_id": "e19", "points": rect(0.404, 0.407, 0.554, 0.653)},
            {"id": "d3", "name": "Desk 3", "employee_id": "e18", "points": rect(0.702, 0.440, 0.890, 0.690)},
        ]},
    },
    {
        "file": "emp_office_leave.mp4", "name": "Office · employees leave their desks", "module": "employee", "order": 4,
        "credit": "Pexels video 8371851 by cottonbro studio (Pexels License)",
        "zones": {"workstations": [
            {"id": "d1", "name": "Desk 1", "employee_id": "e9", "points": rect(0.17, 0.25, 0.42, 0.78)},
            {"id": "d2", "name": "Desk 2", "employee_id": "e10", "points": rect(0.50, 0.28, 0.72, 0.85)},
        ]},
    },
    {
        "file": "emp_manager_office.mp4", "name": "Manager's office · steps away and returns", "module": "employee", "order": 5,
        "credit": "Pexels video 6698957 by Tima Miroshnichenko (Pexels License)",
        "zones": {"workstations": [
            {"id": "m1", "name": "Manager desk", "employee_id": "e4", "points": rect(0.392, 0.450, 0.600, 1.000)},
        ]},
    },
    {
        "file": "emp_idle_desk.mp4", "name": "Office · employee idle at desk", "module": "employee", "order": 6,
        "credit": "Pexels video 8371028 by cottonbro studio (Pexels License); extended",
        "zones": {"workstations": [
            {"id": "d1", "name": "Desk 1", "employee_id": "e1", "points": rect(0.10, 0.05, 0.90, 1.00)},
        ]},
    },
    {
        "file": "emp_reception.mp4", "name": "Service counter · staff and customers", "module": "employee", "order": 7,
        "credit": "Pexels video 8465135 by cottonbro studio (Pexels License)",
        "zones": {"workstations": [
            {"id": "c1", "name": "Counter 1", "employee_id": "e2", "points": rect(0.28, 0.45, 0.56, 1.0)},
        ]},
    },
    {
        "file": "emp_warehouse.mp4", "name": "Work floor · restricted area alerts", "module": "employee", "order": 8,
        "credit": "Intel IoT DevKit sample-videos (worker-zone-detection.mp4), CC BY 4.0",
        "zones": {"restricted": [
            {"id": "r1", "name": "Hazard zone", "points": [[0.51, 0.47], [0.98, 0.63], [0.98, 1.0], [0.21, 1.0]]},
        ]},
    },
    {
        "file": "park_karachi_road.mp4", "name": "Karachi road · Pakistani number plates", "module": "parking", "order": 9,
        "credit": "Pexels video 35549732 by Abdul Wali Khan (Pexels License)",
        "zones": {"gate": {"p1": [0.02, 0.55], "p2": [0.98, 0.55], "invert": False}},
    },
    {
        "file": "park_gate_exit.mp4", "name": "Parking garage exit · ANPR and bay occupancy", "module": "parking", "order": 10,
        "credit": "Pexels video 37508953 by Ivan Chumak (Pexels License)",
        "zones": {"gate": {"p1": [0.56, 0.45], "p2": [0.56, 0.99], "invert": False},
                  "slots": [{"id": "b1", "name": "Bay 1", "points": rect(0.10, 0.52, 0.48, 0.93)}]},
    },
]


def main(only: list[str] | None = None):
    # remove previously registered samples
    for m in videos.list_videos():
        if m.get("sample"):
            shutil.rmtree(config.VIDEOS_DIR / m["id"], ignore_errors=True)
    credits = ["Sample video credits", "====================", ""]
    for s in SAMPLES:
        if only and s["file"] not in only:
            continue
        src = RAW / s["file"]
        if not src.exists():
            print("missing", src)
            continue
        meta = videos.add_video(src, s["name"] + src.suffix, sample=True, module=s["module"], move=False)
        meta.update({"order": s["order"], "credit": s["credit"], "name": s["name"]})
        (config.VIDEOS_DIR / meta["id"] / "meta.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")
        zones_mod.save(meta["id"], s["zones"])
        credits.append(f"- {s['name']}: {s['credit']}")
        print("added", meta["id"], s["name"], f"{meta['width']}x{meta['height']} {meta['duration']}s")
    credits += ["", "Intel IoT DevKit sample-videos: https://github.com/intel-iot-devkit/sample-videos (CC BY 4.0)",
                "Pexels License: https://www.pexels.com/license/",
                "Pixabay Content License: https://pixabay.com/service/license-summary/"]
    (config.VIDEOS_DIR / "CREDITS.txt").write_text("\n".join(credits) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main(sys.argv[1:] or None)
