// Everything is worked out in the browser from one photo and one lidar turn.
import { chart } from "./chart.js";

const $ = (id) => document.getElementById(id);
const load = (name) => fetch(`data/${name}`);
const DEG = Math.PI / 180;

const [scene, buffer, photo] = await Promise.all([
  load("scene.json").then((r) => r.json()),
  load("scene.bin").then((r) => r.arrayBuffer()),
  new Promise((done, fail) => { const i = new Image(); i.onload = () => done(i); i.onerror = fail; i.src = "data/scene.jpg"; }),
]);
const cm = new Int16Array(buffer);
const N = scene.points;
const { R, T, R_rect: Q, P, width: W, height: H } = scene;

// When each point was measured, relative to the photo. Seen from above the lidar turns clockwise: left first.
const time = new Float32Array(N);
const range = new Float32Array(N);
for (let i = 0; i < N; i++) {
  const x = cm[3 * i] / 100, y = cm[3 * i + 1] / 100, z = cm[3 * i + 2] / 100;
  time[i] = (-Math.atan2(y, x) * scene.turn_s) / (2 * Math.PI);
  range[i] = Math.hypot(x, y, z);
}

/** Pixel of every point if the camera is turned by `turn` degrees and the car drives at `kmh`. */
function project(turn, kmh, out) {
  const c = Math.cos(turn * DEG), s = Math.sin(turn * DEG), v = kmh / 3.6;
  for (let i = 0; i < N; i++) {
    const x = cm[3 * i] / 100 - v * time[i], y = cm[3 * i + 1] / 100, z = cm[3 * i + 2] / 100;
    const a = R[0] * x + R[1] * y + R[2] * z + T[0], b = R[3] * x + R[4] * y + R[5] * z + T[1], d = R[6] * x + R[7] * y + R[8] * z + T[2];
    const ax = c * a + s * d, dz = c * d - s * a;
    const X = Q[0] * ax + Q[1] * b + Q[2] * dz, Y = Q[3] * ax + Q[4] * b + Q[5] * dz, Z = Q[6] * ax + Q[7] * b + Q[8] * dz;
    const w = P[8] * X + P[9] * Y + P[10] * Z + P[11];
    out[2 * i] = w > 0.5 ? (P[0] * X + P[1] * Y + P[2] * Z + P[3]) / w : -1e4;
    out[2 * i + 1] = w > 0.5 ? (P[4] * X + P[5] * Y + P[6] * Z + P[7]) / w : -1e4;
  }
  return out;
}
const still = project(0, 0, new Float32Array(2 * N));
const now = new Float32Array(2 * N);
const inView = [];
for (let i = 0; i < N; i++) if (still[2 * i] >= 0 && still[2 * i] < W && still[2 * i + 1] >= 0 && still[2 * i + 1] < H) inView.push(i);

/** The camera turn that best matches how the points moved (least squares on the sideways shift). */
function matchingTurn() {
  const f = P[0], cx = P[2];
  let num = 0, den = 0;
  for (const i of inView) {
    const u = still[2 * i] - cx, perRadian = f + (u * u) / f;
    num += (now[2 * i] - still[2 * i]) * perRadian;
    den += perRadian * perRadian;
  }
  return num / den / DEG;
}

