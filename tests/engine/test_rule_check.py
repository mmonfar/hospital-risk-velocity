"""The evidence script docs/evidence/rule_check.py. Synthetic data only."""

import csv
import importlib.util
from pathlib import Path

EVIDENCE = Path(__file__).resolve().parents[2] / "docs" / "evidence"
spec = importlib.util.spec_from_file_location("rule_check", EVIDENCE / "rule_check.py")
rule_check = importlib.util.module_from_spec(spec)
spec.loader.exec_module(rule_check)


def test_fast_flags_equal_engine_and_table_is_current():
    assert rule_check.prove(20) == 20 * rule_check.PERIOD * 4
    with (EVIDENCE / "rule_check.csv").open(encoding="utf-8") as fh:
        stored = list(csv.DictReader(fh))
    fresh = rule_check.measure()
    assert [{k: str(v) for k, v in row.items()} for row in fresh] == stored
    assert min(int(row["units"]) for row in stored) >= 500
