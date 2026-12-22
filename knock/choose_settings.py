#!/usr/bin/env python3
"""Choose the open settings of a round, by the same rule both times, and write them down before its blind test.

    knock/choose_settings.py place          where to put an outline point, and the cut-off of the vote: writes knock/new_settings.txt
    knock/choose_settings.py surroundings   how far around an edge must stand out, and the cut-off:      writes knock/final_settings.txt
                                            (0 is off; --place beam and --wide-gamma are not up for choice: one corrects
                                            --place boundary, and the other changes no verdict, only the correction)

The rule: take the pair with the best balance, which is the share of 0.5 to 1 degree errors flagged minus the share of
healthy windows flagged. The simulator counts for half, and the real drives the monitor has already seen for the other
half: twelve in the first round, and those plus the fifteen of the first blind test in the second. The balance is
usually flat near its top, so the cut-off is the middle of every value within one percentage point of the best. Drives
of a blind test that is still to come play no part.
"""
import csv
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
RESULTS = ROOT / "results"
ALARM = 0.4
GRID = np.arange(0, 15.01, 0.5)
ROUNDS = {
    "place": {"values": ("hit", "boundary"), "writes": "new_settings.txt", "settings": "--sweep cw --min-travel 1 --place {value} --min-agreement {cut:g}",
              "files": lambda v: {"simulator": (RESULTS / "carla/place").glob(f"*_{v}.csv"), "real drives": (RESULTS / "dev").glob(f"{v}_*.csv")}},
    "surroundings": {"values": ("0", "8", "15", "30"), "writes": "final_settings.txt", "settings": "--sweep cw --min-travel 1 --place beam --surroundings {value} --wide-gamma 0.9 --min-agreement {cut:g}",
                     "files": lambda v: {"simulator": (RESULTS / "surroundings").glob(f"{int(v):02d}_Town*.csv"), "real drives": (RESULTS / "surroundings").glob(f"{int(v):02d}_2011*.csv")}},
}


def load(paths):
    """(error added, reading, agreement, how clearly the calibration in use beats chance) for every window. Round one had no such test."""
    return np.array([[float(r["injected_deg"]), float(r["estimate_deg"]), float(r["agree_t"]), float(r.get("chance_t", "inf"))] for p in sorted(paths) for r in csv.DictReader(open(p))])


def flagged(rows, t):
    """The monitor's own verdict for a cut-off: a large reading that the scenes back, or a calibration that does not beat chance."""
    return np.mean((rows[:, 1] >= ALARM) & (rows[:, 2] >= t) | (rows[:, 3] < t)) if t > 0 else np.mean(rows[:, 1] >= ALARM)


def main():
    if len(sys.argv) != 2 or sys.argv[1] not in ROUNDS:
        sys.exit(__doc__)
    name, this = sys.argv[1], ROUNDS[sys.argv[1]]
    best = {}
    for value in this["values"]:
        both = {k: load(paths) for k, paths in this["files"](value).items()}
        healthy = {k: v[v[:, 0] == 0] for k, v in both.items()}
        hurt = {k: v[v[:, 0] > 0] for k, v in both.items()}
        print(f"\n--{name} {value}: windows (healthy, with an error added)", {k: (len(healthy[k]), len(hurt[k])) for k in both})
        print("cut-off   healthy windows flagged      errors flagged           balance\n          simulator  real drives       simulator  real drives")
        balance = []
        for t in GRID:
            h, e = [flagged(healthy[k], t) for k in both], [flagged(hurt[k], t) for k in both]
            balance.append(np.mean(e) - np.mean(h))
            print(f"{t:5.1f}     {100*h[0]:6.1f}%    {100*h[1]:6.1f}%          {100*e[0]:6.1f}%    {100*e[1]:6.1f}%         {100*balance[-1]:5.1f}")
        good = GRID[np.array(balance) >= max(balance) - 0.01]
        best[value] = max(balance), np.round(good.min() + good.max()) / 2
        print(f"best balance {100*max(balance):.1f}; within a point of it from {good.min():g} to {good.max():g}")
    value = max(best, key=lambda v: best[v][0])
    settings = this["settings"].format(value=value, cut=best[value][1])
    (ROOT / "knock" / this["writes"]).write_text(settings + "\n")
    print("\nchosen:", settings)


if __name__ == "__main__":
    main()
