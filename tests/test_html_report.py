"""The interactive HTML report: the tables arrive complete, and nothing here touches the Python that calculates."""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
import time

import pytest
from _paths import PACKAGE

from outage_assessment import config as oa_config
from outage_assessment.app import run as app_run
from outage_assessment.html_report import launch, make_report
from outage_assessment.runtime import folders

PROGRAM = PACKAGE / "html_report" / "make_report.py"
ROWS = [{"case_order": 1, "case_name": "</script><b>Söder & Co", "max": 101.5},
        {"case_order": 2, "case_name": "C2", "max": None, "note": "line one\u2028two"}]


def _data(report):
    text = report.read_text(encoding="utf-8")
    raw = re.search(r'id="data">(.*?)</script>', text, re.S).group(1)
    return json.loads(raw)["tables"]


def _tables(folder):
    source = folder / "run.json"
    source.write_text(json.dumps({"tables": {"ScriptedCaseSummary": ROWS, "ScriptedEpisodes": []}}), encoding="utf-8")
    return source


def test_every_row_and_every_missing_value_reaches_the_page(tmp_path):
    source, report = _tables(tmp_path), tmp_path / "run.html"
    make_report.write_report(source, report)
    table = _data(report)["ScriptedCaseSummary"]
    assert table["fields"] == ["case_order", "case_name", "max", "note"]
    assert table["rows"] == [[1, ROWS[0]["case_name"], 101.5, None], [2, "C2", None, "line one\u2028two"]]
    assert not list(tmp_path.glob("*.part"))


@pytest.mark.skipif(shutil.which("node") is None, reason="node checks the script of the page")
def test_the_script_of_the_page_parses(tmp_path):
    # a browser shows an empty page for a single syntax error, such as a name declared twice
    page = (PACKAGE / "html_report" / "template.html").read_text(encoding="utf-8")
    script = tmp_path / "page.js"
    script.write_text(page.split("<script>", 1)[1].rsplit("</script>", 1)[0], encoding="utf-8")
    checked = subprocess.run([shutil.which("node"), "--check", str(script)], capture_output=True, text=True)
    assert checked.returncode == 0, checked.stderr


def test_the_page_loads_nothing_from_outside(tmp_path):
    page = (PACKAGE / "html_report" / "template.html").read_text(encoding="utf-8")
    assert "default-src 'none'" in page
    assert not re.findall(r"""(?:src|href)=["']https?:|@import|fetch\(|XMLHttpRequest""", page)


def test_the_program_creates_its_environment_once_and_removes_the_saved_tables(tmp_path):
    environment = tmp_path / "report_env"
    for number in range(2):
        source, report = _tables(tmp_path), tmp_path / "run{}.html".format(number)
        done = subprocess.run([sys.executable, "-I", "-B", str(PROGRAM), str(source), str(report), str(environment)],
                              capture_output=True, text=True, timeout=120)
        assert done.returncode == 0, done.stderr
        assert _data(report)["ScriptedCaseSummary"]["rows"]
        assert not source.exists()
        log = source.with_suffix(".log").read_text(encoding="utf-8")
        assert str(environment) in log
        assert log.count("Creating the report environment") == 1, "only the first report creates it"
    assert not (tmp_path / "report_env.lock").exists()


def test_without_an_environment_the_report_is_written_all_the_same(tmp_path):
    source, report = _tables(tmp_path), tmp_path / "run.html"
    blocked = tmp_path / "a_file"
    blocked.write_text("", encoding="utf-8")
    subprocess.run([sys.executable, "-I", "-B", str(PROGRAM), str(source), str(report), str(blocked / "report_env")],
                   timeout=120, check=True)
    assert _data(report)["ScriptedCaseSummary"]["rows"]
    assert "could not be created" in report.with_suffix(".log").read_text(encoding="utf-8")


