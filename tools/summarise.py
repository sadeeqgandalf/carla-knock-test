#!/usr/bin/env python3
"""Turn the result files into every number the project reports, so that none is typed by hand.

    tools/summarise.py

Reads results/carla, results/dev and results/blind. Writes docs/data/results.json (the page), results/README.md
(every table), and the parts of README.md between its <!-- begin X --> and <!-- end X --> marks.
"""
import csv
import json
import re
from pathlib import Path
from statistics import median

ROOT = Path(__file__).resolve().parent.parent
RESULTS = ROOT / "results"
CARLA, DEV, BLIND = RESULTS / "carla", RESULTS / "dev", RESULTS / "blind"
SETTINGS = ROOT / "knock/new_settings.txt"
ALARM = 0.4  # degrees; a reading this large counts as a bad check
TOWNS = ["Town01", "Town02", "Town03", "Town04", "Town05"]
SPEEDS = [0, 30, 60, 90, 120]
VERSIONS = ("old", "new")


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
    """Does this window count against the camera? Same rule as the monitor's."""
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
    return f"{x:+.{digits}f}°".replace("-", "−")


def table(head, lines):
    return "\n".join(["| " + " | ".join(head) + " |", "|" + "---|" * len(head), *("| " + " | ".join(map(str, l)) + " |" for l in lines)]) + "\n"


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
    if not all((CARLA / f"photos/new_{t}_{kind}.csv").exists() for t in TOWNS for kind in PHOTOS):
        return [], ""
    for kind, label in PHOTOS.items():
        one = {"photos": kind}
        for v in VERSIONS:
            runs = [q for t in TOWNS if (q := rows(CARLA / f"photos/{v}_{t}_{kind}.csv"))]
            knock = KNOCK_FROM if kind.startswith("Knock") else 10 ** 9
            first = [next((int(r["last_frame"]) for r in q if alarmed(r)), None) for q in runs]
            one[v] = {"towns": len(runs), "false": sum(f is not None and f < knock for f in first), "noticed": sum(f is not None and f >= knock for f in first) if knock < 10 ** 9 else None,
                      "metres": sorted(SPACING * (f - knock) for f in first if f is not None and f >= knock), "bad": sum(count(q, lambda r: r["exceeds"] > 0 and r["last_frame"] < knock) for q in runs),
                      "checks": sum(count(q, lambda r: r["last_frame"] < knock) for q in runs)}
        out.append(one)
        for v in VERSIONS:
            o = one[v]
            found = "no knock to find" if o["noticed"] is None else f"{o['noticed']} of {o['towns']}" + (f", after {median(o['metres']):.0f} m ({o['metres'][0]} to {o['metres'][-1]})" if o["metres"] else "")
            lines.append([label, "before" if v == "old" else "after", f"{o['false']} of {o['towns']}", of(o["bad"], o["checks"]), found])
    return out, table(["street", "monitor", "towns with a false alarm", "healthy checks misread", "knock found"], lines)


# ---- the blind test

