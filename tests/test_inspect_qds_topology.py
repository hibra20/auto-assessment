"""QDS topology probe against a synthetic PowerFactory API; no real project needed."""

import csv
import importlib.util
import json

import pytest

from _paths import tool

SCRIPT = tool("inspect_qds_topology.py")
if SCRIPT is None:
    pytest.skip("development tool powerfactory_tests/inspect_qds_topology.py is not part of this checkout",
                allow_module_level=True)
SPEC = importlib.util.spec_from_file_location("qds_topology_probe", SCRIPT)
probe = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(probe)

START = 1767225600.0
SECRET = "CB_Secret_Substation"

CATALOGUE = {
    ("ComStatsim", "e"): {"iopt_maint": "Planned Outages", "iopt_action": "Planned Outages: Processing Actions",
                          "iopt_rep": "Planned Outages: Output", "iopt_net": "Network representation",
                          "stepSize": "Step size"},
    ("ElmCoup", "e"): {"on_off": "Closed", "loc_name": "Name"},
    ("ElmCoup", "c"): {"c:on_off": "Switch state during calculation"},
    ("ElmLne", "e"): {"outserv": "Out of Service"},
    ("ElmLne", "m"): {"m:I1": "Current"},
}


class Obj:
    def __init__(self, name, kind, parent=None, **values):
        self.loc_name, self.kind, self.parent = name, kind, parent
        self.children = []
        self.__dict__.update(values)
        if parent is not None:
            parent.children.append(self)

    def GetClassName(self):
        return self.kind

    def GetFullName(self):
        return (self.parent.GetFullName() + "\\" if self.parent else "\\") + self.loc_name + "." + self.kind

    def GetContents(self, pattern="*", recursive=0):
        found = []
        for child in self.children:
            if pattern == "*" or child.kind == pattern.split(".")[-1]:
                found.append(child)
            if recursive:
                found.extend(child.GetContents(pattern, 1))
        return found

    def GetAttribute(self, name):
        return getattr(self, name.split(":", 1)[-1])

    def SetAttribute(self, name, value):
        setattr(self, name.split(":", 1)[-1], value)
        return 0

    def GetAttributeDescription(self, name):
        return CATALOGUE.get((self.kind, "e"), {}).get(name.split(":", 1)[-1], "")

    def Delete(self):
        self.parent.children.remove(self)


class Monitor(Obj):
    def __init__(self, name, parent):
        super().__init__(name, "IntMon", parent, classnm="", vars=[])

    def AddVar(self, variable):
        self.vars = self.vars + [variable]


class Result(Obj):
    def __init__(self, name, parent):
        super().__init__(name, "ElmRes", parent)
        self.times, self.columns = [], []

    def CreateObject(self, kind, name):
        return Monitor(name, self) if kind == "IntMon" else None

    def Load(self):
        return None

    def Release(self):
        return None

    def GetNumberOfRows(self):
        return len(self.times)

    def GetNumberOfColumns(self):
        return len(self.columns)

    def GetVariable(self, col):
        return self.columns[col][1]

    def GetObject(self, col):
        return self.columns[col][0]

    def GetValue(self, row, col):
        return (0, self.times[row] if col == -1 else self.columns[col][2][row])


class Window:
    def __init__(self, lines):
        self.lines = list(lines)

    def GetContent(self):
        return list(self.lines)

    def Clear(self):
        self.lines = []


class Qds(Obj):
    def __init__(self, app, parent):
        super().__init__("Quasi-Dynamic Simulation", "ComStatsim", parent, iopt_maint=1, iopt_action=0, iopt_rep=0,
                         iopt_net=0, stepSize=1)
        self.app = app
        self.results = None
        self.seen_rep = None

    def Execute(self):
        """Writes two switch messages and records the variables its result object's IntMon select."""
        self.seen_rep = self.iopt_rep
        self.app.clock.cDate = "20991231"
        self.app.window.lines += ["Planned Outage '{}' applied".format(SECRET),
                                  "Switch '\\User\\Grid\\{}.ElmCoup' opened at 2026-01-01 02:00".format(SECRET),
                                  "Quasi-dynamic simulation finished"]
        result = self.results
        result.times = [START + hour * 3600.0 for hour in range(4)]
        result.columns = [(self.app.line, "c:loading", [50.0, 50.0, 0.0, 50.0])]
        for monitor in result.GetContents("*.IntMon"):
            for variable in monitor.vars:
                for switch in self.app.switches:
                    values = [1.0, 0.0, 0.0, 1.0] if switch is self.app.switches[0] else [1.0] * 4
                    result.columns.append((switch, variable, values))
        return 0


