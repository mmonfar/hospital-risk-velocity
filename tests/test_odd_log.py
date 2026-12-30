"""A log with odd cells must never lose a report without saying so."""

import pandas as pd
import pytest

from risk_kinematics.harm import add_harm_scores
from risk_kinematics.kinetics import calculate_risk_kinetics


def log(last_level="I"):
    return pd.DataFrame(
        {"Date": pd.date_range("2026-01-01", periods=40), "Harm_Level": ["C"] * 39 + [last_level]}
    )


def total(df):
    return (
        calculate_risk_kinetics(add_harm_scores(df), window=7, sigma=2)
        .daily["weighted_score"]
        .sum()
    )


@pytest.mark.parametrize("typed", ["i", "I ", " i"])
def test_a_death_counts_however_the_letter_is_typed(typed):
    assert total(log(typed)) == 39 * 9 + 81


@pytest.mark.parametrize("typed", ["Death", "Z", "", None, float("nan"), 9])
def test_an_unknown_level_stops_instead_of_counting_as_zero(typed):
    with pytest.raises(ValueError, match="1 report.*A to I"):
        add_harm_scores(log(typed))


def test_a_missing_score_stops_instead_of_counting_as_zero():
    df = add_harm_scores(log())
    df.loc[39, "weighted_score"] = float("nan")
    with pytest.raises(ValueError, match="no score"):
        calculate_risk_kinetics(df, window=7, sigma=2)


def test_reports_with_a_clock_time_are_all_counted_on_their_day():
    df = log()
    df["Date"] += pd.to_timedelta([i % 24 for i in range(40)], unit="h")
    assert total(df) == total(log())


def test_a_clock_time_in_the_period_does_not_lose_reports():
    df = add_harm_scores(log())
    series = calculate_risk_kinetics(
        df, 7, 2, start=pd.Timestamp("2026-01-01 08:00"), end=pd.Timestamp("2026-02-09 08:00")
    )
    assert series.daily["weighted_score"].sum() == total(log())


def test_a_blank_date_stops():
    df = log()
    df.loc[20, "Date"] = pd.NaT
    with pytest.raises(ValueError, match="1 report.*no date"):
        total(df)


def test_dates_as_text_stop_because_day_and_month_can_be_swapped():
    df = log()
    df["Date"] = df["Date"].dt.strftime("%d/%m/%Y")
    with pytest.raises(ValueError, match="text"):
        total(df)


def test_plain_python_dates_are_read():
    df = log()
    df["Date"] = df["Date"].dt.date
    assert total(df) == total(log())


def test_a_limit_below_the_mean_is_refused():
    with pytest.raises(ValueError, match="sigma"):
        calculate_risk_kinetics(add_harm_scores(log()), window=7, sigma=-2)


def test_one_date_typed_as_1900_stops():
    df = log()
    df.loc[0, "Date"] = pd.Timestamp("1900-01-01")
    with pytest.raises(ValueError, match="from 1900-01-01"):
        total(df)