def blind():
    """Fifteen KITTI drives chosen by number and length: the first monitor's own settings against the new ones."""
    drives = (ROOT / "knock/blind_drives.txt").read_text().split()
    if not all((BLIND / f"new_knock1_{d}.csv").exists() for d in drives):
        return None, ""  # all or nothing: no peeking at half a test
    cut = {"old": 0, "new": cut_off(BLIND / "new_settings.txt")}
    frames = json.loads((BLIND / "frames.json").read_text())
    out = {"drives": [], "errors": {}, "knocks": {}, "alarms": {}, "checks": {}, "fixed": {}}
    for d in drives:
        one = {"drive": d}
        for v in VERSIONS:
            one[v] = [[r["time_s"], round(r["error_deg"], 2), int(r["exceeds"]), int(alarmed(r)), int(r["unsure"])] for r in rows(BLIND / f"{v}_{d}.csv")]
        out["drives"].append(one)
    for v in VERSIONS:
        every = [c for o in out["drives"] for c in o[v]]
        out["alarms"][v] = sum(any(c[3] for c in o[v]) for o in out["drives"])
        out["checks"][v] = [sum(c[2] for c in every), len(every)]
        q = [r for d in drives for r in rows(BLIND / f"{v}_errors_{d}.csv")]
        added = {deg: [r for r in q if r["injected_deg"] == deg] for deg in (0, 0.5, 0.75, 1)}
        out["errors"][v] = {str(deg): [count(s, lambda r: bad(r, cut[v])), len(s)] for deg, s in added.items()}
        out["fixed"][v] = [count(added[1], lambda r: r["residual_deg"] <= 0.3), len(added[1])]
        out["knocks"][v] = {}
        for deg in ("0.5", "1"):
            k = {"runs": 0, "already_on": 0, "quiet_runs": 0, "found": 0, "delay_s": []}
            for d, one in zip(drives, out["drives"]):
                quiet = not any(c[3] for c in one[v])
                q = rows(BLIND / f"{v}_knock{deg}_{d}.csv")
                if not any(r["knocked"] for r in q):
                    continue  # no check after the knock: the drive ends, or the car stops, too soon
                k["runs"] += 1
                k["quiet_runs"] += quiet
                first = next((r for r in q if alarmed(r)), None)
                if first and not first["knocked"]:
                    k["already_on"] += 1
                elif first and quiet:
                    k["found"] += 1
                    k["delay_s"].append(round(first["time_s"] - frames[d] // 2 / 10, 1))  # ten frames a second, knocked at the middle one
            out["knocks"][v][deg] = k

    pair = lambda f: [f(v) for v in VERSIONS]
    lines = [["Nothing is wrong. **Does the alarm go off?**", *pair(lambda v: f"**on {out['alarms'][v]} of {len(drives)} drives**")],
             ["Nothing is wrong. Single checks that read as knocked", *pair(lambda v: of(*out["checks"][v]))]]
    for deg in ("0.5", "0.75", "1"):
        lines.append([f"The camera is {deg}° out. Is the window flagged?", *pair(lambda v: of(*out["errors"][v][deg]))])
    lines.append(["The camera is 1° out. Is it corrected to within 0.3°?", *pair(lambda v: of(*out["fixed"][v]))])
    for deg in ("0.5", "1"):
        lines.append([f"Knocked by {deg}° half-way, on drives that are otherwise quiet. Does the alarm follow?", *pair(lambda v: f"{out['knocks'][v][deg]['found']} of {out['knocks'][v][deg]['quiet_runs']} replays" +
                                                                                                                (f", {median(out['knocks'][v][deg]['delay_s']):.1f} s later" if out["knocks"][v][deg]["delay_s"] else ""))])
    main = table(["", "before", "after the four fixes"], lines)
    cell = lambda c: "no check: the car hardly moved" if not c else f"{'**false alarm**' if any(x[3] for x in c) else 'quiet'}, {sum(x[2] for x in c)} of {len(c)} checks bad"
    each = table(["drive", "before", "after the four fixes"], [[o["drive"].replace("_drive_", " "), cell(o["old"]), cell(o["new"])] for o in out["drives"]])
    return out, (main, each)


def picture(test):
    """Every check of every blind-test drive, before and after, as one SVG for the README."""
    text = lambda x, y, words, extra="": f'<text x="{x}" y="{y}" {extra}>{words}</text>'
    top, row, step, n = 92, 30, 17, len(test["drives"])
    columns = {"old": 150, "new": 690}
    out = [text(columns[v], 40, name, 'font-size="24" font-weight="600" fill="#f3f1ec"') + text(columns[v], 66, f"alarm on {test['alarms'][v]} of {n} drives", f'fill="{colour}"') for v, name, colour in (("old", "Before", "#ff8a5c"), ("new", "After the four fixes", "#7fd6a4"))]
    for i, one in enumerate(test["drives"]):
        y = top + i * row
        out.append(text(28, y + 15, one["drive"][5:].replace("_drive_", " ").replace("_", "/")))
        for v, x in columns.items():
            for k, (seconds, degrees_read, counts, alarm, unsure) in enumerate(one[v]):
                look = 'fill="#ff8a5c"' if counts else 'fill="none" stroke="#ff8a5c" stroke-width="1.5"' if unsure else 'fill="#4d6a5a"'
                out.append(f'<rect x="{x + k * step}" y="{y + 2}" width="13" height="16" rx="3" {look}/>' + (f'<rect x="{x + k * step - 1}" y="{y + 1}" width="15" height="18" rx="4" fill="none" stroke="#f3f1ec" stroke-width="2"/>' if alarm else ""))
            if not one[v]:
                out.append(text(x, y + 15, "the car hardly moved, so no check", 'fill="#a9aeae"'))
    y = top + n * row + 24
    for x, look, words in ((28, 'fill="#4d6a5a"', "reads fine"), (150, 'fill="#ff8a5c"', "reads as knocked"), (320, 'fill="none" stroke="#ff8a5c" stroke-width="1.5"', "the scenes disagree, so it doesn't count"), (640, 'fill="none" stroke="#f3f1ec" stroke-width="2"', "the alarm is on")):
        out.append(f'<rect x="{x}" y="{y - 13}" width="13" height="16" rx="3" {look}/>' + text(x + 22, y, words, 'fill="#a9aeae"'))
    w, h = 1200, y + 28
    (ROOT / "docs/blind.svg").write_text(f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" font-family="Ubuntu, Segoe UI, Helvetica, Arial, sans-serif" font-size="16" fill="#f3f1ec">'
                                         f'<rect width="{w}" height="{h}" rx="12" fill="#0f1112"/>' + "".join(out) + "</svg>\n")


def causes(speed, wall, place_count, vote):
    """The README's short version: what fools the monitor, what showed it, and what fixes it."""
    rec, cor = speed["middle"]["recorded"], speed["middle"]["corrected"]
    hit, half = wall["all"]["hit"], wall["all"]["boundary"]
    one, many = place_count[0], place_count[-1]
    return table(["What fools it", "How the simulator shows it, with nothing wrong", "The fix"], [
        ["**The lidar turns while the car drives.** It sees the left a moment before the photo and the right a moment after, so the dots slide as if the camera had been turned.",
         f"Same street, same photos: the sideways reading goes from {degrees(rec[0])} standing still to {degrees(rec[-1])} at {SPEEDS[-1]} km/h.",
         f"Move every point to where it was at the moment of the photo (`--sweep cw`). At {SPEEDS[-1]} km/h it reads {degrees(cor[-1])}."],
        ["**The last laser ring to hit a wall lands just under its top edge**, never above it. Along a wall every scene is wrong the same way.",
         f"{hit['bad']} of {hit['windows']} checks read as knocked.", f"Put the edge half-way to the ring that passed over it (`--place boundary`). Then it is {half['bad']} of {half['windows']}."],
        ["**A parked car sees one scene 25 times.** The monitor adds up 25 scenes so that their oddities average out, and here nothing does.",
         f"{percent(one['bad'], one['windows'])} of checks read as knocked with one place in the window, {percent(many['bad'], many['windows'])} with 25.", "Count a scene only once the car has moved a metre (`--min-travel 1`)."],
        ["**A few odd scenes can outweigh all the others.** A real knock is wrong in every scene.",
         f"Of the {vote['healthy_windows']} checks with the fixes above, {len(vote['healthy'])} still read as knocked.", f"Let every scene vote, and ignore a reading they don't back (`--min-agreement {vote['cut']:g}`). That leaves {vote['healthy_kept']}, and keeps {percent(vote['hurt_kept'], len(vote['hurt']))} of the real errors found."]])


# ---- together

def fill(path, parts):
    text = path.read_text()
    for name, body in parts.items():
        text, n = re.subn(rf"(<!-- begin {name} -->\n).*?(<!-- end {name} -->)", lambda m: m[1] + body + m[2], text, flags=re.S)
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
    test, test_tables = blind()
    (ROOT / "docs/data/results.json").write_text(json.dumps({"speed": speed, "places": place_count, "walls": wall, "agreement": vote, "knocks": knock, "blind": test}))

    text = ["# Every result\n", "Written by `tools/summarise.py` from the CSV files in this folder.\n", f"New settings: `{SETTINGS.read_text().strip()}`\n"]
    if test:
        text += ["## Blind test: fifteen KITTI drives, never looked at before\n", test_tables[0], test_tables[1]]
    text += ["## Simulator: the sideways reading at five speeds\n", "The camera is mounted perfectly and the photos are the same at every speed, so every reading should be zero.\n", speed_table,
             "## Simulator: where an outline point is placed\n", "On the last lidar beam that hit, or half-way to the one that missed. 60 km/h, sweep corrected, nothing wrong.\n", wall_table,
             "## The vote between scenes\n", vote_table]
    if place_count:
        text += ["## Simulator: how many different places the window holds\n", "Standing still, outline half-way, nothing wrong.\n", place_table]
    if knock:
        text += ["## Simulator: the camera itself knocked, night, and rain\n", "60 km/h. The knock comes after 480 m, in a random direction from a fixed seed.\n", knock_table]
    (RESULTS / "README.md").write_text("\n".join(text))
    if test:
        picture(test)
        fill(ROOT / "README.md", {"blind": test_tables[0], "causes": causes(speed, wall, place_count, vote)})
        n, alarms = len(test["drives"]), test["alarms"]
        fill(ROOT / "docs/index.html", {"result": f'  <p class="result">The monitor used to raise a false alarm on <b>{alarms["old"]} of {n}</b> real drives. After what a simulator taught me, on <b>{alarms["new"]} of {n}</b>.</p>\n'})
    print((RESULTS / "README.md").read_text())


main()
