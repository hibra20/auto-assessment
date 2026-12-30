"""Finding the planned outages of the project and describing what they switch."""

from __future__ import annotations

from ..config import (
    OUTAGE_CLASSES, OUTAGE_CONSIDERED, OUTAGE_END_ATTRIBUTES, OUTAGE_EQUIPMENT_ATTRIBUTES, OUTAGE_SKIPPED,
    OUTAGE_START_ATTRIBUTES, OWN_DATES_PREFIX)
from ..values import _format_pf_time, _key_discriminator, clip_text, finite_number, period_text
from ..runtime.errors import OutageAssessmentError
from ..runtime.logger import LOG_DETAILED, LOG_DIAGNOSTIC, WarningGroup
from .objects import (
    _as_objects, _set_scalar_attribute, class_name, describe_object_api, object_description, object_key, object_name,
    objects_in_folders, safe_attr)


def _first_attribute(obj, names):
    for name in names:
        value = safe_attr(obj, name)
        if value not in (None, "", []):
            return value
    return None


def _outage_parts(outage):
    """(actions, {key: object}) of an outage, read once: its children and the equipment that it and they name."""
    try:
        children = outage.GetContents("*", 1) or []
    except TypeError:
        try:
            children = outage.GetContents("*") or []
        except Exception:
            children = []
    except Exception:
        children = []
    actions = []
    related = {}
    for holder in [outage] + list(children):
        if holder is not outage:
            holder_class = class_name(holder)
            if holder_class.startswith(("Evt", "Sta", "Int")):
                actions.append("{} {}".format(holder_class, object_name(holder)).strip())
        for attribute in OUTAGE_EQUIPMENT_ATTRIBUTES:
            for item in _as_objects(safe_attr(holder, attribute)):
                if not isinstance(item, (str, int, float, bool)) and item is not outage:
                    related.setdefault(object_key(item), item)
    return actions, related


def _outage_details(outage, parts=None):
    """Collect display-only outage context without exposing full PF paths."""
    actions, related = parts or _outage_parts(outage)
    equipment = [(class_name(item), object_name(item)) for item in related.values()]
    equipment.sort(key=lambda entry: (entry[1].casefold(), entry[0]))
    equipment_names = ", ".join(name for _, name in equipment)
    equipment_types = ", ".join(sorted({kind for kind, _ in equipment if kind}))
    action_text = "; ".join(sorted(set(actions)))
    if not action_text:
        action_text = object_description(outage)
    start = _first_attribute(outage, OUTAGE_START_ATTRIBUTES)
    end = _first_attribute(outage, OUTAGE_END_ATTRIBUTES)
    return equipment_names, equipment_types, action_text, _format_pf_time(start), _format_pf_time(end)


def _find_project_outages(app, own=None):
    """Return unique planned outages from the operational-library folder.

    When the outage folder yields none, the other folders of the project are
    looked through, never its grids, study cases and results: loading the
    whole model can block PowerFactory for a long time.
    """
    folders = []
    getter = getattr(app, "GetProjectFolder", None)
    if callable(getter):
        for key in ("outage", "outages"):
            try:
                folders.extend(_as_objects(getter(key)))
            except Exception:
                pass
    found, queries = _outages_below(folders)
    if not found:
        try:
            project = _as_objects(app.GetActiveProject())
        except Exception:
            project = []
        for root in project:
            for outage_class in OUTAGE_CLASSES:
                try:
                    found += objects_in_folders(root, outage_class)
                    queries += 1
                except Exception:
                    pass
    if queries == 0:
        raise OutageAssessmentError(
            "Planned-outage discovery could not query the operational library "
            "or active project. No calculation was started.")
    unique = {}
    for outage in found:
        if class_name(outage) not in OUTAGE_CLASSES:
            continue
        if not object_name(outage).startswith(OWN_DATES_PREFIX):
            unique[object_key(outage)] = outage
        elif own is not None:
            own.append(outage)
    return sorted(unique.values(), key=lambda item: (
        object_name(item).casefold(), class_name(item), object_key(item)))


def _outages_below(roots):
    """(outages, successful queries) of a recursive search below each root."""
    found, queries = [], 0
    for root in roots:
        for outage_class in OUTAGE_CLASSES:
            pattern = "*.{}".format(outage_class)
            try:
                values = root.GetContents(pattern, 1) or []
                queries += 1
            except TypeError:
                try:
                    values = root.GetContents(pattern) or []
                    queries += 1
                except Exception:
                    values = []
            except Exception:
                values = []
            found.extend(values)
    return found, queries


