"""Known gaps of the assessment, kept visible until they are fixed.

Each test states the behaviour the assessment should have and is marked xfail(strict=True) while it does not:
when a fix makes one pass, pytest reports it and the mark has to be removed on purpose. The gaps and their effect
are listed in docs/ARCHITECTURE.md (section "Known limits of the assessment").
"""

from __future__ import annotations

import pytest

import test_cases as tc
from _paths import report_tree

gl = tc.gl


@pytest.mark.xfail(strict=True, reason="_magnitude() takes a missing value as 0: a component without values in its "
                                       "window counts as switched off")
def test_a_component_without_values_in_its_window_is_no_proof_that_the_outage_took_effect():
    plan = tc._effect_plan([tc.LINE_KEY])
    case = tc._effect_result("OUT01", {"L-220 Nordring": [76, None, None, 82, 88, 84]})
    [(_name, status, _reason)] = gl.outage_effects(case, tc._effect_result("REF"), plan)
    assert status != gl.OUTAGE_APPLIED


@pytest.mark.xfail(strict=True, reason="row_steps() gives a step the time up to the next stored step, also across "
                                       "missing time steps")
def test_a_missing_time_step_is_not_counted_for_the_step_before_it():
    steps = gl.row_steps([0.0, 1.0, 4.0, 5.0])
    assert steps[1] == pytest.approx(1.0), "hours 2 and 3 are missing, the value of hour 1 stands for one hour"


def test_the_current_step_rule_is_what_durations_and_intensities_use_today():
    # The present behaviour, so that a change to it is noticed: the step reaches to the next stored time step.
    assert gl.row_steps([0.0, 1.0, 4.0, 5.0]) == [1.0, 3.0, 1.0, 1.0]
    assert gl._magnitude(None) == 0.0 and gl._magnitude(gl.MISSING) == 0.0


def test_the_state_matrix_prints_once_that_its_verdicts_are_preliminary():
    assert "Preliminary" in gl.VERDICT_CAVEAT and "no operational release" in gl.VERDICT_CAVEAT
    matrix = report_tree("MASTER_GRIDLENS").find("./Pages/PageMatrix")
    texts = [element.text or "" for element in matrix.iter("Text")]
    assert sum(gl.VERDICT_CAVEAT in text for text in texts) == 1
    payload, *_ = tc._payload()
    assert payload["ScriptedStateMatrix"], "the fixture has planning cases"
    assert all(gl.VERDICT_CAVEAT not in row["verdict_text"] for row in payload["ScriptedStateMatrix"])
