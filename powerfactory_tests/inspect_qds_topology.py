"""Standalone ComPython probe: can PowerFactory tell which topology changes (switching) a QDS made?

Activate the study case with the configured quasi-dynamic simulation, then run this whole file as a separate
ComPython. Share the output-window lines from BEGIN to END.

Q1  ComStatsim options: which options control planned outages and their output (iopt_maint, iopt_action,
    iopt_rep and every option whose name or PowerFactory description mentions outages, switching, events,
    reports or output)? Printed with PowerFactory's own description and numeric value.
Q2  Output window: can a script read it (Application.GetOutputWindow, then GetContent or Save)? Which
    messages about switching and outages does it hold already (as message shapes, see Privacy)?
Q3  Variables: which variables do ElmCoup and StaSwitch (and ElmLne, ElmTr2, ElmTerm) offer that describe a
    switching or operating state, per namespace (e: parameter, c:/m:/b:/n:/s: results)? Plus the switch
    states now and a count of the planned outages.
Q4  EXECUTE_QDS = True only: one QDS exactly as configured.
    - Before: class-wide IntMon for the switch-state variables (SWITCH_VARIABLES, empty: the candidates from Q3)
      are added to the bound result object; SET_OUTPUT_OPTION writes OUTPUT_OPTION_VALUE into iopt_rep.
    - After: the output-window lines the run wrote (shapes), the switches whose on_off differs before/after, and
      per recorded switch column whether and when its value changes between time steps.
    - Then the IntMon are removed, iopt_rep and the study time are restored and read back.
    Set a SHORT period in the QDS first (a few days around a planned outage): every switch cell is read one by
    one. The run overwrites the normal QDS results as pressing Execute does. Planned outages are applied only when
    the QDS has them on (iopt_maint = 1); the probe does not change that.

Without EXECUTE_QDS nothing is calculated, created or changed.

Privacy: the output window shows only PowerFactory class, attribute and variable names, their descriptions,
numbers and message shapes (quoted names, paths and numbers replaced). Object names, paths, times and the full
output-window lines go to local files under ~/OutageAssessment/probes/qds_topology/<stamp>/ only.
"""

EXECUTE_QDS = False
SET_OUTPUT_OPTION = True  # only with EXECUTE_QDS: iopt_rep = OUTPUT_OPTION_VALUE for the run, restored afterwards
OUTPUT_OPTION = "iopt_rep"
OUTPUT_OPTION_VALUE = 1
SWITCH_VARIABLES = ()  # e.g. ("e:on_off", "c:on_off"); empty: the switch-state candidates Q3 finds
OUTPUT_DIRECTORY = ""  # empty: ~/OutageAssessment/probes/qds_topology
PROBE_VERSION = "1.0"

import csv
import json
import math
import os
import re
import sys
import time
from collections import Counter
from datetime import datetime
from pathlib import Path

SWITCH_CLASSES = ("ElmCoup", "StaSwitch")
STATE_CLASSES = SWITCH_CLASSES + ("ElmLne", "ElmTr2", "ElmTerm")
NAMESPACES = ("e", "c", "m", "b", "n", "s")
FIXED_OPTIONS = ("iopt_maint", "ciopt_maint", "iopt_action", "iopt_rep")
QDS_PATTERN = re.compile(r"maint|outage|ausfall|abschalt|switch|schalt|topolog|event|ereignis|action|aktion|"
                         r"report|output|ausgabe|protokoll|trace|verbose|message|meldung", re.I)
STATE_PATTERN = re.compile(r"on_?off|state|status|closed|open|switch|schalt|outserv|out of service|"
                           r"au(ss|ß)er betrieb|energi|isolat|connect|topolog|zustand", re.I)
SWITCH_CANDIDATE = re.compile(r"on_?off|state|closed|zustand", re.I)
MESSAGE_PATTERN = re.compile(r"switch|schalt|outage|ausfall|planned|geplant|open|clos|geöffnet|geschlossen|"
                             r"isolat|topolog|out of service|außer betrieb|in service|event|ereignis|action|aktion",
                             re.I)
MONITOR_PREFIX = "OA_probe_topology_"
ATTRIBUTE_NAME = re.compile(r"^(?:[a-z]{1,2}:)?[A-Za-z_][A-Za-z0-9_:]*$")


