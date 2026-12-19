import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { api, thumbUrl, uploadVideo } from "./api.js";
import { useSession } from "./useSession.js";
import { WebcamStreamer } from "./webcam.js";
import VideoPanel from "./components/VideoPanel.jsx";
import EmployeeDashboard from "./components/EmployeeDashboard.jsx";
import ParkingDashboard from "./components/ParkingDashboard.jsx";
import ZoneEditor from "./components/ZoneEditor.jsx";
import SettingsModal from "./components/SettingsModal.jsx";
import HistoryModal from "./components/HistoryModal.jsx";
import EmployeesModal from "./components/EmployeesModal.jsx";
import CameraWall from "./components/CameraWall.jsx";
import { Toasts } from "./components/ui.jsx";
import { DEMO_VIDEOS, DEMO_HEALTH, DEMO_VIEW, DEMO_OVERVIEW } from "./demoData.js";
import {
  IconCamera,
  IconCar,
  IconFilm,
  IconGrid,
  IconHistory,
  IconPlay,
  IconReplay,
  IconSettings,
  IconShield,
  IconSpinner,
  IconStop,
  IconTrash,
  IconUpload,
  IconUsers,
  IconZones,
} from "./components/Icons.jsx";

const ACTIVE = ["starting", "loading", "running", "replay"];

function load(key, fallback) {
  try {
    const v = localStorage.getItem(key);
    return v ? JSON.parse(v) : fallback;
  } catch {
    return fallback;
  }
}
function store(key, value) {
  try {
    localStorage.setItem(key, JSON.stringify(value));
  } catch {
    /* private mode etc. */
  }
}

function useClock() {
  const [now, setNow] = useState(() => new Date());
  useEffect(() => {
    const id = setInterval(() => setNow(new Date()), 1000);
    return () => clearInterval(id);
  }, []);
  return now;
}

