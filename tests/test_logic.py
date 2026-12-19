"""Unit tests for plate rules, zone geometry and analyzers (no models needed)."""
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

from app import plate_text as pt  # noqa: E402
from app import zones as zm  # noqa: E402
from app.config import merged_settings  # noqa: E402
from app.employee import EmployeeAnalyzer  # noqa: E402
from app.parking import ParkingAnalyzer  # noqa: E402


# ------------------------------------------------------------- plate rules
def test_pakistan_basic():
    assert pt.pakistan_format("LEA1234") == ("LEA-1234", True)
    assert pt.pakistan_format("ABC-123") == ("ABC-123", True)
    assert pt.pakistan_format("lea 1234") == ("LEA-1234", True)
    assert pt.pakistan_format("AB 1234") == ("AB-1234", True)


def test_pakistan_corrections():
    # digits read as letters in the number part and vice versa
    assert pt.pakistan_format("LEA12B4")[0] == "LEA-1284"
    assert pt.pakistan_format("1EA1234")[0] == "IEA-1234"
    assert pt.pakistan_format("LEAI234")[0] == "LEA-1234"
    assert pt.pakistan_format("LE0O123")[1] in (True, False)  # ambiguous but must not crash


def test_pakistan_noise_and_year():
    assert pt.pakistan_format("PUNJABLEA1234")[0] == "LEA-1234"
    assert pt.pakistan_format("SINDHBKX552") == ("BKX-552", True)
    plate, ok = pt.pakistan_format("LEB071234")
    assert plate == "LEB-07-1234" and ok


def test_normalise_regions():
    assert pt.normalise("LEA1234", "PK") == ("LEA-1234", True)
    p, ok = pt.normalise("B123XYZ", "PK")  # foreign plate still accepted
    assert p == "B123XYZ" and ok is False
    assert pt.normalise("AB", "PK") == (None, False)
    assert pt.normalise("KA01AB1234", "GENERIC") == ("KA01AB1234", True)


def test_vote():
    plate, conf = pt.vote([("LEA-1234", 0.9), ("LEA-1Z34", 0.5), ("LEA-1234", 0.8), ("LFA-1234", 0.4)])
    assert plate == "LEA-1234" and 0 < conf <= 1
    assert pt.vote([]) == (None, 0.0)


def test_similar():
    assert pt.similar("LEA-1234", "LEA-1284")
    assert not pt.similar("LEA-1234", "BKX-552")


# ---------------------------------------------------------------- geometry
def test_gate_crossing_direction():
    g = zm.GateLine(np.array([0, 100], np.float32), np.array([200, 100], np.float32))
    assert g.crossed((50, 80), (50, 120)) == "entry"   # moving down the image
    assert g.crossed((50, 120), (50, 80)) == "exit"
    assert g.crossed((50, 80), (60, 90)) is None
    assert g.crossed((250, 80), (250, 120)) is None    # outside the segment
    g.invert = True
    assert g.crossed((50, 80), (50, 120)) == "exit"


def test_slot_coverage():
    z = zm.to_pixels({"slots": [{"id": "s1", "name": "S1", "points": [[0.1, 0.1], [0.3, 0.1], [0.3, 0.3], [0.1, 0.3]]}],
                      "workstations": [], "restricted": [], "gate": None}, 1000, 1000)
    s = z.slots[0]
    assert abs(s.box_coverage(100, 100, 300, 300) - 1.0) < 0.05
    assert abs(s.box_coverage(100, 100, 200, 300) - 0.5) < 0.05
    assert s.box_coverage(500, 500, 600, 600) == 0.0


def test_zone_validation():
    clean = zm.validate({"workstations": [{"points": [[0, 0], [1, 0]]}],
                         "slots": [{"name": "A", "points": [[0, 0], [1, 0], [1, 2]]}],
                         "gate": {"p1": [0.1, 0.5], "p2": [0.9, 0.5]}})
    assert clean["workstations"] == []          # fewer than 3 points
    assert clean["slots"][0]["points"][2] == [1.0, 1.0]  # clamped
    assert clean["gate"]["invert"] is False


