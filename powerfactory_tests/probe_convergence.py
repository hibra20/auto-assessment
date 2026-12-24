"""Standalone ComPython probe: which setting makes the contingency analysis converge like the load flow?

Activate the project and study case, then run this whole file as a separate ComPython. Nothing has to be set in a
dialog. Send back the output window, or the log file named in the first and last lines.

For every line and two-winding transformer outage at the start time of the ComStatsim it runs one load flow (element
switched out by outserv). Then it calculates the same hour with a contingency analysis of its own, first with the
default settings and then with one setting changed at a time. For each run it prints how many outages converge, the
time, and the largest difference of the loadings from the load flow.

The study time is set for the load flows and put back; every outserv is put back and read back; the temporary
contingency analyses (OA_probe*) are deleted.
"""

import os
import time
from datetime import datetime

APP = None
LOG_PATH = None
PREFIX = "OA_probe"
SAME = 1.0  # loadings closer than this in %-points count as the same
CHANGES = ((), (("forceStd", 1),), (("iopt_init", 0),), (("iopt_method", 0),), (("forceStd", 1), ("iopt_init", 0)))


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
        value = obj.GetAttribute(name)
    except Exception:
        return default
    return default if value is None else value


def write(obj, attribute, value):
    try:
        obj.SetAttribute(attribute, value)
        return get(obj, attribute) == value
    except Exception:
        return False


def name_of(obj):
    return str(get(obj, "loc_name", "?")) if obj is not None else "none"


def relevant(kind):
    return list(APP.GetCalcRelevantObjects("*." + kind) or [])


def loadings(elements):
    return {number: value for number, value in ((n, get(e, "c:loading")) for n, e in enumerate(elements))
            if value is not None}


def load_flows(command, elements):
    """{element number: loadings of all elements, None without convergence} with the element switched out."""
    results = {}
    for number, element in enumerate(elements):
        before = get(element, "outserv")
        if before != 0 or not write(element, "outserv", 1):
            emit("  {}: outserv could not be set".format(name_of(element)))
            continue
        try:
            results[number] = loadings(elements) if command.Execute() == 0 else None
        finally:
            if not write(element, "outserv", before):
                emit("FAILED  switch {} back: outserv should be {!r}".format(name_of(element), before))
    return results


def analyse(study_case, elements, moment, changes):
    """({element number: (converged, {element number: loading})}, seconds) of a one-hour contingency sweep."""
    command = study_case.CreateObject("ComSimoutage", PREFIX + "_N1")
    try:
        names = {}
        for number, element in enumerate(elements):
            name = "c{:05d} {}".format(number, name_of(element))
            outage = command.CreateObject("ComOutage", name)
            if outage.SetObjs([element]) != 0:
                emit("  contingency for {} refused".format(name_of(element)))
            names[name] = number
        wanted = [("isPlannedOutages", 0), ("iopt_Linear", 0), ("iEnableTS", 1), ("calcPeriod", 4), ("stepUnit", 2),
                  ("stepSize", 1), ("loadmax", 0.0), ("loadmax_nk", 0.0)] + list(changes)
        times = [("startTime", moment), ("endTime", moment + 3600)]
        if moment > (get(command, "endTime") or 0):
            times.reverse()
        refused = [attribute for attribute, value in wanted + times if not write(command, attribute, value)]
        if refused:
            emit("  settings not taken: {}".format(", ".join(refused)))
        began = time.monotonic()
        code = command.Execute()
        seconds = time.monotonic() - began
        if code != 0:
            emit("  contingency analysis returned {!r}".format(code))
        positions = {element.GetFullName(): number for number, element in enumerate(elements)}
        return rows_of(get(command, "p_rescnt"), names, positions), seconds
    finally:
        command.Delete()


def rows_of(result, names, positions):
    found = {}
    for sub in list(result.GetContents("*.ElmRes") or []) if result is not None else []:
        sub.Load()
        try:
            flag_column, loading_columns = None, []
            for index in range(sub.GetNumberOfColumns()):
                variable = sub.GetVariable(index)
                if variable == "b:inoconv":
                    flag_column = index
                elif variable == "c:loading":
                    element = sub.GetObject(index)
                    number = positions.get(element.GetFullName()) if element is not None else None
                    if number is not None:
                        loading_columns.append((number, index))
            for row in range(sub.GetNumberOfRows()):
                code, outage = sub.GetObjectValue(row)[:2]
                number = names.get(name_of(outage)) if code == 0 and outage is not None else None
                if number is None or flag_column is None:
                    continue
                flag = sub.GetValue(row, flag_column)
                if flag[0] != 0:
                    continue
                values = {}
                for element_number, index in loading_columns:
                    cell = sub.GetValue(row, index)
                    if cell[0] == 0:
                        values[element_number] = cell[1]
                found[number] = (flag[1] == 0, values)
        finally:
            sub.Release()
    return found


