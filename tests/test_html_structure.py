"""The HTML report leads through an assessment: what each tab holds, in which order, and what stays selected."""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import pytest

from outage_assessment.html_report import make_report

pytestmark = pytest.mark.skipif(shutil.which("node") is None, reason="node runs the script of the page")
DOM = Path(__file__).with_name("report_dom.js")
TABS = ["Assessment Overview", "Planning Cases", "Reference Network", "(n-0)' Analysis", "(n-1)' Analysis",
        "Distributions", "Time of day", "Detailed Analysis", "Calculation Quality"]


def _overview(order, name, level, summary, completeness, **more):
    row = dict.fromkeys(("max_line_text", "max_line_element", "max_transformer_text", "max_transformer_element",
                         "min_voltage_text", "min_voltage_element", "max_voltage_text", "max_voltage_element",
                         "critical_text", "new_text", "worsened_text", "gap_text", "impact_text",
                         "violation_hours_text", "coverage_text"), "-")
    absolute = "NO VIOLATION FOUND" if summary.startswith("NO ") else "LIMIT VIOLATED"
    row.update(case_order=order, case_name=name, level=level, summary_text=summary, absolute_text=absolute,
               completeness_text=completeness, violation=0 if summary.startswith("NO ") else 1)
    row.update(more)
    return row


def _event(case, order, contingency, excess, time, status="NEW", element="110 A-B", path="/grid/A-B"):
    return {"case_order": order, "case_name": case, "level": "(n-1)'", "time_label": time,
            "contingency_name": contingency, "element_name": element, "element_path": path, "criterion": "Loading",
            "status": status, "scenario_text": "{:.1f} %".format(100 + excess), "reference_text": "80.0 %",
            "limit_text": "max 100 %", "change_text": "+{:.1f} pp".format(excess + 20),
            "violation_text": "{:.1f} pp".format(excess), "excess": excess}


def _element(event):
    return {"case_order": event["case_order"], "case_name": event["case_name"], "element_name": event["element_name"],
            "element_path": event["element_path"], "element_type": "Line", "criterion": "loading",
            "status": event["status"], "contingency_name": event["contingency_name"], "time_label": event["time_label"],
            "case_text": event["scenario_text"], "reference_text": event["reference_text"],
            "limit_text": event["limit_text"], "change_text": event["change_text"], "excess": event["excess"],
            "critical_times": 1, "worst_new_text": "x", "worst_worsened_text": "-"}


def _state(order, name, number, start, end):
    return {"case_order": order, "row_order": number, "case_name": name, "state_text": "State {}".format(number),
            "start_text": start, "end_text": end, "duration_text": "12.0 h", "outage_count_text": str(number),
            "outage_text": "FS {}".format(number), "max_line_text": "95.0 % 110 A-B", "caused_text": "none",
            "nminus_caused_text": "1 new", "n0_quality_text": "complete", "nminus_quality_text": "complete"}


