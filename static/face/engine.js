/* Face engine of DHD KSNB (face sign-in, owner request 30/11/2026).
   YuNet finds the face and 5 landmarks; SFace turns the aligned face into 128
   numbers. Both run on this device with onnxruntime-web (WebAssembly): camera
   images never leave the device, only the numbers go to the server, which
   makes every decision. Models: OpenCV Zoo (MIT / Apache-2.0), see
   scripts/fetch_face_assets.py. The pipeline mirrors OpenCV's FaceDetectorYN
   and FaceRecognizerSF (checked to match on test images). */

const BASE = "/static/face/vendor/";
// ArcFace 112x112 template used by SFace (OpenCV face_recognize.cpp).
const TEMPLATE = [
  [38.2946, 51.6963], [73.5318, 51.5014], [56.0252, 71.7366],
  [41.5493, 92.3655], [70.7299, 92.2041],
];
const SIZE = 112;

let loading = null;

/* Download with progress (bytes), so the first use can show how far it is. */
async function fetchBytes(url, onBytes) {
  const response = await fetch(url, { credentials: "same-origin" });
  if (!response.ok) throw new Error(`Không tải được ${url} (${response.status})`);
  const total = Number(response.headers.get("Content-Length")) || 0;
  if (!response.body || !onBytes) return new Uint8Array(await response.arrayBuffer());
  const reader = response.body.getReader();
  const chunks = [];
  let received = 0;
  for (;;) {
    const { done, value } = await reader.read();
    if (done) break;
    chunks.push(value);
    received += value.length;
    onBytes(received, total);
  }
  const bytes = new Uint8Array(received);
  let offset = 0;
  for (const chunk of chunks) {
    bytes.set(chunk, offset);
    offset += chunk.length;
  }
  return bytes;
}

export function loadEngine(onProgress = () => {}) {
  if (!loading) {
    loading = createEngine(onProgress).catch((error) => {
      loading = null;
      throw error;
    });
  }
  return loading;
}

async function createEngine(onProgress) {
  const parts = { wasm: [0, 15e6], yunet: [0, 2.3e5], sface: [0, 1.07e7] };
  const report = () => {
    let done = 0;
    let total = 0;
    for (const [got, size] of Object.values(parts)) {
      done += got;
      total += Math.max(got, size);
    }
    onProgress(Math.min(1, done / total));
  };
  const track = (name) => (got, size) => {
    parts[name] = [got, size || parts[name][1]];
    report();
  };
  const url = (path) => new URL(BASE + path, window.location.href).href;
  // Warm the browser cache for the runtime while the models download.
  const [ort, , yunet, sface] = await Promise.all([
    import(url("ort/ort.wasm.min.mjs")),
    fetchBytes(url("ort/ort-wasm-simd-threaded.wasm"), track("wasm")),
    fetchBytes(url("yunet-2023mar.onnx"), track("yunet")),
    fetchBytes(url("sface-2021dec-int8bq.onnx"), track("sface")),
  ]);
  ort.env.logLevel = "error";
  ort.env.wasm.numThreads = 1; // pages are not cross-origin isolated
  ort.env.wasm.wasmPaths = {
    mjs: url("ort/ort-wasm-simd-threaded.mjs"),
    wasm: url("ort/ort-wasm-simd-threaded.wasm"),
  };
  const options = { executionProviders: ["wasm"], graphOptimizationLevel: "all", logSeverityLevel: 3 };
  const detector = await ort.InferenceSession.create(yunet, options);
  const recognizer = await ort.InferenceSession.create(sface, options);
  onProgress(1);
  return new Engine(ort, detector, recognizer);
}

class Engine {
  constructor(ort, detector, recognizer) {
    this.ort = ort;
    this.detector = detector;
    this.recognizer = recognizer;
    this.canvas = document.createElement("canvas");
    this.context = this.canvas.getContext("2d", { willReadFrequently: true });
    this.busy = Promise.resolve();
  }

