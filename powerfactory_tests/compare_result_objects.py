"""Standalone ComPython: compare your own QDS results with the copies Outage Assessment keeps.

Calculate a scenario yourself in PowerFactory (the reference without outages, or a case with its planned
outages), keep its ElmRes and enter it in PAIRS together with the copy Outage Assessment kept for the same
scenario (OA_<yymmdd-HHMMSS>_REF or OA_<yymmdd-HHMMSS>_<case id>). Then run this whole file as a separate
ComPython. Every pair is compared value by value:

- series (columns) are matched by recorded object (full path) and variable, never by position; variables of
  the calculation itself (b:noconv and the like, recorded for the ElmRes or a Com* object) by class and variable;
- time steps (rows) are matched by their time stamp to the millisecond, never by position;
- two values are equal when |manual - automatic| <= max(absolute, relative * max(|manual|, |automatic|)),
  with ABS_TOL / REL_TOL or the pair VARIABLE_TOLERANCES names for the variable;
- no value on both sides (NaN, not recorded, unreadable) is equal; a value on one side only is a difference.

The report lists every difference: the series only one side records, time steps only one side has, the
non-converged steps of each side, statistics per class and variable, the time windows with differences and
every differing series with its largest deviation and the windows where it differs. Nothing is shortened;
series without differences are counted in the report and listed in series.csv.

Nothing is calculated, created or changed in the project except one temporary IntVec in the active study
case that reads whole columns at once; it is deleted at the end. Load/Release only open and close result
access. Files go to ~/OutageAssessment/result_comparisons/<yymmdd-HHMMSS>/ (report.txt, summary.json and one
folder of CSV files per pair); the output window shows the verdict of every pair and the report path.
Standard library only. n-1 results (_N1/_N1P) are not compared yet.
"""

# ------------------------------ EDIT THESE PAIRS ------------------------------
# (manual result, automatic result, label): a short name is searched in the active study case first, then
# in the active project; a full GetFullName() path is accepted too. The label is optional.
# With PAIRS empty, the output window lists every ElmRes of the active study case and project.
PAIRS = [
    # ("MAN_REF", "OA_261123-101500_REF", "Reference"),
    # ("MAN_C1", "OA_261123-101500_C1", "C1 line outage"),
]
ABS_TOL = 1e-6
REL_TOL = 1e-4
# Per variable (absolute, relative), overriding ABS_TOL / REL_TOL, e.g. {"m:u": (1e-6, 1e-5), "c:loading": (1e-3, 1e-4)}
VARIABLE_TOLERANCES = {}
WRITE_DEVIATING_CELLS = True  # every differing cell to deviating_cells.csv (large for systematic differences)
OUTPUT_DIRECTORY = ""  # empty: ~/OutageAssessment/result_comparisons
# ------------------------------------------------------------------------------
PROGRESS_SECONDS = 5.0
COMPARER_VERSION = "1.0"

import bisect
import csv
import json
import math
import os
import re
import time
import traceback
from collections import Counter
from datetime import datetime
from pathlib import Path


TIME_VARIABLES = ("b:tnow", "t", "time")
TIME_UNITS = {"s": 1.0, "sec": 1.0, "second": 1.0, "seconds": 1.0, "min": 60.0, "minute": 60.0,
              "minutes": 60.0, "h": 3600.0, "hr": 3600.0, "hour": 3600.0, "hours": 3600.0, "d": 86400.0,
              "day": 86400.0, "days": 86400.0}
# As in main.py: a time axis from ten years on holds absolute epoch time, below that elapsed time.
ABSOLUTE_SECONDS = 87600.0 * 3600.0
NONCONVERGED_VARIABLE = "b:noconv"
BUFFER_NAME = "OA_compare_column_buffer"

EQUAL = "EQUAL"
DEVIATION = "DEVIATION"
ONLY_MANUAL = "VALUE ONLY IN MANUAL"
ONLY_AUTOMATIC = "VALUE ONLY IN AUTOMATIC"
BOTH_MISSING = "NO VALUE ON BOTH SIDES"
CELL_KINDS = (EQUAL, DEVIATION, ONLY_MANUAL, ONLY_AUTOMATIC, BOTH_MISSING)

VERDICT_EQUAL = "EQUAL"
VERDICT_STRUCTURE = "EQUAL VALUES, STRUCTURE DIFFERS"
VERDICT_DIFFERENT = "DIFFERENT"
VERDICT_NOT_COMPARABLE = "NOT COMPARABLE"
VERDICT_ERROR = "ERROR"
VERDICT_ORDER = (VERDICT_EQUAL, VERDICT_STRUCTURE, VERDICT_DIFFERENT, VERDICT_NOT_COMPARABLE, VERDICT_ERROR)

SERIES_EQUAL = "EQUAL"
SERIES_DEVIATING = "DEVIATING"
SERIES_MISSING = "VALUES MISSING ON ONE SIDE"


class ComparisonError(Exception):
    pass


# ------------------------------- PowerFactory access -------------------------------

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
    """A finite float; None for NaN, infinity, None and anything that is no number."""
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
    if obj is None:
        return ""
    return str(call(obj, "GetFullName", default="") or name_of(obj))


def is_calculation_object(obj):
    """Columns of the calculation itself: their owner differs between two result objects of the same scenario."""
    kind = class_of(obj)
    return obj is None or kind in ("ElmRes", "IntCase") or kind.startswith("Com")


def series_key(obj, variable):
    if is_calculation_object(obj):
        return ("<{}>".format(class_of(obj) or "no object"), variable)
    return (path_of(obj), variable)


def result_objects(scope):
    try:
        found = scope.GetContents("*.ElmRes", 1)
    except Exception:
        return []
    return [obj for obj in (found or []) if class_of(obj) == "ElmRes"]


