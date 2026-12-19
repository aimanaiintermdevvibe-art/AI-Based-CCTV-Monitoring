import { thumbUrl } from "../api.js";
import { IconCamera, IconFilm, IconSpinner } from "./Icons.jsx";

const BADGE = {
  live: "bg-[#d03b3b] text-white",
  processing: "bg-navy-600 text-white",
  replay: "bg-[#6250d6] text-white",
  completed: "bg-[#e7f6e7] text-[#0b6b0b]",
  stopped: "bg-[#eef1f5] text-ink-2",
  error: "bg-[#fdeaea] text-[#a52a2a]",
  loading: "bg-[#fff4d6] text-[#8a6100]",
};

export default function VideoPanel({ imgRef, session, progress, fps, source, video, hasFrame, title, demo, demoFrame }) {
  const status = session?.status;
  let badge = null;
  if (status === "loading" || status === "starting") badge = ["loading", "Preparing"];
  else if (status === "running" && session.source_type === "webcam") badge = ["live", "LIVE"];
  else if (status === "running") badge = ["processing", `Analysing ${Math.round((progress || 0) * 100)}%`];
  else if (status === "replay") badge = ["replay", `Replay ${Math.round((progress || 0) * 100)}%`];
  else if (status === "completed") badge = ["completed", "Completed"];
  else if (status === "stopped") badge = ["stopped", "Stopped"];
  else if (status === "error") badge = ["error", "Error"];

  const showFrame = !demo && !!session && hasFrame;
  const showDemo = demo && demoFrame;
  const showProgress = session && session.source_type !== "webcam" && ["running", "replay", "completed", "stopped"].includes(status);
  const preparing = session && (status === "loading" || status === "starting");
  const idle = !showFrame && !showDemo;

  return (
    <section className="card overflow-hidden flex flex-col">
      <header className="flex items-center justify-between gap-3 px-4 py-2.5 border-b border-line-soft">
        <div className="min-w-0 flex items-center gap-2">
          <span className="card-title">Live view</span>
          {title && <span className="text-[12px] text-muted truncate">· {title}</span>}
        </div>
        <div className="flex items-center gap-2 shrink-0">
          {(status === "running" || status === "replay") && fps > 0 && (
            <span className="text-[11.5px] text-muted num">{fps.toFixed(1)} fps</span>
          )}
          {badge && (
            <span className={`inline-flex items-center gap-1.5 px-2.5 py-1 rounded-md text-[11.5px] font-semibold ${BADGE[badge[0]]}`}>
              {badge[0] === "live" && <span className="live-dot inline-block w-1.5 h-1.5 bg-white rounded-full" />}
              {badge[0] === "loading" && <IconSpinner size={12} />}
              {badge[1]}
            </span>
          )}
        </div>
      </header>
      <div className="relative w-full bg-[#0b1324]" style={{ aspectRatio: "16 / 9" }}>
        <img ref={imgRef} alt="Annotated video" className={`absolute inset-0 w-full h-full object-contain ${showFrame ? "" : "hidden"}`} />
        {showDemo && (
          <img src={demoFrame} alt="Analysis preview" className="absolute inset-0 w-full h-full object-contain" />
        )}
        {idle && (
          <div className="absolute inset-0 flex items-center justify-center">
            {source === "file" && video ? (
              <>
                <img src={demo && video.thumb ? video.thumb : thumbUrl(video.id)} alt="" className="absolute inset-0 w-full h-full object-contain opacity-45" />
                <div className="relative text-center px-6 text-white">
                  <IconFilm size={30} className="mx-auto opacity-80" />
                  <div className="mt-2 text-[15px] font-semibold">{video.name}</div>
                  <div className="text-[12.5px] opacity-75 mt-1">{preparing ? "Preparing analysis…" : "Press Start"}</div>
                </div>
              </>
            ) : (
              <div className="text-center px-6 text-white">
                <IconCamera size={30} className="mx-auto opacity-70" />
                <div className="mt-2 text-[15px] font-semibold">{source === "webcam" ? "Live webcam" : "No video selected"}</div>
                <div className="text-[12.5px] opacity-70 mt-1">
                  {source === "webcam" ? (preparing ? "Starting camera…" : "Press Start") : "Upload or choose a video"}
                </div>
              </div>
            )}
          </div>
        )}
      </div>
      {showProgress && (
        <div className="h-1 bg-line-soft">
          <div
            className="h-full transition-[width] duration-300"
            style={{ width: `${Math.round((progress || 0) * 100)}%`, background: status === "replay" ? "#6250d6" : "#1e4f8f" }}
          />
        </div>
      )}
      {status === "error" && (
        <div className="px-4 py-2 text-[12.5px] text-[#a52a2a] bg-[#fdeaea] border-t border-[#f6caca]">{session.error || "Processing failed."}</div>
      )}
    </section>
  );
}
