// The network from net/, in the browser. The same steps as monitor/src/network.cpp, on one photo and one scan:
// look through a window, draw the dots as a picture, let the network vote, add the votes up.
const ORT = "https://cdn.jsdelivr.net/npm/onnxruntime-web@1.30.0/dist/";
const WIDE = 448, HIGH = 112, PATCH = 8, LENS = 360, DOWN = 3, FARTHEST = 80, DEG = Math.PI / 180;

// 3 x 3 matrices, row by row
const times = (A, B) => A.map((_, i) => { const r = i - (i % 3), c = i % 3; return A[r] * B[c] + A[r + 1] * B[c + 3] + A[r + 2] * B[c + 6]; });
const back = (A) => [A[0], A[3], A[6], A[1], A[4], A[7], A[2], A[5], A[8]];
const inverse = ([a, b, c, d, e, f, g, h, i]) => { const D = a * (e * i - f * h) - b * (d * i - f * g) + c * (d * h - e * g); return [e * i - f * h, c * h - b * i, b * f - c * e, f * g - d * i, a * i - c * g, c * d - a * f, d * h - e * g, b * g - a * h, a * e - b * d].map((x) => x / D); };

/** A turn about right, down and ahead, in degrees, as a matrix (Rodrigues), and the way back. */
function turn(w) {
  const [x, y, z] = w.map((v) => v * DEG), s = Math.hypot(x, y, z) || 1e-12, a = Math.sin(s) / s, b = (1 - Math.cos(s)) / s ** 2, W = [0, -z, y, z, 0, -x, -y, x, 0], WW = times(W, W);
  return W.map((v, i) => (i % 4 ? 0 : 1) + a * v + b * WW[i]);
}
function angle(R) {
  const w = [(R[7] - R[5]) / 2, (R[2] - R[6]) / 2, (R[3] - R[1]) / 2], s = Math.min(1, Math.hypot(...w)), k = (s > 1e-6 ? Math.asin(s) / s : 1) / DEG;
  return w.map((v) => v * k);
}
const WINDOW = turn([DOWN, 0, 0]);   // it looks a little down: the lidar has no beams above the horizon

/** The photo that a camera turned by `knock` would have taken, seen through the window. */
function photoInWindow({ grey, small: [w, h], small_lens: K }, knock) {
  const V = back(times(WINDOW, turn(knock))), out = new Float32Array(WIDE * HIGH);
  for (let v = 0, i = 0; v < HIGH; v++) for (let u = 0; u < WIDE; u++, i++) {
    const a = (u - (WIDE - 1) / 2) / LENS, b = (v - (HIGH - 1) / 2) / LENS, z = V[6] * a + V[7] * b + V[8];
    const x = Math.max(0, Math.min(w - 1, (K[0][0] * (V[0] * a + V[1] * b + V[2])) / z + K[0][2])), y = Math.max(0, Math.min(h - 1, (K[1][1] * (V[3] * a + V[4] * b + V[5])) / z + K[1][2]));
    const x0 = Math.floor(x), y0 = Math.floor(y), x1 = Math.min(x0 + 1, w - 1), y1 = Math.min(y0 + 1, h - 1), p = x - x0, q = y - y0;
    out[i] = ((grey[y0 * w + x0] * (1 - p) + grey[y0 * w + x1] * p) * (1 - q) + (grey[y1 * w + x0] * (1 - p) + grey[y1 * w + x1] * p) * q) / 255;
  }
  return out;
}

