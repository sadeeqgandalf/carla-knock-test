// The two films from the simulator, and the 25 scenes that vote.
import { chart } from "./chart.js";

const $ = (id) => document.getElementById(id);
const json = (name) => fetch(`data/${name}`).then((r) => r.json());
const calm = matchMedia("(prefers-reduced-motion: reduce)");

/** Play while in view, unless the visitor paused it or prefers less motion. */
function run(video, button, onFrame) {
  let wanted = !calm.matches, inView = false;
  const sync = () => {
    if (wanted && inView) video.play().catch(() => {}); else video.pause();
    button.textContent = wanted ? "Pause" : "Play";
  };
  button.onclick = () => { wanted = !wanted; sync(); };
  new IntersectionObserver(([e]) => { inView = e.isIntersecting; sync(); }, { threshold: 0.25 }).observe(button.closest("figure"));
  const paint = () => { onFrame(); requestAnimationFrame(paint); };
  video.addEventListener("loadeddata", () => requestAnimationFrame(paint), { once: true });
  if (video.readyState >= 2) requestAnimationFrame(paint);
  sync();
}

// ---- drag to compare. The film holds both versions, one above the other, so they can never drift apart.
{
  const video = $("speed-film"), canvas = $("speed-view"), slider = $("speed-split"), g = canvas.getContext("2d");
  run(video, $("speed-play"), () => {
    const w = video.videoWidth, h = video.videoHeight / 2, x = Math.round((slider.value / 100) * w);
    if (canvas.width !== w) { canvas.width = w; canvas.height = h; }
    if (x > 0) g.drawImage(video, 0, 0, x, h, 0, 0, x, h);
    if (x < w) g.drawImage(video, x, h, w - x, h, x, 0, w - x, h);
    canvas.parentElement.style.setProperty("--x", `${slider.value}%`);
  });
}

// ---- the knock, with what the monitor reads at each moment
{
  const story = await json("knock.json");
  const video = $("knock-film"), svg = $("knock-line");
  const L = 46, R = 14, T = 16, B = 34, top = Math.max(1.4, ...story.checks.map((c) => c.deg + 0.15));
  let X, dots, now;
  chart(svg, 230, (W, H, narrow) => {
    X = (s) => L + (s / story.seconds) * (W - L - R);
    const Y = (d) => H - B - (d / top) * (H - T - B);
    svg.innerHTML =
      `<rect class="alarm" x="${X(story.alarm)}" y="${T}" width="${X(story.seconds) - X(story.alarm)}" height="${H - T - B}"/>` +
      [0, 0.5, 1].map((d) => `<line class="axis" x1="${L}" x2="${W - R}" y1="${Y(d)}" y2="${Y(d)}"/><text x="${L - 10}" y="${Y(d) + 5}" text-anchor="end">${d}°</text>`).join("") +
      `<line class="limit" x1="${L}" x2="${W - R}" y1="${Y(0.4)}" y2="${Y(0.4)}"/>` +
      `<line class="hit" x1="${X(story.knock)}" x2="${X(story.knock)}" y1="${T}" y2="${H - B}"/><text class="word" x="${X(story.knock) - 10}" y="${T + 14}" text-anchor="end">camera knocked</text>` +
      `<text class="word" x="${X(story.alarm) + 10}" y="${T + 14}">alarm</text>` +
      [0, 5, 10, 15, 20].filter((s) => s <= story.seconds).map((s) => `<text x="${X(s)}" y="${H - 8}" text-anchor="middle">${s} s</text>`).join("") +
      story.checks.map((c) => `<circle r="${narrow ? 4 : 6}" class="${c.deg >= 0.4 ? "bad" : "ok"}" cx="${X(c.s)}" cy="${Y(c.deg)}"/>`).join("") + `<line class="now" y1="${T}" y2="${H - B}"/>`;
    dots = [...svg.querySelectorAll("circle")]; now = svg.querySelector(".now");
  });
  const state = $("knock-state");
  run(video, $("knock-play"), () => {
    const s = video.currentTime;
    now.setAttribute("x1", X(s)); now.setAttribute("x2", X(s));
    dots.forEach((d, i) => d.classList.toggle("later", story.checks[i].s > s));
    const alarm = s >= story.alarm, knocked = s >= story.knock;
    state.className = alarm ? "on" : "";
    state.textContent = alarm ? "Alarm: the camera has moved" : knocked ? "Knocked. The monitor doesn't know yet" : "Lined up";
  });
}

// ---- 25 scenes vote
{
  const votes = await json("votes.json");
  for (const side of ["false", "real"]) {
    const v = votes[side];
    const yes = v.gains.filter((x) => x > 0).length;
    $(`votes-${side}`).innerHTML = v.gains.map((x, i) => `<i class="${x > 0 ? "yes" : "no"}" style="background-position:${(i % 5) * 25}% ${Math.floor(i / 5) * 25}%"></i>`).join("");
    $(`votes-${side}-count`).textContent = `${yes} of ${v.gains.length} scenes agree`;
    $(`votes-${side}-deg`).textContent = `${v.reads.toFixed(2)}°`;
  }
}
