
import pandas as pd
import pytest

from risk_kinematics import HARM_ORDINAL, HARM_WEIGHTS, add_harm_scores


def test_weights_are_squared_ordinals() -> None:
    assert HARM_WEIGHTS["A"] == 1
    assert HARM_WEIGHTS["E"] == 25
    assert HARM_WEIGHTS["I"] == 81
    assert all(HARM_WEIGHTS[k] == v**2 for k, v in HARM_ORDINAL.items())


def test_unknown_level_stops_and_input_is_not_mutated() -> None:
    df = pd.DataFrame({"Harm_Level": ["A", "Z"]})
    with pytest.raises(ValueError, match="1 report"):
        add_harm_scores(df)
    assert add_harm_scores(df.head(1))["weighted_score"].iloc[0] == 1
    assert list(df.columns) == ["Harm_Level"]