def scopes(app):
    return [scope for scope in (call(app, "GetActiveStudyCase"), call(app, "GetActiveProject")) if scope is not None]


def find_result(app, name):
    """Exact name in the active study case first, then the active project; or a full path."""
    wanted = str(name or "").strip()
    if not wanted:
        raise ComparisonError("A result name in PAIRS is empty.")
    normalized = wanted.replace("/", "\\")
    for scope in scopes(app):
        matches = {}
        for obj in result_objects(scope):
            if wanted in (name_of(obj), name_of(obj) + ".ElmRes") or normalized == path_of(obj).replace("/", "\\"):
                matches[path_of(obj)] = obj
        if len(matches) > 1:
            raise ComparisonError("More than one ElmRes matches {!r}; enter its full path instead:\n{}".format(
                wanted, "\n".join("  " + path for path in sorted(matches))))
        if matches:
            return next(iter(matches.values()))
    raise ComparisonError("No ElmRes named {!r} in the active study case or the active project.".format(wanted))


def available_results(app):
    return sorted({path_of(obj) for scope in scopes(app) for obj in result_objects(scope)})


def cell(elmres, row, column):
    try:
        raw = elmres.GetValue(row, column)
    except Exception:
        return None
    if isinstance(raw, (tuple, list)):
        if len(raw) < 2 or number(raw[0]) != 0.0:
            return None
        raw = raw[1]
    return number(raw)


class ColumnReader:
    """Whole columns via ElmRes.GetColumnValues into one temporary IntVec; cell by cell where that fails."""

    def __init__(self, app):
        self.vector = None
        self.bulk_columns = self.cell_columns = 0
        case = call(app, "GetActiveStudyCase")
        vector = call(case, "CreateObject", "IntVec", BUFFER_NAME) if case is not None else None
        if class_of(vector) == "IntVec":
            self.vector = vector

    def read(self, elmres, column, rows):
        if self.vector is not None:
            code = number(call(elmres, "GetColumnValues", self.vector, column))
            values = attr(self.vector, "V")
            if code == 0.0 and isinstance(values, (list, tuple)) and len(values) == rows:
                self.bulk_columns += 1
                return [number(value) for value in values]
        self.cell_columns += 1
        return [cell(elmres, row, column) for row in range(rows)]

    def close(self):
        vector, self.vector = self.vector, None
        if vector is not None:
            call(vector, "Delete")


# ------------------------------- one result object -------------------------------

def time_key(seconds):
    return int(round(seconds * 1000.0))


def time_label(seconds, absolute):
    if absolute:
        try:
            return time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(seconds))
        except (ValueError, OverflowError, OSError):
            pass
    return "{:g} h".format(seconds / 3600.0)


def duration_text(seconds):
    for size, unit in ((86400.0, "d"), (3600.0, "h"), (60.0, "min")):
        if seconds >= size and math.isclose(seconds / size, round(seconds / size), abs_tol=1e-9):
            return "{:g} {}".format(round(seconds / size), unit)
    return "{:g} s".format(seconds)


class Side:
    """One loaded result object: its series by key and its time axis."""

    def __init__(self, role, obj):
        self.role, self.obj = role, obj
        self.name, self.path = name_of(obj), path_of(obj)
        self.loaded = False
        self.rows = self.columns = 0
        self.series = {}
        self.duplicates = []
        self.time_column = -1
        self.time_unit = ""
        self.seconds = []
        self.row_of = {}
        self.absolute = False
        self.noconv_rows = []

    def open(self, reader):
        try:
            code = self.obj.Load()
        except Exception as exc:
            raise ComparisonError("The {} result {} could not be loaded: {}".format(self.role, self.path, exc)) from None
        self.loaded = True
        if number(code) not in (None, 0.0):
            raise ComparisonError("The {} result {} could not be loaded (Load returned {}).".format(
                self.role, self.path, code))
        self.rows = int(number(call(self.obj, "GetNumberOfRows")) or 0)
        self.columns = int(number(call(self.obj, "GetNumberOfColumns")) or 0)
        if self.rows <= 0 or self.columns <= 0:
            raise ComparisonError("The {} result {} holds no values ({} rows, {} columns); was it calculated?".format(
                self.role, self.path, self.rows, self.columns))
        explicit = None
        noconv_column = None
        for column in range(self.columns):
            variable = str(call(self.obj, "GetVariable", column, default="") or "")
            if explicit is None and variable.lower() in TIME_VARIABLES:
                explicit = column
                continue
            owner = call(self.obj, "GetObject", column)
            calculation = is_calculation_object(owner)
            info = {"column": column, "class": class_of(owner) or "(no object)",
                    "name": name_of(owner) or ("(calculation)" if calculation else ""),
                    "path": path_of(owner) or "(no object)", "variable": variable,
                    "unit": str(call(self.obj, "GetUnit", column, default="") or "")}
            key = series_key(owner, variable)
            if key in self.series:
                self.duplicates.append(dict(info, first_column=self.series[key]["column"]))
                continue
            self.series[key] = info
            if variable == NONCONVERGED_VARIABLE and noconv_column is None:
                noconv_column = column
        self.time_column = -1 if explicit is None else explicit
        self.time_unit = str(call(self.obj, "GetUnit", self.time_column, default="") or "").strip()
        factor = TIME_UNITS.get(self.time_unit.lower().replace(" ", ""))
        if factor is None:
            raise ComparisonError("The time axis of the {} result {} has the unit {!r}; s, min, h or d are read.".format(
                self.role, self.path, self.time_unit))
        raw = reader.read(self.obj, self.time_column, self.rows)
        for row, value in enumerate(raw):
            if value is None:
                raise ComparisonError("The {} result {} has no time value in row {}.".format(self.role, self.path, row))
        self.seconds = [value * factor for value in raw]
        if any(later <= earlier for earlier, later in zip(self.seconds, self.seconds[1:])):
            raise ComparisonError("The time axis of the {} result {} is not strictly increasing.".format(
                self.role, self.path))
        self.absolute = self.seconds[0] >= ABSOLUTE_SECONDS
        self.row_of = {time_key(seconds): row for row, seconds in enumerate(self.seconds)}
        if noconv_column is not None:
            self.noconv_rows = [row for row, value in enumerate(reader.read(self.obj, noconv_column, self.rows))
                                if value is not None and value != 0]

    def release(self):
        if self.loaded:
            call(self.obj, "Release")
            self.loaded = False

    def label(self, row):
        return time_label(self.seconds[row], self.absolute)

    def windows(self, rows):
        return [{"from": self.label(first), "to": self.label(last), "steps": last - first + 1}
                for first, last in runs(rows)]

    def describe(self):
        steps = Counter(round(later - earlier, 3) for earlier, later in zip(self.seconds, self.seconds[1:]))
        return {"name": self.name, "path": self.path, "rows": self.rows, "columns": self.columns,
                "series": len(self.series), "time_column": self.time_column, "time_unit": self.time_unit,
                "first_time": self.label(0) if self.seconds else "", "last_time": self.label(-1) if self.seconds else "",
                "absolute_time": self.absolute,
                "time_steps": ", ".join("{} x {}".format(duration_text(size), count)
                                        for size, count in sorted(steps.items())) or "-",
                "duplicated_columns": len(self.duplicates),
                "nonconverged_steps": len(self.noconv_rows), "nonconverged_windows": self.windows(self.noconv_rows)}