# ------------------------------- helpers -------------------------------

def attr(obj, name, default=None):
    try:
        return getattr(obj, name)
    except Exception:
        return default


def call(obj, method, *args, default=None):
    fn = attr(obj, method)
    if not callable(fn):
        return default
    try:
        return fn(*args)
    except Exception:
        return default


def number(value):
    if value is None or isinstance(value, bool):
        return None
    try:
        result = float(value)
    except (TypeError, ValueError, OverflowError):
        return None
    return result if math.isfinite(result) else None


def class_of(obj):
    return str(call(obj, "GetClassName", default="") or "") if obj is not None else ""


def name_of(obj):
    return str(attr(obj, "loc_name", "") or "") if obj is not None else ""


def path_of(obj):
    return str(call(obj, "GetFullName", default="") or name_of(obj)) if obj is not None else ""


def numeric_text(value):
    """Only numbers are printed; anything else could carry project data."""
    found = number(value)
    if found is None:
        return "<not numeric>" if value is not None else "<none>"
    return "{:g}".format(found)


def shape(line):
    """A message without its names, paths and numbers: what kind of message PowerFactory writes."""
    text = re.sub(r"'[^']*'|\"[^\"]*\"|«[^»]*»|<[^<>]*>", "<name>", str(line))
    text = re.sub(r"\\\S+", "<path>", text)
    text = re.sub(r"\d+(?:[.,:/-]\d+)*", "#", text)
    return " ".join(text.split())[:160]


def time_label(seconds):
    try:
        return time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(seconds))
    except (ValueError, OverflowError, OSError, TypeError):
        return str(seconds)


class Log:
    def __init__(self, app):
        self.printer = attr(app, "PrintPlain", print)
        self.lines = []

    def __call__(self, message):
        line = "[QDS topology probe] " + message
        self.lines.append(line)
        self.printer(line)


# ------------------------------- Q1 options -------------------------------

def catalogue(app, label, namespace):
    """{namespaced name: description} from PowerFactory's class catalogue; {} when it offers none."""
    records = {}
    try:
        raw = app.GetAvailableAttributesAsJson(label, "", 1, namespace, "description,data_type,unit")
        for entry in (json.loads(raw).get("attributes") or []):
            name = str(entry.get("name") or "").strip()
            space = str(entry.get("namespace") or namespace).strip() or namespace
            if not name:
                continue
            key = name if ":" in name else "{}:{}".format(space, name)
            meaning = " | ".join(str(item.get("description") or "") for item in entry.get("instances") or [])
            records[key] = " ".join(meaning.split())
        if records:
            return records
    except Exception:
        pass
    try:
        raw = app.GetAvailableAttributes(label, "", 1, namespace)
        for line in str(raw or "").splitlines():
            name = line.strip()
            if name and ATTRIBUTE_NAME.fullmatch(name):
                records[name if ":" in name else "{}:{}".format(namespace, name)] = ""
    except Exception:
        pass
    return records


def description(obj, name):
    for key in (name, name.split(":", 1)[-1]):
        text = call(obj, "GetAttributeDescription", key)
        if text:
            return " ".join(str(text).split())
    return ""


def read_option(obj, name):
    for key in (name.split(":", 1)[-1], name):
        try:
            return True, obj.GetAttribute(key)
        except Exception:
            continue
    return False, None


def inspect_options(app, qds, emit, found):
    records = catalogue(app, "ComStatsim", "e")
    emit("Q1 ComStatsim input catalogue: {} attributes".format(len(records)))
    names = {key for key, meaning in records.items() if QDS_PATTERN.search(key + " " + meaning)}
    names.update("e:" + name for name in FIXED_OPTIONS)
    if not records:
        try:
            names.update("e:" + name for name in dir(qds) if name.startswith("iopt_") and not name.startswith("_"))
        except Exception:
            pass
    options = {}
    for name in sorted(names):
        present, value = read_option(qds, name)
        meaning = records.get(name) or description(qds, name)
        if not present and not meaning:
            continue
        options[name] = {"value": value if number(value) is not None else None, "description": meaning}
        emit("OPTION ComStatsim.{} = {} | {}".format(name.split(":", 1)[-1], numeric_text(value) if present else
                                                     "<unreadable>", meaning or "<no description>"))
    found["options"] = options
    maint = number(options.get("e:iopt_maint", {}).get("value"))
    emit("Q1 planned outages in this QDS: {}".format(
        "ON (iopt_maint=1)" if maint == 1 else "OFF (iopt_maint={}) - a run applies no planned outage".format(
            numeric_text(maint)) if maint is not None else "unknown (iopt_maint unreadable)"))


