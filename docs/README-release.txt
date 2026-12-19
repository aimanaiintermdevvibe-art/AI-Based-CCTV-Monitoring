AI-BASED CCTV MONITORING - PROOF OF CONCEPT
===========================================

Employee activity monitoring and parking area monitoring (with number plate
recognition) using pretrained AI models. Everything runs locally on this
computer - no internet connection and no installation are needed.


1. REQUIREMENTS
---------------
- Windows 10 or 11 (64-bit), 8 GB RAM or more
- Google Chrome or Microsoft Edge
- A webcam (only for the live webcam mode)
- About 1.5 GB of free disk space


2. START THE DEMO
-----------------
1. Right-click the .zip file > Properties > tick "Unblock" (if shown) > OK.
2. Extract the .zip (right-click > Extract All...) to a short path,
   for example the Desktop or C:\AI-CCTV-Monitoring.
3. Open the extracted folder and double-click  Start-Demo.bat
4. A black console window opens and the dashboard opens in the browser
   (http://127.0.0.1:8000). Keep the console window open while presenting.
5. To stop: close the console window.

The very first start checks this computer's speed and selects the best AI
settings (about 1 minute, shown as "Preparing AI models" in the top bar).
Later starts are quick.

If Windows shows "Windows protected your PC": click "More info" > "Run anyway".


3. QUICK DEMO (RECOMMENDED ORDER)
---------------------------------
Pre-processed results are included, so replays run smoothly on any computer.

A. Employee Activity Monitoring
   - Top tab: "Employee Activity".
   - Click "History" > choose an Employee session > "Replay".
     Shows each employee by name, sitting / standing / walking / idle
     labels, workstation presence, activity charts, timeline and alerts.
     Suggested sessions:
       Bank branch - customer service desks   (staff at their desks)
       Contact centre - 6 workstations        (many employees at once)
       Open-plan office - employee arrives    (arrival at a desk)
       Manager's office - steps away/returns  (break and return)
       Office - employee idle at desk         (idle alert)
   - Employee profile: click a name in the "Employees" list (or in
     "Employee time"). Shows working, idle and away time, utilisation,
     breaks, work pattern and activity charts, timeline and activity log.
     Use the arrows (or Left / Right keys) to move between employees.
   - Or choose a sample video in the list and press "Start" to analyse it live.

B. Parking Area Monitoring
   - Top tab: "Parking & ANPR".
   - "History" > a Parking session (e.g. "Karachi road - Pakistani number
     plates") > "Replay". Shows vehicles, number plates read from the video,
     entry / exit records with timestamps and snapshots, and slot occupancy.

C. Live webcam (real-time detection)
   - Choose "Webcam" (toolbar) and press "Start". Allow camera access.
   - Employee tab: sit, stand, walk in front of the camera; stay still for
     15 seconds to see "Idle". Draw a workstation with "Zones" to show
     presence / absence.
   - Parking tab: hold a printed number plate (or a phone showing a plate
     photo) in front of the camera - the plate is detected and read. Draw a
     gate line in "Zones" and move the plate across it to create entry /
     exit records.

D. Your own video
   - "Upload" (MP4, AVI, MOV, MKV), then "Zones" to draw workstations,
     parking slots or the gate line, then "Start".

E. Employee names
   - The names are demo names. Edit them with "Employees" in the toolbar
     (name, role, department, employee code).
   - Each workstation belongs to one employee: in "Zones", choose the
     employee under each workstation (or leave "Auto-assign employee").
     A person who sits at a workstation is shown with that employee's name.


4. FEATURES
-----------
Employee Activity Monitoring
  - Person detection and tracking (persistent IDs)
  - Employee names linked to workstations, with a profile per employee
  - Sitting, standing, walking and idle detection (body-pose based)
  - Workstation presence / absence with away durations and breaks
  - Restricted-area alerts, activity statistics, workstation timeline
Parking Area Monitoring
  - Vehicle detection and tracking (car, motorcycle, bus, truck)
  - Automatic number plate recognition, Pakistan plate format rules
  - Entry / exit records with timestamps, snapshots and parked duration
  - Parking slot occupancy
Common
  - Recorded video upload and live webcam
  - Zone editor, settings, session history with replay
  - CSV export of events, employee reports, vehicle records and
    workstation summaries


5. TIPS FOR BEST RESULTS
------------------------
- Camera angle: elevated, angled view (like a CCTV camera). Top-down drone
  views of parking lots are not supported by the pretrained vehicle model.
- Number plates must be at least about 50 pixels wide in the video to be
  read reliably; plates are read over several frames and combined.
- Idle = no significant movement for the "Idle after" time (Settings).
- On slower computers lower "Analysis rate" in Settings, or use Replay.


6. TROUBLESHOOTING
------------------
- Browser did not open: open http://127.0.0.1:8000 manually (the console
  window shows the exact address if another port was used).
- "Camera permission was denied": click the camera icon in the browser
  address bar and allow the camera, then press Start again.
- Webcam in use: close Teams / Zoom / Camera app and try again.
- Antivirus blocks python.exe: allow it (it is the bundled Python runtime).
- Logs: data\logs\app.log


7. CREDITS
----------
AI models: Ultralytics YOLO26 (pose / detection, AGPL-3.0), ByteTrack
(Roboflow trackers), fast-plate-ocr and open-image-models (plate OCR and
plate detection), ONNX Runtime / OpenVINO.
Sample videos: see data\videos\CREDITS.txt (Intel IoT DevKit sample videos,
CC BY 4.0; Pexels License and Pixabay Content License videos).
Employee names in the demo are fictitious.
