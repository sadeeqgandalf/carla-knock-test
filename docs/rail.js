// Where the edge of a guardrail is, for a lidar whose lasers sit above the point its scan is measured from.
import { chart } from "./chart.js";
import { closeup } from "./closeup.js";

const $ = (id) => document.getElementById(id);
const [r, results] = await Promise.all(["rail", "results"].map((name) => fetch(`data/${name}.json`).then((a) => a.json())));
const figure = $("rail"), side = $("rail-side");

const SAYS = {
  hit: "The dots stay on the last ring that hit the rail, so they sit just under its edge.",
  origin: "Half-way to the next ring as seen from the scan's origin. Close to the car that line runs lower, not higher, and it takes the dots down into the rail.",
  laser: "Half-way to where the next beam really passed, followed from its own laser. The dots land on the edge.",
};

// ---- from the side, not to scale: distance to the right, height upwards
const LASER = [0, 1.6], SPOT = [0, 0.65], RAIL = 5, TOP = 0.8, HIT = 0.62, OVER = 2 * TOP - HIT;
const LANDS = LASER[1] / ((LASER[1] - OVER) / RAIL);                       // where the beam that passed over meets the ground
const SEEN = SPOT[1] * (1 - RAIL / LANDS);                                 // where a line from the measuring point to there crosses the rail
const AT = { hit: HIT, origin: (HIT + SEEN) / 2, laser: (HIT + OVER) / 2 };
let unit = 0;
chart(side, 460, (W, H) => {
  const X = (x) => 34 + (x / (LANDS + 0.4)) * (W - 44), Y = (y) => 24 + ((1.75 - y) / 1.75) * (H - 52);
  const line = (name, [x1, y1], [x2, y2]) => `<line class="${name}" x1="${X(x1)}" y1="${Y(y1)}" x2="${X(x2)}" y2="${Y(y2)}"/>`;
  const box = (name, x, w, y1, y2) => `<rect class="${name}" x="${X(x) - w / 2}" y="${Y(y1)}" width="${w}" height="${Y(y2) - Y(y1)}" rx="3"/>`;
  const text = (words, x, y, anchor = "start") => `<text x="${x}" y="${y}" text-anchor="${anchor}">${words}</text>`;
  unit = Y(0) - Y(1);
  side.innerHTML = line("land", [-0.8, 0], [LANDS + 0.4, 0]) + box("lidar", 0, 30, 1.75, 0.5) + box("post", RAIL, 8, 0.5, 0) + box("metal", RAIL, 13, TOP, 0.4) +
    line("beam", LASER, [RAIL, HIT]) + line("beam", LASER, [LANDS, 0]) + line("way origin", SPOT, [LANDS, 0]) + line("way laser", LASER, [LANDS, 0]) +
    `<circle class="laser" r="5" cx="${X(0)}" cy="${Y(LASER[1])}"/><circle class="spot" r="5" cx="${X(0)}" cy="${Y(SPOT[1])}"/>` +
    text("A laser", X(0) + 24, Y(LASER[1]) + 2) + text("The scan's", X(0) + 24, Y(0.32)) + text("origin", X(0) + 24, Y(0.32) + 18) +
    text("Guardrail", X(RAIL) + 14, Y(0.12)) + text("Grass behind it", X(LANDS + 0.4), Y(0) + 22, "end") +
    `<circle class="dot" r="8" cx="${X(RAIL)}" cy="${Y(HIT)}"/>`;
  mark(figure.dataset.at);
});

function mark(at) {
  side.querySelector(".dot").style.transform = `translate(0, ${(HIT - AT[at]) * unit}px)`;
}

$("rail-heights").textContent = `${r.heights[1]} or ${r.heights[0]} centimetres`;
if (results.lasers) {
  const { without, with: now } = results.lasers;
  $("rail-note").textContent = `Both heights come from the scans themselves: all points of one laser lie on a cone, and its tip gives the laser away. On the ${results.lasers.drives} real drives I tuned it on, following each beam from its own laser took the healthy checks that read as knocked from ${without.bad} to ${now.bad} of ${now.windows}.`;
}
closeup({ figure, svg: $("rail-photo"), buttons: [...$("rail-switch").children], picture: "data/rail.jpg", data: r, phone: "40 16 110 68", moved: (at) => { mark(at); $("rail-says").textContent = SAYS[at]; } });