class App:
    def __init__(self, window=True):
        self.project = Obj("Project", "IntPrj")
        self.case = Obj("Study", "IntCase", self.project)
        self.grid = Obj("Grid", "ElmNet", self.project)
        self.line = Obj("L1", "ElmLne", self.grid)
        self.switches = [Obj(SECRET, "ElmCoup", self.grid, on_off=1), Obj("CB2", "ElmCoup", self.grid, on_off=0)]
        outages = Obj("Outages", "IntFolder", self.project)
        Obj("PO1", "IntPlannedout", outages, outserv=0)
        Obj("PO2", "IntPlannedout", outages, outserv=1)
        self.clock = Obj("Time", "SetTime", self.case, cDate="20260101", cTime="000000")
        self.qds = Qds(self, self.case)
        self.window = Window(["Load flow converged", "Switch '{}' closed".format(SECRET)]) if window else None
        self.messages = []

    def GetActiveStudyCase(self):
        return self.case

    def GetActiveProject(self):
        return self.project

    def GetInterfaceVersion(self):
        return 2

    def GetOutputWindow(self):
        if self.window is None:
            raise RuntimeError("no output window")
        return self.window

    def GetCalcRelevantObjects(self, pattern):
        return [switch for switch in self.switches if pattern.endswith(switch.kind)]

    def GetAvailableAttributesAsJson(self, kind, name, include, namespace, fields):
        records = CATALOGUE.get((kind, namespace), {})
        return json.dumps({"attributes": [{"name": key, "namespace": namespace,
                                           "instances": [{"description": text}]} for key, text in records.items()]})

    def PrintPlain(self, text):
        self.messages.append(text)


def run(app, tmp_path, monkeypatch, execute):
    monkeypatch.setattr(probe, "EXECUTE_QDS", execute)
    found = probe.main(app, output_directory=str(tmp_path))
    return found, next(tmp_path.iterdir())


def test_inspection_reads_options_window_and_variables_without_changes(tmp_path, monkeypatch):
    app = App()

    found, folder = run(app, tmp_path, monkeypatch, execute=False)

    text = "\n".join(app.messages)
    assert "OPTION ComStatsim.iopt_rep = 0 | Planned Outages: Output" in text
    assert "OPTION ComStatsim.iopt_maint = 1 | Planned Outages" in text and "iopt_net" not in text
    assert "Q1 planned outages in this QDS: ON" in text
    assert "Q2 output window readable via GetContent()" in text
    assert "SHAPE x1: Switch <name> closed" in text
    assert "VARIABLE ElmCoup c:on_off | Switch state during calculation" in text
    assert "VARIABLE ElmLne e:outserv | Out of Service" in text
    assert found["switch_candidates"] == [("ElmCoup", "e:on_off"), ("ElmCoup", "c:on_off")]
    assert "ElmCoup closed 1, ElmCoup open 1" in text
    assert "not ignored 1" in text and "IntPlannedout 2" in text
    assert found["status"] == "INSPECTED" and "END status=INSPECTED" in app.messages[-1]
    assert app.qds.iopt_rep == 0 and app.qds.results is None and app.clock.cDate == "20260101"
    assert SECRET not in text
    assert SECRET in (folder / "output_window_before.txt").read_text(encoding="utf-8")
    assert json.loads((folder / "findings.json").read_text(encoding="utf-8"))["status"] == "INSPECTED"


def test_execution_records_switch_states_and_restores_everything(tmp_path, monkeypatch):
    app = App()
    app.qds.results = Result("QDS results", app.case)

    found, folder = run(app, tmp_path, monkeypatch, execute=True)

    text = "\n".join(app.messages)
    assert app.qds.seen_rep == 1 and app.qds.iopt_rep == 0
    assert app.clock.cDate == "20260101"
    assert not app.qds.results.GetContents("*.IntMon")
    assert "Q4 IntMon ElmCoup class-wide | requested e:on_off, c:on_off | read back e:on_off, c:on_off" in text
    assert "Q4 output of the run: 3 lines, 2 about switching/outages" in text
    assert "SHAPE x1: Switch <name> opened at #" in text
    assert "ElmCoup c:on_off: 2 columns, 2 with values, 1 change between time steps, 2 changes in total" in text
    assert found["status"] == "EXECUTED" and found["run_output_relevant"] == 2
    with (folder / "switch_changes.csv").open(encoding="utf-8-sig", newline="") as stream:
        changes = list(csv.DictReader(stream))
    assert [(row["name"], row["variable"], row["from"], row["to"]) for row in changes] == [
        (SECRET, "e:on_off", "1.0", "0.0"), (SECRET, "e:on_off", "0.0", "1.0"),
        (SECRET, "c:on_off", "1.0", "0.0"), (SECRET, "c:on_off", "0.0", "1.0")]
    assert "RESTORE ComStatsim.iopt_rep: VERIFIED" in text and "RESTORE SetTime.cDate: VERIFIED" in text
    assert SECRET not in text


def test_unreadable_output_window_and_unbound_result_are_reported(tmp_path, monkeypatch):
    app = App(window=False)
    app.qds.results = None

    def execute_binds_own_result():
        app.qds.results = Result("PF own", app.case)
        return Qds.Execute(app.qds)

    app.qds.Execute = execute_binds_own_result
    # The fake QDS still writes its messages somewhere; the probe cannot read them.
    app.window = Window([])
    app.GetOutputWindow = lambda: (_ for _ in ()).throw(RuntimeError("none"))

    found, _ = run(app, tmp_path, monkeypatch, execute=True)

    text = "\n".join(app.messages)
    assert found["output_window"] == "unavailable"
    assert "ComStatsim.results is empty" in text
    assert "Q4 output of the run: output window not readable" in text
    assert "Q4 the result object records no switch column" in text
    assert found["status"] == "EXECUTED"
