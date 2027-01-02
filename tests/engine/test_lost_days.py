"""Whole days of reports lost from a log must not read as a quiet unit."""

import numpy as np
import pandas as pd
import pytest

from risk_kinematics import Tolerance, calculate_risk_kinetics, classify, kinetics, missing_days

START = pd.Timestamp("2026-01-01")  # a Thursday


def judge(counts: list[int], window: int = 7):
    days = pd.date_range(START, periods=len(counts))
    log = pd.DataFrame({"Date": np.repeat(days, counts), "weighted_score": 1.0, "raw_level": 1.0})
    k = calculate_risk_kinetics(log, window, 2, start=START, end=days[-1])
    return k.daily, classify(k.daily, k.mean, k.std, 2, window)


def day(n: int) -> pd.Timestamp:
    return START + pd.Timedelta(days=n)


def test_four_lost_days_in_a_busy_unit_are_no_data_not_within():
    _, s = judge([3, 2, 4] * 30 + [0, 0, 0, 0, 3])
    assert s.tolerance is Tolerance.NO_DATA
    assert s.missing == (day(90), day(93))


def test_an_alert_is_never_hidden():
    _, s = judge([3, 2, 4] * 30 + [0, 0, 60])
    assert s.tolerance is Tolerance.OUTSIDE
    assert s.missing == (day(90), day(91))


def test_a_warning_is_kept_with_the_dates():
    _, s = judge([3, 2, 4] * 30 + [0, 0, 16])
    assert s.tolerance is Tolerance.MARGINAL
    assert s.missing == (day(90), day(91))


def test_empty_weekends_are_not_lost_days():
    week = [3, 2, 4, 3, 2]
    counts = [3, 2, 0, 0] + (week + [0, 0]) * 20
    _, s = judge(counts)
    assert s.missing is None
    assert s.tolerance is not Tolerance.NO_DATA


def test_a_unit_that_is_often_empty_is_not_flagged_for_a_quiet_week():
    _, s = judge([1, 0, 0, 0] * 25 + [0, 0, 0, 0])
    assert s.missing is None


def test_a_gap_outside_the_latest_average_does_not_change_the_status():
    daily, s = judge([3, 2, 4] * 20 + [0] * 5 + [3, 2, 4] * 5)
    assert s.missing is None
    assert missing_days(daily, 16) == (day(60), day(64))  # the window just reaches its last day
    assert missing_days(daily, 15) is None


def test_one_empty_day_is_never_enough():
    assert judge([3] * 2000 + [0])[1].missing is None


def test_an_old_outage_does_not_hide_a_new_one():
    _, s = judge([3, 2, 4] * 10 + [0] * 30 + [3, 2, 4] * 10 + [0] * 4)
    assert s.tolerance is Tolerance.NO_DATA
    assert s.missing == (day(90), day(93))


def test_days_before_the_first_report_do_not_count_as_quiet_days():
    _, s = judge([0] * 60 + [3, 2, 4] * 10 + [0] * 7)
    assert s.tolerance is Tolerance.NO_DATA
    assert s.missing == (day(90), day(96))


def test_lost_working_days_in_a_unit_that_never_reports_at_weekends():
    counts = [8 if day(i).dayofweek < 5 else 0 for i in range(180)]
    assert day(179).dayofweek == 0  # a Monday: the weekend before it is normal
    assert judge(counts)[1].missing is None
    lost = counts[:177]  # ends on Friday 26 June
    lost[173:] = [0] * 4  # Tuesday to Friday
    assert judge(lost)[1].missing == (day(173), day(176))


def test_of_two_equal_gaps_the_later_is_named():
    assert judge([3, 2, 4] * 30 + [0, 0, 0, 3, 0, 0, 0])[1].missing == (day(94), day(96))


