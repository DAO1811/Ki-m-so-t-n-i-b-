/* Face scan screens of DHD KSNB (owner request 30/11/2026).
   - enroll: first time, like Apple's Face ID set-up (look straight, then move
     the head slowly in a circle until the ring is full).
   - verify: after the password, on a new device, or to continue after the
     app was left: look straight, the screen flashes random colours, turn the
     head the way the server asks, look straight again.
   - login: the same on a device registered for that account (no password).
   The camera picture stays on this device; only face numbers, landmarks and
   the face colour response are sent, signed with this device's own key. */
import { loadEngine, pose } from "./engine.js";

const TEXT = {
  camera: "Đang mở camera…",
  loading: "Đang tải bộ nhận diện khuôn mặt",
  noFace: "Đưa khuôn mặt vào giữa vòng tròn",
  closer: "Đưa máy lại gần hơn một chút",
  farther: "Đưa máy ra xa hơn một chút",
  center: "Đưa khuôn mặt vào giữa vòng tròn",
  dark: "Chỗ hơi tối, hãy ra nơi sáng hơn",
  bright: "Ánh sáng quá chói, hãy quay lưng lại nguồn sáng",
  front: "Nhìn thẳng vào camera",
  hold: "Giữ yên, màn hình sẽ nháy màu",
  left: "Quay nhẹ đầu sang trái",
  right: "Quay nhẹ đầu sang phải",
  again: "Nhìn thẳng lại",
  circle: "Xoay đầu chậm rãi thành vòng tròn",
  sending: "Đang xác minh…",
  done: "Thành công",
};
const STEP_GAP = 160;

/* ---- Device key: a private key that never leaves this browser -------- */
const DB_NAME = "dhd-face";
const STORE = "devices";

function database() {
  return new Promise((resolve, reject) => {
    const request = indexedDB.open(DB_NAME, 1);
    request.onupgradeneeded = () => request.result.createObjectStore(STORE);
    request.onsuccess = () => resolve(request.result);
    request.onerror = () => reject(request.error);
  });
}

async function storeCall(mode, action) {
  const db = await database();
  return new Promise((resolve, reject) => {
    const tx = db.transaction(STORE, mode);
    const request = action(tx.objectStore(STORE));
    tx.oncomplete = () => resolve(request?.result);
    tx.onerror = () => reject(tx.error);
  });
}

export async function deviceFor(username) {
  try {
    return (await storeCall("readonly", (s) => s.get(String(username).toLowerCase()))) || null;
  } catch {
    return null;
  }
}

export async function forgetDevice(username) {
  try {
    await storeCall("readwrite", (s) => s.delete(String(username).toLowerCase()));
  } catch {
    /* storage unavailable */
  }
}

async function ensureDevice(username) {
  const existing = await deviceFor(username);
  if (existing) return existing;
  const pair = await crypto.subtle.generateKey({ name: "ECDSA", namedCurve: "P-256" }, false, ["sign", "verify"]);
  const jwk = await crypto.subtle.exportKey("jwk", pair.publicKey);
  const record = {
    id: crypto.randomUUID(),
    key: pair.privateKey,
    jwk: { kty: "EC", crv: "P-256", x: jwk.x, y: jwk.y },
    username: String(username).toLowerCase(),
  };
  try {
    await storeCall("readwrite", (s) => s.put(record, record.username));
  } catch {
    /* private mode: still works for this sign-in, the device is not kept */
  }
  return record;
}

function base64url(buffer) {
  let binary = "";
  new Uint8Array(buffer).forEach((byte) => { binary += String.fromCharCode(byte); });
  return btoa(binary).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
}

/* ---- Network ------------------------------------------------------------ */
/* The cookie first (v131): signing in, also in another tab, renews the
   security token, and the copy written into an older page is then refused. */
function csrf() {
  const cookie = document.cookie.split(";").map((c) => c.trim()).find((c) => c.startsWith("csrftoken="));
  const value = cookie ? decodeURIComponent(cookie.slice(10)) : "";
  return value || document.querySelector('input[name="csrfmiddlewaretoken"]')?.value || "";
}

