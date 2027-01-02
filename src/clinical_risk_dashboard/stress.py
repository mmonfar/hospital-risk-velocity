"""Stress test: what the dashboard says when something unusual happens in a unit.

Each event is put into made-up units with a known, steady habit of reporting. The dashboard's
own engine then judges the last day, with the page's default settings. The share of units that
get each status is stored in ``stress_results.json``, which the page reads.

The sizes of the events are our choice, not published figures. The result shows how the method
reacts, not how a hospital would do. Run: ``python -m clinical_risk_dashboard.stress``.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from concurrent.futures import ProcessPoolExecutor
from itertools import product
from pathlib import Path

import numpy as np
import pandas as pd
from risk_kinematics import HARM_WEIGHTS, Tolerance, calculate_risk_kinetics, classify

from clinical_risk_dashboard.sample_data import _LEVEL_PROBS, UNITS

RESULTS = Path(__file__).with_name("stress_results.json")
DAYS = 90
WINDOW = 7
SIGMA = 2
RUNS = 1000
PER_DAY = {"small": 5.5 / len(UNITS), "busy": 5.0}
"""Reports a day: a unit of the demo, and a busy one."""
CALM = ("nothing", "campaign")
"""Events that should not change the status; the others should."""

START = pd.Timestamp("2025-01-01")
WEIGHTS = np.array(list(HARM_WEIGHTS.values()))
PROBS = _LEVEL_PROBS / _LEVEL_PROBS.sum()
WORSE = np.array([0, 0, 0, 1, 1, 1, 1, 0, 0]) / 4  # D to G, as in the demo's surge

Log = list[list[int]]
"""One list a day with the harm level (0 is A, 8 is I) of each report."""


def _reports(rng: np.random.Generator, mean: float, probs: np.ndarray = PROBS) -> list[int]:
    return [int(x) for x in rng.choice(len(WEIGHTS), size=rng.poisson(mean), p=probs)]


def nothing(log: Log, rng: np.random.Generator, per_day: float) -> None:
    """A steady unit."""


def death(log: Log, rng: np.random.Generator, per_day: float) -> None:
    """One report with harm I on the last day."""
    log[-1].append(8)


def double(log: Log, rng: np.random.Generator, per_day: float) -> None:
    """Twice the reports for two weeks."""
    for day in log[-14:]:
        day += _reports(rng, per_day)


def worse(log: Log, rng: np.random.Generator, per_day: float) -> None:
    """Two weeks with the usual number of reports, all with harm D to G."""
    for i in range(DAYS - 14, DAYS):
        log[i] = [int(x) for x in rng.choice(len(WEIGHTS), size=len(log[i]), p=WORSE)]


def slow(log: Log, rng: np.random.Generator, per_day: float) -> None:
    """From the usual number to twice as many, evenly over 60 days."""
    for i, day in enumerate(log[-60:], start=1):
        day += _reports(rng, per_day * i / 60)


def campaign(log: Log, rng: np.random.Generator, per_day: float) -> None:
    """One week with three times the usual number on top, all without harm (A)."""
    for day in log[-7:]:
        day += [0] * int(rng.poisson(3 * per_day))


def lost(log: Log, rng: np.random.Generator, per_day: float) -> None:
    """Nothing in the log for the last five days."""
    for day in log[-5:]:
        day.clear()


def late(log: Log, rng: np.random.Generator, per_day: float) -> None:
    """Twice the reports for two weeks, and half of the last week is not in the log yet."""
    double(log, rng, per_day)
    for i in range(DAYS - 7, DAYS):
        log[i] = [x for x in log[i] if rng.random() < 0.5]


EVENTS: dict[str, tuple[str, Callable[[Log, np.random.Generator, float], None]]] = {
    "nothing": ("Nothing unusual", nothing),
    "death": ("One death today", death),
    "double": ("Reports double", double),
    "worse": ("Harm gets worse", worse),
    "slow": ("Slow rise, 2 months", slow),
    "campaign": ("Many no-harm reports", campaign),
    "lost": ("No reports for 5 days", lost),
    "late": ("Double, but half late", late),
}


def judge(log: Log) -> Tolerance:
    """The status the page would show on the last day of this log."""
    rows = [(START + pd.Timedelta(days=i), x) for i, day in enumerate(log) for x in day]
    frame = pd.DataFrame(rows, columns=["Date", "level"])
    frame["weighted_score"] = WEIGHTS[frame["level"].to_numpy(dtype=int)].astype(float)
    frame["raw_level"] = frame["level"] + 1.0
    end = START + pd.Timedelta(days=DAYS - 1)
    k = calculate_risk_kinetics(frame, WINDOW, SIGMA, START, end)
    return classify(k.daily, k.mean, k.std, SIGMA, WINDOW).tolerance


def shares(event: str, per_day: float, runs: int = RUNS) -> dict[str, float]:
    """Share of ``runs`` made-up units with each status after the event."""
    counts = dict.fromkeys(Tolerance, 0)
    for seed in range(runs):
        rng = np.random.default_rng(seed)  # the same unit for every event
        log = [_reports(rng, per_day) for _ in range(DAYS)]
        EVENTS[event][1](log, rng, per_day)
        counts[judge(log)] += 1
    return {t.name: round(n / runs, 3) for t, n in counts.items()}


def main() -> None:
    jobs = list(product(PER_DAY, EVENTS))
    with ProcessPoolExecutor(max_workers=6) as pool:
        done = list(pool.map(shares, [e for _, e in jobs], [PER_DAY[u] for u, _ in jobs]))
    units: dict[str, dict[str, dict[str, float]]] = {u: {} for u in PER_DAY}
    for (unit, event), result in zip(jobs, done, strict=True):
        units[unit][event] = result
    stored = {"runs": RUNS, "units": units}
    RESULTS.write_text(json.dumps(stored, indent=1) + "\n", encoding="utf-8")
    for unit, events in units.items():
        print(f"\n{unit}: {PER_DAY[unit]:.1f} reports a day")
        for e, s in events.items():
            print(f"  {EVENTS[e][0]:38s}" + "  ".join(f"{k} {v:5.1%}" for k, v in s.items()))


def noticed(stored: dict, unit: str, event: str) -> float:
    """Share of units whose status is anything but calm."""
    return 1 - stored["units"][unit][event][Tolerance.WITHIN.name]


def load() -> dict:
    """The stored result, or an empty dict when there is none."""
    return json.loads(RESULTS.read_text(encoding="utf-8")) if RESULTS.exists() else {}


if __name__ == "__main__":
    main()
