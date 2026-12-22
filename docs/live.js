// Knock the camera and see what the network says. It runs in live-worker.js; this file only draws.
const $ = (id) => document.getElementById(id);
const DEG = Math.PI / 180, MOST = 3, LIMIT = 5;                       // sliders go to 3 degrees; 5 pixels off and the light comes on
const WIDE = 448, HIGH = 112, PATCH = 8, LENS = 360, DOWN = 3;        // the network's window, as in net/pairs.py
const NEAR_FAR = [[255, 120, 70], [255, 200, 70], [150, 230, 110], [70, 200, 220], [90, 110, 255]], BINS = 24;
// Each slider: which axis of the camera, which way it counts, and what its two ends are called.
const WAYS = [["side", 1, -1, "left", "right"], ["level", 0, -1, "down", "up"], ["tilt", 2, 1, "anticlockwise", "clockwise"]];

function turn(w) {
  const [x, y, z] = w.map((v) => v * DEG), s = Math.hypot(x, y, z) || 1e-12, a = Math.sin(s) / s, b = (1 - Math.cos(s)) / s ** 2;
  return [1 - b * (y * y + z * z), b * x * y - a * z, b * x * z + a * y, b * x * y + a * z, 1 - b * (x * x + z * z), b * y * z - a * x, b * x * z - a * y, b * y * z + a * x, 1 - b * (x * x + y * y)];
}
const under = (R, x, y, z) => [R[0] * x + R[3] * y + R[6] * z, R[1] * x + R[4] * y + R[7] * z, R[2] * x + R[5] * y + R[8] * z];   // turned back by R

