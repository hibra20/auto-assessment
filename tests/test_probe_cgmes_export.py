"""The CGMES probe against a made-up PowerFactory with one dated stage that adds a line and removes another."""

from __future__ import annotations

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


class Obj:
    def __init__(self, name, kind, **values):
        self.loc_name, self.kind, self.children, self.values = name, kind, [], dict(values, loc_name=name)

    def GetFullName(self):
        return "Net\\" + self.loc_name + "." + self.kind

    def GetClassName(self):
        return self.kind

    def GetAttribute(self, name):
        return self.values[name.split(":")[-1]]

    def SetAttribute(self, name, value):
        if name in ("cDate", "cTime") and not isinstance(value, str):
            raise TypeError("'int' object is not a 'string' object")
        self.values[name] = value

    def GetContents(self, pattern="*", _recursive=0):
        return [item for item in self.children if pattern in ("*", "*." + item.kind)]


class Equipment(Obj):
    """`since`, `until`: the stage adds or removes it."""
    def __init__(self, name, kind, app, since=None, until=None, **values):
        super().__init__(name, kind, **dict({"outserv": 0, "cimRdfId": [], "GPSlat": 0.0, "GPSlon": 0.0}, **values))
        self.app, self.since, self.until = app, since, until

    def there(self, moment):
        return (self.since is None or moment >= self.since) and (self.until is None or moment < self.until)

    def IsObjectActive(self, moment):
        return int(self.there(moment + self.app.active_shift))

    def IsObjectModifiedByVariation(self, *_which):
        return int((self.since or self.until) is not None)

    def GetAttributes(self):
        return [self.values[name] for name in self.app.transfer[self.kind]]


class Clock(Obj):
    def __init__(self):
        super().__init__("Time", "SetTime", cDate="20260101", cTime="000000")

    def moment(self):
        return time.mktime(time.strptime(self.values["cDate"] + self.values["cTime"], "%Y%m%d%H%M%S"))


class GridToCim(Obj):
    def __init__(self, app):
        super().__init__("To CIM", "ComGridtocim", profile=1, cSelected=["EQ", "GL"])
        self.app, self.grids = app, None

    def Delete(self):
        self.app.case.children.remove(self)
        return 0

    def AssignCimRdfIds(self):
        self.app.assigned += 1
        for number, item in enumerate(self.app.equipment):
            if not item.values["cimRdfId"]:
                item.values["cimRdfId"] = ["_id{}".format(number)]
        return 0

    def SetGridsToExport(self, grids):
        self.grids = grids

    def ConvertAndExport(self, path, _validate):
        if self.app.export_code:
            return self.app.export_code
        if self.app.export_writes_ids:
            self.app.equipment[0].values["cimRdfId"] = ["_other"]
        moment = self.app.clock.moment() if self.app.export_follows else 0
        lines = [item for item in self.app.equipment if item.kind == "ElmLne" and item.there(moment)]
        with zipfile.ZipFile(path, "w") as target:
            for code, uri, body in (
                    ("EQ", "EquipmentCore", "".join('<cim:ACLineSegment rdf:ID="{}"/>'.format(i.values["cimRdfId"][0]) for i in lines)),
                    ("GL", "GeographicalLocation", '<cim:PositionPoint rdf:ID="_p"/>')):
                target.writestr(code + ".xml", '<rdf:RDF {}><md:FullModel rdf:about="urn:uuid:{}"><md:Model.profile>http://entsoe.eu/CIM/{}/3/1'
                                '</md:Model.profile></md:FullModel>{}</rdf:RDF>'.format(RDF, code, uri, body))
        return 0

    def GetNumberOfMessages(self):
        return 1

    def GetMessageSeverity(self, _index):
        return "Warning"

    def GetMessageDescription(self, _index):
        return "No substation"


class Case(Obj):
    def __init__(self, app):
        super().__init__("Case", "IntCase")
        self.app = app

    def AddCopy(self, _command, name):
        return self.CreateObject("ComGridtocim", name)

    def CreateObject(self, _kind, name):
        self.children.append(GridToCim(self.app))
        self.children[-1].loc_name = name
        return self.children[-1]