def runs(indices):
    """Contiguous runs of sorted indices as (first, last)."""
    found = []
    for index in indices:
        if found and index == found[-1][1] + 1:
            found[-1][1] = index
        else:
            found.append([index, index])
    return [tuple(run) for run in found]


# ------------------------------- comparison -------------------------------

def tolerance(variable):
    return VARIABLE_TOLERANCES.get(variable, (ABS_TOL, REL_TOL))


def compare_values(manual, automatic, abs_tol, rel_tol):
    """(kind, absolute deviation, relative deviation, deviation / allowed deviation)."""
    if manual is None and automatic is None:
        return BOTH_MISSING, None, None, None
    if automatic is None:
        return ONLY_MANUAL, None, None, None
    if manual is None:
        return ONLY_AUTOMATIC, None, None, None
    diff = abs(manual - automatic)
    scale = max(abs(manual), abs(automatic))
    relative = diff / scale if scale > 0 else 0.0
    allowed = max(abs_tol, rel_tol * scale)
    ratio = diff / allowed if allowed > 0 else (math.inf if diff > 0 else 0.0)
    return (DEVIATION if diff > allowed else EQUAL), diff, relative, ratio


def series_sort_key(info):
    return (info["class"].casefold(), info["path"].casefold(), info["variable"])


