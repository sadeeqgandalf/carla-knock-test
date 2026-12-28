#!/usr/bin/env python3
"""Turn the result files into every number the project reports, so that none is typed by hand.

    tools/summarise.py

Reads the CSV files in results/. Writes docs/data/results.json (the page), results/README.md (every table), and
the marked sections of the README, engineering notes, experiment reports and demo page.
"""
import csv
import json
import math
import random
import re
from pathlib import Path
from statistics import median

import numpy

ROOT = Path(__file__).resolve().parent.parent
RESULTS = ROOT / "results"
CARLA, DEV, BLIND = RESULTS / "carla", RESULTS / "dev", RESULTS / "blind"
SETTINGS, FINAL = ROOT / "knock/new_settings.txt", ROOT / "knock/final_settings.txt"
ALARM = 0.4  # degrees; a reading this large counts as a bad check
TOWNS = ["Town01", "Town02", "Town03", "Town04", "Town05"]
SPEEDS = [0, 30, 60, 90, 120]
VERSIONS = ("old", "new")
LABEL = {"old": "before", "new": "four fixes", "final": "all six fixes", "repaired": "repaired rules", "network": "network"}
# The two blind tests, each on drives the monitor had never seen when its settings were frozen.
FIRST = {"folder": BLIND, "drives": "blind_drives.txt", "versions": VERSIONS}
SECOND = {"folder": RESULTS / "blind2", "drives": "blind_drives_2.txt", "versions": ("old", "new", "final")}
# Four versions, counted in minutes on watch, every number with a range. Planned in knock/third_test.md, rehearsed on the drives of the second test.
THIRD = {"folder": RESULTS / "blind3", "drives": "blind_drives_3.txt", "versions": ("old", "final", "repaired", "network")}
REHEARSAL = {**THIRD, "folder": RESULTS / "rehearsal", "drives": "blind_drives_2.txt"}
# The same roads once more, after the test, with the network's file as it is in this repository: its weights use 7 of their 8 bits.
AGAIN = {**THIRD, "folder": RESULTS / "blind3_again", "versions": ("network",)}
# The three times the network practised. The last one drives the car.
RUNS = {"first": "1. the dots turned", "second": "2. the photo turned", "third": "3. and practice like the job"}
CHECK_S, HOPS, WINDOW = 1.5, 5, 25  # one check is 5 scenes, 3 frames apart, at 10 frames a second. It looks at the last 25, so 5 checks in a row share scenes


# ---- reading

def rows(path):
    if not Path(path).exists():
        return []
    return [{k: (v if k == "health" else float(v)) for k, v in r.items()} for r in csv.DictReader(open(path))]


def setting(file, name, otherwise):
    words = Path(file).read_text().split()
    return words[words.index(name) + 1] if name in words else otherwise


def cut_off(file):
    return float(setting(file, "--min-agreement", 0))


def bad(r, agreement=0):
    """Does this window count against the camera? The monitor's own verdict, or the same rule for files from before it was written down."""
    if agreement and "exceeds" in r:
        return r["exceeds"] > 0
    return r["estimate_deg"] >= ALARM and (agreement == 0 or r["agree_t"] >= agreement)


def alarmed(r):
    return r["health"] == "drifted"


# ---- writing

def percent(part, whole):
    return "n/a" if not whole else f"{100 * part / whole:.0f}%"


def count(items, test):
    return sum(map(test, items))


def of(part, whole):
    return f"{part} of {whole} ({percent(part, whole)})"


def degrees(x, digits=2):
    return f"{x:+.{digits}f}°".replace("-", "−") if round(x, digits) else f"{0:.{digits}f}°"


def table(head, lines):
    return "\n".join(["| " + " | ".join(head) + " |", "|" + "---|" * len(head), *("| " + " | ".join(map(str, l)) + " |" for l in lines)]) + "\n"


# ---- how sure

def crossing(goes_down, target, low, high):
    """Where a falling function passes the target."""
    for _ in range(60):
        middle = (low + high) / 2
        low, high = (middle, high) if goes_down(middle) > target else (low, middle)
    return (low + high) / 2


def poisson_range(n):
    """The averages for which seeing n rare events, or something more extreme, is not a 1 in 40 surprise either way."""
    at_most = lambda k, mean: sum(math.exp(i * math.log(mean) - mean - math.lgamma(i + 1)) for i in range(k + 1))
    return (0.0 if n == 0 else crossing(lambda m: at_most(n - 1, m), 0.975, 1e-9, n + 1)), crossing(lambda m: at_most(n, m), 0.025, 1e-9, 4 * n + 20)


def exact_range(k, n):
    """The same for k out of n separate tries."""
    def at_most(j, p):
        return sum(math.exp(math.lgamma(n + 1) - math.lgamma(i + 1) - math.lgamma(n - i + 1) + i * math.log(p) + (n - i) * math.log1p(-p)) for i in range(j + 1))
    return (0.0 if k == 0 else crossing(lambda p: at_most(k - 1, p), 0.975, 1e-12, 1 - 1e-12)), (1.0 if k == n else crossing(lambda p: at_most(k, p), 0.025, 1e-12, 1 - 1e-12))


def drawn(drives, value, rounds=4000):
    """Draw as many drives as there are, at random and with repeats, again and again. Where does the value land in 95 of 100 draws?
    Whole drives, because neighbouring checks see mostly the same scenes."""
    dice = random.Random(1)
    out = sorted(v for _ in range(rounds) if (v := value(dice.choices(drives, k=len(drives)))) is not None)
    return (out[int(0.025 * len(out))], out[int(0.975 * len(out))]) if out else (0.0, 1.0)


def ratio(pairs):
    whole = sum(w for _, w in pairs)
    return sum(p for p, _ in pairs) / whole if whole else None