# --------------------------------------------------------------- analyzers
def _kpts_standing(x, y, h):
    k = np.zeros((17, 3), np.float32)
    k[:, 2] = 0.9
    k[0] = [x, y + 0.05 * h, 0.9]
    k[5], k[6] = [x - 0.1 * h, y + 0.2 * h, .9], [x + 0.1 * h, y + 0.2 * h, .9]
    k[7], k[8] = [x - 0.12 * h, y + 0.35 * h, .9], [x + 0.12 * h, y + 0.35 * h, .9]
    k[9], k[10] = [x - 0.12 * h, y + 0.48 * h, .9], [x + 0.12 * h, y + 0.48 * h, .9]
    k[11], k[12] = [x - 0.07 * h, y + 0.5 * h, .9], [x + 0.07 * h, y + 0.5 * h, .9]
    k[13], k[14] = [x - 0.07 * h, y + 0.73 * h, .9], [x + 0.07 * h, y + 0.73 * h, .9]
    k[15], k[16] = [x - 0.07 * h, y + 0.97 * h, .9], [x + 0.07 * h, y + 0.97 * h, .9]
    return k


def _kpts_sitting(x, y, h):
    k = _kpts_standing(x, y, h)
    # thighs horizontal, shins vertical
    k[13], k[14] = [x - 0.25 * h, y + 0.53 * h, .9], [x + 0.25 * h, y + 0.53 * h, .9]
    k[15], k[16] = [x - 0.25 * h, y + 0.8 * h, .9], [x + 0.25 * h, y + 0.8 * h, .9]
    return k


def test_employee_activity_and_desk():
    s = merged_settings({"idle_seconds": 5, "away_after": 2, "present_after": 1})
    pz = zm.to_pixels({"workstations": [{"id": "d1", "name": "Desk 1",
                                         "points": [[0.0, 0.0], [0.5, 0.0], [0.5, 1.0], [0.0, 1.0]]}],
                       "restricted": [], "slots": [], "gate": None}, 1000, 1000)
    roster = [{"id": "e1", "code": "EMP-1", "name": "Ayesha Khan", "role": "Teller", "department": "Cash"}]
    ana = EmployeeAnalyzer(pz, s, (1000, 1000), roster, {"d1": "e1"})
    ids = np.array([1])
    t = 0.0
    events = []
    # sitting still at the desk for 8 s -> sitting then idle, desk present
    for i in range(80):
        t = i * 0.1
        box = np.array([[150, 300, 350, 700]], np.float32)
        events += ana.update(t, box, ids, _kpts_sitting(250, 300, 400)[None])
    tr = ana.tracks[1]
    assert tr.posture == "sitting"
    assert tr.activity == "idle"
    assert ana.desks[0].state == "present"
    # walk away to the right side
    for i in range(80, 140):
        t = i * 0.1
        x = 250 + (i - 80) * 15
        box = np.array([[x - 100, 300, x + 100, 700]], np.float32)
        events += ana.update(t, box, ids, _kpts_standing(x, 300, 400)[None])
    assert ana.tracks[1].activity == "walking"
    assert ana.desks[0].state == "away"
    types = [e["type"] for e in events]
    assert "desk_present" in types and "desk_left" in types
    k = ana.kpis()
    assert k["breaks"] == 1 and 0 < k["active_pct"] < 100
    rows = ana.people_stats()
    assert rows and rows[0]["id"] == 1 and rows[0]["desk"] == "Desk 1" and rows[0]["idle"] > 0
    # desk-based identity: the person at Desk 1 is Ayesha Khan, named everywhere
    assert ana.tracks[1].employee == "e1"
    assert ana.people()[0]["label"] == "Ayesha K."
    assert any("Ayesha Khan left Desk 1" in e["message"] for e in events)
    emp = ana.employees_report(t)[0]
    assert emp["name"] == "Ayesha Khan" and emp["breaks"] == 1 and emp["status"] in ("walking", "away")
    assert emp["working"] > 0 and emp["idle"] > 0 and emp["away"] > 0
    assert emp["activity_seconds"]["idle"] > 0 and emp["activity_segments"] and emp["status_segments"]


