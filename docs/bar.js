// The third blind test, check by check, with a bar to move. data/checks.json comes from tools/summarise.py: how many pixels off the dots seemed to be, and whether the program would let that count.
const $ = (id) => document.getElementById(id), css = (name) => getComputedStyle(document.documentElement).getPropertyValue(name).trim();
const { roads, turned } = await fetch("data/checks.json").then((r) => r.json());
const canvas = $("checks"), input = $("bar"), END = 12, WHO = [["repaired", "Repaired rules", css("--good")], ["network", "Network", css("--speed")], ["both", "Both have to say so", css("--text")]];
const px = ([rules, network], v) => (v === "both" ? Math.min(rules, network) : v === "network" ? network : rules);

/** Every check of a road as the monitor would call it: "X" knocked, "." fine, "?" over the bar, but it can't tell. */
function calls(road, v, bar) {
  const call = ([off, counts]) => (off < bar ? "." : counts ? "X" : "?");
  return v === "both" ? road.repaired.map((q, i) => (call(q) === "X" && call(road.network[i]) === "X" ? "X" : ".")) : road[v].map(call);
}

/** How often the light goes on: two bad checks in a row switch it on, two good ones off. As AlarmState::update() in C++. */
function lights(row) {
  let on = false, bad = 0, good = 0, times = 0;
  for (const c of row) {
    if (c === "X") { bad++; good = 0; if (bad >= 2 && !on) { on = true; times++; } }
    if (c === ".") { good++; bad = 0; if (good >= 2) on = false; }
  }
  return times;
}

const alarms = (n) => `${n || "no"} false alarm${n === 1 ? "" : "s"}`;
function draw() {
  const W = Math.round(canvas.getBoundingClientRect().width);
  if (!W) return;
  const bar = +input.value, small = W < 620, row = 48, head = 34, panel = head + 2 * row + 34, H = 30 + WHO.length * panel - 26, sharp = devicePixelRatio || 1, x = (v) => 13 + (Math.min(v, END) / END) * (W - 26);
  canvas.width = W * sharp; canvas.height = H * sharp; canvas.style.height = `${H}px`;
  const g = canvas.getContext("2d"), soft = css("--soft"), text = css("--text"), wrong = css("--turn"), result = {};
  g.scale(sharp, sharp);
  const write = (words, at, y, colour, align = "left", weight = 400) => { g.font = `${weight} ${small ? 16 : 18}px "Ubuntu Sans", Ubuntu, system-ui, sans-serif`; g.textAlign = align; g.fillStyle = colour; g.fillText(words, at, y); };
  write(`the bar: ${bar} pixels`, Math.max(70, Math.min(W - 70, x(bar))), 16, text, "center", 600);
  WHO.forEach(([v, name, own], p) => {
    const top = 30 + p * panel, found = roads.map((r) => calls(r, v, bar)), times = found.reduce((s, q) => s + lights(q), 0), seen = Math.round((100 * turned.filter((q) => px(q, v) >= bar).length) / turned.length);
    result[v] = [times, seen];
    write(name, 0, top + 20, own, "left", 600);
    write(small ? `${times} false, ${seen} of 100 seen` : `${alarms(times)}, ${seen} of 100 turns noticed`, W, top + 20, text, "right", 600);
    let count = 0;
    const dot = (off, bad, y) => { g.fillStyle = bad ? wrong : soft; g.globalAlpha = bad ? 1 : 0.5; g.beginPath(); g.arc(x(off), y + 5 + ((++count * 0.6180339887) % 1) * (row - 10), bad ? 3.6 : 2.2, 0, 7); g.fill(); };
    for (const k of [0, 1]) { g.fillStyle = css("--raised"); g.fillRect(0, top + head + k * (row + 8), W, row); }
    roads.forEach((r, i) => found[i].forEach((c, j) => dot(px([r.repaired[j][0], r.network[j][0]], v), c === "X", top + head)));
    for (const q of turned) dot(px(q, v), px(q, v) < bar, top + head + row + 8);
    g.globalAlpha = 1;
    write("nothing wrong", W - 12, top + head + 30, soft, "right"); write(small ? "turned 0.5°" : "turned by half a degree", 12, top + head + row + 38, soft);
    g.fillStyle = text; g.fillRect(x(bar) - 1, top + head - 6, 2, 2 * row + 20);
  });
  canvas.setAttribute("aria-label", `Every check on the ${roads.length} roads, with the bar at ${bar} pixels. ` + WHO.map(([v, name]) => `${name}: ${alarms(result[v][0])}, ${result[v][1]} of 100 turns noticed.`).join(" "));
  const [rules, network, both] = WHO.map(([v]) => result[v]);
  $("bar-says").innerHTML = bar === 5 ? "<b>5 pixels: this is how they were tested.</b> One orange dot alone doesn't switch the light on, it takes two checks in a row. Grey dots right of the bar don't count: there the program itself said that it can't tell."
    : bar < 2 ? "<b>Now almost everything is an alarm.</b> It misses nothing, and nobody would ever look at that light again."
    : bar > 8 ? "<b>Perfect silence.</b> And hardly a turn gets noticed."
    : `<b>${bar} pixels.</b> The rules raise ${alarms(rules[0])} and notice ${rules[1]} of 100 turns. The network raises ${alarms(network[0])} and notices ${network[1]}. If both have to say so, it's ${alarms(both[0])} and ${both[1]} of 100.`;
}
input.addEventListener("input", draw);
new ResizeObserver(draw).observe(canvas.parentElement);
draw();