// Dots are drawn in groups of one colour each, which keeps the sliders smooth.
const BINS = 28;
const mix = (stops, t) => {
  const p = t * (stops.length - 1), k = Math.min(Math.floor(p), stops.length - 2), g = p - k;
  return `rgb(${stops[k].map((a, j) => Math.round(a + (stops[k + 1][j] - a) * g)).join(" ")})`;
};
const NEAR_FAR = [[255, 120, 70], [255, 200, 70], [150, 230, 110], [70, 200, 220], [90, 110, 255]];
const BEFORE_AFTER = [[255, 196, 60], [255, 226, 150], [250, 250, 250], [170, 205, 255], [90, 150, 255]];
const palettes = {
  distance: { stops: NEAR_FAR, of: (i) => Math.log(range[i] / 4) / Math.log(70 / 4), legend: [["near", 0], ["far", 1]] },
  time: { stops: BEFORE_AFTER, of: (i) => 0.5 + time[i] / 0.026, legend: [["before the photo", 0], ["same moment", 0.5], ["after the photo", 1]] },
};
let groups;
function paint(name) {
  const { stops, of, legend } = palettes[name];
  groups = Array.from({ length: BINS }, (_, b) => ({ colour: mix(stops, b / (BINS - 1)), points: [] }));
  for (let i = 0; i < N; i++) groups[Math.max(0, Math.min(BINS - 1, Math.round(of(i) * (BINS - 1))))].points.push(i);
  $("legend").innerHTML = legend.map(([word, t]) => `<i style="background:${mix(stops, t)}"></i>${word}`).join("");
}

const lenses = { view: [0, 0, W, H], left: [262, 100, 200, 112], right: [1010, 95, 200, 112] };
const RIGHT_HALF = [590, 0, W - 590, H];  // on a phone the whole photo would be too small to see the dots
function draw(id) {
  const canvas = $(id), g = canvas.getContext("2d");
  const [x0, y0, w, h] = id === "view" && canvas.clientWidth < 620 ? RIGHT_HALF : lenses[id];
  canvas.style.aspectRatio = `${w} / ${h}`;
  const width = Math.round(canvas.clientWidth * Math.min(devicePixelRatio, 2));
  if (canvas.width !== width) { canvas.width = width; canvas.height = Math.round((width * h) / w); }
  const k = canvas.width / w, size = Math.max(1.6, id === "view" ? 1.5 * k : 1.35 * k);
  g.filter = id === "view" ? "brightness(.82)" : "brightness(1.75)";   // the close-ups are in shadow
  g.drawImage(photo, x0, y0, w, h, 0, 0, canvas.width, canvas.height);
  g.filter = "none";
  for (const { colour, points } of groups) {
    g.fillStyle = colour;
    for (const i of points) {
      const u = (now[2 * i] - x0 + 0.5) * k, v = (now[2 * i + 1] - y0 + 0.5) * k;
      if (u > -4 && v > -4 && u < canvas.width + 4 && v < canvas.height + 4) g.fillRect(u - size / 2, v - size / 2, size, size);
    }
  }
}

function update() {
  const turn = +$("turn").value, kmh = +$("speed").value;
  $("turn-out").textContent = `${turn.toFixed(2).replace("-", "−")}°`;
  $("speed-out").textContent = `${kmh} km/h`;
  project(turn, kmh, now);
  for (const id in lenses) draw(id);
  const looks = Math.abs(matchingTurn()).toFixed(2);
  $("verdict").innerHTML = kmh && Math.abs(turn) < 0.03
    ? `Nothing is broken, but at <b class="s">${kmh} km/h</b> the dots move as if the camera had turned <b class="t">${looks}°</b>.`
    : turn && !kmh ? `The camera is <b class="t">${Math.abs(turn).toFixed(2)}°</b> out, and every dot slides off what it hit. Now set it back to zero and speed up.`
    : turn && kmh ? `Together they look like a camera turned <b class="t">${looks}°</b>. From the dots alone, you can't tell which part is damage.`
    : "Everything lines up: the dots end where the tree trunks and the car end.";
}

let queued = false;
const refresh = () => { if (!queued) { queued = true; requestAnimationFrame(() => { queued = false; update(); }); } };
for (const id of ["turn", "speed"]) $(id).addEventListener("input", refresh);
addEventListener("resize", refresh);
for (const b of document.querySelectorAll("[data-colour]")) b.onclick = () => {
  for (const o of document.querySelectorAll("[data-colour]")) o.setAttribute("aria-pressed", o === b);
  paint(b.dataset.colour); refresh();
};
paint("distance");
update();

