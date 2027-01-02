"""App-level tests with Streamlit's AppTest: the page renders and shows the engine's status."""

from pathlib import Path
from typing import cast

import pandas as pd
import pytest
import streamlit as st
from clinical_risk_dashboard import presentation, view
from clinical_risk_dashboard.sample_data import UNITS, generate_incidents
from risk_kinematics import StrategicStatus, calculate_risk_kinetics, classify
from streamlit.testing.v1 import AppTest

APP = Path(__file__).resolve().parents[2] / "src" / "clinical_risk_dashboard" / "app.py"
SIGMAS = {"1σ  Zero tolerance": 1, "2σ  Standard": 2, "3σ  Critical only": 3}


def run(at: AppTest | None = None) -> AppTest:
    if at is None:  # a page that has not run yet counts as empty, so "or" would drop it
        at = AppTest.from_file(str(APP), default_timeout=60)
    at.run()
    assert not at.exception, [e.value for e in at.exception]
    return at


def page_html(at: AppTest) -> str:
    return "\n".join(str(m.value) for m in at.markdown).replace("\u00a0", " ")


def engine(unit: str | None, window: int, sigma: int) -> StrategicStatus:
    df = generate_incidents()
    if unit is not None:
        df = cast(pd.DataFrame, df[df["Unit"] == unit])
    k = calculate_risk_kinetics(df, window, sigma)
    return classify(k.daily, k.mean, k.std, sigma, window)


@pytest.fixture(scope="module")
def default_run() -> AppTest:
    return run()


def test_opens_on_the_unit_that_needs_attention(default_run: AppTest) -> None:
    z = {u: engine(u, 7, 2).z_score for u in UNITS}
    assert default_run.radio(key="scope_nav").value == max(z, key=lambda u: z[u])


def test_page_has_four_tabs_one_chart_and_the_rule(default_run: AppTest) -> None:
    html = page_html(default_run)
    assert [t.label for t in default_run.tabs] == ["Now", "Trend", "Causes", "Stress", "Method"]
    assert "How the status is decided" in html
    assert 'class="trend"' in html
    assert 'class="limit"' in html
    assert 'class="zone"' in html
    assert "Now:" in html


def test_status_card_shows_the_engine_status_and_a_reason(default_run: AppTest) -> None:
    status = engine("CICU", 7, 2)
    html = page_html(default_run)
    assert status.tolerance.value.lower() in html.lower()
    assert presentation.status_reason(status, 2) in html
    assert presentation.status_view(status).directive in html


def test_momentum_names_both_the_latest_day_and_the_window_trend(default_run: AppTest) -> None:
    html = page_html(default_run)
    assert "latest day:" in html
    assert "7-day trend (" in html


def test_footer_notices_are_present(default_run: AppTest) -> None:
    html = page_html(default_run)
    assert "Not a medical device" in html
    assert "AGPL-3.0" in html
    assert "CC BY-NC 4.0" in html
    assert "synthetic data" in html.lower()


@pytest.mark.parametrize(
    ("sigma_label", "window"), [("1σ  Zero tolerance", 3), ("3σ  Critical only", 15)]
)
def test_status_follows_controls(sigma_label: str, window: int) -> None:
    at = run()
    at.selectbox(key="window").set_value(f"{window} days")
    at.selectbox(key="tolerance").set_value(sigma_label)
    run(at)
    unit = at.radio(key="scope_nav").value
    expected = engine(unit, window, SIGMAS[sigma_label]).tolerance
    assert expected.value.lower() in page_html(at).lower()


def test_header_unit_and_nav_stay_in_step() -> None:
    at = run()
    at.selectbox(key="scope_hdr").set_value("Emergency")
    run(at)
    assert at.radio(key="scope_nav").value == "Emergency"
    assert 'rw-h1">Emergency</h1>' in page_html(at)
    assert presentation.status_reason(engine("Emergency", 7, 2), 2) in page_html(at)


def test_whole_hospital_is_one_click_away() -> None:
    at = run()
    at.radio(key="scope_nav").set_value("Whole hospital")
    run(at)
    assert 'rw-h1">Whole hospital</h1>' in page_html(at)
    assert engine(None, 7, 2).tolerance.value.lower() in page_html(at).lower()


def test_short_period_still_renders() -> None:
    at = run()
    at.selectbox(key="period").set_value("30 days")
    run(at)
    assert "Reports in 30 days" in page_html(at)


def test_page_carries_the_mmonfar_wordmark() -> None:
    """One logo, in Streamlit's own logo place, drawn and with the teal square."""
    svg = view.WORDMARK.read_text(encoding="utf-8")
    assert '<rect x="4203.0" y="0" width="110.0" height="110.0" fill="#008080"/>' in svg
    assert APP.read_text(encoding="utf-8").count("st.logo(") == 1


def test_lost_days_before_the_30_day_view_are_named(monkeypatch: pytest.MonkeyPatch) -> None:
    """Every unit loses 33 days; the 30-day view starts inside the gap."""
    full = generate_incidents()
    first = full["Date"].min()
    gone = full["Date"].between(first + pd.Timedelta(days=55), first + pd.Timedelta(days=87))
    extra = full[gone].copy()  # a busy log, so that the gap cannot be chance
    extra["Date"] = extra["Date"] - pd.Timedelta(days=40)
    log = pd.concat([full[~gone], extra])
    monkeypatch.setattr("clinical_risk_dashboard.sample_data.generate_incidents", lambda: log)
    st.cache_data.clear()  # the page keeps the log of an earlier test
    at = AppTest.from_file(str(APP), default_timeout=60)
    run(at).radio(key="scope_nav").set_value("Whole hospital")
    at.selectbox(key="period").set_value("30 days")
    html = page_html(run(at))
    st.cache_data.clear()
    assert "25 Feb" in html and "29 Mar" in html


@pytest.mark.parametrize("period", ["30 days", "60 days", "90 days"])
def test_a_unit_silent_for_the_whole_period_is_named(
    monkeypatch: pytest.MonkeyPatch, period: str
) -> None:
    """NICU sends nothing after 24 Feb: the 30-day view holds none of its reports."""
    full = generate_incidents(seed=0, surge_days=0)
    log = full[(full["Unit"] != "NICU") | (full["Date"] < pd.Timestamp("2025-02-25"))]
    monkeypatch.setattr("clinical_risk_dashboard.sample_data.generate_incidents", lambda: log)
    st.cache_data.clear()
    at = run()
    at.radio(key="scope_nav").set_value("Whole hospital")
    at.selectbox(key="period").set_value(period)
    whole = page_html(run(at))
    at.radio(key="scope_nav").set_value("NICU")
    unit = page_html(run(at))
    st.cache_data.clear()
    assert "Reports look missing in NICU." in whole
    assert "No reports from 25 Feb to 31 Mar" in unit
