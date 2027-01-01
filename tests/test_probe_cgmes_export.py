"""The CGMES probe against a made-up PowerFactory with one dated stage that adds a line and removes another."""

from __future__ import annotations

import ast
import sys
import tempfile
import time
import types
import zipfile
from pathlib import Path

import pytest

SCRIPT = Path(__file__).parents[1] / "powerfactory_tests" / "probe_cgmes_export.py"
STAGE = int(time.mktime((2026, 3, 1, 0, 0, 0, 0, 0, -1)))
RDF = 'xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#" xmlns:md="http://iec.ch/TC57/61970-552/ModelDescription/1#" ' \
      'xmlns:cim="http://iec.ch/TC57/2013/CIM-schema-cim16#"'
# What writes in PowerFactory, in the project or in the session.
WRITING = {"SetAttribute", "SetAttributes", "AddCopy", "CreateObject", "Delete", "AssignCimRdfIds", "SetGridsToExport", "ConvertAndExport",
           "Execute", "ResetCalculation", "DefineTransferAttributes"}


class Obj:
    def __init__(self, name, kind, app=None, **values):
        self.loc_name, self.kind, self.app, self.children, self.values = name, kind, app, [], dict(values, loc_name=name)

    def GetFullName(self):
        return "Net\\" + self.loc_name + "." + self.kind

    def GetClassName(self):
        return self.kind

    def HasAttribute(self, name):
        return int(name in self.values)

    def GetAttribute(self, name):
        return self.values[name]

    def SetAttribute(self, name, value):
        self.app.written.append("SetAttribute")
        if not isinstance(value, str):
            raise TypeError("'int' object is not a 'string' object")
        if name == self.app.stuck and value == self.app.start[name]:
            raise RuntimeError("Secret project refuses")
        self.values[name] = value

    def GetContents(self, pattern="*", _recursive=0):
        name, _dot, kind = pattern.rpartition(".")
        return [item for item in self.children if pattern == "*" or item.kind == kind and name in ("*", item.loc_name)]


class Equipment(Obj):
    """`since`, `until`: the stage adds or removes it."""
    def __init__(self, name, kind, app, since=None, until=None, **values):
        super().__init__(name, kind, app, **dict({"outserv": 0, "cimRdfId": ["_own" + name], "GPSlat": 0.0, "GPSlon": 0.0}, **values))
        self.since, self.until, self.named = since, until, (since or until) is not None

    def there(self, moment):
        return (self.since is None or moment >= self.since) and (self.until is None or moment < self.until)

    def IsObjectActive(self, moment):
        return int(self.there(moment + self.app.active_shift))

    def IsObjectModifiedByVariation(self, *_which):
        return int(self.named)

    def GetAttributes(self):
        return [self.values[name] for name in self.app.transfer[self.kind]]


class GridToCim(Obj):
    def Delete(self):
        self.app.written.append("Delete")
        if self.app.undeletable:
            return 1
        self.app.case.children.remove(self)
        return 0

    def AssignCimRdfIds(self):
        self.app.written.append("AssignCimRdfIds")
        for item in self.app.equipment:
            if not item.values["cimRdfId"] and item.kind != "StaSwitch":
                item.values["cimRdfId"] = ["_new" + item.loc_name]
        return 0

    def SetGridsToExport(self, _grids):
        self.app.written.append("SetGridsToExport")
        assert self is not self.app.command, "the command of the user is not touched"

    def ConvertAndExport(self, path, _validate):
        app = self.app
        app.written.append("ConvertAndExport")
        if app.export_code:
            return app.export_code
        if app.export_writes_ids:
            app.equipment[0].values["cimRdfId"] = ["_other"]
        if app.export_leaves:
            app.case.children.append(Obj("Leftover", "ComCimdbexp", app))
        moment = app.now() if app.export_follows else 0
        lines = [item for item in app.equipment if item.kind == "ElmLne" and item.there(moment)]
        body = "".join('<cim:ACLineSegment rdf:ID="{}"/>'.format(i.values["cimRdfId"][0]) for i in lines) + app.extra_line(moment)
        with zipfile.ZipFile(path, "w") as target:
            for code, uri, text in (("EQ", "EquipmentCore", body), (app.gl, app.gl, '<cim:PositionPoint rdf:ID="_p"/>')):
                target.writestr(code + ".xml", '{}<rdf:RDF {}><md:FullModel rdf:about="urn:uuid:{}"><md:Model.profile>http://entsoe.eu/CIM/{}/3/1'
                                '</md:Model.profile></md:FullModel>{}</rdf:RDF>'.format(app.doctype, RDF, code, uri, text))
        return 0

    def GetNumberOfMessages(self):
        return 1

    def GetMessageSeverity(self, _index):
        return "Warning"

    def GetMessageDescription(self, _index):
        return "No substation"