class App:
    def __init__(self):
        self.printed, self.transfer, self.assigned, self.export_code = [], {}, 0, 0
        self.active_shift, self.export_follows, self.clock = 0, True, Clock()
        self.equipment = [Equipment("Old", "ElmLne", self, until=STAGE), Equipment("New", "ElmLne", self, since=STAGE),
                          Equipment("Stays", "ElmLne", self), Equipment("Bus", "ElmTerm", self, GPSlat=50.0, GPSlon=8.0)]
        for number, item in enumerate(self.equipment):
            item.values["cimRdfId"] = ["_own{}".format(number)]
        self.project, self.case = Obj("Secret project", "IntPrj"), Case(self)
        self.scheme, self.command = Obj("V1", "IntScheme"), GridToCim(self)
        self.case.children = [self.command]
        self.export_writes_ids, self.resets = False, 0
        self.scheme.children = [Obj("Stage 1", "IntSstage", tAcTime=STAGE)]
        self.grid = Obj("Grid", "ElmNet", fictborder=0)
        self.PrintPlain = self.printed.append

    def GetActiveProject(self):
        return self.project

    def GetActiveStudyCase(self):
        return self.case

    def GetActiveNetworkVariations(self):
        return [self.scheme]

    def GetRecordingStage(self):
        return None

    def GetFromStudyCase(self, kind):
        return {"SetTime": self.clock, "ComLdf": types.SimpleNamespace(Execute=lambda: 0)}[kind]

    def GetCalcRelevantObjects(self, pattern, _out=1, _topo=0, hidden=0):
        kinds = {part.split(".")[1] for part in pattern.split(",")}
        if kinds == {"ElmNet"}:
            return [self.grid]
        return [item for item in self.equipment if item.kind in kinds and (hidden or item.there(self.clock.moment()))]

    def DefineTransferAttributes(self, kind, names):
        self.transfer[kind] = names.split(",")

    def ResetCalculation(self):
        self.resets += 1


@pytest.fixture
def app():
    return App()


def without_ids(app):
    for item in app.equipment:
        item.values["cimRdfId"] = []


def run(app, monkeypatch, tmp_path, **switches):
    """{question: (answer, evidence)} as printed."""
    monkeypatch.setitem(sys.modules, "powerfactory", types.SimpleNamespace(GetApplication=lambda: app))
    monkeypatch.setattr(Path, "home", lambda: tmp_path)
    monkeypatch.setattr(tempfile, "tempdir", str(tmp_path))
    text = SCRIPT.read_text(encoding="utf-8")
    for name, value in switches.items():
        assert "\n{} = {}".format(name, not value) in text
        text = text.replace("\n{} = {}".format(name, not value), "\n{} = {}".format(name, value))
    exec(compile(text, str(SCRIPT), "exec"), {"__name__": "__main__"})
    lines = app.printed[app.printed.index("ANSWERS") + 1:app.printed.index("SECONDS")]
    return {question: (found, evidence) for question, found, evidence in (line.split(None, 2) for line in lines)}


def test_every_question_is_answered_when_all_works(app, monkeypatch, tmp_path):
    answers = run(app, monkeypatch, tmp_path)
    assert {key: found for key, (found, _evidence) in answers.items()} == {
        "fast_way": "YES", "modified_filter": "YES", "ids_stable": "YES", "export_follows_study_time": "YES",
        "export_ids_match": "YES", "gl_profile": "YES", "bulk_read": "YES", "coordinates": "YES"}
    text = "\n".join(app.printed)
    assert "EquipmentCore, GeographicalLocation" in text and "ElmLne as ACLineSegment 2" in text and "ElmTerm not in the files 1" in text
    assert len(app.printed) < 70, "short enough to be copied"
    assert all("  {}: 1 grid(s)".format(label) in text for label in ("first", "last", "last_again"))


def test_nothing_is_left_behind(app, monkeypatch, tmp_path):
    ids = [list(item.values["cimRdfId"]) for item in app.equipment]
    run(app, monkeypatch, tmp_path)
    assert list(tmp_path.iterdir()) == [], "the network files are deleted"
    assert app.case.children == [app.command] and app.command.grids is None, "the export command of the user is untouched"
    assert [item.values["cimRdfId"] for item in app.equipment] == ids and app.assigned == 0
    assert app.resets == 1, "no results of another study time stay on the screen"
    assert not any("NOT DONE" in line for line in app.printed)