async function post(url, body) {
  const response = await fetch(url, {
    method: "POST",
    credentials: "same-origin",
    headers: { "Content-Type": "application/json", Accept: "application/json", "X-CSRFToken": csrf() },
    body: JSON.stringify(body),
  });
  let data = null;
  try { data = await response.json(); } catch { /* not JSON */ }
  if (!response.ok) {
    // A 403 that is not an answer of the face sign-in is Django's refusal of
    // an out-of-date page (security token): only loading the page again helps.
    const stale = !data && response.status === 403;
    const error = new Error(
      data?.error || (stale ? "Trang đã cũ. Vui lòng tải lại trang rồi quét lại." : "Chưa xác minh được. Vui lòng thử lại."),
    );
    error.status = response.status;
    error.redirect = typeof data?.redirect === "string" ? data.redirect : "";
    error.stale = stale;
    throw error;
  }
  return data || {};
}

/* Reload an out-of-date page at most once a minute, so it can never loop. */
function mayReload() {
  try {
    const last = Number(window.sessionStorage.getItem("dhd-face-reload")) || 0;
    if (Date.now() - last < 60000) return false;
    window.sessionStorage.setItem("dhd-face-reload", String(Date.now()));
    return true;
  } catch {
    return false;
  }
}

/* ---- Scanner -------------------------------------------------------------- */
const wait = (ms) => new Promise((resolve) => { window.setTimeout(resolve, ms); });

export class FaceScanner {
  constructor(root) {
    this.root = root;
    this.mode = root.dataset.faceMode;
    this.inline = root.dataset.faceInline === "1";
    this.video = root.querySelector("video");
    this.title = root.querySelector("[data-face-title]");
    this.hint = root.querySelector("[data-face-hint]");
    this.status = root.querySelector("[data-face-status]");
    this.progress = root.querySelector("[data-face-progress]");
    this.ring = root.querySelector("[data-face-ring]");
    this.arrow = root.querySelector("[data-face-arrow]");
    this.startButton = root.querySelector("[data-face-start]");
    this.flash = document.querySelector("[data-face-flash]");
    this.canvas = document.createElement("canvas");
    this.ticks = this.ring ? drawTicks(this.ring) : [];
    this.running = false;
    this.startButton?.addEventListener("click", () => this.start());
  }

  username() {
    return this.root.dataset.faceUsername || document.querySelector("[data-bank-login]")?.dataset.bankUser || "";
  }

  say(title, hint = "") {
    if (this.title && title !== undefined) this.title.textContent = title;
    if (this.hint) this.hint.textContent = hint;
  }

  error(message) {
    if (!this.status) return;
    this.status.textContent = message;
    this.status.hidden = !message;
    this.status.classList.toggle("pk-status-error", Boolean(message));
  }

  setProgress(value) {
    if (!this.progress) return;
    this.progress.hidden = value >= 1;
    this.progress.querySelector("span").style.width = `${Math.round(value * 100)}%`;
  }

  async start() {
    if (this.running) return;
    this.running = true;
    this.error("");
    this.root.classList.add("is-scanning");
    if (this.startButton) this.startButton.hidden = true;
    const consent = this.root.querySelector("[data-face-consent]");
    if (consent?.checked) consent.closest("label").hidden = true;
    this.root.querySelector(".face-stage")?.scrollIntoView({ block: "center", behavior: "smooth" });
    try {
      this.say(TEXT.camera);
      const [engine] = await Promise.all([
        loadEngine((value) => {
          this.setProgress(value);
          if (value < 1) this.say(TEXT.loading, `${Math.round(value * 100)}% · chỉ tải lần đầu`);
        }),
        this.openCamera(),
      ]);
      this.engine = engine;
      this.setProgress(1);
      const result = this.mode === "enroll" ? await this.enroll() : await this.verify();
      this.say(TEXT.done, "");
      this.root.classList.add("is-done");
      this.finish(result);
    } catch (error) {
      this.fail(error);
    } finally {
      this.stopCamera();
      this.running = false;
      this.root.classList.remove("is-scanning");
    }
  }