def _tables(n1=True, violations=True, cases=2):
    names = ["Critical works", "Screened works"][:cases]
    meta = {"study_name": "Study", "model_name": "Grid", "simulation_start": "2027-02-01 00:00",
            "simulation_end": "2027-02-07 23:00", "simulation_time_step": "1 h", "generation_date": "now",
            "reference_text": "R0: no planned outage", "has_contingency": "1" if n1 else "0",
            "contingency_text": "AC contingency analysis"}
    tables = {"ScriptedReportMeta": [meta],
              "ScriptedCaseSummary": [{"case_order": 0, "case_id": "REF", "case_name": "Reference"}] +
              [{"case_order": i, "case_id": "C{}".format(i), "case_name": name} for i, name in enumerate(names, 1)],
              "ScriptedCases": [{"case_order": i, "case_name": name, "case_description": "Works of " + name}
                                for i, name in enumerate(names, 1)],
              "ScriptedCaseOverview": [_overview(0, "Reference", "n-0", "NO VIOLATION FOUND", "COMPLETE",
                                                 max_line_text="76.4 %")],
              "ScriptedOutageWindows": [], "ScriptedOutageStates": [], "ScriptedCoverage": [],
              "ScriptedContingencyEvents": [], "ScriptedNminusElement": [], "ScriptedContingencyRegister": [],
              "ScriptedLineLoadingBars": [{"case_order": 1, "case_name": "Critical works", "element_name": "110 A-B",
                                           "max_value": 126.4, "value_over": 26.4, "value_warning": 0}],
              "ScriptedEpisodes": [], "ScriptedNminusSummary": [], "ScriptedTimeCriticality": []}
    if violations:
        tables["ScriptedEpisodes"].append(
            {"case_order": 1, "case_name": "Critical works", "row_kind": "episode", "element_name": "110 A-B",
             "criterion": "loading", "status": "NEW", "start_text": "2027-02-02 08:00", "end_text": "2027-02-02 12:00",
             "peak_text": "126.4 %", "reference_text": "80.0 %"})
        if n1:
            tables["ScriptedTimeCriticality"] += [
                {"time_label": "2027-02-01 12:00", "timestamp": "2027-02-01 12:00", "value_a": 2, "value_ref": 1},
                {"time_label": "2027-02-03 12:00", "timestamp": "2027-02-03 12:00", "value_a": 1, "value_ref": 1}]
            tables["ScriptedNminusSummary"].append(
                {"case_order": 1, "case_name": "Critical works", "level_text": "(n-1)'", "new_count": 2,
                 "worsened_count": 0, "preexisting_count": 0, "improved_count": 0, "resolved_count": 0})
    if n1:
        tables["ScriptedCaseOverview"].append(_overview(
            0, "Reference", "n-1", "LIMIT VIOLATIONS" if violations else "NO VIOLATION FOUND", "FULL AC \u2013 COMPLETE",
            max_line_text="112.3 %", critical_text="2 lines"))
    for order, name in enumerate(names, 1):
        screened = name.startswith("Screened")
        tables["ScriptedCaseOverview"].append(_overview(
            order, name, "n-0", "NEW OR WORSENED FINDINGS" if violations and not screened else "NO VIOLATION FOUND",
            "COMPLETE", new_text="4" if violations and not screened else "0", worsened_text="0",
            max_line_text="126.4 %"))
        tables["ScriptedOutageWindows"] += [
            {"case_order": order, "case_name": name, "outage_name": "FS {}".format(i), "equipment_name": "Line {}".format(i),
             "start_text": "2027-02-0{} 08:00".format(i), "end_text": "2027-02-04 08:00", "duration_text": "48.0 h"}
            for i in (1, 2)]
        tables["ScriptedOutageStates"] += [_state(order, name, 1, "2027-02-01 08:00", "2027-02-02 08:00"),
                                           _state(order, name, 2, "2027-02-02 08:00", "2027-02-04 08:00")]
        if not n1:
            continue
        tables["ScriptedCaseOverview"].append(_overview(
            order, name, "(n-1)'",
            "NO VIOLATION FOUND \u2013 ASSESSMENT INCOMPLETE (SCREENED)" if screened else
            "NEW OR WORSENED FINDINGS" if violations else "NO VIOLATION FOUND",
            "SCREENED \u2013 SELECTED AC INCOMPLETE" if screened else "FULL AC \u2013 COMPLETE",
            new_text="0" if screened or not violations else "3", worsened_text="0",
            gap_text="5 values failed" if screened else "-"))
        tables["ScriptedCoverage"].append(
            {"case_order": order, "case_name": name, "level": "(n-1)'", "times_requested": 60,
             "times_calculated": 5 if screened else 60, "screened_out_cells": 100 if screened else 0,
             "evaluated_share_text": "8.5 %" if screened else "100 %"})
        if violations and not screened:
            events = [_event(name, order, "Fail X", 40.0, "2027-02-01 12:00"),
                      _event(name, order, "Fail Y", 20.0, "2027-02-03 12:00", element="110 C-D", path="/grid/C-D")]
            tables["ScriptedContingencyEvents"] += events
            tables["ScriptedNminusElement"] += [_element(event) for event in events]
            tables["ScriptedContingencyRegister"] += [
                {"case_order": order, "case_name": name, "level": "(n-1)'", "contingency_name": event["contingency_name"],
                 "status_text": "critical", "new_events": 1, "worsened_events": 0, "violation_events": 1,
                 "study_times": 60, "examined_times": 60, "affected_elements": 1, "critical_times": 1}
                for event in events]
    return tables


def _report(folder, **options):
    source, report = folder / "run.json", folder / "run.html"
    source.write_text(json.dumps({"tables": _tables(**options)}), encoding="utf-8")
    make_report.write_report(source, report)
    return report


def _run(report, expression):
    done = subprocess.run([shutil.which("node"), str(DOM), str(report), expression], capture_output=True, text=True,
                          encoding="utf-8", timeout=120)
    assert done.returncode == 0, done.stderr[-2000:]
    return json.loads(done.stdout)


def _sections(report, tab, before=""):
    return _run(report, "{}go({}), sections()".format(before, json.dumps(tab)))


def _in_order(found, wanted):
    places = [next((i for i, title in enumerate(found) if title.startswith(name)), None) for name in wanted]
    assert None not in places and places == sorted(places), "{} in {}".format(wanted, found)


@pytest.fixture(scope="module")
def report(tmp_path_factory):
    return _report(tmp_path_factory.mktemp("report"))


def test_the_tabs_follow_the_questions_of_an_engineer(report):
    assert _run(report, "Object.keys(TABS)") == TABS


def test_every_tab_of_every_kind_of_run_can_be_built(tmp_path):
    for number, options in enumerate(({}, {"n1": False}, {"violations": False}, {"cases": 1}, {"cases": 0})):
        folder = tmp_path / str(number)
        folder.mkdir()
        built = _run(_report(folder, **options), "Object.keys(TABS).map((t) => (go(t), sections().length))")
        assert all(built), (options, built)


def test_the_overview_reads_restrictions_and_the_comparison_before_the_pictures(report):
    found = _sections(report, TABS[0])
    _in_order(found, ["Network State", "Restrictions", "Result across", "Planning cases compared",
                      "Worst bottleneck per planning case", "Key figures", "Outages, violations and findings over time"])
    assert len(found) == 7, found
    text = _run(report, "go('Assessment Overview'), text()")
    assert "1 of 2 planning cases" in text and "already" in text and "only 5 of 60 study times" in text
    assert "AC contingency analysis" not in text, "the start names the methods; the long description is evidence"
    assert "not calculated to the same depth" in text, "the cases differ in how much was calculated in AC"


