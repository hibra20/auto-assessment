"""The script that creates test variations, against a made-up PowerFactory: it writes stages and switches nothing."""

from __future__ import annotations

import sys
import time
import types
from pathlib import Path

SCRIPT = Path(__file__).parents[1] / "powerfactory_tests" / "create_test_variations.py"


class Obj:
    def __init__(self, name, kind="Obj"):
        self.loc_name, self.kind, self.children = name, kind, []
        self.date, self.changes = None, []

    def GetFullName(self):
        return self.loc_name + "." + self.kind

    def GetContents(self, pattern):
        name, kind = pattern.split(".")
        return [item for item in self.children if item.kind == kind and name in ("*", item.loc_name)]

    def CreateObject(self, kind, name):
        self.children.append(Obj(name, kind))
        return self.children[-1]

    # A variation has no method that would activate it: calling one fails the test.
    def NewStage(self, name, date, activate):
        assert activate == 0
        stage = self.CreateObject("IntSstage", name)
        stage.date = date
        return stage

    def CreateStageObject(self, kind, line):
        self.changes.append((kind, line.loc_name))
        return object()

    def WriteValue(self, value, line, attribute):
        assert (value, attribute) == (1, "outserv")
        return 0


class Line(Obj):
    def GetAttribute(self, _name):
        return 0

    def GetCubicle(self, _side):
        return types.SimpleNamespace(cterm=types.SimpleNamespace(GetConnectedElements=lambda: [1, 2, 3]))


def run(monkeypatch, project_name):
    root, printed = Obj("Variations", "IntPrjfolder"), []
    lines = [Line("L{}".format(number), "ElmLne") for number in range(10)]
    app = types.SimpleNamespace(
        PrintPlain=printed.append, GetActiveProject=lambda: Obj("Grid", "IntPrj"), GetActiveStudyCase=object,
        GetCalcRelevantObjects=lambda _kind: lines, GetProjectFolder=lambda _kind: root,
        GetActiveNetworkVariations=lambda: [])
    monkeypatch.setitem(sys.modules, "powerfactory", types.SimpleNamespace(GetApplication=lambda: app))
    text = SCRIPT.read_text(encoding="utf-8").replace("PROJECT_NAME = ''", "PROJECT_NAME = {!r}".format(project_name))
    exec(compile(text, str(SCRIPT), "exec"), {"__name__": "probe"})
    return root, printed


def test_nothing_is_created_without_the_name_of_the_project(monkeypatch):
    root, printed = run(monkeypatch, "Other")
    assert root.children == [] and "PROJECT_NAME = 'Grid'" in printed[0]


def test_the_variations_get_stages_in_2026_and_no_line_twice(monkeypatch):
    root, printed = run(monkeypatch, "Grid")
    [folder] = root.children
    stages = [scheme.children[0] for scheme in folder.children]
    assert [scheme.loc_name for scheme in folder.children] == ["OA_TEST_01", "OA_TEST_02", "OA_TEST_03"]
    assert all(time.localtime(stage.date).tm_year == 2026 for stage in stages)
    names = [name for stage in stages for _, name in stage.changes]
    assert names and len(names) == len(set(names))
    assert any("unchanged" in line for line in printed) and not any("FAILED" in line for line in printed)


def test_the_script_never_switches_a_variation():
    text = SCRIPT.read_text(encoding="utf-8")
    assert not [word for word in (".Activate(", ".Deactivate(") if word in text]
