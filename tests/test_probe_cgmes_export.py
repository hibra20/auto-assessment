"""The CGMES probe against a made-up PowerFactory with one dated stage that adds a line and removes another."""

from __future__ import annotations

import json
import sys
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
        super().__init__("Time", "SetTime", cDate=20260101, cTime=0)

    def moment(self):
        return time.mktime(time.strptime("{:08d}{:06d}".format(self.values["cDate"], self.values["cTime"]), "%Y%m%d%H%M%S"))


class GridToCim(Obj):
    def __init__(self, app):
        super().__init__("To CIM", "ComGridtocim", profile=1)
        self.app, self.grids = app, None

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


class App:
    def __init__(self):
        self.printed, self.transfer, self.assigned, self.export_code = [], {}, 0, 0
        self.active_shift, self.export_follows, self.clock = 0, True, Clock()
        self.equipment = [Equipment("Old", "ElmLne", self, until=STAGE), Equipment("New", "ElmLne", self, since=STAGE),
                          Equipment("Stays", "ElmLne", self), Equipment("Bus", "ElmTerm", self, GPSlat=50.0, GPSlon=8.0)]
        self.project, self.case = Obj("Copy", "IntPrj"), Obj("Case", "IntCase")
        self.scheme, self.command = Obj("V1", "IntScheme"), GridToCim(self)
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
        return {"SetTime": self.clock, "ComGridtocim": self.command, "ComCimdbexp": Obj("Export", "ComCimdbexp", fileName=""),
                "ComLdf": types.SimpleNamespace(Execute=lambda: 0)}[kind]

    def GetCalcRelevantObjects(self, pattern, _out=1, _topo=0, hidden=0):
        kinds = {part.split(".")[1] for part in pattern.split(",")}
        if kinds == {"ElmNet"}:
            return [self.grid]
        return [item for item in self.equipment if item.kind in kinds and (hidden or item.there(self.clock.moment()))]

    def DefineTransferAttributes(self, kind, names):
        self.transfer[kind] = names.split(",")

    def GetAvailableAttributesAsJson(self, *_args):
        return json.dumps({"attributes": [{"name": "e:profile", "instances": [{"description": "Profile selection"}]}]})


@pytest.fixture
def app():
    return App()


def run(app, monkeypatch, tmp_path, project="Copy"):
    monkeypatch.setitem(sys.modules, "powerfactory", types.SimpleNamespace(GetApplication=lambda: app))
    monkeypatch.setattr(Path, "home", lambda: tmp_path)
    text = SCRIPT.read_text(encoding="utf-8").replace('PROJECT_NAME = ""', "PROJECT_NAME = {!r}".format(project))
    exec(compile(text, str(SCRIPT), "exec"), {"__name__": "__main__"})
    found = list(tmp_path.rglob("result.json"))
    return json.loads(found[0].read_text(encoding="utf-8")) if found else None


def test_nothing_is_written_without_the_name_of_the_project(app, monkeypatch, tmp_path):
    assert run(app, monkeypatch, tmp_path, "Other") is None
    assert app.assigned == 0 and not list(tmp_path.rglob("*.zip"))
    assert any("PROJECT_NAME = 'Copy'" in line for line in app.printed)


def test_every_question_is_answered_when_all_works(app, monkeypatch, tmp_path):
    result = run(app, monkeypatch, tmp_path)
    assert {key: answer["answer"] for key, answer in result["answers"].items()} == {
        "fast_way": "YES", "modified_filter": "YES", "ids_stable": "YES", "export_follows_study_time": "YES",
        "export_ids_match": "YES", "gl_profile": "YES", "bulk_read": "YES", "coordinates": "YES"}
    assert set(result["exports"]["first"]["profiles"]) == {"EquipmentCore", "GeographicalLocation"}
    assert len(list(tmp_path.rglob("*.zip"))) == 3, "first state, last state, last state again"


def test_the_study_time_is_as_before_even_when_the_export_fails(app, monkeypatch, tmp_path):
    app.export_code = 1
    result = run(app, monkeypatch, tmp_path)
    assert (app.clock.values["cDate"], app.clock.values["cTime"]) == (20260101, 0)
    assert result["answers"]["export_follows_study_time"]["answer"] == "UNKNOWN"
    assert any("conversion failed" in line for line in app.printed)


def test_an_export_that_ignores_the_study_time_is_told(app, monkeypatch, tmp_path):
    app.export_follows = False
    assert run(app, monkeypatch, tmp_path)["answers"]["export_follows_study_time"]["answer"] == "NO"


def test_a_shifted_clock_of_isobjectactive_is_found(app, monkeypatch, tmp_path):
    app.active_shift = -3600
    answer = run(app, monkeypatch, tmp_path)["answers"]["fast_way"]
    assert answer["answer"] == "NO" and "at the stage" in answer["evidence"]


def test_existing_ids_are_kept_and_only_missing_ones_assigned(app, monkeypatch, tmp_path):
    for number, item in enumerate(app.equipment):
        item.values["cimRdfId"] = ["_own{}".format(number)]
    run(app, monkeypatch, tmp_path)
    assert app.assigned == 0


def test_without_a_dated_stage_the_time_questions_stay_open(app, monkeypatch, tmp_path):
    app.scheme.children[0].values["tAcTime"] = 0
    result = run(app, monkeypatch, tmp_path)
    assert result["answers"]["fast_way"]["answer"] == "UNKNOWN"
    assert result["answers"]["gl_profile"]["answer"] == "YES", "one export is made all the same"


def test_the_script_never_switches_a_variation():
    text = SCRIPT.read_text(encoding="utf-8")
    assert not [word for word in (".Activate(", ".Deactivate(", ".ApplyChanges(") if word in text]