def test_identity_survives_tracker_id_swap():
    """A colleague stands behind a seated employee; the tracker swaps their IDs."""
    s = merged_settings({"present_after": 1})
    pz = zm.to_pixels({"workstations": [{"id": "c1", "name": "Counter 1",
                                         "points": [[0.0, 0.0], [0.6, 0.0], [0.6, 1.0], [0.0, 1.0]]}],
                       "restricted": [], "slots": [], "gate": None}, 1000, 1000)
    roster = [{"id": "e2", "code": "EMP-2", "name": "Ayesha Khan", "role": "Officer", "department": "Branch"}]
    ana = EmployeeAnalyzer(pz, s, (1000, 1000), roster, {"c1": "e2"})
    seated = [150, 450, 350, 850]       # employee in her seat
    behind = [200, 150, 400, 750]       # colleague standing behind her (overlapping)
    t = 0.0
    for i in range(60):                 # she is identified at the counter, then a colleague stands behind her
        t = i * 0.1
        if i < 20:
            ana.update(t, np.array([seated], np.float32), np.array([1]), None)
        elif i % 4 == 0:                # her detection drops out now and then (hidden by the colleague)
            ana.update(t, np.array([behind], np.float32), np.array([2]), None)
        else:
            ana.update(t, np.array([seated, behind], np.float32), np.array([1, 2]), None)
        if 2 in ana.tracks:
            assert ana.tracks[2].employee is None, f"colleague took the name at t={t}"
    assert ana.tracks[1].employee == "e2" and ana.tracks[2].employee is None
    for i in range(60, 80):             # tracker swaps the IDs (1 = colleague, 3 = her new ID)
        t = i * 0.1
        ana.update(t, np.array([behind, seated], np.float32), np.array([1, 3]), None)
    assert ana.tracks[3].employee == "e2", "name must stay with the person in the seat"
    assert ana.tracks[1].employee is None
    labels = {p["id"]: p["label"] for p in ana.people()}
    assert labels[3] == "Ayesha K." and labels[1] == "Person 1"


def test_roster_assignment():
    from app import employees as em

    roster = em.DEMO_ROSTER
    m = em.desk_assignments([{"id": "a"}, {"id": "b", "employee_id": "e5"}, {"id": "c", "employee_id": "none"}], roster)
    assert m == {"b": "e5", "a": "e1"}       # explicit assignment kept, free desk gets the next employee, "none" stays empty
    assert em.initials("Ahmed Raza") == "AR" and em.short_name("Ahmed Raza") == "Ahmed R."


def test_parking_entry_exit_and_slots():
    s = merged_settings({"slot_debounce": 0.5})
    pz = zm.to_pixels({"workstations": [], "restricted": [],
                       "slots": [{"id": "s1", "name": "S1", "points": [[0.6, 0.6], [0.9, 0.6], [0.9, 0.9], [0.6, 0.9]]}],
                       "gate": {"p1": [0.0, 0.5], "p2": [0.5, 0.5]}}, 1000, 1000)

    class FakeReader:
        region = "PK"

        def read(self, crop):
            return "LEA1234", 0.9, (10, 10, 60, 30)

    ana = ParkingAnalyzer(pz, s, FakeReader())
    frame = np.zeros((1000, 1000, 3), np.uint8)
    ev = []
    for i in range(30):  # car drives down through the gate
        y = 300 + i * 15
        ev += ana.update(i * 0.1, frame, 1.0, np.array([[150, y - 60, 300, y + 60]], np.float32), np.array([7]), np.array([2]))
    assert ana.entries == 1 and ana.exits == 0
    rec = ana.records_list()[0]
    assert rec["event"] == "entry" and rec["plate"] == "LEA-1234" and rec["vehicle_type"] == "Car"
    # a second car parks in the slot
    for i in range(30, 50):
        ev += ana.update(i * 0.1, frame, 1.0, np.array([[620, 620, 880, 880]], np.float32), np.array([9]), np.array([2]))
    assert ana.slots[0].occupied
    k = ana.kpis()
    assert k["slots_occupied"] == 1 and k["plate_rate"] == 100.0 and k["types"].get("Car", 0) >= 1


if __name__ == "__main__":
    import inspect

    fails = 0
    for name, fn in list(globals().items()):
        if name.startswith("test_") and inspect.isfunction(fn):
            try:
                fn()
                print("PASS", name)
            except Exception as exc:  # noqa: BLE001
                fails += 1
                print("FAIL", name, repr(exc))
    sys.exit(1 if fails else 0)
