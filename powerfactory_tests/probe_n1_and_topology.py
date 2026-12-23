"""Standalone ComPython probe: does n-1 work step by step, how is it configured, what changes the topology?

Activate the project and study case in which n-1 should run, then run this whole file as a separate ComPython.
Send back the complete output window from BEGIN to END, or the log file named in the first and last lines.

Every action is reported as one line "[number] OK | FAILED | SKIPPED  action: evidence", and OK only after it was
checked: a written value is read back, a created or deleted object is looked up in the study case, a calculation
counts its results. The summary at the end repeats everything that is not OK.

P0  Versions, numpy and scipy, and every calculation relevant element by name.
P1  Contingency analyses that exist and every attribute of ComSimoutage with its description and value.
P2  A temporary analysis "OA_probe_N1" with a few line contingencies, created step by step.
P3  That analysis calculated once, then as a time sweep of SWEEP_STEPS hours from the QDS start time.
P3b The calculation method and parallel switches of that temporary analysis, set by this script one value at a
    time: what PowerFactory accepts, what it reports to calculate, which results it writes. Nothing has to be set in
    a dialog.
P4  Read only: planned outages, network variations and expansion stages (NANV), outages, scenarios, time
    characteristics and events, each by name with its times.
P5  Topology fingerprint built from GetConnectedElements (breakers, disconnectors, in-service state), now, inside
    planned outages and around each expansion stage, with the terminals that differ.

The temporary analysis is deleted again and the study time is restored; both are checked. Nothing else is changed.
The output and the log file contain names of equipment and grids of the project.
"""

CREATE_TEST = True
EXECUTE_TEST = True
CONTINGENCIES = 3
SWEEP_STEPS = 3
OUTAGE_SAMPLES = 5
# (attribute, value) tried one at a time on the temporary analysis; every other method attribute keeps its default.
METHOD_TRIALS = (("iopt_Linear", 1), ("iopt_Linear", 2), ("iopt_Linear", 3), ("copt_Linear", 1), ("copt_Linear", 2),
                 ("iopt_method", 0), ("iopt_method", 2))
PARALLEL_OPTIONS = ("iEnableParal", "iEnableParalDC", "iEnableParalTS")
MESSAGE_WORDS = ("calculating", "method", "screening", "critical", "linear", "parallel", "error", "warn")

import hashlib
import json
import os
import sys
import time
from datetime import datetime

PREFIX = "OA_probe_N1"
ASSET_CLASSES = ("ElmLne", "ElmTr2", "ElmTr3", "ElmTerm", "ElmCoup", "StaSwitch", "ElmSym", "ElmGenstat", "ElmLod")
TIME_ATTRIBUTES = ("starttime", "endtime", "tAcTime", "tFromAc", "tToAc")
TOPOLOGY_CLASSES = ("IntPlannedout", "IntOutage", "IntScheme", "IntSstage", "IntScenario", "IntScensched",
                    "SetCluster", "EvtSwitch", "EvtOutage", "ChaTime", "ChaVec")

APP = None
LOG_PATH = None
RESULTS = []


def emit(message):
    if LOG_PATH:
        try:
            with open(LOG_PATH, "a", encoding="utf-8") as stream:
                stream.write(message + "\n")
        except OSError:
            pass
    try:
        APP.PrintPlain(message)
    except Exception:
        print(message, flush=True)


def report(status, action, evidence=""):
    RESULTS.append((status, action, evidence))
    emit("[{:03d}] {:<7} {}{}".format(len(RESULTS), status, action, ": " + evidence if evidence else ""))
    return status == "OK"


def check(passed, action, evidence=""):
    return report("OK" if passed else "FAILED", action, evidence)


def failed(action, exc):
    return report("FAILED", action, "{}: {}".format(type(exc).__name__, exc))


def read(obj, name):
    try:
        return True, obj.GetAttribute(name)
    except Exception:
        return False, None


def name_of(obj):
    found, value = read(obj, "loc_name")
    return str(value) if found else "?"


def grid_of(obj):
    found, grid = read(obj, "cpGrid")
    return name_of(grid) if found and grid is not None else "-"


def class_of(obj):
    try:
        return obj.GetClassName()
    except Exception:
        return "?"


