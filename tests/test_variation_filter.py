"""Choosing the network variations of a run: reading them with their folders, ignoring some in the topology.

Synthetic data only; no PowerFactory.
"""

from __future__ import annotations

import importlib.util
import re
from pathlib import Path

import pytest

from outage_assessment.core import network_states
from outage_assessment.gui.editor import CaseEditor
from outage_assessment.pf import outages as pf_outages
from outage_assessment.planning import case_config, scope as planning_scope, topology as planning_topology

HOUR = 3600.0
BEGIN = 1_800_000_000.0


class Node:
    def __init__(self, name, kind, parent=None):
        self.loc_name, self.kind, self.parent = name, kind, parent

    def GetClassName(self):
        return self.kind

    def GetParent(self):
        return self.parent

    def GetFullName(self):
        return (self.parent.GetFullName() if self.parent else "") + "\\" + self.loc_name + "." + self.kind


class Scheme(Node):
    """A variation; it has no method that would switch it."""

    def __init__(self, name, parent, active=True):
        super().__init__(name, "IntScheme", parent)
        self.active = active


class App:
    def __init__(self, *schemes):
        self.schemes = schemes

    def GetActiveProject(self):
        schemes = self.schemes
        return type("Project", (), {"GetContents": lambda self, *_a: list(schemes)})()

    def GetActiveNetworkVariations(self):
        return [item for item in self.schemes if item.active]


def folders():
    project = Node("P", "IntPrj")
    top = Node("Variations", "IntPrjfolder", Node("Network Model", "IntPrjfolder", project))
    sub = Node("2027", "IntPrjfolder", Node("Extension", "IntPrjfolder", top))
    return top, sub


def test_variations_are_read_with_their_folder_below_the_variation_folder():
    top, sub = folders()
    found = planning_topology.read_network_variations(App(Scheme("New line", sub), Scheme("Old", top, active=False)))[0]
    assert [(row["folder"], row["name"], row["active"]) for row in found] == [
        ("", "Old", False), ("Extension/2027", "New line", True)]


class Folder(Node):
    """Finds only what lies directly in it; a recursive search of the project blocked PowerFactory."""

    def __init__(self, name, kind, parent=None):
        super().__init__(name, kind, parent)
        self.children = []
        if parent is not None:
            parent.children.append(self)

    def GetContents(self, pattern, recursive=0):
        assert not recursive, "no search through the whole model"
        assert self.kind not in ("ElmNet", "IntCase"), "grids and study cases are not searched"
        return [child for child in self.children if pattern in ("*", "*." + child.kind)]


@pytest.mark.parametrize("known", [True, False])
def test_variations_and_stages_are_found_without_searching_the_whole_model(known):
    project = Folder("P", "IntPrj")
    model = Folder("Network Model", "IntPrjfolder", project)
    Folder("Study", "IntCase", project)
    Folder("Grid", "ElmNet", Folder("Network Data", "IntPrjfolder", model))
    top = Folder("Variations", "IntPrjfolder", model)
    old, new = Folder("Old", "IntScheme", top), Folder("New", "IntScheme", Folder("2027", "IntPrjfolder", top))
    Folder("S1", "IntSstage", old).tAcTime = BEGIN
    Folder("S2", "IntSstage", new).tAcTime = BEGIN + HOUR

    class Project:
        def GetActiveProject(self):
            return project

        def GetProjectFolder(self, key, create=1):
            assert not create, "reading creates no folder"
            return top if known and key == "scheme" else None

        def GetActiveNetworkVariations(self):
            return [new]
    assert [(row["folder"], row["name"], row["active"]) for row in planning_topology.read_network_variations(Project())[0]] == [
        ("", "Old", False), ("2027", "New", True)]
    assert [(row["variation"], row["name"], row["active"]) for row in planning_topology.read_network_variations(Project())[1]] == [
        ("Old", "S1", False), ("New", "S2", True)]


@pytest.mark.parametrize("kind", ["IntPrjfolder", "IntFolder", "IntAnyOtherFolder"])
def test_variations_keep_their_folders_whatever_class_the_folders_have(kind):
    top = Folder("Variations", "IntPrjfolder")
    north = Folder("2027/28", kind, Folder("Extension", kind, top))
    direct, nested = Folder("Direct", "IntScheme", top), Folder("New line", "IntScheme", north)

    class Project:
        def GetProjectFolder(self, _key, _create=1):
            return top

        def GetActiveNetworkVariations(self):
            return [nested, direct]
    assert [(row["folders"], row["name"]) for row in planning_topology.read_network_variations(Project())[0]] == [
        ([], "Direct"), (["Extension", "2027/28"], "New line")]


def test_every_folder_and_variation_is_asked_only_once():
    asked = []

    class Counted(Folder):
        def GetContents(self, pattern, recursive=0):
            asked.append((self.loc_name, pattern))
            return super().GetContents(pattern, recursive)
    top = Counted("Variations", "IntPrjfolder")
    for number in range(3):
        folder = Counted("F{}".format(number), "IntPrjfolder", top)
        for name in "AB":
            Counted("S", "IntSstage", Counted(name + str(number), "IntScheme", folder)).tAcTime = BEGIN
    calls = []

    class Project:
        def GetProjectFolder(self, _key, _create=1):
            return top

        def GetActiveNetworkVariations(self):
            calls.append(1)
            return []
    variations, stages = planning_topology.read_network_variations(Project())
    assert (len(variations), len(stages), len(calls)) == (6, 6, 1)
    assert len(asked) == len(set(asked)) == 1 + 3 + 6, "the variation folder, its folders, the stages of each variation"


