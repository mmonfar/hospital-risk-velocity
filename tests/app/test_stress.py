"""The stress test changes only what it says, and the page shows the stored figures."""

import numpy as np
import pytest
from risk_kinematics import Tolerance

from clinical_risk_dashboard import stress, view

RATE = 5.0


def _logs(event: str, seed: int = 3) -> tuple[stress.Log, stress.Log]:
    rng = np.random.default_rng(seed)
    before = [stress._reports(rng, RATE) for _ in range(stress.DAYS)]
    after = [list(day) for day in before]
    stress.EVENTS[event][1](after, rng, RATE)
    return before, after


@pytest.mark.parametrize(
    ("event", "days"),
    [("nothing", 0), ("death", 1), ("double", 14), ("worse", 14), ("slow", 60), ("campaign", 7), ("lost", 5), ("late", 14)],
)  # fmt: skip
def test_an_event_touches_only_its_last_days(event: str, days: int) -> None:
    before, after = _logs(event)
    first = stress.DAYS - days
    assert before[:first] == after[:first]
    assert (before != after) is (days > 0)


def test_size_of_each_event() -> None:
    def total(log: stress.Log, days: int) -> int:
        return sum(len(day) for day in log[-days:])

    before, after = _logs("death")
    assert after[-1] == [*before[-1], 8]  # 8 is level I, a death
    assert stress.WEIGHTS[8] == 81
    before, after = _logs("double")
    assert 1.6 < total(after, 14) / total(before, 14) < 2.4
    before, after = _logs("worse")
    assert [len(d) for d in after] == [len(d) for d in before]
    assert {x for day in after[-14:] for x in day} == {3, 4, 5, 6}  # D to G
    before, after = _logs("slow")
    assert 1.3 < total(after, 60) / total(before, 60) < 1.7  # half as many again on average
    before, after = _logs("campaign")
    extra = [day[len(old) :] for old, day in zip(before[-7:], after[-7:], strict=True)]
    assert {x for day in extra for x in day} == {0} and 80 < sum(map(len, extra)) < 130
    assert total(_logs("lost")[1], 5) == 0
    before, after = _logs("late")
    assert 0.6 < total(after, 7) / total(before, 7) < 1.4  # twice, then half


def test_the_judge_uses_the_page_rule_by_hand() -> None:
    """Three no-harm reports a day: a flat unit. Three deaths on the last day stand out."""
    flat = [[0, 0, 0] if i % 2 else [0, 0] for i in range(stress.DAYS)]
    assert stress.judge(flat) is Tolerance.WITHIN
    assert stress.judge([*flat[:-1], [8, 8, 8]]) is Tolerance.OUTSIDE
    assert stress.judge([*flat[:-5], [], [], [], [], []]) is Tolerance.NO_DATA


def test_stored_result_is_complete_and_can_be_made_again() -> None:
    stored = stress.load()
    assert stored["runs"] == stress.RUNS
    for unit, rate in stress.PER_DAY.items():
        assert list(stored["units"][unit]) == list(stress.EVENTS)
        for event, shares in stored["units"][unit].items():
            assert sum(shares.values()) == pytest.approx(1, abs=0.003)
            again = stress.shares(event, rate, runs=60)["WITHIN"]
            assert again == pytest.approx(shares["WITHIN"], abs=0.25), (unit, event)


def test_page_shows_the_stored_figures_and_says_what_it_misses() -> None:
    calm = {"OUTSIDE": 0.0, "MARGINAL": 0.0, "WITHIN": 1.0, "NO_DATA": 0.0}
    units = {u: {e: dict(calm) for e in stress.EVENTS} for u in stress.PER_DAY}
    units["small"]["death"] = {"OUTSIDE": 0.2, "MARGINAL": 0.1, "WITHIN": 0.6, "NO_DATA": 0.1}
    html = view.stress_html({"runs": 1000, "units": units})
    assert "After one death, 60% of small units still look calm" in html
    assert html.count("<b>40%</b>") == 1 and html.count("<b>0%</b>") == 15
    assert "1,000 made-up units" in html and "Look at every severe report yourself" in html
    assert view.stress_html({}) == ""
