"""Standalone ComPython probe: why is n-1 not calculated, how can it be made faster, what changes the topology?

Activate the project and study case in which n-1 should run, then run this whole file as a separate ComPython.
Send back the complete output window from BEGIN to END, including PowerFactory's own messages in between.

P0  Versions, and whether numpy and scipy can be imported.
P1  Contingency analyses that exist, and the options of ComSimoutage about method, screening and parallel
    computation with PowerFactory's own description and, for existing analyses, their values.
P2  CREATE_TEST: the steps Outage Assessment takes, one by one, on a temporary analysis "OA_probe_N1" with a few
    line contingencies: create, switch the time sweep on, create the outages, set their element.
P3  EXECUTE_TEST: runs that temporary analysis, first as a single calculation, then as a time sweep of
    SWEEP_STEPS hours from the current study time.
P4  Read only: everything in the project that changes the topology over time (planned outages, variations and
    their stages, outages, scenarios) with its time range.
P5  Topology fingerprint. The Python reference documents no ready-made one, so: attributes named like one, and
    the cost of building one from GetConnectedElements (switches and in-service state), now and at a study time
    inside a planned outage, to see whether the study time alone changes it.

The temporary analysis is deleted again and the study time is restored. Nothing else is changed. The output holds
counts, class and attribute names, PowerFactory's descriptions and times, no names of equipment or grids.
"""

CREATE_TEST = True
EXECUTE_TEST = True
CONTINGENCIES = 3
SWEEP_STEPS = 3

import hashlib
import json
import sys
import time
from datetime import datetime

PREFIX = "OA_probe_N1"
OPTION_WORDS = ("parallel", "paral", "linear", "method", "screen", "dc ", "critical", "recalc", "time sweep",
                "outage", "threshold")
TIME_ATTRIBUTES = ("starttime", "endtime", "tAcTime", "tFromAc", "tToAc", "validfrom", "validto")
TOPOLOGY_CLASSES = ("IntPlannedout", "IntOutage", "IntScheme", "IntSstage", "IntScenario", "IntScensched",
                    "SetCluster", "EvtSwitch", "EvtOutage", "ChaTime", "ChaVec")

APP = None


def emit(message):
    try:
        APP.PrintPlain(message)
    except Exception:
        print(message, flush=True)


def attempt(label, function, *args):
    """Run one step and report exactly what PowerFactory returned or raised."""
    started = time.monotonic()
    try:
        value = function(*args)
    except Exception as exc:
        emit("  {}: EXCEPTION {}: {}".format(label, type(exc).__name__, exc))
        return False, None
    emit("  {}: returned {} ({:.2f} s)".format(label, short(value), time.monotonic() - started))
    return True, value


def short(value):
    if value is None or isinstance(value, (bool, int, float)):
        return repr(value)
    if isinstance(value, str):
        return "text of {} characters".format(len(value))
    if isinstance(value, (list, tuple)):
        return "list of {}".format(len(value))
    try:
        return "object of class " + value.GetClassName()
    except Exception:
        return type(value).__name__


def read(obj, name):
    try:
        return True, obj.GetAttribute(name)
    except Exception:
        return False, None


def contents(obj, pattern, recursive=0):
    try:
        return list(obj.GetContents(pattern, recursive) or [])
    except Exception:
        return []


def calculation_relevant(pattern):
    try:
        return list(APP.GetCalcRelevantObjects(pattern) or [])
    except Exception:
        return []


def environment():
    emit("P0 environment")
    emit("  Python {}.{}".format(*sys.version_info[:2]))
    for module in ("numpy", "scipy", "scipy.sparse.linalg"):
        try:
            imported = __import__(module, fromlist=["x"])
            emit("  import {}: ok {}".format(module, getattr(imported, "__version__", "")))
        except Exception as exc:
            emit("  import {}: FAILED {}".format(module, type(exc).__name__))
    for kind in ("ElmLne", "ElmTr2", "ElmTr3", "ElmTerm", "ElmCoup", "StaSwitch", "ElmSym", "ElmGenstat", "ElmLod"):
        emit("  calculation relevant {}: {}".format(kind, len(calculation_relevant("*." + kind))))


def attribute_catalog(class_name):
    try:
        raw = APP.GetAvailableAttributesAsJson(class_name, "", 1, "e", "description,data_type,unit")
        found = {}
        for entry in json.loads(raw).get("attributes") or []:
            meaning = " | ".join(str(item.get("description") or "") for item in entry.get("instances") or [])
            found[str(entry.get("name"))] = " ".join(meaning.split())
        return found
    except Exception as exc:
        emit("  attribute catalog of {}: {}: {}".format(class_name, type(exc).__name__, exc))
        return {}


