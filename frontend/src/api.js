async function request(method, url, body) {
  const opts = { method, headers: {} };
  if (body instanceof FormData) {
    opts.body = body;
  } else if (body !== undefined) {
    opts.headers["Content-Type"] = "application/json";
    opts.body = JSON.stringify(body);
  }
  const res = await fetch(url, opts);
  let data = null;
  const text = await res.text();
  try {
    data = text ? JSON.parse(text) : null;
  } catch {
    data = text;
  }
  if (!res.ok) {
    const msg = (data && data.detail) || (typeof data === "string" && data) || res.statusText;
    throw new Error(typeof msg === "string" ? msg : JSON.stringify(msg));
  }
  return data;
}

export const api = {
  health: () => request("GET", "/api/health"),
  settings: () => request("GET", "/api/settings"),
  videos: () => request("GET", "/api/videos"),
  deleteVideo: (id) => request("DELETE", `/api/videos/${id}`),
  employees: () => request("GET", "/api/employees"),
  saveEmployees: (list) => request("PUT", "/api/employees", list),
  zones: (key) => request("GET", `/api/zones/${encodeURIComponent(key)}`),
  saveZones: (key, zones) => request("PUT", `/api/zones/${encodeURIComponent(key)}`, zones),
  sessions: () => request("GET", "/api/sessions"),
  startSession: (body) => request("POST", "/api/sessions", body),
  stopSession: (id) => request("POST", `/api/sessions/${id}/stop`),
  replay: (id) => request("POST", `/api/sessions/${id}/replay`),
  wall: (id) => request("GET", `/api/sessions/${id}/wall`),
  deleteSession: (id) => request("DELETE", `/api/sessions/${id}`),
};

// Upload with progress (fetch has no upload progress events)
export function uploadVideo(file, onProgress) {
  return new Promise((resolve, reject) => {
    const xhr = new XMLHttpRequest();
    const fd = new FormData();
    fd.append("file", file);
    xhr.open("POST", "/api/videos");
    xhr.upload.onprogress = (e) => {
      if (e.lengthComputable && onProgress) onProgress(e.loaded / e.total);
    };
    xhr.onload = () => {
      let data = null;
      try {
        data = JSON.parse(xhr.responseText);
      } catch {
        /* ignore */
      }
      if (xhr.status >= 200 && xhr.status < 300) resolve(data);
      else reject(new Error((data && data.detail) || `Upload failed (${xhr.status})`));
    };
    xhr.onerror = () => reject(new Error("Upload failed - is the server running?"));
    xhr.send(fd);
  });
}

export const exportUrl = (sid, kind) => `/api/sessions/${sid}/export/${kind}`;
export const thumbUrl = (vid) => `/api/videos/${vid}/thumb`;

export const sessionVideoUrl = (id) => `/api/sessions/${id}/video`;