def compare_loaded(manual, automatic, reader, folder, progress):
    manual_keys, automatic_keys = set(manual.series), set(automatic.series)
    common = sorted(manual_keys & automatic_keys, key=lambda key: series_sort_key(manual.series[key]))
    only_manual = sorted((manual.series[key] for key in manual_keys - automatic_keys), key=series_sort_key)
    only_automatic = sorted((automatic.series[key] for key in automatic_keys - manual_keys), key=series_sort_key)
    unit_differs = [(manual.series[key], automatic.series[key]) for key in common
                    if manual.series[key]["unit"] != automatic.series[key]["unit"]]
    write_csv(folder / "series_only_manual.csv", ["class", "name", "variable", "unit", "column", "path"],
              [[i["class"], i["name"], i["variable"], i["unit"], i["column"], i["path"]] for i in only_manual])
    write_csv(folder / "series_only_automatic.csv", ["class", "name", "variable", "unit", "column", "path"],
              [[i["class"], i["name"], i["variable"], i["unit"], i["column"], i["path"]] for i in only_automatic])

    common_times = sorted(set(manual.row_of) & set(automatic.row_of))
    times_only_manual = sorted(manual.row_of[key] for key in set(manual.row_of) - set(automatic.row_of))
    times_only_automatic = sorted(automatic.row_of[key] for key in set(automatic.row_of) - set(manual.row_of))
    write_csv(folder / "times_only_manual.csv", ["row", "time"], [[row, manual.label(row)] for row in times_only_manual])
    write_csv(folder / "times_only_automatic.csv", ["row", "time"],
              [[row, automatic.label(row)] for row in times_only_automatic])
    manual_rows = [manual.row_of[key] for key in common_times]
    automatic_rows = [automatic.row_of[key] for key in common_times]
    labels = [manual.label(row) for row in manual_rows]
    steps = len(common_times)

    step_deviating, step_missing = [0] * steps, [0] * steps
    step_ratio, step_worst = [0.0] * steps, [None] * steps
    totals = Counter()
    records = []
    cells_stream = (folder / "deviating_cells.csv").open("w", encoding="utf-8-sig", newline="") \
        if WRITE_DEVIATING_CELLS else None
    try:
        cells = csv.writer(cells_stream) if cells_stream is not None else None
        if cells is not None:
            cells.writerow(["time", "kind", "class", "name", "variable", "manual", "automatic", "abs_deviation",
                            "rel_deviation", "deviation_per_tolerance", "manual_row", "automatic_row", "path"])
        for position, key in enumerate(common if steps else []):
            m_info, a_info = manual.series[key], automatic.series[key]
            m_values = reader.read(manual.obj, m_info["column"], manual.rows)
            a_values = reader.read(automatic.obj, a_info["column"], automatic.rows)
            abs_tol, rel_tol = tolerance(key[1])
            counts = Counter()
            issues = []
            worst = None
            max_abs = max_rel = None
            sum_abs = 0.0
            for step in range(steps):
                m_value, a_value = m_values[manual_rows[step]], a_values[automatic_rows[step]]
                kind, diff, relative, ratio = compare_values(m_value, a_value, abs_tol, rel_tol)
                counts[kind] += 1
                if diff is not None:
                    sum_abs += diff
                    if max_abs is None or diff > max_abs:
                        max_abs = diff
                    if max_rel is None or relative > max_rel:
                        max_rel = relative
                    if worst is None or ratio > worst["ratio"]:
                        worst = {"ratio": ratio, "step": step, "manual": m_value, "automatic": a_value,
                                 "abs": diff, "rel": relative}
                if kind in (EQUAL, BOTH_MISSING):
                    continue
                issues.append(step)
                if kind == DEVIATION:
                    step_deviating[step] += 1
                    if ratio > step_ratio[step]:
                        step_ratio[step], step_worst[step] = ratio, position
                else:
                    step_missing[step] += 1
                if cells is not None:
                    cells.writerow([labels[step], kind, m_info["class"], m_info["name"], key[1], csv_number(m_value),
                                    csv_number(a_value), csv_number(diff), csv_number(relative), csv_number(ratio),
                                    manual_rows[step], automatic_rows[step], m_info["path"]])
            totals.update(counts)
            compared = counts[EQUAL] + counts[DEVIATION]
            status = SERIES_DEVIATING if counts[DEVIATION] else (
                SERIES_MISSING if counts[ONLY_MANUAL] or counts[ONLY_AUTOMATIC] else SERIES_EQUAL)
            records.append({
                "position": position, "class": m_info["class"], "name": m_info["name"], "path": m_info["path"],
                "variable": key[1], "unit_manual": m_info["unit"], "unit_automatic": a_info["unit"],
                "column_manual": m_info["column"], "column_automatic": a_info["column"],
                "abs_tol": abs_tol, "rel_tol": rel_tol, "status": status, "counts": counts,
                "compared": compared, "max_abs": max_abs, "max_rel": max_rel,
                "mean_abs": sum_abs / compared if compared else None, "worst": worst, "issue_runs": runs(issues),
                "first_issue": labels[issues[0]] if issues else "", "last_issue": labels[issues[-1]] if issues else ""})
            progress("series {}/{} compared.".format(position + 1, len(common)))
    finally:
        if cells_stream is not None:
            cells_stream.close()

    flagged = [step for step in range(steps) if step_deviating[step] or step_missing[step]]
    windows = []
    for first, last in runs(flagged):
        worst_step = max(range(first, last + 1), key=lambda step: step_ratio[step])
        windows.append({"first": first, "last": last, "from": labels[first], "to": labels[last],
                        "steps": last - first + 1, "series": 0,
                        "deviating_cells": sum(step_deviating[first:last + 1]),
                        "one_sided_cells": sum(step_missing[first:last + 1]),
                        "max_ratio": step_ratio[worst_step],
                        "worst_series": step_worst[worst_step], "worst_time": labels[worst_step]})
    starts = [window["first"] for window in windows]
    for record in records:
        hit = {bisect.bisect_right(starts, first) - 1 for first, _ in record["issue_runs"]}
        for index in hit:
            windows[index]["series"] += 1
        record["windows"] = [{"from": labels[first], "to": labels[last], "steps": last - first + 1}
                             for first, last in record["issue_runs"]]
    by_position = {record["position"]: record for record in records}
    for window in windows:
        window["worst_series"] = series_title(by_position[window["worst_series"]]) \
            if window["worst_series"] is not None else "-"

    write_csv(folder / "time_steps.csv",
              ["time", "manual_row", "automatic_row", "deviating_series", "one_sided_series",
               "max_deviation_per_tolerance", "worst_series"],
              [[labels[step], manual_rows[step], automatic_rows[step], step_deviating[step], step_missing[step],
                csv_number(step_ratio[step]),
                series_title(by_position[step_worst[step]]) if step_worst[step] is not None else ""]
               for step in range(steps)])
    write_csv(folder / "series.csv",
              ["status", "class", "name", "variable", "unit_manual", "unit_automatic", "steps_compared",
               "equal", "deviating", "only_manual", "only_automatic", "no_value_both", "max_abs_deviation",
               "max_rel_deviation", "mean_abs_deviation", "worst_deviation_per_tolerance", "worst_time",
               "worst_manual", "worst_automatic", "abs_tol", "rel_tol", "first_difference", "last_difference",
               "difference_windows", "column_manual", "column_automatic", "path"],
              [[r["status"], r["class"], r["name"], r["variable"], r["unit_manual"], r["unit_automatic"],
                r["compared"], r["counts"][EQUAL], r["counts"][DEVIATION], r["counts"][ONLY_MANUAL],
                r["counts"][ONLY_AUTOMATIC], r["counts"][BOTH_MISSING], csv_number(r["max_abs"]),
                csv_number(r["max_rel"]), csv_number(r["mean_abs"]),
                csv_number(r["worst"]["ratio"]) if r["worst"] else "", labels[r["worst"]["step"]] if r["worst"] else "",
                csv_number(r["worst"]["manual"]) if r["worst"] else "",
                csv_number(r["worst"]["automatic"]) if r["worst"] else "", r["abs_tol"], r["rel_tol"],
                r["first_issue"], r["last_issue"], window_text(r["windows"]), r["column_manual"],
                r["column_automatic"], r["path"]] for r in records])

    groups = {}
    for record in records:
        group = groups.setdefault((record["class"], record["variable"]), {
            "class": record["class"], "variable": record["variable"], "unit": record["unit_manual"], "series": 0,
            "equal_series": 0, "deviating_series": 0, "missing_series": 0, "cells": Counter(),
            "max_abs": None, "max_rel": None, "worst": None, "worst_series": "", "worst_time": ""})
        group["series"] += 1
        group[{SERIES_EQUAL: "equal_series", SERIES_DEVIATING: "deviating_series",
               SERIES_MISSING: "missing_series"}[record["status"]]] += 1
        group["cells"].update(record["counts"])
        for name in ("max_abs", "max_rel"):
            if record[name] is not None and (group[name] is None or record[name] > group[name]):
                group[name] = record[name]
        if record["worst"] and (group["worst"] is None or record["worst"]["ratio"] > group["worst"]):
            group["worst"] = record["worst"]["ratio"]
            group["worst_series"] = series_title(record)
            group["worst_time"] = labels[record["worst"]["step"]]
    by_variable = sorted(groups.values(), key=lambda g: (g["class"].casefold(), g["variable"]))
    write_csv(folder / "by_variable.csv",
              ["class", "variable", "unit", "series", "equal_series", "deviating_series", "missing_series",
               "equal_cells", "deviating_cells", "only_manual_cells", "only_automatic_cells", "no_value_both_cells",
               "max_abs_deviation", "max_rel_deviation", "worst_deviation_per_tolerance", "worst_series", "worst_time"],
              [[g["class"], g["variable"], g["unit"], g["series"], g["equal_series"], g["deviating_series"],
                g["missing_series"], g["cells"][EQUAL], g["cells"][DEVIATION], g["cells"][ONLY_MANUAL],
                g["cells"][ONLY_AUTOMATIC], g["cells"][BOTH_MISSING], csv_number(g["max_abs"]),
                csv_number(g["max_rel"]), csv_number(g["worst"]), g["worst_series"], g["worst_time"]]
               for g in by_variable])

    worst_record = max((r for r in records if r["worst"]), key=lambda r: r["worst"]["ratio"], default=None)
    structure_differs = bool(only_manual or only_automatic or unit_differs or times_only_manual
                             or times_only_automatic or manual.duplicates or automatic.duplicates)
    if not common or not steps:
        verdict = VERDICT_NOT_COMPARABLE
    elif totals[DEVIATION] or totals[ONLY_MANUAL] or totals[ONLY_AUTOMATIC]:
        verdict = VERDICT_DIFFERENT
    elif structure_differs:
        verdict = VERDICT_STRUCTURE
    else:
        verdict = VERDICT_EQUAL
    return {
        "verdict": verdict,
        "common_series": len(common), "series_only_manual": len(only_manual),
        "series_only_automatic": len(only_automatic), "unit_differs": len(unit_differs),
        "common_steps": steps, "steps_only_manual": len(times_only_manual),
        "steps_only_automatic": len(times_only_automatic),
        "cells": {kind: totals[kind] for kind in CELL_KINDS},
        "deviating_series": sum(r["status"] == SERIES_DEVIATING for r in records),
        "missing_series": sum(r["status"] == SERIES_MISSING for r in records),
        "max_deviation_per_tolerance": worst_record["worst"]["ratio"] if worst_record else None,
        "largest_deviation": None if worst_record is None else {
            "series": series_title(worst_record), "path": worst_record["path"],
            "time": labels[worst_record["worst"]["step"]], "manual": worst_record["worst"]["manual"],
            "automatic": worst_record["worst"]["automatic"], "abs": worst_record["worst"]["abs"],
            "rel": worst_record["worst"]["rel"], "ratio": worst_record["worst"]["ratio"]},
        "difference_windows": [{key: window[key] for key in ("from", "to", "steps", "series", "deviating_cells",
                                                             "one_sided_cells", "max_ratio", "worst_series",
                                                             "worst_time")} for window in windows],
        "details": {"only_manual": only_manual, "only_automatic": only_automatic, "unit_differs": unit_differs,
                    "times_only_manual": manual.windows(times_only_manual),
                    "times_only_automatic": automatic.windows(times_only_automatic),
                    "records": records, "by_variable": by_variable, "labels": labels,
                    "duplicates_manual": manual.duplicates, "duplicates_automatic": automatic.duplicates},
    }