/** The dots as six pictures: how near, how shiny, is there one at all; as measured, then with the gaps between the rings filled. */
function dotsInWindow({ dots, shine, unit }) {
  const n = WIDE * HIGH, flat = new Float64Array(n), full = new Float64Array(n), W = WINDOW;
  for (let i = 0; i < shine.length; i++) {
    const [x, y, z] = [dots[3 * i] * unit, dots[3 * i + 1] * unit, dots[3 * i + 2] * unit], d = W[6] * x + W[7] * y + W[8] * z;
    const u = Math.round((LENS * (W[0] * x + W[1] * y + W[2] * z)) / d + (WIDE - 1) / 2), v = Math.round((LENS * (W[3] * x + W[4] * y + W[5] * z)) / d + (HIGH - 1) / 2);
    if (u < 0 || v < 0 || u >= WIDE || v >= HIGH) continue;
    const near = Math.max(0.001, Math.min(1, 1 - Math.log(d) / Math.log(FARTHEST)));
    flat[v * WIDE + u] = Math.max(flat[v * WIDE + u], Math.round(near * 10000) * 256 + shine[i]);   // where two meet, the nearer one wins
  }
  for (let v = 0; v < HIGH; v++) for (let u = 0; u < WIDE; u++) {
    const value = flat[v * WIDE + u];
    if (value) for (let b = Math.max(0, v - 2); b <= Math.min(HIGH - 1, v + 2); b++) for (let a = Math.max(0, u - 1); a <= Math.min(WIDE - 1, u + 1); a++) full[b * WIDE + a] = Math.max(full[b * WIDE + a], value);
  }
  const out = new Float32Array(6 * n);
  [flat, full].forEach((from, k) => from.forEach((value, i) => { out[3 * k * n + i] = Math.floor(value / 256) / 10000; out[(3 * k + 1) * n + i] = (value % 256) / 255; out[(3 * k + 2) * n + i] = value ? 1 : 0; }));
  return out;
}

/** The one turn that agrees best with every patch's vote: weighted least squares, three rounds. */
function addUp(slide, weight) {
  const across = WIDE / PATCH, n = slide.length / 2;
  let R = turn([0, 0, 0]), known;
  for (let round = 0; round < 3; round++) {
    known = [1e-4, 0, 0, 0, 1e-4, 0, 0, 0, 1e-4];
    const pull = [0, 0, 0];
    for (let i = 0; i < n; i++) {
      const cx = ((i % across) * PATCH + (PATCH - 1) / 2 - (WIDE - 1) / 2) / LENS, cy = (Math.floor(i / across) * PATCH + (PATCH - 1) / 2 - (HIGH - 1) / 2) / LENS;
      const d = R[6] * cx + R[7] * cy + R[8], x = (R[0] * cx + R[1] * cy + R[2]) / d, y = (R[3] * cx + R[4] * cy + R[5]) / d;
      for (const [J, miss, w] of [[[-x * y, 1 + x * x, -y], (cx + slide[i] * DEG - x) / DEG, weight[i]], [[-(1 + y * y), x * y, x], (cy + slide[n + i] * DEG - y) / DEG, weight[n + i]]])
        for (let a = 0; a < 3; a++) { pull[a] += J[a] * w * miss; for (let b = 0; b < 3; b++) known[3 * a + b] += J[a] * w * J[b]; }
    }
    const I = inverse(known);
    R = times(turn([0, 3, 6].map((r) => I[r] * pull[0] + I[r + 1] * pull[1] + I[r + 2] * pull[2])), R);
  }
  const W = WINDOW, spread = inverse(times(back(W), times(known, W)));                     // from the window back to the camera
  return { says: angle(times(back(W), times(R, W))), sure: [0, 4, 8].map((i) => Math.sqrt(spread[i])) };
}

const ready = (async () => {
  const ort = await import(`${ORT}ort.wasm.min.mjs`);
  ort.env.wasm.wasmPaths = ORT;
  ort.env.wasm.numThreads = 1;
  const [scene, bin, model] = await Promise.all([fetch("data/live.json").then((r) => r.json()), fetch("data/live.bin").then((r) => r.arrayBuffer()), fetch("data/knock.int8.onnx").then((r) => r.arrayBuffer())]);
  const n = scene.dots, session = await ort.InferenceSession.create(model, { executionProviders: ["wasm"] });
  Object.assign(scene, { dots: new Int16Array(bin, 0, 3 * n), shine: new Uint8Array(bin, 6 * n, n), grey: new Uint8Array(bin, 7 * n) });
  return { ort, scene, session, drawn: new ort.Tensor("float32", dotsInWindow(scene), [1, 6, HIGH, WIDE]) };   // the dots never move, so once is enough
})();

onmessage = async ({ data: { id, knock, covered } }) => {
  try {
    const { ort, scene, session, drawn } = await ready, start = performance.now();
    const photo = covered ? new Float32Array(WIDE * HIGH) : photoInWindow(scene, knock);
    const { slide, weight } = await session.run({ photo: new ort.Tensor("float32", photo, [1, 1, HIGH, WIDE]), dots: drawn });
    postMessage({ id, ...addUp(slide.data, weight.data), slide: slide.data, weight: weight.data, ms: performance.now() - start });
  } catch (error) {
    postMessage({ id, error: String(error) });
  }
};
