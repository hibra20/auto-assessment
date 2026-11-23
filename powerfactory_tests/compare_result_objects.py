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

report.txt (German) is short and readable: per scenario the simulated period, the switched-off equipment of
each side, non-converged steps, equipment only one side records and the largest deviations. Switched off is
read from the results as in main.py: a line or transformer without a value or with |loading| <= 0.5 %, a
node without a value or below 0.1 p.u. Everything in full (every series, step, cell and path) is in the CSV
files of each scenario folder.

Nothing is calculated, created or changed in the project except one temporary IntVec in the active study
case that reads whole columns at once; it is deleted at the end. Load/Release only open and close result
access. Files go to ~/OutageAssessment/result_comparisons/<yymmdd-HHMMSS>/; the output window shows the
verdict of every pair and the report path. Standard library only. n-1 results (_N1/_N1P) are not compared yet.
"""

# ------------------------------ EDIT THESE PAIRS ------------------------------
# (manual result, automatic result, label): a short name is searched in the active study case first, then
# in the active project; a full GetFullName() path is accepted too. The label is optional.
# With PAIRS empty, the output window lists every ElmRes of the active study case and project.
PAIRS = [
    # ("MAN_REF", "OA_261123-101500_REF", "Referenz"),
    # ("MAN_C1", "OA_261123-101500_C1", "C1 Leitung L1"),
]
ABS_TOL = 1e-6
REL_TOL = 1e-4
# Per variable (absolute, relative), overriding ABS_TOL / REL_TOL, e.g. {"m:u": (1e-6, 1e-5), "c:loading": (1e-3, 1e-4)}
VARIABLE_TOLERANCES = {}
REPORT_TOP = 15  # rows of the largest-deviation and time-window lists in report.txt; the CSV files hold all
WRITE_DEVIATING_CELLS = True  # every differing cell to deviating_cells.csv (large for systematic differences)
OUTPUT_DIRECTORY = ""  # empty: ~/OutageAssessment/result_comparisons
# ------------------------------------------------------------------------------
PROGRESS_SECONDS = 5.0
COMPARER_VERSION = "2.0"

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
# As in main.py: a branch carries no load up to OFF_LOADING %, a node is de-energised below ENERGIZED_MIN_PU.
OFF_LOADING = 0.5
ENERGIZED_MIN_PU = 0.1
# The variable that tells whether an element is in operation, in order of preference (as main.py VARIABLES).
OFF_VARIABLES = {"ElmLne": ("c:loading", "m:loading"), "ElmTr2": ("c:loading", "m:loading"),
                 "ElmTr3": ("c:loading", "m:loading"), "ElmTerm": ("m:u", "m:u1")}
CLASS_LABELS = {"ElmLne": "Leitung", "ElmTr2": "Trafo", "ElmTr3": "3W-Trafo", "ElmTerm": "Knoten",
                "ElmCoup": "Schalter", "ElmLod": "Last", "ElmSym": "Generator", "ElmGenstat": "Erzeuger",
                "ElmPvsys": "PV", "ElmXnet": "Netzeinspeisung", "ElmShnt": "Shunt", "ElmZpu": "Impedanz"}

EQUAL = "EQUAL"
DEVIATION = "DEVIATION"
ONLY_MANUAL = "VALUE ONLY IN MANUAL"
ONLY_AUTOMATIC = "VALUE ONLY IN AUTOMATIC"
BOTH_MISSING = "NO VALUE ON BOTH SIDES"
CELL_KINDS = (EQUAL, DEVIATION, ONLY_MANUAL, ONLY_AUTOMATIC, BOTH_MISSING)

VERDICT_EQUAL = "GLEICH"
VERDICT_STRUCTURE = "GLEICHE WERTE, STRUKTUR ABWEICHEND"
VERDICT_DIFFERENT = "ABWEICHEND"
VERDICT_NOT_COMPARABLE = "NICHT VERGLEICHBAR"
VERDICT_ERROR = "FEHLER"
VERDICT_ORDER = (VERDICT_EQUAL, VERDICT_STRUCTURE, VERDICT_DIFFERENT, VERDICT_NOT_COMPARABLE, VERDICT_ERROR)

SERIES_EQUAL = "EQUAL"
SERIES_DEVIATING = "DEVIATING"
SERIES_MISSING = "VALUES MISSING ON ONE SIDE"

OFF_SAME = "gleich"
OFF_ONLY_MANUAL = "nur manuell"
OFF_ONLY_AUTOMATIC = "nur automatisch"
OFF_DIFFERENT = "abweichend"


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


def grid_of(obj):
    """Name of the grid (ElmNet) the object lies in; empty when it lies in none."""
    current = obj
    for _ in range(50):
        current = call(current, "GetParent")
        if current is None:
            return ""
        if class_of(current) == "ElmNet":
            return name_of(current)
    return ""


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
        raise ComparisonError("Ein Ergebnisname in PAIRS ist leer.")
    normalized = wanted.replace("/", "\\")
    for scope in scopes(app):
        matches = {}
        for obj in result_objects(scope):
            if wanted in (name_of(obj), name_of(obj) + ".ElmRes") or normalized == path_of(obj).replace("/", "\\"):
                matches[path_of(obj)] = obj
        if len(matches) > 1:
            raise ComparisonError("Mehrere ElmRes passen zu {!r}; bitte den vollen Pfad eintragen:\n{}".format(
                wanted, "\n".join("  " + path for path in sorted(matches))))
        if matches:
            return next(iter(matches.values()))
    raise ComparisonError("Kein ElmRes namens {!r} im aktiven Studienfall oder Projekt.".format(wanted))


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
            stamp = time.localtime(seconds)
            return time.strftime("%d.%m.%Y %H:%M" if stamp.tm_sec == 0 else "%d.%m.%Y %H:%M:%S", stamp)
        except (ValueError, OverflowError, OSError):
            pass
    return "{:g} h".format(seconds / 3600.0)


def span_label(first, last):
    """'01.01.2026 03:00 – 04:00' on one day, both stamps in full otherwise; a single stamp for one step."""
    if first == last:
        return first
    head, _, clock = last.partition(" ")
    if clock and first.partition(" ")[0] == head:
        return "{} – {}".format(first, clock)
    return "{} – {}".format(first, last)


def duration_text(seconds):
    for size, unit in ((86400.0, "d"), (3600.0, "h"), (60.0, "min")):
        if seconds >= size and math.isclose(seconds / size, round(seconds / size), abs_tol=1e-9):
            return "{:g} {}".format(round(seconds / size), unit)
    return "{:g} s".format(seconds)


def runs(indices):
    """Contiguous runs of sorted indices as (first, last)."""
    found = []
    for index in indices:
        if found and index == found[-1][1] + 1:
            found[-1][1] = index
        else:
            found.append([index, index])
    return [tuple(run) for run in found]


def steps_text(count):
    return "1 Schritt" if count == 1 else "{} Schritte".format(count)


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
            raise ComparisonError("Das {} Ergebnis {} lässt sich nicht laden: {}".format(
                self.role_text, self.path, exc)) from None
        self.loaded = True
        if number(code) not in (None, 0.0):
            raise ComparisonError("Das {} Ergebnis {} lässt sich nicht laden (Load gibt {} zurück).".format(
                self.role_text, self.path, code))
        self.rows = int(number(call(self.obj, "GetNumberOfRows")) or 0)
        self.columns = int(number(call(self.obj, "GetNumberOfColumns")) or 0)
        if self.rows <= 0 or self.columns <= 0:
            raise ComparisonError("Das {} Ergebnis {} enthält keine Werte ({} Zeilen, {} Spalten); "
                                  "wurde es gerechnet?".format(self.role_text, self.path, self.rows, self.columns))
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
                    "path": path_of(owner) or "(no object)", "variable": variable, "owner": owner,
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
            raise ComparisonError("Die Zeitachse des {} Ergebnisses {} hat die Einheit {!r}; gelesen werden s, min, "
                                  "h und d.".format(self.role_genitive, self.path, self.time_unit))
        raw = reader.read(self.obj, self.time_column, self.rows)
        for row, value in enumerate(raw):
            if value is None:
                raise ComparisonError("Das {} Ergebnis {} hat in Zeile {} keinen Zeitwert.".format(
                    self.role_text, self.path, row))
        self.seconds = [value * factor for value in raw]
        if any(later <= earlier for earlier, later in zip(self.seconds, self.seconds[1:])):
            raise ComparisonError("Die Zeitachse des {} Ergebnisses {} steigt nicht streng an.".format(
                self.role_genitive, self.path))
        self.absolute = self.seconds[0] >= ABSOLUTE_SECONDS
        self.row_of = {time_key(seconds): row for row, seconds in enumerate(self.seconds)}
        if noconv_column is not None:
            self.noconv_rows = [row for row, value in enumerate(reader.read(self.obj, noconv_column, self.rows))
                                if value is not None and value != 0]

    @property
    def role_text(self):
        return "manuelle" if self.role == "manual" else "automatische"

    @property
    def role_genitive(self):
        return "manuellen" if self.role == "manual" else "automatischen"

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
        if len(steps) == 1:
            step_text = "à " + duration_text(next(iter(steps)))
        else:
            step_text = "Schrittweiten " + ", ".join("{} x {}".format(duration_text(size), count)
                                                     for size, count in sorted(steps.items()))
        return {"name": self.name, "path": self.path, "rows": self.rows, "columns": self.columns,
                "series": len(self.series), "time_column": self.time_column, "time_unit": self.time_unit,
                "first_time": self.label(0), "last_time": self.label(-1), "absolute_time": self.absolute,
                "period": "{} – {}, {} {}".format(self.label(0), self.label(-1), steps_text(self.rows),
                                                  step_text) if len(steps) else self.label(0),
                "duplicated_columns": len(self.duplicates),
                "nonconverged_steps": len(self.noconv_rows), "nonconverged_windows": self.windows(self.noconv_rows)}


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


def equipment_of(side):
    """Recorded equipment (not the calculation itself) by full path, with its series."""
    found = {}
    for key, info in side.series.items():
        if not key[0].startswith("<"):
            found.setdefault(key[0], []).append(info)
    return found


def missing_equipment(side, other):
    """Equipment the side records with at least one variable and the other side with none at all."""
    present = equipment_of(other)
    rows = []
    for path, infos in equipment_of(side).items():
        if path in present:
            continue
        first = infos[0]
        rows.append({"class": first["class"], "name": first["name"], "grid": grid_of(first["owner"]), "path": path,
                     "variables": sorted(info["variable"] for info in infos)})
    return sorted(rows, key=lambda row: (row["class"].casefold(), row["grid"].casefold(), row["name"].casefold(),
                                         row["path"].casefold()))


def off_rows(kind, values, skip):
    """Rows in which the element is out of operation: no value, no load or de-energised (as main.py)."""
    node = kind == "ElmTerm"
    return [row for row, value in enumerate(values) if row not in skip and (
        value is None or (value < ENERGIZED_MIN_PU if node else abs(value) <= OFF_LOADING))]


def switched_off(info, manual, automatic, m_values, a_values, common_set):
    """The element's switched-off steps on both sides; None when it is in operation on both throughout."""
    m_off = off_rows(info["class"], m_values, set(manual.noconv_rows))
    a_off = off_rows(info["class"], a_values, set(automatic.noconv_rows))
    m_keys = {time_key(manual.seconds[row]) for row in m_off} & common_set
    a_keys = {time_key(automatic.seconds[row]) for row in a_off} & common_set
    if not m_keys and not a_keys:
        return None
    if m_keys == a_keys:
        status = OFF_SAME
    elif not a_keys:
        status = OFF_ONLY_MANUAL
    elif not m_keys:
        status = OFF_ONLY_AUTOMATIC
    else:
        status = OFF_DIFFERENT
    whole = (len(m_off) == manual.rows - len(manual.noconv_rows)
             and len(a_off) == automatic.rows - len(automatic.noconv_rows))
    return {"class": info["class"], "name": info["name"], "grid": grid_of(info["owner"]), "path": info["path"],
            "variable": info["variable"], "status": status, "whole_period": whole and status == OFF_SAME,
            "manual_steps": len(m_off), "automatic_steps": len(a_off),
            "manual_windows": manual.windows(m_off), "automatic_windows": automatic.windows(a_off)}


