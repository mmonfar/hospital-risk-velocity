"""Risk velocity and acceleration over daily weighted harm scores.

The arithmetic is pinned by tests. Presentation (status colours, emoji, alert copy) stays with
the dashboard.
"""

from dataclasses import dataclass, replace
from enum import Enum
from typing import cast

import numpy as np
import pandas as pd

TREND_RUN_DAYS = 6
"""Days in a row the smoothed trend line must rise before the status reports a rising trend.

Six or more points in a row is the trend test in Carey's run-chart rules, as listed by
Anhoej 2015 (doi 10.1371/journal.pone.0121349), who reports that trend tests do not help to find
shifts and add false alarms. Our own simulation is in docs/evidence/rule_check.py. It is judged on the same
smoothed "Trend" line the dashboard chart draws, so the status can never contradict the chart.
"""

GAP_CHANCE = 0.001
"""A run of empty days less likely than this is read as lost reports, not as a quiet spell.
Our own choice, not from a source. Measured in docs/evidence/lost_days.py."""

CONFIDENCE_BY_SIGMA: dict[float, str] = {1: "68%", 2: "95%", 3: "99.7%"}


@dataclass(frozen=True)
class KineticSeries:
    daily: pd.DataFrame
    """One row per Date: weighted_score, raw_level, smooth, velocity, acceleration."""
    mean: float
    std: float
    ucl: float
    """Upper control limit for the smoothed line: mean + sigma * limit_sd."""
    limit_sd: float = 0.0
    """Spread of a ``window``-day average: std / sqrt(window). Used for ucl and for z."""


class Tolerance(Enum):
    OUTSIDE = "OUTSIDE TOLERANCE"
    MARGINAL = "MARGINAL VARIANCE"
    WITHIN = "WITHIN TOLERANCE"
    NO_DATA = "NO DATA"


@dataclass(frozen=True)
class StrategicStatus:
    z_score: float
    tolerance: Tolerance
    confidence: str
    """Label for sigma. Values outside 1-3 fall back to "95%"."""
    rising_trend: bool = False
    """True when the trend line rose every day for the last ``TREND_RUN_DAYS`` days."""
    missing: tuple[pd.Timestamp, pd.Timestamp] | None = None
    """First and last day of a run of empty days that looks like lost reports, if the
    latest average rests on it. Then the status is never WITHIN."""


MAX_SPAN = pd.Timedelta(days=20 * 366)
"""A longer log is taken as a mistyped date, such as 1900: every empty day counts as zero."""


def _days(dates: pd.Series) -> pd.Series:
    """The calendar day of each report. The clock time is dropped, never the report."""
    if any(isinstance(d, str) for d in dates):
        raise ValueError("dates are text; convert them first, day and month can be swapped")
    days = cast(pd.Series, pd.to_datetime(dates)).dt.normalize()
    blank = int(days.isna().sum())
    if blank:
        raise ValueError(f"{blank} report(s) with no date")
    if not days.empty and days.max() - days.min() > MAX_SPAN:
        raise ValueError(
            f"reports run from {days.min():%Y-%m-%d} to {days.max():%Y-%m-%d}; check the dates"
        )
    return days


