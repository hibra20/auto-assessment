"""Known gaps of the assessment, kept visible until they are fixed.

A test that states the behaviour the assessment should have is marked xfail(strict=True) while it does not: when a
fix makes one pass, pytest reports it and the mark has to be removed on purpose. The gaps and their effect are listed
in docs/ARCHITECTURE.md (section "Known limits of the assessment"); the missing values and time steps closed in
publisher 8.8 are tested in test_data_quality.py.
"""

from __future__ import annotations

import pytest

import test_cases as tc
from _paths import report_tree

gl = tc.gl


def test_the_state_matrix_prints_once_that_its_verdicts_are_no_release():
    assert "no operational release" in gl.VERDICT_CAVEAT and gl.STATE_INCOMPLETE in gl.VERDICT_CAVEAT
    matrix = report_tree("MASTER_GRIDLENS").find("./Pages/PageMatrix")
    texts = [element.text or "" for element in matrix.iter("Text")]
    assert sum(gl.VERDICT_CAVEAT in text for text in texts) == 1
    payload, *_ = tc._payload()
    assert payload["ScriptedStateMatrix"], "the fixture has planning cases"
    assert all(gl.VERDICT_CAVEAT not in row["verdict_text"] for row in payload["ScriptedStateMatrix"])
