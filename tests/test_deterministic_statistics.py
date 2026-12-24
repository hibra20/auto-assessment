"""The same n-1 results give the same report in every process: Python orders its sets differently each time, so
nothing that names an element or a contingency may depend on that order (ties included)."""

from __future__ import annotations

import os
import subprocess
import sys

from _paths import delivered

PROGRAM = r'''
import importlib.util, sys
spec = importlib.util.spec_from_file_location("oa", sys.argv[1])
gl = importlib.util.module_from_spec(spec)
spec.loader.exec_module(gl)
contingencies = ["C%02d" % number for number in range(12)]
elements = ["L%02d" % number for number in range(12)]
moment = 1388534400.0

def sweep(value, present):
    keys = [(c, e, "loading") for c in present for e in elements]
    return {"times": {moment: {key: value for key in keys}}, "present": {moment: set(present)},
            "absent": {moment: set()}, "elements": {e: e for e in elements},
            "categories": {e: "line" for e in elements}, "contingencies": {c: c for c in contingencies},
            "nominal_kv": {}, "grids": {}, "recording_limits": {}}

# Every cell worsens by exactly the same amount; the last three contingencies are missing in (n-1)'.
reference = gl.LoadedSweep(sweep(110.0, contingencies))
scenario = gl.LoadedSweep(sweep(120.0, contingencies[:9]))
found = gl.compare_scenario("RUN", "C1", reference, scenario, [moment])

def canonical(value):
    """Sets as sorted lists: their content counts, not the order they happen to print in."""
    if isinstance(value, dict):
        return [(canonical(key), canonical(item)) for key, item in value.items()]
    if isinstance(value, (set, frozenset)):
        return sorted(map(repr, value))
    return [canonical(item) for item in value] if isinstance(value, (list, tuple)) else value

print(repr(canonical(found)))
'''


def statistics(seed):
    done = subprocess.run([sys.executable, "-c", PROGRAM, str(delivered("main_qt.py"))], capture_output=True, text=True,
                          env=dict(os.environ, PYTHONHASHSEED=str(seed)), check=True)
    return done.stdout


def test_ties_and_missing_contingencies_are_named_the_same_in_every_process():
    first = statistics(1)
    assert "C00" in first
    for seed in (2, 3, 4):
        assert statistics(seed) == first