def existing_analyses(study_case):
    emit("P1 contingency analyses in the study case and their options")
    analyses = contents(study_case, "*.ComSimoutage")
    emit("  ComSimoutage objects: {}".format(len(analyses)))
    for number, command in enumerate(analyses, 1):
        emit("  analysis {}: {} contingencies (ComOutage)".format(number, len(contents(command, "*.ComOutage"))))
    catalog = attribute_catalog("ComSimoutage")
    emit("  attributes in the catalog: {}".format(len(catalog)))
    for name, meaning in sorted(catalog.items()):
        text = (name + " " + meaning).lower()
        if not any(word in text for word in OPTION_WORDS):
            continue
        values = []
        for command in analyses:
            found, value = read(command, name.split(":", 1)[-1])
            values.append(repr(value) if found and isinstance(value, (bool, int, float)) else
                          short(value) if found else "unreadable")
        emit("  OPTION {} = [{}]  {}".format(name, ", ".join(values), meaning))


def times(command, label):
    result = read(command, "p_rescnt")[1]
    if result is None:
        emit("  {}: p_rescnt is empty".format(label))
        return
    subs = contents(result, "*.ElmRes")
    emit("  {}: p_rescnt is {}, {} sub results".format(label, short(result), len(subs)))
    for sub in subs[:SWEEP_STEPS]:
        try:
            sub.Load()
            emit("    sub result: {} rows, {} columns".format(sub.GetNumberOfRows(), sub.GetNumberOfColumns()))
            sub.Release()
        except Exception as exc:
            emit("    sub result: {}: {}".format(type(exc).__name__, exc))


def contingency_test(study_case):
    emit("P2 create a temporary contingency analysis, step by step")
    if not CREATE_TEST:
        emit("  CREATE_TEST is off")
        return
    ok, command = attempt("CreateObject ComSimoutage", study_case.CreateObject, "ComSimoutage", PREFIX)
    if not ok or command is None:
        emit("  trying GetFromStudyCase (returns the existing command, nothing is deleted afterwards)")
        attempt("GetFromStudyCase ComSimoutage", APP.GetFromStudyCase, "ComSimoutage")
        return
    try:
        for name in ("iEnableTS", "isPlannedOutages"):
            found, value = read(command, name)
            emit("  {} before: {}".format(name, repr(value) if found else "unreadable"))
        attempt("set iEnableTS = 0", command.SetAttribute, "iEnableTS", 0)
        attempt("set isPlannedOutages = 0", command.SetAttribute, "isPlannedOutages", 0)
        lines = [line for line in calculation_relevant("*.ElmLne") if read(line, "outserv")[1] in (0, False)]
        made = 0
        for number, line in enumerate(lines[:CONTINGENCIES], 1):
            ok, outage = attempt("CreateObject ComOutage {}".format(number), command.CreateObject, "ComOutage",
                                 "probe {}".format(number))
            if not ok or outage is None:
                continue
            attempt("ComOutage {} SetObjs([line])".format(number), outage.SetObjs, [line])
            found, element = attempt("ComOutage {} GetObject(0)".format(number), outage.GetObject, 0)
            made += 1 if found and element is not None else 0
        emit("  contingencies with an element: {} of {}".format(made, min(len(lines), CONTINGENCIES)))
        if EXECUTE_TEST and made:
            execute(command)
        else:
            emit("P3 not run: {}".format("EXECUTE_TEST is off" if made else "no contingency could be defined"))
    finally:
        attempt("delete the temporary analysis", command.Delete)


def execute(command):
    emit("P3 calculate the temporary analysis")
    attempt("single calculation: Execute", command.Execute)
    times(command, "single calculation")
    study_time = APP.GetFromStudyCase("SetTime")
    before = [(name, read(study_time, name)[1]) for name in ("cDate", "cTime")]
    found, start = read(APP.GetFromStudyCase("ComStatsim"), "startTime")
    if not found:
        emit("  time sweep not run: ComStatsim.startTime is unreadable")
        return
    start = int(start)
    for name, value in (("iEnableTS", 1), ("calcPeriod", 4), ("stepUnit", 2), ("stepSize", 1),
                        ("startTime", start), ("endTime", start + SWEEP_STEPS * 3600)):
        attempt("set {} = {}".format(name, value), command.SetAttribute, name, value)
        found, back = read(command, name)
        emit("    read back: {}".format(repr(back) if found else "unreadable"))
    attempt("time sweep over {} hours: Execute".format(SWEEP_STEPS), command.Execute)
    times(command, "time sweep")
    for name, value in before:
        attempt("restore SetTime.{}".format(name), study_time.SetAttribute, name, value)


