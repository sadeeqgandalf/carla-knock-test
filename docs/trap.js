// A forest road: the dots where they belong, where the monitor wanted them, and what it scored on the way.
import { chart } from "./chart.js";

const $ = (id) => document.getElementById(id);
const [t, { big }, buffer, photo] = await Promise.all([
  fetch("data/trap.json").then((r) => r.json()),
  fetch("data/results.json").then((r) => r.json()),
  fetch("data/trap.bin").then((r) => r.arrayBuffer()),
  new Promise((done, fail) => { const i = new Image(); i.onload = () => done(i); i.onerror = fail; i.src = "data/trap.jpg"; }),
]);
const cm = new Int16Array(buffer), N = t.dots, { P, R_rect: Q } = t;
const axis = t.turn.map((d) => (d * Math.PI) / 180), whole = Math.hypot(...axis), [kx, ky, kz] = axis.map((a) => a / whole);
const slider = $("trap-at"), canvas = $("trap"), svg = $("trap-score");

// near to far, as in the first picture
const STOPS = [[255, 120, 70], [255, 200, 70], [150, 230, 110], [70, 200, 220], [90, 110, 255]];
const BINS = 24, groups = Array.from({ length: BINS }, () => []);
for (let i = 0; i < N; i++) {
  const far = Math.log(Math.hypot(cm[3 * i], cm[3 * i + 1], cm[3 * i + 2]) / 400) / Math.log(70 / 4);
  groups[Math.max(0, Math.min(BINS - 1, Math.round(far * (BINS - 1))))].push(i);
}
const colour = (b) => {
  const p = (b / (BINS - 1)) * (STOPS.length - 1), k = Math.min(Math.floor(p), STOPS.length - 2);
  return `rgb(${STOPS[k].map((a, j) => Math.round(a + (STOPS[k + 1][j] - a) * (p - k))).join(" ")})`;
};

function draw() {
  const narrow = canvas.clientWidth < 620;
  const x0 = narrow ? 560 : 0, w = t.width - x0, h = t.height;   // a phone shows the sunny side only
  canvas.style.aspectRatio = `${w} / ${h}`;
  const width = Math.round(canvas.clientWidth * Math.min(devicePixelRatio, 2));
  if (canvas.width !== width) { canvas.width = width; canvas.height = Math.round((width * h) / w); }
  const g = canvas.getContext("2d"), k = canvas.width / w, size = Math.max(1.6, 1.9 * k);
  g.filter = "brightness(.8)";
  g.drawImage(photo, x0, 0, w, h, 0, 0, canvas.width, canvas.height);
  g.filter = "none";
  const angle = whole * slider.value, c = Math.cos(angle), s = Math.sin(angle);
  groups.forEach((points, b) => {
    g.fillStyle = colour(b);
    for (const i of points) {
      const x = cm[3 * i] / 100, y = cm[3 * i + 1] / 100, z = cm[3 * i + 2] / 100;
      const along = (kx * x + ky * y + kz * z) * (1 - c);   // Rodrigues' formula
      const a = x * c + (ky * z - kz * y) * s + kx * along, d = y * c + (kz * x - kx * z) * s + ky * along, e = z * c + (kx * y - ky * x) * s + kz * along;
      const X = Q[0] * a + Q[1] * d + Q[2] * e, Y = Q[3] * a + Q[4] * d + Q[5] * e, Z = Q[6] * a + Q[7] * d + Q[8] * e;
      const m = P[8] * X + P[9] * Y + P[10] * Z + P[11];
      if (m < 1) continue;
      const u = ((P[0] * X + P[1] * Y + P[2] * Z + P[3]) / m - x0 + 0.5) * k, v = ((P[4] * X + P[5] * Y + P[6] * Z + P[7]) / m + 0.5) * k;
      if (u > -4 && v > -4 && u < canvas.width + 4 && v < canvas.height + 4) g.fillRect(u - size / 2, v - size / 2, size, size);
    }
  });
}

