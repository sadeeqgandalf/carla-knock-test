// Why driving looks like a turned camera: one lidar turn, slowed down, seen from above. Not to scale.
const TAU = Math.PI * 2;
const canvas = document.getElementById("sweep");
const g = canvas.getContext("2d");
const colour = (name) => getComputedStyle(document.documentElement).getPropertyValue(name).trim();
const C = { ground: "#17191b", road: "#222628", text: colour("--text"), soft: colour("--soft"), before: "#ffc43c", after: "#5a96ff" };

const ROAD = 300;                               // drawing units
const PHOTO_Y = 372;                            // where the car is when the photo is taken
const TRAVEL = 120;                             // how far it moves during the part of the turn that is shown
const FROM = -1.15, TO = 1.15;                  // beam angle: 0 is straight ahead, negative is left
const posts = [{ x: 195, y: 160 }, { x: 405, y: 160 }];
const WIDE = { w: 1180, h: 470, view: { x: 640, y: 74, w: 500, h: 250 }, text: 1 };        // what the camera sees goes on the right,
const NARROW = { w: 600, h: 960, view: { x: 50, y: 560, w: 500, h: 250 }, text: 1.35 };   // or underneath on a phone
let W, H, VIEW, TEXT;

const carY = (a) => PHOTO_Y - (a / (TO - FROM)) * TRAVEL;

// The beam angle at which it meets each post, with the car moving as the beam turns.
for (const p of posts) {
  let a = 0;
  for (let i = 0; i < 40; i++) a = Math.atan2(p.x - ROAD, carY(a) - p.y);
  p.angle = a;
  p.measured = { dx: p.x - ROAD, dy: carY(a) - p.y };                          // from the car, when the beam met it
  p.seen = (p.x - ROAD) / (PHOTO_Y - p.y);                                      // sideways place in the photo
  p.drawn = p.measured.dx / p.measured.dy;                                      // where the laser says it is
}
const viewX = (s) => VIEW.x + VIEW.w / 2 + s * 330;

function label(text, x, y, fill = C.soft, align = "center", size = 17, weight = 400) {
  g.font = `${weight} ${size * TEXT}px "Ubuntu Sans", Ubuntu, system-ui, sans-serif`;
  g.textAlign = align;
  g.fillStyle = fill;
  g.fillText(text, x, y);
}

/** Text over as many lines as it needs. A negative step stacks them upwards. */
function block(text, x, y, step, size, weight) {
  g.font = `${weight} ${size * TEXT}px "Ubuntu Sans", Ubuntu, system-ui, sans-serif`;
  const lines = [""];
  for (const word of text.split(" ")) {
    const longer = `${lines.at(-1)} ${word}`.trim();
    if (g.measureText(longer).width > VIEW.w) lines.push(word); else lines[lines.length - 1] = longer;
  }
  if (step < 0) lines.reverse();
  lines.forEach((line, i) => label(line, x, y + step * TEXT * i, C.text, "left", size, weight));
}

function car(y, alpha = 1) {
  g.globalAlpha = alpha;
  g.fillStyle = C.text;
  g.beginPath(); g.roundRect(ROAD - 21, y - 14, 42, 78, 11); g.fill();
  g.fillStyle = C.road;
  g.beginPath(); g.roundRect(ROAD - 15, y + 8, 30, 15, 4); g.fill();
  g.globalAlpha = 1;
}

