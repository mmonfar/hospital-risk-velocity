"""Entry point for hosts that expect ``app.py`` at the repository root.

A web host keeps loaded code in memory. After an update it can mix old and new files, so the
page's own modules are loaded again whenever a code file changed or another copy is in use.
"""

import sys
from pathlib import Path
from runpy import run_path

SRC = Path(__file__).resolve().parent / "src"
OWN = ("risk_kinematics", "clinical_risk_dashboard")
if sys.path[:1] != [str(SRC)]:
    sys.path.insert(0, str(SRC))
stamp = {str(f): f.stat().st_mtime_ns for f in sorted(SRC.rglob("*.py"))}
if getattr(sys, "_risk_code_stamp", None) != stamp:
    for name in [n for n in sys.modules if n.partition(".")[0] in OWN]:
        sys.modules.pop(name, None)
    sys._risk_code_stamp = stamp  # type: ignore[attr-defined]
run_path(str(SRC / "clinical_risk_dashboard" / "app.py"), run_name="__main__")