BRANCH_CLASSES = ("ElmLne", "ElmTr2", "ElmTr3", "ElmCoup")


def _outage_record(outage):
    parts = _outage_parts(outage)
    equipment, equipment_type, actions, start, end = _outage_details(outage, parts)
    _, related = parts
    branches = [item for key, item in related.items() if class_name(item) in BRANCH_CLASSES]
    return {
        "branches": branches,
        "equipment_keys": [key for key, item in related.items() if class_name(item) in BRANCH_CLASSES],
        "component_keys": sorted(related),
        "key": object_key(outage),
        "originally_ignored": finite_number(safe_attr(outage, "outserv", 0)) == 1.0,
        "id": object_name(outage),
        "name": object_name(outage),
        "source_class": class_name(outage),
        "status": "PENDING",
        "skip_reason": "",
        "equipment_name": equipment,
        "equipment_type": equipment_type,
        "switching_actions": actions,
        "start_time": start,
        "end_time": end,
        "priority": finite_number(safe_attr(outage, "priority", 0)) or 0,
        "window": outage_window(outage),
        "_object": outage,
    }


def data_attributes_text(obj, limit=40):
    """'name=value' of the data attributes an object shows (dir(); GetAttributes fails on data objects)."""
    try:
        names = [name for name in dir(obj) if not name.startswith("_")]
    except Exception:
        return "not readable"
    parts = []
    for name in sorted(names):
        value = safe_attr(obj, name)
        if callable(value) or value is None:
            continue
        if class_name(value):
            shown = "'{}' ({})".format(object_name(value), class_name(value))
        elif isinstance(value, (list, tuple)):
            shown = "[{}]".format(", ".join(object_name(item) if class_name(item) else clip_text(str(item), 20)
                                            for item in value[:6]) + (", ..." if len(value) > 6 else ""))
        elif name.lower().endswith("time") and finite_number(value) is not None:
            shown = _format_pf_time(value)
        else:
            shown = clip_text(str(value), 40)
        parts.append("{}={}".format(name, shown))
    return "; ".join(parts[:limit]) + (" and {} more".format(len(parts) - limit) if len(parts) > limit else "")


def outage_contents_text(outage):
    """What an outage object holds below itself (switching and other actions), with their data, one line each."""
    try:
        children = list(outage.GetContents("*") or [])
    except Exception:
        children = []
    return ["{} '{}': {}".format(class_name(child), object_name(child), data_attributes_text(child, 20))
            for child in children]


SWITCH_CLASSES = ("ElmCoup", "StaSwitch")


def switch_states(app):
    """{key: (name, on_off)} of every calculation-relevant switch; {} when they cannot be read."""
    found = {}
    for kind in SWITCH_CLASSES:
        try:
            switches = list(app.GetCalcRelevantObjects("*." + kind) or [])
        except Exception:
            switches = []
        for switch in switches:
            state = finite_number(safe_attr(switch, "on_off"))
            if state is not None:
                found[object_key(switch)] = (object_name(switch), state)
    return found


def switch_changes_text(before, after):
    """The switches whose state differs between two snapshots, e.g. "CB1 closed -> open"."""
    word = {0.0: "open", 1.0: "closed"}
    changed = ["{} {} -> {}".format(name, word.get(state, state), word.get(after[key][1], after[key][1]))
               for key, (name, state) in sorted(before.items(), key=lambda entry: entry[1][0])
               if key in after and after[key][1] != state]
    return changed


def outage_window(outage):
    """The outage's (start, end) in epoch seconds, where PowerFactory has them."""
    start = finite_number(_first_attribute(outage, OUTAGE_START_ATTRIBUTES))
    end = finite_number(_first_attribute(outage, OUTAGE_END_ATTRIBUTES))
    return start, end


def window_overlaps_period(window, period):
    """True or False when both are readable, None when the answer is unknown."""
    start, end = window
    begin, finish = period
    if begin is None or finish is None:
        return None
    if start is None and end is None:
        return None
    if start is not None and start > finish:
        return False
    if end is not None and end < begin:
        return False
    return True