def compare_loaded(manual, automatic, reader, folder, progress):
    manual_keys, automatic_keys = set(manual.series), set(automatic.series)
    common = sorted(manual_keys & automatic_keys, key=lambda key: series_sort_key(manual.series[key]))
    only_manual = sorted((manual.series[key] for key in manual_keys - automatic_keys), key=series_sort_key)
    only_automatic = sorted((automatic.series[key] for key in automatic_keys - manual_keys), key=series_sort_key)
    equipment_only_manual = missing_equipment(manual, automatic)
    equipment_only_automatic = missing_equipment(automatic, manual)
    write_equipment(folder / "equipment_only_manual.csv", equipment_only_manual)
    write_equipment(folder / "equipment_only_automatic.csv", equipment_only_automatic)
    unit_differs = [(manual.series[key], automatic.series[key]) for key in common
                    if manual.series[key]["unit"] != automatic.series[key]["unit"]]
    write_series_list(folder / "series_only_manual.csv", only_manual)
    write_series_list(folder / "series_only_automatic.csv", only_automatic)
    duplicates = [("manual", item) for item in manual.duplicates] + \
                 [("automatic", item) for item in automatic.duplicates]
    if duplicates:
        write_csv(folder / "duplicated_columns.csv", ["side", "column", "first_column", "class", "name", "variable",
                                                      "path"],
                  [[side, i["column"], i["first_column"], i["class"], i["name"], i["variable"], i["path"]]
                   for side, i in duplicates])

    common_times = sorted(set(manual.row_of) & set(automatic.row_of))
    common_set = set(common_times)
    times_only_manual = sorted(manual.row_of[key] for key in set(manual.row_of) - common_set)
    times_only_automatic = sorted(automatic.row_of[key] for key in set(automatic.row_of) - common_set)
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
    switched = []
    off_checked = set()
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
            # The series are sorted by class, path and variable, so the preferred variable comes first.
            if key[1] in OFF_VARIABLES.get(m_info["class"], ()) and key[0] not in off_checked:
                off_checked.add(key[0])
                found = switched_off(m_info, manual, automatic, m_values, a_values, common_set)
                if found is not None:
                    switched.append(found)
            abs_tol, rel_tol = tolerance(key[1])
            counts = Counter()
            issues = []
            first_one_sided = None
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
                    if first_one_sided is None:
                        first_one_sided = step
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
                "first_issue": labels[issues[0]] if issues else "", "last_issue": labels[issues[-1]] if issues else "",
                "first_one_sided": labels[first_one_sided] if first_one_sided is not None else ""})
            progress("Reihe {}/{} verglichen.".format(position + 1, len(common)))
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

    write_csv(folder / "difference_windows.csv",
              ["from", "to", "steps", "series", "deviating_cells", "one_sided_cells", "max_deviation_per_tolerance",
               "worst_series", "worst_time"],
              [[w["from"], w["to"], w["steps"], w["series"], w["deviating_cells"], w["one_sided_cells"],
                csv_number(w["max_ratio"]), w["worst_series"], w["worst_time"]] for w in windows])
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
                r["first_issue"], r["last_issue"], windows_text(r["windows"]), r["column_manual"],
                r["column_automatic"], r["path"]] for r in records])
    switched.sort(key=lambda s: (s["whole_period"], s["status"] == OFF_SAME, s["class"] == "ElmTerm",
                                 s["class"].casefold(), s["grid"].casefold(), s["name"].casefold()))
    write_csv(folder / "switched_off.csv",
              ["status", "whole_period", "class", "name", "grid", "variable", "manual_steps", "manual_windows",
               "automatic_steps", "automatic_windows", "path"],
              [[s["status"], s["whole_period"], s["class"], s["name"], s["grid"], s["variable"], s["manual_steps"],
                windows_text(s["manual_windows"]), s["automatic_steps"], windows_text(s["automatic_windows"]),
                s["path"]] for s in switched])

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
                             or times_only_automatic or duplicates)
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
        "equipment_only_manual": len(equipment_only_manual),
        "equipment_only_automatic": len(equipment_only_automatic),
        "common_series": len(common), "series_only_manual": len(only_manual),
        "series_only_automatic": len(only_automatic), "unit_differs": len(unit_differs),
        "duplicated_columns": len(duplicates),
        "common_steps": steps, "steps_only_manual": len(times_only_manual),
        "steps_only_automatic": len(times_only_automatic),
        "switched_off": len([s for s in switched if not s["whole_period"]]),
        "switched_off_differing": len([s for s in switched if s["status"] != OFF_SAME]),
        "off_whole_period": len([s for s in switched if s["whole_period"]]),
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
        "details": {"only_manual": only_manual, "only_automatic": only_automatic,
                    "equipment_only_manual": equipment_only_manual,
                    "equipment_only_automatic": equipment_only_automatic,
                    "times_only_manual": manual.windows(times_only_manual),
                    "times_only_automatic": automatic.windows(times_only_automatic),
                    "records": records, "switched": switched, "labels": labels},
    }


