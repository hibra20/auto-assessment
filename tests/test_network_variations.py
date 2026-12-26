"""Network variations: an expansion stage that takes effect in the period changes the network the run works with.

Synthetic data only; no PowerFactory.
"""

from __future__ import annotations

import time
import types
from contextlib import contextmanager

import pytest

from outage_assessment import settings
from outage_assessment.core import network_states, study_times
from outage_assessment.n1 import contingencies as n1_contingencies
from outage_assessment.n1 import screening as n1_screening
from outage_assessment.pf import restore as pf_restore
from test_n1_core import H, START, Obj
from test_tabular_report import TIMES, _report, _run

BEFORE = {"name": "Built long ago", "variation": "V", "time": 0.0, "active": True}
MIDDLE = {"name": "New line", "variation": "V", "time": START + H, "active": True}
INACTIVE = {"name": "Not chosen", "variation": "W", "time": START + H, "active": False}


@pytest.fixture(autouse=True)
def _defaults():
    settings.reset_settings()
    yield
    settings.reset_settings()


class Clock:
    """SetTime of the study case: cDate YYYYMMDD, cTime HHMMSS."""

    def __init__(self, moment):
        local = time.localtime(moment)
        self.cDate = int(time.strftime("%Y%m%d", local))
        self.cTime = int(time.strftime("%H%M%S", local))

    def moment(self):
        return time.mktime(time.strptime("{:08d}{:06d}".format(self.cDate, self.cTime), "%Y%m%d%H%M%S"))


class TimedApp:
    """'L1' exists only once the study time has reached START + H."""

    def __init__(self, now):
        self.clock = Clock(now)
        self.old, self.new = Obj("L0", "ElmLne"), Obj("L1", "ElmLne")

    def GetFromStudyCase(self, _name):
        return self.clock

    def GetCalcRelevantObjects(self, kind):
        if kind != "*.ElmLne":
            return []
        return [self.old] + ([self.new] if self.clock.moment() >= START + H else [])


def test_a_stage_of_an_inactive_variation_changes_nothing():
    stages = [BEFORE, INACTIVE]
    assert network_states.stages_in_force(stages, START + 2 * H) == ("V/Built long ago",)
    assert network_states.moments_to_read(stages, START, START, START + 2 * H) == ()


def test_one_moment_per_network_state_of_the_period():
    assert network_states.moments_to_read([BEFORE, MIDDLE], START, START, START + 4 * H) == (START, START + H)


def test_a_stage_before_the_period_still_counts_when_the_study_time_lies_before_it():
    assert network_states.moments_to_read([MIDDLE], START, START + 2 * H, START + 4 * H) == (START + 2 * H,)


def test_the_study_time_is_set_for_the_block_and_put_back():
    app = TimedApp(START)
    with pf_restore.study_time_at(app, START + 3 * H):
        assert app.clock.moment() == START + 3 * H
    assert app.clock.moment() == START


def test_the_contingencies_cover_the_equipment_of_every_network_state():
    app = TimedApp(START)
    assert [item.loc_name for item in n1_contingencies.contingency_targets(app, ())] == ["L0"]
    found = n1_contingencies.contingency_targets(app, (), moments=(START, START + H))
    assert [item.loc_name for item in found] == ["L0", "L1"] and app.clock.moment() == START


def test_the_flow_estimate_reads_the_network_of_each_state_at_its_study_time(monkeypatch):
    app = TimedApp(START)
    seen = []

    def network(_app, branches, _off):
        seen.append(([branch.loc_name for branch in branches], app.clock.moment()))
        return list(branches), None, None, None, None

    def flows(_case, _qds, _branches, times, *_rest):
        app.clock.cTime = 235959       # PowerFactory leaves the study time on the last step of its simulation
        return START, [None] * 2, [None] * 2, [None] * 2, [True, True]

    monkeypatch.setattr(n1_screening, "contingency_equipment", lambda _command: [])
    monkeypatch.setattr(n1_screening, "network_model", network)
    monkeypatch.setattr(n1_screening, "lodf_matrix", lambda *_a: (None, set()))
    monkeypatch.setattr(n1_screening, "highest_lodf", lambda *_a: None)
    monkeypatch.setattr(n1_screening, "worked_estimate", lambda *_a: [])
    monkeypatch.setattr(n1_screening, "_n0_flows", flows)

    n1_screening.screen_n1_e(app, None, object(), None, [START, START + H], H, [set()], [], {}, [],
                             stages=[MIDDLE])

    assert seen == [(["L0"], START), (["L0", "L1"], START + H)]
    assert app.clock.moment() == START


def test_the_same_outages_before_and_after_a_stage_are_two_topologies():
    entry = {"method": "full", "hours": [("n-1", START, 4, "all"), ("n-1", START + H, 5, "all")]}
    case = {"id": "C1", "name": "Case C1", "n1": entry, "plan": {"members": [], "windows": {}}}
    before, after = study_times.report_study_times([case], [], [BEFORE, MIDDLE])
    assert [(row["topology"], row["stages"]) for row in (before, after)] == [("A", []), ("B", ["V/New line"])]
    [only] = study_times.report_study_times([case], [], [BEFORE])
    assert (only["topology"], only["stages"], len(only["times"])) == ("A", [], 2)


def _quality(stages):
    payload = _report(*_run([("line", "L1", [50.0] * 4)], {}), network_stages=stages)
    return [row for row in payload["ScriptedModelQuality"] if row["check_id"] == "network_variations"]


def test_the_report_names_the_stages_that_take_effect_in_the_period():
    [row] = _quality([{"name": "New line", "variation": "V", "time": TIMES[2], "active": True}])
    assert row["status"] == "WARNING" and "V/New line" in row["message"] and "not verified" in row["message"]
    [row] = _quality([BEFORE])
    assert row["status"] == "INFO" and "none takes effect during the period" in row["message"]
    assert _quality([]) == []