  /* v131: refusals that scanning again on this page can never fix. */
  leave(error) {
    let target = "";
    if (error?.status === 409 && error.redirect) {
      // Already signed in (in another tab, or this page was opened again).
      this.say("Bạn đã đăng nhập", "Đang mở phần mềm…");
      target = error.redirect;
    } else if (error?.status === 401) {
      // The session ended while this page was open: sign in, then come back.
      this.say("Phiên đăng nhập đã hết", "Đang mở trang đăng nhập…");
      target = `/login/?next=${encodeURIComponent(window.location.pathname + window.location.search)}`;
    } else if (error?.stale && mayReload()) {
      this.say("Trang đã cũ", "Đang tải lại trang…");
      // Open the address again, not reload(): after a wrong password the page
      // came from the sent form, and reloading would send the password again.
      const again = new URL(window.location.href);
      again.hash = "";
      window.location.replace(again.href);
      return true;
    }
    if (!target) return false;
    const url = new URL(target, window.location.origin);
    if (url.origin !== window.location.origin) return false;
    window.location.assign(url.href);
    return true;
  }

  fail(error) {
    if (this.leave(error)) return;
    let message = error?.message || "Chưa quét được. Vui lòng thử lại.";
    if (error?.name === "NotAllowedError") {
      message = "Chưa được phép dùng camera. Trên iPhone: bấm aA cạnh địa chỉ → Cài đặt trang web → Camera → Cho phép, rồi quét lại.";
    } else if (error?.name === "NotFoundError" || error?.name === "OverconstrainedError") {
      message = "Không tìm thấy camera trên máy này. Liên hệ quản trị viên.";
    }
    this.say("Chưa quét được", "");
    this.error(message);
    const consent = this.root.querySelector("[data-face-consent]");
    if (consent) consent.closest("label").hidden = false;
    if (this.startButton) {
      this.startButton.hidden = false;
      this.startButton.textContent = "Quét lại";
    }
    this.root.dispatchEvent(new CustomEvent("face-failed", { bubbles: true, detail: { status: error?.status, message } }));
  }

  finish(result) {
    try { window.localStorage.setItem("dhd-app-unlocked", String(Date.now())); } catch { /* private mode */ }
    if (result?.username) {
      try {
        window.localStorage.setItem("dhd-last-user", JSON.stringify({ u: result.username, n: result.name || result.username }));
      } catch { /* private mode */ }
    }
    if (this.inline) {
      document.dispatchEvent(new CustomEvent("dhd-faceid-unlocked"));
      this.root.classList.remove("is-done");
      if (this.startButton) {
        this.startButton.hidden = false;
        this.startButton.textContent = "Quét khuôn mặt";
      }
      return;
    }
    const target = new URL(result?.redirect || "/", window.location.origin);
    if (target.origin === window.location.origin) window.location.assign(target.href);
  }

  async openCamera() {
    this.stream = await navigator.mediaDevices.getUserMedia({
      audio: false,
      video: { facingMode: "user", width: { ideal: 640 }, height: { ideal: 480 } },
    });
    this.video.srcObject = this.stream;
    this.video.muted = true;
    this.video.setAttribute("playsinline", "");
    await this.video.play();
  }

  stopCamera() {
    this.stream?.getTracks().forEach((track) => track.stop());
    this.stream = null;
    if (this.video) this.video.srcObject = null;
    this.showFlash(null);
  }

  /* One analysed camera frame: the largest face, its pose and quality. */
  async look() {
    const video = this.video;
    const w = video.videoWidth;
    const h = video.videoHeight;
    if (!w || !h) {
      await wait(60);
      return null;
    }
    const faces = await this.engine.detect(video, w, h, { maxSide: 320, minScore: 0.85 });
    const face = faces[0];
    if (!face) return { problem: TEXT.noFace };
    const p = pose(face.points);
    const width = face.box[2] / w;
    const cx = (face.box[0] + face.box[2] / 2) / w;
    const cy = (face.box[1] + face.box[3] / 2) / h;
    if (width < 0.22) return { face, pose: p, problem: TEXT.closer };
    if (width > 0.8) return { face, pose: p, problem: TEXT.farther };
    if (Math.abs(cx - 0.5) > 0.22 || Math.abs(cy - 0.5) > 0.25) return { face, pose: p, problem: TEXT.center };
    return { face, pose: p, w, h };
  }

  /* Full-resolution pixels of the current frame (for the aligned face). */
  pixels(w, h) {
    this.canvas.width = w;
    this.canvas.height = h;
    const ctx = this.canvas.getContext("2d", { willReadFrequently: true });
    ctx.drawImage(this.video, 0, 0, w, h);
    return ctx.getImageData(0, 0, w, h).data;
  }

