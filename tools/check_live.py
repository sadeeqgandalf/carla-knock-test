#!/usr/bin/env python3
"""Does the network on the page say the same as PyTorch? docs/live-worker.js does every step again, in the browser.

    ./page.sh --no-open && uv run --with playwright python tools/check_live.py      (once before: playwright install chromium)

Asks the page's own worker about the knocks in docs/data/live.json, where net/live.py wrote down PyTorch's answers, and
then covers the lens. The file in the browser has 8-bit numbers, so expect a few hundredths of a degree.
"""
import json
import math
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

MOST_DEG = 0.1
office = json.loads((Path(__file__).resolve().parent.parent / "docs/data/live.json").read_text())["office"]
ASK = """async (knocks) => {
  const worker = new Worker("/live-worker.js", { type: "module" });
  const ask = (knock, covered) => new Promise((done) => { worker.onmessage = (e) => done(e.data); worker.onerror = (e) => done({ error: e.message || "the worker did not start" }); worker.postMessage({ knock, covered }); });
  const out = [];
  for (const k of knocks) { const r = await ask(k, false); out.push({ says: r.says, sure: r.sure, ms: r.ms, error: r.error }); }
  const r = await ask([0, 2, 0], true);
  return [out, { says: r.says, sure: r.sure }];
}"""

with sync_playwright() as p:
    browser = p.chromium.launch()
    page = browser.new_page()
    page.goto(f"http://127.0.0.1:{sys.argv[1] if len(sys.argv) > 1 else 8790}/data/live.json")
    answers, covered = page.evaluate(ASK, [o["knock"] for o in office])
    browser.close()
worst = 0.0
for o, r in zip(office, answers):
    if r.get("error"):
        raise SystemExit(r["error"])
    apart = math.dist(o["says"], r["says"])
    worst = max(worst, apart)
    print(f"knocked by {o['knock']}: PyTorch says {o['says']}, the browser {[round(x, 3) for x in r['says']]}. {apart:.3f} deg apart, {r['ms']:.0f} ms")
print(f"lens covered: give or take {[round(x, 1) for x in covered['sure']]} deg")
if worst > MOST_DEG or min(covered["sure"]) < 2:
    raise SystemExit("the browser and PyTorch disagree")
print(f"never more than {worst:.3f} deg apart")