def compare_pair(app, reader, index, pair, base, progress):
    if not isinstance(pair, (tuple, list)) or len(pair) not in (2, 3):
        raise ComparisonError("Jeder PAIRS-Eintrag ist (manuell, automatisch) oder (manuell, automatisch, Name); "
                              "Eintrag {} ist {!r}.".format(index, pair))
    manual_name, automatic_name = str(pair[0]), str(pair[1])
    label = str(pair[2]) if len(pair) == 3 and pair[2] else automatic_name
    folder = base / "{:02d}_{}".format(index, slug(label))
    folder.mkdir(parents=True, exist_ok=False)
    outcome = {"index": index, "label": label, "folder": folder.name, "manual_request": manual_name,
               "automatic_request": automatic_name, "verdict": VERDICT_ERROR, "error": None}
    sides = []

    def tell(message, force=False):
        progress("{} {}: {}".format(index, label, message), force)

    try:
        manual = Side("manual", find_result(app, manual_name))
        automatic = Side("automatic", find_result(app, automatic_name))
        if manual.path == automatic.path:
            raise ComparisonError("Beide Namen führen zum selben Ergebnisobjekt {}.".format(manual.path))
        sides = [manual, automatic]
        for side in sides:
            tell("lade {} Ergebnis {}.".format(side.role_text, side.path), True)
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