def compare(label, elements, flows, analysis, seconds):
    failed = [number for number, (converged, _) in sorted(analysis.items()) if not converged]
    worst, where, differing = 0.0, "-", []
    for number, (converged, values) in sorted(analysis.items()):
        reference = flows.get(number)
        if not converged or reference is None:
            continue
        apart = sorted(((abs(value - reference[element]), element, reference[element], value)
                        for element, value in values.items() if element != number and element in reference),
                       reverse=True)
        if not apart:
            continue
        if apart[0][0] > worst:
            worst = apart[0][0]
            where = "outage {}, element {}".format(name_of(elements[number]), name_of(elements[apart[0][1]]))
        if apart[0][0] > SAME:
            differing.append("    {:<20} {:>2} element(s) differ; {}".format(
                name_of(elements[number]), sum(1 for item in apart if item[0] > SAME), "; ".join(
                    "{} load flow {:.1f} %, analysis {:.1f} %".format(name_of(elements[element]), flow, value)
                    for difference, element, flow, value in apart[:3] if difference > SAME)))
    emit("")
    emit("--- {}".format(label))
    emit("  {} of {} rows converge, {:.1f} s; largest difference from the load flow {:.1f} %-points ({})".format(
        len(analysis) - len(failed), len(analysis), seconds, worst, where))
    emit("  not converged: {}".format(", ".join(name_of(elements[number]) for number in failed) or "none"))
    emit("  outages with a difference above {:.0f} %-point: {}".format(SAME, len(differing)))
    for line in differing:
        emit(line)


def probe(study_case, ldf, start):
    elements = [item for kind in ("ElmLne", "ElmTr2") for item in relevant(kind) if get(item, "outserv", 0) == 0]
    try:
        study_case.SetStudyTime(start)
    except Exception as exc:
        emit("FAILED  set the study time: {}: {}".format(type(exc).__name__, exc))
        return
    flows = load_flows(ldf, elements)
    emit("")
    emit("=== load flow: {} of {} outages converge; not converged: {}".format(
        sum(1 for value in flows.values() if value is not None), len(elements),
        ", ".join(name_of(elements[number]) for number, value in flows.items() if value is None) or "none"))
    for changes in CHANGES:
        label = ", ".join("{} = {!r}".format(*change) for change in changes) or "default settings"
        analysis, seconds = analyse(study_case, elements, start, changes)
        compare(label, elements, flows, analysis, seconds)


def main():
    global APP, LOG_PATH
    import powerfactory

    APP = powerfactory.GetApplication()
    folder = os.path.join(os.path.expanduser("~"), "OutageAssessment", "probes")
    try:
        os.makedirs(folder, exist_ok=True)
        LOG_PATH = os.path.join(folder, "convergence_{}.log".format(datetime.now().strftime("%y%m%d-%H%M%S")))
    except OSError:
        LOG_PATH = None
    emit("[convergence v3] BEGIN")
    emit("Log file: {}".format(LOG_PATH or "could not be written"))
    study_case = APP.GetActiveStudyCase()
    ldf, qds, clock = (APP.GetFromStudyCase(kind) if study_case is not None else None
                       for kind in ("ComLdf", "ComStatsim", "SetTime"))
    start = get(qds, "startTime") if qds is not None else None
    if ldf is None or start is None or clock is None:
        emit("FAILED  needs an active study case with load flow, ComStatsim start time and study time")
        return
    date, hour = get(clock, "cDate"), get(clock, "cTime")
    emit("  study case {}, study time {} {}, sweep start {}".format(name_of(study_case), date, hour, start))
    try:
        probe(study_case, ldf, int(start))
    finally:
        emit("")
        restored = write(clock, "cDate", date) and write(clock, "cTime", hour)
        emit("study time restored: {}".format("yes" if restored else "NO, should be {} {}".format(date, hour)))
        left = [name_of(item) for item in study_case.GetContents(PREFIX + "*") or []]
        emit("temporary objects left: {}".format(", ".join(left) or "none"))
        emit("Log file: {}".format(LOG_PATH or "could not be written"))
        emit("[convergence] END")


if __name__ == "__main__":
    main()
