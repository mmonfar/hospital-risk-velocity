"""A quiet unit is judged on today, not on the day of its last report."""

import pandas as pd
import pytest

from risk_kinematics.kinetics import Tolerance, calculate_risk_kinetics, classify

START, END = pd.Timestamp("2026-01-01"), pd.Timestamp("2026-03-31")


def burst_then_silence() -> pd.DataFrame:
    """One report every fourth day, two a day on days 60 to 64, then nothing for 25 days."""
    days = [*range(0, 60, 4), *[d for d in range(60, 65) for _ in range(2)]]
    return pd.DataFrame(
        {"Date": [START + pd.Timedelta(days=d) for d in days], "weighted_score": 25, "raw_level": 5}
    )


def status(**period):
    k = calculate_risk_kinetics(burst_then_silence(), 7, 2, **period)
    return k, classify(k.daily, k.mean, k.std, 2, 7)


def test_silent_unit_is_judged_on_the_last_day_of_the_period():
    k, s = status(start=START, end=END)
    assert k.daily["Date"].iloc[-1] == END
    assert len(k.daily) == 90
    assert k.daily["smooth"].iloc[-1] == 0
    # Not Outside, as its last report would say; and 25 silent days are not called normal.
    assert s.tolerance is Tolerance.NO_DATA
    assert s.missing == (START + pd.Timedelta(days=65), END)


def test_without_a_period_the_series_still_runs_from_first_to_last_report():
    k, s = status()
    assert k.daily["Date"].iloc[-1] == START + pd.Timedelta(days=64)
    assert s.tolerance is Tolerance.OUTSIDE


def test_days_before_the_first_report_count_as_zero():
    log = burst_then_silence().query("Date >= '2026-02-01'")
    daily = calculate_risk_kinetics(log, 7, 2, start=START, end=END).daily
    assert daily["Date"].iloc[0] == START
    assert daily["weighted_score"].iloc[0] == 0


def test_no_report_at_all_stays_no_data():
    k = calculate_risk_kinetics(burst_then_silence().iloc[:0], 7, 2, start=START, end=END)
    assert classify(k.daily, k.mean, k.std, 2, 7).tolerance is Tolerance.NO_DATA


@pytest.mark.parametrize(
    "period", [{"start": pd.Timestamp("2026-01-05")}, {"end": pd.Timestamp("2026-03-01")}]
)
def test_a_period_that_would_cut_reports_is_refused(period):
    with pytest.raises(ValueError, match="outside the period"):
        calculate_risk_kinetics(burst_then_silence(), 7, 2, **period)