def test_without_n1_nothing_is_said_about_violations_after_a_contingency(tmp_path):
    text = _run(_report(tmp_path, n1=False), "go('Assessment Overview'), text()")
    assert "n-1 was not calculated" in text and "with new n-1" not in text


def test_a_planning_case_is_read_in_one_place(report):
    _in_order(_sections(report, "Planning Cases"), [
        "Planning case", "Bottleneck per outage state", "Planned outages", "Outage states", "Result quality", "(n-0)' and (n-1)' side by side",
        "Critical findings", "Critical contingencies", "Smallest reserves", "Violation durations",
        "Further investigation"])


def test_the_reference_stands_on_its_own(report):
    _in_order(_sections(report, "Reference Network"), [
        "Definition", "Absolute assessment", "Violations without the planned outages", "Critical contingencies",
        "Reserves", "Coverage"])


def test_the_analyses_show_the_result_and_the_worst_findings_then_pictures_then_tables(report):
    _in_order(_sections(report, "(n-0)' Analysis"), [
        "(n-0)' result", "Critical findings", "When a limit is violated", "Highest line loading",
        "Elements beyond their limit", "Voltages beyond", "Reserves", "Violation durations", "Most loaded"])
    _in_order(_sections(report, "(n-1)' Analysis"), [
        "(n-1)' result", "Critical findings", "Critical elements over time", "Findings per case", "Contingency matrix",
        "Contingencies by their worst", "Elements by their worst", "How large", "From the contingency",
        "Elements beyond their limit", "Reserves", "Violation periods", "Every single finding"])


def test_no_chart_waits_behind_a_closed_section(report):
    assert "'Chart:" not in make_report.TEMPLATE.read_text(encoding="utf-8")
    assert _run(report, "go(N1_TAB), $$('svg').length") >= 4


def test_distributions_and_time_of_day_are_tabs_of_their_own(report):
    chips = _run(report, "go('Detailed Analysis'), Object.keys(DETAIL_VIEWS)")
    assert chips == ["Equipment", "Timeline of all cases", "All tables"]
    assert _sections(report, "Distributions") and _sections(report, "Time of day")


def test_a_picture_with_nothing_to_draw_is_left_out(tmp_path):
    found = _sections(_report(tmp_path, violations=False), "(n-1)' Analysis")
    assert not [t for t in found if t.startswith(("Contingencies by their worst", "Findings per case", "How large"))], found


def test_calculation_quality_holds_the_evidence(report):
    _in_order(_sections(report, "Calculation Quality"), [
        "Restrictions", "What was calculated", "Coverage", "Not assessable", "Checks", "Assessment basis",
        "Settings of the run", "Result objects", "Run details"])


def test_the_chosen_case_state_and_contingency_stay_across_tabs_and_back_returns(report):
    seen = _run(report, """(go('Planning Cases', {case: 1}), go('Planning Cases', {state: 2}),
        go(N1_TAB, {contingency: 'Fail Y'}),
        [chosen, context.state, context.contingency, document.getElementById('context').textContent,
         (back(), tab), context.contingency, context.state])""")
    assert seen[:3] == ["1", 2, "Fail Y"]
    assert all(word in seen[3] for word in ("Critical works", "State 2", "Fail Y"))
    assert seen[4:] == ["Planning Cases", None, 2]


def test_a_selected_state_lists_only_its_own_findings(report):
    text = _run(report, "go('Planning Cases', {case: 1, state: 2}), document.getElementById('state').textContent")
    assert "Fail Y" in text and "Fail X" not in text


def test_a_shortened_finding_list_can_be_shown_in_full(tmp_path):
    tables = _tables()
    events = [_event("Critical works", 1, "Fail {}".format(i), 1.0 + i, "2027-02-03 12:00",
                     element="110 E-{}".format(i), path="/grid/E-{}".format(i)) for i in range(25)]
    tables["ScriptedNminusElement"] = [_element(event) for event in events]
    source, report = tmp_path / "run.json", tmp_path / "run.html"
    source.write_text(json.dumps({"tables": tables}), encoding="utf-8")
    make_report.write_report(source, report)
    shown = _run(report, """(go('Planning Cases', {case: 1}), [findingRows('Critical works').length,
        /10 of 25/.test(document.getElementById('findings').textContent),
        (button('Show all 25').click(), /10 of 25/.test(document.getElementById('findings').textContent))])""")
    assert shown == [25, True, False]


def test_a_screened_case_is_never_shown_as_good(report):
    classes = _run(report, """(go('Assessment Overview'), $$('tr').filter((r) => r.textContent.startsWith('Screened'))
        .flatMap((r) => r.querySelectorAll('.pill').filter((p) => /INCOMPLETE|SCREENED/.test(p.textContent))
        .map((p) => p.getAttribute('class'))))""")
    assert classes and not [name for name in classes if "good" in name]


def test_findings_of_a_state_are_counted_from_the_complete_list(tmp_path, monkeypatch):
    monkeypatch.setitem(make_report.PAGE_ROWS, "ScriptedContingencyEvents", 1)
    page = _report(tmp_path).read_text(encoding="utf-8")
    data = json.loads(page.split('id="data">')[1].split("</script>")[0])
    found = data["aggregates"]["state_findings"]
    assert found["1|1"]["total"] == 1 and found["1|2"]["total"] == 1
    # one finding is in the shortened list of the page, the other is carried once beside it
    listed, further = data["tables"]["ScriptedContingencyEvents"], data["aggregates"]["state_events"]
    assert len(listed["rows"]) == 1 and len(further["rows"]) == 1
    [place] = found["1|2"]["rows"]
    assert place == 1 and dict(zip(further["fields"], further["rows"][0]))["contingency_name"] == "Fail Y"
    assert found["1|1"]["rows"] == [0]
    assert isinstance(dict(zip(further["fields"], further["rows"][0]))["element_path"], int), "no path of the network"
    assert data["aggregates"]["critical_times"]["Critical works"] == {"2027-02-01 12:00": 1, "2027-02-03 12:00": 1}


