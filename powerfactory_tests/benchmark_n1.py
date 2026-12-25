"""Standalone ComPython benchmark: is n-1 screening worth it compared with full AC? A day and a week; a year with RUN_YEAR.

Activate the project and study case, then run this whole file as a separate ComPython. Nothing has to be set in a
dialog. Send back the output window, or the log file named in the first and last lines.

Variants, all with the same contingencies (one per line and two-winding transformer in service) and time steps (1 h,
from the start time of the ComStatsim):

  REF    full AC load flow for every contingency and hour: the reference for what a screening may not miss.
  P-DC   PowerFactory: DC screening, AC load flow for critical cases.
  P-ACL  PowerFactory: linearised AC screening. Not in VARIANTS: it calculated every case in AC.
  E      own screening: one quasi-dynamic simulation gives the n-0 flows, LODF factors from a DC model of the network
         give the n-1 loadings of every hour, only the hours and contingencies above the screening threshold are
         recalculated in AC. Needs numpy and scipy.

A violation is (hour, contingency, element) with a loading at or above the limit. For every variant the script
reports how many violations of REF it found, missed and added, and how long it took. The limit is LIMIT, or
FALLBACK_LIMIT when REF finds no violation at LIMIT, so that there is something to compare.

The script creates temporary objects (name OA_bench*) and deletes them; the ComStatsim settings it changes are
restored and read back. Not covered: voltage, generator and load contingencies, topology changes during the period
(the own screening uses one topology), planned outages.
"""

STAGES = (("1 day", 24), ("1 week", 168))
RUN_YEAR = False          # adds one year (8760 h); takes about 15 minutes per variant on the small test network
# (variant, screeningMeth of PowerFactory); None: the own screening. ("P-ACL", 1) screened nothing and is left out.
VARIANTS = (("P-DC", 0), ("E", None))
LIMIT = 100.0
FALLBACK_LIMIT = 80.0
MARGIN = 10.0             # own screening: recalculate from limit - MARGIN
MAX_HOURS = 3.0           # a variant whose estimate for the next stage exceeds this is not run
PARALLEL_FROM = 200       # time steps from which the time sweep runs in parallel
STORE_FROM = 70.0         # reference loadings kept for the error of the own screening
SCREEN_STEP = 5.0         # DC screening: stepLoad as in the tool
NO_VALUE = 1e30           # PowerFactory writes 1e35 where there is no value

import math
import os
import time
from datetime import datetime

APP = None
LOG_PATH = None
RESULTS = []
PREFIX = "OA_bench"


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


def get(obj, name, default=None):
    try:
        return obj.GetAttribute(name)
    except Exception:
        return default


def name_of(obj):
    return str(get(obj, "loc_name", "?"))


def write(obj, attribute, value):
    try:
        obj.SetAttribute(attribute, value)
        return get(obj, attribute) == value
    except Exception:
        return False


def require(obj, attribute, value):
    if not write(obj, attribute, value):
        raise RuntimeError("{} of {} did not take {!r}".format(attribute, name_of(obj), value))


def relevant(class_name):
    return list(APP.GetCalcRelevantObjects("*." + class_name) or [])


def key_of(obj):
    return obj.GetFullName()


def contingency_name(number, branch):
    """Unique and readable: the branch name behind a running number."""
    return "c{:05d} {}".format(number, name_of(branch))


# ----------------------------------------------------------------- reading result objects

def column(result, vector, index, rows):
    """One result column as a list; None where a cell holds no value."""
    try:
        if vector is not None and result.GetColumnValues(vector, index) == 0:
            values = list(vector.V)
            if len(values) == rows:
                return values
    except Exception:
        pass
    values = []
    for row in range(rows):
        code, value = result.GetValue(row, index)
        values.append(value if code == 0 else None)
    return values