class Case(Obj):
    def AddCopy(self, _command, name):
        return self.CreateObject("ComGridtocim", name)

    def CreateObject(self, _kind, name):
        self.app.written.append("CreateObject")
        self.children.append(GridToCim(name, "ComGridtocim", self.app))
        return self.children[-1]


class App:
    def __init__(self):
        self.printed, self.transfer, self.written, self.valid = [], {}, [], set()
        self.active_shift, self.export_follows, self.export_code, self.load_flow_code = 0, True, 0, 0
        self.export_writes_ids = self.export_leaves = self.undeletable = False
        self.gl, self.doctype, self.extra_line, self.stuck = "GeographicalLocation", "", lambda _moment: "", None
        self.equipment = [Equipment("Old", "ElmLne", self, until=STAGE), Equipment("New", "ElmLne", self, since=STAGE),
                          Equipment("Stays", "ElmLne", self), Equipment("Bus", "ElmTerm", self, GPSlat=50.0, GPSlon=8.0),
                          Equipment("Switch", "StaSwitch", self, cimRdfId=[])]
        self.start = {"cDate": "20260101", "cTime": "000000"}
        self.clock = Obj("Time", "SetTime", self, **self.start)
        self.load_flow = Obj("Load flow", "ComLdf", self)
        self.load_flow.Execute = self.run_load_flow
        self.project, self.case = Obj("Secret project", "IntPrj", self), Case("Case", "IntCase", self)
        self.command = GridToCim("To CIM", "ComGridtocim", self)
        self.case.children = [self.command, self.load_flow]
        self.scheme = Obj("V1", "IntScheme", self)
        self.scheme.children = [Obj("Stage 1", "IntSstage", self, tAcTime=STAGE)]
        self.grid = Obj("Grid", "ElmNet", self, fictborder=0)
        self.PrintPlain, self.flushed = self.printed.append, []

    def now(self):
        return time.mktime(time.strptime(self.clock.values["cDate"] + self.clock.values["cTime"], "%Y%m%d%H%M%S"))

    def run_load_flow(self):
        self.written.append("Execute")
        if not self.load_flow_code:
            self.valid.add("IsLdfValid")
        return self.load_flow_code

    def GetOutputWindow(self):
        return types.SimpleNamespace(Flush=lambda: self.flushed.append(len(self.printed)))

    def GetActiveProject(self):
        return self.project

    def GetActiveStudyCase(self):
        return self.case

    def GetStudyTimeObject(self):
        return self.clock

    def GetActiveNetworkVariations(self):
        return [self.scheme]

    def GetRecordingStage(self):
        return None

    def IsLdfValid(self):
        return int("IsLdfValid" in self.valid)

    def IsRmsValid(self):
        return int("IsRmsValid" in self.valid)

    IsShcValid = IsSimValid = lambda self: 0

    def ResetCalculation(self):
        self.written.append("ResetCalculation")
        self.valid.clear()

    def GetCalcRelevantObjects(self, pattern, _out=1, _topo=0, hidden=0):
        kinds = {part.split(".")[1] for part in pattern.split(",")}
        if kinds == {"ElmNet"}:
            return [self.grid]
        return [item for item in self.equipment if (kinds == {"*"} or item.kind in kinds) and (hidden or item.there(self.now()))]

    def DefineTransferAttributes(self, kind, names):
        self.written.append("DefineTransferAttributes")
        self.transfer[kind] = names.split(",")