def test_a_column_is_wide_enough_for_an_element_name_and_a_time_stamp(report):
    # 8 px per character and 12 px padding on each side, as the cells are styled
    widths = _run(report, """table([{Element: '110 N2-N5', At: '2027-02-04 12:00'}], ['Element', 'At'])
        .querySelector('.row').style.gridTemplateColumns.match(/\\d+(\\.\\d+)?(?=px)/g).map(Number)""")
    assert widths[0] >= 24 + 8 * len("110 N2-N5") and widths[1] >= 24 + 8 * len("2027-02-04 12:00")


def test_one_case_reads_its_durations_as_a_list_and_skips_an_empty_description(tmp_path):
    tables = _tables()
    tables["ScriptedCases"][0]["case_description"] = "-"
    tables["ScriptedDurations"] = [{"case_order": 1, "case_name": "Critical works", "violation_hours_text": "12.0 h"}]
    source, report = tmp_path / "run.json", tmp_path / "run.html"
    source.write_text(json.dumps({"tables": tables}), encoding="utf-8")
    make_report.write_report(source, report)
    headings, paragraphs = _run(report, """(go('Planning Cases', {case: 1}),
        [$$('th').map((t) => t.textContent), $$('p').map((p) => p.textContent)])""")
    assert "Time beyond a limit" in headings and "-" not in paragraphs


def _written(folder, tables, **more):
    source, report = folder / "run.json", folder / "run.html"
    source.write_text(json.dumps(dict(more, tables=tables)), encoding="utf-8")
    make_report.write_report(source, report)
    return report


CONTEXT = "document.getElementById('context').textContent"


def test_the_context_names_a_state_by_its_text_and_not_by_its_internal_number(tmp_path):
    tables = _tables()
    for number, row in enumerate(tables["ScriptedOutageStates"], 11):
        row["row_order"] = number
    text = _run(_written(tmp_path, tables), "(go('Planning Cases', {case: 1, state: 12}), " + CONTEXT + ")")
    assert "State 2" in text and "12" not in text


def test_the_context_tells_a_filter_from_the_way_the_reader_came(report):
    groups = _run(report, """(go('Planning Cases', {case: 1, state: 2, contingency: 'Fail Y', time: '2027-02-03 12:00'}),
        ['Planning Cases', N0_TAB, N1_TAB, 'Reference Network'].map((name) => (go(name),
            Object.fromEntries(['filter', 'part', 'origin'].map((g) => [g,
                document.getElementById('context').querySelector('.' + g)?.textContent ?? ''])))))""")
    planning, n0, n1, reference = groups
    assert "Critical works" in planning["filter"] and "State 2 (only: Outage states)" in planning["part"]
    assert "Fail Y" in planning["part"] and "2027-02-03 12:00" in planning["origin"], "a time never filters"
    assert "State 2" in n0["origin"] and "Fail Y" in n0["origin"] and "Critical works" in n0["filter"]
    assert "Fail Y (only: matrix, violation periods, single findings)" in n1["part"] and "State 2" in n1["origin"]
    assert not reference["filter"] and "Critical works" in reference["origin"]


def test_sections_not_restricted_to_the_chosen_state_say_so(report):
    count = "$$('p').filter((p) => p.textContent.startsWith('Whole planning case, not only State 2')).length"
    assert _run(report, "(go('Planning Cases', {case: 1, state: 2}), " + count + ")") >= 6
    assert _run(report, "(go('Planning Cases', {case: 1}), " + count + ")") == 0


def test_the_single_findings_follow_the_chosen_contingency_exactly(report):
    kept = _run(report, """(go(N1_TAB, {case: 1, contingency: 'Fail Y'}),
        rows('ScriptedContingencyEvents').filter(picks).map((r) => r.contingency_name))""")
    assert kept == ["Fail Y"]


def test_a_state_says_how_many_contingencies_and_findings_it_shows(tmp_path):
    tables = _tables()
    tables["ScriptedContingencyEvents"] = [
        _event("Critical works", 1, "Fail {:02d}".format(i), 100.0 - i, "2027-02-03 {:02d}:00".format(hour),
               element="110 E-F", path="/grid/E-F") for i in range(34) for hour in range(10, 20)]
    page = _written(tmp_path, tables)
    reach = "document.getElementById('state-reach').textContent"
    everything = _run(page, "(go('Planning Cases', {case: 1, state: 2}), " + reach + ")")
    assert "Showing the 30 most critical of 34 contingencies." in everything and "of 340 findings in this state" in everything
    one = _run(page, "(go('Planning Cases', {case: 1, state: 2, contingency: 'Fail 20'}), " + reach + ")")
    assert "Showing 3 of 10 findings for Fail 20" in one
    unlisted = _run(page, "(go('Planning Cases', {case: 1, state: 2, contingency: 'Fail 33'}), [" + reach + ", " + CONTEXT + "])")
    assert "Fail 33 is not among them" in unlisted[0] and "Fail 33 (only" not in unlisted[1]