def contents(obj, pattern, recursive=0):
    return list(obj.GetContents(pattern, recursive) or [])


def relevant(class_name):
    return list(APP.GetCalcRelevantObjects("*." + class_name) or [])


def moment_text(value):
    try:
        return datetime.fromtimestamp(float(value)).strftime("%Y-%m-%d %H:%M") if float(value) > 0 else repr(value)
    except Exception:
        return repr(value)


def write(obj, attribute, value, action):
    """Write one attribute and read it back; OK only when PowerFactory holds the written value."""
    try:
        obj.SetAttribute(attribute, value)
    except Exception as exc:
        return failed("{}: set {} = {}".format(action, attribute, value), exc)
    found, back = read(obj, attribute)
    return check(found and back == value, "{}: set {} = {}".format(action, attribute, value),
                 "read back {}".format(repr(back) if found else "not possible"))


def environment():
    emit("P0 environment and elements")
    emit("  Python {}.{}".format(*sys.version_info[:2]))
    for module in ("numpy", "scipy"):
        try:
            __import__(module)
            report("OK", "import " + module)
        except Exception as exc:
            failed("import " + module, exc)
    for kind in ASSET_CLASSES:
        try:
            objects = sorted(relevant(kind), key=name_of)
        except Exception as exc:
            failed("read calculation relevant " + kind, exc)
            continue
        report("OK", "read calculation relevant " + kind, "{} element(s)".format(len(objects)))
        for obj in objects:
            found, out = read(obj, "outserv")
            emit("      {}  {}  grid {}{}".format(kind, name_of(obj), grid_of(obj),
                                                "  OUT OF SERVICE" if found and out == 1 else ""))


def existing_analyses(study_case):
    emit("P1 contingency analyses in the study case and every attribute of ComSimoutage")
    analyses = contents(study_case, "*.ComSimoutage")
    report("OK", "read the contingency analyses", "{} found".format(len(analyses)))
    for command in analyses:
        outages = contents(command, "*.ComOutage")
        emit("      analysis {}: {} contingencies".format(name_of(command), len(outages)))
        for outage in outages:
            emit("        contingency {}".format(name_of(outage)))
    try:
        raw = APP.GetAvailableAttributesAsJson("ComSimoutage", "", 1, "e", "description,data_type,unit")
        attributes = sorted(json.loads(raw).get("attributes") or [], key=lambda entry: str(entry.get("name")))
    except Exception as exc:
        failed("read the attribute catalog of ComSimoutage", exc)
        return
    check(bool(attributes), "read the attribute catalog of ComSimoutage", "{} attributes".format(len(attributes)))
    for entry in attributes:
        name = str(entry.get("name"))
        meaning = " | ".join(str(item.get("description") or "") for item in entry.get("instances") or [])
        values = []
        for command in analyses:
            found, value = read(command, name.split(":", 1)[-1])
            if not found:
                values.append("unreadable")
            elif value is None or isinstance(value, (bool, int, float, str)):
                values.append(repr(value))
            else:
                values.append("object or list")
        emit("      {} = [{}]  {}".format(name, ", ".join(values), " ".join(meaning.split())))


def analysis_names(study_case):
    return [name_of(item) for item in contents(study_case, "*.ComSimoutage")]


def contingency_test(study_case):
    emit("P2 create a temporary contingency analysis")
    if not CREATE_TEST:
        report("SKIPPED", "create the temporary analysis", "CREATE_TEST is off")
        return
    before = analysis_names(study_case)
    try:
        command = study_case.CreateObject("ComSimoutage", PREFIX)
    except Exception as exc:
        failed("create ComSimoutage " + PREFIX, exc)
        return
    names = analysis_names(study_case)
    if not check(command is not None and len(names) == len(before) + 1, "create ComSimoutage " + PREFIX,
                 "study case now holds {}".format(names)):
        return
    try:
        ready = write(command, "iEnableTS", 0, "temporary analysis")
        ready = write(command, "isPlannedOutages", 0, "temporary analysis") and ready
        lines = [line for line in sorted(relevant("ElmLne"), key=name_of) if read(line, "outserv")[1] in (0, False)]
        check(bool(lines), "find lines in service for the contingencies", "{} lines".format(len(lines)))
        made = sum(1 for number, line in enumerate(lines[:CONTINGENCIES], 1) if contingency(command, number, line))
        check(made == min(len(lines), CONTINGENCIES) and made > 0, "contingencies defined",
              "{} of {}".format(made, min(len(lines), CONTINGENCIES)))
        if not (EXECUTE_TEST and made and ready):
            report("SKIPPED", "calculate the temporary analysis", "EXECUTE_TEST is off or a step above failed")
        else:
            execute(command, made)
            method_trials(command)
    finally:
        try:
            command.Delete()
            names = analysis_names(study_case)
            check(sorted(names) == sorted(before), "delete the temporary analysis",
                  "study case holds {} again".format(names))
        except Exception as exc:
            failed("delete the temporary analysis", exc)