def share(pairs, sharing=1):
    """How many out of how many, over all drives, and the 95% range: the wider one of drawing whole drives and of the exact range
    for separate tries. `sharing` checks in a row see some of the same scenes and count as one try."""
    part, whole = sum(p for p, _ in pairs), sum(w for _, w in pairs)
    if not whole:
        return None
    few, tries = min(part, whole - part), max(1, whole // sharing)
    low, high = exact_range(min(tries, math.ceil(few / sharing)), tries)
    low, high = (low, high) if part <= whole - part else (1 - high, 1 - low)
    a, b = drawn(pairs, ratio)
    return {"part": part, "whole": whole, "low": min(low, a), "high": max(high, b)}


def rate(pairs, per):
    """Rare events for each `per` minutes: pairs of (events, minutes). The wider one of drawing whole drives and of the Poisson range."""
    events, minutes = sum(e for e, _ in pairs), sum(m for _, m in pairs)
    low, high = (per * m / minutes for m in poisson_range(events))
    a, b = drawn(pairs, ratio)
    return {"events": events, "minutes": round(minutes, 1), "rate": per * events / minutes, "low": min(low, per * a), "high": max(high, per * b)}


def apart(a, b, per=1):
    """Two versions on the same drives: how much more often does it happen in a than in b? The difference and its 95% range, from drawing
    whole drives, for both at once.

    That alone is too bold when only a few drives differ: false alarms on four roads against none would look clear. So there is a second hurdle.
    Let a coin decide on every drive which of the two versions gets which result. How often is the difference then at least as large? If that
    happens in 1 of 20 cases or more, it may be luck, and zero belongs in the range. One coin for each drive, not for each alarm, because a bad
    road gives several alarms at once."""
    def value(both):
        x, y = ratio([p for p, _ in both]), ratio([q for _, q in both])
        return None if x is None or y is None else per * (x - y)
    both = list(zip(a, b))
    low, high = drawn(both, value)
    whole = [sum(w for _, w in x) for x in (a, b)]
    gap = numpy.array([g for (p, _), (q, _) in both if (g := p / whole[0] - q / whole[1])])        # what every drive adds to the difference
    coins = 1.0 - 2 * ((numpy.arange(2 ** max(0, len(gap) - 1))[:, None] >> numpy.arange(len(gap))) & 1)   # every way they can fall. Turning over all of them changes nothing
    luck = float((abs(coins @ gap) >= abs(gap.sum()) - 1e-9 * abs(gap).sum()).mean()) if len(gap) else 1.0
    if luck >= 0.05:
        low, high = min(low, 0.0), max(high, 0.0)
    return {"more": value(both), "low": low, "high": high, "luck": round(luck, 4)}


# ---- the simulator

def speeds():
    """Median sideways reading for every town and speed. Nothing is wrong with the camera, so it should be zero."""
    out = {"speeds": SPEEDS}
    for sweep, name in (("off", "recorded"), ("cw", "corrected")):
        out[name] = {}
        for t in TOWNS:
            runs = [rows(CARLA / f"speed/{t}_{v:03d}_{sweep}.csv") for v in SPEEDS]
            if all(runs):
                out[name][t] = [round(median(r["cor_ry"] for r in q), 4) for q in runs]
    out["middle"] = {name: [round(median(t[i] for t in out[name].values()), 4) for i in range(len(SPEEDS))] for name in ("recorded", "corrected")}
    head = ["", *(f"{v} km/h" for v in SPEEDS)]
    lines = [[f"{t}, {name}", *(degrees(d, 3) for d in out[name][t])] for t in TOWNS for name in ("recorded", "corrected") if t in out[name]]
    lines += [[f"**middle town, {name}**", *(degrees(d, 3) for d in out["middle"][name])] for name in ("recorded", "corrected")]
    return out, table(head, lines)


def places():
    """How often a healthy camera reads as knocked, by the number of different places in the window."""
    out, counts = [], (1, 3, 5, 10, 25)
    if not all((CARLA / f"parked/{t}_{n:02d}.csv").exists() for t in TOWNS for n in counts):
        return [], ""
    for n in counts:
        q = [r for t in TOWNS for r in rows(CARLA / f"parked/{t}_{n:02d}.csv")]
        out.append({"places": n, "windows": len(q), "bad": count(q, bad)})
    return out, table(["different places in the window", "healthy windows misread as knocked"],
                      [[f"{o['places']}{' (a parked car)' if o['places'] == 1 else ''}", of(o["bad"], o["windows"])] for o in out])


def walls():
    """The outline on the last beam that hit, or half-way to the one that missed: what a healthy camera reads."""
    out, total = [], {"hit": [], "boundary": []}
    for t in TOWNS:
        q = {p: rows(CARLA / f"place/{t}_{p}.csv") for p in total}
        if not all(q.values()):
            continue
        one = {"town": t}
        for p, s in q.items():
            total[p] += s
            healthy = [r for r in s if r["injected_deg"] == 0]
            one[p] = {"pitch": round(median(r["cor_rx"] for r in healthy), 3), "reads": round(median(r["estimate_deg"] for r in healthy), 3), "bad": count(healthy, bad), "windows": len(healthy)}
        out.append(one)
    lines = [[o["town"], degrees(o["hit"]["pitch"]), degrees(o["boundary"]["pitch"]), of(o["hit"]["bad"], o["hit"]["windows"]), of(o["boundary"]["bad"], o["boundary"]["windows"])] for o in out]
    every = {}
    for p, q in total.items():
        healthy, hurt = [r for r in q if r["injected_deg"] == 0], [r for r in q if r["injected_deg"] > 0]
        every[p] = {"bad": count(healthy, bad), "windows": len(healthy), "flagged": count(hurt, bad), "hurt": len(hurt), "reads": round(median(r["estimate_deg"] for r in healthy), 3)}
    lines.append(["**all**", "", "", *(of(every[p]["bad"], every[p]["windows"]) for p in total)])
    return {"towns": out, "all": every}, table(["", "tilt read, last hit", "tilt read, half-way", "healthy windows misread, last hit", "half-way"], lines)


def agreement(cut, place):
    """How strongly the scenes back a reading of 0.4 degrees or more, for healthy and for knocked cameras."""
    sim = [r for t in TOWNS for r in rows(CARLA / f"place/{t}_{place}.csv")]
    real = [r for f in sorted(DEV.glob(f"{place}_*.csv")) for r in rows(f)]
    healthy, hurt = [r for r in sim if r["injected_deg"] == 0], [r for r in sim if r["injected_deg"] > 0]
    out = {"cut": cut, "healthy": [round(r["agree_t"], 1) for r in healthy if bad(r)], "hurt": [round(r["agree_t"], 1) for r in hurt if bad(r)], "healthy_windows": len(healthy), "hurt_windows": len(hurt),
           "healthy_kept": count(healthy, lambda r: bad(r, cut)), "hurt_kept": count(hurt, lambda r: bad(r, cut))}
    lines = [[name, of(count(q, bad), len(q)), of(count(q, lambda r: bad(r, cut)), len(q))] for name, q in (
        ("simulator, nothing wrong", healthy), ("simulator, 0.5° added", [r for r in hurt if r["injected_deg"] == 0.5]), ("simulator, 0.75° or 1° added", [r for r in hurt if r["injected_deg"] > 0.5]),
        ("real development drives, nothing wrong", [r for r in real if r["injected_deg"] == 0]), ("real development drives, 0.5° to 1° added", [r for r in real if r["injected_deg"] > 0])) if q]
    return out, table(["windows", "flagged without the vote", f"flagged with it (cut-off {cut:g})"], lines)


PHOTOS = {"ClearNoon": "clear noon, nothing wrong", "Knock0.5": "camera turned by 0.5° half-way", "Knock1.0": "camera turned by 1° half-way", "ClearNight": "night, nothing wrong", "HardRainNoon": "heavy rain, nothing wrong"}
KNOCK_FROM, SPACING = 120, 4  # the frame the camera is turned at, and metres between frames


def knocks():
    """The simulated camera itself turned after 480 m. Does the alarm follow, and is there one without a knock?"""
    out, lines = [], []
    there = [v for v in SECOND["versions"] if all((CARLA / f"photos/{v}_{t}_{kind}.csv").exists() for t in TOWNS for kind in PHOTOS)]
    if "new" not in there:
        return [], ""
    for kind, label in PHOTOS.items():
        one = {"photos": kind}
        for v in there:
            runs = [q for t in TOWNS if (q := rows(CARLA / f"photos/{v}_{t}_{kind}.csv"))]
            knock = KNOCK_FROM if kind.startswith("Knock") else 10 ** 9
            first = [next((int(r["last_frame"]) for r in q if alarmed(r)), None) for q in runs]
            one[v] = {"towns": len(runs), "false": sum(f is not None and f < knock for f in first), "noticed": sum(f is not None and f >= knock for f in first) if knock < 10 ** 9 else None,
                      "metres": sorted(SPACING * (f - knock) for f in first if f is not None and f >= knock), "bad": sum(count(q, lambda r: r["exceeds"] > 0 and r["last_frame"] < knock) for q in runs),
                      "checks": sum(count(q, lambda r: r["last_frame"] < knock) for q in runs)}
        out.append(one)
        for v in there:
            o = one[v]
            found = "no knock to find" if o["noticed"] is None else f"{o['noticed']} of {o['towns']}" + (f", after {median(o['metres']):.0f} m ({o['metres'][0]} to {o['metres'][-1]})" if o["metres"] else "")
            lines.append([label, LABEL[v], f"{o['false']} of {o['towns']}", of(o["bad"], o["checks"]), found])
    return out, table(["street", "monitor", "towns with a false alarm", "healthy checks misread", "knock found"], lines)


# ---- the blind test

def blind(test):
    """One blind test: every version of the monitor on the same drives, healthy, with errors added, and knocked half-way."""
    folder, versions = test["folder"], test["versions"]
    listed = ROOT / "knock" / test["drives"]
    drives = listed.read_text().split() if listed.exists() else []
    if not drives or not all((folder / f"{versions[-1]}_knock1_{d}.csv").exists() for d in drives):
        return None, ("", "")  # all or nothing: no peeking at half a test
    cut = {v: 0 if v == "old" else cut_off(folder / f"{v}_settings.txt") for v in versions}
    frames = json.loads((folder / "frames.json").read_text())
    out = {"versions": versions, "drives": [], "errors": {}, "knocks": {}, "alarms": {}, "checks": {}, "fixed": {}}
    for d in drives:
        one = {"drive": d}
        for v in versions:
            one[v] = [[r["time_s"], round(r["error_deg"], 2), int(r["exceeds"]), int(alarmed(r)), int(r["unsure"])] for r in rows(folder / f"{v}_{d}.csv")]
        out["drives"].append(one)
    for v in versions:
        every = [c for o in out["drives"] for c in o[v]]
        out["alarms"][v] = sum(any(c[3] for c in o[v]) for o in out["drives"])
        out["checks"][v] = [sum(c[2] for c in every), len(every)]
        q = [r for d in drives for r in rows(folder / f"{v}_errors_{d}.csv")]
        added = {deg: [r for r in q if r["injected_deg"] == deg] for deg in (0, 0.5, 0.75, 1, 3)}  # 3 in the second test only
        out["errors"][v] = {str(deg): [count(s, lambda r: bad(r, cut[v])), len(s)] for deg, s in added.items()}
        out["fixed"][v] = [count(added[1], lambda r: r["residual_deg"] <= 0.3), len(added[1])]
        out["knocks"][v] = {}
        for deg in ("0.5", "1"):
            k = {"already_on": 0, "quiet": 0, "found": 0, "could_fill": 0, "found_of_those": 0, "delay_s": []}
            for d, one in zip(drives, out["drives"]):
                q = rows(folder / f"{v}_knock{deg}_{d}.csv")
                if not any(r["knocked"] for r in q):
                    continue  # no check after the knock: the drive ends, or the car stops, too soon
                if any(c[3] for c in one[v]):
                    k["already_on"] += 1  # it raises a false alarm on this drive anyway, so noticing the knock means nothing
                    continue
                middle = frames[d] // 2
                first = next((r for r in q if alarmed(r)), None)
                filled = any(r["first_frame"] >= middle for r in q)  # some check sees only scenes from after the knock
                k["quiet"] += 1
                k["could_fill"] += filled
                if first:
                    k["found"] += 1
                    k["found_of_those"] += filled
                    k["delay_s"].append(round(first["time_s"] - middle / 10, 1))  # ten frames a second
            out["knocks"][v][deg] = k

    pair = lambda f: [f(v) for v in versions]
    lines = [["Nothing is wrong. **Does the alarm go off?**", *pair(lambda v: f"**on {out['alarms'][v]} of {len(drives)} drives**")],
             ["Nothing is wrong. Checks that read as knocked", *pair(lambda v: of(*out["checks"][v]))]]
    for deg in ("0.5", "0.75", "1", "3"):
        if out["errors"][versions[0]][deg][1]:
            lines.append([f"The camera is {deg}° out. Checks that notice", *pair(lambda v: of(*out["errors"][v][deg]))])
    lines.append(["The camera is 1° out. Checks that correct it to within 0.3°", *pair(lambda v: of(*out["fixed"][v]))])

    def followed(k):
        return f"{k['found']} of {k['quiet']}" + (f", {median(k['delay_s']):.1f} s later" if k["delay_s"] else "")
    for deg in ("0.5", "1"):
        lines.append([f"Knocked by {deg}° half-way down a drive without a false alarm. Does the alarm follow?", *pair(lambda v: followed(out["knocks"][v][deg]))])
    lines.append(["Both together, counting only drives that go on long enough for 25 scenes after the knock", *pair(lambda v: f"{sum(k['found_of_those'] for k in out['knocks'][v].values())} of {sum(k['could_fill'] for k in out['knocks'][v].values())}")])
    head = [LABEL[v] for v in versions]
    cell = lambda c: "no check: the car hardly moved" if not c else f"{'**false alarm**' if any(x[3] for x in c) else 'quiet'}, {sum(x[2] for x in c)} of {len(c)} checks bad"
    return out, (table(["", *head], lines), table(["drive", *head], [[o["drive"].replace("_drive_", " "), *(cell(o[v]) for v in versions)] for o in out["drives"]]))


DIRECTIONS = {"left": (0, 2, 0), "right": (0, -2, 0), "up": (-2, 0, 0), "down": (2, 0, 0), "tilted": (0, 0, 2)}   # turns of the camera itself, as in cdm monitor --knock


def lights(checks, in_a_row=2, clear=2):
    """Replay the rule for the alarm on the verdicts: the numbers of the checks at which the light goes on, and whether it is on at each."""
    bad_ones, good_ones, on, starts, states = 0, 0, False, [], []
    for i, r in enumerate(checks):
        if r.get("unsure", 0) > 0:
            states.append(on)
            continue
        bad_ones, good_ones = (bad_ones + 1, 0) if r["exceeds"] > 0 else (0, good_ones + 1)
        if bad_ones >= in_a_row and not on:
            on = True
            starts.append(i)
        if good_ones >= clear:
            on = False
        states.append(on)
    return starts, states


def dots_off(turn, lens):
    """How far a turn moves the average dot on the photo, in pixels. The same rule as dots_off_px() in C++."""
    w = [math.radians(x) for x in turn]
    a = math.sqrt(sum(x * x for x in w)) or 1e-12
    s, c = math.sin(a) / a, (1 - math.cos(a)) / a ** 2
    W = [[0, -w[2], w[1]], [w[2], 0, -w[0]], [-w[1], w[0], 0]]
    R = [[(i == j) + s * W[i][j] + c * sum(W[i][k] * W[k][j] for k in range(3)) for j in range(3)] for i in range(3)]
    total = 0.0
    for i in range(24):
        for j in range(8):
            d = [((i + 0.5) / 24 * lens["width"] - lens["cx"]) / lens["f"], ((j + 0.5) / 8 * lens["height"] - lens["cy"]) / lens["f"], 1]
            p = [sum(R[r][k] * d[k] for k in range(3)) for r in range(3)]
            total += (lens["f"] * (p[0] / p[2] - d[0])) ** 2 + (lens["f"] * (p[1] / p[2] - d[1])) ** 2
    return math.sqrt(total / 192)


def third(test):
    """The third blind test, and its rehearsal: four versions, every number for all minutes on watch and with a 95% range."""
    folder, versions, listed = test["folder"], test["versions"], ROOT / "knock" / test["drives"]
    drives = listed.read_text().split()
    if not (folder / "frames.json").exists():
        return None, {}
    frames, lenses = (json.loads((folder / f).read_text()) for f in ("frames.json", "lenses.json"))
    pieces = {d: range((frames.get(d, 0) + 599) // 600) for d in drives}
    whole_minutes = {d: range(frames.get(d, 0) // 600) for d in drives}
    wanted = [folder / v / rest for v in versions for d in drives for rest in (f"{d}.csv", *(f"errors/{d}_{k:02d}.csv" for k in pieces[d]), *(f"knock{deg}/{d}_{k:02d}.csv" for deg in ("0.5", "1") for k in whole_minutes[d]))]
    wanted += [folder / f"network/photos/{d}.csv" for d in drives if "network" in versions]
    if set(frames) != set(drives) or not all(f.exists() for f in wanted):
        return None, {}  # all or nothing: no peeking at half a test
    out, pairs = {"versions": versions, "drives": drives, "minutes": round(sum(frames[d] for d in drives) / 600, 1)}, {}
    for v in versions:
        watch = {d: rows(folder / v / f"{d}.csv") for d in drives}
        errors = {d: [r for k in pieces[d] for r in rows(folder / v / f"errors/{d}_{k:02d}.csv")] for d in drives}
        one = {"alarms": {}, "errors": {}, "straight": {}, "knocks": {}}
        for need in (2, 3, 4, 6):
            one["alarms"][need] = rate([(len(lights(watch[d], need)[0]), len(watch[d]) * CHECK_S / 60) for d in drives], 10)
        one["alarm_drives"] = count(drives, lambda d: bool(lights(watch[d])[0]))
        one["bad"] = share([(count(watch[d], lambda r: r["exceeds"] > 0), len(watch[d])) for d in drives], HOPS)
        one["on"] = share([(sum(lights(watch[d])[1]), len(watch[d])) for d in drives], HOPS)
        along = {name: [-x for x in turn] for name, turn in DIRECTIONS.items()}      # an error of the calibration is a turn of the camera the other way
        exact = lambda r, turn: abs(r["injected_deg"] - 2) < 0.01 and all(abs(r[f"inj_r{axis}"] - t) < 0.01 for axis, t in zip("xyz", turn))
        for deg in (0, 0.5, 0.75, 1, 3):
            one["errors"][deg] = share([(count(q := [r for r in errors[d] if r["injected_deg"] == deg], lambda r: r["exceeds"] > 0), len(q)) for d in drives])
        matters = lambda d, r: r["injected_deg"] == 0.5 and dots_off([r[f"inj_r{a}"] for a in "xyz"], lenses[d[:10]]) >= math.radians(ALARM) * lenses[d[:10]]["f"]
        half = {d: [r for r in errors[d] if matters(d, r)] for d in drives}
        pairs[v, "half"] = [(count(half[d], lambda r: r["exceeds"] > 0), len(half[d])) for d in drives]
        pairs[v, "false"] = [(len(lights(watch[d])[0]), len(watch[d]) * CHECK_S / 60) for d in drives]
        one["half_that_matters"] = share(pairs[v, "half"])
        one["fixed"] = share([(count(q := [r for r in errors[d] if r["injected_deg"] == 1], lambda r: r["residual_deg"] <= 0.3), len(q)) for d in drives])
        for name, turn in along.items():
            one["straight"][name] = share([(count(q := [r for r in errors[d] if exact(r, turn)], lambda r: r["exceeds"] > 0), len(q)) for d in drives])
        for deg in ("0.5", "1"):
            one["knocks"][deg] = {}
            for need in (2, 3, 4, 6):
                quiet, found, delay, lit = [], [], [], 0
                for d in drives:
                    runs = [(k, rows(folder / v / f"knock{deg}/{d}_{k:02d}.csv")) for k in whole_minutes[d]]
                    tested = 0
                    follow = 0
                    for k, q in runs:
                        starts, states = lights(q, need)
                        if not any(r["knocked"] for r in q):
                            continue   # the car stood still
                        if any(on for r, on in zip(q, states) if not r["knocked"]):
                            lit += 1   # the light was on already, so noticing means nothing
                            continue
                        tested += 1
                        if starts:
                            follow += 1
                            delay.append(q[starts[0]]["time_s"] - (60 * k + 30))
                    quiet.append(tested)
                    found.append(follow)
                one["knocks"][deg][need] = {**(share(list(zip(found, quiet))) or {"part": 0, "whole": 0, "low": 0, "high": 1}), "delay_s": round(median(delay), 1) if delay else None, "lit": lit}
        one["each"] = {d: {"minutes": round(len(watch[d]) * CHECK_S / 60, 1), "alarms": len(lights(watch[d])[0]), "bad": count(watch[d], lambda r: r["exceeds"] > 0), "checks": len(watch[d]),
                           "line": [[r["time_s"], round(r["dots_px"], 1), int(r["exceeds"]), int(on)] for r, on in zip(watch[d], lights(watch[d])[1])]} for d in drives}
        out[v] = one
    if {"old", "repaired", "network"} <= set(versions):   # the two questions of the plan
        out["apart"] = {"old over repaired, false alarms": apart(pairs["old", "false"], pairs["repaired", "false"], 10), "repaired over network, false alarms": apart(pairs["repaired", "false"], pairs["network", "false"], 10),
                        "network over repaired, half a degree": apart(pairs["network", "half"], pairs["repaired", "half"], 100)}
    if "network" in versions:
        out["lean"] = lean(folder, drives)
        out["inside"] = inside({d: rows(folder / f"network/photos/{d}.csv") for d in drives})
        out["together"] = together(folder, drives, lenses, test.get("stretch"))

    def ranged(o, digits=0):
        return "n/a" if o is None else f"{100 * o['part'] / o['whole']:.{digits}f}% ({100 * o['low']:.{digits}f} to {100 * o['high']:.{digits}f})"
    cells = lambda f: [f(out[v]) for v in versions]
    lines = [["**Nothing is wrong.** False alarms", *cells(lambda o: f"**{o['alarms'][2]['events']}** in {o['alarms'][2]['minutes']:.0f} minutes on watch")],
             ["that is, in ten minutes", *cells(lambda o: f"**{o['alarms'][2]['rate']:.1f}** ({o['alarms'][2]['low']:.1f} to {o['alarms'][2]['high']:.1f})")],
             ["Drives with a false alarm", *cells(lambda o: f"{o['alarm_drives']} of {len(drives)}")],
             ["Checks that read as knocked", *cells(lambda o: ranged(o["bad"], 1))]]
    for deg in (0.5, 0.75, 1, 3):
        lines.append([f"**The camera is {deg:g}° out**, in any direction. Checks that notice", *cells(lambda o: ranged(o["errors"][deg]))])
        if deg == 0.5:
            lines.append(["The same, without the turns that move the average dot by less than 5 pixels", *cells(lambda o: ranged(o["half_that_matters"]))])
    lines.append(["The camera is 1° out. Checks that correct it to within 0.3°", *cells(lambda o: ranged(o["fixed"]))])
    for deg in ("0.5", "1"):
        if any(out[v]["knocks"][deg][2]["whole"] for v in versions):
            followed = lambda k: f"{k['part']} of {k['whole']}" + (f", {k['delay_s']:.1f} s later" if k["delay_s"] is not None else "") + (f". {k['lit']} more {'was' if k['lit'] == 1 else 'were'} lit already" if k["lit"] else "")
            lines.append([f"**Knocked by {deg}°** in the middle of a minute. The alarm follows on", *cells(lambda o: followed(o["knocks"][deg][2]))])
    head = [LABEL[v].replace("before", "first version") for v in versions]
    tables = {"main": table(["", *head], lines),
              "straight": table(["2° exactly", *head], [[name, *cells(lambda o: ranged(o["straight"][name]))] for name in DIRECTIONS]),
              "each": table(["drive", "minutes", *head], [[d.replace("_drive_", " "), f"{frames[d] / 600:.1f}", *(f"{'**' + str(o['alarms']) + ' false**, ' if o['alarms'] else ''}{o['bad']} of {o['checks']} bad" if o["checks"] else "hardly moved" for o in (out[v]["each"][d] for v in versions))] for d in drives])}
    lines = []
    for need in (2, 3, 4, 6):
        lines.append([f"{need} bad checks in a row", *cells(lambda o: f"{o['alarms'][need]['rate']:.1f} false in ten minutes" + "".join(f"; {deg}° found {percent(k['part'], k['whole'])}" + (f" after {k['delay_s']:.0f} s" if k["delay_s"] is not None else "") for deg in ("0.5", "1") if (k := o["knocks"][deg][need])["whole"]))])
    tables["patience"] = table(["The light needs", *head], lines)
    if "inside" in out:
        tables["inside"] = table(["One photo, nothing wrong", "it typically reads", "inside its give or take, should be 68%", "inside twice as much, should be 95%"],
                                 [[axis, degrees(o["typical"]).lstrip("+"), ranged(o["one"]), ranged(o["two"])] for axis, o in out["inside"].items()])
        tables["lean"] = table(["Nothing is wrong. Read as turned to the right by, on average", "drives", "repaired rules", "network"],
                               [[day.replace("_", "-"), o["drives"], *(f"{degrees(o[k])}, {n} of {o['drives']} to the right" for k, n in zip(("rules", "network"), o["right"]))] for day, o in out["lean"].items()])
        both = out["together"]
        tables["together"] = table(["A whole check of 25 photos, nothing wrong", "inside its give or take, should be 68%", "inside twice as much, should be 95%"],
                                   [["as the network says it", *map(ranged, both["as_it_is"].values())], [f"{both['stretch']} times as wide", *map(ranged, both["wider"].values())]])
    return out, tables


def verdict(test):
    """The answers to the two questions of knock/third_test.md. Written before anyone had seen a result, so that the words can't bend to the numbers."""
    side = lambda o: 1 if o["low"] > 0 else -1 if o["high"] < 0 else 0
    rules, false, half = (test["apart"][k] for k in ("old over repaired, false alarms", "repaired over network, false alarms", "network over repaired, half a degree"))
    luck = lambda o: f"and luck alone does that in {max(1, round(100 * o['luck']))} of 100 cases"      # a coin on every road, see apart()
    first = {1: f"Yes. On the same roads the first version raised {rules['more']:.1f} more false alarms in ten minutes ({rules['low']:.1f} to {rules['high']:.1f}).",
             0: f"These roads can't tell. The first version raised {abs(rules['more']):.1f} {'more' if rules['more'] >= 0 else 'fewer'} false alarms in ten minutes, {luck(rules)}.",
             -1: f"No, more often: {-rules['more']:.1f} more false alarms in ten minutes ({-rules['high']:.1f} to {-rules['low']:.1f})."}[side(rules)]
    noisy = {v: {d for d, o in test[v]["each"].items() if o["alarms"]} for v in ("repaired", "network")}
    level = f"Both raised {test['network']['alarms'][2]['events']} false alarms in {test['network']['alarms'][2]['minutes']:.0f} minutes on watch" + (", on different roads." if not noisy["repaired"] & noisy["network"] else ".")
    alarms = {1: f"It raises fewer false alarms, by {false['more']:.1f} in ten minutes ({false['low']:.1f} to {false['high']:.1f}).",
              0: "Neither of them raised a single false alarm, so there these roads can't tell them apart." if false["low"] == false["high"] == false["more"] == 0 else level if false["more"] == 0 else f"In false alarms these roads can't tell them apart: it raised {abs(false['more']):.1f} {'fewer' if false['more'] >= 0 else 'more'} in ten minutes, {luck(false)}.",
              -1: f"It raises more false alarms, by {-false['more']:.1f} in ten minutes ({-false['high']:.1f} to {-false['low']:.1f})."}[side(false)]
    notices = {1: f"It notices more turns of half a degree: {half['more']:.0f} more of 100 ({half['low']:.0f} to {half['high']:.0f}).",
               0: f"In noticing half a degree they can't be told apart{' either' if side(false) == 0 else ''}: it notices {abs(half['more']):.0f} {'more' if half['more'] >= 0 else 'fewer'} of 100, {luck(half)}.",
               -1: f"It notices fewer turns of half a degree: {-half['more']:.0f} fewer of 100 ({-half['high']:.0f} to {-half['low']:.0f})."}[side(half)]
    word = {(1, 1): "Yes, in both ways.", (0, 0): "Not that these roads could show.", (-1, -1): "No, worse in both ways.", (1, -1): "In one way yes, in the other no.", (-1, 1): "In one way yes, in the other no.",
            (1, 0): "In one of two ways.", (0, 1): "In one of two ways.", (-1, 0): "No.", (0, -1): "No."}[side(false), side(half)]
    return f"**Do the repaired rules cry wolf less often than my first version?** {first}\n\n**Is the network better than the repaired rules?** {word} {alarms} {notices}\n"


def kept(test):
    """What the plan had asked or foretold, and what came of it. For the end of knock/third_test.md."""
    of = lambda o: f"{100 * o['part'] / o['whole']:.0f}"
    alarms, half, photo, check = {v: test[v]["alarms"][2]["events"] for v in test["versions"]}, {v: test[v]["half_that_matters"] for v in test["versions"]}, test["inside"], test["together"]
    day = test["lean"]["2011_09_26"]
    others = [o for d, o in test["lean"].items() if d != "2011_09_26"]
    return table(["Written down before", "What came out"], [
        ["Do the repaired rules raise fewer false alarms than the first monitor?", f"Yes: {alarms['repaired']} against {alarms['old']}."],
        ["Is the network better than the repaired rules?", f"No. {alarms['network']} false alarms against {alarms['repaired']}, and it notices {of(half['network'])}% of the half-degree turns that matter, the rules {of(half['repaired'])}%."],
        ["Item 7: of 100 single photos, 68 lie inside the network's give or take", f"Sideways {of(photo['sideways']['one'])} and tilt {of(photo['tilt']['one'])}, so yes. Up or down only {of(photo['up or down']['one'])}."],
        ["Item 11: a whole check needs a margin 3.42 times as wide", f"Yes. Then {of(check['wider']['one'])} of 100 lie inside, and {of(check['wider']['two'])} inside twice as much. Without it, {of(check['as_it_is']['one'])}."],
        ["Item 12: both lean to the right on the {} drives of 26 September".format({8: "eight"}.get(day["drives"], day["drives"])), f"They did: the rules on {day['right'][0]} of them, the network on {day['right'][1]}. On the {sum(o['drives'] for o in others)} other drives it was {sum(o['right'][0] for o in others)} and {sum(o['right'][1] for o in others)}."]])


def moved(test):
    """Written after the results were read, to understand them: false alarms and half-degree turns noticed, with the bar moved from 5 pixels to other heights.
    For the rules, for the network, and for a light that needs both of them. A table, a picture, and the sentences below it."""
    lenses, bars = json.loads((test["folder"] / "lenses.json").read_text()), [3, 3.5, 4, 4.5, 5, 5.5, 6]
    drives, unit = (ROOT / "knock" / test["drives"]).read_text().split(), lambda d: math.radians(ALARM) * lenses[d[:10]]["f"] / 5       # 5 pixels at KITTI's lens
    watch = {v: {d: rows(test["folder"] / v / f"{d}.csv") for d in drives} for v in ("repaired", "network")}
    turned = {v: [(d, r) for d in drives for f in sorted((test["folder"] / v / "errors").glob(f"{d}_*.csv")) for r in rows(f) if r["injected_deg"] == 0.5] for v in watch}
    backed = {"repaired": lambda r: r["agree_t"] >= 4, "network": lambda r: not r["unsure"]}                     # what the program itself asks before a reading counts

    def judge(v, r, d, bar):
        over = r["dots_px"] >= bar * unit(d)
        return {"exceeds": int(bool(r["lost"]) or over and backed[v](r)), "unsure": int(not r["lost"] and over and not backed[v](r))}
    for v, w in watch.items():
        if any(judge(v, r, d, 5)[k] != int(r[k] > 0) for d in drives for r in w[d] for k in ("exceeds", "unsure")):
            raise SystemExit(f"{v}: the light rebuilt here is not the light of the test")
    size = lambda r, which, d: dots_off([r[f"{which}_r{a}"] for a in "xyz"], lenses[d[:10]]) / unit(d)
    dot = lambda v, r, d: [99 if r["lost"] else round(r["dots_px"] / unit(d), 3), int(bool(r["lost"] or backed[v](r)))]          # pixels off, and whether the program would let it count
    pairs = [(size(r, "cor", d), size(n, "cor", d)) for (d, r), (_, n) in zip(turned["repaired"], turned["network"]) if size(r, "inj", d) >= 5]
    (ROOT / "docs/data/checks.json").write_text(json.dumps({"roads": [{v: [dot(v, r, d) for r in watch[v][d]] for v in watch} for d in drives], "turned": [[round(x, 3) for x in p] for p in pairs]}, separators=(",", ":")) + "\n")
    out = {}
    for bar in bars:
        both = {d: [{"exceeds": int(judge("repaired", r, d, bar)["exceeds"] and judge("network", n, d, bar)["exceeds"])} for r, n in zip(watch["repaired"][d], watch["network"][d])] for d in drives}
        out[bar] = {**{v: [sum(len(lights([judge(v, r, d, bar) for r in w[d]])[0]) for d in drives), sum(p[i] >= bar for p in pairs) / len(pairs)] for i, (v, w) in enumerate(watch.items())},
                    "both": [sum(len(lights(q)[0]) for q in both.values()), sum(min(p) >= bar for p in pairs) / len(pairs)]}
    wrong = {v: {(d, i) for d in drives for i, r in enumerate(w[d]) if r["exceeds"] > 0} for v, w in watch.items()}
    reads = {name: 100 * slope([-r[f"inj_r{a}"] for _, r in turned["network"]], [r[f"cor_r{a}"] for _, r in turned["network"]]) for name, a in (("up or down", "x"), ("sideways", "y"), ("tilt", "z"))}
    say = lambda o: f"{o[0]} false alarm{'' if o[0] == 1 else 's'}, notices {100 * o[1]:.0f}%"
    near = [n for r, n in pairs if r >= 5 > n]                                                                     # what only the network missed
    text = lambda x, y, words, extra="": f'<text x="{x:.0f}" y="{y:.0f}" {extra}>{words}</text>'
    X, Y = lambda v: 90 + v / 20 * 640, lambda v: 400 - (v - 0.5) / 0.5 * 300
    drawn = [text(90, 40, "Half-degree turns noticed", 'font-size="22" font-weight="600" fill="#f3f1ec"'), text(90, 66, "every point is one height of the bar, the large ones are 5 pixels", 'fill="#a9aeae"')]
    drawn += [f'<line x1="90" x2="750" y1="{Y(v):.0f}" y2="{Y(v):.0f}" stroke="#2f3537"/>{text(80, Y(v) + 5, f"{100 * v:.0f}%", 'text-anchor="end" fill="#a9aeae"')}' for v in (0.5, 0.75, 1)]
    drawn += [text(X(v), 428, v, 'text-anchor="middle" fill="#a9aeae"') for v in (0, 5, 10, 15, 20)] + [text(750, 454, "false alarms on the 19 roads", 'text-anchor="end" fill="#a9aeae"')]
    for name, colour, words, at in (("repaired", "#7fd6a4", "repaired rules", 0), ("network", "#5cc8ff", "network", 0), ("both", "#f3f1ec", "both have to say so", -1)):
        q = [out[b][name] for b in bars]
        drawn.append('<polyline points="' + " ".join(f"{X(n):.0f},{Y(share):.0f}" for n, share in q) + f'" fill="none" stroke="{colour}" stroke-width="2.5" opacity=".6"/>')
        drawn += [f'<circle cx="{X(n):.0f}" cy="{Y(share):.0f}" r="{9 if b == 5 else 4}" fill="{colour}"/>' for b, (n, share) in zip(bars, q)] + [text(X(q[at][0]) + 16, Y(q[at][1]) + 6, words, f'font-size="18" font-weight="600" fill="{colour}"')]
    (ROOT / "docs/bar.svg").write_text('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 860 476" font-family="Ubuntu, Segoe UI, Helvetica, Arial, sans-serif" font-size="16" fill="#f3f1ec"><rect width="860" height="476" rx="12" fill="#0f1112"/>' + "".join(drawn) + "</svg>\n")
    shown = table(["The bar", "repaired rules", "network", "both have to say so"], [[f"**{b} pixels**, as tested" if b == 5 else f"{b} pixels", *(say(out[b][k]) for k in ("repaired", "network", "both"))] for b in bars])
    facts = {"bars": {str(b): o for b, o in out.items()}, "wrong": {v: len(q) for v, q in wrong.items()}, "together": len(wrong["repaired"] & wrong["network"]), "checks": sum(len(w) for w in watch["network"].values()), "reads": {k: round(x, 1) for k, x in reads.items()}, "turns": len(pairs)}
    lower, tested = out[4.5], out[5]
    calm = next(n for n in range(2, 30) if not any(lights(w[d], n)[0] for w in watch.values() for d in drives))          # so many bad checks in a row, and no false alarm is left
    after = {v: {n: [] for n in (2, calm)} for v in watch}
    for f in sorted((test["folder"] / "repaired/knock1").glob("*.csv")):                                                 # knocked by a degree, 30 seconds into every minute
        for v in watch:
            q, middle = rows(test["folder"] / v / "knock1" / f.name), 60 * int(f.stem[-2:]) + 30
            if count(q, lambda r: r["time_s"] > middle) >= calm + 3:                                                     # some roads end, or the car stops, before so many checks fit
                for n in after[v]:
                    after[v][n].append(next((q[i]["time_s"] - middle for i in lights(q, n)[0] if q[i]["time_s"] > middle), None))
    facts["wait"] = {"checks": calm, "knocks": len(after["repaired"][calm]), "found": {v: count(o[calm], lambda x: x is not None) for v, o in after.items()}, "later_s": round(max(median([x for x in o[calm] if x]) - median([x for x in o[2] if x]) for o in after.values()), 1)}
    said = (f"**It reads a small turn a little too small.** Of half a degree it sees {reads['up or down']:.0f}% when the camera turns up or down, {reads['sideways']:.0f}% when it turns sideways, and {reads['tilt']:.0f}% of a tilt. So a turn just over the bar comes out just under it. "
            f"The rules noticed {len(near)} turns that the network missed, and it read {sum(n >= 4 for n in near)} of those as 4 to 5 pixels.\n\n"
            f"**Lowering the bar doesn't rescue it.** At 4.5 pixels it notices {100 * lower['network'][1]:.0f}%, almost as many as the rules, but then it raises {lower['network'][0]} false alarms instead of {tested['network'][0]}.\n\n![False alarms against turns noticed, with the bar at seven heights](../docs/bar.svg)\n\n"
            f"<details>\n<summary>The same as a table</summary>\n\n{shown}\n</details>\n\n"
            f"**They never fail at the same moment.** Of {facts['checks']:,} checks with nothing wrong, the rules got {facts['wrong']['repaired']} wrong and the network {facts['wrong']['network']}, and {'not one was the same check' if not facts['together'] else str(facts['together']) + ' were the same'}. Each is weak where the other is strong:\n\n![Two places where the network raised a false alarm, and two where the rules did](../docs/failures.jpg)\n\n"
            f"On the motorway everything runs along the road, so nothing tells the rules that the camera has turned sideways. The network got every check there right. Between hedges in glaring sun it was the other way round. "
            f"If the light needed both of them, it would have stayed off on {'all' if not tested['both'][0] else 'most of the'} 19 roads, and with the bar at 4.5 pixels it would still notice {100 * lower['both'][1]:.0f}%. But I saw that after reading the results. So it's an idea for the next test, not a result of this one, and none against {tested['repaired'][0]} is too few to tell apart anyway.\n")
    return facts, shown, said


def waiting(o):
    if len(set(o["found"].values())) > 1:
        raise SystemExit("waiting(): rules and network differ now, so the sentence has to")
    return (f"On the 19 blind roads, {o['checks']} bad checks in a row instead of 2 would have silenced every false alarm, of the rules and of the network. "
            f"Of the {o['knocks']} knocks by one degree that had the time for it, both would still have caught {'all of them' if o['found']['network'] == o['knocks'] else o['found']['network']}, {o['later_s']:.0f} seconds later.")


def by_the_book(turn, margin, flat=False):
    """The share of a turn that a perfect learner would see. The loss is lowest at the average of all turns that are still possible (UDL 5.3, page 61),
    each counted as often as it came up in practice: random_knock in net/pairs.py. Nothing here is fitted to the network."""
    x = numpy.linspace(-3.5, 3.5, 1401)
    even, small, none = numpy.ones_like(x), numpy.exp(-x ** 2 / (2 * 0.6 ** 2)), numpy.isclose(x, 0) * 1.0
    even, small = even / even.sum(), small / small.sum()
    often = even if flat else 0.5 * even + 0.33 * small + 0.17 * (even / 3 + none * 2 / 3)          # straight along one axis: two of three turns are zero
    error, weight = numpy.polynomial.hermite_e.hermegauss(41)                                       # every error the photo may lead to, and how likely it is

    def says(truth):
        possible = numpy.exp(-(truth + margin * error[:, None] - x) ** 2 / (2 * margin ** 2)) * often
        return (possible @ x / possible.sum(1)) @ weight / weight.sum()
    return (says(turn) - says(-turn)) / (2 * turn)


def for_the_light(checks):
    """How much room a network leaves for the bar: 19 of 20 healthy checks read under `strong`, and 19 of 20 with a turn of half a degree that matters over `weak`. Pixels.
    What counts is how many times as much: that stays the same if all answers are multiplied by 1.1."""
    fifth = lambda v: sorted(v)[len(v) // 20]                                                               # all but one in twenty are larger
    strong = {r: -fifth([-x["dots_px"] for x in q if x["knock"] == "nothing wrong"]) for r, q in checks.items()}
    weak = {r: fifth([x["dots_px"] for x in q if x["true_px"] >= 5]) for r, q in checks.items()}            # half a degree in a random direction, if it matters
    return strong, weak, lambda r: weak[r] / strong[r]


def cured(nets, checks):
    """Did practice with even turns make it less timid, and does the light gain by it? Two trainings each way. All of these words, and the numbers that choose
    between them, were written before the two trainings with even turns began. See verdict() for why."""
    was, now = ("plain", "plain_2"), ("flat", "flat_2")
    if not all(r in nets and r in checks for r in was + now):
        return None, ""
    checks = {r: checks[r] for r in was + now}
    both = lambda f, runs: sum(map(f, runs)) / 2
    apart = lambda f: max(abs(f(q[0]) - f(q[1])) for q in (was, now))                                      # luck: what another random start changes
    unsure = lambda r: nets[r]["tilt"][-1][1]                                                               # the share of a tilt that it sees where it is least sure
    before, after = both(unsure, was), both(unsure, now)
    gone = (after - before) / (1 - before)
    judged = "held" if gone >= 0.7 else "wrong" if gone <= 0.3 else "in part"
    said = (f"**{dict(held='The explanation held.', wrong='The explanation was wrong.').get(judged, 'The explanation is only a part of the truth.')}** Two trainings with even turns, compared with two of the same length as before: "
            f"where the network is least sure, it now sees {100 * after:.0f}% of a tilt instead of {100 * before:.0f}%. "
            + {"held": "So its timidness came from the turns I gave it to practise with.", "wrong": "By the book it should have been 100%. So something else makes it timid, and I don't know yet what.",
               "in part": "By the book it should have been 100%. So something else makes it timid as well, and I don't know yet what."}[judged] + "\n\n")

    off = lambda r: nets[r]["nothing_wrong_deg"][2]                                                         # the price: how far off the tilt is with a healthy camera
    strong, weak, room = for_the_light(checks)
    dearer, better = both(off, now) - both(off, was), both(room, now) - both(room, was)
    said += (f"It has the price that the book names (UDL 8.3.3, page 125). With nothing wrong, one photo misses the tilt by {both(off, now):.2f}° instead of {both(off, was):.2f}°. " if dearer > apart(off) else
             f"The price that the book names (UDL 8.3.3, page 125) didn't show. With nothing wrong, one photo misses the tilt by {both(off, now):.2f}°, and before it was {both(off, was):.2f}°. ")
    said += (f"Does the light gain by it? It needs room for its bar, between healthy checks and those with a turn of half a degree that matters. With even turns, 19 of 20 healthy checks read under {both(strong.get, now):.1f} pixels, and 19 of 20 of the others over {both(weak.get, now):.1f}, {both(room, now):.2f} times as much. "
             f"Before, it was {both(strong.get, was):.1f} and {both(weak.get, was):.1f}, {both(room, was):.2f} times as much. "
             + ("So the next network practises with even turns.\n" if better > apart(room) else "So even turns alone make it worse, and I'd leave the practice as it is.\n" if better < -apart(room) else "Another random start changes as much. So for the light it hardly matters, and what would help is less doubt.\n"))
    return {"judged": judged, "gone": round(gone, 2), "unsure": {r: unsure(r) for r in was + now}, "tilt_off": {r: off(r) for r in was + now}, "strong": strong, "weak": weak, "room": {r: round(room(r), 3) for r in was + now}}, said


def below(tilt):
    """How far a network stays below a perfect learner with the same doubt and the same practice, on average over its eight groups of photos: 0.05 are five points of a tilt."""
    return float(sum(by_the_book(1, s) - share for s, share in tilt)) / len(tilt)


def rounds(starts=("plain", "plain_2")):
    """What did the second round of practice do? It was more practice, and its examples were easier. Here each of two networks gets a second round twice, from the same weights and with as many steps:
    once with hard examples (`_hard`) and once with some like the job (`_job`). The rule, and all of these words, were written before those four trainings began."""
    nets = json.loads((RESULTS / "net/timid.json").read_text())["nets"]
    seen = for_the_light({r: words(RESULTS / f"net/even_{r}.csv") for r in ("second", "third")})[2]
    gap = {r: below(nets[r]["tilt"]) for r in ("second", "tested", *starts)}
    said = (f"But the tested network has the same filters, and it stays only {100 * gap['tested']:.0f} points below the book's line, on average over all photos. Before its second round of practice it stayed {100 * gap['second']:.0f} points below. So it's not what a patch gets to see, it's how the network has practised.\n\n"
            f"That round also did more for the light than anything else I tried with the network, and I hadn't noticed: the small turns that matter read {seen('third'):.2f} times as much as the healthy checks, and before it was {seen('second'):.2f} times. But it changed two things at once. It was more practice, and its examples were like the job: no dots missing or moved, nothing out of focus, and the view turned a little less.\n\n"
            "The book has a reason to blame the examples. Noise in the input flattens what a network learns (UDL 9.3.4, page 149, and on paper in problem 9.3, page 160). For a straight line it's the same as weight decay (D2L 5.6, page 195). Flattened means that the answer moves less than the turn did, and that's just what timid is.\n\n"
            "**The test:** two networks get a second round twice, from the same weights and with as many steps. Once with examples like the job, once with hard ones as in the first round. **The rule, written down before the training:** the gain is how much closer a network gets to the book's line. If the hard examples bring at most 30% of it, it's the examples that count. If they bring at least 70%, it's simply more practice. In between it's both.\n")
    out = {"below": {r: round(v, 4) for r, v in gap.items()}, "room": {r: round(seen(r), 3) for r in ("second", "third")}, "judged": None}
    kinds = {"": "before the second round", "_hard": "second round, hard examples", "_job": "second round, examples like the job"}
    every = [s + k for k in kinds for s in starts]
    logs = {r: RESULTS / f"net/practice_{r}.json" for r in every}
    checks = {r: words(file) for r in every if (file := RESULTS / f"net/even_{r}.csv").exists()}
    if not all(r in nets and r in checks and logs[r].exists() for r in every):
        return out, said
    gap |= {r: below(nets[r]["tilt"]) for r in every}
    off = {r: json.loads(logs[r].read_text())["steps"][-1]["off"] for r in every}
    room = for_the_light(checks)[2]
    both = lambda f, kind: sum(f(s + kind) for s in starts) / len(starts)
    pair = lambda f, kind: " and ".join(f(s + kind) for s in starts)
    gain = {k: both(gap.get, "") - both(gap.get, k) for k in ("_hard", "_job")}
    part = gain["_hard"] / gain["_job"]
    judged = "nothing" if gain["_job"] < 0.2 * both(gap.get, "") else "examples" if part <= 0.3 else "practice" if part >= 0.7 else "both"
    said += "\n" + table(["", "below the book's line", "room for the bar", "one photo is off by"], [[name, pair(lambda r: f"{100 * gap[r]:.1f}", k) + " points", pair(lambda r: f"{room(r):.2f}", k), pair(lambda r: f"{off[r]:.2f}°", k)] for k, name in kinds.items()])
    said += "\nTwo numbers each, for the two networks.\n\n" + {
        "nothing": "**This time the second round changed next to nothing.** So whatever it did for the tested network, I can't repeat it, and I don't know what it was.",
        "examples": f"**It's the examples.** The hard ones brought {100 * max(0, part):.0f}% of the gain. A network that practises with too much noise learns to trust its eyes too little, and more of the same practice doesn't cure that.",
        "practice": f"**It's simply more practice.** The hard examples brought {100 * part:.0f}% of the gain. So the noise wasn't to blame, the networks just hadn't finished learning.",
        "both": f"**It's both.** The hard examples brought {100 * part:.0f}% of the gain, so some of it was simply more practice, and some of it easier examples."}[judged]
    ahead = [room(s + "_job") - room(s + "_hard") for s in starts]
    luck = max(abs(room(starts[0] + k) - room(starts[1] + k)) for k in ("_hard", "_job"))
    said += (f" For the light, the small turns that matter now read {pair(lambda r: f'{room(r):.2f}', '_job')} times as much as the healthy checks after a round like the job, and {pair(lambda r: f'{room(r):.2f}', '_hard')} times after a hard one. "
             + ("So the next network gets its second round with examples like the job.\n" if min(ahead) > 0 and sum(ahead) / 2 > luck else "So the next network gets a second round with hard examples.\n" if max(ahead) < 0 and -sum(ahead) / 2 > luck else "Another random start changes as much, so for the light I can't say which is better.\n"))
    return out | {"below": {r: round(v, 4) for r, v in gap.items()}, "room": out["room"] | {r: round(room(r), 3) for r in every}, "off": {r: round(v, 3) for r, v in off.items()}, "judged": judged, "part": round(part, 2)}, said


def one_road(starts=("plain", "plain_2")):
    """Where does "room for the bar" come from, and what is left if roads count instead of checks? Written after the result of rounds(). So it explains something, and judges nothing."""
    runs = ["second", "third", *(s + k for s in starts for k in ("", "_hard", "_job"))]
    if not all((RESULTS / f"net/even_{r}.csv").exists() for r in runs):
        return None, ""
    q = {r: words(RESULTS / f"net/even_{r}.csv") for r in (*runs, "flat", "flat_2")}
    roads = list(dict.fromkeys(x["road"] for x in q["third"]))
    healthy = {r: [x for x in v if x["knock"] == "nothing wrong"] for r, v in q.items()}
    hurt = {r: [x for x in v if x["true_px"] >= 5] for r, v in q.items()}                                    # half a degree in a random direction, if it matters
    many = len(healthy["third"]) // 20 + 1                                                                  # so many of the highest readings decide where the bar can stand: see for_the_light()
    top = {r: sorted(v, key=lambda x: -x["dots_px"])[:many] for r, v in healthy.items()}
    one = max(roads, key=lambda k: count(top["third"], lambda x: x["road"] == k))
    from_one = [count(top[r], lambda x: x["road"] == one) for r in runs]
    strong, _, room = for_the_light(q)
    rest = for_the_light({r: [x for x in v if x["road"] != one] for r, v in q.items()})[2]
    pairs = {r: [(count(on, lambda x: x["bad"] > 0), len(on)) for k in roads for on in [[x for x in hurt[r] if x["road"] == k]]] for r in runs}
    seen = {r: ratio(pairs[r]) for r in runs}
    ahead = lambda a, b: count(zip(pairs[a], pairs[b]), lambda ab: ab[1][0] / ab[1][1] > ab[0][0] / ab[0][1])       # on so many roads b notices more than a
    p, n = seen["third"], len(hurt["third"])
    low, high = drawn(pairs["third"], ratio)
    by_checks, by_roads = 1.96 * math.sqrt(p * (1 - p) / n), (high - low) / 2                               # D2L 4.6.1, and whole roads drawn again and again
    worth_it = p * (1 - p) / (by_roads / 1.96) ** 2
    easy, hard = [s + "_job" for s in starts], [s + "_hard" for s in starts]
    rounds_ = [("second", "third"), *zip(starts, easy)]                                                     # three networks, before and after a round like the job
    highest = lambda which: max(x["dots_px"] for r in which for x in healthy[r])
    if min(from_one) < many - 1 or min(ahead(a, b) for a, b in rounds_) < len(roads) or any(x["bad"] for r in runs for x in healthy[r]) or max(rest("flat"), rest("flat_2")) >= min(rest(r) for r in starts):
        raise SystemExit("one_road(): the sentences below don't fit these numbers any more")
    out = {"roads": roads, "one": one, "many": many, "checks": len(healthy["third"]), "from_one": from_one, "line": round(strong["third"], 2), "seen": {r: round(v, 4) for r, v in seen.items()}, "room": {r: [round(room(r), 2), round(rest(r), 2)] for r in q},
           "by_checks": round(by_checks, 5), "by_roads": [round(low, 4), round(high, 4)], "worth": round(worth_it), "turned": n, "per_road": {r: [round(a / b, 3) for a, b in pairs[r]] for r in runs}, "ahead": [ahead(a, b) for a, b in zip(hard, easy)],
           "readings": {r: [[x["dots_px"] for x in healthy[r] if x["road"] == k] for k in roads] for r in runs}}
    one_road_picture(out)
    share_of = lambda r: f"{100 * seen[r]:.0f}%"
    return out, ("### Ten roads, or one?\n\nI looked at this after the result.\n\n"
                 f"**The leap for the light didn't seem to come back.** The tested network had gone from {room('second'):.2f} to {room('third'):.2f} times. The same kind of round now went " + " and ".join(f"from {room(a):.2f} to {room(b):.2f}" for a, b in rounds_[1:]) + ". So I asked where that number comes from.\n\n"
                 "![Healthy checks of the tested network, road by road. The highest ones are all on one road](../docs/one_road.svg)\n\n"
                 f"**From one road.** The bar has to stand above 19 of 20 healthy checks, so the {many} highest of {out['checks']} decide. In all {len(runs)} networks, {min(from_one)} or {max(from_one)} of those {many} come from the same road. I thought I was measuring ten.\n\n"
                 f"**Many checks, few roads.** The tested network noticed {share_of('third')} of {n:,} turns of half a degree that matter. By the book that's good to ±{100 * by_checks:.1f} points (D2L 4.6.1, page 149). But the formula wants examples that have nothing to do with each other (D2L 3.6.1, page 113), and two checks on one road have a lot in common. If I draw whole roads at random instead, it's {100 * low:.0f}% to {100 * high:.0f}%. So {n:,} checks tell me as much as some {round(worth_it, -1):.0f} separate ones would. In the blind test I had counted roads from the start. Here I forgot.\n\n"
                 f"**Counted by roads, it did come back.** At the bar that the light really has, 5 pixels, a round like the job makes all three networks notice more, and on every one of the ten roads: " + ", ".join(f"{share_of(a)} became {share_of(b)}" for a, b in rounds_) + f". After hard examples it's {share_of(hard[0])} and {share_of(hard[1])}, and that's behind on {ahead(hard[0], easy[0])} and {ahead(hard[1], easy[1])} of the ten. "
                 f"The network hasn't just become louder. No healthy camera raises a false alarm, and the highest healthy reading is {highest(easy):.1f} pixels, against {highest(hard):.1f} after hard examples.\n\n"
                 f"So the next network practises hard first, and then like the job. The verdict on even turns used the same number, but it doesn't hang on that road: without it, they are even further behind, with {rest('flat'):.2f} and {rest('flat_2'):.2f} against {rest(starts[0]):.2f} and {rest(starts[1]):.2f}. From now on, a number only counts here if it holds road by road.\n")


def one_road_picture(o, run="third"):
    """docs/one_road.svg: every healthy check of the tested network, road by road, in the order in which it drove."""
    text = lambda x, y, words, extra="": f'<text x="{x:.0f}" y="{y:.0f}" {extra}>{words}</text>'
    grey, left, right, top, high = 'fill="#a9aeae"', 60, 900, 104, 290
    each, Y = (right - left) / len(o["roads"]), lambda v: top + (4 - v) / 4 * high
    line = sum(sorted((v for q in o["readings"][run] for v in q), reverse=True)[o["many"] - 1:o["many"] + 1]) / 2      # between the last of the highest and the next one
    drawn = [text(left, 40, "Ten roads, and one of them sets the bar", 'font-size="22" font-weight="600"'), text(left, 66, "every dot is a check with a healthy camera: how far off the network thinks it is, in pixels", grey)]
    drawn += [f'<line x1="{left}" x2="{right}" y1="{Y(v):.0f}" y2="{Y(v):.0f}" stroke="#2f3537"/>{text(left - 10, Y(v) + 5, v, f"text-anchor='end' {grey}")}' for v in range(5)]
    drawn += [f'<line x1="{left}" x2="{right}" y1="{Y(line):.0f}" y2="{Y(line):.0f}" stroke="#ff8a5c" stroke-width="2" stroke-dasharray="3 7"/>', text(right, Y(line) + 24, "19 of 20 checks lie below this line", 'text-anchor="end"')]
    for i, (k, q) in enumerate(zip(o["roads"], o["readings"][run])):
        at = lambda j: left + (i + 0.14 + 0.72 * (j / max(1, len(q) - 1))) * each
        drawn += [f'<path d="{"".join(f"M{at(j):.0f} {Y(v):.0f}h0" for j, v in enumerate(q) if (v >= line) == loud)}" stroke="{colour}" stroke-width="8" stroke-linecap="round"/>' for loud, colour in ((False, "#5cc8ff"), (True, "#ff8a5c")) if any((v >= line) == loud for v in q)]
        drawn += [text(left + (i + 0.5) * each, top + high + 28, k[-4:], f'text-anchor="middle" {"font-weight=\'600\' fill=\'#ff8a5c\'" if k == o["one"] else grey}')]
    i = o["roads"].index(o["one"])
    drawn += [text(left + (i + 1) * each + 4, Y(3.6) + 5, f"the {o['many']} highest", 'font-weight="600" fill="#ff8a5c"'), text((left + right) / 2, top + high + 54, "the number of the road, 26 September. The last one is from the 29th", f'text-anchor="middle" {grey}')]
    (ROOT / "docs/one_road.svg").write_text('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 930 474" font-family="Ubuntu, Segoe UI, Helvetica, Arial, sans-serif" font-size="16" fill="#f3f1ec"><rect width="930" height="474" rx="12" fill="#0f1112"/>' + "".join(drawn) + "</svg>\n")


def falling():
    """The car that fell: what came out of the four predictions in knock/falling_car.md. The sweep correction no longer believes the GPS unit when it says that the car climbs or falls.
    Gives the whole story for that page, the short one for net/questions.md, and a chart."""
    new, one, nets = RESULTS / "falling", "2011_09_26_drive_0093", ("third", "plain_job", "plain_2_job")
    listed = lambda name: [d for d in (ROOT / "knock" / name).read_text().split() if "_drive_" in d]
    roads, blind = listed("blind_drives_2.txt"), listed("blind_drives_3.txt")
    mean = lambda v: sum(v) / len(v)
    folders = {"before": (RESULTS / "rehearsal", RESULTS / "blind3", RESULTS / "net"), "after": (new / "rehearsal", new / "blind3", new / "net")}
    q = {when: {r: words(net / f"even_{r}.csv") for r in ("second", "third", "plain", "plain_2", "plain_hard", "plain_2_hard", "plain_job", "plain_2_job", "flat", "flat_2")} for when, (_, _, net) in folders.items()}
    healthy = lambda when, r, d: [x for x in q[when][r] if x["knock"] == "nothing wrong" and x["road"] == d]
    by_net = lambda when, r, d: mean([x["rz"] for x in healthy(when, r, d)])                               # how far a network reads this road as tilted, on average over its checks
    by_rules = lambda when, d, v="repaired": mean([-r["err_rz"] for r in rows(folders[when][0] / f"{v}/{d}.csv")])      # the program writes the correction, so the sign is the other one
    lean = {when: {"rules": by_rules(when, one), **{r: by_net(when, r, one) for r in nets}} for when in q}
    others = [d for d in roads if d != one]
    moved_ = max([abs(by_rules("after", d) - by_rules("before", d)) for d in others] + [abs(by_net("after", r, d) - by_net("before", r, d)) for d in others for r in nets])
    lit = lambda when, test, v: [d for d in (roads, blind)[test] if lights(rows(folders[when][test] / f"{v}/{d}.csv"))[0]]
    alarms = {v: [lit(when, 1, v) for when in q] for v in ("final", "repaired", "network")}
    gone, second = "2011_09_30_drive_0028", [lit(when, 0, "final") for when in q]
    held = [max(abs(x) for x in lean["after"].values()) < 0.1, moved_ < 0.03, gone in alarms["final"][0] and gone not in alarms["final"][1], all(alarms[v][0] == alarms[v][1] for v in ("repaired", "network"))]
    gps = {r["drive"]: {k: v if k == "drive" else float(v or 0) for k, v in r.items()} for r in csv.DictReader(open(new / "gps.csv"))}
    along = [{k: float(v) for k, v in r.items()} for r in csv.DictReader(open(new / f"{one}.csv"))]
    rest = [o for d, o in gps.items() if d != one]
    steady = median(o["ahead_off"] for o in rest)
    room = {when: for_the_light(v)[2] for when, v in q.items()}
    gain = [room["after"](r) - room["before"](r) for r in q["after"]]
    repair = mean(gain)
    asked_again = json.loads((new / "net/timid.json").read_text())["nets"]
    closer = lambda kind: mean([below(asked_again[r]["tilt"]) - below(asked_again[r + kind]["tilt"]) for r in ("plain", "plain_2")])
    part = closer("_hard") / closer("_job")                                                                 # the rule of rounds(), with the right dots
    rounds_ = [("second", "third"), ("plain", "plain_job"), ("plain_2", "plain_2_job")]                     # three networks, before and after a round like the job
    practice = mean([room["after"](b) - room["after"](a) for a, b in rounds_])
    many = len([x for x in q["after"]["third"] if x["knock"] == "nothing wrong"]) // 20 + 1
    highest = lambda when, r: {x["road"] for x in sorted((x for x in q[when][r] if x["knock"] == "nothing wrong"), key=lambda x: -x["dots_px"])[:many]}
    from_roads = [len(highest("after", r)) for r in q["after"]]
    first = rows(RESULTS / f"rehearsal/old/{one}.csv")
    back = min(along, key=lambda r: r["ahead"])
    if (not all(held) or len(second[0]) != 2 or second[1] != [d for d in second[0] if d != one] or len(alarms["final"][0]) != 2 or any(b <= a for a, b in [(room["after"](a), room["after"](b)) for a, b in rounds_])
            or repair <= practice or not 0.3 < part < 0.7 or min(from_roads) != 3 or any(r["exceeds"] for r in first) or max(room["after"](r) for r in ("flat", "flat_2")) >= min(room["after"](r) for r in ("plain", "plain_2")) or min(gain) <= 0):
        raise SystemExit("falling(): the sentences below don't fit these numbers any more")
    out = {"one": one, "lean": {when: {k: round(v, 3) for k, v in o.items()} for when, o in lean.items()}, "moved": round(moved_, 4), "held": held, "alarms": {v: [len(x) for x in o] for v, o in alarms.items()}, "second": [len(x) for x in second],
           "room": {r: [round(room[when](r), 2) for when in q] for r in q["after"]}, "repair": round(repair, 3), "practice": round(practice, 3), "gps": {k: v for k, v in gps[one].items() if k != "drive"}, "steady": steady, "part": round(part, 2), "along": along,
           "tilt": {when: {"rules": [[r["last_frame"], -r["err_rz"]] for r in rows(folders[when][0] / f"repaired/{one}.csv")], "network": [[r["last_frame"], -r["err_rz"]] for r in rows(folders[when][0] / f"network/{one}.csv")]} for when in q}}
    falling_picture(out)
    show, nil = lambda x: degrees(x), lambda n: "none" if n == 0 else n
    lines = [["repaired rules", show(lean["before"]["rules"]), show(lean["after"]["rules"])]] + [[name, show(lean["before"][r]), show(lean["after"][r])] for r, name in zip(nets, ("network in the blind test", "second network", "third network"))]
    three = ", ".join(f"{room['after'](a):.2f} became {room['after'](b):.2f}" for a, b in rounds_)
    worst = max(rest, key=lambda o: o["odd"])
    whole = (f"**All four held.**\n\n1. The lean on 0093 is gone.\n\n{table(['Tilt that it reads on 0093, nothing wrong', 'before', 'after'], lines)}\n"
             f"2. On the other nine check roads no reading moves by more than {moved_:.3f}°.\n3. The false alarm on 0028 is gone.\n4. The rules still raise {len(alarms['repaired'][1])} false alarms in the third test and the network {len(alarms['network'][1])}, on the same roads as before.\n\n"
             "![Left: by the GPS unit the car falls by 176 metres, by its own nose the street is almost level. Right: the tilt that rules and network read along the drive, before and after the repair](../docs/falling.svg)\n\n"
             f"**And one that I hadn't predicted.** In the [second blind test](../results/README.md#second-blind-test-ten-kitti-drives) the version with six fixes still raised two false alarms. One of them was on 0093, and it's gone as well. So of its {len(second[0]) + len(alarms['final'][0])} false alarms in the two tests, {len(second[0]) + len(alarms['final'][0]) - len(second[1]) - len(alarms['final'][1])} came from this one number.\n\n"
             f"**I had let it in myself.** My first version doesn't correct the sweep at all, and on this road it reads {show(mean([-r['err_rz'] for r in first]))}, without a single bad check. The correction was right, and it does more good than harm. But with it the program began to believe a new number, and I never asked how good that number is.\n\n"
             "## Could I have known?\n\n"
             f"**The unit isn't always right about itself.** On 0093 it calls its speed good to {gps[one]['says_mps']:.1f} m/s, typically, and there it's 6 off. On {gone[-4:]} it says {gps[gone]['odd_says_mps']:.1f} at most where it's up to {gps[gone]['up_most']:.0f} off. So its own margin would have caught only one of the two.\n\n"
             f"**Its own gyros know better.** They measure where the nose points, and a car goes there. On {gps[one]['odd']:.0f} of the {gps[one]['photos']:.0f} photos of 0093 the speed upwards is more than 1 m/s away from that, and on {gps[gone]['odd']:.0f} of the {gps[gone]['photos']:,.0f} of {gone[-4:]}. "
             + f"[prepare.py](../net/prepare.py) now checks this before it makes a single training example, and names the drives where it doesn't fit.\n\n"
             f"**The laser knows the speed as well.** Walls stand still. So I laid each scan on one from half a second before and looked how far the walls had moved ([gps.py](gps.py)). On a typical drive the laser and the GPS unit agree to {steady:.2f} m/s. On 0093 they're {gps[one]['ahead_off']:.1f} apart, and for a few seconds the unit has the car going backwards at {abs(back['ahead']):.0f} m/s, while it was driving ahead at {back['ahead_by_laser']:.0f}. "
             "So its speed ahead is wrong there too, and the repair leaves that as it is. It does little harm: at that place the networks are off by less than a pixel. But a better light would get its speed from the wheels, or from the laser itself.\n")
    short = (f"I had blamed the networks. All of them read this road as tilted by about 0.3°. Then I looked up what the rules read there: {abs(lean['before']['rules']):.2f}°, in the same direction. The rules have never learned anything, so they can't share a bad habit with a network. All they share is what they are fed.\n\n"
             "![Left: by the GPS unit the car falls by 176 metres, by its own nose the street is almost level. Right: the tilt that rules and network read along the drive, before and after the repair](../docs/falling.svg)\n\n"
             "**KITTI's GPS unit says that the car is falling**, at 6 metres per second, in a street of an old town. The laser turns while the car drives, so I move its points by the car's speed. A false speed upwards lifts the points on one side and lowers them on the other, and that looks just like a tilt. So the networks had read their input correctly. The input was wrong.\n\n"
             f"**Written down before the runs:** without that number, the lean on this road falls below 0.1°, and on the other nine nothing moves by more than 0.03°. It's {max(abs(v) for v in lean['after'].values()):.2f}° at most now, and {moved_:.2f}°. [The whole story](../knock/falling_car.md)\n\n"
             f"**None of my answers changes, but now I can see them better.** I asked the same ten networks again, with the right dots and without any new practice. Hard examples still bring {100 * part:.0f}% of the gain, and even turns are still worse for the light. But the {many} highest healthy readings come from three or {('four', 'five', 'six')[max(from_roads) - 4]} roads now, not from one. And a round like the job shows in my first measure as well, for all three networks: {three}. One road with wrong data had drowned that out.\n\n"
             f"On average, repairing one column brought the ten networks {repair:.2f} more room for the bar. A whole round of practice brings {practice:.2f}. That's for these ten roads: where the GPS works, the repair changes nothing. Even so, from now on I look at the data before I train.\n")
    return out, whole, short


def falling_picture(o):
    """docs/falling.svg: the height of the car by its GPS unit and by its nose, and what was read as a tilt along the same drive."""
    text = lambda x, y, words, extra="": f'<text x="{x:.0f}" y="{y:.0f}" {extra}>{words}</text>'
    grey, bad_, good, top, high, seconds = 'fill="#a9aeae"', "#ff8a5c", "#5cc8ff", 104, 300, 0.1036
    X = lambda photo, left: left + photo * seconds / 45 * 370
    H, T = lambda m: top + (15 - m) / 200 * high, lambda v: top + (0.35 - v) / 1.15 * high
    path = lambda points: " ".join(f"{x:.0f},{y:.0f}" for x, y in points)
    drawn = [text(70, 40, "The GPS unit: the car is falling", 'font-size="22" font-weight="600"'), text(70, 66, "height on road 0093, in metres", grey), text(540, 40, "So everybody saw a tilt", 'font-size="22" font-weight="600"'), text(540, 66, "what they read with nothing wrong, in degrees", grey)]
    drawn += [f'<line x1="70" x2="440" y1="{H(m):.0f}" y2="{H(m):.0f}" stroke="#2f3537"/>{text(60, H(m) + 5, str(m).replace("-", "−"), f"text-anchor='end' {grey}")}' for m in (0, -50, -100, -150)]
    drawn += [f'<line x1="540" x2="910" y1="{T(v):.0f}" y2="{T(v):.0f}" stroke="{"#a9aeae" if v == 0 else "#2f3537"}"/>{text(530, T(v) + 5, f"{v:+.1f}".replace("+0.0", "0").replace("-", "−"), f"text-anchor='end' {grey}")}' for v in (0.2, 0, -0.2, -0.4, -0.6, -0.8)]
    drawn += [text(X(s / seconds, left), top + high + 26, f"{s} s", f'text-anchor="middle" {grey}') for left in (70, 540) for s in (0, 15, 30, 45)]
    drawn += [f'<polyline points="{path((X(r["photo"], 70), H(r["height_m"])) for r in o["along"])}" fill="none" stroke="{bad_}" stroke-width="4"/>', f'<polyline points="{path((X(r["photo"], 70), H(r["height_by_nose_m"])) for r in o["along"])}" fill="none" stroke="{good}" stroke-width="4"/>']
    drawn += [text(112, H(-128), "by GPS", f'font-weight="600" fill="{bad_}"'), text(300, H(5) + 32, "by its own nose", f'font-weight="600" fill="{good}"')]
    for when, colour in (("before", bad_), ("after", good)):
        for who, dash in (("rules", ""), ("network", ' stroke-dasharray="2 8" stroke-linecap="round"')):
            drawn.append(f'<polyline points="{path((X(f, 540), T(v)) for f, v in o["tilt"][when][who])}" fill="none" stroke="{colour}" stroke-width="4"{dash}/>')
    drawn += [text(775, T(-0.66), "as the GPS says", f'font-weight="600" fill="{bad_}"'), text(800, T(0.17), "repaired", f'font-weight="600" fill="{good}"')]
    drawn += [f'<line x1="540" x2="570" y1="{top + high + 52}" y2="{top + high + 52}" stroke="#f3f1ec" stroke-width="4"/>', text(580, top + high + 57, "the rules"), f'<line x1="680" x2="712" y1="{top + high + 52}" y2="{top + high + 52}" stroke="#f3f1ec" stroke-width="4" stroke-dasharray="2 8" stroke-linecap="round"/>', text(722, top + high + 57, "the network")]
    (ROOT / "docs/falling.svg").write_text('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 940 486" font-family="Ubuntu, Segoe UI, Helvetica, Arial, sans-serif" font-size="16" fill="#f3f1ec"><rect width="940" height="486" rx="12" fill="#0f1112"/>' + "".join(drawn) + "</svg>\n")


def asked(net, last):
    """The table in net/README.md: every question I put to the network afterwards, what I had written down before the runs, and what came out."""
    even, after, roads, fell, tricks = timid()[0]["cured"], rounds()[0], one_road()[0], falling()[0], ablation()[0]
    middle = lambda v: sum(v) / len(v)
    rule, came = net["worth"]["rule"], {n: middle([x[0] for x in v]) for n, v in net["worth"]["runs"].items()}
    two = lambda v: " and ".join(f"{x:.2f}°" for x in v)
    lean = last["lean"]["2011_09_26"]
    if even["judged"] != "wrong" or after["judged"] != "both" or came[7] > 0.8 * rule[7] or net["detail"]["worse"] >= 1.25 or min(tricks["each vote weighted by its σ"]) < min(tricks["the loss as it is in the book"]):
        raise SystemExit("asked(): the words in the table don't fit these numbers any more")
    return table(["I asked", "Written down before the runs", "What came out"], [
        ["[Why does it see too little of a small turn?](questions.md#why-is-it-so-timid)", "Because of the turns it practised with. With even ones it would see 100% of a tilt.", f"**I was wrong.** Where it's unsure it still sees only {100 * middle([even['unsure'][r] for r in ('flat', 'flat_2')]):.0f}%. Its patches listen to their neighbours, which flattens a tilt, and hard practice adds to it."],
        ["[More practice, or easier practice?](questions.md#more-practice-or-easier-practice)", "If hard examples bring at most 30% of the gain, it's the easier ones. From 70% it's simply more practice.", f"**Both.** They bring {100 * after['part']:.0f}%."],
        ["[Does that help the light?](questions.md#ten-roads-or-one)", "Nothing. I looked afterwards.", f"**Yes**, in three networks, on all {len(roads['roads'])} roads. My first measure had missed it: one road decided it."],
        ["[Why does every network lean on that one road?](questions.md#why-that-one-road)", "If it's a false speed from the GPS unit, the lean falls below 0.1° without it, and nothing else changes much.", f"**The data was wrong, not the networks.** The tested one read {abs(fell['lean']['before']['third']):.2f}° there before, and {abs(fell['lean']['after']['third']):.2f}° now. The GPS unit had the car falling at 6 m/s."],
        ["[Would more roads help?](questions.md#would-more-roads-help)", f"With 14 roads instead of 27 it would be off by {rule[14]:.2f}°, with 7 by {rule[7]:.2f}°.", f"**I was wrong.** It's {came[14]:.2f}° and {came[7]:.2f}°. More streets of the same kind change little."],
        ["[Would a sharper photo help?](questions.md#would-a-sharper-photo-help)", "Only if half the detail makes it at least 25% worse.", f"**No.** It's {100 * (net['detail']['worse'] - 1):.0f}% worse. That saved me a rebuild and a night."],
        ["[Does a loss with more patience help?](questions.md#a-trick-that-didnt-help)", "Nothing.", f"**No.** It's off by {two(tricks['each vote weighted by its σ'])} with it, and by {two(tricks['the loss as it is in the book'])} without."],
        ["[Is a part of the error KITTI's?](questions.md#is-a-part-of-the-error-kittis)", f"Then rules and network lean the same way again, on {lean['drives']} new roads of the same day.", f"**Probably.** The network did on {lean['right'][1]}, the rules on {'all ' if lean['right'][0] == lean['drives'] else ''}{lean['right'][0]}."],
    ])


def timid():
    """Why the network reads small turns too small: what timid.py measured, beside what the loss and the practice turns ask for."""
    file = RESULTS / "net/timid.json"
    if not file.exists():
        return None, ""
    found = json.loads(file.read_text())
    nets, tested = found["nets"], found["nets"]["tested"]["tilt"]
    evenly = [o["tilt"] for name, o in nets.items() if name.startswith("flat")]
    book = [round(by_the_book(1, s), 3) for s, _ in tested]
    text = lambda x, y, words, extra="": f'<text x="{x:.0f}" y="{y:.0f}" {extra}>{words}</text>'
    X, Y = lambda s: 90 + (s - 0.15) / 0.3 * 660, lambda share: 96 + (1.02 - share) / 0.32 * 330
    line = lambda flat: " ".join(f"{X(s):.0f},{Y(by_the_book(1, s, flat)):.0f}" for s in numpy.arange(0.15, 0.4501, 0.02))
    drawn = [text(90, 40, "How much of a tilt it sees", 'font-size="22" font-weight="600" fill="#f3f1ec"'), text(90, 66, "every dot is an eighth of the photos, from the surest to the least sure", 'fill="#a9aeae"')]
    drawn += [f'<line x1="90" x2="750" y1="{Y(v):.0f}" y2="{Y(v):.0f}" stroke="#2f3537"/>{text(80, Y(v) + 5, f"{100 * v:.0f}%", 'text-anchor="end" fill="#a9aeae"')}' for v in (0.7, 0.8, 0.9, 1)]
    drawn += [text(X(s), 456, f"{s}°", 'text-anchor="middle" fill="#a9aeae"') for s in (0.2, 0.3, 0.4)] + [text(750, 484, "its own give or take, for the tilt", 'text-anchor="end" fill="#a9aeae"')]
    drawn += [f'<polyline points="{line(False)}" fill="none" stroke="#a9aeae" stroke-width="2.5"/>', text(X(0.45) + 12, Y(by_the_book(1, 0.45)) - 2, "a perfect learner,", 'fill="#a9aeae"'), text(X(0.45) + 12, Y(by_the_book(1, 0.45)) + 18, "same practice", 'fill="#a9aeae"')]
    drawn += [f'<circle cx="{X(s):.0f}" cy="{Y(share):.0f}" r="7" fill="#5cc8ff"/>' for s, share in tested] + [text(X(tested[2][0]) - 6, Y(tested[2][1]) + 40, "the network", 'text-anchor="end" font-size="18" font-weight="600" fill="#5cc8ff"')]
    if evenly:
        drawn += [f'<polyline points="{line(True)}" fill="none" stroke="#a9aeae" stroke-width="2.5" stroke-dasharray="3 7"/>', text(X(0.45) + 12, Y(1) + 5, "with even turns", 'fill="#a9aeae"')]
        drawn += [f'<circle cx="{X(s):.0f}" cy="{Y(share):.0f}" r="7" fill="none" stroke="#7fd6a4" stroke-width="3"/>' for o in evenly for s, share in o]
    (ROOT / "docs/timid.svg").write_text('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 920 506" font-family="Ubuntu, Segoe UI, Helvetica, Arial, sans-serif" font-size="16" fill="#f3f1ec"><rect width="920" height="506" rx="12" fill="#0f1112"/>' + "".join(drawn) + "</svg>\n")
    quarter, seen = by_the_book(0.25, tested[3][0]), nets["tested"]["small"]["tilt"]["0.25"]
    said = (f"The line isn't fitted. It's calculated from the loss and from the turns that the network practised with. The dots are the network itself, on {found['photos']:,} photos of ten roads it never practised on, sorted by how sure it is. "
            f"A perfect learner would see {100 * book[0]:.0f}% of a tilt where the photo is clear and {100 * book[-1]:.0f}% where it isn't. Mine sees {100 * tested[0][1]:.0f}% and {100 * tested[-1][1]:.0f}%. "
            f"So most of this isn't a mistake of the network. It does what I asked for, and I asked for the wrong thing. Not all of it fits, though: of a tilt by a quarter of a degree a perfect learner would see only {100 * quarter:.0f}%, and mine sees {100 * seen:.0f}%.\n\n")
    outcome, told = cured(nets, {r: words(file) for r in nets if (file := RESULTS / f"net/even_{r}.csv").exists()})
    said += ("**The test for this explanation**, written down before the training: practise again with turns spread evenly, without the extra helping of small ones. Then a perfect learner would see 100% of a tilt, however unsure it is. "
             "If my network still sees much less where it's unsure, the explanation is wrong.\n" + (f"\n{told}" if told else ""))
    return {"photos": found["photos"], "tested": tested, "book": book, "cured": outcome}, said


def listening_to(two_halves, reach=23):
    """How much a patch listens to a neighbour so many columns away: the slope of the curve there, because one step to the right moves just that neighbour from the right half to the left.
    Through the filters in net/model.py a change is heard 23 patches away, and not further. tests/test_net.py makes sure of it."""
    slope = numpy.diff(two_halves) / 2
    middle = len(slope) // 2
    return ((slope + slope[::-1]) / 2)[middle - reach:middle + reach + 1]                                 # to the left as much as to the right


def flattened(two_halves, truth, reach=23):
    """What becomes of a tilt if every patch says the average of what its neighbours see. Nothing here is fitted to a tilt."""
    n, listens = len(truth), listening_to(two_halves, reach)
    away = numpy.arange(n) - numpy.arange(n)[:, None]
    weight = numpy.where(abs(away) <= reach, listens[numpy.clip(away + reach, 0, 2 * reach)], 0)           # at the edge of the photo there is nobody further out
    return weight @ truth / weight.sum(1)


def listening(runs=("flat", "flat_2")):
    """If it isn't the practice turns, what makes a tilt shrink? Looked for after the result, with the two networks that had practised with even turns. Measured by net/copying.py and net/timid.py."""
    file = RESULTS / "net/copying.json"
    if not file.exists():
        return None, ""
    o, by_doubt = json.loads(file.read_text()), json.loads((RESULTS / "net/timid.json").read_text())["nets"]
    truth, up = (numpy.array(o["should"][k]) for k in ("tilt", "up or down"))
    says, weight = {r: {k: numpy.array(v) for k, v in o["nets"][r]["says"].items()} for r in runs}, {r: numpy.array(o["nets"][r]["weight"]) for r in runs}
    after = {r: flattened(numpy.array(o["nets"][r]["two_halves"]), truth) for r in runs}
    share = lambda r, x, t, k=slice(None): float((weight[r] * x * numpy.sign(t))[k].sum() / (weight[r] * abs(t))[k].sum())
    outer = numpy.r_[0:8, -8:0]
    at_edge = {name: [share(r, x(r), t, outer) for r in runs] for name, x, t in (("up", lambda r: says[r]["up or down"], up), ("tilt", lambda r: says[r]["tilt"], truth), ("listening", after.get, truth))}
    whole = [float((weight[r] * truth * after[r]).sum() / (weight[r] * truth ** 2).sum()) for r in runs]    # as add_up() counts them: far from the middle a patch knows more about a tilt
    surest, least = ([by_doubt[r]["tilt"][k][1] for r in runs] for k in (0, -1))
    others = [s for r in runs for q in by_doubt[r]["others"].values() for _, s in q]
    tiny = {kind: [by_doubt[r]["small"]["sideways"]["0.25"] for r in q] for kind, q in (("before", ("plain", "plain_2")), ("now", runs))}
    slides = round(sum(int((abs(numpy.array(o["nets"][r]["two_halves"])) < 0.9).sum()) for r in runs) / len(runs))
    ears = sum(listening_to(numpy.array(o["nets"][r]["two_halves"])) for r in runs)
    near = next(d for d in range(24) if ears[23 - d:24 + d].sum() >= 0.75 * ears.sum())                    # three quarters of all listening
    pair = lambda v: f"{100 * v[0]:.0f}% and {100 * v[1]:.0f}%"
    if min(others) < 0.95 or min(tiny["now"]) < 0.95 or max(tiny["before"]) > 0.9 or max(a - b for a, b in zip(at_edge["tilt"], at_edge["listening"])) > 0.02 or min(a - b for a, b in zip(at_edge["up"], at_edge["tilt"])) < 0.08 or max(least) > 0.9 * min(whole):
        raise SystemExit("listening(): the sentences below don't fit these numbers any more")
    parts = [slice(i, i + 8) for i in range(0, len(truth), 8)]
    out = {"two_halves": {r: o["nets"][r]["two_halves"] for r in runs}, "should": o["should"]["tilt"], "listening": [round(float(x), 4) for x in sum(after.values()) / 2], "edge": {k: [round(x, 3) for x in v] for k, v in at_edge.items()}, "whole": [round(x, 3) for x in whole],
           "parts": {k: [round(sum(share(r, says[r][k], t, p) for r in runs) / 2, 3) for p in parts] for k, t in (("tilt", truth), ("up or down", up))}, "surest": surest, "least": least, "others": [min(others), max(others)], "slides": slides, "near": near, "tiny": tiny}
    listening_picture(out)
    return out, ("### Then what is it?\n\nI looked for this after the result. So it's an explanation that fits, not one that has passed a test.\n\n"
                 f"**Only the tilt is left.** Sideways, even turns did what the book says: of a turn by a quarter of a degree the two networks now see {pair(tiny['now'])}, and before it was {pair(tiny['before'])}. Of one degree up, down or sideways they see {100 * min(others):.0f} to {100 * max(others):.0f}%, however unsure they are. Only a tilt still shrinks with doubt. What is special about it? It slides the dots up on one side of the photo and down on the other, and most of all at the edges.\n\n"
                 f"**The patches listen to each other.** At the edge, a tilt by 1° slides the dots by half a degree, and so does a turn up by 0.5°. A patch that only looks at itself would have to say the same both times. But the networks see {pair(at_edge['up'])} of the turn up, and only {pair(at_edge['tilt'])} of the tilt. So it's the neighbours that make the difference: towards the middle, a tilt gets smaller.\n\n"
                 f"**How far do they listen?** I drew dots that no camera can see: in the left half those of a camera that looks a degree too high, in the right half those of one that looks a degree too low. A patch that decides for itself would jump from one to the other. Mine slide, over some {slides} patches.\n\n"
                 "![Left: the dots jump in the middle, what the patches say slides. Right: a turn up is seen in full everywhere, a tilt is not at the edges, and the slope on the left predicts how much is missing](../docs/listening.svg)\n\n"
                 f"The slope says how much a patch listens to a neighbour at each distance. Through the filters it could hear one 23 patches away, but three quarters of what it listens to lies within {near}. (Researchers call that the effective receptive field: [Luo et al., 2016](https://arxiv.org/abs/1701.04128).)\n\n"
                 f"From this curve alone, with nothing fitted, I can calculate what becomes of a tilt: {pair(at_edge['listening'])} is left at the edges, and {100 * sum(whole) / 2:.0f}% over the whole photo. Where the networks are surest, they see {pair(surest)}. So on clear photos that's nearly all of it.\n\n"
                 f"**It doesn't explain the doubt.** Where they are least sure, they see {pair(least)}. [copying.py](copying.py)\n")


def listening_picture(o):
    """docs/listening.svg: left, dots that no camera can see, and what the patches make of them. Right, what the patches see of a turn up and of a tilt, from the left edge of the photo to the right one."""
    text = lambda x, y, words, extra="": f'<text x="{x:.0f}" y="{y:.0f}" {extra}>{words}</text>'
    grey, top, high, wide, n = 'fill="#a9aeae"', 96, 300, 350, len(o["should"])
    X = lambda column, left: left + column / n * wide
    Y = lambda v: top + (1.25 - v) / 2.5 * high
    path = lambda points: "M" + "L".join(f"{x:.1f} {y:.1f}" for x, y in points)
    first, left, V = 84, 560, lambda share: top + (1.06 - share) / 0.36 * high
    drawn = [text(first, 40, "Dots that no camera can see", 'font-size="22" font-weight="600"'), text(first, 66, "left half a degree too high, right half too low", grey)]
    drawn += [f'<line x1="{first}" x2="{first + wide}" y1="{Y(v):.0f}" y2="{Y(v):.0f}" stroke="#2f3537"/>{text(first - 10, Y(v) + 5, word, f"text-anchor='end' {grey}")}' for v, word in ((1, "1° up"), (0, "0°"), (-1, "1° down"))]
    drawn += [f'<path d="M{first} {Y(1):.0f}H{X(n / 2, first):.0f}V{Y(-1):.0f}H{first + wide}" fill="none" stroke="#a9aeae" stroke-width="2.5" stroke-dasharray="3 7"/>', text(X(n / 2, first) + 10, Y(1) - 10, "the dots", grey)]
    drawn += [f'<path d="{path([(X(i + 0.5, first), Y(-v)) for i, v in enumerate(curve)])}" fill="none" stroke="#5cc8ff" stroke-width="3.5"/>' for curve in o["two_halves"].values()]
    drawn += [text(X(n / 2, first) + 34, Y(0.42), "what the patches say", 'font-weight="600" fill="#5cc8ff"')]
    drawn += [text(left, 40, "How much of it they see", 'font-size="22" font-weight="600"'), text(left, 66, "from the left edge of the photo to the right one", grey)]
    drawn += [f'<line x1="{left}" x2="{left + wide}" y1="{V(v):.0f}" y2="{V(v):.0f}" stroke="#2f3537"/>{text(left - 10, V(v) + 5, f"{100 * v:.0f}%", f"text-anchor='end' {grey}")}' for v in (0.8, 0.9, 1)]
    share = [(i, a / t) for i, (a, t) in enumerate(zip(o["listening"], o["should"])) if abs(t) > 0.15]                                   # in the middle a tilt moves next to nothing
    drawn += [f'<path d="{path([(X(i + 0.5, left), V(s)) for i, s in side])}" fill="none" stroke="#a9aeae" stroke-width="2.5"/>' for side in ([q for q in share if q[0] < n / 2], [q for q in share if q[0] > n / 2])]
    drawn += [f'<circle cx="{X(8 * k + 4, left):.0f}" cy="{V(s):.0f}" r="7" fill="#f3f1ec"/>' for k, s in enumerate(o["parts"]["up or down"])] + [f'<circle cx="{X(8 * k + 4, left):.0f}" cy="{V(s):.0f}" r="7" fill="#5cc8ff"/>' for k, s in enumerate(o["parts"]["tilt"]) if k != 3]
    drawn += [text(X(n / 2, left), V(1.0) - 12, "a turn up", 'text-anchor="middle" font-weight="600"'), text(X(n / 2, left), V(0.875), "a tilt", 'text-anchor="middle" font-weight="600" fill="#5cc8ff"'), text(X(n / 2, left), V(0.765), "the line: calculated from the left picture", f'text-anchor="middle" {grey}')]
    drawn += [text(x, top + high + 26, word, f'text-anchor="{anchor}" {grey}') for start in (first, left) for x, word, anchor in ((start, "left edge", "start"), (start + wide / 2, "middle", "middle"), (start + wide, "right edge", "end"))]
    (ROOT / "docs/listening.svg").write_text('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 950 442" font-family="Ubuntu, Segoe UI, Helvetica, Arial, sans-serif" font-size="16" fill="#f3f1ec"><rect width="950" height="442" rx="12" fill="#0f1112"/>' + "".join(drawn) + "</svg>\n")


def leaning(known, new, day="2011_09_26"):
    """Item 12 of the plan: is a part of the error KITTI's own? Written before the results, like verdict()."""
    k, right, some = known["lean"][day], lambda x: degrees(x).lstrip("+"), lambda n, whole: f"all {n}" if n == whole else f"{n}"
    text = (f"With nothing wrong, the network read {k['right'][1]} of {k['drives']} roads of 26 September as turned a little to the right, by {right(k['network'])} on average. The rules, which work in a completely different way, read {some(k['right'][0], k['drives'])} of them so, by {right(k['rules'])}. "
            "The one road of another day neither of them did. KITTI measured its sensors once for each day. If that day's measurement was a little off, then those two are right and my label is wrong.")          # label noise
    if not new:
        return text + " The blind test has eight more roads of that day, and will show whether it happens again.\n"
    n, others = new["lean"][day], [o for d, o in new["lean"].items() if d != day]
    rest = [sum(o[v] * o["drives"] for o in others) / sum(o["drives"] for o in others) for v in ("rules", "network")]
    again = min(n["right"]) >= 0.8 * n["drives"] and all(n[v] > 2 * abs(r) for v, r in zip(("rules", "network"), rest))
    return text + (f" The blind test had {n['drives']} more roads of that day, and the plan said what they should show: both leaning to the right again. " + ("They did" if again else "It isn't that simple") +
                   f". The network read {some(n['right'][1], n['drives'])} of them to the right, by {right(n['network'])} on average, the rules {some(n['right'][0], n['drives'])}, by {right(n['rules'])}. On the {sum(o['drives'] for o in others)} roads of other days it was {right(rest[1])} and {right(rest[0])}. " +
                   ("So a part of what I count as error is probably not theirs.\n" if again else "So that day's measurement explains it at best in part.\n"))


def notes(test):
    """What a reader has to know to read the big table right."""
    matter, half = test["network"]["half_that_matters"]["whole"], test["network"]["errors"][0.5]["whole"]
    text = ("In brackets: the range that fits the evidence, in 95 of 100 cases. A check compares the two sensors over 25 scenes, some 7.5 seconds of driving, and two bad ones in a row switch the light on. "
            f"Of the {half} turns by half a degree, {half - matter} are mostly a tilt and move the average dot by less than 5 pixels. The two newer versions are built to ignore those.")
    if any(test[v]["knocks"][deg][2]["whole"] for v in test["versions"] for deg in ("0.5", "1")):
        text += " In the last two rows a minute counts only if the light was still off when the knock came, so the totals differ, and a version that cries wolf a lot is spared its worst minutes. Some of those knocks hardly move the dots either."
    return f"*{text}*\n"


def promise(test):
    """Did the give or take hold on the blind roads? As in verdict(), the ranges pick the words."""
    axes = test["inside"].items()
    text = f"On the {len(test['drives'])} roads of the blind test, with nothing wrong, so many of 100 answers lay inside the give or take: " + ", ".join(f"{axis} **{100 * o['one']['part'] / o['one']['whole']:.0f}** ({100 * o['one']['low']:.0f} to {100 * o['one']['high']:.0f})" for axis, o in axes) + ". "
    below, above = [axis for axis, o in axes if o["one"]["high"] < 0.68], [axis for axis, o in axes if o["one"]["low"] > 0.68]
    if below:
        text += f"So for {' and '.join(below)} it's still too sure of itself. Or KITTI's own calibration is a little off there. This count can't tell the two apart. "
    if above:
        text += f"So for {' and '.join(above)} it's more modest than it has to be. "
    text += "" if below or above else "So the promise held, as far as these roads can show. "
    both = test["together"]
    one, was = both["wider"]["one"], both["as_it_is"]["one"]
    text += f"\n\nA whole check, {both['stretch']} times as wide as it says: **{100 * one['part'] / one['whole']:.0f}** of 100 ({100 * one['low']:.0f} to {100 * one['high']:.0f}), and {100 * was['part'] / was['whole']:.0f} as it is. "
    text += "Still too sure." if one["high"] < 0.68 else "More modest than it has to be." if one["low"] > 0.68 else "So that number held too."
    return text + " In brackets: the 95% range.\n"


def detail():
    """What may the photo at its full size be worth? Asked the cheap way: by taking detail away. The rule and all of these words were written before the two trainings."""
    logs = [[RESULTS / f"net/practice_{r}.json" for r in names] for names in (("plain", "plain_2"), ("coarse", "coarse_2"))]
    if not all(f.exists() for q in logs for f in q):
        return None, ""
    half, quarter = ([min(json.loads(f.read_text())["steps"], key=lambda x: abs(x["step"] - 16000)) for f in q] for q in logs)      # as many steps for each
    off = lambda q, k=None: sum(x["off"] if k is None else x["axes"][k] for x in q) / len(q)
    worse = off(quarter) / off(half)
    hope = off(half) / worse
    out = {"half": [round(x["off"], 3) for x in half], "quarter": [round(x["off"], 3) for x in quarter], "worse": round(worse, 3), "hope": round(hope, 3), "tilt": [round(off(q, 2), 3) for q in (half, quarter)], "sideways": [round(off(q, 1), 3) for q in (half, quarter)]}
    said = (f"With half the detail one photo is off by {' and '.join(f'{x:.2f}°' for x in out['quarter'])}, instead of {' and '.join(f'{x:.2f}°' for x in out['half'])}. That's {100 * (worse - 1):.0f}% worse. Sideways it went from {out['sideways'][0]:.3f}° to {out['sideways'][1]:.3f}°, the tilt from {out['tilt'][0]:.2f}° to {out['tilt'][1]:.2f}°. "
            + (f"So detail matters, and the full photo could bring the {off(half):.2f}° down to about {hope:.2f}°. That's the most to hope for, because such gains tend to shrink. It's worth a night.\n" if worse >= 1.25 else
               "By my rule that's too little. The size of the photo isn't what holds the network back, and I've saved myself a rebuild and a night.\n"))
    return out, said


def again(test, now):
    """The tested network file was replaced afterwards, see net/processors.py. All roads once more with the new one, check by check: what has changed?"""
    drives = (ROOT / "knock" / test["drives"]).read_text().split()
    if not all((now["folder"] / f"network/{d}.csv").exists() for d in drives):
        return None, ""
    lenses, apart_deg, moved_over, before, after = json.loads((test["folder"] / "lenses.json").read_text()), [], {}, {}, {}
    for d in drives:
        one, two = rows(test["folder"] / f"network/{d}.csv"), rows(now["folder"] / f"network/{d}.csv")
        apart_deg += [math.dist(*([r[f"err_r{a}"] for a in "xyz"] for r in q)) for q in zip(one, two)]
        before[d], after[d] = len(lights(one)[0]), len(lights(two)[0])
        if before[d] != after[d]:
            full = rows(now["folder"] / f"32bits/{d}.csv")
            moved_over[d] = [[round(r["dots_px"], 2) for r in q] for q in zip(one, two, full) if q[0]["exceeds"] != q[1]["exceeds"]]
    limit = lambda d: math.radians(ALARM) * lenses[d[:10]]["f"]
    turns = lambda folder: [(r["exceeds"] > 0) for d in drives for f in sorted((folder / "network/errors").glob(f"{d}_*.csv")) for r in rows(f) if r["injected_deg"] == 0.5 and dots_off([r[f"inj_r{a}"] for a in "xyz"], lenses[d[:10]]) >= limit(d)]
    half = [100 * sum(q) / len(q) for q in (turns(test["folder"]), turns(now["folder"]))]
    apart_deg.sort()
    out = {"roads": len(drives), "checks": len(apart_deg), "typical_deg": round(median(apart_deg), 4), "most_deg": round(apart_deg[-1], 3), "alarms": [sum(before.values()), sum(after.values())], "half": [round(x, 1) for x in half], "moved_over": moved_over}
    text = (f"The tested file still had all 8 bits, so I let the new one drive the {len(drives)} blind roads as well. A check reads {out['typical_deg']:.3f}° differently, {out['most_deg']:.2f}° at most, and of the half-degree turns that matter it notices {half[1]:.0f}% instead of {half[0]:.0f}%. ")
    first, second = out["alarms"]
    if first == second and not moved_over:
        return out, text + f"It raises the same {second} false alarms."
    if len(moved_over) != 1 or second != first + 1:
        raise SystemExit(f"again(): the sentences below are about one road and one more alarm, not {out}")
    (road, q), = moved_over.items()
    said = lambda k: " and ".join(f"{x[k]:.2f}" for x in q)
    return out, text + (f"But it raises {second} false alarms instead of {first}. On one road {len(q)} checks went from {said(0)} pixels to {said(1)}, just over the bar of 5, and the network in 32 bits reads {said(2)}. "
                        f"So the {second} is as true as the {first}: next to a limit a hair decides, and that's what the ranges are for.")


def newer(o, where):
    """The numbers of the test belong to the file that was tested. Whoever takes the one from this repository has to know what that one does."""
    if not o:
        return ""
    first, second = o["alarms"]
    than = "" if first == second else f" instead of {first}"
    as_it_is = sum(len(lights(rows(RESULTS / f"falling/now/{d}.csv"))[0]) for d in (ROOT / "knock" / THIRD["drives"]).read_text().split())      # the newer file in the newer program
    if as_it_is != second:
        raise SystemExit(f"newer(): with the program as it is now the network raises {as_it_is} false alarms, and the words below say that nothing changes")
    return (f"The network's file in this repository is newer than the one in the test, because the tested one gives other answers on older processors. On the same {o['roads']} roads the newer one raises {second} false alarms{than}, "
            f"and notices {o['half'][1]:.0f}% of the half-degree turns that matter. [Why it changed]({where}#the-same-file-another-answer)\n\n"
            f"The program is newer too. It no longer believes the GPS unit when it says that the car climbs or falls. On these roads that takes one false alarm away from the version with six fixes, and the others stay as they are. [The car that fell]({where.replace('net/README.md', 'knock/falling_car.md')})\n")


def cautious(test, out):
    """What the honest margin of a whole check would have changed on the blind roads. The tested program didn't have it yet, so this is worked out from what the network said about every photo."""
    lenses, drives, stretch = json.loads((test["folder"] / "lenses.json").read_text()), out["network"]["each"], out["together"]["stretch"]
    where, before, after, checks = {}, 0, 0, 0
    for d in drives:
        photos, seen, limit = rows(test["folder"] / f"network/photos/{d}.csv"), rows(test["folder"] / f"network/{d}.csv"), math.radians(ALARM) * lenses[d[:10]]["f"]
        lost = []
        for c in seen:
            some = [known(r) for r in photos if c["first_frame"] <= r["frame"] <= c["last_frame"]]
            lost.append(stretch * margin_px([[sum(m[a][b] for m in some) for b in range(3)] for a in range(3)], lenses[d[:10]]) >= limit)
        where |= {d: sum(lost)} if any(lost) else {}
        checks, before = checks + len(seen), before + len(lights(seen)[0])
        after += len(lights([{**c, "unsure": 1, "exceeds": 0} if q else c for c, q in zip(seen, lost)])[0])
    wrong = [d for d in where if drives[d]["alarms"]]
    return (f"On the {len(drives)} blind roads it would have changed {sum(where.values())} of {checks:,} checks to \"I can't tell\", on {len(where)} road{'' if len(where) == 1 else 's'}, and {'no light' if before == after else f'{abs(before - after)} lights'}."
            + (f" {'One of the two' if len(where) == 2 and len(wrong) == 1 else 'That'} is a road where the network also raised a false alarm. So it does know where it stands on thin ice." if wrong else ""))


def known(r):
    return [[r[f"known_{min(a, b)}{max(a, b)}"] for b in "xyz"] for a in "xyz"]


def margin(m, k):
    """The give or take about axis k, in degrees: the root of the k-th diagonal of the inverse of `known`."""
    i, j = [x for x in range(3) if x != k]
    whole = sum(m[0][a] * (m[1][(a + 1) % 3] * m[2][(a + 2) % 3] - m[1][(a + 2) % 3] * m[2][(a + 1) % 3]) for a in range(3))
    return math.sqrt((m[i][i] * m[j][j] - m[i][j] ** 2) / whole)


def inside(photos):
    """How often is the network's "give or take" true? With nothing wrong the right answer is zero, for every photo of every drive."""
    out = {}
    for k, (axis, name) in enumerate((("rx", "up or down"), ("ry", "sideways"), ("rz", "tilt"))):
        far = {d: [abs(r[axis]) / margin(known(r), k) for r in q] for d, q in photos.items()}
        out[name] = {"typical": median(abs(r[axis]) for q in photos.values() for r in q), **{word: share([(count(z, lambda x: x <= most), len(z)) for z in far.values()], WINDOW) for word, most in (("one", 1), ("two", 2))}}
    return out


def lean(folder, drives):
    """What the rules and the network read sideways with nothing wrong, as degrees to the right, by the day of the drive. KITTI measured its
    sensors once a day. If both lean the same way on every road of one day, and not on others, that day's measurement is the likely reason."""
    mean = lambda q: sum(q) / len(q)
    days = {}
    for d in drives:
        read = [[r["err_ry"] for r in rows(folder / f"{v}/{d}.csv")] for v in ("repaired", "network")]
        if all(read):
            days.setdefault(d[:10], []).append([round(mean(q), 3) for q in read])
    return {day: {"drives": len(q), "rules": round(mean([a for a, _ in q]), 3), "network": round(mean([b for _, b in q]), 3), "right": [sum(x[k] > 0 for x in q) for k in (0, 1)]} for day, q in days.items()}


def margin_px(m, lens):
    """The same margin in pixels, as give_or_take_px() in C++: along its own axes the parts are independent, so their squares add up."""
    values, axes = numpy.linalg.eigh(numpy.array(m))
    return math.sqrt(sum((dots_off([0.1 * x for x in axes[:, k]], lens) / 0.1) ** 2 / values[k] for k in range(3)))


def together(folder, drives, lenses, stretch=None):
    """The same for a whole check, which adds up 25 photos. The margin of a sum is only true if every photo makes its own mistakes
    (UDL 9.3.2, page 146). Neighbours show almost the same street and share theirs.

    `stretch` is the one factor that makes it true, found by the rule of net/widths.py: the loss is lowest at the root of the mean square."""
    photos, checks = ({d: rows(folder / f"network/{sub}{d}.csv") for d in drives} for sub in ("photos/", ""))
    far, single, summed, pixels = {}, [], [], []
    for d in drives:
        single += [[r[a] ** 2 for a in ("rx", "ry", "rz")] for r in photos[d]]
        far[d] = []
        for c in checks[d]:
            some = [known(r) for r in photos[d] if c["first_frame"] <= r["frame"] <= c["last_frame"]]
            whole = [[sum(m[a][b] for m in some) for b in range(3)] for a in range(3)]
            summed.append([c[f"err_{a}"] ** 2 for a in ("rx", "ry", "rz")])
            pixels.append(margin_px(whole, lenses[d[:10]]))
            far[d] += [abs(c[f"err_{a}"]) / margin(whole, k) for k, a in enumerate(("rx", "ry", "rz"))]
    every = [z for q in far.values() for z in q]
    mean = lambda q, k: sum(x[k] for x in q) / len(q)
    stretch = stretch or round(math.sqrt(sum(z * z for z in every) / len(every)), 2)
    within = lambda most: share([(count(z, lambda x: x <= most), len(z)) for z in far.values()], 3 * HOPS)
    return {"stretch": stretch, "worth": round(sum(mean(single, k) / mean(summed, k) for k in range(3)) / 3, 1), "largest_px": round(stretch * max(pixels), 1),
            "as_it_is": {"one": within(1), "two": within(2)}, "wider": {"one": within(stretch), "two": within(2 * stretch)}}


def taken_away():
    """The two causes the simulator had not shown: the final version on the 27 real drives seen by then, and the same without one of the two fixes. No vote."""
    if not FINAL.exists():
        return None, ("", "")
    radius = int(setting(FINAL, "--surroundings", 0))
    out = {"radius": radius}
    for name, folder, start in (("all", "surroundings", f"{radius:02d}_"), ("no surroundings", "surroundings", "00_"), ("no lasers", "lasers", "")):
        files = sorted((RESULTS / folder).glob(f"{start}2011*.csv"))
        if len(files) < 27:
            return None, ("", "")
        q = [r for f in files for r in rows(f)]
        healthy, one = [r for r in q if r["injected_deg"] == 0], [r for r in q if r["injected_deg"] == 1]
        out[name] = {"drives": len(files), "bad": count(healthy, bad), "windows": len(healthy), "fixed": count(one, lambda r: r["residual_deg"] <= 0.3), "errors": len(one),
                     "largest": round(max(r["estimate_deg"] for r in healthy), 1), "left": median([r["residual_deg"] for r in one])}
    new = {d: rows(SECOND["folder"] / f"final_{d}.csv") for d in (ROOT / "knock" / SECOND["drives"]).read_text().split()}
    large = {d: count(q, lambda r: r["error_deg"] >= ALARM) for d, q in new.items()}
    out["new roads"] = {"drives": len(new), "windows": sum(map(len, new.values())), "bad": sum(large.values()), "on": count(large.values(), bool), "voted": count((r for q in new.values() for r in q), lambda r: r["exceeds"] > 0)}
    lines = [[label, of(o["bad"], o["windows"]), f"{o['largest']:g}°", of(o["fixed"], o["errors"]), degrees(o["left"]).lstrip("+")]
             for label, o in (("everything", out["all"]), ("edges need not stand out from their surroundings", out["no surroundings"]), ("beams not traced from their own laser", out["no lasers"]))]
    return out, table(["", "healthy windows misread", "largest healthy reading", "1° errors corrected to within 0.3°", "typically left over"], lines)


def big():
    """Knocks far larger than any the settings were chosen on, on the 27 real drives seen by then."""
    lines, out = [], {}
    for v in ("old", "final"):
        files = sorted((RESULTS / "large").glob(f"{v}_2011*.csv"))
        if len(files) < 27:
            return None, ""
        q = [r for f in files for r in rows(f)]
        for deg in (2, 3, 5, 10):
            some = [r for r in q if r["injected_deg"] == deg]
            out[f"{v} {deg}"] = [count(some, lambda r: r["exceeds"] > 0), count(some, lambda r: r["residual_deg"] <= 0.3), len(some)]
    for deg in (2, 3, 5, 10):
        lines.append([f"{deg}°", *(of(out[f"{v} {deg}"][k], out[f"{v} {deg}"][2]) for k in (0, 1) for v in ("old", "final"))])
    return out, table(["knock", "flagged, before", "flagged, all six fixes", "corrected to within 0.3°, before", "corrected to within 0.3°, all six fixes"], lines)


STRAIGHT = {"left": "2° to the left", "right": "2° to the right", "up": "2° up", "down": "2° down", "tilt": "tilted by 2°"}


def straight():
    """Knocks straight along one axis, on the 37 real drives seen by now, and what the two repairs change."""
    versions = {"old": "before", "final": "all six fixes", "repaired": "repaired"}
    folder = RESULTS / "straight"
    if not all(len(list((folder / f"{v}_{k}").glob("*.csv"))) == 37 for v in versions for k in ("nothing", *STRAIGHT)):
        return None, ("", "")
    runs = {(v, k): [q for f in sorted((folder / f"{v}_{k}").glob("*.csv")) if len(q := rows(f)) > 1] for v in versions for k in ("nothing", *STRAIGHT)}   # two checks make an alarm
    out = {v: {"roads": len(runs[v, "nothing"]), "alarms": count(runs[v, "nothing"], lambda q: any(map(alarmed, q)))} for v in versions}
    for (v, k), some in runs.items():
        out[v][k] = [sum(count(q, lambda r: r["exceeds"] > 0) for q in some), sum(map(len, some))]
    lines = [["Nothing is wrong. Drives with a false alarm", *(f"{out[v]['alarms']} of {out[v]['roads']}" for v in versions)],
             ["Nothing is wrong. Checks that read as knocked", *(of(*out[v]["nothing"]) for v in versions)],
             *([f"The camera is {label}. Checks that notice", *(of(*out[v][k]) for v in versions)] for k, label in STRAIGHT.items())]
    main_table = table(["", *versions.values()], lines)

    # The same healthy checks, judged once by the angle and once by how far that moves the dots on the photo
    agree, limit_px = cut_off(ROOT / "knock/repaired_settings.txt"), {}
    def judged(q, large):
        bad_ones, streak, alarm = 0, 0, False
        for r in q:
            big = large(r)
            one = (big and r["agree_t"] >= agree) or r["lost"] > 0
            bad_ones += one
            if big and not one:
                continue                          # unsure: it neither raises nor clears the alarm
            streak = streak + 1 if one else 0
            alarm |= streak >= 2
        return bad_ones, alarm
    lines = []
    for label, large in (("turned by 0.4° or more", lambda r: r["error_deg"] >= ALARM), *((f"average dot {px:g} pixels off or more", lambda r, px=px: r["dots_px"] >= px) for px in (4, 5, 6))):
        verdicts = [judged(q, large) for q in runs["repaired", "nothing"]]
        lines.append([label, of(sum(b for b, _ in verdicts), out["repaired"]["nothing"][1]), f"{sum(a for _, a in verdicts)} of {len(verdicts)}"])
        limit_px[label] = [sum(b for b, _ in verdicts), sum(a for _, a in verdicts)]
    out["measures"] = limit_px
    return out, (main_table, table(["a check counts as bad when the camera reads", "healthy checks", "drives with a false alarm"], lines))


def left_over():
    """The drives on which the final version still raises a false alarm, and the same without the half-way step. Looked at after the test."""
    lines = []
    for f in sorted((RESULTS / "why").glob("hit_*.csv")):
        now, without = rows(SECOND["folder"] / f.name.replace("hit_", "final_")), rows(f)
        cell = lambda q: f"{'**false alarm**' if any(map(alarmed, q)) else 'quiet'}, {count(q, lambda r: r['exceeds'] > 0)} of {len(q)} checks bad"
        lines.append([f.stem[4:].replace("_drive_", " "), cell(now), cell(without)])
    return table(["drive", "all six fixes", "the same with every edge on the last ring that hit (`--place hit`)"], lines) if lines else ""


def heights():
    """Where the lasers of KITTI's lidar and of CARLA's sit, from one scan of each recording."""
    out = {}
    for name, files in (("KITTI", RESULTS.glob("lasers/heights/2011*.csv")), ("CARLA", RESULTS.glob("lasers/heights/Town*.csv"))):
        q = [r for f in sorted(files) for r in rows(f)]
        if not q:
            return None, ""
        half = {k: median(100 * r["height_m"] for r in q if (r["laser"] < 32) == (k == "upper")) for k in ("upper", "lower")}
        out[name] = {"scans": len(q) // 64, "lasers": len(q), "fit": sum(int(r["known"]) for r in q), "worst_mm": max(1000 * r["leftover_m"] for r in q), **half}
    return out, table(["", "scans", "upper 32 lasers", "lower 32 lasers", "worst fit to a cone"],
                      [[k, o["scans"], f"{o['upper']:.1f} cm".replace("-0.0", "0.0"), f"{o['lower']:.1f} cm".replace("-0.0", "0.0"), f"{o['worst_mm']:.1f} mm"] for k, o in out.items()])


def picture(test, versions=("old", "final")):
    """Every check of every drive in the second blind test, before and after, as one SVG for the README."""
    text = lambda x, y, words, extra="": f'<text x="{x}" y="{y}" {extra}>{words}</text>'
    top, row, step, n = 92, 30, 17, len(test["drives"])
    columns = dict(zip(versions, (150, 690)))
    look = dict(zip(versions, (("Before", "#ff8a5c"), ("After all six fixes", "#7fd6a4"))))
    out = [text(columns[v], 40, look[v][0], 'font-size="24" font-weight="600" fill="#f3f1ec"') + text(columns[v], 66, f"false alarm on {test['alarms'][v]} of {n} drives", f'fill="{look[v][1]}"') for v in versions]
    for i, one in enumerate(test["drives"]):
        y = top + i * row
        out.append(text(28, y + 15, one["drive"][5:].replace("_drive_", " ").replace("_", "/")))
        for v, x in columns.items():
            for k, (seconds, degrees_read, counts, alarm, unsure) in enumerate(one[v]):
                fill_with = 'fill="#ff8a5c"' if counts else 'fill="none" stroke="#ff8a5c" stroke-width="1.5"' if unsure else 'fill="#4d6a5a"'
                out.append(f'<rect x="{x + k * step}" y="{y + 2}" width="13" height="16" rx="3" {fill_with}/>' + (f'<rect x="{x + k * step - 1}" y="{y + 1}" width="15" height="18" rx="4" fill="none" stroke="#f3f1ec" stroke-width="2"/>' if alarm else ""))
            if not one[v]:
                out.append(text(x, y + 15, "the car hardly moved, so no check", 'fill="#a9aeae"'))
    y = top + n * row + 24
    for x, fill_with, words in ((28, 'fill="#4d6a5a"', "reads fine"), (150, 'fill="#ff8a5c"', "reads as knocked"), (320, 'fill="none" stroke="#ff8a5c" stroke-width="1.5"', "the scenes disagree, so it doesn't count"), (640, 'fill="none" stroke="#f3f1ec" stroke-width="2"', "the alarm is on")):
        out.append(f'<rect x="{x}" y="{y - 13}" width="13" height="16" rx="3" {fill_with}/>' + text(x + 22, y, words, 'fill="#a9aeae"'))
    w, h = 1200, y + 28
    (ROOT / "docs/blind.svg").write_text(f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" font-family="Ubuntu, Segoe UI, Helvetica, Arial, sans-serif" font-size="16" fill="#f3f1ec">'
                                         f'<rect width="{w}" height="{h}" rx="12" fill="#0f1112"/>' + "".join(out) + "</svg>\n")


def whiskers(test, file):
    """The third test at a glance: one dot per version, with its 95% range. Left, how often the light comes on for nothing. Right, how many checks notice half a degree."""
    text = lambda x, y, words, extra="": f'<text x="{x:.0f}" y="{y:.0f}" {extra}>{words}</text>'
    versions, soft = test["versions"], 'fill="#a9aeae"'
    colour = {"old": "#ff8a5c", "final": "#a9aeae", "repaired": "#7fd6a4", "network": "#5cc8ff"}
    false, half = {v: test[v]["alarms"][2] for v in versions}, {v: test[v]["half_that_matters"] for v in versions}
    most = max(o["high"] for o in false.values())
    step = next((s for s in (0.5, 1, 2, 5, 10, 20) if most / s <= 5), 50)
    top, row, end = 112, 52, math.ceil(most / step) * step
    panels = ((210, 420, "False alarms in ten minutes", "nothing is wrong, so fewer is better", lambda v: v / end, [k * step for k in range(round(end / step) + 1)], {v: (o["rate"], o["low"], o["high"]) for v, o in false.items()}, lambda v: f"{v:.1f}", lambda v: f"{v:g}"),
              (740, 340, "Checks that notice 0.5°", "where the dots miss by 5 pixels or more", lambda v: v, [0, 0.25, 0.5, 0.75, 1], {v: (o["part"] / o["whole"], o["low"], o["high"]) for v, o in half.items()}, lambda v: f"{100 * v:.0f}%", lambda v: f"{100 * v:.0f}%"))
    low = top + len(versions) * row
    out = [text(28, top + i * row + 22, LABEL[v].replace("before", "first version"), f'fill="{colour[v]}" font-weight="600"') for i, v in enumerate(versions)]
    for left, wide, title, told, at, ticks, values, say, tick in panels:
        out += [text(left, 40, title, 'font-size="22" font-weight="600" fill="#f3f1ec"'), text(left, 66, told, soft)]
        for t in ticks:
            x = left + wide * at(t)
            out += [f'<line x1="{x:.0f}" x2="{x:.0f}" y1="{top - 14}" y2="{low - 8}" stroke="#2f3537"/>', text(x, low + 16, tick(t), f'text-anchor="middle" {soft}')]
        for i, v in enumerate(versions):
            y, (middle, a, b) = top + i * row + 16, values[v]
            out += [f'<line x1="{left + wide * at(a):.1f}" x2="{left + wide * at(b):.1f}" y1="{y}" y2="{y}" stroke="{colour[v]}" stroke-width="5" stroke-linecap="round" opacity=".45"/>', f'<circle cx="{left + wide * at(middle):.1f}" cy="{y}" r="8" fill="{colour[v]}"/>',
                    text(left + wide + 22, y + 6, say(middle), f'fill="{colour[v]}" font-weight="600"')]
    h = low + 36
    (ROOT / file).write_text(f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1170 {h}" font-family="Ubuntu, Segoe UI, Helvetica, Arial, sans-serif" font-size="17" fill="#f3f1ec"><rect width="1170" height="{h}" rx="12" fill="#0f1112"/>' + "".join(out) + "</svg>\n")


# ---- the network, on the ten roads that are for choosing and comparing

def slope(x, y):
    """The share of x that y shows, as a straight line through both."""
    a, b = sum(x) / len(x), sum(y) / len(y)
    return sum((p - a) * (q - b) for p, q in zip(x, y)) / sum((p - a) ** 2 for p in x)


def words(path, but=("knock", "road", "frame", "shown", "turned")):
    return [{k: (v if k in but else float(v)) for k, v in r.items()} for r in csv.DictReader(open(path))]


def learned():
    """The exam and the cheating test of each network, and what the way into the car cost."""
    folder, runs = RESULTS / "net", [r for r in RUNS if (RESULTS / f"net/exam_{r}.csv").exists() and (RESULTS / f"net/cheat_{r}.csv").exists()]
    if not runs:
        return None, {}
    exams, cheats = {r: words(folder / f"exam_{r}.csv") for r in runs}, {r: words(folder / f"cheat_{r}.csv") for r in runs}
    out = {"runs": runs, "exam": {r: {k: [count(q := [x for x in exams[r] if x["knock"] == k], lambda x: x["bad"] > 0), len(q)] for k in dict.fromkeys(x["knock"] for x in exams[r])} for r in runs}, "cheat": {}}
    for r in runs:
        out["cheat"][r] = {}
        for shown, turned in dict.fromkeys((x["shown"], x["turned"]) for x in cheats[r]):
            q = [x for x in cheats[r] if (x["shown"], x["turned"]) == (shown, turned)]
            out["cheat"][r][f"{shown}, {turned} turned"] = {"reads": {name: 100 * slope([x[f"true_{a}"] for x in q], [x[f"says_{a}"] for x in q]) for name, a in (("up or down", "rx"), ("sideways", "ry"), ("tilt", "rz"))},
                                      "off": median(math.dist([x[f"true_{a}"] for a in ("rx", "ry", "rz")], [x[f"says_{a}"] for a in ("rx", "ry", "rz")]) for x in q),
                                      "says": median(x["give_or_take_rx"] for x in q), "says_all": median(math.hypot(*(x[f"give_or_take_{a}"] for a in ("rx", "ry", "rz"))) for x in q)}
    out["always_zero"] = median(math.hypot(*(x[f"true_{a}"] for a in ("rx", "ry", "rz"))) for x in cheats[runs[0]])
    out["black"] = {r: [[round(-x["true_rx"], 2), round(-x["says_rx"], 2)] for x in cheats[r] if x["shown"] == "black photo"] for r in dict.fromkeys((runs[0], runs[-1]))}   # up is up. The dots were turned, for both
    tables, name = {}, lambda k: "Nothing is wrong" if k == "nothing wrong" else f"Turned {k.split()[0]}° to the {k.split()[1]}" if k.split()[1] in ("left", "right") else f"Tilted by {k.split()[0]}°" if k.split()[1] == "tilt" else f"Turned {k.split()[0]}° {k.split()[1]}"
    order = ["nothing wrong", *(f"{deg} {way}" for deg in ("0.5", "1", "2") for way in ("left", "right", "up", "down", "tilt"))]
    alone = [x["road"] for x in exams[runs[0]] if x["knock"] == "nothing wrong"]
    out["checks"] = {"all": len(alone), "separate": sum((alone.count(road) - 1) // 5 + 1 for road in set(alone))}       # 25 photos each, a new one every 5
    if (folder / "processors.json").exists():
        out["processors"] = p = json.loads((folder / "processors.json").read_text())
        kinds = list(p["7 bits"])
        tables["processors"] = table(["Away from PyTorch's answer, at most, in seven knocks", *kinds], [[name, *(f"{'**' * (not o[k]['passes'])}{o[k]['most_deg']:.2f}°, its give or take by {100 * o[k]['width_off']:.0f}%{'**' * (not o[k]['passes'])}" for k in kinds)] for name, o in (("weights in 8 bits", p["8 bits"]), ("weights in 7 bits", p["7 bits"]))])
    tables["exam"] = table(["Checks that say “knocked”", *(RUNS[r] for r in runs)], [[name(k), *(of(*out["exam"][r][k]) for r in runs)] for k in order if k in out["exam"][runs[0]]])
    small = lambda x: f"{x:.0f}" if x >= 9.95 else f"{x:.1f}"
    tell = lambda c: f"{small(c['off'])}° off, says ±{small(c['says_all'])}°"
    seen = (("Everything", "the photo, as in a car", "everything, photo turned"), ("A black photo", "the dots", "black photo, dots turned"), ("The photo of another road", "the dots", "wrong photo, dots turned"),
            ("The photo of another road", "that photo", "wrong photo, photo turned"), ("No dots", "the photo", "no dots, photo turned"))
    tables["cheat"] = table(["What it gets to see", "What was turned", *(RUNS[r] for r in runs)], [[label, turned, *(tell(out["cheat"][r][k]) for r in runs)] for label, turned, k in seen] + [["Nothing, and says 0° every time", "", *[f"{small(out['always_zero'])}° off"] * len(runs)]])
    if (folder / "widths.json").exists():
        out["widths"] = w = json.loads((folder / "widths.json").read_text())
        some = lambda name: [f"{100 * w[name][k]:.0f}" for k in (1, 3)]
        tables["widths"] = table(["Of 100 true answers, so many lie", "should be", "roads it practised on", "new roads", f"new roads, all widths × {w['stretch']:.2f}"],
                                 [[label, *cells] for label, *cells in zip(("inside its give or take", "inside twice as much"), *map(some, ("should", "practised", "before", "after")))])
    if (folder / "same.json").exists() and (folder / "time_int8.txt").exists():
        clock = lambda f: {k: [float(x) for x in re.findall(r"([\d.]+) ms", line)] for k, line in re.findall(r"^(read and draw|network): (.*)$", (folder / f).read_text(), re.M)}
        out["same"], out["time"] = json.loads((folder / "same.json").read_text()), {k: clock(f"time_{k}.txt") for k in ("float", "int8")}
        weight, same = {k: b / 1e6 for k, b in out["same"]["bytes"].items()}, out["same"]["drives"]
        tables["car"] = table(["", "32 bits", "8 bits"], [["Size", *(f"{weight[k]:.1f} MB" for k in ("float", "int8"))],
                                                          ["The network for one photo, typical", *(f"{out['time'][k]['network'][0]:.0f} ms" for k in ("float", "int8"))], ["The slowest in a hundred", *(f"{out['time'][k]['network'][1]:.0f} ms" for k in ("float", "int8"))],
                                                          *([f"Away from PyTorch's answer, typical ({d.replace('_drive_', ' ')}, {s['int8']['photos']} photos)", *(f"{s[k]['typical_deg']:.3f}°" for k in ("float", "int8"))] for d, s in same.items())])
    return out, tables


def ablation():
    """The same practice with the loss as it is in the book and with a weight in it, from the same random starts. A table, and docs/losses.svg."""
    logs = {name: [json.loads((RESULTS / f"net/practice_{r}.json").read_text())["steps"] for r in runs] for name, runs in (("the loss as it is in the book", ("plain", "plain_2")), ("each vote weighted by its σ", ("second", "patient_2")))}
    steps = min(q[-1]["step"] for v in logs.values() for q in v) // 1000 * 1000                     # the clock ends a run, so compare them after the same number of steps
    at = lambda q: min(q, key=lambda x: abs(x["step"] - steps))["off"]
    text = lambda x, y, words, extra="": f'<text x="{x:.0f}" y="{y:.0f}" {extra}>{words}</text>'
    left, right, top, foot, end, low, high = 70, 850, 86, 380, 17500, 0.25, 0.75
    X, Y = lambda v: left + v / end * (right - left), lambda v: top + (high - max(low, min(high, v))) / (high - low) * (foot - top)
    out = [text(left, 40, "Off on roads it never practised on", 'font-size="22" font-weight="600" fill="#f3f1ec"')]
    for v in (0.3, 0.4, 0.5, 0.6, 0.7):
        out += [f'<line x1="{left}" x2="{right}" y1="{Y(v):.0f}" y2="{Y(v):.0f}" stroke="#2f3537"/>', text(left - 10, Y(v) + 5, f"{v:.1f}°", 'text-anchor="end" fill="#a9aeae"')]
    out += [text(X(v), foot + 26, f"{v:,}", f'text-anchor="{"middle" if v else "start"}" fill="#a9aeae"') for v in (0, 5000, 10000, 15000)] + [text((left + right) / 2, foot + 50, "steps of practice", 'text-anchor="middle" fill="#a9aeae"')]
    ends = []
    for (name, runs), colour, short in zip(logs.items(), ("#7fd6a4", "#ff8a5c"), ("the book's loss", "with the trick")):
        for k, q in enumerate(runs):
            points = " ".join(f"{X(x['step']):.1f},{Y(x['off']):.1f}" for x in q if x["off"] <= high)
            out.append(f'<polyline points="{points}" fill="none" stroke="{colour}" stroke-width="3" stroke-linejoin="round"{"" if k == 0 else ' stroke-dasharray="9 6"'}/>')
            ends.append([Y(q[-1]["off"]), X(q[-1]["step"]), f"{short}, {('first', 'second')[k]} start: {q[-1]['off']:.2f}°", colour])
    ends.sort()
    for i in range(1, len(ends)):
        ends[i][0] = max(ends[i][0], ends[i - 1][0] + 23)                                           # labels must not lie on each other
    out += [text(right + 12, y + 5, words, f'fill="{colour}"') for y, _, words, colour in ends]
    (ROOT / "docs/losses.svg").write_text(f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1160 450" font-family="Ubuntu, Segoe UI, Helvetica, Arial, sans-serif" font-size="16" fill="#f3f1ec"><rect width="1160" height="450" rx="12" fill="#0f1112"/>' + "".join(out) + "</svg>\n")
    return {"steps": steps, **{k: [round(at(q), 3) for q in v] for k, v in logs.items()}}, table([f"How far off on new roads, after {steps:,} steps", "first random start", "second random start"], [[k, *(f"{at(q):.2f}°" for q in v)] for k, v in logs.items()])


def worth():
    """What are more roads worth? The rule of UDL 8.2 and 8.3.1, worked out from the two runs on all 27 roads before the others were started. Then the others."""
    runs = {27: ("plain", "plain_2"), 14: ("roads_14", "roads_14_2"), 7: ("roads_7", "roads_7_2")}
    logs = {n: [json.loads(f.read_text()) for f in (RESULTS / f"net/practice_{r}.json" for r in names) if f.exists()] for n, names in runs.items()}
    at = {n: [min(o["steps"], key=lambda x: abs(x["step"] - 16000)) for o in q] for n, q in logs.items()}     # as many steps for each
    new, known = (sum(x[k] for x in at[27]) / len(at[27]) for k in ("off", "practised"))
    rule = {n: math.sqrt(known ** 2 + (new ** 2 - known ** 2) * 27 / n) for n in (7, 14, 27, 54, 108)}       # what is left on known roads stays, the rest shrinks with 1/roads
    cell = lambda n, k: f"{at[n][k]['off']:.2f}°" if len(at.get(n, [])) > k else ""
    out = {"new": round(new, 3), "known": round(known, 3), "rule": {n: round(v, 3) for n, v in rule.items()}, "runs": {n: [[round(x["off"], 3), round(x["practised"], 3)] for x in q] for n, q in at.items()}}
    shown = table(["Practised on", "the rule says", "first random start", "second random start"], [[f"{n} roads", f"{v:.2f}°" if n != 27 else "", cell(n, 0), cell(n, 1)] for n, v in rule.items()])
    if min(len(q) for q in at.values()) < 2:
        return out, shown
    came = lambda n: " and ".join(f"{x['off']:.2f}°" for x in at[n])
    if max(x["off"] for n in (7, 14) for x in at[n]) >= rule[14]:
        raise SystemExit("worth(): the sentences below say that the rule was wrong, and these numbers don't")
    out["blame"], why = blame()
    return out, shown + (f"\n**The rule was wrong.** For 14 roads it said {rule[14]:.2f}°, and the two runs came out at {came(14)}. For 7 roads it said {rule[7]:.2f}°, and it was {came(7)}.\n\n" + why)


def blame():
    """Why the rule was wrong: the three sources of error in UDL 8.2, one after the other. Measured by net/unseen.py."""
    o = json.loads((RESULTS / "net/unseen.json").read_text())
    each = {kind: {name: [sum(v[n]) / 2 for n in ("7", "14")] for name, v in q.items()} for kind, q in o["each"].items()}         # both random starts together
    on = {kind: [sum(o["mean"][kind][n]) / 2 for n in ("7", "14")] for kind in each}
    twins = {axis: v["shared"] for axis, v in o["shared"]["check roads"]["27"].items()}
    driven = [v for v in o["whole_road"].values() if v["rules"] is not None]                                                       # the rules say nothing about a parked car
    rules, nets = max(abs(v["rules"]) for v in driven), max(abs(x) for v in driven for n in ("7", "14") for x in v[n])
    lean = [sum(abs(x) for v in o["whole_road"].values() for n in ("7", "14") for x in v[n + kind]) / (4 * len(o["whole_road"])) for kind in ("", " brighter")]
    everyone = [v for q in each.values() for v in q.values()]
    easy = [v for v in everyone if v[0] <= 0.3]
    floor = median([v[1] for v in easy])
    few = lambda n: "one two three four five six seven eight nine ten".split()[n - 1]
    if twins["tilt"] < 0.8 or nets < 3 * rules or on["other roads"][1] > 0.85 * on["other roads"][0] or max(abs(b - a) for a, b in easy) > 0.05 or abs(lean[1] - lean[0]) > 0.1 * lean[0]:
        raise SystemExit("blame(): the sentences below don't fit these numbers any more")
    out = {"photos": o["photos"], "shared": twins, "on": {k: [round(x, 3) for x in v] for k, v in on.items()}, "each": {kind: {n: [round(x, 3) for x in v] for n, v in q.items()} for kind, q in each.items()},
           "whole_road": {n: {"rules": v["rules"], "networks": v["7"] + v["14"]} for n, v in o["whole_road"].items()}, "lean": [round(x, 3) for x in lean], "rules_most": rules, "networks_most": nets, "floor": round(floor, 2), "easy": {kind: count(q.values(), lambda v: v[0] <= 0.3) for kind, q in each.items()}}
    blame_picture(out)
    return out, ("**Where I went wrong.** I had taken the error on known roads for the part that more roads can't remove. But a network learns its practice roads by heart, so that number is far too good. There are three sources of error (UDL 8.2, page 122), and I should have asked each of them:\n\n"
                 f"- **Variance:** does it change from one training to the next? Hardly. Two networks with different random starts share {100 * twins['tilt']:.0f}% of their squared error in the tilt, and {100 * twins['sideways']:.0f}% sideways. So averaging several of them wouldn't help much either (UDL 9.3.2, page 146).\n"
                 f"- **Noise:** is my label wrong? For the tilt, no. With nothing wrong, the networks read some roads as tilted from beginning to end, by up to {nets:.1f}°, and they agree with each other. The rules, which work in a completely different way, never read more than {math.ceil(100 * rules) / 100:.2f}° on those roads. (On one road the rules did agree with the networks. There the label was right too, but [the dots were wrong](#why-that-one-road).)\n"
                 "- **Bias:** what every network gets wrong that is made and trained like this one. That's what is left.\n\n"
                 f"What makes them lean I don't know yet. The road where they lean most has deep shade on one side, and a tilt can only be seen from both. So I lifted the shadows and asked again: {lean[1]:.2f}° on average instead of {lean[0]:.2f}°. It isn't the shade.\n\n"
                 "![Left: two networks miss the tilt of the same photos in the same way. Right: more practice roads help on the roads where the network does badly, and not on the others](../docs/blame.svg)\n\n"
                 f"**More roads still help where it does badly.** The networks from 7 and from 14 roads have never seen {len(each['other roads'])} of the other practice roads either, so those became a second exam. There, twice the roads brought {on['other roads'][0]:.2f}° down to {on['other roads'][1]:.2f}°. Where the network already is at about {floor:.2f}°, more roads change nothing. {few(out['easy']['check roads']).capitalize()} of my ten check roads are like that, but only {few(out['easy']['other roads'])} of the other {len(each['other roads'])}.\n\n"
                 f"So I wouldn't send a driver out for more streets like these, but I would for those where the network still fails. And to get below {floor:.2f}°, the recipe has to change: the loss, the turns it practises with, the size of the photo. [unseen.py](unseen.py)\n")


def blame_picture(o):
    """docs/blame.svg: every photo with the error of two networks, and every road with 7 and with 14 roads of practice."""
    text = lambda x, y, words, extra="": f'<text x="{x:.0f}" y="{y:.0f}" {extra}>{words}</text>'
    grey, W, top, size = 'fill="#a9aeae"', 920, 96, 330
    X, Y = lambda v: 60 + (max(-1.2, min(1.2, v)) + 1.2) / 2.4 * size, lambda v: top + (1.2 - max(-1.2, min(1.2, v))) / 2.4 * size
    drawn = [text(60, 40, "Two networks, the same photos", 'font-size="22" font-weight="600"'), text(60, 66, "how far each of them misses the tilt", grey)]
    drawn += [f'<line x1="{X(-1.2):.0f}" x2="{X(1.2):.0f}" y1="{Y(0):.0f}" y2="{Y(0):.0f}" stroke="#2f3537"/><line x1="{X(0):.0f}" x2="{X(0):.0f}" y1="{Y(1.2):.0f}" y2="{Y(-1.2):.0f}" stroke="#2f3537"/><line x1="{X(-1.2):.0f}" x2="{X(1.2):.0f}" y1="{Y(-1.2):.0f}" y2="{Y(1.2):.0f}" stroke="#a9aeae" stroke-dasharray="3 7"/>']
    drawn += [f'<path d="{"".join(f"M{X(a):.0f} {Y(b):.0f}h0" for a, b in o["photos"])}" stroke="#5cc8ff" stroke-width="7" stroke-linecap="round" opacity=".5"/>']
    drawn += [text(X(v), top + size + 24, f"{v:+d}°".replace("+0", "0").replace("-", "−"), f'text-anchor="middle" {grey}') for v in (-1, 0, 1)] + [text(X(1.2), top + size + 48, "the first network", f'text-anchor="end" {grey}'), text(X(-1.2) + 6, top + 14, "the second", grey)]
    U, V = lambda v: 540 + (v - 0.1) / 0.85 * size, lambda v: top + (0.95 - v) / 0.85 * size
    drawn += [text(540, 40, "Do more roads help?", 'font-size="22" font-weight="600"'), text(540, 66, "every dot is a road that they never saw", grey)]
    drawn += [f'<line x1="{U(0.1):.0f}" x2="{U(0.95):.0f}" y1="{V(v):.0f}" y2="{V(v):.0f}" stroke="#2f3537"/>{text(532, V(v) + 5, f"{v}°", f"text-anchor='end' {grey}")}{text(U(v), top + size + 24, f"{v}°", f"text-anchor='middle' {grey}")}' for v in (0.2, 0.4, 0.6, 0.8)]
    drawn += [f'<line x1="{U(0.1):.0f}" x2="{U(0.95):.0f}" y1="{V(0.1):.0f}" y2="{V(0.95):.0f}" stroke="#a9aeae" stroke-dasharray="3 7"/>', text(U(0.66), V(0.84), "no gain", f'text-anchor="end" {grey}')]
    drawn += [f'<circle cx="{U(a):.0f}" cy="{V(b):.0f}" r="7" {look}/>' for kind, look in (("other roads", 'fill="#7fd6a4"'), ("check roads", 'fill="#f3f1ec"')) for a, b in o["each"][kind].values()]
    drawn += [text(U(0.95), V(0.3), "my ten check roads", 'text-anchor="end"'), text(U(0.95), V(0.24), f"{len(o['each']['other roads'])} other roads", 'text-anchor="end" fill="#7fd6a4"'), text(U(0.95), top + size + 48, "off with 7 practice roads", f'text-anchor="end" {grey}'), text(U(0.1) + 6, top + 14, "with 14", grey)]
    (ROOT / "docs/blame.svg").write_text(f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} 492" font-family="Ubuntu, Segoe UI, Helvetica, Arial, sans-serif" font-size="16" fill="#f3f1ec"><rect width="{W}" height="492" rx="12" fill="#0f1112"/>' + "".join(drawn) + "</svg>\n")


def reading(c):
    """How much of a turn up or down it read, in words. A minus sign means that it went the other way."""
    x = c["reads"]["up or down"]
    return f"{abs(x):.0f}% of the turn" + (", the wrong way" if x < -2 else "")


def caught(net):
    """What two networks read off a black photo, and how sure they are of it, as one SVG. Both get the same trap: the dots turned along."""
    text = lambda x, y, words, extra="": f'<text x="{x:.0f}" y="{y:.0f}" {extra}>{words}</text>'
    out, wide, high = [], 460, 300
    for i, (run, title, colour) in enumerate(((net["runs"][0], "The first network", "#ff8a5c"), (net["runs"][-1], "The one we use", "#5cc8ff"))):
        q, c = net["black"][run], net["cheat"][run]["black photo, dots turned"]
        left, top, share = 80 + i * 590, 100, c["reads"]["up or down"] / 100
        x, y = lambda v: left + (v + 3.6) / 7.2 * wide, lambda v: top + (3.6 - max(-3.6, min(3.6, v))) / 7.2 * high
        out += [text(left, 40, title, 'font-size="24" font-weight="600" fill="#f3f1ec"'), text(left, 68, f"reads {reading(c)}, and says give or take {c['says']:.{int(c['says'] < 2)}f}°", f'fill="{colour}"')]
        steps = [v / 10 for v in range(-36, 37)]
        out.append('<polygon points="' + " ".join(f"{x(v):.0f},{y(share * v + way * c['says']):.0f}" for way, line in ((1, steps), (-1, steps[::-1])) for v in line) + f'" fill="{colour}" opacity=".16"/>')
        for v in (-3, 0, 3):
            word = lambda v: f"{abs(v)}° {'up' if v > 0 else 'down'}" if v else "0°"
            out += [f'<line x1="{left}" x2="{left + wide}" y1="{y(v):.0f}" y2="{y(v):.0f}" stroke="#2f3537"/>', text(left - 10, y(v) + 5, word(v), 'text-anchor="end" fill="#a9aeae"'), text(x(v), top + high + 26, word(v), 'text-anchor="middle" fill="#a9aeae"')]
        out += [f'<line x1="{x(-3.4):.0f}" y1="{y(-3.4):.0f}" x2="{x(3.4):.0f}" y2="{y(3.4):.0f}" stroke="#a9aeae" stroke-width="2" stroke-dasharray="6 6"/>', text(x(2.2) - 12, y(2.2), "if it knew", 'text-anchor="end" fill="#a9aeae"')]
        out += [f'<circle cx="{x(true):.1f}" cy="{y(max(-3.5, min(3.5, says))):.1f}" r="2.6" fill="{colour}" opacity=".7"/>' for true, says in q]
        out.append(text(left + wide / 2, top + high + 52, "how far the dots were really turned", 'text-anchor="middle" fill="#a9aeae"'))
    (ROOT / "docs/cheat.svg").write_text(f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1160 470" font-family="Ubuntu, Segoe UI, Helvetica, Arial, sans-serif" font-size="16" fill="#f3f1ec"><rect width="1160" height="470" rx="12" fill="#0f1112"/>' + "".join(out) + "</svg>\n")


def causes(speed, wall, place_count, vote, away):
    """The README's short version: what fools the monitor, what showed it, and what fixes it."""
    rec, cor = speed["middle"]["recorded"], speed["middle"]["corrected"]
    hit, half = wall["all"]["hit"], wall["all"]["boundary"]
    one, many = place_count[0], place_count[-1]
    now, no_look, no_trace = away["all"], away["no surroundings"], away["no lasers"]
    return table(["What fooled it", "How it shows, with nothing wrong", "The fix"], [
        ["**The lidar turns while the car drives.** It sees the left a moment before the photo and the right a moment after, so the dots slide as if the camera had been turned.",
         f"Same street, same photos: the sideways reading goes from {degrees(rec[0])} standing still to {degrees(rec[-1])} at {SPEEDS[-1]} km/h.",
         f"Move every point to where it was at the moment of the photo (`--sweep cw`). At {SPEEDS[-1]} km/h it reads {degrees(cor[-1])}."],
        ["**The last laser ring to hit a wall lands just under its top edge**, never above it. Along a wall every scene is wrong the same way.",
         f"{hit['bad']} of {hit['windows']} checks read as knocked.", f"Put the edge half-way to the ring that passed over it (`--place boundary`). Then it is {half['bad']} of {half['windows']}."],
        ["**A parked car sees one scene 25 times.** The monitor adds up 25 scenes so that their oddities average out, and here nothing does.",
         f"{percent(one['bad'], one['windows'])} of checks read as knocked with one place in the window, {percent(many['bad'], many['windows'])} with 25.", "Count a scene only once the car has moved a metre (`--min-travel 1`)."],
        ["**A few odd scenes can outweigh all the others.** A real knock is wrong in every scene.",
         f"Of the {vote['healthy_windows']} checks with the fixes above, {len(vote['healthy'])} still read as knocked.", f"Let every scene vote, and ignore a reading they don't back (`--min-agreement {vote['cut']:g}`). That leaves {vote['healthy_kept']}, and keeps {percent(vote['hurt_kept'], len(vote['hurt']))} of the real errors found. With all six fixes the cut-off is {cut_off(FINAL):g}."],
        ["**Leaves have edges everywhere.** The score adds up the edges under all the dots, so sliding them onto a tree pays, and so does turning more of them into the picture.",
         f"This had not come up in the simulator. On the real drives, without this fix, {percent(no_look['bad'], no_look['windows'])} of checks read as knocked.",
         f"Count an edge only for how far it stands out from the {away['radius']} pixels around it (`--surroundings {away['radius']}`). That leaves {percent(now['bad'], now['windows'])}."],
        ["**A real lidar does not shine from one point.** KITTI's lasers sit 12 or 20 cm above the point the scan is measured from. Seen from there, the ring that passed over a near edge can seem to run below it, and half-way goes the wrong way.",
         f"It could not show in CARLA, where every laser is at that point. On the real drives, without this fix, {percent(no_trace['bad'], no_trace['windows'])} of checks read as knocked.",
         f"Measure where each laser sits from the scan itself, and follow the beam from there (`--place beam`). That leaves {percent(now['bad'], now['windows'])}. What remains of a one-degree error after correcting it falls from {degrees(no_trace['left']).lstrip('+')} to {degrees(now['left']).lstrip('+')}."]]) + "\n" + seen_before(away)


def overlap():
    """Do the drives of the third blind test go down streets that had been used before? knock/overlap.py looked it up by GPS."""
    q = [r for r in csv.DictReader(open(RESULTS / "overlap.csv")) if r["test"] == "blind3"]
    met = [int(r["beside_any_seen"]) / int(r["frames"]) for r in q if int(r["beside_any_seen"])]
    return f"{len(q) - len(met)} of the {len(q)} drives of the third test never come within 20 metres of a street that had been used before" + (f". {'The last one does' if len(met) == 1 else 'The others do'} for {100 * max(met):.0f}% of its photos{' at most' if len(met) > 1 else ''}." if met else ".")


def seen_before(away):
    """The settings were chosen on these drives, so what is left there is too good to be true. Say what it was on new ones."""
    now, new = away["all"], away["new roads"]
    words = {1: "one", 2: "two", 3: "three", 4: "four"}
    return (f"The {percent(now['bad'], now['windows'])} at the end is from the {now['drives']} drives on which the settings were chosen, so it flatters them. On the ten new drives of the second blind test, {percent(new['bad'], new['windows'])} of checks read that much with all six fixes, "
            f"every one of them on {words.get(new['on'], new['on'])} of the ten. After the vote it was {percent(new['voted'], new['windows'])}.\n")


def readme_results(last):
    """Compare the frozen detectors on both the full test and the visible-shift subset."""
    rules, net = last["repaired"], last["network"]
    alarms = [method["alarms"][2] for method in (rules, net)]
    if alarms[0]["minutes"] != alarms[1]["minutes"]:
        raise ValueError("README comparison requires equal monitoring time")

    def score(result):
        found, total = result["part"], result["whole"]
        return f"{found}/{total} ({percent(found, total)})"

    text = (f"I simulated 0.5° rotations on **{len(last['drives'])} held-out KITTI drives** from one car. "
            "The baseline matches image edges to jumps in LiDAR depth.")
    if rules["errors"][0.5]["part"] > net["errors"][0.5]["part"]:
        text += " It caught more turns than the network."
    text += "\n\n" + table(["Blind test", "Edge matching", "Neural net"], [
        ["0.5° turns detected", score(rules["errors"][0.5]), score(net["errors"][0.5])],
        ["Subset with ≥5 px shift", score(rules["half_that_matters"]), score(net["half_that_matters"])],
        [f"False alarms in {alarms[0]['minutes']:.0f} min", alarms[0]["events"], alarms[1]["events"]],
    ])
    if replay := last.get("again"):
        text += ("\nAfter a [fix for older CPUs](net/README.md#the-same-file-another-answer), the bundled model detected "
                 f"**{replay['half'][1]:.0f}%** of the ≥5 px subset and raised **{replay['alarms'][1]} false alarms** on the same drives.\n")
    return text


def fill(path, parts):
    text = path.read_text()
    for name, body in parts.items():
        text, n = re.subn(rf"(<!-- begin {name} -->\n?).*?(<!-- end {name} -->)", lambda m: m[1] + body + m[2], text, flags=re.S)
        if n != 1:
            raise SystemExit(f"{path.name} should have one place for {name!r}, found {n}")
    path.write_text(text)


def main():
    cut, place = cut_off(SETTINGS), setting(SETTINGS, "--place", "hit")
    speed, speed_table = speeds()
    place_count, place_table = places()
    wall, wall_table = walls()
    vote, vote_table = agreement(cut, place)
    knock, knock_table = knocks()
    away, away_table = taken_away()
    sits, sits_table = heights()
    large, big_table = big()
    along, along_tables = straight()
    first, first_tables = blind(FIRST)
    second, second_tables = blind(SECOND)
    rehearsed, rehearsed_tables = third(REHEARSAL)
    last, last_tables = third({**THIRD, "stretch": rehearsed["together"]["stretch"]})   # found on roads seen before, tried on new ones
    net, net_tables = learned()
    if net:
        net["worth"], worth_table = worth()
        net["detail"], detail_said = detail()
    if last:
        last["moved"], moved_table, moved_said = moved(THIRD)
        last["again"], again_said = again(THIRD, AGAIN)
    (ROOT / "docs/data/results.json").write_text(json.dumps({"speed": speed, "places": place_count, "walls": wall, "agreement": vote, "knocks": knock, "blind": first, "blind2": second, "rehearsal": rehearsed, "blind3": last, "network": net, "big": large, "straight": along, "falling": {k: v for k, v in falling()[0].items() if k in ("along", "gps", "lean", "alarms", "second")},
                                                               "lasers": away and {"drives": away["all"]["drives"], "without": away["no lasers"], "with": away["all"]}}))

    text = ["# Every result\n", "Written by `tools/summarise.py` from the CSV files in this folder. A window is the 25 scenes that one check looks at.\n",
            f"- before: the first monitor's own settings\n- four fixes: `{SETTINGS.read_text().strip()}`" + (f"\n- all six fixes: `{FINAL.read_text().strip()}`" if FINAL.exists() else "") + "\n"]
    names = {"main": "", "straight": "### Turned straight along one axis, by 2°\n", "patience": "### How many bad checks in a row before the light goes on\n", "inside": "### Is the network's give or take true?\n", "together": "", "lean": "### Do both lean the same way on the same day?\n", "each": "### Drive by drive\n"}
    ranges = "The numbers in brackets are the 95% range: the wider one of what comes out when whole drives are drawn at random again and again, and of the exact range for that few separate tries. A check counts as a second and a half on watch."
    if net:
        caught(net)
        best, log = net["runs"][-1], [json.loads((RESULTS / f"net/practice_{r}.json").read_text()) for r in net["runs"]]
        facts = f"{log[-1]['weights'] / 1e6:.1f} million weights, {sum(o['minutes'] for o in log[1:]):.0f} minutes of practice on a laptop's graphics chip, {log[-1]['photos']:,} photos, and nobody labelled one of them."
        if "time" in net:
            spent = net["time"]["int8"]
            mb = (ROOT / "net/knock.int8.onnx").stat().st_size / 1e6
            ms = spent["read and draw"][0] + spent["network"][0]
            facts += f" In the car it is a file of {mb:.1f} MB. On two threads of the laptop's processor one photo takes {ms:.0f} ms, and the next one comes after 100."
            deployment = (f"I trained a **PyTorch** network by rotating **{log[-1]['photos']:,} photos** and using each angle as the label. "
                          f"With **ONNX Runtime**, the {mb:.1f} MB model took about **{ms:.0f} ms per frame** on two laptop CPU threads, including preprocessing.\n")
            fill(ROOT / "README.md", {"deployment": deployment})
        fill(ROOT / "net/README.md", {"facts": facts + "\n", "cheat": net_tables["cheat"], "exam": net_tables["exam"], "car": net_tables.get("car", ""), "widths": net_tables.get("widths", ""), "processors": net_tables.get("processors", ""), "checks": f"{net['checks']['all']} checks in each row are worth {net['checks']['separate']} separate ones",
                                         "steps": " and ".join(f"{o['steps'][-1]['step']:,}" for o in log[1:]), "together": f"On the ten new roads, 25 photos were worth as much as {rehearsed['together']['worth']:.1f} that make their own mistakes.\n\n{rehearsed_tables['together']}", "clear": cautious(THIRD, last) if last else f"With a clean lens it would change no check: even {rehearsed['together']['stretch']} times as wide, the margin was {rehearsed['together']['largest_px']} pixels at most on these ten roads, and \"I can't tell\" starts at 5.", "tilt": f"{net['cheat'][best]['everything, photo turned']['reads']['tilt']:.0f}% of it"})
        fill(ROOT / "net/questions.md", {"ablation": ablation()[1], "timid": timid()[1], "listening": listening()[1], "rounds": rounds()[1], "one_road": one_road()[1], "falling": falling()[2], "worth": worth_table, "detail": detail_said, "lean": leaning(rehearsed, last)})
    if last:
        text += [f"## Third blind test: {len(last['drives'])} KITTI drives, {last['minutes']:.0f} minutes\n", f"Planned in [knock/third_test.md](../knock/third_test.md) before any of the drives was opened. {ranges}\n", newer(last["again"], "../net/README.md"), *(x for k in names if k in last_tables for x in (names[k], last_tables[k]) if x), "### With the bar at other heights\n", "Worked out after the results were read. 5 pixels is the height that was tested.\n", moved_table]
    if rehearsed:
        text += ["## Dress rehearsal for the third test\n", f"The same runs on the ten drives of the second test, to try out the whole machinery. No blind test: these drives had been looked at when the repaired rules and the network were made. {'' if last else ranges}\n", *(x for k in names if k in rehearsed_tables for x in (names[k], rehearsed_tables[k]) if x)]
    if second:
        text += ["## Second blind test: ten KITTI drives\n", *second_tables]
        if left_over():
            text += ["## The two false alarms that are left\n", "Run after the test, to explain them and not to choose anything.\n", left_over(), "For the one on 0093 the reason turned up much later. The GPS unit says there that the car is falling, and the program believed it: [the car that fell](../knock/falling_car.md).\n"]
    if first:
        text += ["## First blind test: fifteen KITTI drives\n", *first_tables]
    if away:
        text += ["## What the two later fixes add\n", "The final settings on the 27 real drives seen before the second blind test, then without one of the two. Every reading of 0.4° or more counts here, whether or not the scenes back it, and there is no second search.\n", away_table, seen_before(away)]
    if big_table:
        text += ["## Big knocks\n", "Far larger than any the settings were chosen on, on the same 27 real drives, each in a random direction. One check each.\n", big_table]
    if along:
        text += ["## Knocks straight along one axis\n", f"On all 37 real drives seen by now. Random directions had hidden a weak spot: turned straight sideways, up or down, the camera could slip past the six fixes. The last column has two repairs, `{(ROOT / 'knock/repaired_settings.txt').read_text().strip()}`.\n", along_tables[0],
                 "The second repair: one degree of tilt moves the average dot on KITTI's photo by 6.5 pixels, one degree sideways by 16. The same healthy checks, judged by the angle or by the dots. 0.4° in the middle of the photo are 5 pixels.\n", along_tables[1]]
    if sits:
        text += ["## Where the lasers sit\n", "Height above the point the scan is measured from, found from the scan itself (`cdm lasers`).\n", sits_table]
    text += ["## Simulator: the sideways reading at five speeds\n", "The camera is mounted perfectly and the photos are the same at every speed, so every reading should be zero.\n", speed_table,
             "## Simulator: where an outline point is placed\n", "On the last lidar beam that hit, or half-way to the one that missed. 60 km/h, sweep corrected, nothing wrong.\n", wall_table,
             "## The vote between scenes\n", vote_table]
    if place_count:
        text += ["## Simulator: how many different places the window holds\n", "Standing still, outline half-way, nothing wrong.\n", place_table]
    if knock:
        text += ["## Simulator: the camera itself knocked, night, and rain\n", "At 60 km/h. The knock comes after 480 m, in a random direction from a fixed seed.\n", knock_table]
    (RESULTS / "README.md").write_text("\n".join(text))
    if second:
        picture(second)
        cone = f"In one scan from each of the {sits['KITTI']['scans']} real drives seen by then, all {sits['KITTI']['fit']:,} lasers fit such a line to within {sits['KITTI']['worst_mm']:.0f} mm."
        alarms, misread = second["alarms"], {v: percent(*c) for v, c in second["checks"].items()}
        short = (f"Each version was frozen before it saw the roads it was tested on. In the first test, after four fixes, false alarms fell from {first['alarms']['old']} to {first['alarms']['new']} of {len(first['drives'])} roads. In the second, after all six, from {alarms['old']} to {alarms['final']} of {len(second['drives'])}. "
                 "Too few roads to be sure, hence the third test above, with four times as much driving.")
        shares = {v: [100 * large[f"{v} {deg}"][0] / large[f"{v} {deg}"][2] for deg in (2, 3, 5, 10)] for v in ("old", "final")}
        span = {v: f"{min(s):.0f}% to {max(s):.0f}%" for v, s in shares.items()}
        price = f"There is a price: on the 27 real drives seen by then, {span['final']} of checks notice a knock of 2° to 10° in a random direction. With the first monitor it was {span['old']}."
        if along:
            seen = {v: [100 * along[v][k][0] / along[v][k][1] for k in ("left", "right", "up", "down")] for v in ("old", "final", "repaired")}
            price += (f" Turned straight left, right, up or down by 2°, the camera slips past far more often: only {min(seen['final']):.0f}% to {max(seen['final']):.0f}% of checks notice. Kerbs and roofs slide along themselves in a sideways turn, posts when it turns up or down, "
                      f"so half of the edges still fit. Looking further away at every check brings that back to {min(seen['repaired']):.0f}% to {max(seen['repaired']):.0f}% (`--look-further always`).")
        if last:
            whiskers(last, "docs/third.svg")
            rates = {v: f"{last[v]['alarms'][2]['rate']:.1f}" for v in last["versions"]}
            news = (f"I ran four versions on {len(last['drives'])} recorded drives from [KITTI](https://www.cvlibs.net/datasets/kitti/), a public dataset of drives around Karlsruhe, {last['minutes']:.0f} minutes in all. Nobody had looked at these drives before. "
                    f"First nothing was wrong with the camera, so every alarm is a false one. Then I turned the camera by half a degree, in software, and counted how many checks notice.\n\n![Four versions, one dot each with its range](docs/third.svg)\n\n{verdict(last)}\n{newer(last['again'], 'net/README.md')}")
            net_half, net_false, rules_half = last["network"]["half_that_matters"], last["network"]["alarms"][2], last["repaired"]["half_that_matters"]
            fill(ROOT / "net/README.md", {"blind": f"There it raised {net_false['events'] or 'no'} false alarm{'' if net_false['events'] == 1 else 's'} in {net_false['minutes']:.0f} minutes on watch. It noticed {net_half['part']} of {net_half['whole']} turns of half a degree that move the average dot by 5 pixels or more. How that compares with the rules: [front page](../README.md#does-it-work-on-real-roads).\n", "promise": promise(last), "moved": moved_said, "asked": asked(net, last), "wait": waiting(last["moved"]["wait"]), "again": again_said})
            fill(ROOT / "knock/third_test.md", {"kept": kept(last)})
            fill(ROOT / "knock/falling_car.md", {"fell": falling()[1]})
            fill(ROOT / "README.md", {"outcome": readme_results(last)})
        else:
            news = "The third blind test has been planned, and is not finished. Until then: [the first two](results/README.md).\n"
        fill(ROOT / "ENGINEERING.md", {"last": news, "lasttable": f"<details>\n<summary>Every number, with its range</summary>\n\n{last_tables['main']}\n{notes(last)}\n</details>\n" if last else "", "short": short, "new": overlap(), "big": price, "cone": cone, "causes": causes(speed, wall, place_count, vote, away)})
        headline, story = "", "It cried wolf, and a simulator showed me why."
        if last:
            story += f" On {len(last['drives'])} recorded drives that nobody had looked at, my first version raised <b>{rates['old']}</b> false alarms in ten minutes, the repaired one <b>{rates['repaired']}</b>."
            headline = (f"    <p class=\"lead\">On {len(last['drives'])} real roads that nobody had looked at before, it raised <b>{net_false['events'] or 'no'} false alarm{'' if net_false['events'] == 1 else 's'}</b> in {net_false['minutes']:.0f} minutes on watch, "
                        f"and noticed <b>{100 * net_half['part'] / net_half['whole']:.0f}%</b> of the half-degree turns that put the average dot 5 pixels off or more. The rules I had written by hand raised {last['repaired']['alarms'][2]['events']} as well, and noticed <b>{100 * rules_half['part'] / rules_half['whole']:.0f}%</b>. <a href=\"#third\">How sure that is</a></p>\n")
        else:
            story += f" On ten real roads it had never seen, false alarms went from <b>{alarms['old']}</b> to <b>{alarms['final']}</b>, and wrong readings from <b>{misread['old']}</b> of checks to <b>{misread['final']}</b>."
        fill(ROOT / "docs/index.html", {"headline": headline, "facts": f'    <p class="note">{facts}</p>\n' if net else "", "result": f'    <p class="result">{story}</p>\n'})
    print((RESULTS / "README.md").read_text())


if __name__ == "__main__":
    main()