def _profiles():
    labels = ["2027-02-03 {:02d}:00".format(hour) for hour in range(10, 16)]
    run = {"axis": 0, "windows": [], "flags": {"nonconverged": [], "unknown": [], "unvalued": []}, "outer": {}, "spread": {}}
    element = [500, 900, 700, 0.0, labels[0], labels[1], [50, 6], None, 10.0]
    return {"axes": [{"labels": labels, "hours": list(range(6)), "steps": [1] * 6}],
            "scale": {"line": 10, "transformer": 10, "voltage": 1000}, "classes_per_pu": 200,
            "elements": [{"key": "/grid/C-D", "name": "110 C-D", "category": "line", "limit": [90, 100], "grid": "G",
                          "location": "G", "kv": 110}],
            "runs": [dict(run, id="REF", order=0, name="Reference", reference=True, elements={"0": element},
                          courses={"0": [500] * 6}),
                     dict(run, id="C1", order=1, name="Critical works", reference=False, elements={"0": element},
                          courses={"0": [900] * 6})]}


def test_an_element_opened_from_a_finding_marks_its_time_and_says_what_the_curve_is(tmp_path):
    page = _written(tmp_path, _tables(), profiles=_profiles())
    text, marked, title = _run(page, """(go('Planning Cases', {case: 1, state: 2}),
        detail(findingRows('Critical works').find((r) => r.Element === '110 C-D')),
        document.getElementById('detail').querySelectorAll('button').find((b) => b.textContent.startsWith('Show the course')).click(),
        [document.getElementById('origin').textContent,
         $$('text').filter((t) => t.textContent === '2027-02-03 12:00').length, $$('h3').map((h) => h.textContent).join('|')])""")
    assert "Fail Y at 2027-02-03 12:00" in text and "do not contain this contingency" in text and "dashed line" in text
    assert marked >= 1
    assert "(n-0)' time series of the QDS" in title and "Results after a contingency" in title
    again = _run(page, """(go('Planning Cases', {time: '2027-02-03 12:00'}), openElement(0),
        [context.time, document.getElementById('origin')])""")
    assert again == [None, None], "without an event no earlier time stays marked"


def test_the_order_by_change_uses_the_largest_deterioration_at_one_time(tmp_path):
    tables = _tables()
    base = _element(_event("Critical works", 1, "Fail X", 107.4, "2027-02-04 12:00"))
    tables["ScriptedNminusElement"] = [
        dict(base, element_name="peak", change_text="+121.2 pp", increase=130.0, increase_time="2027-02-04 13:00",
             increase_contingency="Fail X", increase_case_text="190.0 %", increase_reference_text="60.0 %",
             increase_change_text="+130.0 pp"),
        dict(base, element_name="change", excess=102.0, change_text="+90.0 pp", increase=137.7,
             increase_time="2027-02-04 18:00", increase_contingency="Fail Y", increase_case_text="202.0 %",
             increase_reference_text="64.3 %", increase_change_text="+137.7 pp")]
    page = _written(tmp_path, tables)
    first = _run(page, """(({Element, At, Change, ...r}) => [Element, At, Change, r['Value in the case'], r['After the contingency']])(
        findingRows('Critical works', 'n-1', true).sort(FINDING_ORDER[BY_CHANGE])[0])""")
    assert first == ["change", "2027-02-04 18:00", "+137.7 pp", "202.0 %", "Fail Y"]
    assert _run(page, "findingRows('Critical works', 'n-1')[0].Element") == "peak"


def test_thermal_and_voltage_reserves_are_two_lists(tmp_path):
    tables = _tables()
    row = {"case_order": 1, "case_name": "Critical works", "level": "n-0", "thermal_reserve_text": "-",
           "lower_reserve_text": "-", "upper_reserve_text": "-", "time_text": "2027-02-03 12:00", "contingency_name": "-"}
    tables["ScriptedReserves"] = [dict(row, element_name="line", thermal_reserve_text="4.0 pp"),
                                  dict(row, element_name="node", lower_reserve_text="+0.020 p.u.", upper_reserve_text="+0.180 p.u.")]
    lists = _run(_written(tmp_path, tables), "[false, true].map((v) => tightest('Critical works', null, v).map((r) => r.Element))")
    assert lists == [["line"], ["node"]]


def test_the_study_times_stand_right_above_the_matrix_and_share_its_choice(tmp_path):
    def block(level, topology, times):
        return {"case": "Critical works", "level": level, "topology": topology, "off": ["FS 1"], "stages": [], "times": times,
                "stamps": times, "counts": [2] * len(times), "states": ["all"] * len(times), "method": "full AC"}
    blocks = [block("(n-1)'", "A", ["2027-02-01 12:00"]), block("(n-1)'", "B", ["2027-02-03 12:00"])]
    page = _written(tmp_path, _tables(), study_times=blocks)
    whole, chosen, screening, reset = _run(page, """(() => {
        go(N1_TAB, {case: 1});
        const hours = () => document.getElementById('matrix-hours'), seen = [hours().textContent];
        matrixShow(1);
        seen.push(hours().textContent, document.getElementById('screening'));
        const areas = hours().querySelectorAll('rect').filter((r) => r.listeners.click);
        areas[areas.length - 1].click();
        return [...seen, matrixPick.topology];
      })()""")
    assert "all study times" in whole and "only topology B" in chosen
    assert screening is None, "the study times are explained in the flowchart, not a second time below the matrix"
    assert reset is None, "a second click shows all study times again"