# ------------------------------- files -------------------------------

def slug(value):
    return re.sub(r"[^A-Za-z0-9_.-]+", "_", str(value)).strip("._")[:45] or "pair"


def csv_number(value):
    if value is None:
        return ""
    if isinstance(value, float) and not math.isfinite(value):
        return str(value)
    return repr(value) if isinstance(value, float) else str(value)


def write_csv(path, header, rows):
    with path.open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(header)
        writer.writerows(rows)


def write_equipment(path, rows):
    write_csv(path, ["class", "name", "grid", "variables", "path"],
              [[row["class"], row["name"], row["grid"], " ".join(row["variables"]), row["path"]] for row in rows])


def write_series_list(path, items):
    write_csv(path, ["class", "name", "variable", "unit", "column", "path"],
              [[i["class"], i["name"], i["variable"], i["unit"], i["column"], i["path"]] for i in items])


def clean(value):
    """JSON-safe: infinite deviations as text, Counters as plain dictionaries."""
    if isinstance(value, float) and not math.isfinite(value):
        return str(value)
    if isinstance(value, dict):
        return {str(key): clean(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [clean(item) for item in value]
    return value


# ------------------------------- report.txt -------------------------------

RULE = "=" * 78


def element_label(kind, name):
    return "{} {}".format(CLASS_LABELS.get(kind, kind), name).strip()


def series_title(record):
    return "{} | {}".format(element_label(record["class"], record["name"] or record["path"]), record["variable"])


def windows_text(windows):
    return ", ".join(span_label(w["from"], w["to"]) for w in windows)


def value_text(value, unit=""):
    if value is None:
        return "kein Wert"
    if isinstance(value, float) and not math.isfinite(value):
        return "unendlich"
    return "{:.4g}{}".format(value, " " + unit if unit else "")


def table(headers, rows, indent="  "):
    rows = [[str(item) for item in row] for row in rows]
    widths = [max([len(header)] + [len(row[i]) for row in rows]) for i, header in enumerate(headers)]
    lines = [indent + "  ".join(header.ljust(width) for header, width in zip(headers, widths)).rstrip(),
             indent + "  ".join("-" * width for width in widths)]
    lines += [indent + "  ".join(item.ljust(width) for item, width in zip(row, widths)).rstrip() for row in rows]
    return lines


def tolerance_text():
    text = "absolut {:g}, relativ {:g}".format(ABS_TOL, REL_TOL)
    if VARIABLE_TOLERANCES:
        text += "; je Variable: " + ", ".join("{} absolut {:g}, relativ {:g}".format(name, *value)
                                              for name, value in sorted(VARIABLE_TOLERANCES.items()))
    return text


def check(ok, text):
    return ("OK   " if ok else "!!   ") + text


def overview_row(o):
    if "cells" not in o:
        return [o["index"], o["label"], o["verdict"], "-", "-", "-", "-"]
    period = "gleich" if not (o["steps_only_manual"] or o["steps_only_automatic"]) else "abweichend"
    if not o["switched_off"] and not o["switched_off_differing"]:
        switched = "keine"
    elif o["switched_off_differing"]:
        switched = "{} von {} abweichend".format(o["switched_off_differing"], o["switched_off"])
    else:
        switched = "{} gleich".format(o["switched_off"])
    return [o["index"], o["label"], o["verdict"], period, switched,
            "{} / {}".format(o["equipment_only_manual"], o["equipment_only_automatic"]),
            o["deviating_series"] + o["missing_series"]]


def report_lines(run, outcomes):
    out = ["VERGLEICH MANUELL GERECHNETER UND AUTOMATISCHER ERGEBNISSE",
           "Erstellt {}  |  Projekt {}  |  Studienfall {}".format(run["created"], run["project"], run["study_case"]),
           "Toleranz: " + tolerance_text(),
           "",
           "ÜBERSICHT"]
    out += table(["#", "Szenario", "Ergebnis", "Zeitraum", "Freigeschaltet", "BM nur man./auto.", "Abw. Reihen"],
                 [overview_row(o) for o in outcomes])
    for outcome in outcomes:
        out += pair_lines(outcome)
    out += ["", RULE, "LESEHILFE",
            "  OK / !!            übereinstimmend / Unterschied",
            "  Freigeschaltet     Leitung/Trafo ohne Wert oder |Auslastung| <= {:g} %, Knoten ohne Wert oder"
            .format(OFF_LOADING),
            "                     unter {:g} p.u. (wie main.py); nicht konvergierte Schritte zählen nicht."
            .format(ENERGIZED_MIN_PU),
            "  Gleich             |manuell - automatisch| <= max(absolut, relativ * max(|manuell|, |automatisch|)).",
            "  Reihe              ein Betriebsmittel mit einer Variable, z. B. Leitung L1 | c:loading.",
            "",
            "  Alles vollständig, mit Pfaden, je Szenario-Ordner:",
            "    switched_off.csv           freigeschaltete Betriebsmittel beider Seiten mit allen Zeitfenstern",
            "    series.csv                 jede verglichene Reihe mit Zählern und größter Abweichung",
            "    difference_windows.csv     jedes Zeitfenster mit Unterschieden",
            "    time_steps.csv             jeder gemeinsame Zeitschritt",
            "    deviating_cells.csv        jeder einzelne abweichende Wert",
            "    by_variable.csv            Abweichungen je Klasse und Variable",
            "    equipment_only_*.csv       Betriebsmittel nur in einem Ergebnis",
            "    series_only_*.csv          Reihen nur in einem Ergebnis",
            "    times_only_*.csv           Zeitschritte nur in einem Ergebnis",
            "  summary.json enthält dieselben Kennzahlen maschinenlesbar."]
    return out


def pair_lines(o):
    out = ["", RULE, "{}  {}".format(o["index"], o["label"]), "    Ergebnis: {}".format(o["verdict"]), RULE]
    if o["error"]:
        out += ["Fehler: {}".format(o["error"])]
        if o.get("traceback"):
            out += ["", o["traceback"]]
        if "manual" not in o:
            return out
    m, a = o["manual"], o["automatic"]
    out += ["Ergebnisobjekte", "  manuell      {}".format(m["name"]), "  automatisch  {}".format(a["name"]),
            "", "Simulationszeitraum (erster – letzter Zeitschritt)",
            "  manuell      {}".format(m["period"]), "  automatisch  {}".format(a["period"])]
    if "details" not in o:
        return out
    d = o["details"]
    if not (o["steps_only_manual"] or o["steps_only_automatic"]):
        out += ["  " + check(True, "gleiche Zeitschritte")]
    else:
        out += ["  " + check(False, "{} gemeinsam, {} nur manuell, {} nur automatisch".format(
            steps_text(o["common_steps"]), o["steps_only_manual"], o["steps_only_automatic"]))]
        for title, windows in (("nur manuell", d["times_only_manual"]), ("nur automatisch", d["times_only_automatic"])):
            if windows:
                out += ["       {}: {}".format(title, windows_text(windows))]

    out += ["", "Freigeschaltete Betriebsmittel"]
    shown = [s for s in d["switched"] if not s["whole_period"]]
    if shown:
        out += table(["", "Betriebsmittel", "Netz", "manuell", "automatisch"],
                     [["OK" if s["status"] == OFF_SAME else "!!", element_label(s["class"], s["name"]),
                       s["grid"] or "-", windows_text(s["manual_windows"]) or "-",
                       windows_text(s["automatic_windows"]) or "-"] for s in shown])
        differing = o["switched_off_differing"]
        out += ["  " + check(not differing, "alle {} gleich freigeschaltet".format(len(shown)) if not differing else
                             "{} von {} unterschiedlich freigeschaltet".format(differing, len(shown)))]
    else:
        out += ["  keine"]
    if o["off_whole_period"]:
        out += ["  Außerdem im ganzen Zeitraum ohne Last oder spannungslos, auf beiden Seiten: {} "
                "(switched_off.csv).".format(o["off_whole_period"])]

    out += ["", "Nicht konvergierte Zeitschritte"]
    for title, side in (("manuell", m), ("automatisch", a)):
        out += ["  {:<12} {}".format(title, "{}: {}".format(steps_text(side["nonconverged_steps"]),
                                                            windows_text(side["nonconverged_windows"]))
                                    if side["nonconverged_steps"] else "keine")]

    out += ["", "Betriebsmittel nur in einem Ergebnis"]
    if not (d["equipment_only_manual"] or d["equipment_only_automatic"]):
        out += ["  " + check(True, "keine")]
    for title, items in (("nur manuell", d["equipment_only_manual"]),
                         ("nur automatisch", d["equipment_only_automatic"])):
        if items:
            out += ["  {} ({}):".format(title, len(items))]
            out += table(["Betriebsmittel", "Netz", "aufgezeichnet"],
                         [[element_label(i["class"], i["name"]), i["grid"] or "-", " ".join(i["variables"])]
                          for i in items], "    ")
    missing = {i["path"] for i in d["equipment_only_manual"] + d["equipment_only_automatic"]}
    partial = [i for i in d["only_manual"] + d["only_automatic"] if i["path"] not in missing]
    if partial:
        out += ["  Außerdem fehlende Variablen bei Betriebsmitteln, die beide Ergebnisse haben: {} "
                "(series_only_*.csv).".format(len(partial))]
    if o["unit_differs"]:
        out += ["  Hinweis: {} Reihen mit unterschiedlicher Einheit (series.csv).".format(o["unit_differs"])]
    if o["duplicated_columns"]:
        out += ["  Hinweis: {} doppelte Spalten, verglichen wird die erste (duplicated_columns.csv).".format(
            o["duplicated_columns"])]

    cells = o["cells"]
    one_sided = cells[ONLY_MANUAL] + cells[ONLY_AUTOMATIC]
    out += ["", "Werte",
            "  {} Reihen x {} verglichen: {} gleich, {} abweichend, {} nur auf einer Seite".format(
                o["common_series"], steps_text(o["common_steps"]), cells[EQUAL] + cells[BOTH_MISSING],
                cells[DEVIATION], one_sided)]
    if not cells[DEVIATION] and not one_sided:
        largest = o["largest_deviation"]
        out += ["  " + check(True, "alle Werte innerhalb der Toleranz" + (
            "; größte Differenz {}".format(value_text(largest["abs"])) if largest else ""))]
        return out
    out += ["  " + check(False, "abweichende Reihen: {}, Reihen mit Werten nur auf einer Seite: {}".format(
        o["deviating_series"], len([r for r in d["records"] if r["counts"][ONLY_MANUAL] or r["counts"][ONLY_AUTOMATIC]])))]

    windows = o["difference_windows"]
    shown_windows = sorted(windows, key=lambda w: -(w["deviating_cells"] + w["one_sided_cells"]))[:REPORT_TOP]
    shown_windows.sort(key=windows.index)
    out += ["", "  Zeitfenster mit Unterschieden ({}{})".format(
        len(windows), ", die {} größten".format(REPORT_TOP) if len(windows) > REPORT_TOP else "")]
    out += table(["Zeitraum", "Schritte", "Reihen", "größte Abweichung bei"],
                 [[span_label(w["from"], w["to"]), w["steps"], w["series"], w["worst_series"]] for w in shown_windows],
                 "    ")

    records = d["records"]
    deviating = sorted((r for r in records if r["status"] == SERIES_DEVIATING), key=lambda r: -r["worst"]["ratio"])
    if deviating:
        out += ["", "  Größte Abweichungen ({}{})".format(
            len(deviating), ", die {} größten".format(REPORT_TOP) if len(deviating) > REPORT_TOP else "")]
        out += table(["Reihe", "Zeitpunkt", "manuell", "automatisch", "Differenz", "Schritte"],
                     [[series_title(r), d["labels"][r["worst"]["step"]],
                       value_text(r["worst"]["manual"], r["unit_manual"]),
                       value_text(r["worst"]["automatic"], r["unit_automatic"]),
                       value_text(r["worst"]["abs"], r["unit_manual"]), r["counts"][DEVIATION]]
                      for r in deviating[:REPORT_TOP]], "    ")
    one_side = sorted((r for r in records if r["counts"][ONLY_MANUAL] or r["counts"][ONLY_AUTOMATIC]),
                      key=lambda r: -(r["counts"][ONLY_MANUAL] + r["counts"][ONLY_AUTOMATIC]))
    if one_side:
        out += ["", "  Werte nur auf einer Seite ({} Reihen{})".format(
            len(one_side), ", die {} größten".format(REPORT_TOP) if len(one_side) > REPORT_TOP else "")]
        out += table(["Reihe", "nur manuell", "nur automatisch", "ab"],
                     [[series_title(r), r["counts"][ONLY_MANUAL], r["counts"][ONLY_AUTOMATIC], r["first_one_sided"]]
                      for r in one_side[:REPORT_TOP]], "    ")
    return out


def output_line(o):
    if o.get("error"):
        return "{} {}: {} ({})".format(o["index"], o["label"], o["verdict"], o["error"])
    if "cells" not in o:
        return "{} {}: {}".format(o["index"], o["label"], o["verdict"])
    return ("{} {}: {} (Zeitraum {}; freigeschaltet {}, davon {} abweichend; Betriebsmittel nur manuell {}, nur "
            "automatisch {}; {} Reihen abweichend, {} mit Werten nur auf einer Seite)").format(
        o["index"], o["label"], o["verdict"],
        "gleich" if not (o["steps_only_manual"] or o["steps_only_automatic"]) else "abweichend",
        o["switched_off"], o["switched_off_differing"], o["equipment_only_manual"], o["equipment_only_automatic"],
        o["deviating_series"], o["missing_series"])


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
        printer("[ERGEBNISVERGLEICH] Bitte (manuell, automatisch, Name) in PAIRS eintragen. ElmRes im aktiven "
                "Studienfall und Projekt:")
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
            printer("[ERGEBNISVERGLEICH] " + message)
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
    run = {"version": COMPARER_VERSION, "created": datetime.now().strftime("%d.%m.%Y %H:%M"),
           "project": name_of(project) or "-", "study_case": name_of(case) or "-",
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
        printer("[ERGEBNISVERGLEICH] " + output_line(o))
    printer("[ERGEBNISVERGLEICH] Gesamt: {}. Bericht: {}".format(overall, folder / "report.txt"))
    return summary


if __name__ == "__main__":
    main()
