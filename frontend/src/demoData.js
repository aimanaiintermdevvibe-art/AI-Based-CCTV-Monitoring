export const DEMO_VIDEOS = [
  { id: "s_901da9171c", name: "Bank branch · customer service desks", sample: true, module: "employee", fps: 25, frames: 855, width: 1280, height: 720, duration: 34.2, thumb: "/demo_thumb_bank.jpg", annotated: "/demo_service.jpg" },
  { id: "s_b67122794e", name: "Contact centre · 6 workstations", sample: true, module: "employee", fps: 25, frames: 497, width: 1280, height: 720, duration: 19.9, thumb: "/demo_thumb_contact.jpg", annotated: "/demo_manager.jpg" },
  { id: "s_9479bc8bf2", name: "Manager's office · steps away and returns", sample: true, module: "employee", fps: 25, frames: 871, width: 1280, height: 720, duration: 34.8, thumb: "/demo_thumb_manager.jpg", annotated: "/demo_idle.jpg" },
  { id: "s_899a400359", name: "Office · employee idle at desk", sample: true, module: "employee", fps: 25, frames: 1619, width: 1366, height: 720, duration: 64.8, thumb: "/demo_thumb_idle.jpg", annotated: "/demo_idle.jpg" },
  { id: "s_e8ae9fb35d", name: "Service counter · staff and customers", sample: true, module: "employee", fps: 25, frames: 884, width: 2048, height: 1080, duration: 35.4, thumb: "/demo_thumb_service.jpg", annotated: "/demo_service.jpg" },
  { id: "s_6b162e7412", name: "Work floor · restricted area alerts", sample: true, module: "employee", fps: 59.94, frames: 4548, width: 1920, height: 1080, duration: 75.9, thumb: "/demo_thumb_workfloor.jpg", annotated: "/demo_workfloor.jpg" },
  { id: "s_1473586a27", name: "Open-plan office · employee arrives", sample: true, module: "employee", fps: 25, frames: 685, width: 1366, height: 720, duration: 27.4, thumb: "/demo_thumb_contact.jpg", annotated: "/demo_manager.jpg" },
  { id: "s_12f1b7ce77", name: "Karachi road · Pakistani number plates", sample: true, module: "parking", fps: 29.97, frames: 383, width: 1920, height: 1080, duration: 12.8, thumb: "/demo_thumb_workfloor.jpg", annotated: "/demo_workfloor.jpg" },
  { id: "s_e7aadcb4c8", name: "Parking garage exit · ANPR and bay occupancy", sample: true, module: "parking", fps: 59.94, frames: 1098, width: 1920, height: 1080, duration: 18.3, thumb: "/demo_thumb_bank.jpg", annotated: "/demo_service.jpg" },
];

export const DEMO_HEALTH = {
  ok: true,
  version: "8.1.0",
  models: { state: "ready", errors: {} },
  active_session: null,
};

export const DEMO_EMPLOYEES = [
  { id: "e1", name: "Ahmed Raza", role: "Software Engineer", initials: "AR", desk: "Desk 1", status: "working", utilisation: 59.8, working: 38.6, idle: 26.0, away: 0.0 },
  { id: "e2", name: "Ayesha Khan", role: "Team Lead", initials: "AK", desk: "Counter 1", status: "working", utilisation: 100.0, working: 44.0, idle: 0.0, away: 0.0 },
  { id: "e3", name: "Bilal Ahmed", role: "QA Analyst", initials: "BA", desk: "Desk 3", status: "working", utilisation: 87.4, working: 52.1, idle: 5.2, away: 8.3 },
  { id: "e4", name: "Fatima Malik", role: "Project Manager", initials: "FM", desk: "Manager desk", status: "working", utilisation: 81.2, working: 22.3, idle: 0.0, away: 6.2 },
];