def inspect_cells(sub, vector, names, known):
    """Log once what GetColumnValues holds in cells for which GetValue reports no value."""
    rows, total, without, held, examples = len(names), 0, {}, [], []
    for index in range(sub.GetNumberOfColumns()):
        element = sub.GetObject(index)
        if element is None or sub.GetVariable(index) != "c:loading":
            continue
        for row, value in enumerate(column(sub, vector, index, rows)):
            total += 1
            code = sub.GetValue(row, index)[0]
            if code != 0:
                without[code] = without.get(code, 0) + 1
                if value is not None:
                    held.append(value)
                    if len(examples) < 3:
                        examples.append("{} / {}: {!r}".format(names[row], name_of(element), value))
    emit("  cell check: {} loading cells, without a value by GetValue code {}".format(total, without or "none"))
    if held:
        emit("  cell check: GetColumnValues holds {} to {} in them, e.g. {}".format(
            min(held), max(held), "; ".join(examples)))
    loadings = [index for index in range(sub.GetNumberOfColumns()) if sub.GetVariable(index) == "c:loading"]
    emit("  row check: {} rows for {} contingencies".format(rows, len(known)))
    for row, name in enumerate(names):
        if name in known and names.count(name) == 1:
            continue
        returned = sub.GetObjectValue(row)
        outage = returned[1]
        values = [sub.GetValue(row, index) for index in loadings]
        written = [value for code, value in values if code == 0]
        emit("  row check: row {} code {} object {} ({}), {} of {} loadings written, highest {}".format(
            row, returned[0], name, outage.GetClassName() if outage is not None else "none", len(written),
            len(values), max(written) if written else "-"))


def read_sweep(command, attribute, vector, first, last, keep_from, known, check_cells=False):
    """({(time, contingency, element): loading >= keep_from}, contingency rows read, study times read).

    A value counts only when GetValue confirms it: GetColumnValues also returns something for a cell without a value.
    """
    found, rows_read, moments = {}, 0, set()
    result = get(command, attribute)
    if result is None:
        return found, rows_read, moments
    for sub in list(result.GetContents("*.ElmRes") or []):
        moment = get(sub, "cnttime")
        if moment is None or not first <= moment <= last:
            continue
        sub.Load()
        try:
            rows = sub.GetNumberOfRows()
            names = []
            for row in range(rows):
                code, outage = sub.GetObjectValue(row)[:2]
                names.append(name_of(outage) if code == 0 and outage is not None else None)
            rows_read += sum(1 for item in names if item in known)
            moments.add(int(moment))
            if check_cells:
                inspect_cells(sub, vector, names, known)
                check_cells = False
            for index in range(sub.GetNumberOfColumns()):
                element = sub.GetObject(index)
                if element is None or sub.GetVariable(index) != "c:loading":
                    continue
                element_key = key_of(element)
                for row, value in enumerate(column(sub, vector, index, rows)):
                    if names[row] in known and value is not None and value >= keep_from:
                        if sub.GetValue(row, index)[0] == 0:
                            found[(int(moment), names[row], element_key)] = float(value)
        finally:
            sub.Release()
    return found, rows_read, moments


# ----------------------------------------------------------------- contingency analysis

def screen_base_loading(command):
    """The highest loading of the DC base case of a screening in % (row 0 of p_rescntDC), None without one."""
    result, found = get(command, "p_rescntDC"), []
    for sub in list(result.GetContents("*.ElmRes") or []) if result is not None else []:
        sub.Load()
        try:
            if not sub.GetNumberOfRows():
                continue
            for index in range(sub.GetNumberOfColumns()):
                if sub.GetVariable(index) != "c:loading":
                    continue
                code, value = sub.GetValue(0, index)
                if code == 0 and value < NO_VALUE:
                    found.append(value)
        finally:
            sub.Release()
    return max(found, default=None)


