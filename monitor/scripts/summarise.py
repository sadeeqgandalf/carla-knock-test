#!/usr/bin/env python3
"""Turn the CSV files written by scripts/evaluate.sh into the tables in the README.

    scripts/summarise.py results/test            # tables for one evaluation folder
    scripts/summarise.py results/dev_ablation    # one row per variant from scripts/ablation.sh

Needs only the Python standard library.
"""
import csv
import glob
import os
import statistics
import sys

ALARM_DEG = 0.4   # an estimate at least this large counts against the calibration
RATE_HZ = 10.0


def percentile(values, q):
    values = sorted(values)
    if not values:
        return float("nan")
    k = (len(values) - 1) * q / 100.0
    lo, hi = int(k), min(int(k) + 1, len(values) - 1)
    return values[lo] + (values[hi] - values[lo]) * (k - lo)


def load_injections(folder):
    rows = []
    for path in sorted(glob.glob(os.path.join(folder, "inject_*.csv"))):
        drive = os.path.basename(path)[len("inject_"):-len(".csv")]
        with open(path, newline="") as f:
            for row in csv.DictReader(f):
                row = {k: float(v) for k, v in row.items()}
                row["drive"] = drive
                rows.append(row)
    return rows


def injection_table(rows):
    print("| error added | windows x trials | flagged (estimate >= 0.4 deg) | corrected to within 0.3 deg | "
          "error left: median | 90th pct | worst | pixel error before -> after (median) |")
    print("|---|---|---|---|---|---|---|---|")
    for level in sorted({r["injected_deg"] for r in rows}):
        rs = [r for r in rows if r["injected_deg"] == level]
        est = [r["estimate_deg"] for r in rs]
        res = [r["residual_deg"] for r in rs]
        flagged = sum(e >= ALARM_DEG for e in est)
        fixed = sum(x < 0.3 for x in res)
        before = statistics.median(r["pixels_before"] for r in rs)
        after = statistics.median(r["pixels_after"] for r in rs)
        name = "none" if level == 0 else f"{level:g} deg"
        print(f"| {name} | {len(rs)} | {flagged} of {len(rs)} ({100 * flagged / len(rs):.0f}%) | "
              f"{fixed} of {len(rs)} ({100 * fixed / len(rs):.0f}%) | {statistics.median(res):.2f} deg | "
              f"{percentile(res, 90):.2f} deg | {max(res):.2f} deg | {before:.1f} -> {after:.1f} px |")


def per_drive_table(rows):
    print("| drive | windows | reading with nothing added: median | worst | windows read as bad | "
          "1 deg added: corrected to within 0.3 deg |")
    print("|---|---|---|---|---|---|")
    for drive in sorted({r["drive"] for r in rows}):
        zero = [r["estimate_deg"] for r in rows if r["drive"] == drive and r["injected_deg"] == 0]
        one = [r["residual_deg"] for r in rows if r["drive"] == drive and r["injected_deg"] == 1.0]
        if not zero:
            print(f"| {drive} | 0 (too short for one window) | | | | |")
            continue
        fixed = f"{sum(x < 0.3 for x in one)} of {len(one)}" if one else "not run"
        print(f"| {drive} | {len(zero)} | {statistics.median(zero):.2f} deg | {max(zero):.2f} deg | "
              f"{sum(z >= ALARM_DEG for z in zero)} | {fixed} |")


def monitor_table(folder):
    path = os.path.join(folder, "monitor_runs.csv")
    if not os.path.exists(path):
        return
    with open(path, newline="") as f:
        runs = list(csv.DictReader(f))
    clean = [r for r in runs if float(r["knock_deg"]) == 0]
    checks = sum(int(r["checks_before_knock"]) for r in clean)
    bad = sum(int(r["bad_checks_before_knock"]) for r in clean)
    alarms = [r["drive"] for r in clean if int(r["first_alarm_frame"]) >= 0]
    with_checks = sum(int(r["checks_before_knock"]) > 0 for r in clean)
    print(f"\nReplays with nothing changed: {len(clean)} drives ({with_checks} long enough for at least one check), "
          f"{checks} checks, {bad} read as bad, {len(alarms)} false alarms"
          + (f" ({', '.join(alarms)})" if alarms else "") + ".\n")
    # An alarm after the knock only counts for the monitor if the same drive stays
    # quiet when replayed unchanged. Otherwise it would have gone off anyway.
    noisy = set(alarms)
    print("| knock | replays | alarm before the knock (false) | alarm after the knock, drive quiet when unchanged | "
          "alarm after the knock, but the drive alarms unchanged too | no alarm | "
          "delay on the quiet drives: median | range |")
    print("|---|---|---|---|---|---|---|---|")
    for level in sorted({float(r["knock_deg"]) for r in runs if float(r["knock_deg"]) > 0}):
        rs = [r for r in runs if abs(float(r["knock_deg"]) - level) < 1e-6]
        before, credited, uncredited, missed, delays = 0, 0, 0, 0, []
        for r in rs:
            first, knock_frame = int(r["first_alarm_frame"]), int(r["knock_frame"])
            if first < 0:
                missed += 1
            elif first < knock_frame:
                before += 1
            elif r["drive"] in noisy:
                uncredited += 1
            else:
                credited += 1
                delays.append((first - knock_frame) / RATE_HZ)
        median = f"{statistics.median(delays):.1f} s" if delays else "n/a"
        spread = f"{min(delays):.1f} to {max(delays):.1f} s" if delays else "n/a"
        print(f"| {level:g} deg | {len(rs)} | {before} | {credited} | {uncredited} | {missed} | {median} | {spread} |")


def ablation_table(folder):
    """One row per variant folder written by scripts/ablation.sh."""
    print("| variant | windows reading under 0.4 deg with nothing added | worst reading | "
          "1 deg added: corrected to within 0.3 deg |")
    print("|---|---|---|---|")
    for variant in sorted(os.listdir(folder)):
        rows = load_injections(os.path.join(folder, variant))
        if not rows:
            continue
        zero = [r["estimate_deg"] for r in rows if r["injected_deg"] == 0]
        one = [r["residual_deg"] for r in rows if r["injected_deg"] == 1.0]
        good = sum(z < ALARM_DEG for z in zero)
        fixed = sum(x < 0.3 for x in one)
        print(f"| {variant} | {good} of {len(zero)} ({100 * good / len(zero):.0f}%) | {max(zero):.2f} deg | "
              f"{fixed} of {len(one)} ({100 * fixed / len(one):.0f}%) |")


def main():
    if len(sys.argv) != 2:
        raise SystemExit(__doc__)
    folder = sys.argv[1]
    rows = load_injections(folder)
    if not rows:
        if any(glob.glob(os.path.join(folder, "*", "inject_*.csv"))):
            ablation_table(folder)
            return
        raise SystemExit(f"no inject_*.csv files in {folder}")
    drives = sorted({r["drive"] for r in rows})
    print(f"{len(drives)} drives, {sum(r['injected_deg'] == 0 for r in rows)} windows\n")
    injection_table(rows)
    print()
    per_drive_table(rows)
    monitor_table(folder)


if __name__ == "__main__":
    main()
