#!/usr/bin/env python3
"""Can the car's speed be trusted? What the GPS unit says on every drive, beside what the laser sees.

    python knock/gps.py --data ~/datasets --out results/falling

The lidar's points are moved by the car's own speed, and that speed comes from KITTI's GPS unit. On one drive the unit says that
the car is falling: knock/falling_car.md. There are two ways to notice, and neither needs the truth:

- A car goes where its nose points. So the speed upwards has to fit the slope, which the unit's gyros measure.
- Walls stand still. Lay a scan on one from half a second before, and the shift that fits best is how far the car has gone.
"""
import argparse
import csv
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
TURN = 0.1036          # seconds between two scans, by the time stamps of 13 drives (0.1033 to 0.1041)
APART = 5              # scans, so half a second
CELL, WIDE = 0.2, 512  # the map from above: metres for each cell, and cells
SHOWN = "2011_09_26_drive_0093"


def from_above(scan, turn):
    """What stands around the car, as a map: more than the road, lower than a roof."""
    p = np.fromfile(scan, np.float32).reshape(-1, 4)[:, :3]
    p = p[(p[:, 2] > -1) & (p[:, 2] < 1.5) & (abs(p[:, :2]).max(1) < 45) & (np.hypot(p[:, 0], p[:, 1]) > 3)]
    c, s, half = np.cos(turn), np.sin(turn), WIDE * CELL / 2
    seen = np.minimum(np.histogram2d(c * p[:, 0] - s * p[:, 1], s * p[:, 0] + c * p[:, 1], WIDE, [[-half, half]] * 2)[0], 3)
    return np.fft.rfft2(seen - seen.mean())


def went(before, after, turned):
    """How far ahead the car has gone between two scans, in metres. The gyro knows how far it has turned, give or take a degree."""
    first, best = from_above(before, 0), (-np.inf, 0)
    ahead, aside, mid = 100, 12, WIDE // 2                                                               # cells: up to 20 m in half a second, 139 km/h
    for turn in turned + np.array([-0.02, 0, 0.02]):
        fit = np.roll(np.fft.irfft2(first * np.conj(from_above(after, turn)), (WIDE, WIDE)), (mid, mid), (0, 1))[mid - ahead:mid + ahead + 1, mid - aside:mid + aside + 1]
        i, j = np.unravel_index(fit.argmax(), fit.shape)
        if fit[i, j] > best[0]:
            low, top, high = (fit[k, j] if 0 <= k <= 2 * ahead else fit[i, j] for k in (i - 1, i, i + 1))
            best = fit[i, j], (i - ahead + (low - high) / (2 * (low - 2 * top + high) - 1e-9)) * CELL      # a parabola through three cells finds the place between them
    return best[1]


def look(job):
    name, drive = job
    m = np.array([np.loadtxt(p) for p in sorted((drive / "oxts/data").glob("*.txt"))])                      # dataformat.txt: 2 height, 4 pitch, 8 ahead, 10 up, 19 yaw rate, 23 and 24 how sure
    scans = {int(p.stem): p for p in sorted((drive / "velodyne_points/data").glob("*.bin"))}
    pairs = [i for i in range(0, len(m) - APART, APART) if i in scans and i + APART in scans]
    laser = np.array([went(scans[i], scans[i + APART], m[i:i + APART, 19].sum() * TURN) / (APART * TURN) for i in pairs])
    unit = np.array([m[i:i + APART, 8].mean() for i in pairs])
    odd = abs(m[:, 10] + m[:, 8] * np.tan(m[:, 4])) > 1                                                     # more than 1 m/s away from where the nose points, as in net/prepare.py. A nose down counts as plus
    off = abs(laser - unit)
    line = [name, len(m), round(np.median(m[:, 10]), 2), round(abs(m[:, 10]).max(), 2), round(m[:, 2].min() - m[0, 2], 1), int(odd.sum()), round(m[odd, 24].max(), 2) if odd.any() else "",
            round(np.median(m[:, 23]), 2), round(np.median(m[:, 24]), 2), round(m[:, 24].max(), 2), round(np.median(off), 2), round((off > 1).mean(), 3)]
    nose = np.concatenate([[0], np.cumsum(-laser * np.tan([m[i:i + APART, 4].mean() for i in pairs]) * APART * TURN)])      # the height that the gyros and the laser give together
    return line, [[i, round(m[i, 2] - m[0, 2], 1), round(h, 1), round(m[i, 10], 2), round(u, 2), round(v, 2), round(m[i, 23], 1), round(m[i, 24], 2)] for i, h, u, v in zip(pairs, nose, unit, laser)] if name == SHOWN else None


if __name__ == "__main__":
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument("--data", type=Path, required=True, help="the folder that holds the KITTI folders")
    a.add_argument("--out", type=Path, required=True)
    a.add_argument("--jobs", type=int, default=2)
    a = a.parse_args()
    here = [d for name in ("../net/roads.txt", "blind_drives_3.txt") for d in (HERE / name).read_text().split()]
    drives = [(d, next(p for p in sorted(a.data.glob(f"*/{d[:10]}/{d}_sync")) if (p / "oxts/data").is_dir())) for d in dict.fromkeys(here)]
    a.out.mkdir(parents=True, exist_ok=True)
    save = lambda name, head, lines: csv.writer(open(a.out / name, "w", newline="")).writerows([head, *lines])
    found = []
    with ProcessPoolExecutor(a.jobs) as pool:
        for line, shown in pool.map(look, drives):
            found.append(line)
            print(*line, flush=True)
            if shown:
                save(f"{SHOWN}.csv", ["photo", "height_m", "height_by_nose_m", "up", "ahead", "ahead_by_laser", "says_m", "says_mps"], shown)
    save("gps.csv", ["drive", "photos", "up", "up_most", "fell_m", "odd", "odd_says_mps", "says_m", "says_mps", "says_mps_most", "ahead_off", "ahead_wrong"], found)