def compare_pair(app, reader, index, pair, base, progress):
    if not isinstance(pair, (tuple, list)) or len(pair) not in (2, 3):
        raise ComparisonError("Each PAIRS entry is (manual result, automatic result) or (manual, automatic, label); "
                              "entry {} is {!r}.".format(index, pair))
    manual_name, automatic_name = str(pair[0]), str(pair[1])
    label = str(pair[2]) if len(pair) == 3 and pair[2] else automatic_name
    folder = base / "{:02d}_{}".format(index, slug(label))
    folder.mkdir(parents=True, exist_ok=False)
    outcome = {"index": index, "label": label, "folder": folder.name, "manual_request": manual_name,
               "automatic_request": automatic_name, "verdict": VERDICT_ERROR, "error": None}
    sides = []

    def tell(message, force=False):
        progress("Pair {} ({}): {}".format(index, label, message), force)

    try:
        manual = Side("manual", find_result(app, manual_name))
        automatic = Side("automatic", find_result(app, automatic_name))
        if manual.path == automatic.path:
            raise ComparisonError("Both names lead to the same result object {}.".format(manual.path))
        sides = [manual, automatic]
        for side in sides:
            tell("loading the {} result {}.".format(side.role, side.path), True)
            side.open(reader)
        outcome["manual"], outcome["automatic"] = manual.describe(), automatic.describe()
        outcome.update(compare_loaded(manual, automatic, reader, folder, tell))
    except ComparisonError as exc:
        outcome["error"] = str(exc)
    except Exception as exc:
        outcome["error"] = "{}: {}".format(type(exc).__name__, exc)
        outcome["traceback"] = traceback.format_exc()
    finally:
        for side in sides:
            side.release()
    return outcome