def contingency(command, number, line):
    action = "contingency {} for line {}".format(number, name_of(line))
    try:
        outage = command.CreateObject("ComOutage", "probe {}".format(number))
        present = [name_of(item) for item in contents(command, "*.ComOutage")]
        if not check(outage is not None and name_of(outage) in present, action + ": create ComOutage",
                     "analysis holds {}".format(present)):
            return False
        code = outage.SetObjs([line])
        check(code == 0, action + ": SetObjs", "returned {!r}".format(code))
        element = outage.GetObject(0)
        same = element is not None and element.GetFullName() == line.GetFullName()
        return check(same, action + ": element is stored", "holds {}".format(
            name_of(element) if element is not None else "nothing")) and code == 0
    except Exception as exc:
        return failed(action, exc)


def execute(command, contingencies):
    emit("P3 calculate the temporary analysis")
    run(command, "single calculation", 1, contingencies)
    found, start = read(APP.GetFromStudyCase("ComStatsim"), "startTime")
    if not check(found, "read ComStatsim.startTime", moment_text(start) if found else "unreadable"):
        report("SKIPPED", "time sweep", "no start time")
        return
    study_time = APP.GetFromStudyCase("SetTime")
    saved = read_study_time(study_time)
    start = int(start)
    ready = True
    for attribute, value in (("iEnableTS", 1), ("calcPeriod", 4), ("stepUnit", 2), ("stepSize", 1),
                             ("startTime", start), ("endTime", start + SWEEP_STEPS * 3600)):
        ready = write(command, attribute, value, "time sweep") and ready
    if ready:
        run(command, "time sweep", SWEEP_STEPS, contingencies, [start + 3600 * n for n in range(SWEEP_STEPS)])
    else:
        report("SKIPPED", "time sweep", "a setting was not accepted")
    restore_study_time(study_time, saved)


def run(command, label, expected, contingencies, moments=()):
    started = time.monotonic()
    try:
        code = command.Execute()
    except Exception as exc:
        failed(label + ": Execute", exc)
        return
    if not check(code == 0, label + ": Execute", "returned {!r} after {:.2f} s".format(code, time.monotonic() - started)):
        return
    result = read(command, "p_rescnt")[1]
    if not check(result is not None, label + ": result object exists", "p_rescnt"):
        return
    try:
        subs = contents(result, "*.ElmRes") or [result]
        check(len(subs) == expected, label + ": one result per study time", "{} of {}".format(len(subs), expected))
        for index, sub in enumerate(subs):
            sub.Load()
            rows, columns = sub.GetNumberOfRows(), sub.GetNumberOfColumns()
            stamp = read(sub, "cnttime")[1]
            sub.Release()
            check(rows >= contingencies and columns > 0, "{}: result {} has values".format(label, index + 1),
                  "{} rows for {} contingencies, {} columns, study time {}".format(
                      rows, contingencies, columns, moment_text(stamp) if stamp else "-"))
            if moments and index < len(moments):
                check(bool(stamp) and abs(stamp - moments[index]) <= 1, "{}: result {} study time".format(
                    label, index + 1), "wanted {}".format(moment_text(moments[index])))
    except Exception as exc:
        failed(label + ": read the results", exc)


def window_lines():
    """The lines of the output window, or None when a script cannot read it."""
    try:
        content = APP.GetOutputWindow().GetContent()
    except Exception:
        return None
    return content.splitlines() if isinstance(content, str) else [str(line) for line in content]