DEFAULTS = {"READ_ONLY": True, "ASSIGN_IDS": False, "SHOW_NAMES": False, "KEEP_FILES": False, "LOAD_FLOW": False}


@pytest.fixture
def app():
    return App()


@pytest.fixture
def probe(app, monkeypatch, tmp_path):
    """Runs the script with other switches; {question: (answer, evidence)} as printed."""
    monkeypatch.setitem(sys.modules, "powerfactory", types.SimpleNamespace(GetApplication=lambda: app))
    monkeypatch.setattr(tempfile, "tempdir", str(tmp_path))

    def run(text=None, **switches):
        text = text or SCRIPT.read_text(encoding="utf-8")
        for name, value in switches.items():
            before = "\n{} = {}".format(name, DEFAULTS[name])
            assert before in text
            text = text.replace(before, "\n{} = {}".format(name, value))
        exec(compile(text, str(SCRIPT), "exec"), {"__name__": "__main__"})
        lines = app.printed[app.printed.index("ANSWERS") + 1:app.printed.index("SECONDS")]
        return {question: (found, evidence) for question, found, evidence in (line.split(None, 2) for line in lines)}
    return run


def changes(app):
    """{what: status} of the closing summary."""
    lines = app.printed[app.printed.index("CHANGES") + 1:app.printed.index("ANSWERS")]
    return {what.strip(): status for what, status in (line.split(": ", 1) for line in lines)}


EXPORTS = ("ids_stable", "export_follows_study_time", "export_ids_match", "gl_profile")


# ------------------------------- read only -------------------------------

def test_the_switches_are_safe_as_delivered():
    text = SCRIPT.read_text(encoding="utf-8")
    assert all("\n{} = {}".format(name, value) in text for name, value in DEFAULTS.items())


def test_read_only_writes_nothing_and_says_what_it_skipped(app, probe, tmp_path):
    answers = probe()
    assert app.written == [] and list(tmp_path.iterdir()) == []
    assert {key for key, (found, _why) in answers.items() if found == "SKIPPED"} == {"fast_way", "modified_filter", "bulk_read", *EXPORTS}
    assert {key: answers[key][0] for key in ("fast_way_now", "ids_complete", "ids_unique", "coordinates")} == {
        "fast_way_now": "YES", "ids_complete": "YES", "ids_unique": "YES", "coordinates": "YES"}
    assert changes(app)["what stays"] == "nothing known"


def test_read_only_wins_over_the_other_switches(app, probe):
    probe(ASSIGN_IDS=True, LOAD_FLOW=True, KEEP_FILES=True)
    assert app.written == []


def test_every_writing_call_goes_through_the_guard():
    """Static: such a method is only ever handed to write(), which refuses it in the read-only mode, never called."""
    tree = ast.parse(SCRIPT.read_text(encoding="utf-8"))
    guarded = {id(item) for call in ast.walk(tree) if isinstance(call, ast.Call) for item in call.args
               if isinstance(call.func, ast.Name) and call.func.id in ("write", "timed")
               and (call.func.id == "write" or any(isinstance(arg, ast.Name) and arg.id == "write" for arg in call.args))}
    loose = [(item.attr, item.lineno) for item in ast.walk(tree)
             if isinstance(item, ast.Attribute) and item.attr in WRITING and id(item) not in guarded]
    assert loose == []


def test_nothing_reaches_the_network_or_other_programs():
    tree = ast.parse(SCRIPT.read_text(encoding="utf-8"))
    imported = {(alias.name if isinstance(item, ast.Import) else item.module).split(".")[0]
                for item in ast.walk(tree) if isinstance(item, (ast.Import, ast.ImportFrom)) for alias in item.names}
    assert imported <= {"re", "shutil", "tempfile", "time", "uuid", "zipfile", "collections", "pathlib", "xml", "powerfactory"}
    called = {item.func.id for item in ast.walk(tree) if isinstance(item, ast.Call) and isinstance(item.func, ast.Name)}
    assert not called & {"eval", "exec", "compile", "__import__", "open"}


