"""Risk early warning dashboard (one screen): risk velocity and tolerance over incident reports.

Run from the repository root so ``.streamlit/config.toml`` is picked up
(the root ``app.py`` starts this file)::

    streamlit run app.py

All risk arithmetic (harm weights,
kinetics, control limit, z-score, tolerance) comes from ``risk_kinematics``; this file
only filters and wires. Layout lives in ``view.py`` and ``static/style.css``. Data is
synthetic (``sample_data``).
"""

from typing import cast

import pandas as pd
import streamlit as st
from risk_kinematics import Tolerance, calculate_risk_kinetics, classify

from clinical_risk_dashboard import presentation, stress, view
from clinical_risk_dashboard.sample_data import generate_incidents

st.set_page_config(page_title="Risk early warning", page_icon="◼", layout="wide")
# The page styles, with the local fonts inside.
st.html(f"<style>{view.stylesheet()}</style>")


def show(html: str) -> None:
    """Page parts go through st.markdown: st.html strips the inline SVG of the trend chart."""
    st.markdown(html, unsafe_allow_html=True)


# The mmonfar. wordmark sits in Streamlit's logo place. Its square is part of the drawing.
WORDMARK_SQUARE = '<rect x="4203.0" y="0" width="110.0" height="110.0" fill="#008080"/>'
if WORDMARK_SQUARE not in view.WORDMARK.read_text(encoding="utf-8"):
    raise ValueError("wordmark.svg lost its teal square")
st.logo(str(view.WORDMARK), size="large")


@st.cache_data
def load_data():
    return generate_incidents()


df = load_data()

WHOLE = "Whole hospital"
SIGMA_OPTIONS = {"1σ  Zero tolerance": 1, "2σ  Standard": 2, "3σ  Critical only": 3}
WINDOWS = {"3 days": 3, "7 days": 7, "15 days": 15}
span_days = int((df["Date"].max() - df["Date"].min()).days) + 1
PERIODS = {f"{d} days": d for d in (30, 60, span_days) if d <= span_days}
units = sorted(df["Unit"].unique())
scopes = [WHOLE, *units]


def _whole_log(scope: str, window: int, sigma: int) -> pd.DataFrame:
    """Every day of the log: a gap can start before the chosen period."""
    part = df if scope == WHOLE else cast(pd.DataFrame, df[df["Unit"] == scope])
    return calculate_risk_kinetics(part, window, sigma, df["Date"].min(), df["Date"].max()).daily


def _scope_of(df_part: pd.DataFrame, scope: str, window: int, sigma: int, start: pd.Timestamp):
    part = df_part if scope == WHOLE else cast(pd.DataFrame, df_part[df_part["Unit"] == scope])
    k = calculate_risk_kinetics(part, window, sigma, start, df["Date"].max())
    return classify(k.daily, k.mean, k.std, sigma, window, _whole_log(scope, window, sigma))


# The unit is chosen in the left nav or in the header: two widgets, kept in step.
if "scope_nav" not in st.session_state:
    # Open on the unit with the highest sigma now (default window and tolerance): the one
    # that needs attention first. The nav shows every unit's sigma, and "Whole hospital" is
    # one click away.
    _z = {u: _scope_of(df, u, 7, 2, df["Date"].min()).z_score for u in units}
    _first = max(_z, key=lambda u: _z[u])
    st.session_state["scope_nav"] = st.session_state["scope_hdr"] = _first


def _from_nav() -> None:
    st.session_state["scope_hdr"] = st.session_state["scope_nav"]


def _from_hdr() -> None:
    st.session_state["scope_nav"] = st.session_state["scope_hdr"]


# ── Left panel: units first, Settings at its foot. Settings is read first, because the unit
# list shows sigma for the chosen window and tolerance. ──
with st.sidebar:
    nav = st.container()
    with (
        st.container(key="settings"),
        st.popover("Settings", icon=":material/tune:", use_container_width=True),
    ):
        period_label = st.selectbox("Period", list(PERIODS), index=len(PERIODS) - 1, key="period")
        window = WINDOWS[st.selectbox("Average over", list(WINDOWS), index=1, key="window")]
        sigma_label = st.selectbox("Tolerance", list(SIGMA_OPTIONS), index=1, key="tolerance")
