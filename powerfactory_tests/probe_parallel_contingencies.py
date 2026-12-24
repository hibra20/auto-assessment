"""Standalone ComPython probe: is the contingency time sweep faster with PowerFactory's parallel computing, and equal?

Activate the project and study case, then run this whole file as a separate ComPython. Nothing has to be set in a
dialog. Send back the output window, or the log file named in the first and last lines.

It runs one temporary contingency analysis (one contingency per line and two-winding transformer, full AC) from the
start time of the ComStatsim over 24 and over 168 hours: without parallel computing, with 'Parallel Computation of
Time Sweep' (iEnableParalTS) and with 'Parallel Computation of AC Contingencies' (iEnableParal; minCntcyAC set to 1,
PowerFactory's own threshold is 100 contingencies). Every run is done twice, because the first one starts the
processes. The loadings of every parallel run are compared with the run without. The temporary contingency analysis
(OA_probe*) is deleted and the study time is put back.
"""

import os
import time
from datetime import datetime

APP = None
LOG_PATH = None
PREFIX = "OA_probe"
PERIODS = (24, 168)         # hours
REPEATS = 2
SAMPLED_STEPS = 12          # study times whose loadings are compared
VARIANTS = (("not parallel", ()),
            ("parallel time sweep", (("iEnableParalTS", 1),)),
            ("parallel AC contingencies", (("iEnableParal", 1), ("minCntcyAC", 1))))
SWITCHES = ("iEnableParal", "iEnableParalDC", "iEnableParalTS", "minCntcyAC")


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


def get(obj, name, default=None):
    try:
        return obj.GetAttribute(name)
    except Exception:
        return default


def write(obj, attribute, value):
    try:
        obj.SetAttribute(attribute, value)
        return get(obj, attribute) == value
    except Exception:
        return False


def name_of(obj):
    return str(get(obj, "loc_name", "?")) if obj is not None else "none"


def loadings(result):
    """(number of result objects, {(study time, row, column): loading}) at up to SAMPLED_STEPS study times."""
    subs = sorted(result.GetContents("*.ElmRes") or [], key=lambda sub: get(sub, "cnttime") or 0) if result else []
    values = {}
    for sub in subs[::max(1, len(subs) // SAMPLED_STEPS)]:
        sub.Load()
        try:
            columns = [index for index in range(sub.GetNumberOfColumns()) if sub.GetVariable(index) == "c:loading"]
            for row in range(sub.GetNumberOfRows()):
                found = sub.GetObjectValue(row)
                outage = name_of(found[1]) if found[0] == 0 else "base"
                for index in columns:
                    code, value = sub.GetValue(row, index)
                    values[(get(sub, "cnttime"), outage, name_of(sub.GetObject(index)))] = value if code == 0 else None
        finally:
            sub.Release()
    return len(subs), values


def differences(reference, found):
    """Cells that differ between two runs, and the largest difference in %-points."""
    different, largest = 0, 0.0
    for key in set(reference) | set(found):
        first, second = reference.get(key, "no row"), found.get(key, "no row")
        if isinstance(first, float) and isinstance(second, float):
            gap = abs(first - second)
            largest = max(largest, gap)
            different += gap > 0.001
        else:
            different += first != second
    return different, largest


def run(study_case, branches, start, hours, label, switches, reference):
    """One variant over `hours`; returns its loadings."""
    command = study_case.CreateObject("ComSimoutage", PREFIX + "_N1")
    try:
        for number, branch in enumerate(branches):
            outage = command.CreateObject("ComOutage", "c{:04d} {}".format(number, name_of(branch)))
            if outage.SetObjs([branch]) != 0:
                emit("  FAILED contingency for {}".format(name_of(branch)))
                return None
        emit("  {}: switches as created: {}".format(label, ", ".join(
            "{} = {!r}".format(name, get(command, name)) for name in SWITCHES)))
        wanted = [("isPlannedOutages", 0), ("iopt_Linear", 0), ("iEnableTS", 1), ("calcPeriod", 4), ("stepUnit", 2),
                  ("stepSize", 1)] + [(name, 0) for name in SWITCHES[:3]] + list(switches)
        times = [("startTime", start), ("endTime", start + hours * 3600)]
        if start > (get(command, "endTime") or 0):
            times.reverse()
        refused = [name for name, value in wanted + times if not write(command, name, value)]
        if refused:
            emit("  {}: settings not taken: {}".format(label, ", ".join(refused)))
        found = None
        for attempt in range(1, REPEATS + 1):
            began = time.monotonic()
            code = command.Execute()
            seconds = time.monotonic() - began
            steps, found = loadings(get(command, "p_rescnt"))
            verdict = ""
            if reference is not None:
                different, largest = differences(reference, found)
                verdict = ", {} of {} compared cells differ (largest {:.3f} %-points)".format(
                    different, len(reference), largest)
            emit("  {}, run {}: Execute returned {!r} after {:.1f} s, {} study times, {} cells read{}".format(
                label, attempt, code, seconds, steps, len(found), verdict))
        return found
    except Exception as exc:
        emit("  {}: FAILED {}: {}".format(label, type(exc).__name__, exc))
        return None
    finally:
        command.Delete()


def main():
    global APP, LOG_PATH
    import powerfactory

    APP = powerfactory.GetApplication()
    folder = os.path.join(os.path.expanduser("~"), "OutageAssessment", "probes")
    try:
        os.makedirs(folder, exist_ok=True)
        LOG_PATH = os.path.join(folder, "parallel_{}.log".format(datetime.now().strftime("%y%m%d-%H%M%S")))
    except OSError:
        LOG_PATH = None
    emit("[parallel probe] BEGIN")
    emit("Log file: {}".format(LOG_PATH or "could not be written"))
    study_case = APP.GetActiveStudyCase()
    qds = APP.GetFromStudyCase("ComStatsim") if study_case is not None else None
    start = get(qds, "startTime") if qds is not None else None
    if study_case is None or start is None:
        emit("FAILED no active study case or no ComStatsim start time")
        return
    branches = [branch for kind in ("ElmLne", "ElmTr2")
                for branch in APP.GetCalcRelevantObjects("*." + kind) or [] if get(branch, "outserv", 0) == 0]
    try:
        processes = APP.GetUserSettings().GetNumProcesses()
    except Exception as exc:
        processes = "unavailable ({})".format(type(exc).__name__)
    emit("start {}, {} contingencies, processes PowerFactory reports: {}, processors: {}".format(
        datetime.fromtimestamp(int(start)), len(branches), processes, os.cpu_count()))
    clock = APP.GetFromStudyCase("SetTime")
    before = [(name, get(clock, name)) for name in ("cDate", "cTime")] if clock is not None else []
    try:
        for hours in PERIODS:
            emit("")
            emit("=== {} hours".format(hours))
            reference = None
            for label, switches in VARIANTS:
                found = run(study_case, branches, int(start), hours, label, switches, reference)
                if not switches:
                    reference = found
    finally:
        lost = [name for name, value in before if value is not None and get(clock, name) != value
                and not write(clock, name, value)]
        emit("")
        emit("study time: {}".format("NOT restored: " + ", ".join(lost) if lost else "as before"))
        left = [name_of(item) for item in study_case.GetContents("{}*".format(PREFIX)) or []]
        emit("temporary objects: {}".format(", ".join(left) or "removed"))
        emit("Log file: {}".format(LOG_PATH or "could not be written"))
        emit("[parallel probe] END")


if __name__ == "__main__":
    main()
