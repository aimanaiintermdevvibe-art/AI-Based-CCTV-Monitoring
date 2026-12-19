/** Browser webcam capture -> JPEG frames sent to the backend over the session WebSocket. */
export class WebcamStreamer {
  constructor() {
    this.video = document.createElement("video");
    this.video.muted = true;
    this.video.playsInline = true;
    this.canvas = document.createElement("canvas");
    this.stream = null;
    this.timer = null;
    this.inflight = 0;
    this.lastSend = 0;
  }

  get active() {
    return !!this.stream;
  }

  async start() {
    if (this.stream) return;
    if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
      throw new Error("This browser does not support webcam access. Please use Chrome or Edge.");
    }
    try {
      this.stream = await navigator.mediaDevices.getUserMedia({
        video: { width: { ideal: 1280 }, height: { ideal: 720 }, frameRate: { ideal: 30 } },
        audio: false,
      });
    } catch (e) {
      if (e && (e.name === "NotAllowedError" || e.name === "SecurityError")) {
        throw new Error("Camera permission was denied. Allow camera access in the browser and try again.");
      }
      if (e && e.name === "NotFoundError") throw new Error("No webcam was found on this computer.");
      if (e && e.name === "NotReadableError") throw new Error("The webcam is being used by another application.");
      throw new Error(`Could not start the webcam: ${e && e.message ? e.message : e}`);
    }
    this.video.srcObject = this.stream;
    await this.video.play();
    // wait until real frames are available
    for (let i = 0; i < 50 && !this.video.videoWidth; i++) await new Promise((r) => setTimeout(r, 60));
  }

  _draw(maxW) {
    const v = this.video;
    if (!v.videoWidth) return null;
    const scale = Math.min(1, maxW / v.videoWidth);
    const w = Math.round(v.videoWidth * scale);
    const h = Math.round(v.videoHeight * scale);
    if (this.canvas.width !== w) this.canvas.width = w;
    if (this.canvas.height !== h) this.canvas.height = h;
    this.canvas.getContext("2d").drawImage(v, 0, 0, w, h);
    return this.canvas;
  }

  snapshot(maxW = 1280) {
    const c = this._draw(maxW);
    return c ? c.toDataURL("image/jpeg", 0.9) : null;
  }

  startSending(send, fps = 10, maxW = 960) {
    this.stopSending();
    this.inflight = 0;
    const interval = Math.max(40, Math.round(1000 / fps));
    this.timer = setInterval(() => {
      const now = performance.now();
      // backpressure: wait for the server to return processed frames
      if (this.inflight >= 2 && now - this.lastSend < 1500) return;
      const c = this._draw(maxW);
      if (!c) return;
      this.lastSend = now;
      this.inflight += 1;
      c.toBlob(
        (blob) => {
          if (!blob || !send(blob)) this.inflight = Math.max(0, this.inflight - 1);
        },
        "image/jpeg",
        0.8
      );
    }, interval);
  }

  frameReturned() {
    this.inflight = Math.max(0, this.inflight - 1);
  }

  stopSending() {
    if (this.timer) clearInterval(this.timer);
    this.timer = null;
  }

  stop() {
    this.stopSending();
    if (this.stream) this.stream.getTracks().forEach((t) => t.stop());
    this.stream = null;
    this.video.srcObject = null;
  }
}