def test_the_script_never_switches_a_variation():
    text = SCRIPT.read_text(encoding="utf-8")
    assert not [word for word in (".Activate(", ".Deactivate(", ".ApplyChanges(") if word in text]


# ------------------------------- all tests -------------------------------

def test_every_question_is_answered_when_all_works(app, probe):
    answers = probe(READ_ONLY=False)
    assert {found for found, _evidence in answers.values()} == {"YES"}, answers
    text = "\n".join(app.printed)
    assert "ElmLne as ACLineSegment 2" in text and "ElmTerm not in the files 1" in text
    assert len(app.printed) < 75, "short enough to be copied"


def test_all_is_put_back(app, probe, tmp_path):
    ids = [list(item.values["cimRdfId"]) for item in app.equipment]
    probe(READ_ONLY=False)
    assert list(tmp_path.iterdir()) == [] and app.case.children == [app.command, app.load_flow]
    assert {name: app.clock.values[name] for name in app.start} == app.start
    assert [item.values["cimRdfId"] for item in app.equipment] == ids
    assert "Execute" not in app.written and "ResetCalculation" not in app.written
    assert changes(app)["what stays"] == "transfer attributes"


def test_time_of_day_is_put_back_when_the_date_cannot_be(app, probe, tmp_path):
    app.start["cTime"] = app.clock.values["cTime"] = "101500"
    app.stuck = "cDate"
    probe(READ_ONLY=False)
    assert app.clock.values["cTime"] == "101500"
    assert changes(app)["study time"] == "NOT PUT BACK: cDate"
    assert list(tmp_path.iterdir()) == [] and app.case.children == [app.command, app.load_flow], "the rest is cleaned up all the same"


def test_a_command_that_stays_is_told(app, probe, tmp_path):
    app.undeletable = True
    probe(READ_ONLY=False)
    assert changes(app)["export command"] == "NOT DELETED" and "export command" in changes(app)["what stays"]
    assert list(tmp_path.iterdir()) == []


def test_objects_powerfactory_leaves_behind_are_told_but_not_deleted(app, probe):
    app.export_leaves = True
    probe(READ_ONLY=False)
    assert "ComCimdbexp" in changes(app)["other new objects"]
    assert any(item.kind == "ComCimdbexp" for item in app.case.children)


def test_the_files_stay_only_when_asked_for(app, probe, tmp_path):
    probe(READ_ONLY=False, KEEP_FILES=True)
    assert len(list(tmp_path.rglob("*.zip"))) == 3
    assert str(tmp_path) not in "\n".join(app.printed), "only the name of the folder, not its path"


def test_progress_is_shown_while_it_works(app, probe, monkeypatch):
    seen = []
    ask = App.GetCalcRelevantObjects
    monkeypatch.setattr(App, "GetCalcRelevantObjects", lambda self, *args: seen.append(len(self.printed)) or ask(self, *args))
    probe(READ_ONLY=False)
    assert seen[0] >= 1 and seen[-1] > seen[0], "lines come before and between the reading, not only at the end"
    block = app.printed[next(i for i, line in enumerate(app.printed) if line.startswith("CGMES PROBE")):]
    assert not any(line.startswith("... ") for line in block), "the result stays one piece"
    assert any("state 4 of 4" in line for line in app.printed)
    assert len(app.flushed) == sum(line.startswith("... ") for line in app.printed), "each one is made visible at once"


def test_a_missing_output_window_stops_nothing(app, probe, monkeypatch):
    monkeypatch.setattr(App, "GetOutputWindow", lambda _self: None)
    assert probe()["fast_way_now"][0] == "YES"


# ------------------------------- calculation -------------------------------

def test_results_in_memory_are_not_given_up(app, probe):
    app.valid.add("IsRmsValid")
    answers = probe(READ_ONLY=False, LOAD_FLOW=True)
    assert all(answers[key][0] == "SKIPPED" and "results" in answers[key][1] for key in ("fast_way", "modified_filter", *EXPORTS))
    assert app.valid == {"IsRmsValid"} and not {"SetAttribute", "Execute", "ResetCalculation"} & set(app.written)


