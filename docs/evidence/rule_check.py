"""Measure two status rules by simulation. Synthetic data only. Changes nothing in the tool.

Every unit is 180 made-up days: 90 days before and 90 days monitored, 7-day window, 2 sigma,
squared weights, the made-up level mix of lasting_rise.py. A change (rate x2 or x3, and it stays)
starts on monitored day 1. "Burst" triples the rate on days 11 to 20 of the history.

Today's rule: mean and sd from the 90-day period that ends on the judged day (as the tool does).
Fixed N: mean and sd from the first N days of the 180 (all before any change), never updated.
Trend: smoothed line rose on each of the last 6 days. Raw trend: the same on raw daily scores.
Trend "adds": trend true while the limit reads Within (z <= 1.4), so the status changes.
Limit "flagged": z > 1.4 (Marginal or Outside).

In rule_check.csv, day 0 = pooled over all 90 monitored days (2000 x 90 unit-days), otherwise the
monitored day, or the number of days, that the share refers to.

The scores are vectorised. prove() checks 20 units against the real engine functions, and the run
stops if one flag differs. Writes rule_check.csv next to this file.
Run from the repository root: python docs/evidence/rule_check.py
"""

import csv
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from numpy.lib.stride_tricks import sliding_window_view

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))
from risk_kinematics import HARM_LEVELS, HARM_WEIGHTS, add_harm_scores  # noqa: E402
from risk_kinematics.kinetics import (  # noqa: E402
    TREND_RUN_DAYS,
    Tolerance,
    calculate_risk_kinetics,
    classify,
    has_rising_trend,
)

UNITS, PERIOD, DAYS, WINDOW, SIGMA, SEED = 2000, 90, 180, 7, 2, 20261230
RATES, BASELINES = (0.1, 0.5, 2.0), (30, 60, 90)
MIX = np.array([30, 25, 18, 12, 7, 4, 2, 1, 1]) / 100
WEIGHTS = np.array([HARM_WEIGHTS[x] for x in HARM_LEVELS])
START = pd.Timestamp("2026-01-01")
OUT = Path(__file__).with_suffix(".csv")


def draw(rate: float, factor: float, burst: bool, units: int = UNITS) -> np.ndarray:
    """Reports per unit, day and harm level."""
    rng = np.random.default_rng([SEED, int(rate * 10), int(factor), int(burst)])
    lam = np.full(DAYS, rate)
    lam[PERIOD:] *= factor
    if burst:
        lam[10:20] *= 3
    return rng.multinomial(rng.poisson(lam, (units, DAYS)), MIX)


def rising(values: np.ndarray) -> np.ndarray:
    """True on day i (columns are the last days of ``values``) after 6 strict rises in a row."""
    return sliding_window_view(np.diff(values) > 0, TREND_RUN_DAYS, axis=1).all(axis=2)


def flags(counts: np.ndarray) -> dict[str, np.ndarray]:
    """Arrays of units x 90 monitored days: z of each rule, and the two trend flags."""
    scores = (counts @ WEIGHTS).astype(float)
    total = np.concatenate([np.zeros((len(scores), 1)), scores.cumsum(axis=1)], axis=1)
    sums = total[:, WINDOW:] - total[:, :-WINDOW]  # exact: whole numbers
    now = sums[:, -PERIOD:] / WINDOW
    own = sliding_window_view(scores, PERIOD, axis=1)[:, -PERIOD:]
    limits = {"today": (own.mean(axis=2), own.std(axis=2, ddof=1))}
    for n in BASELINES:
        base = scores[:, :n]
        limits[f"fixed{n}"] = (base.mean(axis=1)[:, None], base.std(axis=1, ddof=1)[:, None])
    out = {}
    with np.errstate(divide="ignore", invalid="ignore"):
        for name, (mean, std) in limits.items():
            out[name] = (now - mean) / (std / np.sqrt(WINDOW))
    out["trend"] = rising(sums)[:, -PERIOD:]
    out["raw_trend"] = rising(scores)[:, -PERIOD:]
    return out


def tolerance(z: float, trend: bool) -> Tolerance:
    if z > SIGMA:
        return Tolerance.OUTSIDE
    return Tolerance.MARGINAL if z > SIGMA * 0.7 or trend else Tolerance.WITHIN


def require(ok: bool, *where: object) -> None:
    if not ok:
        raise AssertionError(where)