def test_the_grids_are_looked_for_outside_the_variations_and_diagrams():
    data = Folder("Network Data", "IntPrjfolder")
    Folder("Old grid", "ElmNet", Folder("Region", "IntPrjfolder", data))

    class Closed(Folder):
        def GetContents(self, pattern, recursive=0):
            raise AssertionError("holds no grid")
    shut = {"scheme": Closed("Variations", "IntPrjfolder", data), "dia": Closed("Diagrams", "IntPrjfolder", data)}

    class Project:
        def GetCalcRelevantObjects(self, _pattern):
            return []

        def GetProjectFolder(self, key, _create=1):
            return shut.get(key, data)
    assert planning_scope.project_grids(Project()) == [("Old grid", False)]


def test_outages_outside_their_folder_are_found_without_searching_the_whole_model():
    project = Folder("P", "IntPrj")
    Folder("Study", "IntCase", project)
    Folder("Grid", "ElmNet", project)
    outage = Folder("FS 1", "IntPlannedout", Folder("Elsewhere", "IntPrjfolder", Folder("Library", "IntPrjfolder", project)))

    class Project:
        def GetActiveProject(self):
            return project

        def GetProjectFolder(self, _key):
            return None
    assert pf_outages._find_project_outages(Project()) == [outage]


def test_no_module_searches_the_whole_project():
    for path in Path(planning_topology.__file__).parents[1].rglob("*.py"):
        text = path.read_text(encoding="utf-8")
        assert not re.search(r"(GetActiveProject\(\)|\bproject)\.GetContents\([^)]*,\s*1\)", text), path.name


def editor(**config):
    stages = [{"name": "S", "variation": "V", "variation_key": "kv", "time": BEGIN + HOUR, "active": True}]
    record = {"key": "o1", "id": "o1", "name": "FS 1", "window": (BEGIN, BEGIN + 4 * HOUR), "component_keys": ["L1"],
              "equipment_name": "L1"}
    saved = dict(case_config.empty_case_config("P"), cases=[{"id": "C1", "name": "C1", "outages": ["o1"]}], **config)
    variations = [{"key": "kv", "name": "V", "folder": "", "active": True}]
    return CaseEditor([record], saved, (None, None), stages=stages, variations=variations)


def test_the_case_timeline_shows_a_variation_beside_the_outages():
    items, overlaps = editor().timeline("C1")
    assert [(name, start, end, kind) for name, start, end, kind in items][1] == (
        "V/S", BEGIN + HOUR, BEGIN + 4 * HOUR, "variation")
    assert overlaps == []


def test_an_ignored_variation_disappears_from_the_timeline_and_is_saved():
    found = editor()
    found.set_variation_used(["kv"], False)
    assert found.config["ignored_variations"] == ["kv"] and len(found.timeline("C1")[0]) == 1
    assert "1 ignored" in found.variation_summary()
    assert case_config.validate_case_config(found.config) == []
    found.set_variation_used(["kv"], True)
    assert found.config["ignored_variations"] == []


@pytest.mark.parametrize("wrong", ["kv", [1], [""]])
def test_a_damaged_selection_is_refused(wrong):
    config = dict(case_config.empty_case_config("P"), ignored_variations=wrong)
    assert case_config.validate_case_config(config) == ["ignored_variations must be a list of variation paths"]


def test_an_ignored_variation_needs_no_other_study_time():
    stage = {"name": "S", "variation": "V", "variation_key": "kv", "time": BEGIN + HOUR, "active": True}
    assert network_states.moments_to_read([stage], BEGIN, BEGIN, BEGIN + 4 * HOUR) == (BEGIN, BEGIN + HOUR)
    ignored = planning_topology.set_aside_stages([stage], ["kv"])
    assert network_states.moments_to_read(ignored, BEGIN, BEGIN, BEGIN + 4 * HOUR) == ()


def test_main_qt_reads_the_project_without_searching_the_whole_model():
    path = Path(planning_topology.__file__).parents[2] / "main_qt.py"
    spec = importlib.util.spec_from_file_location("main_qt_search", path)
    main_qt = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(main_qt)
    project = Folder("P", "IntPrj")
    model = Folder("Network Model", "IntPrjfolder", project)
    Folder("Study", "IntCase", project)
    Folder("Grid", "ElmNet", Folder("Network Data", "IntPrjfolder", model))
    variation = Folder("New", "IntScheme", Folder("Variations", "IntPrjfolder", model))
    Folder("S1", "IntSstage", variation).tAcTime = BEGIN
    outage = Folder("FS 1", "IntPlannedout", Folder("Outages", "IntPrjfolder", project))

    class Project:
        def GetActiveProject(self):
            return project

        def GetProjectFolder(self, _key):
            return None

        def GetCalcRelevantObjects(self, _pattern):
            return []

        def GetActiveNetworkVariations(self):
            return [variation]
    assert main_qt.project_grids(Project()) == [("Grid", False)]
    assert [(row["variation"], row["name"], row["active"]) for row in main_qt.read_topology_stages(Project())] == [
        ("New", "S1", True)]
    assert main_qt._find_project_outages(Project()) == [outage]
