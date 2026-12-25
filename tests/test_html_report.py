"""The interactive HTML report: the tables arrive complete, and nothing here touches the Python that calculates."""

from __future__ import annotations

import json
import re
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
    assert calls == [({}, "Grid", "1", True, launch.desktop_folder(), {"study": "", "profiles": {}, "study_times": []})]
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
# Overall result: (n-0)', n-1 and the data quality of every case together
# ---------------------------------------------------------------------------
def _case(name='C1', assessment=oa_config.ASSESSMENT_OK, lines='none', nminus_text='', **more):
    return dict({'case_order': 1, 'case_name': name, 'assessment': assessment, 'assessment_reason': '',
                 'lines_text': lines, 'transformers_text': 'none', 'nodes_text': 'none', 'coverage_text': '100 %',
                 'max_loading_text': '92.2 %', 'max_loading_element': 'L1', 'violation_hours_text': '0.00 h',
                 'nminus_text': nminus_text}, **more)


def _n1(name='C1', basis='38 contingencies, 48 study time(s)', level="(n-1)' against n-1"):
    return {'case_name': name, 'level_text': level, 'basis_text': basis}


def _element(status, value, element='L2', contingency='L3', criterion='loading', name='C1'):
    return {'case_name': name, 'status': status, 'criterion': criterion, 'case_text': value, 'reference_text': '-',
            'element_name': element, 'contingency_name': contingency}


def _overall(summary, **tables):
    names = {'n1': 'ScriptedNminusSummary', 'elements': 'ScriptedNminusElement', 'coverage': 'ScriptedCoverage'}
    found = make_report.assessment(dict({names[key]: rows for key, rows in tables.items()},
                                        ScriptedCaseSummary=[summary]))
    row, = found
    return row


def test_a_case_without_a_finding_and_without_a_gap_is_clear():
    row = _overall(_case(), n1=[_n1()])
    assert row['result'] == 'NO VIOLATION FOUND'
    assert (row['n0'], row['n1'], row['quality']) == ('no violation', 'no violation', 'complete')


def test_new_findings_after_a_contingency_outweigh_a_clean_n_0():
    row = _overall(_case(), n1=[_n1()], elements=[
        _element('NEW', '126.1 %'), _element('NEW', '105.0 %', 'L4'), _element('PRE-EXISTING', '110.0 %', 'L5')])
    assert row['result'] == 'NEW OR WORSE'
    assert row['n0'] == 'no violation'
    assert row['n1'] == '2 new · 1 pre-existing'
    assert row['n1_worst'] == '126.1 % · L2 after L3'


def test_a_violation_that_was_there_before_is_not_called_new():
    row = _overall(_case(assessment=oa_config.ASSESSMENT_PREEXISTING, lines='1 pre-existing'), n1=[_n1()])
    assert row['result'] == 'EXISTING VIOLATIONS'


def test_without_a_comparison_an_exceeded_limit_is_still_a_violation():
    reference = _case('Reference', assessment='BASELINE', lines='2 exceeded')
    assert _overall(reference)['result'] == 'LIMIT VIOLATED'


def test_nothing_found_with_values_missing_is_not_called_clear():
    gaps = {'case_name': 'C1', 'level': "(n-1)'", 'cells_required': 1000, 'failed_cells': 0,
            'not_evaluated_cells': 38, 'not_comparable_cells': 0, 'times_requested': 48, 'times_calculated': 48}
    row = _overall(_case(), n1=[_n1()], coverage=[gaps])
    assert row['result'] == 'INCOMPLETE'
    assert row['quality'] == "(n-1)': 3.8 % of the values not assessable"


@pytest.mark.parametrize('basis,level', [('NOT EVALUATED: no result', '-'),
                                         ('1 contingencies, 1 study time(s); INCOMPLETE: stopped', "(n-1)' against n-1")])
def test_an_n_1_that_did_not_finish_is_not_called_clear(basis, level):
    row = _overall(_case(), n1=[_n1(basis=basis, level=level)])
    assert row['result'] == 'INCOMPLETE'


def test_a_run_without_n_1_says_so_in_the_result():
    row = _overall(_case(nminus_text='n-1: not assessed'))
    assert row['result'] == "NO VIOLATION IN (N-0)'"
    assert row['n1'] == 'not calculated'


def test_a_case_that_was_not_calculated_has_no_verdict():
    row = _overall(_case(assessment=oa_config.ASSESSMENT_NOT_EVALUATED, lines='', transformers_text='', nodes_text='',
                         assessment_reason='a rule is broken'))
    assert row['result'] == 'NOT CALCULATED'
    assert 'a rule is broken' in row['quality']


def test_the_page_carries_the_overall_result(tmp_path):
    source, report = _tables(tmp_path), tmp_path / 'run.html'
    make_report.write_report(source, report)
    raw = re.search(r'id="data">(.*?)</script>', report.read_text(encoding='utf-8'), re.S).group(1)
    assert [row['case_name'] for row in json.loads(raw)['assessment']] == [row['case_name'] for row in ROWS]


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


def test_a_contingency_without_a_finding_or_a_gap_is_not_on_the_page():
    register = [{'case_order': 1, 'contingency_name': name, 'violation_events': found, 'critical_times': 0,
                 'failed_times': failed, 'missing_times': 0} for name, found, failed in
                (('quiet', 0, 0), ('loud', 3, 0), ('broken', 0, 1))]
    shown, shortened = make_report.shorten({'ScriptedContingencyRegister': register, 'ScriptedCaseSummary': ROWS})
    assert [row['contingency_name'] for row in shown['ScriptedContingencyRegister']] == ['loud', 'broken']
    assert shown['ScriptedCaseSummary'] == ROWS
    assert shortened == {'ScriptedContingencyRegister': [2, 3]}


def test_the_overall_result_counts_the_rows_the_page_leaves_out(tmp_path, monkeypatch):
    monkeypatch.setitem(make_report.PAGE_ROWS, 'ScriptedNminusElement', 1)
    source, report = tmp_path / 'run.json', tmp_path / 'run.html'
    source.write_text(json.dumps({'tables': {
        'ScriptedCaseSummary': [_case()], 'ScriptedNminusSummary': [_n1()],
        'ScriptedNminusElement': [_element('NEW', '120.0 %'), _element('NEW', '110.0 %')]}}), encoding='utf-8')
    make_report.write_report(source, report)
    data = json.loads(re.search(r'id="data">(.*?)</script>', report.read_text(encoding='utf-8'), re.S).group(1))
    assert data['assessment'][0]['n1'] == '2 new'
    assert len(data['tables']['ScriptedNminusElement']['rows']) == 1
    assert data['shortened'] == {'ScriptedNminusElement': [1, 2]}


def test_elements_with_open_results_are_part_of_the_data_quality():
    row = _overall(_case(), n1=[dict(_n1(), open_count='57')])
    assert (row['result'], row['quality']) == ('INCOMPLETE', 'n-1: 57 element(s) not fully assessable')