  /* One inference at a time keeps the WebAssembly runtime simple and smooth. */
  queue(task) {
    const run = this.busy.then(task, task);
    this.busy = run.catch(() => {});
    return run;
  }

  /* Faces in `source` (video, canvas or image of width x height), largest first.
     maxSide 320 is fast enough for live video; landmarks are returned in the
     source's own pixel coordinates. */
  detect(source, width, height, { maxSide = 320, minScore = 0.8 } = {}) {
    return this.queue(async () => {
      const scale = Math.min(1, maxSide / Math.max(width, height));
      const w = Math.round(width * scale);
      const h = Math.round(height * scale);
      const pw = Math.ceil(w / 32) * 32;
      const ph = Math.ceil(h / 32) * 32;
      this.canvas.width = pw;
      this.canvas.height = ph;
      const ctx = this.context;
      ctx.fillStyle = "#000";
      ctx.fillRect(0, 0, pw, ph);
      ctx.drawImage(source, 0, 0, w, h);
      const rgba = ctx.getImageData(0, 0, pw, ph).data;
      const plane = pw * ph;
      const input = new Float32Array(3 * plane);
      for (let i = 0; i < plane; i += 1) {
        input[i] = rgba[i * 4 + 2]; // B
        input[plane + i] = rgba[i * 4 + 1]; // G
        input[2 * plane + i] = rgba[i * 4]; // R
      }
      const output = await this.detector.run({ input: new this.ort.Tensor("float32", input, [1, 3, ph, pw]) });
      return decode(output, pw, ph, 1 / scale, minScore);
    });
  }

  /* 112x112 aligned face (RGB planes, 0..255) exactly like OpenCV warpAffine. */
  align(pixels, width, height, points) {
    const [a, b, c, d, e, f] = invert(similarity(points));
    const out = new Float32Array(3 * SIZE * SIZE);
    const plane = SIZE * SIZE;
    for (let y = 0; y < SIZE; y += 1) {
      for (let x = 0; x < SIZE; x += 1) {
        const sx = a * x + b * y + c;
        const sy = d * x + e * y + f;
        const x0 = Math.floor(sx);
        const y0 = Math.floor(sy);
        const wx = sx - x0;
        const wy = sy - y0;
        const at = y * SIZE + x;
        for (let ch = 0; ch < 3; ch += 1) {
          const p00 = sample(pixels, width, height, x0, y0, ch);
          const p10 = sample(pixels, width, height, x0 + 1, y0, ch);
          const p01 = sample(pixels, width, height, x0, y0 + 1, ch);
          const p11 = sample(pixels, width, height, x0 + 1, y0 + 1, ch);
          out[ch * plane + at] = (p00 * (1 - wx) + p10 * wx) * (1 - wy) + (p01 * (1 - wx) + p11 * wx) * wy;
        }
      }
    }
    return out;
  }

  /* 128 numbers, unit length, for an aligned face. */
  embed(aligned) {
    return this.queue(async () => {
      const output = await this.recognizer.run({
        data: new this.ort.Tensor("float32", aligned, [1, 3, SIZE, SIZE]),
      });
      const raw = Object.values(output)[0].data;
      let norm = 0;
      for (const value of raw) norm += value * value;
      norm = Math.sqrt(norm) || 1;
      return Float32Array.from(raw, (value) => value / norm);
    });
  }
}

function sample(pixels, width, height, x, y, ch) {
  if (x < 0 || y < 0 || x >= width || y >= height) return 0;
  return pixels[(y * width + x) * 4 + ch];
}

/* Least-squares similarity (rotation, uniform scale, shift) from the 5 face
   points to the template: the same result as OpenCV's Umeyama estimate. */
