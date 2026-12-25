"""Choosing the network variations of a run: reading them with their folders, leaving some out, putting them back.

Synthetic data only; no PowerFactory.
"""

from __future__ import annotations

import pytest

from outage_assessment.gui.editor import CaseEditor
from outage_assessment.pf import restore as pf_restore
from outage_assessment.planning import case_config, topology as planning_topology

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
    def __init__(self, name, parent, active=True, stuck=False):
        super().__init__(name, "IntScheme", parent)
        self.active, self.stuck = active, stuck

    def IsActive(self):
        return int(self.active)

    def Activate(self):
        self.active = True
        return 0

    def Deactivate(self):
        if not self.stuck:
            self.active = False
        return int(self.stuck)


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
    found = planning_topology.read_variations(App(Scheme("New line", sub), Scheme("Old", top, active=False)))
    assert [(row["folder"], row["name"], row["active"]) for row in found] == [
        ("", "Old", False), ("Extension/2027", "New line", True)]


def test_a_deactivated_variation_is_active_again_at_the_end():
    scheme = Scheme("V", folders()[0])
    guard = pf_restore.StateGuard()
    assert guard.deactivate(scheme, "network variation 'V'") and not scheme.active
    assert guard.restore() == [] and scheme.active


def test_a_variation_powerfactory_keeps_active_is_reported():
    scheme = Scheme("V", folders()[0], stuck=True)
    guard = pf_restore.StateGuard()
    assert not guard.deactivate(scheme, "network variation 'V'")
    assert guard.restore() == [] and scheme.active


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


def test_a_left_out_variation_disappears_from_the_timeline_and_is_saved():
    found = editor()
    found.set_variation_used(["kv"], False)
    assert found.config["ignored_variations"] == ["kv"] and len(found.timeline("C1")[0]) == 1
    assert "1 left out" in found.variation_summary()
    assert case_config.validate_case_config(found.config) == []
    found.set_variation_used(["kv"], True)
    assert found.config["ignored_variations"] == []


@pytest.mark.parametrize("wrong", ["kv", [1], [""]])
def test_a_damaged_selection_is_refused(wrong):
    config = dict(case_config.empty_case_config("P"), ignored_variations=wrong)
    assert case_config.validate_case_config(config) == ["ignored_variations must be a list of variation paths"]
