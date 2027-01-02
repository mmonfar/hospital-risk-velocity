"""The root app.py uses the code next to it, also when an older installed copy is loaded."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]

CODE = """
import sys
sys.path[:0] = [{old!r}]
import clinical_risk_dashboard.presentation as old
assert not hasattr(old, "status_view")
from streamlit.testing.v1 import AppTest
at = AppTest.from_file({app!r}, default_timeout=120).run()
assert not at.exception, [e.value for e in at.exception]
import clinical_risk_dashboard.presentation as new
assert new.__file__.startswith({src!r}), new.__file__
new.marker = 1
at.run()
import clinical_risk_dashboard.presentation as kept
assert kept is new  # nothing changed: nothing is loaded again
sys._risk_code_stamp = {{}}
at = AppTest.from_file({app!r}, default_timeout=120).run()
assert not at.exception, [e.value for e in at.exception]
import clinical_risk_dashboard.presentation as fresh
assert not hasattr(fresh, "marker") # a changed file: loaded again
"""


def test_an_older_installed_copy_is_not_mixed_in(tmp_path: Path) -> None:
    old = tmp_path / "clinical_risk_dashboard"
    old.mkdir()
    (old / "__init__.py").write_text("", encoding="utf-8")
    (old / "presentation.py").write_text("", encoding="utf-8")
    code = CODE.format(old=str(tmp_path), app=str(ROOT / "app.py"), src=str(ROOT / "src"))
    done = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=180)  # noqa: S603 fixed command
    assert done.returncode == 0, done.stderr[-2000:]
