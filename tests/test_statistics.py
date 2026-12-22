"""The ranges behind every reported number, and the rule that says whether two versions really differ."""
import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))
import summarise  # noqa: E402
from summarise import apart, exact_range, poisson_range  # noqa: E402


def roads(alarms, among=19, minutes=2.6):
    """False alarms on the first few of so many roads."""
    return [(alarms[i] if i < len(alarms) else 0, minutes) for i in range(among)]


def clear(o):
    return o["low"] > 0 or o["high"] < 0


def test_no_alarm_at_all_still_allows_a_rate_above_zero():
    assert poisson_range(0) == (0.0, pytest.approx(3.689, abs=1e-3))


def test_the_exact_range_is_the_one_from_the_tables():
    assert exact_range(8, 10) == pytest.approx((0.4439, 0.9748), abs=1e-4)      # Clopper and Pearson
    assert exact_range(10, 10) == (pytest.approx(0.6915, abs=1e-4), 1.0)


@pytest.mark.parametrize("many, tells", [(4, False), (5, False), (6, True)])
def test_one_alarm_each_on_this_many_roads_against_none(many, tells):
    o = apart(roads([1] * many), roads([]), 10)
    assert clear(o) == tells and o["luck"] == pytest.approx(2 / 2 ** many, abs=1e-3)


def test_many_alarms_on_one_road_are_one_piece_of_evidence():
    assert not clear(apart(roads([12]), roads([]), 10))


def test_the_other_way_round_the_answer_turns_round():
    a, b = roads([3, 1, 2, 2, 1, 4, 1]), roads([0, 1])
    there, back = apart(a, b, 10), apart(b, a, 10)
    assert there["more"] == pytest.approx(-back["more"]) and there["luck"] == back["luck"] and clear(there) and clear(back)


def test_two_versions_that_are_equally_good_are_rarely_told_apart(monkeypatch):
    """Made-up tests without any difference. Alarms come in clumps: a hard road is hard for both, and gives several."""
    monkeypatch.setattr(summarise.drawn, "__defaults__", (300,))
    dice, wrong, tries = np.random.default_rng(5), 0, 120
    for _ in range(tries):
        hard = dice.gamma(0.5, 2, 19)
        a, b = ([(int(k), 2.6) for k in dice.poisson(0.8 * 2.6 * hard * dice.gamma(0.5, 2, 19))] for _ in range(2))
        wrong += clear(apart(a, b, 10))
    assert wrong / tries <= 0.08      # 5% are allowed, and 120 tries scatter a little