def test_a_partly_converged_simulation_is_not_called_converged(tmp_path):
    tables = _tables()
    tables["ScriptedCases"][0]["simulation_status"] = "PARTLY CONVERGED"
    found = _run(_written(tmp_path, tables), """(go('Planning Cases', {case: 1}), $$('.pill')
        .filter((p) => p.textContent === 'PARTLY CONVERGED').map((p) => p.getAttribute('class')))""")
    assert found == ["pill pre"]


def _key_figures():
    moves = {"outage": [3, 1], "outage_after": [5, 2], "contingency": [2, 0], "contingency_case": [6, 0]}
    case = {"states": {"n0": 0, "n0_case": 3, "n1": 2, "n1_case": 9}, "moves": moves,
            "n0": {"overloaded": 2, "longest": {"hours": 12.0, "element": "110 A-B", "share": 0.1}},
            "n1": {"overloaded": 4, "longest": {"times": 7, "element": "110 C-D", "of": 60}}}
    other = {"states": dict.fromkeys(case["states"]), "moves": dict.fromkeys(moves), "n0": {"overloaded": 0},
             "n1": {"overloaded": 0}}
    return {"cases": {"Critical works": case, "Screened works": other}, "overloaded": {"n0": 2, "n1": 4},
            "shared": {"n0": 1, "n1": 0}}


def test_the_key_figures_follow_the_chosen_case_and_level(tmp_path):
    page = _written(tmp_path, _tables(), key_figures=_key_figures())
    every, after, one = _run(page, """(() => {
        const seen = () => (render(true), keyFigures().textContent);
        const all = seen();
        keyPick.level = 'n1';
        const second = seen();
        keyPick.scope = '2';
        return [all, second, seen()];
      })()""")
    assert "1 / 2" in every and "1 of them in 2 or more cases" in every and "110 A-B" in every
    assert "LODF" not in every and "Most critical case" not in every, "neither says which case is critical"
    assert "7 study times" in after and "110 C-D" in after and "110 A-B" not in after
    assert "0 / 1" in one and "110 C-D" not in one


def test_the_state_matrix_counts_the_steps_and_leaves_an_unknown_state_open(tmp_path):
    page = _written(tmp_path, _tables(), key_figures=_key_figures())
    known, unknown = _run(page, "[1, 2].map((n) => stateMatrix(cases.find((c) => c.case_order === n)).textContent)")
    for text in ("\u25b2 3", "\u25bc 1", "\u25b2 6", "within limits", "elements beyond a limit"):
        assert text in known
    assert "not calculated" in unknown and "not known" in unknown and "within limits" not in unknown
    assert any(title.startswith("Network state matrix") for title in _sections(page, "Assessment Overview"))


def test_how_n1_was_calculated_follows_the_results(tmp_path):
    tables = _tables()
    for row in tables["ScriptedCoverage"]:
        row.update(pairs_theoretical=600, pairs_applicable_case=590, pairs_screened_out=100, pairs_not_applicable=10,
                   reference_pairs_not_needed=0, pairs_failed=0, pairs_missing=0, contingencies_defined=10)
    blocks = [{"case": name, "level": level, "topology": "A", "off": [], "stages": [], "times": ["2027-02-01 12:00"],
               "stamps": ["2027-02-01 12:00"], "counts": [count], "states": ["all"], "method": method}
              for name, method in (("Critical works", "full AC"), ("Screened works", "DC screening"))
              for level, count in (("n-1", 10), ("(n-1)'", 9))]
    page = _written(tmp_path, tables, study_times=blocks)
    _in_order(_sections(page, "(n-1)' Analysis"), ["(n-1)' result", "Critical findings", "Contingency matrix",
                                                   "How n-1 and (n-1)' were calculated"])
    full, screened = _run(page, "go(N1_TAB), $$('.lane').slice(1).map((lane) => lane.textContent)")
    assert "Full AC, no pre-selection" in full and "1 study times, 9 load flows" in full and "10 not applicable" in full
    assert "DC screening by PowerFactory" in screened and "500 left out" not in full


def test_a_run_with_n1_alone_does_not_claim_planned_outages(tmp_path):
    tables = _tables()
    for row in tables["ScriptedCoverage"]:
        row["level"] = "n-1"
    assert _run(_written(tmp_path, tables), "[N0_TAB, N1_TAB]") == ["(n-0)' Analysis", "n-1 Analysis"]