function draw(t) {
  // 0..1 the beam turns; then a pause on the result
  const beam = FROM + (TO - FROM) * Math.min(t, 1);
  const y = carY(beam);
  const k = canvas.width / W;
  g.setTransform(k, 0, 0, k, 0, 0);
  g.clearRect(0, 0, W, H);

  g.fillStyle = C.road;
  g.fillRect(ROAD - 62, 0, 124, 470);
  g.strokeStyle = C.soft; g.globalAlpha = 0.35; g.lineWidth = 2; g.setLineDash([16, 18]);
  for (const x of [ROAD - 62, ROAD + 62]) { g.beginPath(); g.moveTo(x, 0); g.lineTo(x, 470); g.stroke(); }
  g.setLineDash([]); g.globalAlpha = 1;

  if (t < 1) {  // the beam, with a short tail
    const grd = g.createConicGradient(beam - Math.PI / 2 - 0.5, ROAD, y);
    grd.addColorStop(0, "transparent"); grd.addColorStop(0.5 / TAU, "rgb(243 241 236 / .22)"); grd.addColorStop(0.5 / TAU + 1e-4, "transparent");
    g.fillStyle = grd;
    g.beginPath(); g.moveTo(ROAD, y); g.arc(ROAD, y, 330, beam - Math.PI / 2 - 0.5, beam - Math.PI / 2); g.fill();
    g.strokeStyle = C.text; g.lineWidth = 2.5;
    g.beginPath(); g.moveTo(ROAD, y); g.lineTo(ROAD + 330 * Math.sin(beam), y - 330 * Math.cos(beam)); g.stroke();
  }
  car(y);

  posts.forEach((p, i) => {
    const colourOf = i ? C.after : C.before;
    const hit = beam >= p.angle || t >= 1;
    g.fillStyle = hit ? colourOf : C.soft;
    g.beginPath(); g.arc(p.x, p.y, 10, 0, TAU); g.fill();
    if (hit) label(i ? "measured after the photo" : "measured before the photo", p.x + (i ? 34 : -34) * TEXT, p.y - 24, colourOf, "center", 16, 600);
  });

  // The camera's picture
  const taken = beam >= 0 || t >= 1;
  g.fillStyle = C.ground;
  g.beginPath(); g.roundRect(VIEW.x, VIEW.y, VIEW.w, VIEW.h, 8); g.fill();
  if (!taken) label("no photo yet", VIEW.x + VIEW.w / 2, VIEW.y + VIEW.h / 2 + 6);
  block("What the camera sees, with the laser dots drawn on it", VIEW.x, VIEW.y - 18, -25, 18, 600);
  if (taken) {
    g.save(); g.beginPath(); g.roundRect(VIEW.x, VIEW.y, VIEW.w, VIEW.h, 8); g.clip();
    g.fillStyle = C.road;
    g.beginPath(); g.moveTo(VIEW.x + 60, VIEW.y + VIEW.h); g.lineTo(VIEW.x + VIEW.w / 2, VIEW.y + 120); g.lineTo(VIEW.x + VIEW.w - 60, VIEW.y + VIEW.h); g.fill();
    for (const p of posts) { g.fillStyle = "#8d9292"; g.fillRect(viewX(p.seen) - 11, VIEW.y + 42, 22, 168); }
    posts.forEach((p, i) => {
      if (beam < p.angle && t < 1) return;
      g.fillStyle = i ? C.after : C.before;
      for (let r = 0; r < 9; r++) for (let c = -1; c <= 1; c++) g.fillRect(viewX(p.drawn) + c * 8 - 2.5, VIEW.y + 56 + r * 17, 5, 5);
    });
    const flash = 1 - Math.min(1, Math.abs(beam) / 0.16);
    if (t < 1 && beam >= 0 && flash > 0) { g.globalAlpha = flash; g.fillStyle = "#fff"; g.fillRect(VIEW.x, VIEW.y, VIEW.w, VIEW.h); g.globalAlpha = 1; }
    g.restore();
  }
  block(t >= 1 ? "Both sets of dots land to the right of their posts, exactly as if the camera had been turned."
    : beam < 0 ? "The beam sweeps from left to right while the car drives on." : "The photo is taken as the beam points straight ahead.", VIEW.x, VIEW.y + VIEW.h + 34 * TEXT, 25, 18, 400);
}

function size() {
  ({ w: W, h: H, view: VIEW, text: TEXT } = canvas.clientWidth < 620 ? NARROW : WIDE);
  canvas.style.aspectRatio = `${W} / ${H}`;
  canvas.width = Math.round(canvas.clientWidth * Math.min(devicePixelRatio, 2));
  canvas.height = Math.round((canvas.width * H) / W);
}

const still = matchMedia("(prefers-reduced-motion: reduce)");
const TURN = 5200, HOLD = 3600;
let begun = null, visible = false;
function step(now) {
  if (!visible) { begun = null; return; }
  begun ??= now;
  draw(Math.min(((now - begun) % (TURN + HOLD)) / TURN, 1));
  requestAnimationFrame(step);
}
size();
draw(1);
addEventListener("resize", () => { size(); draw(1); });
new IntersectionObserver(([e]) => {
  const was = visible;
  visible = e.isIntersecting && !still.matches;
  if (visible && !was) requestAnimationFrame(step);
}, { threshold: 0.35 }).observe(canvas);
