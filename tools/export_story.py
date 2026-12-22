#!/usr/bin/env python3
"""Small files behind the films and the vote grids on the page.

    tools/export_story.py votes --drive DRIVE --first 20 --stride 1 --knock 0.3,0.9,-0.2
    tools/export_story.py knock --drive DRIVE --knock-frame 240 --fps 24
    tools/export_story.py stairs --drive DATA/Town04/ClearNoon--000kmh_sync --frame 150 --box 1052,208,190,44
    tools/export_story.py weather --drive DATA/Town02 --frame 220
    tools/export_story.py trap --drive DRIVE --first 315 --stride 3
    tools/export_story.py rail --drive DRIVE --frame 111 --box 800,240,190,95
    tools/export_story.py kerb --drive DRIVE --frame 141 --box 0,254,270,120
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

from film import Projector, corrected, key_values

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


def gone_over(points):
    """Every outline that a beam passed over, as (last beam that hit, return of the beam above), and the ring of each point."""
    azimuth = np.degrees(np.arctan2(points[:, 1], points[:, 0]))
    ring = np.cumsum(np.concatenate([[0], (azimuth[:-1] < 0) & (azimuth[1:] >= 0) & (azimuth[1:] - azimuth[:-1] < 180)]))
    column = np.floor((azimuth + 180) / 0.18).astype(int)
    grid = {(r, c): i for i, (r, c) in enumerate(zip(ring, column))}
    far = np.linalg.norm(points, axis=1)
    pairs = []
    for (r, c), i in grid.items():
        above, below = grid.get((r - 1, c)), grid.get((r + 1, c))
        if above is not None and below is not None and far[above] - far[i] >= 0.3 and far[below] - far[i] > -(far[above] - far[i]) / 3:
            pairs.append((i, above))  # the monitor's own test: a real edge, not a slope
    return np.array(pairs).T, ring


def half_way_from_origin(points, i, j):
    a, b = (points[k] / np.linalg.norm(points[k], axis=1, keepdims=True) for k in (i, j))
    half = a + b
    return half / np.linalg.norm(half, axis=1, keepdims=True) * np.linalg.norm(points[i], axis=1, keepdims=True)


def lasers(points, ring):
    """Height and slope of every laser: all its returns lie on one cone, z = height + slope * horizontal distance."""
    flat = np.hypot(points[:, 0], points[:, 1])
    return np.array([np.polyfit(flat[m], points[m, 2], 1)[::-1] for m in (ring == k for k in range(ring.max() + 1))])


def enlarged(a, name, **dots):
    """Part of a photo, ten times as large, and where some dots fall in it: only those that stay inside in every version."""
    x0, y0, w, h = map(int, a.box.split(","))
    project = Projector(a.drive.parent)
    seen = {k: project(q)[0] - [x0, y0] + 0.5 for k, q in dots.items()}
    inside = np.all([((0.5 <= q) & (q < [w + 0.5, h + 0.5])).all(1) for q in seen.values()], axis=0)
    photo = Image.open(a.drive / "image_02/data" / f"{a.frame:010d}.png").convert("RGB").crop((x0, y0, x0 + w, y0 + h))
    photo.resize((w * 10, h * 10), Image.BICUBIC).save(DATA / f"{name}.jpg", quality=88)
    print("outline points in the picture:", inside.sum())
    return {"width": w, "height": h, **{k: np.round(q[inside], 2).tolist() for k, q in seen.items()}}


def scan(a):
    return np.fromfile(a.drive / "velodyne_points/data" / f"{a.frame:010d}.bin", np.float32).reshape(-1, 4)[:, :3].astype(float)


def stairs(a):
    """The top of a wall as the lidar sees it: the last ring that hits, and half-way to the ring that passes over."""
    points = scan(a)
    (i, j), _ = gone_over(points)
    (DATA / "stairs.json").write_text(json.dumps(enlarged(a, "stairs", hit=points[i], middle=half_way_from_origin(points, i, j))))


def placed(a):
    """Every outline that a beam passed over, in the three places the monitor can put it, and the height of every laser."""
    points = scan(a)
    (i, j), ring = gone_over(points)
    laser = lasers(points, ring)
    flat = np.hypot(points[i, 0], points[i, 1])
    traced = points[i].copy()
    traced[:, 2] = (traced[:, 2] + laser[ring[j], 0] + laser[ring[j], 1] * flat) / 2
    motion = np.array([float(x) for x in (a.drive / "oxts/data" / f"{a.frame:010d}.txt").read_text().split()])
    return {"hit": corrected(points[i], motion), "origin": corrected(half_way_from_origin(points, i, j), motion), "laser": corrected(traced, motion)}, laser[:, 0]


def rail(a):
    """The top of a guardrail on a real road: the last ring that hit it, half-way as seen from the scan's origin, and half-way as seen from the laser."""
    dots, height = placed(a)
    out = enlarged(a, "rail", **dots)
    out["heights"] = [round(100 * float(np.median(height[half]))) for half in (slice(0, 32), slice(32, 64))]
    (DATA / "rail.json").write_text(json.dumps(out))
    print("lasers sit", out["heights"], "cm above the origin of the scan")


