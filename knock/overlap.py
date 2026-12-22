#!/usr/bin/env python3
"""Are the new roads really new? How much of each test drive runs along a street that the network had practised on, by GPS.

    python knock/overlap.py --data ~/datasets --out results/overlap.csv

A drive that nobody has seen can still go down a street that somebody has. Neighbouring KITTI drives often do. Reads the
positions only (the first two numbers of each oxts file), no photo and no lidar.
"""
import argparse
import csv
import math
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
NEAR = 20.0   # metres. GPS between houses can be off by several, and a street is some ten wide


def places(root, drive):
    files = sorted(next(p for p in root.glob(f"*/{drive[:10]}/{drive}_sync") if (p / "oxts/data").is_dir()).glob("oxts/data/*.txt"))
    at = np.array([[float(x) for x in f.read_text().split(maxsplit=2)[:2]] for f in files])
    return np.radians(at) * 6371000.0 * [1.0, math.cos(math.radians(49.0))]       # north and east, in metres. All drives are around Karlsruhe


def beside(some, others):
    """Which of these places have one of the others within reach?"""
    return np.concatenate([(((s[:, None] - others) ** 2).sum(-1).min(1) < NEAR ** 2) for s in np.array_split(some, max(1, len(some) // 200))])


if __name__ == "__main__":
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument("--data", type=Path, required=True, help="the folder that holds the KITTI folders")
    a.add_argument("--out", type=Path, required=True)
    a = a.parse_args()
    listed = lambda name: (HERE / name).read_text().split()
    exam, blind = listed("blind_drives_2.txt"), listed("blind_drives_3.txt")
    roads = {p.name.removesuffix("_sync") for p in a.data.glob("*/2011_*/*_sync") if (p / "oxts/data").is_dir()}
    practised = sorted(roads - set(exam) - set(blind) - {d for d in roads if d.endswith("0048")})      # 0048 stands still, see net/prepare.py
    assert len(practised) == 27, f"there should be 27 drives to practise on, found {len(practised)}"
    seen = np.concatenate([places(a.data, d)[::3] for d in practised])
    studied = np.concatenate([seen, *(places(a.data, d)[::3] for d in exam)])      # the ten exam drives chose between networks, so they count as seen too
    with open(a.out, "w", newline="") as f:
        lines = csv.writer(f)
        lines.writerow(["drive", "test", "frames", "beside_practice", "beside_any_seen"])
        for test, drives in (("exam", exam), ("blind3", blind)):
            for d in drives:
                at = places(a.data, d)
                near, known = beside(at, seen), beside(at, studied if test != "exam" else seen)
                lines.writerow([d, test, len(at), int(near.sum()), int(known.sum())])
                print(f"{test:6s} {d}  {len(at):5d} frames, {100 * near.mean():5.1f}% within {NEAR:.0f} m of a street it practised on, {100 * known.mean():5.1f}% of any seen before", flush=True)