def prove(units: int = 20) -> int:
    """Compare fast flags with the engine, every monitored day of ``units`` units.

    Returns the number of unit-day-rule comparisons. Raises AssertionError on any difference.
    """
    cases = [(r, f, b) for r in RATES for f, b in ((1, False), (3, True))]
    done = 0
    for u in range(units):
        rate, factor, burst = cases[u % len(cases)]
        counts = draw(rate, factor, burst, units)[u : u + 1]
        fast = flags(counts)
        per_day = counts[0]
        day, level = np.nonzero(per_day)
        n = per_day[day, level]
        log = add_harm_scores(
            pd.DataFrame(
                {
                    "Date": START + pd.to_timedelta(np.repeat(day, n), unit="D"),
                    "Harm_Level": np.repeat(np.array(HARM_LEVELS)[level], n),
                }
            )
        )
        daily_all = (per_day @ WEIGHTS).astype(float)
        for i in range(PERIOD):
            t = DAYS - PERIOD + i
            first, last = START + pd.Timedelta(days=t - PERIOD + 1), START + pd.Timedelta(days=t)
            part = log[(log["Date"] >= first) & (log["Date"] <= last)]
            k = calculate_risk_kinetics(part, WINDOW, SIGMA, first, last)
            limits = {"today": (k.mean, k.std)}
            for m in BASELINES:
                base = pd.Series(daily_all[:m])
                limits[f"fixed{m}"] = (float(base.mean()), float(base.std()))
            raw = not k.daily.empty and has_rising_trend(
                k.daily.assign(smooth=k.daily["weighted_score"])
            )
            require(raw == fast["raw_trend"][0, i], (u, i, "raw_trend"))
            for name, (mean, std) in limits.items():
                z = fast[name][0, i]
                trend = bool(fast["trend"][0, i])
                if k.daily.empty:  # no report in the whole period: NO DATA, never a flag
                    require(not trend and not z > SIGMA * 0.7, (u, i, name))
                else:
                    s = classify(k.daily, mean, std, SIGMA, WINDOW)
                    require(s.rising_trend == trend, (u, i, name, "trend"))
                    want = tolerance(z, trend)
                    if s.missing and want is Tolerance.WITHIN:  # lost-days rule, 2.3.0: no flag
                        want = Tolerance.NO_DATA
                    require(s.tolerance is want, (u, i, name, s.z_score, z))
                done += 1
    return done


def measure() -> list[dict]:
    rows: list[dict] = []

    def add(q, rate, factor, burst, rule, measure_, day, hits):
        rows.append(
            dict(
                question=q,
                rate=rate,
                factor=factor,
                burst=int(burst),
                rule=rule,
                measure=measure_,
                day=day,
                share=round(float(np.mean(hits)), 4),
                units=UNITS,
            )
        )

    for rate in RATES:
        for factor in (1, 2, 3):
            for burst in (False, True):
                f = flags(draw(rate, factor, burst))
                if not burst:
                    limit = f["today"] > SIGMA * 0.7
                    adds = f["trend"] & ~limit
                    # trend raised the status before the limit had flagged anything
                    early = adds & ~np.maximum.accumulate(limit, axis=1)
                    if factor == 1:
                        for rule in ("trend", "raw_trend"):
                            add(1, rate, factor, burst, rule, "true_on_a_day", 0, f[rule])
                            add(1, rate, factor, burst, rule, "once_in_90", 90, f[rule].any(axis=1))
                        add(1, rate, factor, burst, "trend", "adds_on_a_day", 0, adds)
                        add(
                            1, rate, factor, burst, "trend", "adds_once_in_90", 90, adds.any(axis=1)
                        )
                    for d in (7, 14, 30, 60):
                        if factor > 1:
                            for rule in ("trend", "raw_trend"):
                                add(
                                    1,
                                    rate,
                                    factor,
                                    burst,
                                    rule,
                                    "true_on_day",
                                    d,
                                    f[rule][:, d - 1],
                                )
                            add(1, rate, factor, burst, "trend", "adds_on_day", d, adds[:, d - 1])
                            add(
                                1,
                                rate,
                                factor,
                                burst,
                                "limit",
                                "flagged_on_day",
                                d,
                                limit[:, d - 1],
                            )
                            add(
                                1,
                                rate,
                                factor,
                                burst,
                                "limit",
                                "flagged_by_day",
                                d,
                                limit[:, :d].any(axis=1),
                            )
                        add(
                            1,
                            rate,
                            factor,
                            burst,
                            "trend",
                            "early_by_day",
                            d,
                            early[:, :d].any(axis=1),
                        )
                for rule in ("today", *(f"fixed{n}" for n in BASELINES)):
                    out = f[rule] > SIGMA
                    if factor == 1:
                        add(2, rate, factor, burst, rule, "outside_on_a_day", 0, out)
                        add(2, rate, factor, burst, rule, "outside_once_in_90", 90, out.any(axis=1))
                    else:
                        for d in (14, 30, 60):
                            add(2, rate, factor, burst, rule, "outside_on_day", d, out[:, d - 1])
                            add(
                                2,
                                rate,
                                factor,
                                burst,
                                rule,
                                "outside_by_day",
                                d,
                                out[:, :d].any(axis=1),
                            )
    return rows


def zero_sd() -> None:
    for rate in RATES:
        for burst in (False, True):
            scores = draw(rate, 1, burst) @ WEIGHTS
            share = [f"{n}d {np.mean(scores[:, :n].std(axis=1) == 0):.1%}" for n in BASELINES]
            print(f"baseline with sd 0, rate {rate}, burst {int(burst)}: {', '.join(share)}")


def show(rows: list[dict]) -> None:
    table = pd.DataFrame(rows)
    table["cell"] = table["measure"] + " " + table["day"].astype(str)
    for q in (1, 2):
        part = table[table["question"] == q]
        wide = part.pivot_table(
            index=["burst", "factor", "rate", "rule"], columns="cell", values="share", sort=False
        )
        for _, block in wide.groupby(level=["burst", "factor"], sort=False):
            shown = block.dropna(axis=1, how="all") * 100
            print(f"\nQuestion {q} (% of units or unit-days, {UNITS} units)")
            print(shown.round(1).to_csv(sep="|", na_rep="-"), end="")


if __name__ == "__main__":
    print(f"fast version equals engine: {prove()} comparisons on 20 units")
    result = measure()
    with OUT.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(result[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(result)
    zero_sd()
    show(result)