def classify_planned_outages(app, logger, period=(None, None)):
    """Which planned outages of the project overlap the period of the ComStatsim.

    Outage Assessment never applies an outage itself. PowerFactory does that during the
    calculation once PLANNED_OUTAGE_OPTION is set, driven by each outage's own
    time window. This pass only decides what to tell the reader, and whether an
    outage run is worth starting at all. An outage outside the period is not
    reported here: the cases are not known yet and the period usually follows
    them; a case outside a period that stays as set says so in its own plan.
    """
    own = []
    objects = _find_project_outages(app, own)
    for item in own:
        if finite_number(safe_attr(item, 'outserv', 1)) != 1.0:
            done = _set_scalar_attribute(item, 'outserv', 1)
            logger.write("OUTAGES", "'{}' (own dates of an earlier run) was not 'Ignored'; {}.".format(
                object_name(item), "it is now" if done else "set it to 'Ignored' by hand"), 3, "WARNING")
    records = [_outage_record(item) for item in objects]
    names = {}
    for record in records:
        names[record["name"]] = names.get(record["name"], 0) + 1
    for record in records:
        if names[record["name"]] > 1:
            record["id"] = "{} ({})".format(
                record["name"], _key_discriminator(object_key(record["_object"])))
    logger.write(
        "OUTAGES", "Found {} planned outage object(s).".format(len(records)), 3)
    candidates = []
    # One warning line per outage from the detailed level on; below, one line per kind with the names.
    grouped = WarningGroup(logger, "OUTAGES", 3)
    for index, record in enumerate(records, 1):
        outage = record["_object"]
        prefix = "Outage {}/{} '{}': ".format(index, len(records), record["name"])
        if finite_number(safe_attr(outage, "outserv", 0)) == 1.0:
            record["status"] = OUTAGE_SKIPPED
            record["skip_reason"] = "The planned outage is disabled in PowerFactory."
            grouped.add("disabled in PowerFactory", prefix + record["skip_reason"], record["name"])
            continue
        window = outage_window(outage)
        overlap = window_overlaps_period(window, period)
        if overlap is False:
            record["status"] = OUTAGE_SKIPPED
            record["outside_period"] = True
            record["skip_reason"] = (
                "Outage window {} to {} lies outside the simulated period "
                "{} to {}.".format(
                    _format_pf_time(window[0]), _format_pf_time(window[1]),
                    _format_pf_time(period[0]), _format_pf_time(period[1])))
            continue
        record["status"] = OUTAGE_CONSIDERED
        if overlap is True:
            record["skip_reason"] = ""
        else:
            record["skip_reason"] = (
                "The outage window could not be compared with the simulated "
                "period; PowerFactory decides whether it applies.")
            grouped.add("window not comparable with the simulated period, PowerFactory decides whether it applies",
                        prefix + record["skip_reason"], record["name"])
            logger.write("DIAGNOSTIC", prefix + describe_object_api(outage), 3, verbosity=LOG_DIAGNOSTIC)
        candidates.append(record)
    grouped.flush()
    logger.table(
        ("#", "Planned outage", "Class", "Status", "Window", "Equipment"),
        [(number, record["name"], record["source_class"], "-" if record.get("outside_period") else record["status"],
          period_text(record["start_time"], record["end_time"]) or "unknown",
          clip_text(record["equipment_name"] or "none listed", 60))
         for number, record in enumerate(records, 1)], verbosity=LOG_DETAILED)
    logger.detail("Where each outage object is stored (project path):", verbosity=LOG_DIAGNOSTIC)
    logger.table(
        ("#", "Planned outage", "Location"),
        [(number, record["name"], object_key(record["_object"]))
         for number, record in enumerate(records, 1)], verbosity=LOG_DIAGNOSTIC)
    logger.detail("What each outage object holds (its data and the actions below it):", verbosity=LOG_DIAGNOSTIC)
    for number, record in enumerate(records, 1):
        logger.detail("{} {}: {}".format(number, record["name"], data_attributes_text(record["_object"])), verbosity=LOG_DIAGNOSTIC)
        contents = outage_contents_text(record["_object"])
        for line in contents:
            logger.detail("    below it: " + line, verbosity=LOG_DIAGNOSTIC)
        if not contents:
            logger.detail("    below it: nothing (no own switching actions; PowerFactory isolates the components itself)", verbosity=LOG_DIAGNOSTIC)
    return records, candidates