def moment_text(value):
    try:
        return datetime.fromtimestamp(float(value)).strftime("%Y-%m-%d %H:%M") if float(value) > 0 else repr(value)
    except Exception:
        return short(value)


def topology_inventory(project):
    emit("P4 what changes the topology over time (read only)")
    for kind in TOPOLOGY_CLASSES:
        objects = contents(project, "*." + kind, 1)
        if not objects:
            emit("  {}: none".format(kind))
            continue
        ranges = []
        for name in TIME_ATTRIBUTES:
            values = [value for found, value in (read(obj, name) for obj in objects)
                      if found and isinstance(value, (int, float)) and value > 0]
            if values:
                ranges.append("{} {} .. {}".format(name, moment_text(min(values)), moment_text(max(values))))
        emit("  {}: {} object(s); {}".format(kind, len(objects), "; ".join(ranges) or "no time attribute read"))
    named = {}
    for obj in contents(project, "*", 1):
        try:
            if "nanv" in obj.loc_name.lower():
                named[obj.GetClassName()] = named.get(obj.GetClassName(), 0) + 1
        except Exception:
            pass
    emit("  objects with NANV in their name, per class: {}".format(named or "none"))


def fingerprint(label):
    """SHA-256 over what every terminal is connected to, regarding breakers, disconnectors and in-service state."""
    started = time.monotonic()
    terminals = calculation_relevant("*.ElmTerm")
    lines, links = [], 0
    for terminal in terminals:
        connected = sorted(item.GetFullName() for item in terminal.GetConnectedElements(1, 1, 1) or [])
        links += len(connected)
        lines.append(terminal.GetFullName() + "=" + ",".join(connected))
    digest = hashlib.sha256("\n".join(sorted(lines)).encode("utf-8")).hexdigest()[:16]
    emit("  {}: {} ({} terminals, {} connections, {:.2f} s)".format(
        label, digest, len(terminals), links, time.monotonic() - started))
    return digest


def topology_fingerprint(project):
    emit("P5 topology fingerprint")
    for kind in ("IntPrj", "IntCase", "ElmNet", "ElmTerm", "ComLdf", "ComStatsim"):
        for name, meaning in sorted(attribute_catalog(kind).items()):
            if any(word in (name + " " + meaning).lower() for word in ("topolog", "checksum", "hash", "fingerprint")):
                emit("  ATTRIBUTE {} {}  {}".format(kind, name, meaning))
    before = fingerprint("at the current study time")
    outages = [item for item in contents(project, "*.IntPlannedout", 1) if read(item, "outserv")[1] in (0, False)]
    study_time = APP.GetFromStudyCase("SetTime")
    saved = [(name, read(study_time, name)[1]) for name in ("cDate", "cTime")]
    found, start = read(outages[0], "starttime") if outages else (False, None)
    end = read(outages[0], "endtime")[1] if outages else None
    if not found or not isinstance(end, (int, float)):
        emit("  no planned outage with a readable time, so only the current state is measured")
        return
    moment = datetime.fromtimestamp((float(start) + float(end)) / 2)
    try:
        study_time.SetAttribute("cDate", int(moment.strftime("%Y%m%d")))
        study_time.SetAttribute("cTime", int(moment.strftime("%H%M%S")))
        inside = fingerprint("inside the first planned outage")
        emit("  setting the study time alone changes the topology: {}".format("yes" if inside != before else "no"))
    finally:
        for name, value in saved:
            attempt("restore SetTime.{}".format(name), study_time.SetAttribute, name, value)


def main():
    global APP
    import powerfactory

    APP = powerfactory.GetApplication()
    emit("[n-1 and topology probe] BEGIN")
    study_case, project = APP.GetActiveStudyCase(), APP.GetActiveProject()
    if study_case is None or project is None:
        emit("Activate a project and a study case first.")
    else:
        for step, argument in ((environment, None), (existing_analyses, study_case),
                               (contingency_test, study_case), (topology_inventory, project),
                               (topology_fingerprint, project)):
            try:
                step() if argument is None else step(argument)
            except Exception as exc:
                emit("{} stopped: {}: {}".format(step.__name__, type(exc).__name__, exc))
    emit("[n-1 and topology probe] END")


if __name__ == "__main__":
    main()
