"""The script that creates demo variations, against a made-up PowerFactory with a ring of six buses and two chords."""

from __future__ import annotations

import sys
import time
import types
from pathlib import Path

import pytest

SCRIPT = Path(__file__).parents[1] / "powerfactory_tests" / "create_demo_variations.py"
BEGIN = int(time.mktime((2026, 1, 1, 0, 0, 0, 0, 0, -1)))
END = int(time.mktime((2026, 3, 1, 0, 0, 0, 0, 0, -1)))


class Obj:
    def __init__(self, app, name, kind, parent=None, **values):
        self.app, self.kind, self.parent, self.children, self.deleted = app, kind, parent, [], False
        self.__dict__["values"] = dict(values, loc_name=name)

    def __getattr__(self, name):
        if name in self.__dict__.get("values", {}):
            return self.values[name]
        raise AttributeError(name)

    def GetAttribute(self, name):
        return self.values[name]

    def SetAttribute(self, name, value):
        assert name not in self.app.refuse, "PowerFactory refuses " + name
        if name in ("cDate", "cTime") and not isinstance(value, str):
            raise TypeError("'int' object is not a 'string' object")
        self.values[name] = value

    modified = 0

    def IsObjectModifiedByVariation(self, added, deleted, changed):
        assert (added, deleted, changed) == (1, 1, 0)
        return self.modified

    def GetFullName(self):
        return (self.parent.GetFullName() + "\\" if self.parent else "") + self.loc_name + "." + self.kind

    def GetClassName(self):
        return self.kind

    def GetParent(self):
        return self.parent

    def GetContents(self, pattern="*", _recursive=0):
        name, _, kind = pattern.rpartition(".")
        return [item for item in self.children if kind in ("*", item.kind) and name in ("*", "", item.loc_name)]

    def CreateObject(self, kind, name):
        if kind.startswith("Elm"):
            assert self.app.recording is not None, "new equipment outside a stage changes the base network"
            self.app.recording.added.append(name)
        item = Obj(self.app, name, kind, self, outserv=0)
        self.children.append(item)
        if kind.startswith("Elm"):
            self.app.equipment.append(item)
        return item

    def Delete(self):
        self.parent.children.remove(self)
        self.deleted = True
        return 0

    def GetCubicle(self, side):
        names = ("bushv", "buslv") if self.kind == "ElmTr2" else ("bus1", "bus2")
        cubicle = self.values.get(names[side])
        return cubicle if cubicle is None or hasattr(cubicle, "cterm") and "cterm" in cubicle.values else \
            types.SimpleNamespace(cterm=cubicle.parent)


class Scheme(Obj):
    def NewStage(self, name, moment, activate):
        stage = Stage(self.app, name, "IntSstage", self, tAcTime=moment)
        stage.added, stage.changes = [], []
        self.children.append(stage)
        if activate:
            self.app.active.add(self)
            self.app.recording = stage
            self.app.clock.values.update(cDate="20260101", cTime="000001")
        return stage

    def Deactivate(self):
        self.app.active.discard(self)
        self.app.recording = None
        return 0


class Stage(Obj):
    def CreateStageObject(self, kind, item):
        self.changes.append((kind, item.loc_name))
        return object()

    def WriteValue(self, value, item, attribute):
        assert (value, attribute) == (1, "outserv")
        return 0

    def Activate(self, _query):
        self.app.recording = self
        self.app.clock.values.update(cDate="20000101", cTime="000001")
        return 0


class Folder(Obj):
    def CreateObject(self, kind, name):
        if kind != "IntScheme":
            return None     # the variations folder of PowerFactory takes no IntPrjfolder
        item = Scheme(self.app, name, kind, self)
        self.children.append(item)
        return item


class App:
    def __init__(self):
        self.printed, self.equipment, self.active, self.recording, self.refuse = [], [], set(), None, set()
        self.PrintPlain = self.printed.append
        self.project, self.case = Obj(self, "Copy", "IntPrj"), Obj(self, "Case", "IntCase")
        self.clock = Obj(self, "Time", "SetTime", cDate="20260115", cTime="120000")
        self.qds = Obj(self, "QDS", "ComStatsim", calcPeriod=4, startTime=BEGIN, endTime=END)
        self.schemes, self.outages = Folder(self, "Variations", "IntPrjfolder"), Folder(self, "Outages", "IntPrjfolder")
        self.grid = Obj(self, "Grid", "ElmNet")
        self.buses = [Obj(self, "Bus {}".format(i), "ElmTerm", self.grid, uknom=345.0, outserv=0, GPSlat=50.0 + i, GPSlon=8.0)
                      for i in range(1, 7)]
        kind = Obj(self, "Type", "TypLne")
        ends = [(1, 2), (2, 3), (3, 4), (4, 5), (5, 6), (1, 6), (1, 4), (2, 5), (3, 6)]
        self.lines = [self.line(a, b, kind) for a, b in ends]
        self.equipment = self.buses + self.lines
        self.equipment.append(Obj(self, "Tail", "ElmTerm", self.grid, uknom=345.0, outserv=0))
        self.tail = self.line(6, 7, kind)   # the only way to the last bus
        self.equipment.append(self.tail)

    def line(self, a, b, kind):
        buses = self.buses if b <= 6 else [*self.buses, self.equipment[-1]]
        ends = {name: types.SimpleNamespace(cterm=buses[i - 1], values={"cterm": 1}) for name, i in (("bus1", a), ("bus2", b))}
        return Obj(self, "Line {} - {}".format(a, b), "ElmLne", self.grid, outserv=0, typ_id=kind, dline=40.0, cpGrid=self.grid, **ends)

    def GetActiveProject(self):
        return self.project

    def GetActiveStudyCase(self):
        return self.case

    def GetFromStudyCase(self, kind):
        return {"SetTime": self.clock, "ComStatsim": self.qds}[kind]

    def GetProjectFolder(self, kind):
        return {"scheme": self.schemes, "outage": self.outages}[kind]

    def GetActiveNetworkVariations(self):
        return list(self.active)

    def GetRecordingStage(self):
        return self.recording

    def GetCalcRelevantObjects(self, pattern, *_more):
        kinds = {part.split(".")[1] for part in pattern.split(",")}
        return [item for item in self.equipment if item.kind in kinds]


