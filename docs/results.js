// Charts drawn from results.json, which tools/summarise.py writes from the result files.
import { chart } from "./chart.js";

const $ = (id) => document.getElementById(id);
const results = await fetch("data/results.json").then((r) => r.json());
const minus = (s) => String(s).replace("-", "−");
const add = (list, of) => list.reduce((sum, x) => sum + of(x), 0);
const inHundred = ([part, all]) => Math.round((100 * part) / all);
const hundred = (n, words) => `<figure><div class="hundred">${Array.from({ length: 100 }, (_, i) => `<i${i < n ? ' class="bad"' : ""}></i>`).join("")}</div><figcaption><b>${n} in 100</b>${words}</figcaption></figure>`;

// ---- the same streets at five speeds
{
  const { speeds, recorded, corrected, middle } = results.speed;
  chart($("speeds"), 350, (W, H, narrow) => {
    const L = narrow ? 46 : 74, R = narrow ? 34 : 150, T = 18, B = 40, end = speeds.at(-1);
    const X = (v) => L + (v / end) * (W - L - R), Y = (d) => T + ((0.05 - d) / 0.2) * (H - T - B);
    const path = (list) => list.map((d, i) => `${i ? "L" : "M"}${X(speeds[i])} ${Y(d)}`).join("");
    const bundle = (towns, mid, name, label, below) =>
      Object.values(towns).map((t) => `<path class="${name} town" d="${path(t)}"/>`).join("") + `<path class="${name}" d="${path(mid)}"/>` +
      mid.map((d, i) => `<circle class="${name}" r="${narrow ? 4.5 : 6}" cx="${X(speeds[i])}" cy="${Y(d)}"/>`).join("") +
      (narrow ? `<text class="${name} word" x="${W - R}" y="${Y(mid.at(-1)) + (below ? 32 : -16)}" text-anchor="end">${label}</text>` : `<text class="${name} word" x="${X(end) + 18}" y="${Y(mid.at(-1)) + 5}">${label}</text>`);
    $("speeds").innerHTML = [0, -0.1].map((d) => `<line class="${d ? "axis" : "zero"}" x1="${L}" x2="${W - R}" y1="${Y(d)}" y2="${Y(d)}"/><text x="${L - 12}" y="${Y(d) + 5}" text-anchor="end">${minus(d)}°</text>`).join("") +
      speeds.filter((v, i) => !narrow || i % 2 === 0).map((v) => `<text x="${X(v)}" y="${H - 10}" text-anchor="middle">${v ? `${v} km/h` : narrow ? "still" : "standing still"}</text>`).join("") +
      bundle(recorded, middle.recorded, "rec", "As recorded", true) + bundle(corrected, middle.corrected, "cor", "Corrected", false);
  });
  const last = (m) => Math.abs(m.at(-1)).toFixed(2);
  $("speeds-note").textContent = `Thin lines are the ${Object.keys(recorded).length} towns, thick ones the middle town. At ${speeds.at(-1)} km/h a perfectly mounted camera reads as turned by ${last(middle.recorded)}°. Moving each point to where it was at the moment of the photo brings that down to ${last(middle.corrected)}°. The slider at the top shows a bigger shift because it counts every dot. The monitor goes by what most outlines do, and most are far away, where the dots hardly move.`;
}

// ---- the top of a wall, enlarged
{
  const s = await fetch("data/stairs.json").then((r) => r.json());
  const dots = (list, name) => list.map(([x, y]) => `<circle class="${name}" r=".75" cx="${x}" cy="${y}"/>`).join("");
  const crop = matchMedia("(max-width: 760px)");  // a phone shows part of the wall, large enough to see
  const frame = () => $("stairs").setAttribute("viewBox", crop.matches ? "30 0 110 44" : `0 0 ${s.width} ${s.height}`);
  crop.addEventListener("change", frame);
  frame();
  $("stairs").innerHTML = `<image href="data/stairs.jpg" width="${s.width}" height="${s.height}" preserveAspectRatio="none"/>` + dots(s.hit, "hit") + dots(s.middle, "middle");
  const { towns, all } = results.walls, road = towns.find((w) => w.town === "Town04");
  $("walls-note").textContent = `Placing the edge half-way took the highway's reading from ${minus(road.hit.pitch.toFixed(2))}° of tilt to ${minus(road.boundary.pitch.toFixed(2))}°. Over all ${towns.length} towns, healthy checks that read as knocked fell from ${all.hit.bad} to ${all.boundary.bad} of ${all.hit.windows}. The monitor had this option all along, switched off: on real drives, where nobody knows the exact truth, it had looked slightly worse.`;
}