let place = () => {};
chart(svg, 300, (W, H, narrow) => {
  const L = narrow ? 46 : 64, R = 14, T = 14, B = 36, degrees = whole * 180 / Math.PI;
  const X = (share) => L + ((share - t.share[0]) / (t.share.at(-1) - t.share[0])) * (W - L - R), Y = (p) => T + ((140 - p) / 165) * (H - T - B);
  const line = (list) => list.map((p, i) => `${i ? "L" : "M"}${X(t.share[i]).toFixed(1)} ${Y(p).toFixed(1)}`).join("");
  const index = (share) => Math.round((share - t.share[0]) / (t.share[1] - t.share[0])), at = (name, share) => t.score[name][index(share)];
  const above = Math.max(...t.score.after.slice(index(0.25), index(0.8)));   // keeps the label clear of the line
  slider.style.marginLeft = `${X(0) - 13}px`;                                // the handle sits right above the marker
  slider.style.width = `${X(1) - X(0) + 26}px`;
  svg.innerHTML = [0, 50, 100].map((p) => `<line class="axis" x1="${L}" x2="${W - R}" y1="${Y(p)}" y2="${Y(p)}"/><text x="${L - 10}" y="${Y(p) + 5}" text-anchor="end">${p}</text>`).join("") +
    [0, 5, 10, 15, 20].map((d) => `<text x="${X(d / degrees)}" y="${H - 8}" text-anchor="middle">${d ? `${d}°` : "the truth"}</text>`).join("") +
    Object.keys(t.score).map((name) => `<path class="${name}" d="${line(t.score[name])}"/>`).join("") +
    `<text class="before word" x="${X(0.5)}" y="${Y(at("before", 0.5)) - 14}" text-anchor="middle">${narrow ? "Score before" : "Its score, adding up every edge"}</text>` +
    `<text class="after word" x="${X(0.5)}" y="${Y(above) - 10}" text-anchor="middle">${narrow ? "Only what stands out" : "Counting only what stands out from its surroundings"}</text>` +
    `<line class="now" y1="${T}" y2="${H - B}"/><circle class="before" r="7"/><circle class="after" r="7"/>`;
  place = () => {
    const share = +slider.value, x = X(share), now = svg.querySelector(".now");
    now.setAttribute("x1", x); now.setAttribute("x2", x);
    for (const name in t.score) { const c = svg.querySelector(`circle.${name}`); c.setAttribute("cx", x); c.setAttribute("cy", Y(at(name, share))); }
  };
  place();
});

const noticed = (which) => Math.round((100 * big[which][0]) / big[which][2]);
$("trap-deg").textContent = `${Math.round(t.reads.before)}°`;
$("trap-note").textContent = `The score added up the strength of the picture's edges under every dot. Leaves have edges everywhere, so sliding dots onto them paid, and so did turning more dots into the picture. ` +
  `Now an edge only counts for how far it stands out from the ${t.radius} pixels around it. On the same 25 scenes the monitor reads ${t.reads.after.toFixed(1)}°. ` +
  `Zero now means no better than chance, and a calibration that scores like that is wrong, however far out it is.` +
  (big ? ` That is how it notices big knocks, too: ${noticed("final 5")}% of checks see one of 5°, far bigger than any I tuned it on. Before, ${noticed("old 5")}% did.` : "");
const show = () => { draw(); place(); };
slider.addEventListener("input", show);
new ResizeObserver(draw).observe(canvas);
show();

// Slide there and back once when it comes into view. Anybody's touch or key ends it.
if (!matchMedia("(prefers-reduced-motion: reduce)").matches) {
  const smooth = (x) => { x = Math.max(0, Math.min(1, x)); return x * x * (3 - 2 * x); };
  let over = false;
  for (const event of ["pointerdown", "keydown"]) slider.addEventListener(event, () => { over = true; }, { once: true });
  const seen = new IntersectionObserver(([e]) => {
    if (!e.isIntersecting) return;
    seen.disconnect();
    const start = performance.now() + 700;
    const step = (time) => {
      if (over) return;
      const s = (time - start) / 1000;
      if (s > 0) { slider.value = smooth(s / 4) - smooth((s - 6) / 2.5); show(); }
      if (s < 8.5) requestAnimationFrame(step);
    };
    requestAnimationFrame(step);
  }, { threshold: 0.6 });
  seen.observe(canvas);
}
