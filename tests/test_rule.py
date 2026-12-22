"""The alarm rule is written down twice: in the monitor (C++) and in knock/choose_settings.py, which picked the cut-off.
The monitor's own verdicts in the result files have to follow from the rule as the second one states it."""
import csv
import sys
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from knock.choose_settings import ALARM, flagged  # noqa: E402

TESTS = ROOT / "results/blind2"


def test_what_counts_as_flagged():
    window = lambda reading, vote, chance=20.0: flagged(np.array([[0, reading, vote, chance]]), 4)
    assert not window(0.39, 9)              # too small to matter
    assert window(0.41, 9)                  # large, and the scenes back it
    assert not window(0.41, 3)              # large, but they don't
    assert window(0.1, 0, chance=3)         # no better than chance: wrong, whatever the search found
    assert flagged(np.array([[0, 0.41, 0, 3.0]]), 0) and not flagged(np.array([[0, 0.39, 9, 3.0]]), 0)  # no cut-off: only the reading counts


@pytest.mark.parametrize("version", ["new", "final"])
def test_the_monitor_follows_the_same_rule(version):
    words = (TESTS / f"{version}_settings.txt").read_text().split()
    cut = float(words[words.index("--min-agreement") + 1])
    files = sorted(TESTS.glob(f"{version}_errors_*.csv"))
    assert len(files) == 10
    for r in (r for f in files for r in csv.DictReader(open(f))):
        reading, vote, chance = (float(r[k]) for k in ("estimate_deg", "agree_t", "chance_t"))
        if r["exceeds"] == "1":  # the reading on file may come from the second search, which has no say in the verdict
            assert vote >= cut or chance < cut
        elif abs(reading - ALARM) > 1e-6:  # exactly on the limit, the last digit decides, and the file does not have it
            assert not flagged(np.array([[0, reading, vote, chance]]), cut)