// ---- one hundred windows for each number of places
$("places").innerHTML = results.places.map((p) => hundred(inHundred([p.bad, p.windows]), p.places === 1 ? "one place: a parked car" : `${p.places} different places`)).join("");

// ---- knocks, night and rain in the simulator
if (results.knocks.length) {
  const by = Object.fromEntries(results.knocks.map((k) => [k.photos, k.new]));
  const knocked = [by["Knock0.5"], by["Knock1.0"]], metres = knocked.flatMap((k) => k.metres).sort((a, b) => a - b);
  const missed = add(knocked, (k) => k.towns - k.noticed - k.false), early = add(knocked, (k) => k.false);
  $("knocks-note").textContent = `In ${knocked[0].towns} towns I did this twice, with knocks of half a degree and of one degree in random directions. The alarm followed ${add(knocked, (k) => k.noticed)} times out of ${add(knocked, (k) => k.towns)}, typically ${metres[metres.length >> 1]} metres down the road.` +
    (early ? ` ${early === 1 ? "Once" : `${early} times`} it was already on by mistake.` : "") + (missed ? ` ${missed === 1 ? "Once" : `${missed} times`} it never came.` : "");
  const shots = [["ClearNoon", "noon", "Noon"], ["ClearNight", "night", "Night"], ["HardRainNoon", "rain", "Heavy rain"]];
  if (shots.every(([k]) => by[k])) {
    $("weather").innerHTML = shots.map(([k, file, label]) => `<figure><img src="data/${file}.jpg" alt="The same street: ${label.toLowerCase()}" loading="lazy"><figcaption><b>${label}</b>${by[k].false ? `False alarm in ${by[k].false} of ${by[k].towns} towns` : `No false alarm in ${by[k].towns} towns`}</figcaption></figure>`).join("");
    $("weather-note").hidden = false;
  }
}

// ---- the car that fell
if (results.falling) {
  const { along } = results.falling, SECOND = 0.1036, DOM = 157, low = along.reduce((a, b) => (b.height_m < a.height_m ? b : a)), deep = Math.round(-low.height_m), took = Math.round(low.photo * SECOND);
  chart($("fall"), 400, (W, H, narrow) => {
    const L = narrow ? 68 : 74, R = narrow ? 74 : 210, X = (photo) => L + ((photo * SECOND) / 45) * (W - L - R), Y = (m) => 20 + ((16 - m) / 206) * (H - 56);
    const path = (k) => along.map((r, i) => `${i ? "L" : "M"}${X(r.photo).toFixed(1)} ${Y(r[k]).toFixed(1)}`).join("");
    const mid = W - (narrow ? 30 : 96), one = (Y(-DOM) - Y(0)) / DOM, shape = (list) => `<polygon points="${list.map(([a, b]) => `${(mid + a * one).toFixed(1)},${(Y(-DOM) - b * one).toFixed(1)}`).join(" ")}"/>`;
    const spire = (s) => shape([[s * 4, 0], [s * 4, 98], [s * 13, DOM], [s * 22, 98], [s * 22, 0]]);      // Cologne Cathedral, 157 m high, standing in the hole
    $("fall").innerHTML = [0, -50, -100, -150].map((m) => `<line class="axis" x1="${L}" x2="${W}" y1="${Y(m)}" y2="${Y(m)}"/><text x="${L - 12}" y="${Y(m) + 5}" text-anchor="end">${minus(m)} m</text>`).join("") + [0, 15, 30, 45].map((s) => `<text x="${X(s / SECOND)}" y="${H - 8}" text-anchor="middle">${s} s</text>`).join("") +
      `<g class="dom">${spire(-1)}${spire(1)}${shape([[-24, 0], [-24, 44], [24, 44], [24, 0]])}</g><path class="gps" d="${path("height_m")}"/><path class="nose" d="${path("height_by_nose_m")}"/>` +
      `<text class="gps word" x="${X(150)}" y="${Y(-62)}">${narrow ? "by GPS" : "what the GPS unit says"}</text><text class="nose word" x="${X(150)}" y="${Y(3) + 28}">${narrow ? "by its nose" : "where its nose points"}</text>`;
  });
  $("fall-note").innerHTML = `${deep} metres down in ${took} seconds. Cologne Cathedral, the grey shape, would fit into that hole. The car's gyros feel which way its nose points, and by them the street is almost level. Between the houses the unit had lost most of its satellites, and in a column that I had never read it called its own position good to ${Math.round(Math.min(...along.map((r) => r.says_m)))} to ${Math.round(Math.max(...along.map((r) => r.says_m)))} metres.<br><br>A false speed downwards moves the dots up on the left and down on the right, and that looks just like a tilt. My first version was quiet here because it didn't take out the car's motion at all. Now the program goes by the nose, and this false alarm is gone. So is one of the two that the same version raised in the last test. I found this after all three tests, so their numbers stay as they are.`;
}