def test_the_flow_estimate_is_drawn_as_a_lane_for_the_reference_and_every_case(tmp_path):
    tables = _tables()
    for row in tables["ScriptedCoverage"]:
        row.update(pairs_theoretical=600, pairs_not_applicable=10, pairs_screened_out=500, reference_pairs_not_needed=0,
                   pairs_failed=0, pairs_missing=0, contingencies_defined=10, pairs_applicable_case=590)

    def block(case, level, topology, off, why):
        row = {"position": 0, "why": why, "rank": 1, "value": 123.4, "element": "110 A-B", "outage": "Fail X",
               "carried": None, "calculated": ["Fail X"], "failed": []}
        return {"case": case, "level": level, "topology": topology, "off": off, "stages": [], "method": "Flow estimate",
                "times": ["2027-02-01 12:00"], "stamps": ["2027-02-01 12:00"], "counts": [7], "states": ["part"],
                "estimate": {"rows": [row], "estimable": 9, "always": ["Gen"], "unusable": 0,
                             "lodf": {"value": -0.5, "outage": "110 X", "element": "110 Y"}}}
    blocks = [block(name, level, letter, off, "worst") for name in ("Critical works", "Screened works")
              for level, letter, off in (("n-1", "A", []), ("(n-1)'", "B", ["FS 1"]))]
    page = _written(tmp_path, tables, study_times=blocks)
    titles, text = _run(page, """(go(N1_TAB), [$$('.lane').map((lane) => lane.querySelectorAll('h3')[0].textContent),
        $$('.lanes')[0].textContent])""")
    assert titles == ["Reference \u00b7 n-1", "Critical works \u00b7 (n-1)'", "Screened works \u00b7 (n-1)'"]
    assert "largest factor -0.50: 110 X \u2192 110 Y" in text and "9 outages estimated, 1 without" in text
    assert "Extreme study time: 2027-02-01 12:00" in text and "2027-02-01 12:00: 7 contingencies" in text
    assert "new" in text and "110 C-D" in text, "the elements the case adds are named"


def _series():
    def element(name, status, before, after, new):
        sides = [{"value": value, "time": "2027-02-01 12:00", "outage": "Fail X", "times_over": int(value > 100)}
                 for value in (before, after)]
        return {"element": name, "grid": "North", "kind": "line", "limit": 100.0, "times": 4, "sides": sides,
                "new_times": new, "status": status}
    return [{"case": "Critical works", "levels": ["n-1", "(n-1)'"], "study_times": 5, "evaluated_times": 4,
             "unusable_times": 1, "topologies": [1, 2], "outages": 9, "times_over": [0, 3],
             "elements": [element("110 A-B", "NEW", 75.0, 150.04, 3), element("110 C-D", "OK", 40.0, 60.0, 0)],
             "not_estimated": [{"outage": "Fail G", "why": "no estimate for it", "levels": ["n-1", "(n-1)'"]}]}]


def test_the_dc_time_series_is_shown_as_estimated_and_not_as_a_finding(tmp_path):
    tables = _tables()
    for row in tables["ScriptedReportMeta"]:
        row["has_contingency"] = "0"
    page = _written(tmp_path, tables, dc_series=_series())
    titles, text, overview, explained = _run(page, """(() => {
        go(N1_TAB);
        const titles = $$('h2').map((h) => h.textContent), text = document.getElementById('main').textContent;
        const explained = SERIES_HOW().textContent;
        go('Assessment Overview');
        return [titles, text, document.getElementById('main').textContent, explained];
      })()""")
    assert titles == ["n-1 estimated (DC): planning cases", "n-1 estimated (DC) \u00b7 Critical works"]
    assert "110 A-B" in text and "150" in text and "Fail G" in text and "4 / 5" in text
    assert "no release or ban" in text and "1 study times have no n-0 result" in text
    assert "n-1 estimated (DC): planning cases" in overview and "n-1 only estimated (DC)" in overview
    assert "n-1 was not calculated: nothing is known" not in overview
    assert "No contingency was calculated in AC" in explained


def test_a_lane_shows_which_outages_and_stages_make_its_topologies(tmp_path):
    def block(topology, off, stages, times):
        return {"case": "Critical works", "level": "(n-1)'", "topology": topology, "off": off, "stages": stages,
                "method": "full AC", "times": times, "stamps": times, "counts": [3] * len(times),
                "states": ["all"] * len(times)}
    blocks = [block("A", ["FS 1"], [], ["2027-02-01 09:00", "2027-02-01 18:00"]),
              block("B", ["FS 1", "FS 2"], [], ["2027-02-01 10:00"]),
              block("C", ["FS 1"], ["New line"], ["2027-02-02 09:00"])]
    page = _written(tmp_path, _tables(), study_times=blocks)
    text, letters = _run(page, """(go(N1_TAB), [$$('.lanes .origin')[0].textContent,
        [...$$('.lanes .origin')[0].querySelectorAll('svg')].pop().textContent])""")
    assert "Switched off: FS 1" in text and "Switched off: FS 2" in text and "Expansion stage in force: New line" in text
    assert "3 topologies" in text and "2027-02-01 09:00 to 2027-02-02 09:00" in text
    assert letters == "ABAC", "the band follows the study times, a topology that comes back is drawn again"


def test_the_state_matrix_never_says_within_limits_for_an_incomplete_state(tmp_path):
    tables = _tables()
    for row in tables["ScriptedCaseOverview"]:
        if row.get("case_order") == 1:
            row["completeness_text"] = "FULL AC – INCOMPLETE"
    figures = _key_figures()
    figures["cases"]["Critical works"]["states"] = dict.fromkeys(("n0", "n0_case", "n1_case"), 0) | {"n1": 2}
    page = _written(tmp_path, tables, key_figures=figures)
    text = _run(page, "stateMatrix(cases.find((c) => c.case_order === 1)).textContent")
    assert "none found · incomplete" in text and "at least: incomplete" not in text.split("n-1")[0]
    assert "Against the reference at the same time" in text