  async capture(view, kind, extra = {}) {
    const pixels = this.pixels(view.w, view.h);
    const aligned = this.engine.align(pixels, view.w, view.h, view.face.points);
    const colour = meanColour(aligned);
    const luma = 0.299 * colour[0] + 0.587 * colour[1] + 0.114 * colour[2];
    if (kind !== "flash" && luma < 45) throw Object.assign(new Error(TEXT.dark), { retry: true });
    if (kind !== "flash" && luma > 235) throw Object.assign(new Error(TEXT.bright), { retry: true });
    const frame = {
      kind,
      t: Math.round(performance.now() - this.t0),
      p: view.face.points.map(([x, y]) => [round(x, 2), round(y, 2)]),
      ...extra,
    };
    if (kind === "flash") frame.c = colour.map((v) => round(v, 2));
    else frame.e = Array.from(await this.engine.embed(aligned), (v) => round(v, 5));
    return frame;
  }

  /* Wait until the face satisfies `accept(pose)`, giving live guidance. */
  async until(accept, title, hint, timeout = 30000) {
    const started = performance.now();
    this.say(title, hint);
    for (;;) {
      if (!this.stream) throw new Error("Camera đã tắt. Vui lòng quét lại.");
      if (performance.now() - started > timeout) throw new Error("Hết thời gian quét. Vui lòng quét lại nơi đủ sáng.");
      const view = await this.look();
      if (view?.problem) {
        this.say(title, view.problem);
      } else if (view && accept(view.pose)) {
        this.say(title, hint);
        return view;
      }
      await wait(40);
    }
  }

  async collect(kind, count, accept, title, hint, extra = {}) {
    const frames = [];
    while (frames.length < count) {
      const view = await this.until(accept, title, hint);
      try {
        frames.push(await this.capture(view, kind, extra));
      } catch (error) {
        if (!error.retry) throw error;
        this.say(title, error.message);
        await wait(400);
        continue;
      }
      await wait(STEP_GAP);
    }
    return frames;
  }

  showFlash(colour) {
    if (!this.flash) return;
    const css = { w: "#ffffff", r: "#ff1a1a", g: "#14ff4a", b: "#1a3cff" }[colour];
    this.flash.hidden = !css;
    if (css) this.flash.style.background = css;
  }

  async flashes(order) {
    const frames = [];
    this.say(TEXT.hold, "");
    for (const colour of ["w", ...order, "w"]) {
      this.showFlash(colour);
      await wait(180); // camera exposure settles
      for (let i = 0; i < 2; i += 1) {
        const view = await this.look();
        if (view && !view.problem && Math.abs(view.pose.yaw) < 0.2) {
          frames.push(await this.capture(view, "flash", { f: colour }));
        }
        await wait(50);
      }
    }
    this.showFlash(null);
    return frames;
  }

  async turn(direction) {
    const sign = direction === "left" ? 1 : -1;
    if (this.arrow) this.arrow.dataset.direction = direction;
    const frames = await this.collect(
      "turn", 2, (p) => sign * p.yaw >= 0.2, TEXT[direction], "Rồi giữ một chút",
    );
    if (this.arrow) delete this.arrow.dataset.direction;
    return frames;
  }

  /* Owner request 01/12/2026: one straight-on scan only (no head turns, no
     screen flashes). Several frames are matched strictly on the server. */
  async frontScan(count, title, hint) {
    const front = (p) => Math.abs(p.yaw) <= 0.09;
    const frames = [];
    while (frames.length < count) {
      const view = await this.until(front, title, hint);
      try {
        frames.push(await this.capture(view, "front"));
      } catch (error) {
        if (!error.retry) throw error;
        this.say(title, error.message);
        await wait(400);
        continue;
      }
      const lit = Math.round((frames.length / count) * this.ticks.length);
      this.ticks.forEach((tick, i) => tick.classList.toggle("is-lit", i < lit));
      await wait(STEP_GAP);
    }
    return frames;
  }