def test_a_failure_keeps_the_tables_and_says_why(tmp_path):
    source, report = tmp_path / "run.json", tmp_path / "run.html"
    source.write_text("not json", encoding="utf-8")
    assert make_report.main([str(source), str(report), str(tmp_path / "env"), "--inside"]) == 1
    assert source.exists() and not report.exists()
    assert "The tables stay in" in report.with_suffix(".log").read_text(encoding="utf-8")


@pytest.fixture
def home(tmp_path, monkeypatch):
    monkeypatch.setattr(launch, "work_folder", lambda: str(tmp_path / "reports"))
    monkeypatch.setattr(launch, "ENVIRONMENT", str(tmp_path / "report_env"))
    return tmp_path


def test_the_run_starts_the_program_and_does_not_wait(home):
    payload = {"ScriptedCaseSummary": [dict(ROWS[0], max=float("nan"))]}
    report = home / "reports" / "Grid_North_20261225.html"
    assert launch.start_html_report(payload, "Grid / North", "20261225") == str(report)
    deadline = time.monotonic() + 60
    # The program removes the tables last, after the report is complete.
    while time.monotonic() < deadline and not (report.exists() and not report.with_suffix(".json").exists()):
        time.sleep(0.05)
    assert _data(report)["ScriptedCaseSummary"]["rows"] == [[1, ROWS[0]["case_name"], None]]


def test_an_earlier_report_is_never_overwritten(home, monkeypatch):
    started = []
    monkeypatch.setattr(launch.subprocess, "Popen", lambda command, **options: started.append(command))
    first = launch.start_html_report({}, "Grid", "1")
    second = launch.start_html_report({}, "Grid", "1", open_when_finished=True)
    assert first != second
    assert "--open" not in started[0] and started[1][-1] == "--open"


def test_inside_powerfactory_the_installed_python_is_started(home, monkeypatch):
    started = []
    monkeypatch.setattr(launch.subprocess, "Popen", lambda command, **options: started.append(command))
    monkeypatch.setattr(sys, "executable", "/DIgSILENT/PowerFactory.exe")
    launch.start_html_report({}, "Grid", "1")
    assert "powerfactory" not in started[0][0].lower() and "python" in started[0][0].lower()


@pytest.mark.parametrize("value, is_number", [
    ("12", True), ("-3.5", True), ("+.5", True), ("-1.5e-7", True),
    ("+1+HYPERLINK(1)", False), ("-2+3+cmd|' /C calc'!A0", False), ("=1", False), ("@SUM(1)", False)])
def test_the_csv_export_treats_only_a_whole_number_as_harmless(value, is_number):
    template = make_report.TEMPLATE.read_text(encoding="utf-8")
    formula, number = re.search(r"if \(/(\^\[=.*?)/\.test\(v\) && !/(.*?)/i\.test\(v\)", template).groups()
    assert re.search(formula, value) or re.fullmatch(r"[\d.]+", value)
    assert bool(re.search(number, value, re.IGNORECASE)) is is_number


def test_the_report_uses_the_managed_environment_when_the_starter_has_set_it_up(home, monkeypatch):
    started = []
    program = make_report.environment_python(home / "runtime")
    monkeypatch.setattr(launch, "worker_program", lambda: str(program))
    monkeypatch.setattr(launch.subprocess, "Popen", lambda command, **options: started.append(command))
    launch.start_html_report({}, "Grid", "1")
    assert started[0][0] == str(program)
    assert started[0][-1] == "--inside"


def test_on_windows_the_program_runs_without_a_console_and_from_the_scripts_folder():
    flags = launch.process_options(True)["creationflags"]
    assert flags & 0x08000000 and flags & 0x00000200
    assert make_report.environment_python("env", windows=True).parts == ("env", "Scripts", "python.exe")
    assert launch.process_options(False) == {"start_new_session": True}


class Log:
    def __init__(self):
        self.lines = []

    def write(self, _stage, text, _step=None, level="INFO", **_options):
        self.lines.append((level, text))


