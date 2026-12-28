"""PowerFactory fails at single study times of a contingency analysis and returns no error code (28 December 2026)."""

from __future__ import annotations

import pytest

import test_n1_core as core
from outage_assessment import settings
from outage_assessment import state as oa_state
from outage_assessment.app import run as app_run
from outage_assessment.config import N1_PRIME
from outage_assessment.pf import messages as pf_messages

FAILED = "The contingency analysis failed for the following study time:"
WARNING = "WARNING: "


class Window:
    class MessageType:
        Error = 1

    def __init__(self):
        self.lines = ["an error of an earlier run"]

    def Flush(self):
        return None

    def GetContent(self, kind):
        assert kind == self.MessageType.Error
        return list(self.lines)


class App:
    def __init__(self, window=None):
        self.window = window

    def GetOutputWindow(self):
        if self.window is None:
            raise AttributeError("GetOutputWindow")
        return self.window


class Failing(core.Analysis):
    """The runs of `methods` fail at the study times `lost` with a message only; `empty` leaves no row at all there."""

    def __init__(self, *arguments):
        super().__init__(*arguments)
        self.lost, self.methods_failing, self.empty, self.window = (), (0, 3), True, None

    def Execute(self):
        code = super().Execute()
        if code == 0 and self.iopt_Linear in self.methods_failing:
            hit = [sub for sub in self.p_rescnt.GetContents() if sub.cnttime in self.lost]
            for sub in hit:
                if self.empty:
                    sub._outages, sub._cells = [], {}
            if hit and self.window is not None:
                self.window.lines.append(FAILED)
        return code


@pytest.fixture(autouse=True)
def defaults():
    oa_state.reset_run_context()
    yield
    settings.reset_settings()


def _run(method, prepare, readable=True):
    plain, records, plan, outages, planned = core._scenario()
    analysis = Failing(outages, list(planned), plain._lines)
    analysis.window = Window() if readable else None
    prepare(analysis)
    request = {"background": [], "assessments": core.PRIME}
    with pf_messages.watched(App(analysis.window)):
        study, found, logger = core._calculated(analysis, records, [plan], request, {"n1_method": method})
    return analysis, found["C1"], study, plan, request


def test_a_clean_run_is_complete_and_an_old_error_in_the_window_is_not_counted():
    analysis, entry, *_ = _run("P", lambda analysis: None)
    assert analysis.methods == [3, 3] and entry["status"] == "EVALUATED"
    assert "uncalculated" not in entry and "incomplete" not in entry
    assert app_run.run_outcome([{"id": "REF"}, {"id": "C1", "n1": entry}]) == ("COMPLETE", "")


@pytest.mark.parametrize("readable", [True, False])
def test_a_screening_that_fails_at_one_study_time_is_calculated_in_full_ac(readable):
    def prepare(analysis):
        analysis.lost, analysis.methods_failing = (core.START + 2 * core.H,), (3,)
    analysis, entry, *_ = _run("P", prepare, readable)
    assert analysis.methods == [3, 0, 3, 0]
    assert "uncalculated" not in entry, "full AC answered"
    assert entry["comparison"]["counts"]["NEW"] == 8


def test_a_screening_that_fails_because_of_the_dc_base_case_is_repeated_with_a_raised_limit():
    class Silent(core.Analysis):
        def Execute(self):
            """Error code 0 although the DC base case reaches the absolute limit, as with the parallel time sweep."""
            code = super().Execute()
            if code == 1 and self.iopt_Linear == 3:
                self.p_rescnt = core.Folder([core.Sub(moment, [None, None], [], {}) for moment in self.study_times()])
                return 0
            return code
    plain, records, plan, outages, planned = core._scenario()
    analysis = Silent(outages, list(planned), plain._lines)
    analysis.dc_base = 101.9
    _study, found, _logger = core._calculated(
        analysis, records, [plan], {"background": [], "assessments": core.PRIME}, {"n1_method": "P"})
    assert analysis.methods == [3, 3, 3]
    assert found["C1"]["comparison"]["counts"]["NEW"] == 8


@pytest.mark.parametrize("readable", [True, False])
def test_a_study_time_without_a_result_is_named_and_the_run_is_not_complete(readable):
    def prepare(analysis):
        analysis.lost = (core.START + 2 * core.H,)
    _analysis, entry, study, plan, request = _run("full", prepare, readable)
    assert entry["status"] == "EVALUATED" and entry["uncalculated"]
    assert "calculated nothing for (n-1)' at 1 of 2 study times (2016-05-01" in entry["incomplete"]
    assert any(line.startswith(WARNING) and "calculated nothing" in line for line in entry["details"])
    assert (N1_PRIME, core.START + 2 * core.H, 0, "open") in entry["hours"]
    outcome, sentence = app_run.run_outcome([{"id": "C1", "n1": entry}])
    assert outcome == "INCOMPLETE" and "case(s) C1" in sentence
    again = core._evaluated_again(study, [plan], request)["C1"]
    assert again["uncalculated"] and again["incomplete"] == entry["incomplete"]


def test_an_error_message_alone_makes_the_case_incomplete_also_when_it_is_evaluated_again():
    def prepare(analysis):
        analysis.lost, analysis.empty = (core.START + 2 * core.H,), False
    _analysis, entry, study, plan, request = _run("full", prepare)
    assert entry["uncalculated"] and FAILED in entry["incomplete"]
    assert FAILED in core._evaluated_again(study, [plan], request)["C1"]["incomplete"]


@pytest.mark.parametrize("method", ["P", "full"])
def test_a_run_without_any_result_is_not_evaluated(method):
    def prepare(analysis):
        analysis.lost = tuple(core.START + hour * core.H for hour in range(24))
    _analysis, entry, *_ = _run(method, prepare)
    assert entry["status"] == "NOT EVALUATED" and "calculated no study time" in entry["reason"]
    assert app_run.run_outcome([{"id": "C1", "n1": entry}])[0] == "INCOMPLETE"


def test_new_errors_are_found_when_the_window_drops_its_oldest_lines():
    window = Window()
    with pf_messages.watched(App(window)):
        window.lines = ["a", "b", "b"]
        before = pf_messages.errors()
        window.lines = ["b", "b", "c"]
        assert pf_messages.errors_since(before) == ["c"]
        window.lines = ["x"]
        assert pf_messages.errors_since(before) == ["x"]
        window.lines = list(before)
        assert pf_messages.errors_since(before) == []
    assert pf_messages.errors() is None


def test_without_the_filter_for_errors_the_lines_that_name_themselves_errors_count():
    class Plain:
        content = "info - start\nerr  - " + FAILED + "\nwarn - errors before"

        def GetContent(self):
            return self.content
    with pf_messages.watched(App(Plain())):
        assert pf_messages.errors() == ["err - " + FAILED]