def trial(command, label):
    """Execute once; report return code, time, result objects and what PowerFactory wrote about the method."""
    before = window_lines()
    started = time.monotonic()
    try:
        code = command.Execute()
    except Exception as exc:
        failed(label + ": Execute", exc)
        return
    seconds = time.monotonic() - started
    after = window_lines()
    written = ["{} {}".format(name, "present" if read(command, name)[1] is not None else "empty")
               for name in ("p_rescnt", "p_rescntDC")]
    check(code == 0, label + ": Execute", "returned {!r} after {:.2f} s; {}".format(code, seconds, ", ".join(written)))
    if before is None or after is None:
        report("FAILED", label + ": read the output window", "GetOutputWindow().GetContent() is not available")
        return
    for line in after[len(before):]:
        if any(word in line.lower() for word in MESSAGE_WORDS) and "Iterations per outer loop" not in line:
            emit("      PowerFactory: " + line.strip())


def method_trials(command):
    emit("P3b calculation method and parallel switches, set by the script")
    if not write(command, "iEnableTS", 0, "method trials"):
        return
    for attribute, value in METHOD_TRIALS:
        found, default = read(command, attribute)
        label = "method {} = {}".format(attribute, value)
        if not found:
            report("SKIPPED", label, "the attribute is not readable")
            continue
        if write(command, attribute, value, "method trials"):
            trial(command, label)
        write(command, attribute, default, "method trials, back to the default")
    for attribute in PARALLEL_OPTIONS:
        found, default = read(command, attribute)
        if not found:
            report("SKIPPED", "parallel " + attribute, "the attribute is not readable")
            continue
        if write(command, attribute, 1, "parallel trials"):
            if attribute == "iEnableParalTS":
                write(command, "iEnableTS", 1, "parallel trials")
            trial(command, "parallel " + attribute)
            write(command, "iEnableTS", 0, "parallel trials")
        write(command, attribute, default, "parallel trials, back to the default")


def read_study_time(study_time):
    saved = [(name, read(study_time, name)) for name in ("cDate", "cTime")]
    check(all(found for _, (found, _) in saved), "remember the study time",
          ", ".join("{} = {!r}".format(name, value) for name, (_, value) in saved))
    return [(name, value) for name, (found, value) in saved if found]


def restore_study_time(study_time, saved):
    for name, value in saved:
        write(study_time, name, value, "restore the study time")


def topology_inventory(project):
    emit("P4 what changes the topology over time (read only; NANV = IntScheme and IntSstage)")
    for kind in TOPOLOGY_CLASSES:
        try:
            objects = sorted(contents(project, "*." + kind, 1), key=name_of)
        except Exception as exc:
            failed("read " + kind, exc)
            continue
        report("OK", "read " + kind, "{} object(s)".format(len(objects)))
        for obj in objects:
            times = ["{} {}".format(name, moment_text(value)) for name, (found, value) in
                     ((name, read(obj, name)) for name in TIME_ATTRIBUTES) if found and value]
            found, parts = read(obj, "components")
            if found and isinstance(parts, list):
                times.append("components " + ", ".join(name_of(part) for part in parts))
            found, ignored = read(obj, "outserv")
            if found:
                times.append("outserv {!r}".format(ignored))
            emit("      {}  {}  {}".format(kind, name_of(obj), "; ".join(times)))
            if kind in ("IntScheme", "IntSstage"):
                for part in contents(obj, "*", 1):
                    emit("        holds {}  {}".format(class_of(part), name_of(part)))


def connections():
    """{terminal: what it is connected to}, regarding breakers, disconnectors and in-service state."""
    return {terminal.GetFullName(): tuple(sorted(item.GetFullName() for item in
                                                 terminal.GetConnectedElements(1, 1, 1) or []))
            for terminal in relevant("ElmTerm")}


def fingerprint(label):
    started = time.monotonic()
    try:
        found = connections()
    except Exception as exc:
        failed("fingerprint " + label, exc)
        return None, None
    text = "\n".join("{}={}".format(key, ",".join(value)) for key, value in sorted(found.items()))
    digest = hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]
    check(bool(found), "fingerprint " + label, "{} ({} terminals, {} connections, {:.2f} s)".format(
        digest, len(found), sum(len(value) for value in found.values()), time.monotonic() - started))
    return digest, found