def test_a_cell_the_recording_limits_do_not_prove_is_not_shown_as_ok(tmp_path):
    tables = _tables()
    tables["ScriptedQualityRegister"] = [
        {"case_order": 1, "case_name": "Critical works", "level": "(n-1)'", "status": "NOT-EVALUATED",
         "cause": "values inside the recording limits do not prove the loading limit",
         "contingency_name": "every contingency", "cells": 4}]
    page = _written(tmp_path, tables)
    titles = _run(page, "go(N1_TAB, {case: 1}), $$('td').map((td) => td.title || td.getAttribute('title') || '')")
    assert any("NOT PROVEN" in title for title in titles), titles
    assert not [title for title in titles if "OK: no finding" in title]


# ---- the grid filter ----
def _grid_report(folder):
    """Elements of the grids Xy and Xys; the two "TR1" share a name."""
    tables = _tables()
    paths = {name: "\\\\P\\\\Network Data\\\\{}.ElmNet\\\\{}.ElmLne".format(grid, name.split("@")[0]) for name, grid in (
        ("L1", "Xy"), ("L2", "Xys"), ("TR1@Xy", "Xy"), ("TR1@Xys", "Xys"))}
    events = [_event("Critical works", 1, contingency, 10 + number, "2027-02-02 0{}:00".format(number),
                     element=name.split("@")[0], path=paths[name])
              for number, (name, contingency) in enumerate((("L1", "K2"), ("L2", "K1"), ("TR1@Xy", "K1"), ("TR1@Xys", "K2")))]
    tables["ScriptedContingencyEvents"] = events
    tables["ScriptedNminusElement"] = [_element(event) for event in events]
    tables["ScriptedContingencyRegister"] = [
        {"case_order": 1, "case_name": "Critical works", "level": "(n-1)'", "contingency_name": name, "equipment_name": of,
         "equipment_keys": paths[of], "status_text": "CRITICAL", "affected_elements": 1, "critical_times": 1}
        for name, of in (("K1", "L1"), ("K2", "L2"))]
    source, target = folder / "in.json", folder / "report.html"
    source.write_text(json.dumps({"study": "S", "tables": tables}), encoding="utf-8")
    make_report.write_report(source, target)
    return target


FILTERED = """(() => {
  const choose = (list, cols, grid, search) => {
    const box = table(list, cols, { name: 'x' }), pick = box.querySelector('select.gridpick'), find = box.querySelector('input');
    if (grid) { pick.value = grid; pick.emit('change'); }
    if (search) { find.value = search; find.emit('input'); }
    return [box.querySelector('.body').querySelectorAll('.row').map((r) => r.childNodes[0].textContent), pick && pick.querySelectorAll('option').map((o) => o.textContent)];
  };
  return %s;
})()"""


@pytest.mark.parametrize("wanted, expected", [("Xy", ["L1", "TR1"]), ("Xys", ["L2", "TR1"])])
def test_a_table_of_elements_shows_exactly_the_chosen_grid(tmp_path, wanted, expected):
    report = _grid_report(tmp_path)
    found, options = _run(report, FILTERED % "choose(rows('ScriptedContingencyEvents'), ['element_name', 'status'], '{}')".format(wanted))
    assert sorted(found) == expected and options == ["Every grid", "Xy", "Xys"]


def test_a_contingency_belongs_to_the_grid_of_its_equipment_and_a_row_without_one_is_offered_apart(tmp_path):
    report = _grid_report(tmp_path)
    assert _run(report, FILTERED % "choose(rows('ScriptedContingencyRegister'), ['contingency_name'], 'Xys')")[0] == ["K2"]
    lists = "[{Element: 'L1'}, {Element: 'unknown'}, {Element: 'TR1'}]"
    assert _run(report, FILTERED % "choose({}, ['Element'], '(no grid known)')".format(lists))[0] == ["unknown"]
    assert _run(report, FILTERED % "choose({}, ['Element'], 'Xys')".format(lists))[0] == ["TR1"], "a name in both grids counts for both"
    assert _run(report, FILTERED % "choose([{a: 1}, {a: 2}], ['a'])")[1] is None, "nothing to choose without equipment"


def test_a_chosen_grid_is_looked_for_beyond_the_first_rows_of_a_shortened_list(tmp_path):
    expression = """(() => {
      const all = [{Element: 'L1'}, {Element: 'L1'}, {Element: 'L2'}], box = table(all.slice(0, 2), ['Element'], { name: 'x', all });
      const pick = box.querySelector('select.gridpick'), before = box.querySelector('.body').querySelectorAll('.row').length;
      pick.value = 'Xys'; pick.emit('change');
      return [before, box.querySelector('.body').querySelectorAll('.row').map((r) => r.childNodes[0].textContent)];
    })()"""
    assert _run(_grid_report(tmp_path), expression) == [2, ["L2"]]


def test_an_equals_sign_in_a_search_finds_the_name_itself(tmp_path):
    lists = "[{Location: 'Xy / S'}, {Location: 'Xys / S'}, {Location: 'Xy'}]"
    report = _grid_report(tmp_path)
    assert len(_run(report, FILTERED % "choose({}, ['Location'], '', 'xy')".format(lists))[0]) == 3
    assert _run(report, FILTERED % "choose({}, ['Location'], '', '=Xy')".format(lists))[0] == ["Xy / S", "Xy"]