def kerb(a):
    """A kerb, where half-way is wrong: the last ring that hit already lies on the pavement behind the edge."""
    dots, _ = placed(a)
    low = dots["hit"][:, 2] < 0.45 - 1.73  # less than 45 cm above the road: not the bushes
    (DATA / "kerb.json").write_text(json.dumps(enlarged(a, "kerb", hit=dots["hit"][low], laser=dots["laser"][low])))


def weather(a):
    """One spot at noon, at night and in heavy rain."""
    for kind, name in (("ClearNoon", "noon"), ("ClearNight", "night"), ("HardRainNoon", "rain")):
        photo = Image.open(a.drive / f"{kind}--060kmh_sync/image_02/data/{a.frame:010d}.png").convert("RGB")
        photo.resize((828, round(828 * photo.height / photo.width)), Image.LANCZOS).save(DATA / f"{name}.jpg", quality=86)


def trap(a):
    """25 scenes in a forest: the dots of the middle one, where the monitor wanted them, and its score along the way there."""
    window = ["--drive", a.drive, "--sweep", "cw", "--place", "boundary", "--stride", str(a.stride), "--first", str(a.first), "--max-frames", "25"]
    ask = lambda *what: subprocess.run([a.cdm, *map(str, what)], check=True, capture_output=True, text=True).stdout
    radius = (ROOT / "knock/final_settings.txt").read_text().split("--surroundings ")[1].split()[0]
    with tempfile.TemporaryDirectory() as tmp:
        read = {}
        for name, px in (("before", 0), ("after", radius)):
            said = ask("votes", *window, "--surroundings", px, "--out", f"{tmp}/votes.csv", "--dots", f"{tmp}/dots.csv")
            print(name, said.strip())
            read[name] = float(re.match(r"reads ([\d.]+)", said)[1])
            if name == "before":
                turn = [float(x) for x in re.search(r"pitch (\S+), yaw (\S+), roll (\S+)\)", said).groups()]
        agree = float(re.search(r"([\d.]+)% of frames", ask("votes", *window, "--out", f"{tmp}/votes.csv"))[1])
        dots = np.loadtxt(f"{tmp}/dots.csv", delimiter=",", skiprows=1, usecols=(0, 1, 2))
        score = {}
        for name, px in (("before", 0), ("after", radius)):
            ask("sweep", *window, "--surroundings", px, "--along", ",".join(map(str, turn)), "--out", f"{tmp}/s.csv")
            rows = list(csv.DictReader(open(f"{tmp}/s.csv")))
            true = next(float(r["score"]) for r in rows if float(r["delta"]) == 0)
            score[name] = [round(100 * float(r["score"]) / true, 1) for r in rows]
    velo, cam = key_values(a.drive.parent / "calib_velo_to_cam.txt"), key_values(a.drive.parent / "calib_cam_to_cam.txt")
    in_camera = dots @ velo["R"].reshape(3, 3).T + velo["T"]
    in_camera = in_camera[in_camera[:, 2] > 1]
    np.rint(in_camera * 100).astype("<i2").tofile(DATA / "trap.bin")
    photo = Image.open(a.drive / "image_02/data" / f"{a.first + 12 * a.stride:010d}.png").convert("RGB")
    photo.save(DATA / "trap.jpg", quality=84)
    (DATA / "trap.json").write_text(json.dumps({"width": photo.width, "height": photo.height, "dots": len(in_camera), "turn": turn, "reads": read, "agree": agree, "radius": int(radius),
                                                "share": [round(float(r["delta"]), 3) for r in rows], "score": score, "P": cam["P_rect_02"].tolist(), "R_rect": cam["R_rect_00"].tolist()}))


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("what", choices=["votes", "knock", "stairs", "weather", "trap", "rail", "kerb"])
    ap.add_argument("--drive", type=lambda s: Path(s).expanduser(), required=True)
    ap.add_argument("--cdm", type=Path, default=CDM)
    ap.add_argument("--first", type=int, default=0)
    ap.add_argument("--stride", type=int, default=1)
    ap.add_argument("--knock", default="0.3,0.9,-0.2")
    ap.add_argument("--knock-frame", type=int, default=240)
    ap.add_argument("--fps", type=float, default=24)
    ap.add_argument("--frame", type=int, default=150)
    ap.add_argument("--box", help="part of the photo to enlarge: left, top, width, height")
    args = ap.parse_args()
    {"votes": votes, "knock": knock, "stairs": stairs, "weather": weather, "trap": trap, "rail": rail, "kerb": kerb}[args.what](args)