class Analysis:
    """A temporary contingency analysis with one contingency per branch; deleted on leaving."""

    def __init__(self, study_case, branches, method, screening, limit):
        self.command = study_case.CreateObject("ComSimoutage", PREFIX + "_N1")
        self.outages = {}
        try:
            for number, branch in enumerate(branches):
                name = contingency_name(number, branch)
                outage = self.command.CreateObject("ComOutage", name)
                if outage.SetObjs([branch]) != 0:
                    raise RuntimeError("contingency for {} refused".format(name_of(branch)))
                self.outages[name] = outage
            require(self.command, "isPlannedOutages", 0)
            require(self.command, "iopt_Linear", method)
            if method == 3:
                require(self.command, "screeningMeth", screening)
                require(self.command, "maxLoadAbs", limit)
                require(self.command, "maxLoad", 0.8 * limit)
                require(self.command, "stepLoad", SCREEN_STEP)
            # Record every loading, so that the variants can be compared value by value.
            for attribute in ("loadmax", "loadmax_nk"):
                write(self.command, attribute, 0.0)
        except Exception:
            self.command.Delete()
            raise

    def __enter__(self):
        return self

    def __exit__(self, *_unused):
        self.command.Delete()

    def only(self, names):
        for name, outage in self.outages.items():
            write(outage, "outserv", 0 if names is None or name in names else 1)

    def sweep(self, start, steps):
        command = self.command
        for attribute, value in (("iEnableTS", 1), ("calcPeriod", 4), ("stepUnit", 2), ("stepSize", 1)):
            require(command, attribute, value)
        end = start + steps * 3600
        order = [("startTime", start), ("endTime", end)]
        if start > (get(command, "endTime") or 0):
            order.reverse()
        for attribute, value in order:
            require(command, attribute, value)
        write(command, "iEnableParalTS", 1 if steps >= PARALLEL_FROM else 0)
        code = command.Execute()
        # PowerFactory's screening fails while its DC base case already reaches the absolute limit.
        while code != 0 and get(command, "iopt_Linear") == 3:
            base, limit = screen_base_loading(command), get(command, "maxLoadAbs")
            if base is None or limit is None or base < limit:
                break
            raised = float(math.ceil(base) + 1)
            require(command, "maxLoadAbs", raised)
            emit("  DC base case at {:.1f} %: maxLoadAbs raised to {:.0f} %, the error above is expected".format(
                base, raised))
            code = command.Execute()
        if code != 0:
            raise RuntimeError("Execute returned {!r}".format(code))


def run_native(study_case, branches, vector, start, steps, method, screening, limit, check_cells=False):
    """One native variant: (violations, figures)."""
    with Analysis(study_case, branches, method, screening, limit) as analysis:
        began = time.monotonic()
        analysis.sweep(start, steps)
        calculated = time.monotonic() - began
        keep = STORE_FROM if method == 0 else limit
        found, rows, moments = read_sweep(analysis.command, "p_rescnt", vector, start, start + steps * 3600, keep,
                                          analysis.outages, check_cells)
        figures = {"calculate": calculated, "read": time.monotonic() - began - calculated,
                   "ac_cases": rows, "times": len(moments)}
    return found, figures


# ----------------------------------------------------------------- own screening (variant E)

def line_data(line):
    """(reactance in ohm of one system, rated current in kA) of a line, from its type or from its sections."""
    kind = get(line, "typ_id")
    sections = line.GetContents("*.ElmLnesec", 1) or []
    if kind is None and not sections:
        # A line without type and sections (tower coupling, for example): the line's own totals, if it has them.
        reactance, current = get(line, "X1"), get(line, "Inom")
        tower = get(line, "c_ptow")
        emit("  line {} has no type and no sections; tower {}, X1 {!r} ohm, Inom {!r} kA".format(
            name_of(line), tower.GetClassName() if tower is not None else "none", reactance, current))
        if reactance and current:
            return reactance * get(line, "nlnum", 1), current
    parts = [(kind, line.GetAttribute("dline"))] if kind is not None else [
        (get(section, "typ_id"), get(section, "dline")) for section in sections]
    if not parts or any(part is None or length is None for part, length in parts):
        raise RuntimeError("line {} has no type, neither itself nor in every section".format(name_of(line)))
    return (sum(part.GetAttribute("xline") * length for part, length in parts),
            min(part.GetAttribute("sline") for part, _ in parts))


def network(branches):
    """(node per branch end, number of nodes, reactances p.u. at 100 MVA, ratings MVA) of the current topology."""
    parent = {key_of(terminal): key_of(terminal) for terminal in relevant("ElmTerm")}

    def root(key):
        parent.setdefault(key, key)
        while parent[key] != key:
            parent[key] = parent[parent[key]]
            key = parent[key]
        return key

    def terminal(cubicle):
        return key_of(cubicle.GetAttribute("cterm"))

    for switch in relevant("ElmCoup"):
        if get(switch, "on_off") == 1 and get(switch, "outserv", 0) == 0:
            first, second = get(switch, "bus1"), get(switch, "bus2")
            if first is not None and second is not None:
                parent[root(terminal(first))] = root(terminal(second))
    ends, reactance, rating = [], [], []
    numbers = {}
    for branch in branches:
        line = branch.GetClassName() == "ElmLne"
        cubicles = [branch.GetAttribute(name) for name in (("bus1", "bus2") if line else ("bushv", "buslv"))]
        if any(cubicle is None for cubicle in cubicles):
            raise RuntimeError("{} is not connected on both sides".format(name_of(branch)))
        nodes = []
        for side, cubicle in enumerate(cubicles):
            key = root(terminal(cubicle))
            if not cubicle.IsClosed():
                key = "open {} {}".format(key_of(branch), side)
            nodes.append(numbers.setdefault(key, len(numbers)))
        if line:
            voltage = cubicles[0].GetAttribute("cterm").GetAttribute("uknom")
            parallel = branch.GetAttribute("nlnum")
            ohm, current = line_data(branch)
            reactance.append(ohm / parallel * 100.0 / voltage ** 2)
            rating.append(math.sqrt(3) * voltage * current * parallel)
        else:
            parallel = branch.GetAttribute("ntnum")
            kind = get(branch, "typ_id")
            if kind is None:
                raise RuntimeError("transformer {} has no type".format(name_of(branch)))
            sn = kind.GetAttribute("strn")
            reactance.append(kind.GetAttribute("uktr") / 100.0 * 100.0 / (sn * parallel))
            rating.append(sn * parallel)
        ends.append(tuple(nodes))
    return ends, len(numbers), reactance, rating