# ------------------------------- Q2 output window -------------------------------

def output_lines(window, folder, tag):
    """(lines, how) of the output window; (None, reason) when it cannot be read."""
    if window is None:
        return None, "no output window object"
    for args in ((), (0,)):
        fn = attr(window, "GetContent")
        if not callable(fn):
            break
        try:
            content = fn(*args)
        except Exception:
            continue
        if isinstance(content, str):
            return content.splitlines(), "GetContent({})".format(", ".join(map(str, args)))
        if isinstance(content, (list, tuple)):
            return [str(line) for line in content], "GetContent({})".format(", ".join(map(str, args)))
    save = attr(window, "Save")
    if callable(save):
        target = folder / "output_window_{}_saved.txt".format(tag)
        try:
            save(str(target))
            if target.is_file():
                for encoding in ("utf-8-sig", "cp1252", "latin-1"):
                    try:
                        return target.read_text(encoding=encoding).splitlines(), "Save(path)"
                    except UnicodeDecodeError:
                        continue
        except Exception as exc:
            return None, "Save failed ({})".format(type(exc).__name__)
    return None, "neither GetContent nor Save returned the content"


def report_shapes(lines, emit, label):
    relevant = [line for line in lines if MESSAGE_PATTERN.search(line)]
    shapes = Counter(shape(line) for line in relevant)
    emit("{}: {} lines, {} about switching/outages, {} message shapes".format(
        label, len(lines), len(relevant), len(shapes)))
    for text, count in shapes.most_common():
        emit("  SHAPE x{}: {}".format(count, text))
    return relevant


