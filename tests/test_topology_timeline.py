from outage_assessment.planning import topology as planning_topology

DAY = 86400.0


def outage(key, start, end, part):
    return {"key": key, "name": key, "equipment_name": part, "component_keys": [part],
            "window": (start * DAY, end * DAY)}


def test_every_change_is_counted_and_equal_states_share_a_letter():
    found = planning_topology.topology_timeline([outage("o1", 1, 5, "L1"), outage("o2", 2, 3, "L2")])
    assert [segment["state"] for segment in found["segments"]] == ["A", "B", "C", "B", "A"]
    assert (found["changes"], found["states"]) == (4, 3)


def test_two_outages_of_the_same_equipment_are_one_state():
    found = planning_topology.topology_timeline([outage("o1", 1, 2, "L1"), outage("o2", 2, 3, "L1")])
    assert [segment["state"] for segment in found["segments"]] == ["A", "B", "A"]


def test_a_stage_changes_the_state_and_an_inactive_one_does_not():
    records = [outage("o1", 1, 2, "L1"), outage("o2", 5, 6, "L1")]
    stage = {"name": "S", "variation": "V", "time": 3 * DAY, "active": True}
    with_stage = planning_topology.topology_timeline(records, [stage])
    assert [segment["state"] for segment in with_stage["segments"]] == ["A", "B", "A", "C", "D", "C"]
    assert "network variation: V/S now in force" in planning_topology.topology_segment_text(with_stage["segments"], 3)
    assert planning_topology.topology_timeline(records, [dict(stage, active=False)])["changes"] == 4


def test_without_a_window_there_is_nothing_to_show():
    assert planning_topology.topology_timeline([{"key": "o", "window": (None, None)}]) == {"segments": [], "changes": 0, "states": 0}


def test_every_change_names_its_cause():
    records = [outage("o1", 1, 4, "L1")]
    stage = {"name": "S", "variation": "V", "time": 2 * DAY, "active": True}
    found = planning_topology.topology_timeline(records, [stage])
    changes = planning_topology.topology_changes(found["segments"])
    assert [(moment, cause) for moment, cause, _ in changes] == [(DAY, "Outage"), (2 * DAY, "Variation"), (4 * DAY, "Outage")]
    assert changes[1][2] == "variation: V/S"