@pytest.fixture
def app():
    return App()


def run(app, monkeypatch, allow=True):
    monkeypatch.setitem(sys.modules, "powerfactory", types.SimpleNamespace(GetApplication=lambda: app))
    text = SCRIPT.read_text(encoding="utf-8").replace("ALLOW_ACTIVATION = False", "ALLOW_ACTIVATION = {}".format(allow))
    exec(compile(text, str(SCRIPT), "exec"), {"__name__": "__main__"})
    return {scheme.loc_name: scheme for scheme in app.schemes.children if scheme.loc_name.startswith("OA_DEMO")}


def test_the_five_kinds_of_change_lie_in_order_inside_the_simulated_period(app, monkeypatch):
    made = run(app, monkeypatch)
    assert list(made) == ["OA_DEMO_1 parallel line", "OA_DEMO_2 new substation", "OA_DEMO_3 temporary line",
                          "OA_DEMO_4 decommissioning", "OA_DEMO_5 out of service"]
    times = [stage.tAcTime for scheme in made.values() for stage in scheme.children]
    assert times[0] > BEGIN and max(times) < END and all(moment % 3600 == BEGIN % 3600 for moment in times)
    parallel, station, temporary, gone, out = made.values()
    assert len(parallel.children[0].added) == 1
    assert len(station.children[0].added) == 4, "a bus, two lines and a load"
    assert [kind for kind, _name in station.children[0].changes] == [1], "the line through the new substation is replaced"
    first, second = temporary.children
    assert first.added == [name for _kind, name in second.changes] and second.tAcTime > first.tAcTime
    assert [kind for kind, _name in gone.children[0].changes] == [1]
    assert [kind for kind, _name in out.children[0].changes] == [2]


def test_new_lines_are_connected_and_the_halves_add_up(app, monkeypatch):
    run(app, monkeypatch)
    new = {item.loc_name: item for item in app.equipment if item.loc_name.startswith("OA_DEMO")}
    halves = [item for name, item in new.items() if "new substation" in name and item.kind == "ElmLne"]
    assert sum(item.dline for item in halves) == 40.0
    [bus] = [item for item in new.values() if item.kind == "ElmTerm"]
    assert all(bus in [item.GetCubicle(side).cterm for side in (0, 1)] for item in halves)
    assert bus.uknom == 345.0 and 50.0 < bus.GPSlat < 57.0


def test_no_line_is_used_twice_and_the_only_way_to_a_bus_stays(app, monkeypatch):
    made = run(app, monkeypatch)
    names = [name for scheme in made.values() for stage in scheme.children for _kind, name in stage.changes]
    assert len(names) == len(set(names)) and app.tail.loc_name not in names


def test_a_line_with_a_planned_outage_is_left_alone(app, monkeypatch):
    for line in app.lines[:5]:
        outage = Obj(app, "Outage", "IntPlannedout", app.outages, components=[line])
        app.outages.children.append(outage)
    made = run(app, monkeypatch)
    names = {name for scheme in made.values() for stage in scheme.children for _kind, name in stage.changes}
    assert not names & {line.loc_name for line in app.lines[:5]}


def test_a_line_another_variation_adds_or_deletes_is_left_alone(app, monkeypatch):
    for line in app.lines[:5]:
        line.modified = 1
    made = run(app, monkeypatch)
    names = {name for scheme in made.values() for stage in scheme.children for _kind, name in stage.changes}
    assert names and not names & {line.loc_name for line in app.lines[:5]}


def test_without_permission_nothing_is_activated_and_nothing_added(app, monkeypatch):
    before = len(app.equipment)
    made = run(app, monkeypatch, allow=False)
    assert list(made) == ["OA_DEMO_4 decommissioning", "OA_DEMO_5 out of service"]
    assert len(app.equipment) == before and not app.active
    assert any("ALLOW_ACTIVATION" in line for line in app.printed)


def test_everything_is_as_before_afterwards(app, monkeypatch):
    earlier = Scheme(app, "Own", "IntScheme", app.schemes)
    stage = earlier.NewStage("Own stage", 0, 1)
    app.clock.values.update(cDate="20260115", cTime="120000")
    run(app, monkeypatch)
    assert app.active == {earlier} and app.recording is stage
    assert (app.clock.cDate, app.clock.cTime) == ("20260115", "120000")


def test_a_variation_that_could_not_be_finished_is_removed(app, monkeypatch):
    app.refuse = {"uknom"}
    made = run(app, monkeypatch)
    assert "OA_DEMO_2 new substation" not in made and "OA_DEMO_3 temporary line" in made
    assert any("FAILED" in line and "new substation" in line for line in app.printed)
    assert not app.active and (app.clock.cDate, app.clock.cTime) == ("20260115", "120000")


def test_a_second_run_creates_nothing_twice(app, monkeypatch):
    first = list(run(app, monkeypatch))
    app.equipment = [item for item in app.equipment if not item.loc_name.startswith("OA_DEMO")]  # hidden again
    assert list(run(app, monkeypatch)) == first
    assert sum("exists" in line for line in app.printed) == 5