def sample_moments(project):
    moments = []
    outages = sorted(contents(project, "*.IntPlannedout", 1), key=name_of)
    for outage in outages[:OUTAGE_SAMPLES]:
        start, end = read(outage, "starttime")[1], read(outage, "endtime")[1]
        ignored = read(outage, "outserv")[1]
        try:
            middle = (float(start) + float(end)) / 2
        except (TypeError, ValueError):
            report("SKIPPED", "sample planned outage " + name_of(outage),
                   "start {!r} or end {!r} is not a number".format(start, end))
            continue
        moments.append(("inside planned outage {} (outserv {!r})".format(name_of(outage), ignored), middle))
    for stage in contents(project, "*.IntSstage", 1):
        active = read(stage, "tAcTime")[1]
        if isinstance(active, (int, float)) and active > 0:
            moments.append(("before expansion stage " + name_of(stage), active - 3600))
            moments.append(("after expansion stage " + name_of(stage), active + 3600))
    return moments


def topology_fingerprint(project):
    emit("P5 topology fingerprint")
    before, reference = fingerprint("at the current study time")
    if before is None:
        return
    moments = sample_moments(project)
    if not check(bool(moments), "find study times to compare", "{} study times".format(len(moments))):
        return
    study_time = APP.GetFromStudyCase("SetTime")
    saved = read_study_time(study_time)
    try:
        for label, value in moments:
            moment = datetime.fromtimestamp(float(value))
            label = "{} ({})".format(label, moment.strftime("%Y-%m-%d %H:%M"))
            moved = write(study_time, "cDate", moment.strftime("%Y%m%d"), label)
            moved = write(study_time, "cTime", moment.strftime("%H%M%S"), label) and moved
            if not moved:
                report("SKIPPED", "fingerprint " + label, "the study time was not set")
                continue
            digest, found = fingerprint(label)
            if digest is None:
                continue
            changed = sorted(key for key in set(found) | set(reference) if found.get(key) != reference.get(key))
            emit("      differs from the current study time: {}".format(
                "{} terminal(s)".format(len(changed)) if changed else "no"))
            for key in changed:
                emit("        changed terminal {}".format(key.rsplit("\\", 1)[-1]))
    finally:
        restore_study_time(study_time, saved)


def summary():
    counts = {status: sum(1 for item in RESULTS if item[0] == status) for status in ("OK", "FAILED", "SKIPPED")}
    emit("SUMMARY  {} actions: {} OK, {} FAILED, {} SKIPPED".format(
        len(RESULTS), counts["OK"], counts["FAILED"], counts["SKIPPED"]))
    for number, (status, action, evidence) in enumerate(RESULTS, 1):
        if status != "OK":
            emit("  [{:03d}] {} {}: {}".format(number, status, action, evidence))


def open_log():
    folder = os.environ.get("OUTAGE_ASSESSMENT_LOG_DIR") or os.path.join(
        os.path.expanduser("~"), "OutageAssessment", "probes")
    try:
        os.makedirs(folder, exist_ok=True)
        path = os.path.join(folder, "n1_topology_{}.log".format(datetime.now().strftime("%y%m%d-%H%M%S")))
        with open(path, "a", encoding="utf-8"):
            pass
        return path
    except OSError:
        return None


def main():
    global APP, LOG_PATH
    import powerfactory

    APP = powerfactory.GetApplication()
    del RESULTS[:]
    LOG_PATH = open_log()
    emit("[n-1 and topology probe] BEGIN")
    emit("Log file: {}".format(LOG_PATH or "could not be written"))
    study_case, project = APP.GetActiveStudyCase(), APP.GetActiveProject()
    if check(study_case is not None and project is not None, "active project and study case",
             "{} / {}".format(name_of(project), name_of(study_case)) if study_case and project else "none"):
        for step, argument in ((environment, None), (existing_analyses, study_case),
                               (contingency_test, study_case), (topology_inventory, project),
                               (topology_fingerprint, project)):
            try:
                step() if argument is None else step(argument)
            except Exception as exc:
                failed("section " + step.__name__, exc)
    summary()
    emit("Log file: {}".format(LOG_PATH or "could not be written"))
    emit("[n-1 and topology probe] END")


if __name__ == "__main__":
    main()