export default function App() {
  const [module, setModule] = useState(() => load("cctv.module", "employee"));
  const [source, setSource] = useState(() => load("cctv.source", "file"));
  const [videos, setVideos] = useState([]);
  const [selected, setSelected] = useState(() => load("cctv.selected", {}));
  const [defaults, setDefaults] = useState(null);
  const [settings, setSettings] = useState(() => load("cctv.settings", {}));
  const [sessionId, setSessionId] = useState(null);
  const [health, setHealth] = useState(null);
  const [toasts, setToasts] = useState([]);
  const [modal, setModal] = useState(null); // zones | settings | history
  const [zoneImage, setZoneImage] = useState(null);
  const [upload, setUpload] = useState(null); // progress 0..1
  const [busy, setBusy] = useState(false);
  const [hasFrame, setHasFrame] = useState(false);
  const imgRef = useRef(null);
  const fileRef = useRef(null);
  const camRef = useRef(null);
  if (!camRef.current) camRef.current = new WebcamStreamer();
  const now = useClock();

  const notify = useCallback((text, kind = "info") => {
    const id = Math.random().toString(36).slice(2);
    setToasts((t) => [...t.slice(-3), { id, text, kind }]);
    setTimeout(
      () => setToasts((t) => t.filter((x) => x.id !== id)),
      kind === "error" ? 9000 : 5000,
    );
  }, []);

  const onFrame = useCallback(() => {
    camRef.current.frameReturned();
    setHasFrame(true);
  }, []);
  const live = useSession(sessionId, imgRef, { onFrame });
  const session = live.session;
  const isActive = session && ACTIVE.includes(session.status);

  useEffect(() => store("cctv.module", module), [module]);
  useEffect(() => store("cctv.source", source), [source]);
  useEffect(() => store("cctv.selected", selected), [selected]);
  useEffect(() => store("cctv.settings", settings), [settings]);

  const [demo, setDemo] = useState(false);
  const [demoSession, setDemoSession] = useState(null);
  const demoTimerRef = useRef(null);

  const onOverviewSelect = useCallback((tileId) => {
    const tile = DEMO_OVERVIEW.find((t) => t.id === tileId);
    if (!tile) return;
    setSelected((s) => ({ ...s, employee: tile.videoId }));
  }, []);

  // ---------------------------------------------------------------- loading
  const refreshVideos = useCallback(async () => {
    try {
      setVideos(await api.videos());
    } catch {
      if (!demo) {
        setDemo(true);
        setVideos(DEMO_VIDEOS);
        setHealth(DEMO_HEALTH);
        setDefaults(DEMO_VIEW.kpis);
      }
    }
  }, [notify, demo]);

  useEffect(() => {
    refreshVideos();
    api
      .settings()
      .then(setDefaults)
      .catch(() => {});
  }, [refreshVideos]);

  useEffect(() => {
    if (demo) return;
    let stop = false;
    let timer;
    const poll = async () => {
      try {
        const h = await api.health();
        if (stop) return;
        setHealth(h);
        if (h.active_session && !sessionId) setSessionId(h.active_session.id);
        timer = setTimeout(poll, h.models.state === "ready" ? 15000 : 2000);
      } catch {
        if (!stop) {
          setDemo(true);
          setVideos(DEMO_VIDEOS);
          setHealth(DEMO_HEALTH);
          setDefaults(DEMO_VIEW.kpis);
        }
      }
    };
    poll();
    return () => {
      stop = true;
      clearTimeout(timer);
    };
  }, []); // eslint-disable-line react-hooks/exhaustive-deps

  const video = useMemo(() => {
    const v = videos.find((x) => x.id === selected[module]);
    if (v) return v;
    return (
      videos.find((x) => x.sample && x.module === module) || videos[0] || null
    );
  }, [videos, selected, module]);

  const startDemoSim = useCallback(() => {
    if (demoTimerRef.current) clearInterval(demoTimerRef.current);
    const steps = 60;
    let step = 0;
    setDemoSession({ id: "demo", status: "running", source_type: "file", module, progress: 0, fps: video?.fps || 25 });
    demoTimerRef.current = setInterval(() => {
      step++;
      if (step >= steps) {
        clearInterval(demoTimerRef.current);
        demoTimerRef.current = null;
        setDemoSession((s) => ({ ...s, status: "completed", progress: 1 }));
      } else {
        setDemoSession((s) => ({ ...s, progress: step / steps }));
      }
    }, 50);
  }, [module, video]);

  const stopDemoSim = useCallback(() => {
    if (demoTimerRef.current) { clearInterval(demoTimerRef.current); demoTimerRef.current = null; }
    setDemoSession((s) => s ? { ...s, status: "stopped" } : null);
  }, []);

  // keep the webcam streaming while a webcam session is running
  useEffect(() => {
    const cam = camRef.current;
    if (
      session &&
      session.source_type === "webcam" &&
      live.connected &&
      session.status === "running"
    ) {
      cam.startSending(
        (blob) => live.send(blob),
        settings.analysis_fps || defaults?.analysis_fps || 10,
      );
      return () => cam.stopSending();
    }
    return undefined;
  }, [session?.status, session?.source_type, live.connected]); // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => {
    if (
      session &&
      !ACTIVE.includes(session.status) &&
      session.source_type === "webcam"
    )
      camRef.current.stop();
    if (session?.status === "error")
      notify(session.error || "Processing failed.", "error");
    if (session?.status === "completed" && session.source_type === "file")
      notify("Analysis complete.", "success");
  }, [session?.status]); // eslint-disable-line react-hooks/exhaustive-deps

  // ---------------------------------------------------------------- actions
  const start = async () => {
    if (demo) { startDemoSim(); return; }
    setBusy(true);
    setHasFrame(false);
    try {
      if (source === "webcam") await camRef.current.start();
      if (source === "file" && !video)
        throw new Error("Please upload or choose a video first.");
      const info = await api.startSession({
        module,
        source,
        video_id: source === "file" ? video.id : null,
        settings: { ...settings },
      });
      setSessionId(info.id);
    } catch (e) {
      notify(e.message, "error");
      if (source === "webcam") camRef.current.stop();
    } finally {
      setBusy(false);
    }
  };

  const stop = async () => {
    if (demo) { stopDemoSim(); return; }
    if (!session) return;
    try {
      await api.stopSession(session.id);
    } catch (e) {
      notify(e.message, "error");
    }
    if (session.source_type === "webcam") camRef.current.stop();
  };

  const replay = async (id) => {
    setBusy(true);
    try {
      const info = await api.replay(id);
      setHasFrame(false);
      if (info.module !== module) setModule(info.module);
      if (info.video_id) {
        setSelected((s) => ({ ...s, [info.module]: info.video_id }));
        setSource("file");
      }
      setSessionId(info.id);
    } catch (e) {
      notify(e.message, "error");
    } finally {
      setBusy(false);
    }
  };

  const onUpload = async (e) => {
    const f = e.target.files && e.target.files[0];
    e.target.value = "";
    if (!f) return;
    setUpload(0);
    try {
      const meta = await uploadVideo(f, setUpload);
      await refreshVideos();
      setSelected((s) => ({ ...s, [module]: meta.id }));
      setSource("file");
      setSessionId(null);
      setHasFrame(false);
      notify(`Uploaded "${meta.name}"`, "success");
    } catch (err) {
      notify(err.message, "error");
    } finally {
      setUpload(null);
    }
  };

  const deleteVideo = async () => {
    if (!video || video.sample) return;
    if (!window.confirm(`Delete the uploaded video "${video.name}"?`)) return;
    try {
      await api.deleteVideo(video.id);
      setSelected((s) => ({ ...s, [module]: null }));
      refreshVideos();
    } catch (e) {
      notify(e.message, "error");
    }
  };

  const openZones = async () => {
    if (source === "file") {
      if (!video) return notify("Choose a video first.", "error");
      setZoneImage(demo ? video.thumb : `${thumbUrl(video.id)}?t=${Date.now()}`);
      setModal("zones");
      return;
    }
    try {
      const cam = camRef.current;
      const wasActive = cam.active;
      await cam.start();
      await new Promise((r) => setTimeout(r, 400));
      setZoneImage(cam.snapshot());
      if (
        !wasActive &&
        !(session && session.source_type === "webcam" && isActive)
      )
        cam.stop();
      setModal("zones");
    } catch (e) {
      notify(e.message, "error");
    }
  };

  const switchModule = async (m) => {
    if (m === module) return;
    if (demo && demoSession && ACTIVE.includes(demoSession.status)) {
      stopDemoSim();
    } else if (isActive) {
      if (session.source_type !== "replay")
        return notify("Stop the current analysis first.", "error");
      try {
        await api.stopSession(session.id);
      } catch {
        /* already finished */
      }
    }
    setModule(m);
    setSessionId(null);
    setDemoSession(null);
    setHasFrame(false);
  };

  // ---------------------------------------------------------------- render
  const exportId = session ? session.replay_of || session.id : null;
  const effectiveSession = demo ? demoSession : session;
  const effectiveIsActive = effectiveSession && ACTIVE.includes(effectiveSession.status);
  const sessionModule = effectiveSession?.module || module;
  const view = sessionId && session ? live : null;
  const modelsReady = health?.models?.state === "ready";
  const modelErrors = health?.models
    ? Object.values(health.models.errors || {})
    : [];

  const videoPanel = (
    <VideoPanel
      imgRef={imgRef}
      session={demo ? demoSession : (view ? session : null)}
      progress={demo ? (demoSession?.progress || 0) : (view ? view.progress : 0)}
      fps={demo ? (demoSession?.fps || 0) : (view ? view.fps : 0)}
      source={source}
      video={video}
      hasFrame={hasFrame}
      title={source === "webcam" ? "Webcam" : video?.name}
      demo={demo}
      demoFrame={demo && video ? video.annotated : null}
    />
  );

  return (
    <div className="min-h-full flex flex-col">
      {/* ------------------------------------------------ header */}
      <header className="shrink-0 bg-navy-900 text-white">
        <div className="max-w-[1680px] mx-auto h-[60px] px-5 flex items-center gap-6">
          <div className="flex items-center gap-3">
            <div className="w-9 h-9 rounded-lg bg-white/10 ring-1 ring-white/15 flex items-center justify-center">
              <IconShield size={18} className="text-[#e5c76b]" />
            </div>
            <div className="leading-tight">
              <div className="font-semibold text-[15px] tracking-wide">
                AI CCTV Monitoring
              </div>
              <div className="text-[11.5px] text-white/60">
                Security &amp; operations analytics
              </div>
            </div>
          </div>
          <nav className="flex gap-1 rounded-lg bg-white/[0.07] p-1 ring-1 ring-white/10">
            {[
              ["employee", "Employee Activity", IconUsers],
              ["parking", "Parking & ANPR", IconCar],
              ["wall", "Camera Wall", IconGrid],
            ].map(([k, label, Icon]) => (
              <button
                key={k}
                onClick={() => switchModule(k)}
                aria-pressed={module === k}
                className={`flex items-center gap-2 px-3.5 h-8 rounded-md text-[13px] font-medium transition-colors ${
                  module === k
                    ? "bg-white text-navy-900 shadow-sm"
                    : "text-white/75 hover:text-white hover:bg-white/10"
                }`}
              >
                <Icon size={15} /> {label}
              </button>
            ))}
          </nav>
          <div className="ml-auto flex items-center gap-4 text-[12.5px]">
            {!health ? (
              <span className="flex items-center gap-2 text-[#ffb4b4]">
                <span className="w-2 h-2 rounded-full bg-[#ff7a7a]" /> Server
                offline
              </span>
            ) : modelErrors.length ? (
              <span
                className="flex items-center gap-2 text-[#ffb4b4]"
                title={modelErrors.join("\n")}
              >
                <span className="w-2 h-2 rounded-full bg-[#ff7a7a]" /> Model
                error
              </span>
            ) : !modelsReady ? (
              <span className="flex items-center gap-2 text-[#f5dc8b]">
                <IconSpinner size={13} /> Preparing AI
              </span>
            ) : (
              <span className="flex items-center gap-2 text-white/85">
                <span className="w-2 h-2 rounded-full bg-[#3ccf6e]" /> AI ready
                · On-premise
              </span>
            )}
            <span className="h-5 w-px bg-white/15" />
            <span className="num text-white/85">
              {now.toLocaleDateString([], { day: "2-digit", month: "short" })} ·{" "}
              {now.toLocaleTimeString([], {
                hour: "2-digit",
                minute: "2-digit",
                second: "2-digit",
              })}
            </span>
          </div>
        </div>
        <div className="h-[3px] bg-gold-500/90" />
      </header>

      {/* ------------------------------------------------ toolbar */}
      {module !== "wall" && (
        <div className="shrink-0 bg-white border-b border-line">
          <div className="max-w-[1680px] mx-auto px-5 py-2.5 flex flex-wrap items-center gap-2">
            <div className="seg">
              {[
                ["file", "Video", IconFilm],
                ["webcam", "Webcam", IconCamera],
              ].map(([k, label, Icon]) => (
                <button
                  key={k}
                  aria-pressed={source === k}
                  disabled={isActive}
                  onClick={() => {
                    setSource(k);
                    setSessionId(null);
                    setHasFrame(false);
                  }}
                >
                  <Icon size={14} /> {label}
                </button>
              ))}
            </div>
            {source === "file" && (
              <>
                <select
                  className="input min-w-[260px] max-w-[360px]"
                  value={video ? video.id : ""}
                  disabled={isActive}
                  onChange={(e) => {
                    setSelected((s) => ({ ...s, [module]: e.target.value }));
                    setSessionId(null);
                    setHasFrame(false);
                  }}
                >
                  {!videos.length && <option value="">No videos yet</option>}
                  {videos.some((v) => v.sample) && (
                    <optgroup label="Sample videos">
                      {videos
                        .filter((v) => v.sample)
                        .map((v) => (
                          <option key={v.id} value={v.id}>
                            {v.name}
                          </option>
                        ))}
                    </optgroup>
                  )}
                  {videos.some((v) => !v.sample) && (
                    <optgroup label="Uploaded videos">
                      {videos
                        .filter((v) => !v.sample)
                        .map((v) => (
                          <option key={v.id} value={v.id}>
                            {v.name}
                          </option>
                        ))}
                    </optgroup>
                  )}
                </select>
                {video && !video.sample && (
                  <button
                    className="btn"
                    onClick={deleteVideo}
                    disabled={isActive}
                    title="Delete uploaded video"
                    aria-label="Delete uploaded video"
                  >
                    <IconTrash size={14} />
                  </button>
                )}
                <input
                  ref={fileRef}
                  type="file"
                  accept="video/*,.mp4,.avi,.mov,.mkv"
                  className="hidden"
                  onChange={onUpload}
                />
                <button
                  className="btn"
                  onClick={() => fileRef.current.click()}
                  disabled={isActive || upload !== null}
                >
                  {upload !== null ? (
                    <>
                      <IconSpinner size={14} /> {Math.round(upload * 100)}%
                    </>
                  ) : (
                    <>
                      <IconUpload size={15} /> Upload
                    </>
                  )}
                </button>
              </>
            )}
            <span className="w-px h-6 bg-line mx-1" />
            <button
              className="btn btn-ghost"
              onClick={openZones}
              disabled={isActive}
            >
              <IconZones size={15} /> Zones
            </button>
            {module === "employee" && (
              <button
                className="btn btn-ghost"
                onClick={() => setModal("employees")}
              >
                <IconUsers size={15} /> Employees
              </button>
            )}
            <button
              className="btn btn-ghost"
              onClick={() => setModal("settings")}
              disabled={!defaults}
            >
              <IconSettings size={15} /> Settings
            </button>
            <button
              className="btn btn-ghost"
              onClick={() => setModal("history")}
            >
              <IconHistory size={15} /> History
            </button>
            <div className="ml-auto flex items-center gap-2">
              {effectiveSession && !effectiveIsActive && effectiveSession.status !== "error" && (
                <button
                  className="btn"
                  disabled={busy}
                  onClick={() => demo ? startDemoSim() : replay(session.replay_of || session.id)}
                >
                  <IconReplay size={15} /> Replay
                </button>
              )}
              {effectiveIsActive ? (
                <button
                  className="btn btn-danger min-w-[104px] justify-center"
                  onClick={stop}
                >
                  <IconStop size={13} /> Stop
                </button>
              ) : (
                <button
                  className="btn btn-primary min-w-[104px] justify-center"
                  onClick={start}
                  disabled={busy || (source === "file" && !video)}
                >
                  {busy ? <IconSpinner size={14} /> : <IconPlay size={13} />}{" "}
                  Start
                </button>
              )}
            </div>
          </div>
        </div>
      )}

      {/* ------------------------------------------------ dashboard */}
      <main className="flex-1 w-full max-w-[1680px] mx-auto p-5">
        {module === "wall" ? (
          <CameraWall onOpen={replay} notify={notify} />
        ) : sessionModule === "employee" ? (
          <EmployeeDashboard
            view={demo ? DEMO_VIEW : view}
            videoPanel={videoPanel}
            exportId={exportId}
            demo={demo}
            onOverviewSelect={onOverviewSelect}
          />
        ) : (
          <ParkingDashboard
            view={view}
            videoPanel={videoPanel}
            exportId={exportId}
          />
        )}
      </main>

      {modal === "zones" && (
        <ZoneEditor
          module={module}
          zonesKey={source === "file" ? video.id : "webcam"}
          imageUrl={zoneImage}
          onClose={() => setModal(null)}
          notify={notify}
        />
      )}
      {modal === "settings" && defaults && (
        <SettingsModal
          module={module}
          settings={settings}
          defaults={defaults}
          onSave={setSettings}
          onClose={() => setModal(null)}
        />
      )}
      {modal === "employees" && (
        <EmployeesModal onClose={() => setModal(null)} notify={notify} />
      )}
      {modal === "history" && (
        <HistoryModal
          onClose={() => setModal(null)}
          onReplay={replay}
          notify={notify}
          activeId={isActive ? session.id : null}
        />
      )}
      <Toasts
        toasts={toasts}
        onDismiss={(id) => setToasts((t) => t.filter((x) => x.id !== id))}
      />
    </div>
  );
}