def lodf_matrix(ends, nodes, reactance):
    """LODF[k, j] of every branch pair from the DC model; (matrix, islanding branches)."""
    import numpy as np
    from scipy.sparse import coo_matrix
    from scipy.sparse.csgraph import connected_components
    from scipy.sparse.linalg import splu

    count = len(ends)
    rows = np.repeat(np.arange(count), 2)
    columns = np.array(ends).ravel()
    incidence = coo_matrix((np.tile([1.0, -1.0], count), (rows, columns)), shape=(count, nodes)).tocsr()
    susceptance = 1.0 / np.array(reactance)
    nodal = (incidence.T.multiply(susceptance) @ incidence).tocsc()
    _, island = connected_components(nodal, directed=False)
    slack = {int(np.argmax(island == number)) for number in range(island.max() + 1)}
    free = np.array([node for node in range(nodes) if node not in slack])
    solve = splu(nodal[free][:, free].tocsc()).solve
    angles = np.zeros((nodes, count))
    angles[free] = solve(incidence.T.toarray()[free])
    ptdf = susceptance[:, None] * (incidence @ angles)
    remaining = 1.0 - np.diag(ptdf)
    bridge = np.abs(remaining) < 1e-6
    lodf = np.divide(ptdf, np.where(bridge, 1.0, remaining))
    np.fill_diagonal(lodf, -1.0)
    lodf[:, bridge] = 0.0
    return lodf, np.flatnonzero(bridge)


def restore_order(saved, current_end):
    """`saved` (name, value) pairs in an order PowerFactory accepts: it checks every single write, so a saved start
    behind the current end gets its end first."""
    old = dict(saved)
    if old.get("startTime") is None or old.get("endTime") is None or old["startTime"] <= (current_end or 0):
        return list(saved)
    times = [("endTime", old["endTime"]), ("startTime", old["startTime"])]
    return [times.pop(0) if pair[0] in ("startTime", "endTime") else pair for pair in saved]