def calculate_risk_kinetics(
    df: pd.DataFrame,
    window: int,
    sigma: float,
    start: pd.Timestamp | None = None,
    end: pd.Timestamp | None = None,
) -> KineticSeries:
    """Aggregate events per day, then smooth and differentiate.

    ``df`` needs ``Date``, ``weighted_score`` and ``raw_level`` (see ``add_harm_scores``).
    The days are reindexed to a complete daily calendar from the first to the last event:
    a day with no events counts as zero (``weighted_score`` and ``raw_level`` both 0), so the
    x axis is calendar-linear and every rate, mean, limit and velocity is per calendar day.
    ``start`` and ``end`` set the calendar when the period is known. Pass them for one unit of a
    hospital: without ``end`` the series stops at the unit's last report, so a unit that has been
    quiet for weeks would be judged on that old day as if it were today. A log with no report at
    all stays empty (NO_DATA). Reports outside the period raise ValueError, and so do blank
    dates, dates given as text and missing scores. A clock time in ``Date`` is ignored.
    Velocity and acceleration are differences over ``window`` days, divided by ``window``.

    ``smooth`` is a trailing moving average: ``rolling(window, min_periods=window).mean()``,
    not centred. There is no value before a full window of ``window`` days. Trailing is
    chosen by logic only (monitoring needs a value for today, which a centred window cannot
    give); no source was consulted on trailing versus centred.

    ``mean`` and ``std`` come from the daily ``weighted_score`` (the process sd, not the sd
    of the smoothed line). The limit is drawn for the smoothed line, so its spread is that
    of an average of ``window`` days: ``limit_sd = std / sqrt(window)`` and
    ``ucl = mean + sigma * limit_sd``. Sources: NIST/SEMATECH e-Handbook 6.3.2.4 and SAS/QC
    EWMACHART documentation (vendor) give the weight r = 2/(w+1) for a w-day average; the
    sigma/sqrt(w) form used here is our own algebra from them, not quoted from either.
    Example: a 7-day average at 2 sigma has its limit at mean + 0.76 daily sd
    (2 / sqrt(7) = 0.756). Adjacent points share window-1 days, so they are not independent.
    """
    if window < 1:
        raise ValueError(f"window must be >= 1, got {window}")
    if not sigma > 0:
        raise ValueError(f"sigma must be above 0, got {sigma}")

    df = df.assign(Date=_days(cast(pd.Series, df["Date"])))
    unscored = int(df[["weighted_score", "raw_level"]].isna().any(axis=1).sum())
    if unscored:
        raise ValueError(f"{unscored} report(s) with no score; they would count as zero")
    start = None if start is None else start.normalize()
    end = None if end is None else end.normalize()

    daily = df.groupby("Date").agg({"weighted_score": "sum", "raw_level": "mean"}).reset_index()
    if not daily.empty:
        first, last = daily["Date"].min(), daily["Date"].max()
        start = first if start is None else start
        end = last if end is None else end
        if first < start or last > end:
            raise ValueError(
                f"reports from {first} to {last} fall outside the period {start} to {end}"
            )
        calendar = pd.date_range(start, end, freq="D", name="Date")
        daily = (
            daily.set_index("Date")
            .reindex(calendar, fill_value=0.0)
            .reset_index()
            .astype({"weighted_score": float, "raw_level": float})
        )
    daily["smooth"] = daily["weighted_score"].rolling(window, min_periods=window).mean()
    daily["velocity"] = daily["smooth"].diff(window) / window
    daily["acceleration"] = daily["velocity"].diff(window) / window

    scores = cast(pd.Series, daily["weighted_score"])
    mean = float(scores.mean())
    std = float(cast(float, scores.std()))
    limit_sd = std / float(np.sqrt(window))
    return KineticSeries(
        daily=daily, mean=mean, std=std, ucl=mean + sigma * limit_sd, limit_sd=limit_sd
    )


def _empty_runs(empty: np.ndarray) -> list[tuple[int, int]]:
    """First and last index of every run of two or more empty days."""
    edges = np.flatnonzero(np.diff(np.concatenate([[False], empty, [False]]).astype(int)))
    return [(int(a), int(b) - 1) for a, b in zip(edges[::2], edges[1::2], strict=True) if b - a > 1]


def _chance(run: tuple[int, int], empty: np.ndarray, weekday: np.ndarray, use: np.ndarray) -> float:
    """Chance of this run of empty days, each day at the share of its own weekday in ``use``.

    Each weekday's share is pulled towards the share of all days, with the weight of two days:
    a few weeks are not enough to trust a weekday alone.
    """
    overall = (float(empty[use].sum()) + 0.5) / (int(use.sum()) + 1)
    chance = 1.0
    for day in weekday[run[0] : run[1] + 1]:
        same = use & (weekday == day)
        chance *= (float(empty[same].sum()) + 2 * overall) / (int(same.sum()) + 2)
    return chance


