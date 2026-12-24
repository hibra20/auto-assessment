"""Two ways, one result: small random networks calculated, read, compared and counted along different paths.

Every network has its own loadings and voltages, recording limits, planned outages, contingencies that do not converge
and values exactly on a limit. A seed always builds the same network.
"""

from __future__ import annotations

import random
import sys

import pytest

from outage_assessment import settings
from outage_assessment import state as oa_state
from outage_assessment.app import kept_runs as app_kept_runs
from outage_assessment.core import operation as core_operation
from outage_assessment.n1 import calculate as n1_calculate, evaluate as n1_evaluate, sweep as n1_sweep, worker as n1_worker
from outage_assessment.pf import objects as pf_objects
from test_n1_core import START, Analysis, Folder, H, Keeping, Logger, Obj, Sub

SEEDS = range(20)
CAUSED = ("NEW", "WORSENED", "PRE_EXISTING", "IMPROVED")
GRID = (START, START + 99 * H, H)


class Network(Analysis):
    """An analysis whose values follow from the seed, the contingency, the element, the time and the planned outages."""

    def __init__(self, seed, outages, planned, lines, bus):
        super().__init__(outages, planned, lines)
        self.seed, self.bus, self.forceStd, self.iopt_init, self.dc_base = seed, bus, 0, 1, 60.0

    def value(self, outage, element, moment, active):
        draw = random.Random("{}|{}|{}|{}".format(self.seed, outage, element.loc_name, int(moment)))
        voltage = element is self.bus
        base = 0.93 + 0.14 * draw.random() if voltage else 70.0 + 45.0 * draw.random()
        step = draw.choice([0, 0, 0.5, 1.0, 3.0, 12.0]) * draw.choice([1, 1, -1]) * (0.002 if voltage else 1.0)
        if draw.random() < 0.2:
            base = 1.1 if voltage else 100.0
        return round(base + (step if active else 0.0), 4)

    def fails(self, outage, moment, active):
        chance = random.Random("{}|{}|{}|{}".format(self.seed, outage, int(moment), active)).random()
        return chance < 0.05 or (chance < 0.15 and (self.forceStd, self.iopt_init) != (1, 0))

    def Execute(self):
        times = self.study_times()
        self.runs.append((self.isPlannedOutages, tuple(times)))
        self.p_rescnt = Folder([self._state(moment) for moment in times])
        return 0

    def _state(self, moment):
        planned = [fs for fs in self._planned
                   if self.isPlannedOutages and fs.outserv == 0 and fs.starttime <= moment < fs.endtime]
        off = {pf_objects.object_key(item) for fs in planned for item in fs.components}
        rows = [outage for outage in self._outages
                if outage.outserv == 0 and pf_objects.object_key(outage.element) not in off]
        if self.iopt_Linear == 3:
            rows = [outage for outage in rows
                    if any(pf_objects.object_key(line) not in off
                           and self.value(outage.loc_name, line, moment, bool(planned)) >= self.maxLoadAbs
                           for line in self._lines)]
        rows, cells = [None] + (rows or [None]), {}
        columns = [(line, "c:loading") for line in self._lines] + [(self.bus, "m:u"), (None, "b:inoconv")]
        for row, outage in enumerate(rows):
            bad = outage is not None and self.fails(outage.loc_name, moment, bool(planned))
            for column, (item, variable) in enumerate(columns):
                if variable == "b:inoconv":
                    cells[(row, column)] = (0, int(bad))
                elif outage is None or bad:
                    cells[(row, column)] = (3, 0.0)
                elif pf_objects.object_key(item) in off:
                    cells[(row, column)] = (1, 0.0)
                else:
                    value = self.value(outage.loc_name, item, moment, bool(planned))
                    inside = self.vlmin < value < self.vlmax if item is self.bus else value < self.loadmax
                    cells[(row, column)] = (3, 0.0) if inside else (0, value)
        return Sub(moment, rows, columns, cells)


def network(seed):
    draw = random.Random(seed)
    lines = [Obj("L{}".format(number), "ElmLne") for number in range(draw.randint(2, 5))]
    outages = [Obj("C{}".format(number), "ComOutage", outserv=0, element=line) for number, line in enumerate(lines)]
    for outage in outages:
        outage.GetObject = (lambda index, element=outage.element: element if index == 0 else None)
    planned, records, windows = [], [], {}
    for number in range(draw.randint(1, 2)):
        begin = START + draw.randint(0, 30) * H
        window = (begin, begin + draw.randint(1, 40) * H)
        fs = Obj("FS{}".format(number), "IntPlannedout", outserv=1, starttime=window[0], endtime=window[1],
                 components=[draw.choice(lines)])
        key = "fs{}".format(number)
        planned.append(fs)
        windows[key] = window
        records.append({"key": key, "name": fs.loc_name, "_object": fs, "window": window,
                        "component_keys": [pf_objects.object_key(fs.components[0])]})
    plan = {"id": "C1", "name": "Case 1", "members": records, "windows": windows, "fingerprint": "f"}
    return Network(seed, outages, planned, lines, Obj("Bus", "ElmTerm", uknom=380.0)), records, plan, outages


