#!/usr/bin/env python3
"""Small files behind the films and the vote grids on the page.

    tools/export_story.py votes --drive DRIVE --first 20 --stride 1 --knock 0.3,0.9,-0.2
    tools/export_story.py knock --drive DRIVE --knock-frame 240 --fps 24
    tools/export_story.py stairs --drive DRIVE --frame 150 --box 1010,205,190,70
    tools/export_story.py weather --drive DATA/Town02 --frame 220
"""
import argparse
import csv
import json
import re
import subprocess
import tempfile
from pathlib import Path

import numpy as np
from PIL import Image

from film import Projector

ROOT = Path(__file__).resolve().parent.parent
CDM, DATA = ROOT / "monitor/build/cdm", ROOT / "docs/data"


def votes(a):
    """The same 25 scenes twice: with nothing wrong, and with the camera turned."""
    out = {}
    for name, knock in (("false", []), ("real", ["--knock", a.knock])):
        with tempfile.TemporaryDirectory() as tmp:
            said = subprocess.run([CDM, "votes", "--drive", a.drive, "--stride", str(a.stride), "--first", str(a.first), "--max-frames", "25", "--sweep", "cw", "--place", "boundary", *knock,
                                   "--out", f"{tmp}/v.csv"], check=True, capture_output=True, text=True).stdout
            rows = list(csv.DictReader(open(f"{tmp}/v.csv")))
        out[name] = {"reads": float(re.match(r"reads ([\d.]+)", said)[1]), "t": float(re.search(r"t = (-?[\d.]+)", said)[1]), "gains": [float(r["gain"]) for r in rows]}
        print(name, said.strip())
    w, h = 310, 94
    sheet = Image.new("RGB", (5 * w, 5 * h))
    for i, r in enumerate(rows):
        photo = Image.open(a.drive / "image_02/data" / f"{int(r['frame']):010d}.png").convert("RGB")
        sheet.paste(photo.resize((w, h), Image.LANCZOS), ((i % 5) * w, (i // 5) * h))
    sheet.save(DATA / "votes.jpg", quality=86)
    (DATA / "votes.json").write_text(json.dumps(out))


def knock(a):
    """What the monitor reads along the film in which the camera is knocked."""
    with tempfile.TemporaryDirectory() as tmp:
        subprocess.run([CDM, "monitor", "--drive", a.drive, *(ROOT / "knock/new_settings.txt").read_text().split(), "--stride", "4", "--min-travel", "0", "--out", f"{tmp}/m.csv"], check=True, stdout=subprocess.DEVNULL)
        rows = list(csv.DictReader(open(f"{tmp}/m.csv")))
    frames = len(list((a.drive / "image_02/data").glob("*.png")))
    checks = [{"s": round(int(r["last_frame"]) / a.fps, 2), "deg": round(float(r["error_deg"]), 3), "counts": int(r["exceeds"])} for r in rows]
    alarms = [c["s"] for c, r in zip(checks, rows) if r["health"] == "drifted"]
    story = {"seconds": frames / a.fps, "knock": a.knock_frame / a.fps, "alarm": alarms[0] if alarms else None, "checks": checks}
    (DATA / "knock.json").write_text(json.dumps(story))
    print("knock at", story["knock"], "s, alarm at", story["alarm"], "s;", [(c["s"], c["deg"], c["counts"]) for c in checks])


def stairs(a):
    """The top of a wall as the lidar sees it: the last ring that hits, and half-way to the ring that passes over."""
    x0, y0, w, h = map(int, a.box.split(","))
    points = np.fromfile(a.drive / "velodyne_points/data" / f"{a.frame:010d}.bin", np.float32).reshape(-1, 4)[:, :3].astype(float)
    azimuth = np.degrees(np.arctan2(points[:, 1], points[:, 0]))
    ring = np.cumsum(np.concatenate([[0], (azimuth[:-1] < 0) & (azimuth[1:] >= 0) & (azimuth[1:] - azimuth[:-1] < 180)]))
    column = np.floor((azimuth + 180) / 0.18).astype(int)
    grid = {(r, c): i for i, (r, c) in enumerate(zip(ring, column))}
    far = np.linalg.norm(points, axis=1)
    hit, middle = [], []
    for (r, c), i in grid.items():
        above, below = grid.get((r - 1, c)), grid.get((r + 1, c))
        if above is None or below is None:
            continue
        j, jump = above, far[above] - far[i]
        if jump >= 0.3 and far[below] - far[i] > -jump / 3:  # the monitor's own test: a real edge, not a slope
            half = points[i] / far[i] + points[j] / far[j]
            hit.append(points[i])
            middle.append(half / np.linalg.norm(half) * far[i])
    project = Projector(a.drive.parent)
    keep = lambda q: [[round(u - x0 + 0.5, 2), round(v - y0 + 0.5, 2)] for u, v in project(np.array(q))[0] if x0 <= u < x0 + w and y0 <= v < y0 + h]
    photo = Image.open(a.drive / "image_02/data" / f"{a.frame:010d}.png").convert("RGB").crop((x0, y0, x0 + w, y0 + h))
    photo.resize((w * 10, h * 10), Image.BICUBIC).save(DATA / "stairs.jpg", quality=88)
    (DATA / "stairs.json").write_text(json.dumps({"width": w, "height": h, "hit": keep(hit), "middle": keep(middle)}))
    print("wall-top points in the picture:", len(keep(hit)))


def weather(a):
    """One spot at noon, at night and in heavy rain."""
    for kind, name in (("ClearNoon", "noon"), ("ClearNight", "night"), ("HardRainNoon", "rain")):
        photo = Image.open(a.drive / f"{kind}--060kmh_sync/image_02/data/{a.frame:010d}.png").convert("RGB")
        photo.resize((828, round(828 * photo.height / photo.width)), Image.LANCZOS).save(DATA / f"{name}.jpg", quality=86)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("what", choices=["votes", "knock", "stairs", "weather"])
    ap.add_argument("--drive", type=lambda s: Path(s).expanduser(), required=True)
    ap.add_argument("--first", type=int, default=0)
    ap.add_argument("--stride", type=int, default=1)
    ap.add_argument("--knock", default="0.3,0.9,-0.2")
    ap.add_argument("--knock-frame", type=int, default=240)
    ap.add_argument("--fps", type=float, default=24)
    ap.add_argument("--frame", type=int, default=150)
    ap.add_argument("--box", default="1010,205,190,70", help="part of the photo to enlarge: left, top, width, height")
    args = ap.parse_args()
    {"votes": votes, "knock": knock, "stairs": stairs, "weather": weather}[args.what](args)