export const DEMO_VIEW = {
  base: 32400,
  t: 35.0,
  kpis: {
    people: 3,
    peak_people: 4,
    desks_total: 3,
    desks_present: 3,
    counts: { sitting: 2, standing: 1, walking: 0, idle: 0 },
    activity_seconds: { sitting: 44.0, standing: 64.7, walking: 3.3, idle: 0.0 },
    active_pct: 92.4,
    breaks: 1,
  },
  series: Array.from({ length: 120 }, (_, i) => ({
    t: i * 0.3,
    people: Math.min(4, Math.max(1, Math.round(2.5 + Math.sin(i * 0.08) * 1.5))),
    sitting: Math.max(0, Math.round(1.5 + Math.sin(i * 0.06) * 1.2)),
    standing: Math.max(0, Math.round(1 + Math.cos(i * 0.09) * 0.8)),
    walking: i % 15 < 3 ? 1 : 0,
    idle: i > 80 && i < 100 ? 1 : 0,
  })),
  employees: DEMO_EMPLOYEES,
  people_stats: [
    { id: 1, live: true, desk: "Desk 1", sitting: 38.6, standing: 0.1, walking: 0.0, idle: 26.0 },
    { id: 2, live: true, desk: null, sitting: 0.0, standing: 18.4, walking: 8.2, idle: 0.0 },
    { id: 3, live: true, desk: "Counter 1", sitting: 22.0, standing: 12.0, walking: 1.4, idle: 0.0 },
    { id: 5, live: false, desk: null, sitting: 5.2, standing: 14.1, walking: 3.3, idle: 0.0 },
  ],
  events: [
    { t: 2.1, type: "desk_present", subject: "Ayesha Khan", zone: "Counter 1", level: "info", message: "Ayesha Khan at Counter 1" },
    { t: 5.3, type: "desk_present", subject: "Ahmed Raza", zone: "Desk 1", level: "info", message: "Ahmed Raza at Desk 1" },
    { t: 10.2, type: "activity", subject: "Person 3", zone: null, level: "info", message: "Person 3: Standing → Walking" },
    { t: 15.6, type: "activity", subject: "Person 5", zone: "Counter 1", level: "info", message: "Person 5: Walking → Sitting" },
    { t: 22.0, type: "desk_present", subject: "Fatima Malik", zone: "Manager desk", level: "info", message: "Fatima Malik at Manager desk" },
    { t: 28.6, type: "activity", subject: "Person 5", zone: "Counter 1", level: "info", message: "Person 5: Sitting → Standing" },
    { t: 32.5, type: "activity", subject: "Ahmed Raza", zone: "Desk 1", level: "warning", message: "Ahmed Raza is idle at Desk 1" },
    { t: 38.0, type: "desk_left", subject: "Fatima Malik", zone: "Manager desk", level: "warning", message: "Fatima Malik left Manager desk" },
    { t: 44.2, type: "desk_return", subject: "Fatima Malik", zone: "Manager desk", level: "info", message: "Fatima Malik returned to Manager desk" },
    { t: 55.0, type: "restricted", subject: "Person 6", zone: "Restricted area", level: "alert", message: "Person 6 entered restricted area" },
  ],
  timeline: [
    { id: "d1", name: "Desk 1", employee_id: "e1", employee: "Ahmed Raza", segments: [[2.1, 38.7, "present"], [38.7, 64.7, "idle"]] },
    { id: "c1", name: "Counter 1", employee_id: "e2", employee: "Ayesha Khan", segments: [[2.1, 35.3, "present"]] },
    { id: "m1", name: "Manager desk", employee_id: "e4", employee: "Fatima Malik", segments: [[2.1, 11.2, "present"], [11.2, 15.4, "away"], [15.4, 34.8, "present"]] },
  ],
};

export const DEMO_OVERVIEW = [
  { id: "demo_1", videoId: "s_901da9171c", name: "Bank branch · customer service desks", frame: "/demo_thumb_bank.jpg", annotated: "/demo_service.jpg", people: 3, badge: "team recording" },
  { id: "demo_2", videoId: "s_b67122794e", name: "Contact centre · 6 workstations", frame: "/demo_thumb_contact.jpg", annotated: "/demo_manager.jpg", people: 2, badge: "team recording" },
  { id: "demo_3", videoId: "s_9479bc8bf2", name: "Manager's office", frame: "/demo_thumb_manager.jpg", annotated: "/demo_idle.jpg", people: 1, badge: "team recording" },
  { id: "demo_4", videoId: "s_6b162e7412", name: "Work floor · restricted area", frame: "/demo_thumb_workfloor.jpg", annotated: "/demo_workfloor.jpg", people: 2, badge: "public video" },
];