def test_the_cut_off_by_hand():
    """28 days, 4 per weekday, empty on the 1st, 8th, 15th and 22nd: all the same weekday (Friday).
    All days: (4 + 0.5) / 29 = 0.155. A Friday: (4 + 0.31) / 6 = 0.718.
    Another day: 0.31 / 6 = 0.0517.
    Saturday and Sunday lost: 0.0027, stays. With Monday: 0.00014, lost."""
    base = [1, 0, 1, 1, 1, 1, 1] * 4  # starts on a Thursday, so the next day is a Thursday too
    thursday = [1, 1]  # Thursday and Friday with a report: then Saturday comes
    few = judge(base + thursday + [0, 0], 3)[0]
    more = judge(base + thursday + [0, 0, 0], 3)[0]
    assert missing_days(few, 3) is None
    assert missing_days(more, 3) == (day(30), day(32))


@pytest.mark.parametrize("window", [3, 7, 15])
def test_a_log_with_no_gap_is_judged_as_before(window: int):
    _, s = judge([3, 2, 4] * 30, window)
    assert s.missing is None
    assert s.tolerance is Tolerance.WITHIN


def test_known_limit_two_gaps_in_a_three_week_log():
    """Stated in the README: an older short gap hides a newer one only while the log is short."""
    base = [3, 2, 4] * 40
    assert judge(base[:6] + [0] * 2 + base[:10] + [0] * 3)[1].missing is None
    assert judge(base + [0] * 2 + base[:10] + [0] * 3)[1].missing is not None


def test_a_gap_that_starts_before_the_chosen_period_is_still_named():
    """60 days of reports, 29 lost days, 3 reports. The 30-day view starts inside the gap."""
    days = pd.date_range(START, periods=90)
    counts = [3, 2, 4] * 20 + [0] * 29 + [3]
    log = pd.DataFrame({"Date": np.repeat(days, counts), "weighted_score": 1.0, "raw_level": 1.0})
    whole = calculate_risk_kinetics(log, 7, 3, START, days[-1]).daily
    k = calculate_risk_kinetics(log[log["Date"] >= day(60)], 7, 3, day(60), days[-1])
    s = classify(k.daily, k.mean, k.std, 3, 7, history=whole)
    assert s.tolerance is Tolerance.NO_DATA
    assert s.missing == (day(60), day(88))


def test_the_chance_of_one_gap_by_hand():
    """Three weeks. Empty: day 1 (weekday 1) and the gap, days 15 and 16 (weekdays 1 and 2).
    All days left: (1 + 0.5) / (19 + 1) = 0.075.
    Weekday 1: (1 + 2 * 0.075) / (2 + 2) = 0.2875. Weekday 2: (0 + 0.15) / 4 = 0.0375."""
    weekday = np.tile(np.arange(7), 3)
    empty = np.isin(np.arange(21), [1, 15, 16])
    use = ~np.isin(np.arange(21), [15, 16])
    assert kinetics._chance((15, 16), empty, weekday, use) == pytest.approx(0.2875 * 0.0375)


def test_history_starts_on_the_day_of_the_first_report(monkeypatch: pytest.MonkeyPatch):
    daily, _ = judge([0] * 5 + [3] * 20 + [0] * 3)
    seen: list[np.ndarray] = []

    def spy(run, empty, weekday, use):
        seen.append(use.copy())
        return 1.0

    monkeypatch.setattr(kinetics, "_chance", spy)
    missing_days(daily, 7)
    assert len(seen) == 1  # the quiet days before the first report are not judged
    assert np.flatnonzero(seen[0]).tolist() == list(range(5, 25))


def test_a_gap_exactly_at_the_limit_is_not_called_lost(monkeypatch: pytest.MonkeyPatch):
    daily, _ = judge([3] * 20 + [0] * 3)
    assert kinetics.GAP_CHANCE == 0.001
    monkeypatch.setattr(kinetics, "_chance", lambda *_: 0.001)
    assert missing_days(daily, 7) is None
    monkeypatch.setattr(kinetics, "_chance", lambda *_: 0.000999)
    assert missing_days(daily, 7) == (day(20), day(22))


def test_a_log_too_short_to_judge_has_no_score():
    _, s = judge([3, 2, 4])
    assert s.tolerance is Tolerance.NO_DATA
    assert s.z_score == 0.0
    assert kinetics.CONFIDENCE_BY_SIGMA == {1: "68%", 2: "95%", 3: "99.7%"}