def test_only_the_load_flow_of_the_probe_is_reset(app, probe):
    probe(READ_ONLY=False, LOAD_FLOW=True)
    assert app.written.count("ResetCalculation") == 1 and not app.valid


def test_a_failed_load_flow_stops_the_export(app, probe):
    app.load_flow_code = 1
    answers = probe(READ_ONLY=False, LOAD_FLOW=True)
    assert "ConvertAndExport" not in app.written
    assert all(answers[key][0] == "FAILED" and "load flow" in answers[key][1] for key in EXPORTS)


# ------------------------------- names -------------------------------

SECRET = ("Secret", "Case", "V1", "Stage 1", "Net\\", "No substation", "_own", "01.03.2026")


@pytest.mark.parametrize("trouble", [{}, {"active_shift": -3600}, {"stuck": "cDate"}, {"export_follows": False}])
def test_no_name_is_printed(app, probe, trouble):
    for name, value in trouble.items():
        setattr(app, name, value)
    probe(READ_ONLY=False)
    text = "\n".join(app.printed)
    assert "ElmLne" in text and not [name for name in SECRET if name in text]


def test_the_text_of_an_error_is_not_printed(app, probe, monkeypatch):
    def fail(*_args):
        raise RuntimeError("Secret line")
    monkeypatch.setattr(Equipment, "IsObjectActive", fail)
    answers = probe(READ_ONLY=False)
    assert answers["fast_way"] == ("FAILED", "RuntimeError") and answers["fast_way_now"][0] == "FAILED"
    assert answers["coordinates"][0] == "YES" and answers["gl_profile"][0] == "YES"


def test_an_error_outside_the_tests_is_told_without_its_text(app, monkeypatch, probe):
    def fail(*_args, **_more):
        raise RuntimeError("Secret")
    monkeypatch.setattr(App, "GetCalcRelevantObjects", fail)
    with pytest.raises(ValueError):   # there is no list of answers
        probe()
    assert any("stopped: RuntimeError" in line for line in app.printed) and "Secret" not in "\n".join(app.printed)


def test_names_are_printed_when_asked_for(app, probe):
    probe(READ_ONLY=False, SHOW_NAMES=True)
    text = "\n".join(app.printed)
    assert "Secret project" in text and "V1 / Stage 1" in text and "No substation" in text


# ------------------------------- IDs -------------------------------

@pytest.mark.parametrize("index", [0, 3])
def test_a_missing_id_of_any_class_stops_the_export(app, probe, index):
    app.equipment[index].values["cimRdfId"] = []
    answers = probe(READ_ONLY=False)
    assert answers["ids_complete"][0] == "NO" and not {"AssignCimRdfIds", "ConvertAndExport"} & set(app.written)
    assert answers["export_ids_match"][0] == "SKIPPED" and app.equipment[index].kind + " 1" in answers["export_ids_match"][1]


def test_missing_ids_are_assigned_only_when_asked_for(app, probe):
    for item in app.equipment:
        item.values["cimRdfId"] = []
    answers = probe(READ_ONLY=False, ASSIGN_IDS=True)
    assert app.written.count("AssignCimRdfIds") == 1 and answers["export_ids_match"][0] == "YES"
    assert "4 of 5 objects" in changes(app)["CIM IDs"] and "CIM IDs" in changes(app)["what stays"]


def test_ids_written_by_the_export_stop_it_and_are_told(app, probe):
    app.export_writes_ids = True
    answers = probe(READ_ONLY=False)
    assert app.written.count("ConvertAndExport") == 1 and "1 of 5 objects" in changes(app)["CIM IDs"]
    assert answers["export_ids_match"][0] == "FAILED"


def test_an_id_held_twice_is_found(app, probe):
    app.equipment[1].values["cimRdfId"] = list(app.equipment[2].values["cimRdfId"])
    answers = probe(READ_ONLY=False)
    assert answers["ids_unique"][0] == "NO" and answers["export_ids_match"][0] == "NO"


