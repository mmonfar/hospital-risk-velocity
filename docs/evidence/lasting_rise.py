"""How well the status sees a rise that lasts. Synthetic data only.

Stable ward, 2 reports a day, 90-day period, 7-day window, 2 sigma, squared weights. The number of
reports doubles (or triples) some days before the end and stays there. Counted: how often the status
on the last day is Outside tolerance. "Own period" is the tool: mean and sd come from the whole
period, the rise included. "First 30 days" takes them from the first 30 days only (not in the tool).
Run from the repository root: python docs/evidence/lasting_rise.py
"""

import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))
from risk_kinematics import HARM_LEVELS, add_harm_scores  # noqa: E402
from risk_kinematics.kinetics import Tolerance, calculate_risk_kinetics, classify  # noqa: E402

RUNS, DAYS, RATE, WINDOW, SIGMA = 1000, 90, 2.0, 7, 2
MIX = np.array([30, 25, 18, 12, 7, 4, 2, 1, 1]) / 100
"""Share of reports per level A to I: a made-up mix."""
START = pd.Timestamp("2026-01-01")


def one(job: tuple[float, int]) -> str:
    factor, since = job
    rng = np.random.default_rng([20261230, int(factor * 10), since])
    own = fixed = 0
    for _ in range(RUNS):
        rate = np.where(np.arange(DAYS) >= DAYS - since, RATE * factor, RATE)
        day = np.repeat(np.arange(DAYS), rng.poisson(rate))
        log = pd.DataFrame(
            {
                "Date": START + pd.to_timedelta(day, unit="D"),
                "Harm_Level": rng.choice(list(HARM_LEVELS), day.size, p=MIX),
            }
        )
        end = START + pd.Timedelta(days=DAYS - 1)
        k = calculate_risk_kinetics(add_harm_scores(log), WINDOW, SIGMA, START, end)
        base = k.daily["weighted_score"].iloc[:30]
        for name, mean, std in (("own", k.mean, k.std), ("fixed", base.mean(), base.std())):
            out = classify(k.daily, mean, std, SIGMA, WINDOW).tolerance is Tolerance.OUTSIDE
            own += out and name == "own"
            fixed += out and name == "fixed"
    label = "stable" if factor == 1 else f"x{factor:g} for {since} days"
    return f"| {label} | {own / RUNS:.0%} | {fixed / RUNS:.0%} |"


if __name__ == "__main__":
    jobs = [(1.0, 0), *[(f, s) for f in (2.0, 3.0) for s in (7, 14, 30, 45, 60)]]
    with ProcessPoolExecutor(6) as pool:
        print("| Rise | Own period (the tool) | First 30 days |\n|---|---|---|")
        print("\n".join(pool.map(one, jobs)))