  async verify() {
    const username = this.mode === "login" ? this.username() : this.root.dataset.faceAccount;
    const device = this.mode === "login" ? await deviceFor(username) : await ensureDevice(username);
    if (!device) {
      const error = new Error("Máy này chưa đăng ký khuôn mặt cho tài khoản. Hãy đăng nhập bằng mật khẩu.");
      error.status = 403;
      throw error;
    }
    const challenge = this.mode === "login"
      ? await post("/face/api/login/challenge/", { username })
      : await post("/face/api/challenge/", { purpose: "verify" });
    this.t0 = performance.now();
    const frames = await this.frontScan(5, TEXT.front, "Giữ yên một chút");
    return this.send(challenge, this.mode === "login" ? "login" : "verify", device, frames, username);
  }

  async enroll() {
    const username = this.root.dataset.faceAccount;
    const consent = this.root.querySelector("[data-face-consent]");
    if (consent && !consent.checked) {
      throw new Error("Hãy tích ô đồng ý trước khi đăng ký khuôn mặt.");
    }
    const device = await ensureDevice(username);
    const challenge = await post("/face/api/challenge/", { purpose: "enroll" });
    this.t0 = performance.now();
    const frames = await this.frontScan(8, TEXT.front, "Giữ yên khoảng 2 giây");
    return this.send(challenge, "enroll", device, frames, username, true);
  }

  async send(challenge, purpose, device, frames, username, isNew = false) {
    this.say(TEXT.sending, "");
    const payload = JSON.stringify({
      v: 1, challenge: challenge.challenge, purpose, username: purpose === "login" ? username : "",
      device: device.id, frames,
    });
    const signature = base64url(await crypto.subtle.sign({ name: "ECDSA", hash: "SHA-256" }, device.key, new TextEncoder().encode(payload)));
    const next = this.root.dataset.faceNext || document.querySelector('input[name="next"]')?.value || "/";
    const body = { challenge: challenge.challenge, payload, signature, next, device: { id: device.id, key: device.jwk } };
    if (purpose === "enroll") body.consent = true;
    if (purpose === "login") {
      body.username = username;
      delete body.device.key;
    }
    const url = { enroll: "/face/api/enroll/", verify: "/face/api/verify/", login: "/face/api/login/" }[purpose];
    try {
      return await post(url, body);
    } catch (error) {
      if (purpose === "login" && error.status === 403 && /chưa đăng ký/.test(error.message)) await forgetDevice(username);
      throw error;
    } finally {
      void isNew;
    }
  }
}

/* Apple-style ring of short marks around the camera circle. */
function drawTicks(svg) {
  const ns = "http://www.w3.org/2000/svg";
  const ticks = [];
  for (let i = 0; i < 60; i += 1) {
    const a = (i / 60) * 2 * Math.PI;
    const line = document.createElementNS(ns, "line");
    line.setAttribute("x1", String(110 + 98 * Math.cos(a)));
    line.setAttribute("y1", String(110 + 98 * Math.sin(a)));
    line.setAttribute("x2", String(110 + 108 * Math.cos(a)));
    line.setAttribute("y2", String(110 + 108 * Math.sin(a)));
    svg.appendChild(line);
    ticks.push(line);
  }
  return ticks;
}

function round(value, digits) {
  const f = 10 ** digits;
  return Math.round(value * f) / f;
}

/* Average colour of the cheeks and nose of the aligned face (RGB planes). */
function meanColour(aligned) {
  const size = 112;
  const plane = size * size;
  const sum = [0, 0, 0];
  let n = 0;
  for (let y = 46; y < 92; y += 1) {
    for (let x = 34; x < 78; x += 1) {
      const at = y * size + x;
      sum[0] += aligned[at];
      sum[1] += aligned[plane + at];
      sum[2] += aligned[2 * plane + at];
      n += 1;
    }
  }
  return sum.map((v) => v / n);
}

/* Start every scanner on the page; login pages decide for themselves. */
export function mountAll() {
  const scanners = [];
  for (const root of document.querySelectorAll("[data-face-scan]")) {
    const scanner = new FaceScanner(root);
    scanners.push(scanner);
    if (root.dataset.faceAuto === "1") scanner.start();
    if (root.dataset.faceInline === "1") {
      document.addEventListener("dhd-app-locked", () => { if (!document.hidden) scanner.start(); });
    }
  }
  return scanners;
}
