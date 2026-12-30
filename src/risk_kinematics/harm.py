"""Harm-level encoding: NCC MERP categories A (no error) to I (death).

Weights are squared ordinals so
that severe events dominate a daily sum: A=1, B=4, ... I=81.
"""

from typing import cast

import pandas as pd

HARM_LEVELS: tuple[str, ...] = tuple("ABCDEFGHI")
HARM_ORDINAL: dict[str, int] = {level: i + 1 for i, level in enumerate(HARM_LEVELS)}
HARM_WEIGHTS: dict[str, int] = {level: (i + 1) ** 2 for i, level in enumerate(HARM_LEVELS)}


def add_harm_scores(df: pd.DataFrame, column: str = "Harm_Level") -> pd.DataFrame:
    """Return a copy with ``weighted_score`` and ``raw_level`` columns.

    Small letters and spaces round the letter are accepted. Any other value, or a blank,
    raises ValueError: scored as nothing, a death typed "Death" would leave the ward
    looking normal.
    """
    out = df.copy()
    levels = cast(pd.Series, out[column]).map(
        lambda level: level.strip().upper() if isinstance(level, str) else level
    )
    unknown = int((~levels.isin(HARM_LEVELS)).sum())
    if unknown:
        raise ValueError(f"{unknown} report(s) with a harm level that is blank or not A to I")
    out["weighted_score"] = levels.map(HARM_WEIGHTS)
    out["raw_level"] = levels.map(HARM_ORDINAL)
    return out