def result(seed, keep=False, **chosen):
    """(result, study case, plan) of a network that is calculated and evaluated with the settings `chosen`."""
    analysis, records, plan, outages = network(seed)
    oa_state.reset_run_context()
    core_operation.OFFLINE.clear()
    settings.activate_settings(dict({"n1_method": "full"}, **chosen))
    study = Keeping([analysis])
    entry = n1_calculate.calculate_n1_case(analysis, plan, {"background": []}, records, GRID, [], True, {},
                                           (study, "OA_261023-120000_C1", "") if keep else None)
    elements_of = {pf_objects.object_key(outage): {pf_objects.object_key(outage.element)} for outage in outages}
    return n1_evaluate.evaluate_n1_case(entry, plan, elements_of), study, plan


def caused(found):
    return sorted((event["time"], event["contingency"], event["element"], event["criterion"], event["status"],
                   event["reference_value"], event["scenario_value"]) for event in found["statistics"]["events_top"])


@pytest.mark.parametrize("seed", SEEDS)
def test_the_elements_and_the_statistics_count_the_same_loading_violations(seed):
    found = result(seed, assess_voltage=False)[0]
    counts, events = found["comparison"]["counts"], found["statistics"]["events"]
    for status in CAUSED + ("RESOLVED", "OK", "FAILED"):
        assert counts.get(status, 0) == events[status], status


@pytest.mark.parametrize("seed", SEEDS)
def test_n1_only_where_critical_finds_what_the_whole_n1_finds(seed):
    whole, only = result(seed)[0], result(seed, n1_only_critical=True)[0]
    assert caused(whole) == caused(only)
    assert whole["statistics"]["events"]["FAILED"] == only["statistics"]["events"]["FAILED"] == 0


@pytest.mark.parametrize("only", [False, True])
@pytest.mark.parametrize("seed", SEEDS)
def test_an_exact_screening_finds_every_loading_violation_of_full_ac(seed, only):
    full = result(seed, assess_voltage=False)[0]
    fast = result(seed, assess_voltage=False, n1_method="P", n1_only_critical=only)[0]
    assert caused(full) == caused(fast) and fast["statistics"]["events"]["FAILED"] == 0


@pytest.mark.parametrize("size", [1, 7])
@pytest.mark.parametrize("seed", SEEDS)
def test_blocks_of_study_times_give_what_one_block_gives(monkeypatch, seed, size):
    whole = result(seed, n1_only_critical=True)[0]
    monkeypatch.setattr(n1_sweep, "N1_SCREEN_CHUNK", size)
    pieces = result(seed, n1_only_critical=True)[0]
    assert caused(whole) == caused(pieces) and pieces["statistics"]["events"]["FAILED"] == 0


@pytest.mark.parametrize("chosen", [{}, {"n1_only_critical": True}, {"n1_method": "P"},
                                    {"n1_method": "P", "n1_only_critical": True}])
@pytest.mark.parametrize("seed", SEEDS)
def test_kept_results_give_what_the_run_gave(seed, chosen):
    first, study, plan = result(seed, keep=True, **chosen)
    settings.activate_settings({"run_reference": False})
    request = {"background": [], "assessments": ["n-1", "(n-1)'"]}
    entry = app_kept_runs.kept_runs(study, "261023-120000", request, [plan], Logger(), GRID, False)[1]["C1"]
    again = n1_evaluate.evaluate_n1_case(entry, plan, entry["elements_of"])
    assert again["statistics"] == first["statistics"] and again["comparison"] == first["comparison"]


@pytest.mark.parametrize("chosen", [{}, {"n1_only_critical": True}, {"n1_method": "P"}])
@pytest.mark.parametrize("seed", range(3))
def test_a_second_process_gives_what_the_calculation_here_gives(monkeypatch, seed, chosen):
    here = result(seed, **chosen)[0]
    monkeypatch.setattr(n1_worker, "n1_worker_program", lambda: sys.executable)
    there = result(seed, **chosen)[0]
    assert here["statistics"] == there["statistics"] and here["comparison"] == there["comparison"]


def test_the_networks_cover_every_status():
    seen = {}
    for seed in SEEDS:
        for status, count in result(seed)[0]["statistics"]["events"].items():
            seen[status] = seen.get(status, 0) + count
    assert all(seen[status] for status in CAUSED + ("RESOLVED", "OK", "NOT_EVALUATED", "NOT_APPLICABLE")), seen