// Show once what speed does: up to 100 km/h, a moment to look, and back. Anybody's touch or key ends it.
if (!matchMedia("(prefers-reduced-motion: reduce)").matches) {
  const UP = 2.6, HOLD = 1.6, DOWN = 1.4, start = performance.now() + 1200;
  const smooth = (x) => { x = Math.max(0, Math.min(1, x)); return x * x * (3 - 2 * x); };
  let over = false;
  const end = (event) => {
    over = true;
    $("verdict").ariaLive = "polite";
    if (event && event.target !== $("speed")) { $("speed").value = 0; refresh(); }  // leave them one change to look at, not two
  };
  $("verdict").ariaLive = "off";
  for (const event of ["pointerdown", "keydown"]) addEventListener(event, end, { once: true });
  const step = (time) => {
    if (over) return;
    const s = (time - start) / 1000;
    if (s > 0) { $("speed").value = 100 * (smooth(s / UP) - smooth((s - UP - HOLD) / DOWN)); update(); }
    s < UP + HOLD + DOWN ? requestAnimationFrame(step) : end();
  };
  requestAnimationFrame(step);
}

// ---- sideways error against speed
const windows = (await load("windows.json").then((r) => r.json())).filter((w) => w.off[1] < 3 && w.cw[1] < 3 && w.ccw[1] < 3);
const fit = (mode) => {
  const pts = windows.filter((w) => w.kmh > 1).map((w) => [w.kmh, w[mode][0]]);
  const mx = pts.reduce((s, p) => s + p[0], 0) / pts.length, my = pts.reduce((s, p) => s + p[1], 0) / pts.length;
  const slope = pts.reduce((s, p) => s + (p[0] - mx) * (p[1] - my), 0) / pts.reduce((s, p) => s + (p[0] - mx) ** 2, 0);
  return { slope, at: (x) => my + slope * (x - mx) };
};
const svg = $("scatter");
let shown = "off", Y;
const notes = {
  off: (s) => `The faster the car, the further the reading drifts, by ${s}° for every extra 10 km/h, and nearly always to the same side.`,
  cw: (s) => `After moving each point to where it was when the photo was taken, the drift falls to ${s}° per 10 km/h. About a third of it is still there, so the sweep is not the whole story.`,
  ccw: (s) => `As a check, the same correction applied backwards. The drift gets worse, ${s}° per 10 km/h, as it should if the idea is right.`,
};
function showMode(mode) {
  shown = mode;
  const line = fit(mode);
  svg.querySelectorAll("circle").forEach((c, i) => c.setAttribute("cy", Y(windows[i][mode][0])));
  const t = svg.querySelector(".trend");
  t.setAttribute("y1", Y(line.at(3))); t.setAttribute("y2", Y(line.at(68)));
  $("scatter-note").textContent = notes[mode](Math.abs(line.slope * 10).toFixed(3));
  for (const b of document.querySelectorAll("[data-mode]")) b.setAttribute("aria-pressed", b.dataset.mode === mode);
}
for (const b of document.querySelectorAll("[data-mode]")) b.onclick = () => showMode(b.dataset.mode);
chart(svg, 490, (W, H, narrow) => {
  const L = narrow ? 46 : 64, X = (kmh) => L + (kmh / 72) * (W - L - 20);
  Y = (deg) => 24 + ((0.12 - deg) / 0.42) * (H - 74);
  svg.innerHTML =
    [0.1, 0, -0.1, -0.2, -0.3].map((d) => `<line class="${d ? "axis" : "zero"}" x1="${L}" x2="${W - 20}" y1="${Y(d)}" y2="${Y(d)}"/><text x="${L - 10}" y="${Y(d) + 5}" text-anchor="end">${String(d).replace("-", "−")}°</text>`).join("") +
    [0, 20, 40, 60].map((k) => `<text x="${X(k)}" y="${H - 14}" text-anchor="middle">${k ? `${k} km/h` : "parked"}</text>`).join("") +
    windows.map((w) => `<circle r="${narrow ? 5 : 7}" cx="${X(w.kmh)}"/>`).join("") + `<line class="trend" x1="${X(3)}" x2="${X(68)}"/>`;
  showMode(shown);
});