// ---- the two blind tests, drive by drive
const HEAD = { old: "Before", new: "Four fixes", final: "All six fixes" };
function strips(box, { drives, alarms, versions }) {
  const longest = Math.max(...drives.flatMap((d) => versions.map((v) => d[v].length)));
  const strip = (checks, v) => `<div class="v-${v}">${checks.length ? `<svg viewBox="0 0 ${17 * longest} 22">${checks.map(([time, deg, bad, on, unsure], i) =>
    `<rect class="${bad ? "bad" : unsure ? "unsure" : "ok"}${on ? " on" : ""}" x="${17 * i + 1}" y="3" width="13" height="16" rx="3"><title>${time.toFixed(1)} s: reads ${deg}°</title></rect>`).join("")}</svg>` : "<small>The car hardly moved, so no check</small>"}</div>`;
  box.style.setProperty("--versions", versions.length);
  box.classList.toggle("three", versions.length === 3);
  box.innerHTML = "<span></span>" + versions.map((v, i) => `<div class="score v-${v}"><strong>${HEAD[v]}</strong><span><b class="${i === 0 ? "false" : i === versions.length - 1 ? "" : "between"}">${alarms[v]}</b> of ${drives.length} with a false alarm</span></div>`).join("") +
    drives.map((d) => `<span>${+d.drive.slice(8, 10)} Sept, ${d.drive.slice(-4)}</span>${versions.map((v) => strip(d[v], v)).join("")}`).join("");
}
if (results.blind) strips($("drives"), results.blind);
if (results.blind2) {
  const { errors, fixed, knocks, alarms } = results.blind2, late = knocks.final["1"], delays = [...late.delay_s].sort((a, b) => a - b);
  strips($("drives-2"), results.blind2);
  $("still").textContent = ["none", "one", "two", "three", "four", "five"][alarms.final] ?? alarms.final;
  $("noticed").innerHTML = [["0.5", "half a degree"], ["1", "one degree"], ["3", "three degrees"]].map(([deg, words]) =>
    `<div><h4>Turned by ${words}</h4><div>${hundred(inHundred(errors.old[deg]), "before")}${hundred(inHundred(errors.final[deg]), "all six fixes")}</div></div>`).join("");
  $("noticed-note").textContent = `Turned by one degree half-way down the road instead, the camera set off the alarm on ${late.found === late.quiet ? `all ${late.quiet}` : `${late.found} of the ${late.quiet}`} drives that had been quiet` + (delays.length ? `, typically ${Math.round(delays[delays.length >> 1])} seconds later. ` : ". ") +
    `And its idea of how to turn the camera back is within 0.3° of the truth in ${inHundred(fixed.final)}% of checks after a one-degree knock. Before, that was ${inHundred(fixed.old)}%.`;
}
// a section whose results aren't in yet stays out of sight
for (const [id, there] of [["places", results.places.length], ["drives", results.blind], ["drives-2", results.blind2]]) $(id).closest("section").hidden = !there;
document.documentElement.dataset.ready = "";