# ------------------------------- right answers -------------------------------

def test_an_object_the_filter_misses_spoils_the_fast_way_too(app, probe):
    app.equipment[1].named = False
    answers = probe(READ_ONLY=False)
    assert answers["modified_filter"][0] == "NO" and answers["fast_way"][0] == "NO"


def test_a_shifted_clock_of_isobjectactive_is_found(app, probe):
    app.active_shift = -3600
    found, evidence = probe(READ_ONLY=False)["fast_way"]
    assert found == "NO" and "at the stage" in evidence


def test_an_export_that_ignores_the_study_time_is_told(app, probe):
    app.export_follows = False
    assert probe(READ_ONLY=False)["export_follows_study_time"][0] == "NO"


def test_a_change_in_the_files_that_the_model_does_not_have_is_told(app, probe):
    app.extra_line = lambda moment: '<cim:ACLineSegment rdf:ID="_ghost"/>' if moment > STAGE else ""
    answers = probe(READ_ONLY=False)
    assert answers["export_follows_study_time"][0] == "NO" and answers["export_ids_match"][0] == "NO"


def test_positions_count_only_in_the_gl_profile(app, probe):
    app.gl = "DiagramLayout"
    found, evidence = probe(READ_ONLY=False)["gl_profile"]
    assert found == "NO" and "no GL profile" in evidence


def test_without_a_dated_stage_the_time_questions_stay_open(app, probe):
    app.scheme.children[0].values["tAcTime"] = 0
    answers = probe(READ_ONLY=False)
    assert answers["fast_way"][0] == "UNKNOWN" and answers["export_follows_study_time"][0] == "UNKNOWN"
    assert answers["gl_profile"][0] == "YES", "the network of now is exported all the same"


def test_a_stage_that_changes_nothing_proves_nothing(app, probe):
    for item in app.equipment:
        item.since = item.until = None
    answers = probe(READ_ONLY=False)
    assert {answers[key][0] for key in ("fast_way_now", "fast_way", "modified_filter", "export_follows_study_time")} == {"UNKNOWN"}


def test_a_failed_export_is_not_a_no(app, probe):
    app.export_code = 1
    answers = probe(READ_ONLY=False)
    assert {answers[key][0] for key in EXPORTS} == {"FAILED"} and "conversion failed" in answers["gl_profile"][1]


# ------------------------------- files -------------------------------

@pytest.mark.parametrize("limit", ["MAX_FILES = 1", "MAX_XML = 10", "MAX_BYTES = 10"])
def test_files_beyond_a_limit_are_not_read(app, probe, limit):
    name = limit.split()[0]
    text = SCRIPT.read_text(encoding="utf-8")
    line = next(item for item in text.splitlines() if item.startswith(name + " = "))
    answers = probe(text.replace(line, limit), READ_ONLY=False)
    assert answers["gl_profile"][0] == "FAILED" and "limit" in answers["gl_profile"][1]


def test_nested_archives_are_read_to_a_limit(app, tmp_path, monkeypatch):
    monkeypatch.setitem(sys.modules, "powerfactory", types.SimpleNamespace(GetApplication=lambda: app))
    script = {"__name__": "probe"}
    exec(compile(SCRIPT.read_text(encoding="utf-8"), str(SCRIPT), "exec"), script)
    path = tmp_path / "0.zip"
    with zipfile.ZipFile(path, "w") as target:
        target.writestr("a.xml", '<rdf:RDF {}><cim:Line rdf:ID="_1"/></rdf:RDF>'.format(RDF))
    for number in range(1, 4):
        inner, path = path, tmp_path / "{}.zip".format(number)
        with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as target:
            target.write(inner, inner.name)
    assert script["contents"](tmp_path / "1.zip").counts == {"Line": 1}
    with pytest.raises(script["Stop"]):
        script["contents"](tmp_path / "3.zip")


def test_a_document_type_is_refused(app, probe):
    app.doctype = '<!DOCTYPE x [<!ENTITY a "b">]>'
    assert probe(READ_ONLY=False)["gl_profile"] == ("FAILED", "an exported file declares a document type")
