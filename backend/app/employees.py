"""Employee roster (demo names) and desk assignment.

Identity in this PoC is desk based: every workstation zone can be assigned to an
employee. A tracked person who settles at a workstation takes that employee's
name and keeps it while moving around. No face recognition is used.
"""
from __future__ import annotations

import json
import re

from .config import DATA_DIR

ROSTER_PATH = DATA_DIR / "employees.json"

DEMO_ROSTER = [
    {"id": "e1", "code": "EMP-1001", "name": "Ahmed Raza", "role": "Relationship Manager", "department": "Corporate Banking"},
    {"id": "e2", "code": "EMP-1002", "name": "Ayesha Khan", "role": "Customer Service Officer", "department": "Branch Banking"},
    {"id": "e3", "code": "EMP-1003", "name": "Bilal Hussain", "role": "Cash Officer", "department": "Cash Operations"},
    {"id": "e4", "code": "EMP-1004", "name": "Fatima Malik", "role": "Operations Manager", "department": "Branch Operations"},
    {"id": "e5", "code": "EMP-1005", "name": "Usman Tariq", "role": "Credit Analyst", "department": "Consumer Finance"},
    {"id": "e6", "code": "EMP-1006", "name": "Sana Iqbal", "role": "Account Opening Officer", "department": "Branch Banking"},
    {"id": "e7", "code": "EMP-1007", "name": "Hamza Sheikh", "role": "Teller", "department": "Cash Operations"},
    {"id": "e8", "code": "EMP-1008", "name": "Zainab Ali", "role": "Personal Banking Officer", "department": "Branch Banking"},
    {"id": "e9", "code": "EMP-1009", "name": "Imran Qureshi", "role": "Trade Finance Officer", "department": "Trade Finance"},
    {"id": "e10", "code": "EMP-1010", "name": "Kashif Mehmood", "role": "Risk Analyst", "department": "Risk Management"},
    {"id": "e11", "code": "EMP-1011", "name": "Faisal Javed", "role": "Contact Centre Team Lead", "department": "Phone Banking"},
    {"id": "e12", "code": "EMP-1012", "name": "Hira Aslam", "role": "Phone Banking Officer", "department": "Phone Banking"},
    {"id": "e13", "code": "EMP-1013", "name": "Mariam Baig", "role": "Phone Banking Officer", "department": "Phone Banking"},
    {"id": "e14", "code": "EMP-1014", "name": "Omar Farooq", "role": "Phone Banking Officer", "department": "Phone Banking"},
    {"id": "e15", "code": "EMP-1015", "name": "Saad Siddiqui", "role": "Phone Banking Officer", "department": "Phone Banking"},
    {"id": "e16", "code": "EMP-1016", "name": "Nida Hassan", "role": "Phone Banking Officer", "department": "Phone Banking"},
    {"id": "e17", "code": "EMP-1017", "name": "Asad Mahmood", "role": "Treasury Officer", "department": "Treasury"},
    {"id": "e18", "code": "EMP-1018", "name": "Junaid Akhtar", "role": "IT Support Officer", "department": "Information Technology"},
    {"id": "e19", "code": "EMP-1019", "name": "Rizwan Haider", "role": "Loan Officer", "department": "Consumer Finance"},
]

_ID = re.compile(r"^[A-Za-z0-9_\-]{1,24}$")


def _clean(items) -> list[dict]:
    out, seen = [], set()
    for i, e in enumerate(items or []):
        eid = str(e.get("id") or f"e{i + 1}")
        if not _ID.match(eid) or eid in seen:
            eid = f"e{len(seen) + 1}x{i}"
        seen.add(eid)
        name = str(e.get("name") or "").strip()[:40]
        if not name:
            continue
        out.append({
            "id": eid,
            "code": str(e.get("code") or f"EMP-{1000 + i + 1}").strip()[:16],
            "name": name,
            "role": str(e.get("role") or "").strip()[:40],
            "department": str(e.get("department") or "").strip()[:40],
        })
    return out


def load() -> list[dict]:
    if ROSTER_PATH.exists():
        try:
            data = _clean(json.loads(ROSTER_PATH.read_text(encoding="utf-8")))
            if data:
                return data
        except (OSError, ValueError):
            pass
    return [dict(e) for e in DEMO_ROSTER]


def save(items) -> list[dict]:
    data = _clean(items)
    if not data:
        raise ValueError("The employee list cannot be empty.")
    ROSTER_PATH.write_text(json.dumps(data, indent=2), encoding="utf-8")
    return data


def desk_assignments(workstations: list[dict], roster: list[dict]) -> dict[str, str]:
    """Map workstation id -> employee id.

    Uses the assignment stored on each workstation; desks without one get the
    next unassigned employee from the roster (so demos always show names).
    """
    ids = {e["id"] for e in roster}
    mapping: dict[str, str] = {}
    for w in workstations:
        eid = w.get("employee_id")
        if eid in ids and eid not in mapping.values():
            mapping[w["id"]] = eid
    free = [e["id"] for e in roster if e["id"] not in mapping.values()]
    for w in workstations:
        if w["id"] not in mapping and w.get("employee_id") != "none" and free:
            mapping[w["id"]] = free.pop(0)
    return mapping


def initials(name: str) -> str:
    parts = [p for p in name.split() if p]
    return (parts[0][0] + (parts[-1][0] if len(parts) > 1 else "")).upper() if parts else "?"


def short_name(name: str) -> str:
    parts = name.split()
    return f"{parts[0]} {parts[-1][0]}." if len(parts) > 1 else name
