// The network that cheated, and the third blind test. Both from results.json, which tools/summarise.py writes.
import { chart } from "./chart.js";

const $ = (id) => document.getElementById(id);
const results = await fetch("data/results.json").then((r) => r.json());

// ---- what two networks read off a black photo
if (results.network) {
  const { black, cheat, runs } = results.network;
  for (const [id, run] of [["first", runs[0]], ["now", runs.at(-1)]]) {
    const { reads, says } = cheat[run]["black photo, dots turned"], share = reads["up or down"], sure = says < 2;
    $(`black-${id}-says`).innerHTML = (share < -2 ? `It goes <b>${-share.toFixed(0)}% the wrong way</b>` : `It reads <b>${share.toFixed(0)}% of the turn</b> off a black photo`) + `, and says give or take ${says.toFixed(sure ? 1 : 0)}°, the band. ` + (sure ? "It's fairly sure of that." : "That is a network's way of saying “no idea”.");
    chart($(`black-${id}`), 340, (W, H, narrow) => {
      const x = (v) => 58 + ((v + 3.6) / 7.2) * (W - 70), y = (v) => 10 + ((3.6 - Math.max(-3.6, Math.min(3.6, v))) / 7.2) * (H - 62), steps = Array.from({ length: 73 }, (_, k) => (k - 36) / 10), way = (v) => (v ? `${Math.abs(v)}° ${v > 0 ? "up" : "down"}` : "0°");
      const band = [[1, steps], [-1, steps.toReversed()]].flatMap(([side, line]) => line.map((v) => `${x(v).toFixed(1)},${y((share / 100) * v + side * says).toFixed(1)}`)).join(" ");
      $(`black-${id}`).innerHTML = `<polygon class="${id}" points="${band}"/>` + [-3, 0, 3].map((v) => `<line class="axis" x1="58" x2="${W - 12}" y1="${y(v)}" y2="${y(v)}"/><text x="50" y="${y(v) + 5}" text-anchor="end">${v ? `${Math.abs(v)}°` : "0°"}</text><text x="${x(v)}" y="${H - 28}" text-anchor="middle">${way(v)}</text>`).join("") +
        `<line class="knew" x1="${x(-3.4)}" y1="${y(-3.4)}" x2="${x(3.4)}" y2="${y(3.4)}"/><text x="${x(2.2) - 12}" y="${y(2.2)}" text-anchor="end">if it knew</text>` +
        black[run].map(([t, s]) => `<circle class="${id}" cx="${x(t).toFixed(1)}" cy="${y(Math.max(-3.5, Math.min(3.5, s))).toFixed(1)}" r="2.6"/>`).join("") + `<text x="${(46 + W) / 2}" y="${H - 6}" text-anchor="middle">${narrow ? "the true turn" : "how far the dots were really turned"}</text>`;
    });
  }
}

// ---- four versions on the same nineteen roads
const NAME = { old: "First version", final: "Six fixes", repaired: "Repaired rules", network: "Network" };
function versus(svg, versions, value, end, ticks, tick, say) {
  const row = 58;
  chart(svg, versions.length * row + 34, (W, H, narrow) => {
    const L = narrow ? 10 : 150, R = 62, X = (v) => L + (Math.min(v, end) / end) * (W - L - R), foot = versions.length * row;
    svg.innerHTML = ticks.map((t) => `<line class="axis" x1="${X(t)}" x2="${X(t)}" y1="0" y2="${foot}"/><text x="${X(t)}" y="${foot + 22}" text-anchor="middle">${tick(t)}</text>`).join("") +
      versions.map((v, i) => { const [m, a, b] = value(v), y = i * row + (narrow ? 40 : row / 2);
        return `<g class="v-${v}"><text class="who" x="0" y="${narrow ? y - 18 : y + 6}">${NAME[v]}</text><line class="range" x1="${X(a)}" x2="${X(b)}" y1="${y}" y2="${y}"/><circle cx="${X(m)}" cy="${y}" r="9"/><text class="who" x="${W}" y="${y + 6}" text-anchor="end">${say(m)}</text></g>`; }).join("");
  }, 1);
}
const last = results.blind3 ?? (new URLSearchParams(location.search).has("rehearsal") ? results.rehearsal : null);   // ?rehearsal shows the dress rehearsal, for building this chart
if (last) {
  $("third").hidden = false;
  const { versions } = last, false_ = (v) => { const o = last[v].alarms["2"]; return [o.rate, o.low, o.high]; }, half = (v) => { const o = last[v].half_that_matters; return [o.part / o.whole, o.low, o.high]; };
  const most = Math.max(...versions.map((v) => false_(v)[2])), step = [0.5, 1, 2, 5, 10, 20].find((s) => most / s <= 5) ?? 50, end = Math.ceil(most / step) * step, watch = Math.round(last.network.alarms["2"].minutes);
  $("third-lead").textContent = `Rules or network? I froze both and let all four versions drive every long KITTI road that was left: ${last.drives.length} roads, ${Math.round(last.minutes)} minutes. The bars show how sure these numbers are. A short bar needs many minutes.`;
  versus($("third-false"), versions, false_, end, Array.from({ length: Math.round(end / step) + 1 }, (_, k) => k * step), (t) => `${t}`, (m) => m.toFixed(1));
  versus($("third-half"), versions, half, 1, [0, 0.25, 0.5, 0.75, 1], (t) => `${100 * t}%`, (m) => `${(100 * m).toFixed(0)}%`);
  $("third-note").textContent = `False alarms are counted in ten minutes on watch. A parked car makes no checks, so the network was on watch for ${watch} minutes. For the second chart the camera is turned by half a degree in a random direction, so that the average dot misses by 5 pixels or more. A turn that is mostly tilt moves the dots less, and hurts nobody. The bars are 95% ranges, found by drawing whole roads at random again and again, or wider if so few cases don't allow more.`
    + (last.again ? ` The network on this page is a newer file, which gives the same answers on older processors too. On the same roads it raises ${last.again.alarms[1]} false alarms instead of ${last.again.alarms[0]}, because two checks moved just past the bar.` : "");
  const { wrong, together, checks } = last.moved ?? {};
  if (checks) $("third-apart").textContent = `Of ${checks.toLocaleString("en")} checks with nothing wrong, the rules got ${wrong.repaired} wrong and the network ${wrong.network}, and ${together ? `${together} were the same` : "not one was the same check"}. On the motorway everything runs along the road, so nothing tells the rules that the camera has turned sideways. The network got every check there right. Between the hedges it was the other way round. So next I'd let both vote. I only saw this after reading the results, so new roads have to show whether it helps.`;
}