def base_flows(study_case, branches, vector, start, steps):
    """n-0 hours from one quasi-dynamic simulation: (P, Q, loading) as hours x branches, unusable hours."""
    import numpy as np

    qds = APP.GetFromStudyCase("ComStatsim")
    # PowerFactory writes a quasi-dynamic simulation into its own result object: add the variables there.
    result, own = get(qds, "results"), None
    if result is None:
        result = own = study_case.CreateObject("ElmRes", PREFIX + "_flows")
    monitors = []
    saved = [(name, get(qds, name)) for name in ("results", "calcPeriod", "stepSize", "stepUnit", "startTime",
                                                 "endTime", "iopt_maint", "iEnableParal")]

    def record_in(target):
        while monitors:
            monitors.pop().Delete()
        for number, branch in enumerate(branches):
            side = "bus1" if branch.GetClassName() == "ElmLne" else "bushv"
            monitor = target.CreateObject("IntMon", "{}_m{:05d}".format(PREFIX, number))
            monitors.append(monitor)
            monitor.SetAttribute("obj_id", branch)
            monitor.SetAttribute("vars", ["m:P:" + side, "m:Q:" + side, "c:loading"])

    def simulate(target):
        code = qds.Execute()
        if code != 0:
            raise RuntimeError("the quasi-dynamic simulation returned {!r}".format(code))
        written = get(qds, "results") or target
        emit("      QDS result object: monitors on {}, written into {}".format(name_of(target), name_of(written)))
        return written

    try:
        record_in(result)
        if own is not None:
            require(qds, "results", own)
        for name, value in (("calcPeriod", 4), ("stepSize", 1), ("stepUnit", 2), ("iopt_maint", 0)):
            require(qds, name, value)
        end = start + steps * 3600  # exclusive: PowerFactory calculates no step at endTime
        order = [("startTime", start), ("endTime", end)]
        if start > (get(qds, "endTime") or 0):
            order.reverse()
        for name, value in order:
            require(qds, name, value)
        write(qds, "iEnableParal", 1 if steps >= PARALLEL_FROM else 0)
        written = simulate(result)
        if key_of(written) != key_of(result):
            record_in(written)
            written = simulate(written)
        written.Load()
        rows = written.GetNumberOfRows()
        if rows != steps:
            raise RuntimeError("the quasi-dynamic simulation wrote {} rows ({} columns) into {} for {} hours".format(
                rows, written.GetNumberOfColumns(), name_of(written), steps))
        position = {key_of(branch): number for number, branch in enumerate(branches)}
        data = {name: np.zeros((rows, len(branches))) for name in ("P", "Q", "L")}
        unusable = np.zeros(rows, dtype=bool)
        filled = set()
        for index in range(written.GetNumberOfColumns()):
            variable = written.GetVariable(index)
            if variable == "b:noconv":
                flags = column(written, vector, index, rows)
                unusable |= np.array([flag != 0 for flag in flags])
                continue
            element = written.GetObject(index)
            number = position.get(key_of(element)) if element is not None else None
            if number is None:
                continue
            name = "L" if variable == "c:loading" else "P" if variable.startswith("m:P") else "Q"
            values = column(written, vector, index, rows)
            data[name][:, number] = [value if value is not None else 0.0 for value in values]
            filled.add((name, number))
        written.Release()
        evidence = "{} of {} columns, {} hours without convergence".format(len(filled), 3 * len(branches),
                                                                          int(unusable.sum()))
        if not check(len(filled) == 3 * len(branches), "read the n-0 flows", evidence):
            raise RuntimeError("n-0 flows incomplete ({}); no estimate from zeros".format(evidence))
    finally:
        lost = []
        for name, value in restore_order(saved, get(qds, "endTime")):
            if value is not None and get(qds, name) != value and not write(qds, name, value):
                lost.append("{} should be {!r}".format(name, value))
        check(not lost, "restore the ComStatsim settings", "; ".join(lost) or "read back")
        for monitor in monitors:
            monitor.Delete()
        if own is not None:
            own.Delete()
    return data["P"], data["Q"], data["L"], unusable


def screen(P, Q, loading, unusable, lodf, rating, threshold):
    """{contingency index: hour indices with a predicted loading >= threshold}, and the predictor."""
    import numpy as np

    rating = np.array(rating)
    apparent = 100.0 * np.hypot(P, Q) / rating
    # Correct the flow based loading by what PowerFactory reports for n-0 (voltage, current rating).
    factor = np.where(apparent > 5.0, loading / np.where(apparent > 5.0, apparent, 1.0), 1.0)

    def predicted(j):
        after = P + np.outer(P[:, j], lodf[:, j])
        value = factor * 100.0 * np.hypot(after, Q) / rating
        value[:, j] = 0.0
        value[unusable] = 0.0
        return value

    hours = {}
    for j in range(P.shape[1]):
        found = np.flatnonzero((predicted(j) >= threshold).any(axis=1))
        if found.size:
            hours[j] = found
    return hours, predicted


