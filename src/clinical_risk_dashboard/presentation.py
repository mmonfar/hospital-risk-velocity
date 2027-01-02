"""Presentation of risk-kinematics results: status colours, directive copy, labels.

Status colours, prompt copy and momentum labels live here. Every number it shows comes from
``risk_kinematics``; nothing here computes a score, a limit or a classification.

Brand notes: state is carried by an explicit text
label first; colour only reinforces it. The original emoji prefixes are dropped because
the identity bans emoji in body text.
"""

from dataclasses import dataclass
from typing import cast

import pandas as pd
from risk_kinematics import TREND_RUN_DAYS, StrategicStatus, Tolerance

# ── Colours ───────────────────────────────────────────────────────────────────
# Brand colours (mmonfar. teal and ink).
TEAL = "#008080"
INK = "#17242B"
INK_2 = "rgba(23, 36, 43, 0.62)"  # canvas at 62%, the brand's secondary-text rule

# NON-BRAND semantic constants. The identity has one accent and no red or amber on
# purpose; these two are this app's own traffic-light states for "outside tolerance" and
# "marginal", kept local exactly as staff_planner_app does. Always paired with a label.
RED = "#9C4530"
AMBER = "#8F6215"

# Momentum is "rising" above this acceleration, "cooling" below its negative (original
# app.py threshold). A display cut-off on a value risk_kinematics computed.
MOMENTUM_DEADBAND = 0.01


STATUS_RULE_BODY = (
    "The latest average is compared with the normal range of the chosen period. "
    "A rise that lasts for weeks becomes part of that range and can stop showing."
)


def status_rule_rows(days: int = TREND_RUN_DAYS) -> list[tuple[str, str, str]]:
    """The rule, one row per status: (tone letter, name, when it applies)."""
    return [
        ("r", "Alert", "The latest average is above the limit."),
        ("w", "Watch", f"Close to the limit, or the trend rose {days} days in a row."),
        ("t", "Stable", "Neither of the two."),
        ("n", "No data", "Too few days, or more empty days in a row than chance explains."),
    ]


@dataclass(frozen=True)
class StatusView:
    label: str
    """Exactly ``Tolerance.value``: the UI never renames the engine's classification."""
    colour: str
    directive: str


def status_view(status: StrategicStatus) -> StatusView:
    """How one ``StrategicStatus`` is shown. The directive is the one action, in a few words."""
    t = status.tolerance
    if t is Tolerance.OUTSIDE:
        colour = RED
        directive = "Go and look now"
    elif t is Tolerance.MARGINAL:
        colour = AMBER
        directive = "Brief the unit leads"
    elif t is Tolerance.WITHIN:
        colour = TEAL
        directive = "Keep watching"
    elif status.missing:
        colour = INK_2
        directive = "Check that the reports arrived"
    else:
        colour = INK_2
        directive = "Choose a longer period"
    return StatusView(label=t.value, colour=colour, directive=directive)


@dataclass(frozen=True)
class MomentumView:
    label: str
    context: str
    colour: str


def momentum_view(daily: pd.DataFrame, rising_trend: bool = False) -> MomentumView:
    """Label the latest complete day's acceleration (from ``calculate_risk_kinetics``).

    The card always says it is about the latest day and states the trend alongside, so a
    cooling latest day can never read as "all clear" while the trend line is still rising.
    """
    complete = daily.dropna()
    if complete.empty:
        return MomentumView("N/A", "Not enough days for a trend", INK_2)
    accel = float(complete.iloc[-1]["acceleration"])
    trend = (
        f"Trend: rising for {TREND_RUN_DAYS} days"
        if rising_trend
        else f"Trend: not rising for {TREND_RUN_DAYS} days"
    )
    if accel > MOMENTUM_DEADBAND:
        return MomentumView("Increasing", f"Latest day: accelerating. {trend}", RED)
    if accel < -MOMENTUM_DEADBAND:
        # Cooling on the latest day is not reassurance while the trend is rising.
        colour = AMBER if rising_trend else TEAL
        return MomentumView("Decreasing", f"Latest day: cooling. {trend}", colour)
    return MomentumView("Flat", f"Latest day: steady. {trend}", INK)


@dataclass(frozen=True)
class MomentumLines:
    """Two honest lines for the Momentum card: the latest day and the trend, with windows."""

    day: str
    trend: str
    colour: str


def _direction(value: float, up: str, down: str, flat: str) -> str:
    if value > MOMENTUM_DEADBAND:
        return up
    if value < -MOMENTUM_DEADBAND:
        return down
    return flat


def momentum_lines(daily: pd.DataFrame, window: int, no_data: bool = False) -> MomentumLines:
    """Latest day (acceleration) and the ``window``-day trend (velocity), from the engine.

    The two can differ: risk can still be rising over the window while the latest day eases
    off. Both are always shown, so the card never reads "all clear" next to a rising chart.
    With ``no_data`` (the status is NO_DATA) neither is shown: lost reports look like a fall.
    """
    complete = daily.dropna()
    if complete.empty or no_data:
        return MomentumLines("Latest day: n/a", f"{window}-day trend: n/a", INK_2)
    last = complete.iloc[-1]
    day = _direction(float(last["acceleration"]), "up", "down", "steady")
    trend = _direction(float(last["velocity"]), "rising", "falling", "flat")
    colour = TEAL
    if trend == "rising":
        colour = RED if day == "up" else AMBER
    elif day == "up":
        colour = AMBER
    elif trend == "flat" and day == "steady":
        colour = INK
    return MomentumLines(f"Latest day: {day}", f"{window}-day trend: {trend}", colour)


def _missing_text(status: StrategicStatus) -> str:
    """The lost days in words (No reports from 3 to 6 Apr), or "" when nothing looks lost."""
    if status.missing is None:
        return ""
    a, b = status.missing
    first = f"{a.day}" if (a.year, a.month) == (b.year, b.month) else f"{a.day} {a:%b}"
    return f"No reports from {first} to {b.day} {b:%b}"


def status_reason(status: StrategicStatus, sigma: float) -> str:
    """One plain line: why the status is what it is (states the trend rule when it applied)."""
    t = status.tolerance
    gap = _missing_text(status)
    note = f" {gap}: some may be missing." if gap else ""
    if t is Tolerance.NO_DATA:
        if gap:
            return f"{gap}: too many days to be chance. This is not a quiet unit."
        return "Not enough complete days in this period."
    if t is Tolerance.OUTSIDE:
        return f"The latest average is above the {sigma:g} σ limit.{note}"
    if t is Tolerance.MARGINAL:
        if status.z_score > sigma * 0.7:
            return f"The latest average is within 30% of the {sigma:g} σ limit.{note}"
        return f"Raised by the trend: it rose {TREND_RUN_DAYS} days in a row.{note}"
    return "The latest average is inside the normal range."


def units_missing_text(units: list[str]) -> str:
    """For the whole-hospital view: a total can hide that one unit's reports are lost."""
    return f" Reports look missing in {', '.join(units)}." if units else ""


def hotspot(df: pd.DataFrame) -> tuple[str, str]:
    """(unit, category) with the largest weighted-score total; ("N/A", "N/A") if empty."""
    if df.empty:
        return ("N/A", "N/A")
    totals = cast(pd.Series, df.groupby(["Unit", "Category"])["weighted_score"].sum())
    unit, category = cast(tuple[str, str], totals.idxmax())
    return (str(unit), str(category))
