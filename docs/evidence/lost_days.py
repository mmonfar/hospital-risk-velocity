"""What lost days of reports do to the status. Synthetic data only. Changes nothing in the tool.

Every unit has 180 made-up days, one point per report, 7-day window, 2 sigma. Poisson reports;
"weekends" puts the same number of reports in five days a week; "uneven" draws from a much wider
spread (negative binomial, one cluster). "Lost" doubles the rate in the last 10 days, so there is
something to find, then removes 4 of the last 5 days, or the last 7. "Working days lost" takes the
weekend unit and removes its last Tuesday to Friday; the day judged is that Friday.
Run from the repository root: python docs/evidence/lost_days.py   (about a minute)
"""

import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))
from risk_kinematics import Tolerance, calculate_risk_kinetics, classify  # noqa: E402

UNITS, DAYS, WINDOW, SIGMA = 400, 180, 7, 2
START = pd.Timestamp("2026-01-01")
WORKDAY = np.array([(START + pd.Timedelta(days=i)).weekday() < 5 for i in range(DAYS)])


def status(counts: np.ndarray) -> Tolerance:
    days = pd.date_range(START, periods=len(counts))
    log = pd.DataFrame({"Date": np.repeat(days, counts), "weighted_score": 1.0, "raw_level": 1.0})
    k = calculate_risk_kinetics(log, WINDOW, SIGMA, start=START, end=days[-1])
    return classify(k.daily, k.mean, k.std, SIGMA, WINDOW).tolerance


def share(draws: list[np.ndarray], wanted: Tolerance) -> str:
    return f"{np.mean([status(c) is wanted for c in draws]):.1%}"


def main() -> None:
    rng = np.random.default_rng(5)
    none, within = Tolerance.NO_DATA, Tolerance.WITHIN
    print("| Reports a day | Wrong No data: steady | weekends | uneven |", end="")
    print(" 4 days lost: Within | No data | 7 days lost: Within | No data |", end="")
    print(" Working days lost: No data |")
    print("|---|---|---|---|---|---|---|---|---|")
    for rate in (0.25, 0.5, 1, 2, 3, 8):
        steady = [rng.poisson(rate, DAYS) for _ in range(UNITS)]
        # Judged on each day of the week in turn, Mondays after an empty weekend included.
        week = [(rng.poisson(rate * 7 / 5, DAYS) * WORKDAY)[: DAYS - i % 7] for i in range(UNITS)]
        uneven = [rng.negative_binomial(1, 1 / (1 + rate), DAYS) for _ in range(UNITS)]
        four, seven = [], []
        for c in steady:
            risen = np.concatenate([c[:-10], rng.poisson(2 * rate, 10)])
            four.append(np.concatenate([risen[:-5], [0] * 4, risen[-1:]]))
            seven.append(np.concatenate([risen[:-7], [0] * 7]))
        friday = max(i for i in range(DAYS) if (START + pd.Timedelta(days=i)).weekday() == 4)
        working = [
            np.concatenate([(rng.poisson(rate * 7 / 5, DAYS) * WORKDAY)[: friday - 3], [0] * 4])
            for _ in range(UNITS)
        ]
        cells = [share(g, none) for g in (steady, week, uneven)]
        cells += [share(g, s) for g in (four, seven) for s in (within, none)]
        cells.append(share(working, none))
        print("|", rate, "|", " | ".join(cells), "|", flush=True)


if __name__ == "__main__":
    main()