def test_the_run_starts_the_report_only_when_asked_and_survives_a_failure(monkeypatch):
    log, calls = Log(), []
    monkeypatch.setattr(app_run, "start_html_report", lambda *values: calls.append(values) or "report.html")
    app_run.write_html_report({}, {"run_id": "1"}, "Grid", log)
    assert not calls and not log.lines
    app_run.write_html_report({}, {"run_id": "1", "html_report": True, "html_open": True}, "Grid", log)
    assert calls == [({}, "Grid", "1", True, launch.desktop_folder(), {"study": "", "profiles": {}, "study_times": [], "network_stages": []})]
    assert "report.html" in log.lines[-1][1]

    def fails(*_values):
        raise FileNotFoundError("python.exe")
    monkeypatch.setattr(app_run, "start_html_report", fails)
    app_run.write_html_report({}, {"run_id": "1", "html_report": True}, "Grid", log)
    assert log.lines[-1][0] == "WARNING" and "python.exe" in log.lines[-1][1]


def test_the_report_goes_to_the_chosen_folder_and_carries_the_study_name(home, monkeypatch):
    log, started = Log(), []
    monkeypatch.setattr(launch.subprocess, "Popen", lambda command, **options: started.append(command))
    monkeypatch.setattr(launch, "desktop_folder", lambda: str(home / "Desktop"))
    chosen = home / "Studies"
    chosen.mkdir()
    request = {"run_id": "261225-101500", "html_report": True, "study_name": "Winter 2027 / North", "html_folder": str(chosen)}
    app_run.write_html_report({}, request, "Grid", log)
    tables, report = started[-1][6:8]
    assert report == str(chosen / "Winter_2027_North_261225-101500.html")
    assert tables == str(home / "reports" / "Winter_2027_North_261225-101500.json"), "the folder of the user stays tidy"
    assert json.loads(open(tables, encoding="utf-8").read())["study"] == "Winter 2027 / North"

    request["html_folder"] = str(home / "gone")
    app_run.write_html_report({}, request, "Grid", log)
    assert started[-1][7].startswith(str(home / "Desktop"))
    assert any(level == "WARNING" and "does not exist" in text for level, text in log.lines)


def test_without_a_chosen_folder_the_report_goes_into_the_folder_of_the_study(tmp_path, monkeypatch):
    monkeypatch.setattr(folders, "REPORTS_FOLDER", str(tmp_path / "Outage-Assessments"))
    expected = tmp_path / "Outage-Assessments" / "Winter_2027_North"
    assert launch.target_folder("", "Winter 2027 / North") == (str(expected), "")
    assert expected.is_dir()

    folder, problem = launch.target_folder(str(tmp_path / "gone"), "Winter 2027 / North")
    assert folder == str(expected) and "does not exist" in problem

    (tmp_path / "file").write_text("", encoding="utf-8")
    monkeypatch.setattr(folders, "REPORTS_FOLDER", str(tmp_path / "file"))
    monkeypatch.setattr(launch, "desktop_folder", lambda: "desktop")
    folder, problem = launch.target_folder("", "Grid")
    assert folder == "desktop" and problem


