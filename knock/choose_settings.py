#!/usr/bin/env python3
"""Choose the two open settings, --place and --min-agreement, and write knock/new_settings.txt.

    knock/choose_settings.py results/carla results/dev

One rule for both: take the pair with the best balance, which is the share of 0.5 to 1 degree errors flagged minus
the share of healthy windows flagged. The simulator counts for half and the twelve real drives that
calib-drift-monitor had already used for the other half. The balance is usually flat near its top, so the cut-off is
the middle of every value within one percentage point of the best. The blind-test drives play no part here.
"""
import csv
import sys
from pathlib import Path

import numpy as np

ALARM = 0.4
GRID = np.arange(0, 15.01, 0.5)


def load(paths):
    """(error added, reading, agreement) for every window."""
    return np.array([[float(r["injected_deg"]), float(r["estimate_deg"]), float(r["agree_t"])] for p in paths for r in csv.DictReader(open(p))])


def flagged(rows, t):
    return np.mean((rows[:, 1] >= ALARM) & ((rows[:, 2] >= t) | (t == 0)))


def main():
    carla, dev = map(Path, sys.argv[1:3])
    best = {}
    for place in ("hit", "boundary"):
        both = {"simulator": load(sorted(carla.glob(f"place/*_{place}.csv"))), "real drives": load(sorted(dev.glob(f"{place}_*.csv")))}
        healthy = {k: v[v[:, 0] == 0] for k, v in both.items()}
        hurt = {k: v[v[:, 0] > 0] for k, v in both.items()}
        print(f"\n--place {place}: windows (healthy, with an error added)", {k: (len(healthy[k]), len(hurt[k])) for k in both})
        print("cut-off   healthy windows flagged      errors flagged           balance\n          simulator  real drives       simulator  real drives")
        balance = []
        for t in GRID:
            h, e = [flagged(healthy[k], t) for k in both], [flagged(hurt[k], t) for k in both]
            balance.append(np.mean(e) - np.mean(h))
            print(f"{t:5.1f}     {100*h[0]:6.1f}%    {100*h[1]:6.1f}%          {100*e[0]:6.1f}%    {100*e[1]:6.1f}%         {100*balance[-1]:5.1f}")
        good = GRID[np.array(balance) >= max(balance) - 0.01]
        best[place] = max(balance), np.round(good.min() + good.max()) / 2
        print(f"best balance {100*max(balance):.1f}; within a point of it from {good.min():g} to {good.max():g}")
    place = max(best, key=lambda p: best[p][0])
    settings = f"--sweep cw --min-travel 1 --place {place} --min-agreement {best[place][1]:g}"
    Path(__file__).with_name("new_settings.txt").write_text(settings + "\n")
    print("\nchosen:", settings)


main()
