#!/usr/bin/env python3
"""How far did the car travel in each window, and does that explain the bad readings?

    scripts/motion_breakdown.py KITTI_ROOT results/test

Reads the forward speed from each drive's GPS/IMU files (oxts), adds up the
distance covered in every 7.5 s window of the inject_*.csv files, and writes
results/test/window_motion.csv. Prints the share of windows that read as bad
with nothing added, grouped by distance travelled.

Needs only the Python standard library.
"""
import csv
import glob
import os
import statistics
import sys

ALARM_DEG = 0.4
RATE_HZ = 10.0
WINDOW_FRAMES = 73          # 25 frames, every third one: frames 0, 3, ..., 72
FORWARD_SPEED_COLUMN = 8    # "vf" in oxts/dataformat.txt, metres per second
BINS = ((0, 2, "under 2 m (standing still)"), (2, 50, "2 to 50 m"), (50, 100, "50 to 100 m"),
        (100, float("inf"), "over 100 m (about 50 km/h and up)"))


def forward_speeds(root, drive):
    folder = os.path.join(root, drive.split("_drive_")[0], drive + "_sync", "oxts", "data")
    speeds = []
    for path in sorted(glob.glob(os.path.join(folder, "*.txt"))):
        with open(path) as f:
            speeds.append(float(f.read().split()[FORWARD_SPEED_COLUMN]))
    if not speeds:
        raise SystemExit(f"no oxts files for {drive}; download the drive with scripts/get_kitti.sh")
    return speeds


def main():
    if len(sys.argv) != 3:
        raise SystemExit(__doc__)
    root, folder = sys.argv[1], sys.argv[2]
    rows = []
    for path in sorted(glob.glob(os.path.join(folder, "inject_*.csv"))):
        drive = os.path.basename(path)[len("inject_"):-len(".csv")]
        speeds = forward_speeds(root, drive)
        with open(path, newline="") as f:
            for row in csv.DictReader(f):
                if float(row["injected_deg"]) != 0:
                    continue
                first = int(float(row["first_frame"]))
                metres = sum(abs(v) for v in speeds[first:first + WINDOW_FRAMES]) / RATE_HZ
                rows.append({"drive": drive, "first_frame": first, "metres_travelled": round(metres, 2),
                             "estimate_deg": float(row["estimate_deg"])})

    out = os.path.join(folder, "window_motion.csv")
    with open(out, "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=["drive", "first_frame", "metres_travelled", "estimate_deg"])
        writer.writeheader()
        writer.writerows(rows)

    print("| distance covered in the 7.5 s window | windows | read as bad with nothing added | median reading |")
    print("|---|---|---|---|")
    for low, high, label in BINS:
        group = [r["estimate_deg"] for r in rows if low <= r["metres_travelled"] < high]
        if not group:
            continue
        bad = sum(e >= ALARM_DEG for e in group)
        print(f"| {label} | {len(group)} | {bad} ({100 * bad / len(group):.0f}%) | {statistics.median(group):.2f} deg |")
    print(f"\nwritten: {out}")


if __name__ == "__main__":
    main()
