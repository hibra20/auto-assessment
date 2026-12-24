"""Standalone ComPython probe: what does PowerFactory write when the contingency analysis screens (iopt_Linear = 3)?

Activate the project and study case, then run this whole file as a separate ComPython. Nothing has to be set in a
dialog. Send back the output window, or the log file named in the first and last lines.

It runs one small time sweep (3 hours from the start time of the ComStatsim, one contingency per line and two-winding
transformer): once full AC, then DC screening with several limits. PowerFactory recalculates a contingency in AC when a
loading reaches maxLoadAbs, or reaches maxLoad and has changed by stepLoad against the base case. stepLoad is what
keeps a network with a highly loaded base case from selecting every contingency. The screening failed with limits far
below the base case, so the limits are varied. For every run it lists the result objects, and for every row the flags b:inoconv and b:bbfail and how many values it holds.
The temporary contingency analysis (OA_probe*) is deleted and the study time is put back.
"""

import os
import time
from datetime import datetime

APP = None
LOG_PATH = None
PREFIX = "OA_probe"
HOURS = 3
# (maxLoadAbs, maxLoad, stepLoad) in % loading
SCREEN_LIMITS = ((100.0, 80.0, 0.0), (100.0, 80.0, 5.0), (100.0, 80.0, 20.0), (120.0, 80.0, 5.0), (75.0, 60.0, 5.0))
FLAGS = ("b:inoconv", "b:bbfail", "b:iterTotal", "b:isLinear", "b:number")
RESULT_ATTRIBUTES = ("p_rescnt", "p_rescntDC", "p_rescntAC", "p_resnk", "p_resvar", "p_recnt")
SETTINGS = ("iopt_Linear", "screeningMeth", "maxLoad", "maxLoadAbs", "stepLoad", "vmin", "vmax", "maxVolt", "loadmax",
            "loadmax_nk", "isPlannedOutages", "iEnableTS")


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


def describe(sub, show_values):
    """One ElmRes: rows (contingencies), variables, and how many cells hold a value."""
    sub.Load()
    try:
        rows, columns = sub.GetNumberOfRows(), sub.GetNumberOfColumns()
        variables = {}
        for index in range(columns):
            variables[sub.GetVariable(index)] = variables.get(sub.GetVariable(index), 0) + 1
        emit("    '{}' cnttime {}: {} rows, {} columns: {}".format(
            name_of(sub), get(sub, "cnttime"), rows, columns,
            ", ".join("{} x{}".format(name, number) for name, number in sorted(variables.items()))))
        if not show_values:
            return
        for row in range(rows):
            found = sub.GetObjectValue(row)
            outage = found[1] if found[0] == 0 else None
            summary = []
            for flag in FLAGS:
                for index in range(columns):
                    if sub.GetVariable(index) == flag:
                        code, value = sub.GetValue(row, index)
                        summary.append("{} {}".format(flag[2:], "{:g}".format(value) if code == 0 else "code {}".format(code)))
                        break
            for variable in ("c:loading", "m:u", "m:u1"):
                values, codes = [], {}
                for index in range(columns):
                    if sub.GetVariable(index) != variable:
                        continue
                    code, value = sub.GetValue(row, index)
                    codes[code] = codes.get(code, 0) + 1
                    if code == 0:
                        values.append(value)
                if codes:
                    summary.append("{}: {} values{}, codes {}".format(
                        variable, len(values),
                        " from {:.3f} to {:.3f}".format(min(values), max(values)) if values else "", codes))
            emit("      row {:>3} {:<28} {}".format(row, name_of(outage)[:28], "; ".join(summary) or "-"))
    finally:
        sub.Release()