async function start() {
  const [scene, bin, photo] = await Promise.all([
    fetch("data/live.json").then((r) => r.json()), fetch("data/live.bin").then((r) => r.arrayBuffer()),
    new Promise((done, fail) => { const i = new Image(); i.onload = () => done(i); i.onerror = fail; i.src = "data/live.jpg"; }),
  ]);
  const n = scene.dots, dots = new Int16Array(bin, 0, 3 * n), K = scene.large_lens, view = $("live-view"), window_ = turn([DOWN, 0, 0]);
  const groups = Array.from({ length: BINS }, (_, b) => { const p = (b / (BINS - 1)) * (NEAR_FAR.length - 1), k = Math.min(Math.floor(p), NEAR_FAR.length - 2); return { colour: `rgb(${NEAR_FAR[k].map((a, j) => Math.round(a + (NEAR_FAR[k + 1][j] - a) * (p - k))).join(" ")})`, points: [] }; });
  for (let i = 0; i < n; i++) groups[Math.max(0, Math.min(BINS - 1, Math.round((Math.log((dots[3 * i + 2] * scene.unit) / 5) / Math.log(12)) * (BINS - 1))))].points.push(i);

  // Which patches have dots at all, and every other one of those gets a line, or the lines would hide the street.
  const across = WIDE / PATCH, there = new Set();
  for (let i = 0; i < n; i++) {
    const [x, y, z] = [0, 3, 6].map((r) => window_[r] * dots[3 * i] + window_[r + 1] * dots[3 * i + 1] + window_[r + 2] * dots[3 * i + 2]), c = Math.floor(((LENS * x) / z + WIDE / 2) / PATCH), r = Math.floor(((LENS * y) / z + HIGH / 2) / PATCH);
    if (c >= 0 && r >= 0 && c < across && r < HIGH / PATCH && (c + r) % 2 === 0) there.add(r * across + c);
  }

  const worker = new Worker("live-worker.js", { type: "module" });
  let covered = false, asked = 0, busy = false, again = false, answer = null, moving = 0;
  const knock = () => { const w = [0, 0, 0]; for (const [id, axis, sign] of WAYS) w[axis] = sign * +$(`live-${id}`).value; return w; };
  const words = (value, less, more) => (Math.abs(value) < 0.05 ? "0.0°" : `${Math.abs(value).toFixed(1)}° ${value < 0 ? less : more}`);
  /** How far a turn moves the average dot on the photo, in pixels. The same rule as in the car. */
  function pixels(w) {
    const R = turn(w), [W, H] = scene.large; let sum = 0;
    for (let r = 0; r < 8; r++) for (let c = 0; c < 24; c++) {
      const x = (((c + 0.5) / 24) * W - K[0][2]) / K[0][0], y = (((r + 0.5) / 8) * H - K[1][2]) / K[1][1], p = under(R, x, y, 1);
      sum += (K[0][0] * (p[0] / p[2] - x)) ** 2 + (K[1][1] * (p[1] / p[2] - y)) ** 2;
    }
    return Math.sqrt(sum / 192);
  }

  function draw() {
    const narrow = view.clientWidth < 620, [x0, y0, w, h] = narrow ? [640, 80, 400, 270] : [360, 62, 760, 290], R = turn(knock());
    view.style.aspectRatio = `${w} / ${h}`;
    const width = Math.round(view.clientWidth * Math.min(devicePixelRatio, 2));
    if (view.width !== width) { view.width = width; view.height = Math.round((width * h) / w); }
    const g = view.getContext("2d"), k = view.width / w, size = Math.max(1.7, 1.25 * k);
    const place = (x, y, z) => { const p = under(R, x, y, z); return [((K[0][0] * p[0]) / p[2] + K[0][2] - x0 + 0.5) * k, ((K[1][1] * p[1]) / p[2] + K[1][2] - y0 + 0.5) * k]; };
    g.setTransform(1, 0, 0, 1, 0, 0);
    g.globalAlpha = 1;
    if (covered) { g.fillStyle = "#000"; g.fillRect(0, 0, view.width, view.height); } else { g.filter = "brightness(.72)"; g.drawImage(photo, x0, y0, w, h, 0, 0, view.width, view.height); g.filter = "none"; }
    for (const { colour, points } of groups) {
      g.fillStyle = colour;
      for (const i of points) { const [u, v] = place(dots[3 * i], dots[3 * i + 1], dots[3 * i + 2]); g.fillRect(u - size / 2, v - size / 2, size, size); }
    }
    if (!answer) return;
    // One line per patch, from where its dots are to where it wants them. The more its vote weighs, the brighter the line.
    const all = answer.slide.length / 2, ray = (u, v) => under(window_, u, v, 1);
    g.lineCap = "round";
    for (const i of there) {
      const say = Math.min(1, (answer.weight[i] + answer.weight[all + i]) / 2 / answer.loud);
      if (say < 0.04) continue;
      const x = ((i % across) * PATCH + 3.5 - (WIDE - 1) / 2) / LENS, y = (Math.floor(i / across) * PATCH + 3.5 - (HIGH - 1) / 2) / LENS;
      const [a, b] = place(...ray(x, y)), [c, d] = place(...ray(x + answer.slide[i] * DEG, y + answer.slide[all + i] * DEG));
      g.globalAlpha = Math.min(1, 0.1 + say);
      g.strokeStyle = g.fillStyle = "#fff";
      g.lineWidth = 1.1 * k;
      g.beginPath(); g.moveTo(a, b); g.lineTo(c, d); g.stroke();
      g.beginPath(); g.arc(c, d, 1.9 * k, 0, 7); g.fill();
    }
    g.globalAlpha = 1;
  }

  function tell() {
    for (const [id, axis, sign, less, more] of WAYS) {
      const value = +$(`live-${id}`).value, strip = $(`live-${id}-says`), W = strip.clientWidth, x = (v) => 13 + ((Math.max(-MOST - 0.4, Math.min(MOST + 0.4, v)) + MOST) / (2 * MOST)) * (W - 26);
      $(`live-${id}-out`).textContent = words(value, less, more);
      if (!answer) continue;
      const middle = sign * answer.says[axis], wide = answer.sure[axis], lost = answer.lost;
      strip.setAttribute("viewBox", `0 0 ${W} 48`);
      strip.innerHTML = `<line x1="${x(middle - wide)}" x2="${x(middle + wide)}" y1="12" y2="12"/>${lost ? "" : `<circle cx="${x(middle)}" cy="12" r="8"/>`}<text x="0" y="42">${lost ? `give or take ${wide.toFixed(0)}°: no idea` : `it says ${words(middle, less, more)}, give or take ${wide.toFixed(1)}°`}</text>`;
    }
    if (!answer) return;
    const off = pixels(answer.says), say = `${off.toFixed(0)} pixel${off.toFixed(0) === "1" ? "" : "s"}`;
    $("live-verdict").innerHTML = answer.lost ? "<b>“I can't tell.”</b> With the lens covered there is nothing to compare, and it says so. That is worth as much as a right answer."
      : off >= LIMIT ? `By its reading the average dot is <b class="t">${say}</b> off. From ${LIMIT} on it counts as knocked, and after two such checks the light comes on.`
      : `By its reading the average dot is <b>${say}</b> off. Below ${LIMIT} all is well.`;
    $("live-time").textContent = `Answered in ${Math.round(answer.ms)} ms, in your browser. This road is one the network never practised on.`;
    $("live-fix").disabled = answer.lost || off < 1;
  }

  function ask() {
    if (busy) { again = true; return; }
    busy = true;
    worker.postMessage({ id: ++asked, knock: knock(), covered });
  }
  let loud = 0;
  worker.onmessage = ({ data }) => {
    busy = false;
    if (data.error) { $("live-verdict").textContent = "The network could not be loaded. It needs the internet, because its engine comes from a public server."; console.warn(data.error); return; }
    if (!loud) loud = [...data.weight].sort((a, b) => b - a)[60];     // how much the strongest votes weigh when it can see
    answer = { ...data, loud, lost: false };
    answer.lost = pixels(data.sure) >= LIMIT;                          // the car's rule: by its own account it could be this far off
    draw(); tell();
    if (again) { again = false; ask(); }
  };
  const changed = () => { cancelAnimationFrame(moving); draw(); tell(); ask(); };
  for (const [id] of WAYS) $(`live-${id}`).addEventListener("input", changed);
  $("live-cover").onclick = () => { covered = !covered; $("live-cover").setAttribute("aria-pressed", covered); changed(); };

  function slideTo(goal) {
    const from = WAYS.map(([id]) => +$(`live-${id}`).value), t0 = performance.now(), still = matchMedia("(prefers-reduced-motion: reduce)").matches;
    const step = (t) => {
      const p = still ? 1 : Math.min(1, (t - t0) / 700), q = 1 - (1 - p) ** 3;
      WAYS.forEach(([id], i) => { $(`live-${id}`).value = from[i] + (goal[i] - from[i]) * q; });
      draw(); tell();
      if (p < 1) moving = requestAnimationFrame(step); else ask();
    };
    cancelAnimationFrame(moving);
    moving = requestAnimationFrame(step);
  }
  $("live-fix").onclick = () => { if (answer && !answer.lost) slideTo(WAYS.map(([id, axis, sign]) => +$(`live-${id}`).value - sign * answer.says[axis])); };
  $("live-knock").onclick = () => slideTo(WAYS.map(() => (Math.random() * 2 - 1) * 2.5));
  addEventListener("resize", () => { draw(); tell(); });
  draw(); tell(); ask();
}

// The network's engine is a few megabytes, so it waits until someone scrolls near.
new IntersectionObserver((seen, watch) => { if (seen.some((s) => s.isIntersecting)) { watch.disconnect(); start(); } }, { rootMargin: "300px" }).observe($("live-view"));