def test_without_a_desktop_the_user_folder_takes_the_report(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("USERPROFILE", str(tmp_path))
    monkeypatch.setattr(folders, "_windows_desktop", lambda: "")
    assert folders.desktop_folder() == str(tmp_path)
    (tmp_path / "Desktop").mkdir()
    assert folders.desktop_folder() == str(tmp_path / "Desktop")
    assert folders.folder_problem("Desktop") and not folders.folder_problem(str(tmp_path))


# ---------------------------------------------------------------------------
# A large network: the page assesses it, it does not carry every row
# ---------------------------------------------------------------------------
def test_the_page_keeps_the_worst_rows_of_a_long_list(monkeypatch):
    monkeypatch.setitem(make_report.PAGE_ROWS, 'ScriptedContingencyEpisodes', 2)
    episodes = [{'case_order': case, 'violation': colour, 'peak_text': peak} for case, colour, peak in
                ((1, 2, '50.0 pp'), (1, 1, '5.0 pp'), (1, 1, '9.0 pp'), (2, 2, '1.0 pp'))]
    shown, shortened = make_report.shorten({'ScriptedContingencyEpisodes': episodes})
    assert shown['ScriptedContingencyEpisodes'] == episodes[1:], 'per case, what a case causes first, in their order'
    assert shortened == {'ScriptedContingencyEpisodes': [3, 4]}


def test_every_contingency_of_the_register_is_on_the_page():
    register = [{'case_order': 1, 'contingency_name': name, 'violation_events': found, 'failed_times': failed}
                for name, found, failed in (('quiet', 0, 0), ('loud', 3, 0), ('broken', 0, 1))]
    shown, shortened = make_report.shorten({'ScriptedContingencyRegister': register, 'ScriptedCaseSummary': ROWS})
    assert shown['ScriptedContingencyRegister'] == register and not shortened


# ---------------------------------------------------------------------------
# Charts and counts come from the complete lists, whatever the page carries of them
# ---------------------------------------------------------------------------
def _event(contingency, excess, element='L1', status='NEW', case='C1', level="(n-1)'"):
    return {'case_order': 1, 'case_name': case, 'level': level, 'contingency_name': contingency, 'element_name': element,
            'status': status, 'violation_text': '{} pp'.format(excess), 'scenario_text': '{} %'.format(100 + excess),
            'time_label': '2027-02-01 10:00', 'violation': 1}


def _page_data(tmp_path, tables):
    source, report = tmp_path / 'run.json', tmp_path / 'run.html'
    source.write_text(json.dumps({'tables': tables}), encoding='utf-8')
    make_report.write_report(source, report)
    return json.loads(re.search(r'id="data">(.*?)</script>', report.read_text(encoding='utf-8'), re.S).group(1))


def test_the_charts_count_every_finding_of_a_shortened_list(tmp_path, monkeypatch):
    monkeypatch.setitem(make_report.PAGE_ROWS, 'ScriptedContingencyEvents', 1)
    events = [_event('K1', 12.0), _event('K2', 4.0, 'L2', 'WORSENED'), _event('K2', 3.0, 'L2', 'WORSENED')]
    data = _page_data(tmp_path, {'ScriptedContingencyEvents': events})
    assert len(data['tables']['ScriptedContingencyEvents']['rows']) == 1
    found = data['aggregates']['overloads']['']
    assert found['sizes'] == {'2': {'NEW': 1}, '0': {'WORSENED': 2}}
    assert [(row[0], row[1], row[3]) for row in found['contingency_name']] == [('K1', 12.0, 1), ('K2', 4.0, 2)]
    assert found['total'] == {'contingency_name': 2, 'element_name': 2}
    assert data['aggregates']['left_out']['ScriptedContingencyEvents'] == {'': [1, 3], 'C1': [1, 3]}
    assert data['aggregates']['worst']["C1\n(n-1)'\nK2"] == '104.0 % \u00b7 L2'


def test_the_flow_from_contingency_to_element_counts_every_element(tmp_path, monkeypatch):
    monkeypatch.setitem(make_report.PAGE_ROWS, 'ScriptedNminusElement', 1)
    rows = [dict(_element_row(name), case_order=1) for name in ('L1', 'L2', 'L3')]
    data = _page_data(tmp_path, {'ScriptedNminusElement': rows})
    flow = data['aggregates']['flow']['']
    assert sorted(flow) == [['K1', 'L1', 'NEW', 1], ['K1', 'L2', 'NEW', 1], ['K1', 'L3', 'NEW', 1]]


def _element_row(name):
    return {'case_name': 'C1', 'element_name': name, 'contingency_name': 'K1', 'status': 'NEW', 'violation': 1}


def test_a_long_list_of_picked_outages_is_cut_on_the_page_and_says_how_many_there_were(tmp_path, monkeypatch):
    monkeypatch.setattr(make_report, "PICKED_ROWS", 2)
    rows = [{"outage": "O{}".format(number), "element": "L1", "value": 100.0 - number, "worst": 0, "at": [0]}
            for number in range(5)]
    saved = {"tables": {}, "study_times": [{"topology": "A", "estimate": {"rows": rows}},
                                           {"topology": "B", "estimate": None}]}
    source, report = tmp_path / "tables.json", tmp_path / "report.html"
    source.write_text(json.dumps(saved), encoding="utf-8")

    make_report.write_report(source, report)

    page = re.search(r'id="data">(.*?)</script>', report.read_text(encoding="utf-8"), re.S).group(1)
    first, second = json.loads(page)["study_times"]
    assert [row["outage"] for row in first["estimate"]["rows"]] == ["O0", "O1"]
    assert first["estimate"]["total"] == 5 and second["estimate"] is None


def test_the_page_shows_which_outages_the_estimate_picked_and_when():
    template = make_report.TEMPLATE.read_text(encoding="utf-8")
    for text in ("Outages the estimate picked", "Picked outages by study time", "estimateFlow(", "name: 'picked'"):
        assert text in template, text


def test_the_contingency_matrix_is_built_from_every_finding_and_keeps_unknown_apart(tmp_path, monkeypatch):
    monkeypatch.setitem(make_report.PAGE_ROWS, "ScriptedContingencyEvents", 1)
    events = [dict(_event("K1", 5.0, "L1", "WORSENED"), criterion="Loading", change_text="+2.0 pp"),
              dict(_event("K1", 12.0, "L1", "NEW"), criterion="Loading", change_text="+1.0 pp",
                   time_label="2027-02-01 11:00"),
              dict(_event("K2", 3.0, "L2"), criterion="Loading", change_text="-"),
              dict(_event("K2", 0.08, "N1"), criterion="Voltage low", violation_text="0.080 p.u.",
                   scenario_text="0.820 p.u.", change_text="-0.050 p.u.")]
    register = [{"case_order": 1, "case_name": "C1", "level": "(n-1)'", "contingency_name": name, "status_text": state}
                for name, state in (("K1", "critical"), ("K2", "critical, incomplete"), ("K3", "incomplete"),
                                    ("K4", "not applicable"), ("K5", "examined, not critical"))]
    data = _page_data(tmp_path, {"ScriptedContingencyEvents": events, "ScriptedContingencyRegister": register})

    loading, voltage = data["aggregates"]["matrix"]

    assert (loading["quantity"], loading["elements"]) == ("Loading", ["L1", "L2"])
    assert [(row["name"], row["state"]) for row in loading["rows"]] == [
        ("K1", "critical"), ("K2", "critical, incomplete"), ("K3", "incomplete")]
    assert loading["rows"][0]["cells"] == [
        {"value": "112.0 %", "excess": "12.0 pp", "change": "+2.0 pp", "status": "NEW", "times": 2}, None]
    assert loading["rows"][2]["cells"] == [None, None]
    assert (loading["findings"], loading["incomplete"], loading["not_applicable"]) == (2, 1, 1)
    assert voltage["rows"][0]["cells"][0]["change"] == "-0.050 p.u.", "a falling voltage is the worse direction"
    assert "Contingency matrix" in make_report.TEMPLATE.read_text(encoding="utf-8")


def test_the_study_times_name_the_expansion_stages_in_force():
    template = make_report.TEMPLATE.read_text(encoding="utf-8")
    assert "'Expansion stages in force'" in template and "block.stages" in template


def _found(contingency, element, excess, time, status, **more):
    """A finding of (n-1)' as ScriptedContingencyEvents has it; the limit is 100 %."""
    return dict(_event(contingency, excess, element, status), criterion="Loading", time_label=time,
                reference_text=more.pop("before", "inside recording limits"), limit_text="max 100 %",
                change_text="-", level="(n-1)'", **more)


def _block(level, topology, stamps, counts, estimate=None):
    return {"case": "C1", "level": level, "topology": topology, "stamps": stamps, "times": stamps, "counts": counts,
            "states": ["all"] * len(stamps), "estimate": estimate, "off": [], "stages": [], "method": "Flow estimate",
            "found": None}


T1, T2, T3 = "2027-02-01 10:00", "2027-02-01 11:00", "2027-02-01 12:00"


def _summaries(tmp_path, events, blocks):
    source = tmp_path / "run.json"
    source.write_text(json.dumps({"tables": {"ScriptedContingencyEvents": events}, "study_times": blocks}),
                      encoding="utf-8")
    make_report.write_report(source, tmp_path / "run.html")
    text = (tmp_path / "run.html").read_text(encoding="utf-8")
    return json.loads(re.search(r'id="data">(.*?)</script>', text, re.S).group(1))


def test_every_topology_has_its_own_matrix_and_counts_only_its_study_times(tmp_path):
    events = [_found("K1", "L1", 5.0, T1, "NEW"), _found("K2", "L2", 8.0, T2, "NEW"),
              _found("K3", "L3", 0.0, T2, "RESOLVED", before="104.0 %")]
    events[2]["violation_text"] = "-"
    data = _summaries(tmp_path, events, [_block("(n-1)'", "B", [T1], [4]), _block("(n-1)'", "C", [T2, T3], [3, 2])])
    first, second = data["aggregates"]["topologies"]
    assert (first["calculated"], first["findings"], first["contingencies"], first["elements"]) == (4, 1, 1, 1)
    assert (second["calculated"], second["findings"], second["contingencies"]) == (5, 1, 1), "a resolved one is not"
    [matrix] = first["matrix"]
    assert [row["name"] for row in matrix["rows"]] == ["K1"] and matrix["elements"] == ["L1"]
    assert [row["name"] for row in second["matrix"][0]["rows"]] == ["K2", "K3"]
    assert "stamps" not in data["study_times"][0]


def test_the_n1_side_of_a_compared_case_has_its_findings_from_the_values_before_the_outages(tmp_path):
    events = [_found("K1", "L1", 9.0, T1, "WORSENED", before="104.0 %"), _found("K2", "L2", 3.0, T1, "NEW")]
    data = _summaries(tmp_path, events, [_block("n-1", "A", [T1], [2])])
    [block] = data["aggregates"]["topologies"]
    assert (block["findings"], block["contingencies"]) == (1, 1), "a new one is not there without the outages"
    [cell] = block["matrix"][0]["rows"][0]["cells"]
    assert (cell["value"], cell["excess"], cell["status"]) == ("104.0 %", "4.0 pp", "n-1")
    assert [group["level"] for group in data["aggregates"]["matrix"]] == ["(n-1)'", "n-1"]


def test_the_estimate_is_checked_against_what_the_ac_calculation_found(tmp_path):
    estimate = {"estimable": 3, "always": ["G1"], "unusable": 1, "unusable_at": [2], "pairs": 6, "picked_pairs": 3,
                "rows": [{"outage": "K1", "element": "L9", "value": 99.0, "worst": 0, "at": [0, 1]},
                         {"outage": "K2", "element": "L9", "value": 95.0, "worst": 0, "at": [0]}]}
    events = [_found("K1", "L1", 5.0, T1, "NEW"), _found("K1", "L2", 6.0, T1, "NEW"),   # picked, one pair
              _found("K3", "L1", 2.0, T2, "NEW"),                                       # not picked
              _found("G1", "L1", 2.0, T1, "NEW"),                                       # always calculated
              _found("K4", "L1", 2.0, T3, "NEW")]                                       # no flow result then
    data = _summaries(tmp_path, events, [_block("(n-1)'", "B", [T1, T2, T3], [3, 3, 4], estimate)])
    [block] = data["aggregates"]["topologies"]
    assert (block["picked"], block["hit"], block["missed"]) == (3, 1, 1)


def test_the_page_has_the_screening_diagram_and_columns_that_can_be_dragged():
    template = make_report.TEMPLATE.read_text(encoding="utf-8")
    assert "'Screening by topology'" in template and "col-resize" in template
    assert template.count("resizable(") >= 3, "the definition, the matrix and the summary tables"