def run(study_case, branches, label, method, limits, start):
    emit("")
    emit("=== {} (iopt_Linear {})".format(label, method))
    command = study_case.CreateObject("ComSimoutage", PREFIX + "_N1")
    try:
        for number, branch in enumerate(branches):
            outage = command.CreateObject("ComOutage", "c{:04d} {}".format(number, name_of(branch)))
            if outage.SetObjs([branch]) != 0:
                emit("  FAILED contingency for {}".format(name_of(branch)))
                return
        wanted = [("isPlannedOutages", 0), ("iopt_Linear", method)]
        if method == 3:
            wanted += [("screeningMeth", 0), ("maxLoadAbs", limits[0]), ("maxLoad", limits[1]),
                       ("stepLoad", limits[2])]
        wanted += [("loadmax", 0.0), ("loadmax_nk", 0.0), ("iEnableTS", 1), ("calcPeriod", 4), ("stepUnit", 2),
                   ("stepSize", 1)]
        times = [("startTime", start), ("endTime", start + HOURS * 3600)]
        if start > (get(command, "endTime") or 0):
            times.reverse()
        refused = [name for name, value in wanted + times if not write(command, name, value)]
        emit("  settings not taken: {}".format(", ".join(refused) or "none"))
        emit("  read back: {}".format(", ".join("{} = {!r}".format(name, get(command, name)) for name in SETTINGS)))
        began = time.monotonic()
        code = command.Execute()
        emit("  Execute returned {!r} after {:.1f} s".format(code, time.monotonic() - began))
        emit("  objects in the command: {}".format(", ".join(
            "{} ({})".format(name_of(item), item.GetClassName()) for item in command.GetContents("*") or []
            if item.GetClassName() != "ComOutage") or "only contingencies"))
        for attribute in RESULT_ATTRIBUTES:
            result = get(command, attribute)
            if result is None:
                emit("  {}: not there".format(attribute))
                continue
            subs = list(result.GetContents("*.ElmRes") or [])
            emit("  {}: '{}' with {} result object(s) inside".format(attribute, name_of(result), len(subs)))
            describe(result, False)
            for number, sub in enumerate(subs):
                describe(sub, number == 0)  # every row of the first time, shapes of the others
    except Exception as exc:
        emit("  FAILED {}: {}".format(type(exc).__name__, exc))
    finally:
        command.Delete()


def main():
    global APP, LOG_PATH
    import powerfactory

    APP = powerfactory.GetApplication()
    folder = os.path.join(os.path.expanduser("~"), "OutageAssessment", "probes")
    try:
        os.makedirs(folder, exist_ok=True)
        LOG_PATH = os.path.join(folder, "screening_{}.log".format(datetime.now().strftime("%y%m%d-%H%M%S")))
    except OSError:
        LOG_PATH = None
    emit("[screening probe] BEGIN")
    emit("Log file: {}".format(LOG_PATH or "could not be written"))
    study_case = APP.GetActiveStudyCase()
    qds = APP.GetFromStudyCase("ComStatsim") if study_case is not None else None
    start = get(qds, "startTime") if qds is not None else None
    if study_case is None or start is None:
        emit("FAILED no active study case or no ComStatsim start time")
        return
    branches = [branch for kind in ("ElmLne", "ElmTr2")
                for branch in APP.GetCalcRelevantObjects("*." + kind) or [] if get(branch, "outserv", 0) == 0]
    emit("start {}, {} h, {} contingencies".format(datetime.fromtimestamp(int(start)), HOURS, len(branches)))
    clock = APP.GetFromStudyCase("SetTime")
    before = [(name, get(clock, name)) for name in ("cDate", "cTime")] if clock is not None else []
    try:
        run(study_case, branches, "full AC", 0, None, int(start))
        for limits in SCREEN_LIMITS:
            run(study_case, branches, "DC screening, maxLoadAbs {:g}, maxLoad {:g}, stepLoad {:g}".format(*limits), 3, limits,
                int(start))
    finally:
        lost = [name for name, value in before if value is not None and get(clock, name) != value
                and not write(clock, name, value)]
        emit("")
        emit("study time: {}".format("NOT restored: " + ", ".join(lost) if lost else "as before"))
        left = [name_of(item) for item in study_case.GetContents("{}*".format(PREFIX)) or []]
        emit("temporary objects: {}".format(", ".join(left) or "removed"))
        emit("Log file: {}".format(LOG_PATH or "could not be written"))
        emit("[screening probe] END")


if __name__ == "__main__":
    main()