def test_all_is_put_back_when_one_thing_cannot_be(app, monkeypatch, tmp_path):
    monkeypatch.setattr(GridToCim, "Delete", lambda _self: 1)
    run(app, monkeypatch, tmp_path)
    assert [line.split()[:2] for line in app.printed if "NOT DONE" in line] == [["export", "command"]]
    assert list(tmp_path.iterdir()) == [] and app.clock.values["cDate"] == "20260101"


def test_the_files_stay_only_when_asked_for(app, monkeypatch, tmp_path):
    run(app, monkeypatch, tmp_path, KEEP_FILES=True)
    assert len(list(tmp_path.rglob("*.zip"))) == 3


def test_no_name_of_the_project_is_printed(app, monkeypatch, tmp_path):
    app.active_shift = -3600
    run(app, monkeypatch, tmp_path)
    text = "\n".join(app.printed)
    assert "ElmLne" in text and not [name for name in ("Secret", "Case", "V1", "Stage 1", "Net\\", "No substation") if name in text]


def test_names_are_printed_when_asked_for(app, monkeypatch, tmp_path):
    run(app, monkeypatch, tmp_path, SHOW_NAMES=True)
    text = "\n".join(app.printed)
    assert "Secret project" in text and "V1 / Stage 1" in text and "No substation" in text


def test_without_ids_nothing_is_exported_or_written(app, monkeypatch, tmp_path):
    without_ids(app)
    answers = run(app, monkeypatch, tmp_path)
    assert app.assigned == 0 and not any(item.values["cimRdfId"] for item in app.equipment)
    assert answers["export_ids_match"] == ("UNKNOWN", "not exported, 3 lines and transformers have no ID")


def test_ids_written_by_the_export_are_told(app, monkeypatch, tmp_path):
    app.export_writes_ids = True
    run(app, monkeypatch, tmp_path)
    assert any("CIM IDs" in line and "1 of 4 objects CHANGED" in line for line in app.printed)


def test_the_study_time_is_as_before_even_when_the_export_fails(app, monkeypatch, tmp_path):
    app.export_code = 1
    answers = run(app, monkeypatch, tmp_path)
    assert (app.clock.values["cDate"], app.clock.values["cTime"]) == ("20260101", "000000")
    assert answers["export_follows_study_time"][0] == "UNKNOWN"
    assert any("conversion failed" in line for line in app.printed)


def test_an_export_that_ignores_the_study_time_is_told(app, monkeypatch, tmp_path):
    app.export_follows = False
    assert run(app, monkeypatch, tmp_path)["export_follows_study_time"][0] == "NO"


def test_a_shifted_clock_of_isobjectactive_is_found(app, monkeypatch, tmp_path):
    app.active_shift = -3600
    found, evidence = run(app, monkeypatch, tmp_path)["fast_way"]
    assert found == "NO" and "at the stage" in evidence


def test_missing_ids_are_assigned_only_when_asked_for(app, monkeypatch, tmp_path):
    without_ids(app)
    answers = run(app, monkeypatch, tmp_path, ASSIGN_IDS=True)
    assert app.assigned == 1 and answers["export_ids_match"][0] == "YES"
    assert any("CIM IDs" in line and "4 of 4 objects CHANGED" in line for line in app.printed)


def test_without_a_dated_stage_the_time_questions_stay_open(app, monkeypatch, tmp_path):
    app.scheme.children[0].values["tAcTime"] = 0
    answers = run(app, monkeypatch, tmp_path)
    assert answers["fast_way"][0] == "UNKNOWN"
    assert answers["gl_profile"][0] == "YES", "one export is made all the same"


def test_a_failed_step_leaves_the_others_working(app, monkeypatch, tmp_path):
    monkeypatch.setattr(Equipment, "IsObjectActive", lambda *_args: 1 / 0)
    answers = run(app, monkeypatch, tmp_path)
    assert answers["fast_way"][0] == "UNKNOWN" and answers["coordinates"][0] == "YES" and answers["gl_profile"][0] == "YES"


def test_the_script_never_switches_a_variation():
    text = SCRIPT.read_text(encoding="utf-8")
    assert not [word for word in (".Activate(", ".Deactivate(", ".ApplyChanges(") if word in text]
