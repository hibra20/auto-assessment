"""Standalone ComPython probe: does an outage converge in the load flow but not in the contingency analysis?

Activate the project and study case, then run this whole file as a separate ComPython. Nothing has to be set in a
dialog. Send back the output window, or the log file named in the first and last lines.

At the start time of the ComStatsim and 12 hours later it calculates every line and two-winding transformer outage
twice for the same hour: with the load flow command (element switched out by outserv) and with a contingency analysis
of its own. It lists the outages that fail in one of them, and all settings of the contingency analysis.

The study time is set for the load flows and put back; every outserv is put back and read back; the temporary
contingency analysis (OA_probe*) is deleted.
"""

import os
from datetime import datetime

APP = None
LOG_PATH = None
PREFIX = "OA_probe"
HOURS_AFTER_START = (0, 12)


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


def settings_of(command):
    """Every attribute of the command with value and description, as far as PowerFactory lists them."""
    emit("")
    emit("=== settings of the contingency analysis")
    listed = 0
    for name in dir(command):
        if name.startswith("_") or name[:1].isupper():
            continue
        value = get(command, name)
        if value is None:
            continue
        try:
            text = command.GetAttributeDescription(name)
        except Exception:
            text = ""
        listed += 1
        emit("  {:<20} = {:<28} {}".format(name, repr(value)[:28], text))
    if not listed:
        emit("  PowerFactory lists no attributes through dir()")


def load_flows(command, elements, reference):
    """{element number: converged} with the element switched out by outserv."""
    code = command.Execute()
    power = get(reference, "m:P:bus1") if reference is not None else None
    emit("  base case: code {}, {} {}".format(code, name_of(reference),
                                              "{:.0f} MW".format(power) if power is not None else "no value"))
    results = {}
    for number, element in enumerate(elements):
        before = get(element, "outserv")
        if before != 0 or not write(element, "outserv", 1):
            emit("  {}: outserv could not be set".format(name_of(element)))
            continue
        try:
            results[number] = command.Execute() == 0
        finally:
            if not write(element, "outserv", before):
                emit("FAILED  switch {} back: outserv should be {!r}".format(name_of(element), before))
    return results


def analyse(study_case, elements, moment, show_settings):
    """{element number: (converged, iterations)} of a one-hour contingency sweep at `moment`."""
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
                  ("stepSize", 1)]
        times = [("startTime", moment), ("endTime", moment + 3600)]
        if moment > (get(command, "endTime") or 0):
            times.reverse()
        refused = [attribute for attribute, value in wanted + times if not write(command, attribute, value)]
        if refused:
            emit("  settings not taken: {}".format(", ".join(refused)))
        if show_settings:
            settings_of(command)
        code = command.Execute()
        emit("  contingency analysis: code {}".format(code))
        return rows_of(get(command, "p_rescnt"), names)
    finally:
        command.Delete()


def rows_of(result, names):
    found = {}
    for sub in list(result.GetContents("*.ElmRes") or []) if result is not None else []:
        sub.Load()
        try:
            columns = {}
            for index in range(sub.GetNumberOfColumns()):
                columns.setdefault(sub.GetVariable(index), index)
            for row in range(sub.GetNumberOfRows()):
                code, outage = sub.GetObjectValue(row)[:2]
                number = names.get(name_of(outage)) if code == 0 and outage is not None else None
                if number is None or "b:inoconv" not in columns:
                    continue
                flag = sub.GetValue(row, columns["b:inoconv"])
                if flag[0] != 0:
                    continue
                iterations = sub.GetValue(row, columns["b:iterTotal"]) if "b:iterTotal" in columns else (1, None)
                found[number] = (flag[1] == 0, iterations[1] if iterations[0] == 0 else None)
        finally:
            sub.Release()
    return found


def compare(elements, flows, analysis):
    both = 0
    for number, element in enumerate(elements):
        flow = flows.get(number)
        converged, iterations = analysis.get(number, (None, None))
        if flow and converged:
            both += 1
            continue
        words = {True: "converged", False: "NOT converged", None: "no result"}
        emit("    {:<24} load flow {:<14} contingency analysis {:<14} iterations {}".format(
            name_of(element), words[flow], words[converged], iterations))
    emit("  {} of {} outages converge in both".format(both, len(elements)))
    emit("  not converged: load flow {}, contingency analysis {}".format(
        sum(1 for value in flows.values() if not value), sum(1 for value in analysis.values() if not value[0])))


def probe(study_case, ldf, start, clock):
    elements = [item for kind in ("ElmLne", "ElmTr2") for item in relevant(kind) if get(item, "outserv", 0) == 0]
    machines = [item for item in relevant("ElmSym") if get(item, "ip_ctrl") == 1]
    reference = machines[0] if machines else None
    for position, hours in enumerate(HOURS_AFTER_START):
        moment = start + hours * 3600
        emit("")
        emit("=== sweep start + {} h ({} outages)".format(hours, len(elements)))
        try:
            study_case.SetStudyTime(moment)
        except Exception as exc:
            emit("FAILED  set the study time: {}: {}".format(type(exc).__name__, exc))
            return
        emit("  study time now {} {}".format(get(clock, "cDate"), get(clock, "cTime")))
        flows = load_flows(ldf, elements, reference)
        analysis = analyse(study_case, elements, moment, position == 0)
        compare(elements, flows, analysis)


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
    emit("[convergence] BEGIN")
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
        probe(study_case, ldf, int(start), clock)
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