def missing_days(daily: pd.DataFrame, window: int) -> tuple[pd.Timestamp, pd.Timestamp] | None:
    """The longest run of empty days that touches the last ``window`` days and is too long to be
    chance; otherwise None. Of two equally long runs, the later one.

    How likely an empty day is comes from the unit itself, weekday by weekday, so a unit that
    never reports at weekends is judged on its working days. Three things are left out of that
    history: the run being judged, days before the unit's first report, and other runs that are
    too long to be chance, so an old outage cannot make a new one look normal. A run is too long
    when its chance is below ``GAP_CHANCE``. Days are taken as independent.

    Not noticed: one empty day, short gaps in a unit with few reports, and two gaps close
    together in a short log. A public holiday next to a weekend can be named as missing.
    """
    empty = (daily["raw_level"] == 0).to_numpy()
    if empty.all():
        return None
    weekday = pd.DatetimeIndex(daily["Date"]).dayofweek.to_numpy()
    history = np.arange(len(empty)) >= int(np.argmin(empty))
    runs = [r for r in _empty_runs(empty) if history[r[0]]]
    lost: list[tuple[int, int]] = []
    for run in sorted(runs, key=lambda r: (r[1] - r[0], r[1]), reverse=True):
        use = history.copy()
        use[run[0] : run[1] + 1] = False
        if _chance(run, empty, weekday, use) < GAP_CHANCE:
            lost.append(run)
            history = use
    recent = [r for r in lost if r[1] >= len(empty) - window]
    if not recent:
        return None
    dates = daily["Date"]
    return pd.Timestamp(dates.iloc[recent[0][0]]), pd.Timestamp(dates.iloc[recent[0][1]])


def classify(
    daily: pd.DataFrame,
    mean: float,
    std: float,
    sigma: float,
    window: int,
    history: pd.DataFrame | None = None,
) -> StrategicStatus:
    """Place the latest complete smoothed value against the risk appetite.

    "Latest complete" is the last row with no NaN in any column. ``smooth`` starts at day
    ``window``, velocity ``window`` days later and acceleration ``window`` days after that,
    so a period shorter than 3 x window days is NO_DATA. The z-score is
    ``(smooth - mean) / (std / sqrt(window))``, the same scale as the limit, so the chart
    line is over the limit exactly when ``z > sigma``. With ``std == 0`` the z-score is inf
    or nan. See ``calculate_risk_kinetics`` for sources.

    Trend rule (plain words): the status also looks at direction. If the smoothed trend
    line rose on each of the last ``TREND_RUN_DAYS`` days, a ward whose latest day is within
    normal variation is reported as MARGINAL, not WITHIN. The trend can only raise the
    status to MARGINAL; it never lowers one, and never overrides OUTSIDE.

    Lost reports: when ``missing_days`` finds a run of empty days under the latest average,
    the status is NO_DATA instead of WITHIN. MARGINAL and OUTSIDE stay, with the dates in
    ``missing``: a warning is never hidden. When ``daily`` is only a part of the log, such as the
    last 30 days, pass the daily series of the whole log as ``history``, up to the same last day:
    a gap that starts before the part would otherwise look like days before the first report.
    ``daily`` must hold ``Date`` and ``raw_level``, as ``calculate_risk_kinetics`` gives.
    """
    confidence = CONFIDENCE_BY_SIGMA.get(sigma, "95%")
    missing = missing_days(daily if history is None else history, window)
    complete = daily.dropna()
    if complete.empty:  # also a unit with no report at all in the period: still name the gap
        return StrategicStatus(
            z_score=0.0, tolerance=Tolerance.NO_DATA, confidence="N/A", missing=missing
        )

    latest = float(complete.iloc[-1]["smooth"])
    with np.errstate(divide="ignore", invalid="ignore"):
        z = float(np.float64(latest - mean) / (np.float64(std) / np.sqrt(window)))

    if z > sigma:
        tolerance = Tolerance.OUTSIDE
    elif z > sigma * 0.7:
        tolerance = Tolerance.MARGINAL
    else:
        tolerance = Tolerance.WITHIN
    rising = has_rising_trend(daily)
    if rising and tolerance is Tolerance.WITHIN:
        tolerance = Tolerance.MARGINAL
    status = StrategicStatus(
        z_score=z, tolerance=tolerance, confidence=confidence, rising_trend=rising
    )
    if missing is None:
        return status
    if tolerance is Tolerance.WITHIN:
        tolerance = Tolerance.NO_DATA
    return replace(status, tolerance=tolerance, missing=missing)


def has_rising_trend(daily: pd.DataFrame, run_days: int = TREND_RUN_DAYS) -> bool:
    """True if ``smooth`` rose on each of the last ``run_days`` consecutive days."""
    smooth = daily["smooth"].to_numpy(dtype=float)
    if len(smooth) < run_days + 1:
        return False
    steps = np.diff(smooth[-(run_days + 1) :])
    return bool(np.all(steps > 0))