def run_own(study_case, branches, vector, start, steps, limit, reference):
    import numpy as np

    began = time.monotonic()
    ends, nodes, reactance, rating = network(branches)
    lodf, bridges = lodf_matrix(ends, nodes, reactance)
    model = time.monotonic() - began
    report("OK", "own DC model", "{} branches, {} nodes, {} islanding contingencies{}".format(
        len(branches), nodes, len(bridges),
        ": " + ", ".join(name_of(branches[j]) for j in bridges) if len(bridges) else ""))
    P, Q, loading, unusable = base_flows(study_case, branches, vector, start, steps)
    flows = time.monotonic() - began - model
    hours, predicted = screen(P, Q, loading, unusable, lodf, rating, limit - MARGIN)
    for j in bridges:  # no factor exists for a contingency that splits the network: AC for every hour
        hours[int(j)] = np.arange(steps)
    screening = time.monotonic() - began - model - flows

    errors = []
    names = {contingency_name(j, branch): j for j, branch in enumerate(branches)}
    position = {key_of(branch): number for number, branch in enumerate(branches)}
    by_contingency = {}
    for (moment, contingency, element), value in reference.items():
        by_contingency.setdefault(contingency, []).append(((moment - start) // 3600, position.get(element), value))
    for contingency, cells in by_contingency.items():
        j = names[contingency]
        if j in bridges:
            continue
        table = predicted(j)
        errors.extend(table[hour, k] - value for hour, k, value in cells if k is not None and not unusable[hour])
    if errors:
        errors = np.array(errors)
        report("OK", "error of the own screening against REF",
               "{} loadings >= {:.0f} %: mean {:+.1f}, largest under-estimate {:.1f}, over-estimate {:.1f} %-points"
               .format(errors.size, STORE_FROM, errors.mean(), -min(errors.min(), 0), max(errors.max(), 0)))

    selected = {}
    for j, found in hours.items():
        for hour in found:
            selected.setdefault(int(hour), set()).add(contingency_name(j, branches[j]))
    blocks = []
    for hour in sorted(selected):
        if blocks and hour == blocks[-1][0] + blocks[-1][1]:
            blocks[-1][1] += 1
            blocks[-1][2] |= selected[hour]
        else:
            blocks.append([hour, 1, set(selected[hour])])
    found, rows = {}, 0
    recalculation = time.monotonic()
    with Analysis(study_case, branches, 0, 0, limit) as analysis:
        for first, length, contingencies in blocks:
            analysis.only(contingencies)
            analysis.sweep(start + first * 3600, length)
            values, read_rows, _ = read_sweep(analysis.command, "p_rescnt", vector, start + first * 3600,
                                              start + (first + length) * 3600 - 1, limit, analysis.outages)
            found.update(values)
            rows += read_rows
    figures = {"calculate": time.monotonic() - began, "read": 0.0, "ac_cases": rows, "times": len(selected)}
    emit("      E parts: model {:.1f} s, n-0 flows {:.1f} s, screening {:.1f} s, AC recalculation of {} hours in {} "
         "block(s) {:.1f} s".format(model, flows, screening, len(selected), len(blocks),
                                    time.monotonic() - recalculation))
    return found, figures


# ----------------------------------------------------------------- comparison

def compare(label, found, figures, truth, limit, reference_seconds):
    mine = {key for key, value in found.items() if value >= limit}
    seconds = figures["calculate"] + figures["read"]
    missed = truth - mine
    emit("  RESULT {:<6} {:>9.1f} s ({} of REF, read {:.1f})  AC cases {}  violations {}  found {}  missed {}  "
         "added {}".format(
        label, seconds, "{:.0f} %".format(100 * seconds / reference_seconds) if reference_seconds else "-",
        figures["read"], figures["ac_cases"], len(mine), len(mine & truth), len(missed), len(mine - truth)))
    for moment, contingency, element in sorted(missed)[:20]:
        emit("      missed: {} contingency {} element {}".format(
            datetime.fromtimestamp(moment).strftime("%Y-%m-%d %H:%M"), contingency, element.rsplit("\\", 1)[-1]))
    if len(missed) > 20:
        emit("      ... {} more missed".format(len(missed) - 20))
    return seconds


def benchmark(study_case, branches, vector, start):
    estimate = {}
    for label, steps in STAGES + ((("1 year", 8760),) if RUN_YEAR else ()):
        emit("")
        emit("=== {} ({} hours, {} contingencies, parallel time sweep {})".format(
            label, steps, len(branches), "on" if steps >= PARALLEL_FROM else "off"))

        def allowed(variant):
            if variant in estimate:
                seconds, before = estimate[variant]
                expected = seconds * steps / before
                if expected > MAX_HOURS * 3600:
                    report("SKIPPED", "{} {}".format(label, variant), "estimated {:.1f} h".format(expected / 3600))
                    return False
            return True

        reference, truth, limit, reference_seconds = {}, set(), LIMIT, None
        if allowed("REF"):
            try:
                reference, figures = run_native(study_case, branches, vector, start, steps, 0, 0, LIMIT,
                                                label == STAGES[0][0])
                check(figures["times"] == steps, label + " REF calculated", "{} of {} hours, {} AC cases".format(
                    figures["times"], steps, figures["ac_cases"]))
                if not any(value >= LIMIT for value in reference.values()):
                    limit = FALLBACK_LIMIT
                truth = {key for key, value in reference.items() if value >= limit}
                reference_seconds = figures["calculate"] + figures["read"]
                estimate["REF"] = (reference_seconds, steps)
                emit("  limit used for the comparison: {:.0f} %".format(limit))
                emit("  RESULT REF    {:>9.1f} s (calculate {:.1f}, read {:.1f})  violations {}".format(
                    reference_seconds, figures["calculate"], figures["read"], len(truth)))
            except Exception as exc:
                report("FAILED", label + " REF", "{}: {}".format(type(exc).__name__, exc))
        for variant, screening in VARIANTS:
            if not allowed(variant):
                continue
            try:
                if variant == "E":
                    found, figures = run_own(study_case, branches, vector, start, steps, limit, reference)
                else:
                    found, figures = run_native(study_case, branches, vector, start, steps, 3, screening, limit)
                report("OK", "{} {} calculated".format(label, variant), "{} AC cases".format(figures["ac_cases"]))
                estimate[variant] = (figures["calculate"] + figures["read"], steps)
                if reference_seconds is None:
                    emit("  RESULT {:<6} {:>9.1f} s, no REF to compare with".format(
                        variant, figures["calculate"] + figures["read"]))
                else:
                    compare(variant, found, figures, truth, limit, reference_seconds)
            except Exception as exc:
                report("FAILED", "{} {}".format(label, variant), "{}: {}".format(type(exc).__name__, exc))


def main():
    global APP, LOG_PATH
    import powerfactory

    APP = powerfactory.GetApplication()
    del RESULTS[:]
    folder = os.path.join(os.path.expanduser("~"), "OutageAssessment", "probes")
    try:
        os.makedirs(folder, exist_ok=True)
        LOG_PATH = os.path.join(folder, "n1_benchmark_{}.log".format(datetime.now().strftime("%y%m%d-%H%M%S")))
    except OSError:
        LOG_PATH = None
    emit("[n-1 benchmark] BEGIN")
    emit("Log file: {}".format(LOG_PATH or "could not be written"))
    study_case = APP.GetActiveStudyCase()
    qds = APP.GetFromStudyCase("ComStatsim") if study_case is not None else None
    start = get(qds, "startTime") if qds is not None else None
    if not check(study_case is not None and start is not None, "study case and ComStatsim start time",
                 "{}, {}".format(name_of(study_case), start) if study_case is not None else "no study case"):
        return
    branches = [branch for kind in ("ElmLne", "ElmTr2") for branch in relevant(kind)
                if get(branch, "outserv", 0) == 0]
    check(bool(branches), "contingencies", "{}: {}".format(len(branches), ", ".join(map(name_of, branches))))
    vector = None
    try:
        vector = study_case.CreateObject("IntVec", PREFIX + "_column")
    except Exception:
        report("FAILED", "create an IntVec", "results are read value by value")
    # A quasi-dynamic simulation leaves the study time on its last step.
    study_time = APP.GetFromStudyCase("SetTime")
    clock = [(name, get(study_time, name)) for name in ("cDate", "cTime")]
    try:
        if branches:
            benchmark(study_case, branches, vector, int(start))
    finally:
        if vector is not None:
            vector.Delete()
        lost = [name for name, value in clock if value is None or not write(study_time, name, value)]
        check(not lost, "put the study time back", ", ".join(lost) or "read back")
        left = [name_of(item) for item in study_case.GetContents("{}*".format(PREFIX)) or []]
        check(not left, "temporary objects removed", ", ".join(left) or "none left")
        counts = {status: sum(1 for item in RESULTS if item[0] == status) for status in ("OK", "FAILED", "SKIPPED")}
        emit("SUMMARY  {OK} OK, {FAILED} FAILED, {SKIPPED} SKIPPED".format(**counts))
        for status, action, evidence in RESULTS:
            if status != "OK":
                emit("  {} {}: {}".format(status, action, evidence))
        emit("Log file: {}".format(LOG_PATH or "could not be written"))
        emit("[n-1 benchmark] END")


if __name__ == "__main__":
    main()
