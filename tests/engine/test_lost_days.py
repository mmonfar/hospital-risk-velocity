"""Whole days of reports lost from a log must not read as a quiet unit."""

import numpy as np
import pandas as pd
import pytest

from risk_kinematics import GAP_CHANCE, Tolerance, calculate_risk_kinetics, classify, missing_days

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


def test_the_cut_off_by_hand():
    """20 days outside the run, 4 of them empty: share (4 + 0.5) / 21 = 0.2143.
    Four days: 0.0021, stays. Five: 0.00045, lost."""
    base = [1, 0, 1, 1, 1] * 4  # ends with a report, so the run starts after it
    assert 0.2143**5 < GAP_CHANCE < 0.2143**4
    assert missing_days(judge(base + [0] * 4, 3)[0], 3) is None
    assert missing_days(judge(base + [0] * 5, 3)[0], 3) == (day(20), day(24))


@pytest.mark.parametrize("window", [3, 7, 15])
def test_a_log_with_no_gap_is_judged_as_before(window: int):
    _, s = judge([3, 2, 4] * 30, window)
    assert s.missing is None
    assert s.tolerance is Tolerance.WITHIN