export function similarity(points) {
  let sx = 0;
  let sy = 0;
  let dx = 0;
  let dy = 0;
  for (let i = 0; i < 5; i += 1) {
    sx += points[i][0];
    sy += points[i][1];
    dx += TEMPLATE[i][0];
    dy += TEMPLATE[i][1];
  }
  sx /= 5;
  sy /= 5;
  dx /= 5;
  dy /= 5;
  let re = 0;
  let im = 0;
  let norm = 0;
  for (let i = 0; i < 5; i += 1) {
    const zx = points[i][0] - sx;
    const zy = points[i][1] - sy;
    const wx = TEMPLATE[i][0] - dx;
    const wy = TEMPLATE[i][1] - dy;
    re += zx * wx + zy * wy;
    im += zx * wy - zy * wx;
    norm += zx * zx + zy * zy;
  }
  re /= norm;
  im /= norm;
  return [re, -im, dx - (re * sx - im * sy), im, re, dy - (im * sx + re * sy)];
}

function invert([a, b, c, d, e, f]) {
  const det = a * e - b * d;
  return [e / det, -b / det, (b * f - e * c) / det, -d / det, a / det, (d * c - a * f) / det];
}

function decode(output, pw, ph, inverse, minScore) {
  const found = [];
  for (const stride of [8, 16, 32]) {
    const cols = pw / stride;
    const rows = ph / stride;
    const cls = output[`cls_${stride}`].data;
    const obj = output[`obj_${stride}`].data;
    const box = output[`bbox_${stride}`].data;
    const kps = output[`kps_${stride}`].data;
    for (let i = 0; i < rows * cols; i += 1) {
      const score = Math.sqrt(clamp(cls[i]) * clamp(obj[i]));
      if (score < minScore) continue;
      const r = Math.floor(i / cols);
      const c = i % cols;
      const cx = (c + box[i * 4]) * stride;
      const cy = (r + box[i * 4 + 1]) * stride;
      const w = Math.exp(box[i * 4 + 2]) * stride;
      const h = Math.exp(box[i * 4 + 3]) * stride;
      const points = [];
      for (let n = 0; n < 5; n += 1) {
        points.push([(kps[i * 10 + 2 * n] + c) * stride * inverse, (kps[i * 10 + 2 * n + 1] + r) * stride * inverse]);
      }
      found.push({ score, box: [(cx - w / 2) * inverse, (cy - h / 2) * inverse, w * inverse, h * inverse], points });
    }
  }
  found.sort((x, y) => y.score - x.score);
  const kept = [];
  for (const face of found) {
    if (kept.every((other) => iou(face.box, other.box) <= 0.3)) kept.push(face);
  }
  return kept.sort((x, y) => y.box[2] * y.box[3] - x.box[2] * x.box[3]);
}

function clamp(value) {
  return Math.min(Math.max(value, 0), 1);
}

function iou(a, b) {
  const x1 = Math.max(a[0], b[0]);
  const y1 = Math.max(a[1], b[1]);
  const x2 = Math.min(a[0] + a[2], b[0] + b[2]);
  const y2 = Math.min(a[1] + a[3], b[1] + b[3]);
  const inter = Math.max(0, x2 - x1) * Math.max(0, y2 - y1);
  return inter / (a[2] * a[3] + b[2] * b[3] - inter);
}

/* Head direction from the 5 points, measured with the eye line levelled:
   yaw > 0 when the person turns to their own left (raw, unmirrored camera
   image); pitch is the nose height between eyes (0) and mouth (1). */
export function pose(points) {
  const [e1, e2, nose, m1, m2] = points;
  const ex = (e1[0] + e2[0]) / 2;
  const ey = (e1[1] + e2[1]) / 2;
  const roll = Math.atan2(e2[1] - e1[1], e2[0] - e1[0]);
  const cos = Math.cos(-roll);
  const sin = Math.sin(-roll);
  const level = ([x, y]) => [(x - ex) * cos - (y - ey) * sin, (x - ex) * sin + (y - ey) * cos];
  const n = level(nose);
  const mouth = level([(m1[0] + m2[0]) / 2, (m1[1] + m2[1]) / 2]);
  const iod = Math.hypot(e2[0] - e1[0], e2[1] - e1[1]) || 1;
  return { yaw: n[0] / iod, pitch: mouth[1] ? n[1] / mouth[1] : 0, roll, iod };
}
