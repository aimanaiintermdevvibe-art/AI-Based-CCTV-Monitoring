"""Drive the dashboard in Chrome (headless) and save screenshots.

Uses the installed Google Chrome. The webcam test feeds a real video into
Chrome's fake camera (Y4M file) so the full browser -> server -> browser
webcam path is exercised.

Usage: python scripts/ui_test.py OUT_DIR [--base http://127.0.0.1:8000]
"""
from __future__ import annotations

import sys
import time
from pathlib import Path

import cv2
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
OUT = Path(sys.argv[1])
BASE = sys.argv[3] if len(sys.argv) > 3 and sys.argv[2] == "--base" else "http://127.0.0.1:8000"
OUT.mkdir(parents=True, exist_ok=True)


def make_y4m(src: Path, dst: Path, seconds=12, w=640, h=360, fps=15):
    cap = cv2.VideoCapture(str(src))
    sfps = cap.get(cv2.CAP_PROP_FPS) or 25
    step = max(1, round(sfps / fps))
    with open(dst, "wb") as f:
        f.write(f"YUV4MPEG2 W{w} H{h} F{fps}:1 Ip A1:1 C420jpeg\n".encode())
        n, i = 0, 0
        while n < seconds * fps:
            ok, fr = cap.read()
            if not ok:
                cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
                continue
            i += 1
            if i % step:
                continue
            fr = cv2.resize(fr, (w, h))
            yuv = cv2.cvtColor(fr, cv2.COLOR_BGR2YUV_I420)
            f.write(b"FRAME\n" + yuv.tobytes())
            n += 1


def shot(page, name):
    page.screenshot(path=str(OUT / f"{name}.png"), full_page=True)
    print("screenshot", name)


def main():
    y4m = OUT / "fake_cam.y4m"
    if not y4m.exists():
        make_y4m(ROOT / "samples_raw" / "emp_coworkers.mp4", y4m)
    errors = []
    with sync_playwright() as p:
        browser = p.chromium.launch(channel="chrome", headless=True, args=[
            "--use-fake-ui-for-media-stream", "--use-fake-device-for-media-stream",
            f"--use-file-for-fake-video-capture={y4m}"])
        ctx = browser.new_context(viewport={"width": 1600, "height": 1000}, permissions=["camera"])
        page = ctx.new_page()
        page.on("console", lambda m: m.type == "error" and errors.append(m.text))
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.on("dialog", lambda d: d.accept())   # confirm() dialogs (e.g. delete video)
        page.goto(BASE)
        page.wait_for_selector("text=AI ready", timeout=240000)
        shot(page, "01_employee_idle")

        # ---- employee replay
        page.click("text=History")
        page.wait_for_selector("text=Processed sessions")
        shot(page, "02_history")
        rows = page.locator("tr", has_text="Employee").filter(has_text="Contact centre")
        rows.first.locator("button", has_text="Replay").click()
        time.sleep(16)
        shot(page, "03_employee_replay")
        # employee profile (click the first employee in the Employees list)
        page.locator("li button", has_text="Hira Aslam").first.click()
        page.wait_for_selector("text=Activity log")
        time.sleep(3)
        page.screenshot(path=str(OUT / "03b_employee_profile.png"))
        print("screenshot 03b_employee_profile")
        page.keyboard.press("Escape")
        # roster editor
        page.click("button:has-text('Employees')")
        page.wait_for_selector("text=Add employee")
        time.sleep(1)
        page.screenshot(path=str(OUT / "03c_employees_roster.png"))
        print("screenshot 03c_employees_roster")
        page.click("button:has-text('Cancel')")

        # ---- zone editor
        page.wait_for_selector("button:has-text('Start')", timeout=120000)
        page.click("text=Zones")
        page.wait_for_selector("text=Zone editor")
        time.sleep(1)
        shot(page, "04_zone_editor")
        page.click("button:has-text('Cancel')")

        # ---- settings
        page.click("text=Settings")
        page.wait_for_selector("text=Idle after")
        shot(page, "05_settings")
        page.keyboard.press("Escape")

        # ---- parking replay
        page.click("text=History")
        page.wait_for_selector("text=Processed sessions")
        rows = page.locator("tr", has_text="Parking").filter(has_text="Karachi road")
        rows.first.locator("button", has_text="Replay").click()
        time.sleep(11)
        shot(page, "06_parking_replay")
        page.wait_for_selector("button:has-text('Start')", timeout=120000)
        page.click("text=History")
        rows = page.locator("tr", has_text="Parking").filter(has_text="garage")
        rows.first.locator("button", has_text="Replay").click()
        time.sleep(17)
        shot(page, "07_parking_garage_replay")
        page.wait_for_selector("button:has-text('Start')", timeout=120000)

        # ---- upload a video and analyse it (employee, no zones)
        page.click("button:has-text('Employee Activity')")
        page.set_input_files("input[type=file]", str(ROOT / "samples_raw" / "emp_office_desk3.mp4"))
        page.wait_for_selector("text=Uploaded", timeout=120000)
        page.click("button:has-text('Start')")
        page.wait_for_selector("text=Analysing", timeout=120000)
        time.sleep(10)
        shot(page, "08_upload_processing")
        page.click("button:has-text('Stop')")
        page.wait_for_selector("button:has-text('Start')", timeout=60000)
        page.click("button[aria-label='Delete uploaded video']")
        time.sleep(1)

        # ---- camera wall (4 cameras side by side, then 3 x 3)
        page.click("button:has-text('Camera Wall')")
        page.wait_for_selector("text=Alerts & events", timeout=60000)
        time.sleep(14)
        shot(page, "10_camera_wall")
        page.click("button:has-text('3 × 3')")
        time.sleep(10)
        shot(page, "11_camera_wall_3x3")
        page.click("button:has-text('2 × 2')")
        time.sleep(2)
        page.locator("button[aria-label*='open with full analytics']").first.click()
        page.wait_for_selector("button:has-text('Stop')", timeout=60000)
        time.sleep(6)
        shot(page, "12_wall_open_camera")
        page.click("button:has-text('Stop')")
        page.wait_for_selector("button:has-text('Start')", timeout=60000)

        # ---- live webcam (employee)
        page.click("button:has-text('Employee Activity')")
        page.click("button:has-text('Webcam')")
        page.click("button:has-text('Start')")
        page.wait_for_selector("text=LIVE", timeout=180000)
        time.sleep(14)
        shot(page, "09_webcam_live")
        page.click("button:has-text('Stop')")
        time.sleep(2)
        browser.close()
    print("console errors:", errors if errors else "none")


if __name__ == "__main__":
    main()