sigma = SIGMA_OPTIONS[sigma_label]

# ── Period filter ────────────────────────────────────────────────────────────────────
end_date = df["Date"].max()
start_date = end_date - pd.Timedelta(days=PERIODS[period_label] - 1)
in_period = cast(pd.DataFrame, df[df["Date"] >= start_date])


# ── Left nav: units with their sigma now (engine, same period, window and tolerance) ──────
def _nav_label(scope: str) -> str:
    s = _scope_of(in_period, scope, window, sigma, start_date)
    dot = {
        presentation.RED: ":red",
        presentation.AMBER: ":orange",
        presentation.INK_2: ":gray",  # no data: never the calm colour
    }.get(presentation.status_view(s).colour, ":primary")
    return f"{dot}[●]  {scope}   :gray[{view.status_sigma(s)}]"


with nav:
    show('<div class="mm-pane-name">Risk early warning</div>')
    show(view.nav_units_title_html())
    st.radio(
        "Unit",
        scopes,
        key="scope_nav",
        on_change=_from_nav,
        format_func=_nav_label,
        label_visibility="collapsed",
    )

selected = st.session_state["scope_nav"]
scope_title = selected

# ── Analytics: risk_kinematics only ──────────────────────────────────────────────────
df_f = (
    in_period if selected == WHOLE else cast(pd.DataFrame, in_period[in_period["Unit"] == selected])
)
kinetics = calculate_risk_kinetics(df_f, window, sigma, start_date, end_date)
status = classify(
    kinetics.daily,
    kinetics.mean,
    kinetics.std,
    sigma,
    window,
    _whole_log(selected, window, sigma),
)

status_v = presentation.status_view(status)
reason = presentation.status_reason(status, sigma)
if selected == WHOLE:
    lost = [u for u in units if _scope_of(in_period, u, window, sigma, start_date).missing]
    reason += presentation.units_missing_text(lost)
momentum = presentation.momentum_lines(
    kinetics.daily, window, status.tolerance is Tolerance.NO_DATA
)
hot_unit, hot_category = presentation.hotspot(df_f)

with st.container(key="head"):
    show(view.header_html(scope_title))
    # phone only: the title is the unit picker. On a laptop the unit is picked in the left list.
    st.selectbox("Unit", scopes, key="scope_hdr", on_change=_from_hdr)

with st.container(key="now_tabs"):
    now, trend, causes, stress_tab, method = st.tabs(["Now", "Trend", "Causes", "Stress", "Method"])
with now:
    answer = view.answer_html(
        n_reports=len(df_f),
        period_days=PERIODS[period_label],
        status=status,
        sigma=sigma,
        view=status_v,
        reason=reason,
        momentum=momentum,
        hot_unit=hot_unit,
        hot_category=hot_category,
    )
    show(
        view.now_html(
            answer=answer,
            daily=kinetics.daily,
            ucl=kinetics.ucl,
            status=status,
            sigma=sigma,
            scope=scope_title,
            window=window,
        )
    )
with trend:  # phone only: a laptop shows it beside the answer
    show(
        view.trend_html(
            daily=kinetics.daily,
            ucl=kinetics.ucl,
            status=status,
            sigma=sigma,
            scope=scope_title,
            window=window,
        )
    )

totals = cast(pd.Series, df_f.groupby("Category")["weighted_score"].sum()).sort_values(
    ascending=False
)
grand = float(totals.sum())
shares = [(str(k), float(v) / grand) for k, v in totals.items()] if grand > 0 else []
first, last = start_date, end_date
period_text = f"{first.day} {first:%b} to {last.day} {last:%b}" if not df_f.empty else "no days"
with causes:
    show(view.causes_html(shares=shares, scope=scope_title, period_text=period_text))
with stress_tab:
    show(view.stress_html(stress.load()))
with method:
    show(view.method_html(presentation.status_rule_rows()))
    show(view.footer_html())