# ------------------------------- output -------------------------------

def slug(value):
    return re.sub(r"[^A-Za-z0-9_.-]+", "_", str(value)).strip("._")[:45] or "pair"


def csv_number(value):
    if value is None:
        return ""
    if isinstance(value, float) and not math.isfinite(value):
        return str(value)
    return repr(value) if isinstance(value, float) else str(value)


def text_number(value):
    if value is None:
        return "-"
    if isinstance(value, float) and not math.isfinite(value):
        return "inf"
    return "{:.6g}".format(value)


def write_csv(path, header, rows):
    with path.open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(header)
        writer.writerows(rows)


def clean(value):
    """JSON-safe: infinite deviations as text, Counters as plain dictionaries."""
    if isinstance(value, float) and not math.isfinite(value):
        return str(value)
    if isinstance(value, dict):
        return {str(key): clean(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [clean(item) for item in value]
    return value


def series_title(record):
    return "{} {} | {}".format(record["class"], record["name"] or record["path"], record["variable"])


def window_text(windows):
    return "; ".join("{} - {} ({} steps)".format(w["from"], w["to"], w["steps"]) if w["steps"] > 1 else w["from"]
                     for w in windows)


def table(headers, rows, indent="  "):
    rows = [[str(item) for item in row] for row in rows]
    widths = [max([len(header)] + [len(row[i]) for row in rows]) for i, header in enumerate(headers)]
    lines = [indent + "  ".join(header.ljust(width) for header, width in zip(headers, widths)).rstrip(),
             indent + "  ".join("-" * width for width in widths)]
    lines += [indent + "  ".join(item.ljust(width) for item, width in zip(row, widths)).rstrip() for row in rows]
    return lines


def tolerance_text():
    text = "absolute {:g}, relative {:g}".format(ABS_TOL, REL_TOL)
    if VARIABLE_TOLERANCES:
        text += "; per variable: " + ", ".join("{} absolute {:g}, relative {:g}".format(name, *value)
                                               for name, value in sorted(VARIABLE_TOLERANCES.items()))
    return text


def report_lines(run, outcomes):
    out = ["OUTAGE ASSESSMENT RESULT COMPARISON {}".format(COMPARER_VERSION), "=" * 78,
           "Created:     {}".format(run["created"]),
           "Project:     {}".format(run["project"]),
           "Study case:  {}".format(run["study_case"]),
           "Tolerance:   {}".format(tolerance_text()),
           "",
           "Two values are equal when |manual - automatic| <= max(absolute, relative * max(|manual|, |automatic|)).",
           "'Deviation per tolerance' is |manual - automatic| divided by that allowed deviation; above 1 is a deviation.",
           "Series are matched by recorded object (full path) and variable, time steps by their time stamp.",
           "No value on both sides (NaN, not recorded) counts as equal; a value on one side only is a difference.",
           "",
           "OVERVIEW"]
    out += table(["#", "Label", "Verdict", "Series", "Steps", "Deviating cells", "One-sided cells",
                  "Deviating series", "Max dev/tol"],
                 [[o["index"], o["label"], o["verdict"], o.get("common_series", "-"), o.get("common_steps", "-"),
                   o["cells"][DEVIATION] if "cells" in o else "-",
                   o["cells"][ONLY_MANUAL] + o["cells"][ONLY_AUTOMATIC] if "cells" in o else "-",
                   o.get("deviating_series", "-"), text_number(o.get("max_deviation_per_tolerance"))]
                  for o in outcomes])
    for outcome in outcomes:
        out += pair_lines(outcome)
    out += ["", "=" * 78, "FILES (one folder per pair)",
            "  series.csv               every compared series with its counts, largest deviation and windows",
            "  by_variable.csv          the same per class and variable",
            "  time_steps.csv           every common time step: deviating series and the worst one",
            "  deviating_cells.csv      every differing value (if WRITE_DEVIATING_CELLS)",
            "  series_only_*.csv        series one side records and the other does not",
            "  times_only_*.csv         time steps one side has and the other does not",
            "",
            "Columns read in one call: {}; cell by cell: {}.".format(run["bulk_columns"], run["cell_columns"])]
    return out


def pair_lines(o):
    out = ["", "=" * 78, "PAIR {}: {}".format(o["index"], o["label"]), "Verdict: {}".format(o["verdict"]),
           "Folder:  {}".format(o["folder"])]
    if o["error"]:
        out += ["Error:   {}".format(o["error"])]
        if o.get("traceback"):
            out += ["", o["traceback"]]
        if "manual" not in o:
            return out
    m, a = o["manual"], o["automatic"]
    out += ["", "1. RESULT OBJECTS"]
    out += table(["", "Manual", "Automatic"], [
        ["Name", m["name"], a["name"]],
        ["Path", m["path"], a["path"]],
        ["Rows (time steps)", m["rows"], a["rows"]],
        ["Columns", m["columns"], a["columns"]],
        ["Series without time", m["series"], a["series"]],
        ["Time column / unit", "{} / {}".format(m["time_column"], m["time_unit"]),
         "{} / {}".format(a["time_column"], a["time_unit"])],
        ["First time step", m["first_time"], a["first_time"]],
        ["Last time step", m["last_time"], a["last_time"]],
        ["Step sizes", m["time_steps"], a["time_steps"]],
        ["Duplicated columns", m["duplicated_columns"], a["duplicated_columns"]],
        ["Non-converged steps ({})".format(NONCONVERGED_VARIABLE), m["nonconverged_steps"], a["nonconverged_steps"]]])
    if "details" not in o:
        return out
    d = o["details"]
    out += ["", "2. STRUCTURE",
            "  Series on both sides: {}; only manual: {}; only automatic: {}; unit differs: {}".format(
                o["common_series"], o["series_only_manual"], o["series_only_automatic"], o["unit_differs"])]
    counts = {}
    for side, items in (("manual", d["only_manual"]), ("automatic", d["only_automatic"])):
        for item in items:
            counts.setdefault((item["class"], item["variable"]), Counter())[side] += 1
    if counts:
        out += ["", "  Series on one side only, by class and variable:"]
        out += table(["Class", "Variable", "Only manual", "Only automatic"],
                     [[kind, variable, c["manual"], c["automatic"]] for (kind, variable), c in sorted(counts.items())],
                     "    ")
    for title, items in (("Series only in the manual result", d["only_manual"]),
                         ("Series only in the automatic result", d["only_automatic"])):
        if items:
            out += ["", "  {} ({}):".format(title, len(items))]
            out += table(["Class", "Name", "Variable", "Unit", "Path"],
                         [[i["class"], i["name"], i["variable"], i["unit"], i["path"]] for i in items], "    ")
    if d["unit_differs"]:
        out += ["", "  Series with different units ({}):".format(len(d["unit_differs"]))]
        out += table(["Class", "Name", "Variable", "Unit manual", "Unit automatic"],
                     [[m_i["class"], m_i["name"], m_i["variable"], m_i["unit"], a_i["unit"]]
                      for m_i, a_i in d["unit_differs"]], "    ")
    for title, items in (("Duplicated columns in the manual result (only the first is compared)", d["duplicates_manual"]),
                         ("Duplicated columns in the automatic result (only the first is compared)",
                          d["duplicates_automatic"])):
        if items:
            out += ["", "  {} ({}):".format(title, len(items))]
            out += table(["Column", "First column", "Class", "Name", "Variable"],
                         [[i["column"], i["first_column"], i["class"], i["name"], i["variable"]] for i in items], "    ")

    out += ["", "3. TIME AXIS",
            "  Common time steps: {}; only manual: {}; only automatic: {}".format(
                o["common_steps"], o["steps_only_manual"], o["steps_only_automatic"])]
    for title, windows in (("Time steps only in the manual result", d["times_only_manual"]),
                           ("Time steps only in the automatic result", d["times_only_automatic"])):
        if windows:
            out += ["", "  {}:".format(title)]
            out += table(["From", "To", "Steps"], [[w["from"], w["to"], w["steps"]] for w in windows], "    ")

    out += ["", "4. NON-CONVERGED STEPS ({} not 0)".format(NONCONVERGED_VARIABLE)]
    for title, side in (("Manual", m), ("Automatic", a)):
        if side["nonconverged_windows"]:
            out += ["  {}:".format(title)]
            out += table(["From", "To", "Steps"],
                         [[w["from"], w["to"], w["steps"]] for w in side["nonconverged_windows"]], "    ")
        else:
            out += ["  {}: none".format(title)]

    cells = o["cells"]
    out += ["", "5. VALUES",
            "  Value pairs compared: {}".format(sum(cells.values())),
            "    equal within tolerance:      {}".format(cells[EQUAL]),
            "    deviation:                   {}".format(cells[DEVIATION]),
            "    value only in manual:        {}".format(cells[ONLY_MANUAL]),
            "    value only in automatic:     {}".format(cells[ONLY_AUTOMATIC]),
            "    no value on both sides:      {}".format(cells[BOTH_MISSING]),
            "  Series: {} equal, {} deviating, {} with values on one side only".format(
                o["common_series"] - o["deviating_series"] - o["missing_series"], o["deviating_series"],
                o["missing_series"])]
    largest = o["largest_deviation"]
    if largest:
        out += ["  Largest deviation (per tolerance, also below 1):",
                "    {} at {}: manual {}, automatic {}, |diff| {}, relative {}, per tolerance {}".format(
                    largest["series"], largest["time"], text_number(largest["manual"]),
                    text_number(largest["automatic"]), text_number(largest["abs"]), text_number(largest["rel"]),
                    text_number(largest["ratio"])),
                "    {}".format(largest["path"])]

    out += ["", "6. BY CLASS AND VARIABLE"]
    out += table(["Class", "Variable", "Unit", "Series", "Equal", "Deviating", "One-sided", "Dev. cells",
                  "One-sided cells", "Max |diff|", "Max rel", "Max dev/tol", "Worst series", "At"],
                 [[g["class"], g["variable"], g["unit"], g["series"], g["equal_series"], g["deviating_series"],
                   g["missing_series"], g["cells"][DEVIATION], g["cells"][ONLY_MANUAL] + g["cells"][ONLY_AUTOMATIC],
                   text_number(g["max_abs"]), text_number(g["max_rel"]), text_number(g["worst"]),
                   g["worst_series"], g["worst_time"]] for g in d["by_variable"]])

    out += ["", "7. TIME WINDOWS WITH DIFFERENCES ({})".format(len(o["difference_windows"]))]
    if o["difference_windows"]:
        out += table(["#", "From", "To", "Steps", "Series", "Dev. cells", "One-sided cells", "Max dev/tol",
                      "Worst series", "At"],
                     [[n, w["from"], w["to"], w["steps"], w["series"], w["deviating_cells"], w["one_sided_cells"],
                       text_number(w["max_ratio"]), w["worst_series"], w["worst_time"]]
                      for n, w in enumerate(o["difference_windows"], 1)])
    else:
        out += ["  none"]

    differing = sorted((r for r in d["records"] if r["status"] != SERIES_EQUAL),
                       key=lambda r: (-(r["worst"]["ratio"] if r["worst"] else 0.0),
                                      -(r["counts"][ONLY_MANUAL] + r["counts"][ONLY_AUTOMATIC]), series_sort_key(r)))
    out += ["", "8. SERIES WITH DIFFERENCES ({}, largest deviation per tolerance first)".format(len(differing))]
    if not differing:
        out += ["  none"]
    for n, r in enumerate(differing, 1):
        c = r["counts"]
        out += ["", "  [{}] {}  [{}]  {}".format(n, series_title(r), r["unit_manual"], r["status"]),
                "      {}".format(r["path"]),
                "      deviating {} of {} compared steps; value only in manual {}, only in automatic {}; "
                "no value on both sides {}".format(c[DEVIATION], r["compared"], c[ONLY_MANUAL], c[ONLY_AUTOMATIC],
                                                   c[BOTH_MISSING]),
                "      tolerance absolute {:g}, relative {:g}; max |diff| {}, max relative {}, mean |diff| {}".format(
                    r["abs_tol"], r["rel_tol"], text_number(r["max_abs"]), text_number(r["max_rel"]),
                    text_number(r["mean_abs"]))]
        if r["worst"]:
            out += ["      largest at {}: manual {}, automatic {}, |diff| {}, relative {}, per tolerance {}".format(
                d["labels"][r["worst"]["step"]], text_number(r["worst"]["manual"]),
                text_number(r["worst"]["automatic"]), text_number(r["worst"]["abs"]), text_number(r["worst"]["rel"]),
                text_number(r["worst"]["ratio"]))]
        out += ["      differs at: {}".format(window_text(r["windows"]))]

    equal = [r for r in d["records"] if r["status"] == SERIES_EQUAL]
    noise = max((r["max_abs"] for r in equal if r["max_abs"] is not None), default=None)
    out += ["", "9. SERIES WITHOUT DIFFERENCES: {} (listed in series.csv); largest |diff| among them: {}".format(
        len(equal), text_number(noise))]
    return out


def main(app=None, pairs=None, output_directory=None):
    if app is None:
        try:
            import powerfactory
            app = powerfactory.GetApplication()
        except ImportError as exc:
            raise RuntimeError("Run this file as a ComPython inside PowerFactory.") from exc
    if app is None:
        raise RuntimeError("No running PowerFactory application is available.")
    printer = attr(app, "PrintPlain", print)
    pairs = PAIRS if pairs is None else pairs
    if not pairs:
        printer("[RESULT COMPARISON] Enter (manual, automatic, label) entries in PAIRS. ElmRes in the active study "
                "case and project:")
        for path in available_results(app):
            printer("  " + path)
        return None
    directory = OUTPUT_DIRECTORY if output_directory is None else output_directory
    base = Path(os.path.expandvars(directory)).expanduser() if directory else \
        Path.home() / "OutageAssessment" / "result_comparisons"
    folder = base / datetime.now().strftime("%y%m%d-%H%M%S")
    suffix = 1
    while folder.exists():
        suffix += 1
        folder = base / "{}_{}".format(datetime.now().strftime("%y%m%d-%H%M%S"), suffix)
    folder.mkdir(parents=True)
    last = [0.0]

    def progress(message, force=False):
        now = time.monotonic()
        if force or now - last[0] >= PROGRESS_SECONDS:
            printer("[RESULT COMPARISON] " + message)
            last[0] = now

    reader = ColumnReader(app)
    outcomes = []
    try:
        for index, pair in enumerate(pairs, 1):
            try:
                outcomes.append(compare_pair(app, reader, index, pair, folder, progress))
            except ComparisonError as exc:
                outcomes.append({"index": index, "label": str(pair), "folder": "-", "verdict": VERDICT_ERROR,
                                 "error": str(exc)})
    finally:
        reader.close()
    case, project = call(app, "GetActiveStudyCase"), call(app, "GetActiveProject")
    run = {"version": COMPARER_VERSION, "created": datetime.now().isoformat(timespec="seconds"),
           "project": path_of(project) or "-", "study_case": path_of(case) or "-",
           "abs_tol": ABS_TOL, "rel_tol": REL_TOL, "variable_tolerances": VARIABLE_TOLERANCES,
           "bulk_columns": reader.bulk_columns, "cell_columns": reader.cell_columns}
    overall = max((o["verdict"] for o in outcomes), key=VERDICT_ORDER.index, default=VERDICT_EQUAL)
    summary = dict(run, verdict=overall, folder=str(folder),
                   pairs=[{key: value for key, value in o.items() if key != "details"} for o in outcomes])
    with (folder / "summary.json").open("w", encoding="utf-8") as stream:
        json.dump(clean(summary), stream, ensure_ascii=False, indent=2)
    with (folder / "report.txt").open("w", encoding="utf-8") as stream:
        stream.write("\n".join(report_lines(run, outcomes)) + "\n")
    for o in outcomes:
        cells = o.get("cells")
        printer("[RESULT COMPARISON] {} {}: {}{}".format(
            o["index"], o["label"], o["verdict"],
            " ({})".format(o["error"]) if o.get("error") else
            " ({} series x {} steps; {} deviating, {} one-sided values; max deviation per tolerance {})".format(
                o["common_series"], o["common_steps"], cells[DEVIATION], cells[ONLY_MANUAL] + cells[ONLY_AUTOMATIC],
                text_number(o["max_deviation_per_tolerance"])) if cells else ""))
    printer("[RESULT COMPARISON] Overall: {}. Report: {}".format(overall, folder / "report.txt"))
    return summary


if __name__ == "__main__":
    main()