def inspect_output_window(app, emit, folder, found):
    getter = attr(app, "GetOutputWindow")
    emit("Q2 Application.GetOutputWindow: {}".format("PRESENT" if callable(getter) else "ABSENT"))
    window = call(app, "GetOutputWindow") if callable(getter) else None
    if window is None:
        found["output_window"] = "unavailable"
        return None
    try:
        methods = sorted(name for name in dir(window) if not name.startswith("_") and callable(attr(window, name)))
    except Exception:
        methods = []
    emit("Q2 output window class {} | methods: {}".format(class_of(window) or type(window).__name__,
                                                          ", ".join(methods) or "<none listed>"))
    lines, how = output_lines(window, folder, "before")
    found["output_window"] = how
    if lines is None:
        emit("Q2 output window NOT readable: {}".format(how))
        return window
    emit("Q2 output window readable via {}".format(how))
    (folder / "output_window_before.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
    report_shapes(lines, emit, "Q2 current content")
    return window


# ------------------------------- Q3 variables and states -------------------------------

def inspect_variables(app, emit, found):
    candidates = []
    variables = {}
    for kind in STATE_CLASSES:
        sizes, matches = [], []
        for namespace in NAMESPACES:
            records = catalogue(app, kind, namespace)
            sizes.append("{} {}".format(namespace, len(records)))
            matches += sorted((key, meaning) for key, meaning in records.items()
                              if STATE_PATTERN.search(key + " " + meaning))
        emit("Q3 {}: catalogue {} | {} about state/switching".format(kind, ", ".join(sizes), len(matches)))
        for key, meaning in matches:
            emit("  VARIABLE {} {} | {}".format(kind, key, meaning or "<no description>"))
            variables.setdefault(kind, []).append({"name": key, "description": meaning})
            if kind in SWITCH_CLASSES and SWITCH_CANDIDATE.search(key + " " + meaning):
                candidates.append((kind, key))
    found["variables"] = variables
    found["switch_candidates"] = candidates
    emit("Q3 switch-state candidates for recording: {}".format(
        ", ".join("{} {}".format(kind, key) for kind, key in candidates) or "none found"))
    return candidates


def switch_states(app):
    """{path: (class, name, on_off)} of every calculation-relevant switch."""
    states = {}
    for kind in SWITCH_CLASSES:
        for switch in call(app, "GetCalcRelevantObjects", "*." + kind, default=None) or []:
            states[path_of(switch)] = (kind, name_of(switch), number(attr(switch, "on_off")))
    return states


def state_counts(states):
    counts = Counter((kind, {1.0: "closed", 0.0: "open"}.get(state, "unreadable")) for kind, _, state in states.values())
    return ", ".join("{} {} {}".format(kind, word, n) for (kind, word), n in sorted(counts.items())) or "none"


def inspect_planned_outages(app, emit, found):
    project = call(app, "GetActiveProject")
    outages = []
    for kind in ("IntPlannedout", "IntOutage"):
        outages += [item for item in (call(project, "GetContents", "*." + kind, 1, default=None) or [])
                    if class_of(item) == kind]
    active = [item for item in outages if number(attr(item, "outserv")) == 0]
    with_actions = [item for item in outages if call(item, "GetContents", "*", 0, default=None)]
    found["planned_outages"] = {"total": len(outages), "not_ignored": len(active), "with_contents": len(with_actions),
                                "classes": dict(Counter(class_of(item) for item in outages))}
    emit("Q3 planned outages in the project: {} ({}), not ignored {}, with actions inside {}".format(
        len(outages), ", ".join("{} {}".format(k, n) for k, n in sorted(found["planned_outages"]["classes"].items()))
        or "-", len(active), len(with_actions)))


# ------------------------------- Q4 run -------------------------------

def add_monitor(result, kind, variables, emit):
    monitor = call(result, "CreateObject", "IntMon", MONITOR_PREFIX + kind)
    if class_of(monitor) != "IntMon":
        emit("Q4 IntMon for {} could not be created".format(kind))
        return None
    try:
        monitor.classnm = kind
    except Exception:
        call(monitor, "SetAttribute", "classnm", kind)
    for variable in variables:
        adder = attr(monitor, "AddVar")
        try:
            if callable(adder):
                adder(variable)
            else:
                monitor.vars = list(attr(monitor, "vars", []) or []) + [variable]
        except Exception as exc:
            emit("Q4 IntMon {} refused {} ({})".format(kind, variable, type(exc).__name__))
    selected = [str(item) for item in (attr(monitor, "vars", []) or [])]
    emit("Q4 IntMon {} class-wide | requested {} | read back {}".format(
        kind, ", ".join(variables), ", ".join(selected) or "<empty>"))
    return monitor


def analyse_result(result, watched, emit, folder):
    """Per switch column of the result: does its value change between time steps, and when."""
    if result is None:
        emit("Q4 no result object to analyse")
        return {}
    code = call(result, "Load", default="failed")
    if code == "failed" or number(code) not in (None, 0.0):
        emit("Q4 result object could not be loaded")
        return {}
    try:
        rows = int(number(call(result, "GetNumberOfRows")) or 0)
        columns = int(number(call(result, "GetNumberOfColumns")) or 0)
        emit("Q4 result object: class {} | {} rows x {} columns".format(class_of(result), rows, columns))

        def value(row, column):
            raw = call(result, "GetValue", row, column)
            if isinstance(raw, (tuple, list)):
                return number(raw[1]) if len(raw) > 1 and number(raw[0]) == 0.0 else None
            return number(raw)

        times = [value(row, -1) for row in range(rows)]
        recorded = Counter(str(call(result, "GetVariable", column, default="")) for column in range(columns))
        emit("Q4 recorded variables: {}".format(", ".join("{} x{}".format(k, n) for k, n in sorted(recorded.items()))))
        stats = {}
        changes = []
        for column in range(columns):
            owner = call(result, "GetObject", column)
            kind, variable = class_of(owner), str(call(result, "GetVariable", column, default=""))
            if kind not in SWITCH_CLASSES and variable not in watched:
                continue
            series = [value(row, column) for row in range(rows)]
            entry = stats.setdefault((kind or "<none>", variable), Counter())
            entry["columns"] += 1
            distinct = {item for item in series if item is not None}
            entry["with_value"] += bool(distinct)
            changed = [(row, series[row - 1], series[row]) for row in range(1, rows) if series[row] != series[row - 1]]
            entry["changing_columns"] += bool(changed)
            entry["changes"] += len(changed)
            for row, before, after in changed:
                changes.append([time_label(times[row]) if times[row] is not None else row, kind, name_of(owner),
                                variable, "" if before is None else before, "" if after is None else after,
                                path_of(owner)])
        for (kind, variable), entry in sorted(stats.items()):
            emit("Q4 {} {}: {} columns, {} with values, {} change between time steps, {} changes in total".format(
                kind, variable, entry["columns"], entry["with_value"], entry["changing_columns"], entry["changes"]))
        if not stats:
            emit("Q4 the result object records no switch column")
        with (folder / "switch_changes.csv").open("w", encoding="utf-8-sig", newline="") as stream:
            writer = csv.writer(stream)
            writer.writerow(["time", "class", "name", "variable", "from", "to", "path"])
            writer.writerows(changes)
        return {"{} {}".format(*key): dict(entry) for key, entry in stats.items()}
    finally:
        call(result, "Release")


def execute(app, qds, window, candidates, emit, folder, found):
    study_case = app.GetActiveStudyCase()
    saved = []  # (label, getter, setter, original), appended BEFORE a write
    monitors = []
    try:
        clocks = study_case.GetContents("*.SetTime", 0) if study_case is not None else []
        if not clocks:
            raise RuntimeError("No SetTime in the active study case; QDS not executed.")
        clock = clocks[0]
        for key in ("cDate", "cTime"):
            saved.append(("SetTime." + key, lambda k=key: clock.GetAttribute(k),
                          lambda v, k=key: clock.SetAttribute(k, v), clock.GetAttribute(key)))
        result = attr(qds, "results")
        wanted = {}
        for kind, variable in (candidates if not SWITCH_VARIABLES else
                               [(kind, variable) for kind in SWITCH_CLASSES for variable in SWITCH_VARIABLES]):
            wanted.setdefault(kind, []).append(variable)
        if result is None:
            emit("Q4 ComStatsim.results is empty: PowerFactory binds its own result object during the run, so no "
                 "switch variable can be added; only its default recording is analysed")
        elif not wanted:
            emit("Q4 no switch-state variable to record (none found in Q3, SWITCH_VARIABLES empty)")
        else:
            for kind, variables in sorted(wanted.items()):
                monitor = add_monitor(result, kind, variables, emit)
                if monitor is not None:
                    monitors.append(monitor)
        if SET_OUTPUT_OPTION:
            present, original = read_option(qds, OUTPUT_OPTION)
            if not present:
                emit("Q4 ComStatsim.{} unreadable; left as it is".format(OUTPUT_OPTION))
            else:
                saved.append(("ComStatsim." + OUTPUT_OPTION, lambda: qds.GetAttribute(OUTPUT_OPTION),
                              lambda v: qds.SetAttribute(OUTPUT_OPTION, v), original))
                qds.SetAttribute(OUTPUT_OPTION, OUTPUT_OPTION_VALUE)
                emit("Q4 ComStatsim.{}: {} -> {} for the run".format(
                    OUTPUT_OPTION, numeric_text(original), numeric_text(qds.GetAttribute(OUTPUT_OPTION))))
        before_states = switch_states(app)
        before_lines, _ = output_lines(window, folder, "run_before")
        emit("Q4 EXECUTE: one QDS as configured; its normal results are overwritten")
        started = time.monotonic()
        code = qds.Execute()
        emit("Q4 EXECUTE return {} after {:.1f} s".format(numeric_text(code), time.monotonic() - started))
        after_lines, _ = output_lines(window, folder, "run_after")
        if after_lines is not None:
            new = after_lines[len(before_lines):] if before_lines is not None and \
                after_lines[:len(before_lines)] == before_lines else after_lines
            (folder / "output_window_run.txt").write_text("\n".join(new) + "\n", encoding="utf-8")
            relevant = report_shapes(new, emit, "Q4 output of the run")
            found["run_output_lines"] = len(new)
            found["run_output_relevant"] = len(relevant)
        else:
            emit("Q4 output of the run: output window not readable")
        after_states = switch_states(app)
        changed = [(path, before_states[path], after_states[path]) for path in before_states
                   if path in after_states and before_states[path][2] != after_states[path][2]]
        emit("Q4 switches: before {} | after {} | changed by the run {}".format(
            state_counts(before_states), state_counts(after_states), len(changed)))
        with (folder / "switch_states.csv").open("w", encoding="utf-8-sig", newline="") as stream:
            writer = csv.writer(stream)
            writer.writerow(["class", "name", "on_off_before", "on_off_after", "changed", "path"])
            for path, (kind, name, state) in sorted(before_states.items()):
                after = after_states.get(path, (kind, name, None))[2]
                writer.writerow([kind, name, state, after, state != after, path])
        found["switches_changed_by_run"] = len(changed)
        watched = {variable for variables in wanted.values() for variable in variables}
        found["recorded_switch_columns"] = analyse_result(attr(qds, "results"), watched, emit, folder)
    finally:
        for monitor in monitors:
            try:
                monitor.Delete()
                emit("RESTORE IntMon {}: removed".format(name_of(monitor) or "?"))
            except Exception as exc:
                emit("RESTORE IntMon: FAILED ({})".format(type(exc).__name__))
        problems = []
        for label, getter, setter, original in reversed(saved):
            try:
                setter(original)
                if getter() != original:
                    raise RuntimeError("read back differs")
                emit("RESTORE {}: VERIFIED".format(label))
            except Exception as exc:
                problems.append(label)
                emit("RESTORE {}: FAILED ({})".format(label, exc))
        if problems:
            raise RuntimeError("Restoring failed: " + ", ".join(problems))


# ------------------------------- main -------------------------------

def run(app, folder):
    emit = Log(app)
    found = {"version": PROBE_VERSION, "execute": EXECUTE_QDS}
    emit("BEGIN version={} | Python {}.{} | execute={}".format(
        PROBE_VERSION, sys.version_info.major, sys.version_info.minor, EXECUTE_QDS))
    status = "FAILED"
    try:
        emit("INTERFACE version {}".format(call(app, "GetInterfaceVersion", default="unavailable")))
        study_case = app.GetActiveStudyCase()
        if study_case is None:
            raise RuntimeError("Activate the study case with the configured QDS first.")
        # GetFromStudyCase would create a missing command; look for an existing one instead.
        commands = study_case.GetContents("*.ComStatsim", 0) or []
        if not commands:
            raise RuntimeError("No ComStatsim in the active study case; configure the QDS first.")
        qds = commands[0]
        inspect_options(app, qds, emit, found)
        window = inspect_output_window(app, emit, folder, found)
        candidates = inspect_variables(app, emit, found)
        states = switch_states(app)
        emit("Q3 calculation-relevant switches now: {}".format(state_counts(states)))
        inspect_planned_outages(app, emit, found)
        if EXECUTE_QDS:
            execute(app, qds, window, candidates, emit, folder, found)
            status = "EXECUTED"
        else:
            status = "INSPECTED"
            emit("Q4 skipped (EXECUTE_QDS=False): nothing calculated or changed")
        return found
    except BaseException as exc:
        emit("ERROR {}: {}".format(type(exc).__name__, exc))
        raise
    finally:
        found["status"] = status
        emit("END status={} | local files: {}".format(status, folder))
        (folder / "probe.log").write_text("\n".join(emit.lines) + "\n", encoding="utf-8")
        with (folder / "findings.json").open("w", encoding="utf-8") as stream:
            json.dump(found, stream, ensure_ascii=False, indent=2, default=str)


def main(app=None, output_directory=None):
    if app is None:
        try:
            import powerfactory
            app = powerfactory.GetApplication()
        except ImportError as exc:
            raise RuntimeError("Run this file as a ComPython inside PowerFactory.") from exc
    if app is None:
        raise RuntimeError("No running PowerFactory application is available.")
    directory = OUTPUT_DIRECTORY if output_directory is None else output_directory
    base = Path(os.path.expandvars(directory)).expanduser() if directory else \
        Path.home() / "OutageAssessment" / "probes" / "qds_topology"
    folder = base / datetime.now().strftime("%y%m%d-%H%M%S")
    suffix = 1
    while folder.exists():
        suffix += 1
        folder = base / "{}_{}".format(datetime.now().strftime("%y%m%d-%H%M%S"), suffix)
    folder.mkdir(parents=True)
    return run(app, folder)


if __name__ == "__main__":
    main()
