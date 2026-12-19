import { useCallback, useEffect, useRef, useState } from "react";

const EMPTY = {
  session: null,
  kpis: {},
  events: [],
  series: [],
  desks: [],
  timeline: [],
  slots: [],
  records: [],
  people_stats: [],
  employees: [],
  t: 0,
  clock: "",
  base: null, // seconds-of-day of video time 0 (for clock-time chart axes)
  progress: 0,
  fps: 0,
};

const toSec = (hhmmss) => {
  const p = (hhmmss || "").split(":").map(Number);
  return p.length === 3 && p.every((x) => !Number.isNaN(x)) ? p[0] * 3600 + p[1] * 60 + p[2] : null;
};

/**
 * Connects to a processing session over WebSocket.
 * - binary messages are annotated JPEG frames (written straight to the <img>)
 * - text messages are JSON snapshots / incremental state updates
 * UI state is flushed ~5x per second to keep React work low.
 */
export function useSession(sessionId, imgRef, { onFrame } = {}) {
  const [state, setState] = useState(EMPTY);
  const [connected, setConnected] = useState(false);
  const wsRef = useRef(null);
  const bufRef = useRef({ ...EMPTY });
  const dirtyRef = useRef(false);
  const urlRef = useRef(null);
  const onFrameRef = useRef(onFrame);
  onFrameRef.current = onFrame;

  const send = useCallback((data) => {
    const ws = wsRef.current;
    if (ws && ws.readyState === WebSocket.OPEN) {
      ws.send(data);
      return true;
    }
    return false;
  }, []);

  const bufferedAmount = useCallback(() => (wsRef.current ? wsRef.current.bufferedAmount : 0), []);

  useEffect(() => {
    bufRef.current = { ...EMPTY, events: [], series: [] };
    setState(EMPTY);
    if (!sessionId) return undefined;
    let closed = false;
    let retry = null;

    const connect = () => {
      const proto = window.location.protocol === "https:" ? "wss" : "ws";
      const ws = new WebSocket(`${proto}://${window.location.host}/ws/${sessionId}`);
      ws.binaryType = "blob";
      wsRef.current = ws;
      ws.onopen = () => setConnected(true);
      ws.onclose = () => {
        setConnected(false);
        const s = bufRef.current.session;
        if (!closed && s && ["running", "loading", "starting", "replay"].includes(s.status)) {
          retry = setTimeout(connect, 1500);
        }
      };
      ws.onmessage = (ev) => {
        if (typeof ev.data !== "string") {
          const url = URL.createObjectURL(ev.data);
          const img = imgRef.current;
          if (img) {
            const prev = urlRef.current;
            img.onload = () => prev && URL.revokeObjectURL(prev);
            img.src = url;
            urlRef.current = url;
          } else {
            URL.revokeObjectURL(url);
          }
          if (onFrameRef.current) onFrameRef.current();
          return;
        }
        let msg;
        try {
          msg = JSON.parse(ev.data);
        } catch {
          return;
        }
        const b = bufRef.current;
        if (msg.type === "snapshot") {
          bufRef.current = {
            ...EMPTY,
            session: msg.session,
            kpis: msg.kpis || {},
            events: (msg.events || []).slice(-1500),
            series: msg.series || [],
            desks: msg.desks || [],
            timeline: msg.timeline || [],
            slots: msg.slots || [],
            records: msg.records || [],
            people_stats: msg.people_stats || [],
            employees: msg.employees || [],
            t: msg.t || 0,
            clock: msg.clock || "",
            base: msg.clock ? toSec(msg.clock) - (msg.t || 0) : null,
            progress: msg.session ? msg.session.progress : 0,
            fps: msg.session ? msg.session.fps : 0,
          };
        } else if (msg.type === "status") {
          b.session = msg.session;
          if (msg.session.status === "completed" && msg.session.source_type !== "webcam") b.progress = 1;
        } else if (msg.type === "state") {
          if (msg.events && msg.events.length) {
            b.events = b.events.concat(msg.events);
            if (b.events.length > 1500) b.events = b.events.slice(-1500);
          }
          if (msg.series_points) b.series = b.series.concat(msg.series_points);
          for (const k of ["kpis", "desks", "timeline", "slots", "records", "people_stats", "employees"]) if (msg[k]) b[k] = msg[k];
          b.t = msg.t;
          b.clock = msg.clock;
          if (b.base === null && msg.clock) b.base = toSec(msg.clock) - (msg.t || 0);
          b.progress = msg.progress;
          b.fps = msg.fps;
        } else if (msg.type === "error") {
          b.session = { ...(b.session || {}), status: "error", error: msg.message };
        }
        dirtyRef.current = true;
      };
    };
    connect();

    const timer = setInterval(() => {
      if (dirtyRef.current) {
        dirtyRef.current = false;
        setState({ ...bufRef.current });
      }
    }, 200);

    return () => {
      closed = true;
      clearInterval(timer);
      clearTimeout(retry);
      if (wsRef.current) wsRef.current.close();
      wsRef.current = null;
    };
  }, [sessionId, imgRef]);

  return { ...state, connected, send, bufferedAmount };
}
