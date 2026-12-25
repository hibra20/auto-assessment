"""Standalone ComPython test: n-1 methods P and E and ranked hours (A, B, C) against full AC for every hour.

Activate the project and study case, then run this whole file as a separate ComPython. Nothing has to be set in a
dialog. Send back the output window, or the log file named in the first and last lines.

  REF  full AC load flow for every contingency and hour: the reference.
  P    DC load flow for every contingency and hour (PowerFactory); AC where a DC loading reaches 80 % of the limit.
  E    AC where the estimate (below) reaches limit - MARGIN, and every hour for contingencies without an estimate.
       P and E are calculated as the main script does it: in pieces of PIECE hours with all contingencies selected
       in one of them.
  F    as E, but an element only counts when the outage raises its estimated loading by RISE over n-0; an element
       that is loaded anyway then does not select every outage.
  A    one hour for all contingencies (highest estimated loading anywhere).
  B    one hour per contingency (highest estimated loading of any element).
  C    per contingency the worst hour of every element whose estimate reaches limit - MARGIN.
  D    B, and for a contingency that splits the network also the n-0 peak hour of every element whose n-0 loading
       reaches SCAN_PEAK_FROM; up to the largest of SCAN_ATTEMPTS hours without convergence.

The estimate is a DC model (LODF) on the n-0 flows of one quasi-dynamic simulation. A contingency that splits the
network has no estimate; its hours are ranked by the flow on the outaged element, one hour per contingency. When the
load flow of a contingency does not converge, the next hour of its ranking is tried, at most ATTEMPTS hours.
Values from load flows that PowerFactory flags as not converged are not counted, also not for REF.

The variants are first evaluated on the values of REF. P, E, B, C and D are then calculated again in PowerFactory with only the
selected hours and contingencies, to measure the time and to see that the values are the same.

SCAN repeats variant B with other numbers of hours, on the values of REF only (no further calculation): more hours
for contingencies that split the network, more attempts without convergence, and their hours chosen additionally at
the n-0 peaks of the elements. "below worst" is how far the found value stays under the worst value of REF.

Not covered: voltage, generator and load contingencies, planned outages, more than one topology. Needs numpy and
scipy. Temporary objects (name OA_var*) are deleted; changed ComStatsim settings are restored and read back.
"""

STAGES = (("1 day", 24), ("1 week", 168))
LIMIT = 100.0
FALLBACK_LIMIT = 80.0     # used when REF finds nothing at LIMIT, so that there is something to compare
MARGIN = 10.0             # variant C: elements with an estimate of at least limit - MARGIN
RISE = 5.0                # variant F: rise over the n-0 loading in %-points
ATTEMPTS = 3              # hours tried for a contingency that does not converge
PARALLEL_FROM = 200
SCAN_SPLIT_HOURS = (1, 3, 5, 10)   # SCAN: hours per splitting contingency
SCAN_ATTEMPTS = (3, 10, 24)        # SCAN: hours without convergence before a contingency is given up
SCAN_PEAK_FROM = 60.0              # SCAN peaks: elements whose n-0 loading reaches this add their peak hour
PIECE = 24                # P and E: hours calculated with one common selection, as in the main script
STORE_FROM = 70.0         # reference loadings kept

import math
import os
import time
from datetime import datetime

APP = None
LOG_PATH = None
RESULTS = []
PREFIX = "OA_var"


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
        if code != 0:
            raise RuntimeError("Execute returned {!r}".format(code))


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


# ----------------------------------------------------------------- reading a sweep

def read_sweep(command, vector, first, last, keep_from, known, attributes=("p_rescnt",)):
    """({(time, contingency, element): loading >= keep_from}, {(time, contingency)} converged, study times read).

    Converged means: a row of the contingency has the flag b:inoconv written and equal to 0. A value counts only when
    GetValue confirms it.
    """
    found, converged, moments, without_flag = {}, set(), set(), 0
    result = next((found for found in (get(command, attribute) for attribute in attributes)
                   if found is not None and found.GetContents("*.ElmRes")), None)
    if result is None:
        return found, converged, moments
    for sub in list(result.GetContents("*.ElmRes") or []):
        moment = get(sub, "cnttime")
        if moment is None or not first <= moment <= last:
            continue
        moment = int(moment)
        sub.Load()
        try:
            rows = sub.GetNumberOfRows()
            names = []
            for row in range(rows):
                code, outage = sub.GetObjectValue(row)[:2]
                names.append(name_of(outage) if code == 0 and outage is not None else None)
            moments.add(moment)
            columns = range(sub.GetNumberOfColumns())
            flag = next((index for index in columns if sub.GetVariable(index) == "b:inoconv"), None)
            if flag is None:
                without_flag += 1
            for row in range(rows):
                if names[row] not in known:
                    continue
                if flag is None or tuple(sub.GetValue(row, flag)) == (0, 0):
                    converged.add((moment, names[row]))
            for index in columns:
                element = sub.GetObject(index)
                if element is None or sub.GetVariable(index) != "c:loading":
                    continue
                element_key = key_of(element)
                for row, value in enumerate(column(sub, vector, index, rows)):
                    if names[row] in known and value is not None and value >= keep_from:
                        if sub.GetValue(row, index)[0] == 0:
                            found[(moment, names[row], element_key)] = float(value)
        finally:
            sub.Release()
    if without_flag:
        report("FAILED", "convergence flag b:inoconv", "missing at {} study times: taken as converged".format(without_flag))
    return found, converged, moments


# ----------------------------------------------------------------- choosing hours (no PowerFactory)

def ranking(series, usable):
    """Hours from the highest value to the lowest; hours without an n-0 result are left out."""
    return [hour for hour in sorted(range(len(series)), key=lambda h: (-series[h], h)) if usable[hour]]


def requests_for(variant, severity, flows, usable, near):
    """[(contingency, hours in order of rank)]; one entry is one hour that has to be calculated.

    severity: {contingency: [per hour, [estimated loading per element]]} for contingencies with an estimate.
    flows: {contingency: [flow on the outaged element per hour]} for those that split the network.
    """
    worst = {j: [max(row) for row in table] for j, table in severity.items()}
    everyone = sorted(set(severity) | set(flows))
    if variant == "A":
        estimated = list(worst.values()) or list(flows.values())
        order = ranking([max(values) for values in zip(*estimated)], usable)
        return [(j, order) for j in everyone]
    requests = []
    for j in everyone:
        if j not in severity:
            requests.append((j, ranking(flows[j], usable)))
            continue
        near_limit = [] if variant == "B" else [
            k for k in range(len(severity[j][0])) if max(row[k] for row in severity[j]) >= near]
        if not near_limit:
            requests.append((j, ranking(worst[j], usable)))
        for k in near_limit:
            requests.append((j, ranking([row[k] for row in severity[j]], usable)))
    return requests


def pick(requests, converged, attempts):
    """(calculated, used, not assessed): pairs (hour, contingency) and contingencies without any converged hour.

    A request whose hour does not converge moves to the next hour of its ranking.
    """
    calculated, used, asked = set(), set(), set()
    for contingency, order in requests:
        asked.add(contingency)
        for hour in order[:attempts]:
            calculated.add((hour, contingency))
            if converged(hour, contingency):
                used.add((hour, contingency))
                break
    return calculated, used, asked - {contingency for _, contingency in used}


def score(used, reference, limit):
    """(violating (contingency, element) of REF, missed ones as [(contingency, element, REF worst, found worst)])."""
    truth, mine = {}, {}
    for (hour, contingency, element), value in reference.items():
        pair = (contingency, element)
        if value >= limit:
            truth[pair] = max(value, truth.get(pair, 0.0))
        if (hour, contingency) in used:
            mine[pair] = max(value, mine.get(pair, 0.0))
    missed = [(c, e, value, mine.get((c, e))) for (c, e), value in sorted(truth.items()) if mine.get((c, e), 0.0) < limit]
    return truth, missed


def first_converged(order, converged, contingency, want, attempts):
    """(calculated, used) pairs: along `order` until `want` hours converged or `attempts` hours did not."""
    calculated, used, failed = set(), set(), 0
    for hour in order:
        calculated.add((hour, contingency))
        if converged(hour, contingency):
            used.add((hour, contingency))
        else:
            failed += 1
        if len(used) == want or failed == attempts:
            break
    return calculated, used


def shortfall(used, reference, truth):
    """Largest distance in %-points of a found violation below the worst value of REF."""
    mine = {}
    for (hour, contingency, element), value in reference.items():
        if (hour, contingency) in used:
            pair = (contingency, element)
            mine[pair] = max(value, mine.get(pair, 0.0))
    return max((value - mine[pair] for pair, value in truth.items() if pair in mine), default=0.0)


def peak_requests(severity, flows, loading_n0, usable):
    """D: the worst estimated hour per contingency; a splitting one also at the n-0 peak of every loaded element."""
    peaks = [ranking(series, usable) for series in (list(column) for column in zip(*loading_n0))
             if max(series) >= SCAN_PEAK_FROM]
    requests = [(j, ranking([max(row) for row in table], usable)) for j, table in sorted(severity.items())]
    for j, series in sorted(flows.items()):
        requests.extend((j, order) for order in [ranking(series, usable)] + peaks)
    return requests


def rounds(requests, converged, attempts):
    """How many runs one after the other the fallbacks need: the longest ranking that had to be walked."""
    return max((next((n + 1 for n, hour in enumerate(order[:attempts]) if converged(hour, j)),
                     len(order[:attempts])) for j, order in requests), default=0)


def scan(severity, flows, loading_n0, usable, converged, reference, limit, ever):
    """[(label, AC cases, missed, of them splitting, not assessed, of them converging elsewhere, below worst)].

    ever: the contingencies that converged in at least one hour of REF.
    """
    single = {j: ranking([max(row) for row in table], usable) for j, table in severity.items()}
    split = {j: ranking(series, usable) for j, series in flows.items()}
    everyone = set(single) | set(split)
    rows = []

    def row(label, calculated, used):
        truth, missed = score(used, reference, limit)
        lost = everyone - {j for _, j in used}
        rows.append((label, len(calculated), len(missed), sum(1 for item in missed if item[0] in split), len(lost),
                     len(lost & ever), shortfall(used, reference, truth)))

    for attempts in SCAN_ATTEMPTS:
        for want in SCAN_SPLIT_HOURS:
            calculated, used = set(), set()
            for j in sorted(everyone):
                found = first_converged(split[j] if j in split else single[j], converged, j,
                                        want if j in split else 1, attempts)
                calculated |= found[0]
                used |= found[1]
            row("split hours {:>2}, attempts {:>2}".format(want, attempts), calculated, used)
        calculated, used, _ = pick(peak_requests(severity, flows, loading_n0, usable), converged, attempts)
        row("split peaks,    attempts {:>2}".format(attempts), calculated, used)
    return rows


# ----------------------------------------------------------------- PowerFactory runs

def pieces(pairs, steps, size):
    """The pairs calculated when every piece of `size` hours takes all contingencies selected in it."""
    calculated = set()
    for first in range(0, steps, size):
        hours = range(first, min(first + size, steps))
        chosen = {j for hour, j in pairs if hour in hours}
        calculated.update((hour, j) for hour in hours for j in chosen)
    return calculated


def screen_dc(study_case, branches, vector, start, steps, limit):
    """P: (hour, contingency name) with a DC loading from 80 % of the limit on, or without a converged DC row."""
    with Analysis(study_case, branches, 1, 0, limit) as analysis:
        analysis.sweep(start, steps)
        found, good, moments = read_sweep(analysis.command, vector, start, start + steps * 3600 - 1, 0.8 * limit,
                                          analysis.outages, ("p_rescnt", "p_rescntDC"))
        names = list(analysis.outages)
    if len(moments) != steps:
        raise RuntimeError("the DC sweep wrote {} of {} hours".format(len(moments), steps))
    selected = {((moment - start) // 3600, name) for moment, name, _element in found}
    selected.update(((moment - start) // 3600, name) for moment in moments for name in names
                    if (moment, name) not in good)
    return selected


def blocks_of(pairs, names, size=None):
    """[first hour, length, contingencies] of consecutive selected hours, at most `size` long."""
    selected = {}
    for hour, j in pairs:
        selected.setdefault(hour, set()).add(names[j])
    blocks = []
    for hour in sorted(selected):
        if blocks and hour == blocks[-1][0] + blocks[-1][1] and (size is None or hour // size == blocks[-1][0] // size):
            blocks[-1][1] += 1
            blocks[-1][2] |= selected[hour]
        else:
            blocks.append([hour, 1, set(selected[hour])])
    return blocks


def recalculate(label, study_case, branches, vector, start, pairs, names, limit, reference, size=None):
    """Calculate only the selected hours in PowerFactory; time it and compare the values with REF."""
    found, began = {}, time.monotonic()
    blocks = blocks_of(pairs, names, size)
    with Analysis(study_case, branches, 0, 0, limit) as analysis:
        for first, length, contingencies in blocks:
            analysis.only(contingencies)
            analysis.sweep(start + first * 3600, length)
            values, _, _ = read_sweep(analysis.command, vector, start + first * 3600,
                                      start + (first + length) * 3600 - 1, STORE_FROM, analysis.outages)
            found.update(values)
    seconds = time.monotonic() - began
    index = {name: j for j, name in names.items()}
    wanted = {(start + hour * 3600, names[j]) for hour, j in pairs}
    expected = {key: value for key, value in reference.items() if key[:2] in wanted}
    mine = {key: value for key, value in found.items() if key[:2] in wanted and key[1] in index}
    differences = [abs(mine[key] - value) for key, value in expected.items() if key in mine]
    lost = sum(1 for key in expected if key not in mine)
    check(not lost and max(differences, default=0.0) < 0.1, "{} {} single hours give the values of REF".format(label, len(blocks)),
          "{} values, {} missing, largest difference {:.3f} %-points".format(len(expected), lost,
                                                                             max(differences, default=0.0)))
    return seconds, len(blocks)


def stage(label, steps, study_case, branches, vector, start, model):
    import numpy as np

    emit("")
    emit("=== {} ({} hours, {} contingencies)".format(label, steps, len(branches)))
    names = {j: contingency_name(j, branch) for j, branch in enumerate(branches)}

    with Analysis(study_case, branches, 0, 0, LIMIT) as analysis:
        began = time.monotonic()
        analysis.sweep(start, steps)
        values, good, moments = read_sweep(analysis.command, vector, start, start + steps * 3600 - 1, STORE_FROM,
                                           analysis.outages)
        ref_seconds = time.monotonic() - began
    check(len(moments) == steps, label + " REF calculated", "{} of {} hours".format(len(moments), steps))
    index = {name: j for j, name in names.items()}
    never = sorted(name for name in names.values() if not any(c == name for _, c in good))
    emit("  REF {:.1f} s; {} of {} load flows not converged; never converged: {}".format(
        ref_seconds, steps * len(names) - len(good), steps * len(names), ", ".join(never) or "none"))
    valid = {key: value for key, value in values.items() if key[:2] in good}
    limit = LIMIT if any(value >= LIMIT for value in valid.values()) else FALLBACK_LIMIT
    emit("  limit used: {:.0f} %".format(limit))
    reference = {((moment - start) // 3600, index[name], element): value
                 for (moment, name, element), value in valid.items()}
    flagged = {key[1:] for key, value in values.items() if value >= limit} - {
        key[1:] for key, value in valid.items() if value >= limit}
    emit("  not counted: {} violation(s) that exist only in load flows flagged as not converged".format(len(flagged)))

    began = time.monotonic()
    lodf, bridges, rating = model
    P, Q, loading, unusable = base_flows(study_case, branches, vector, start, steps)
    _, predicted = screen(P, Q, loading, unusable, lodf, rating, limit - MARGIN)
    usable = [not flag for flag in unusable]
    splitting = {int(j) for j in bridges}
    severity = {j: predicted(j).tolist() for j in range(len(branches)) if j not in splitting}
    flows = {j: np.hypot(P[:, j], Q[:, j]).tolist() for j in splitting}
    estimate_seconds = time.monotonic() - began
    emit("  estimate (n-0 simulation and DC model): {:.1f} s; {} contingencies split the network".format(
        estimate_seconds, len(splitting)))

    def converged(hour, j):
        return (start + hour * 3600, names[j]) in good

    keys = {key_of(branch): name_of(branch) for branch in branches}
    chosen, extra = {}, {"E": estimate_seconds, "B": estimate_seconds, "C": estimate_seconds}
    selections = {"E": {(hour, j) for hour in range(steps) for j in splitting} | {
        (hour, j) for j, table in severity.items() for hour in range(steps)
        if not usable[hour] or max(table[hour]) >= limit - MARGIN}}
    high = loading >= limit - MARGIN
    emit("  n-0: {} of {} hours have an element from {:.0f} % on without any outage (most in one hour: {})".format(
        int(high.any(axis=1).sum()), steps, limit - MARGIN, int(high.sum(axis=1).max())))
    selections["F"] = {(hour, j) for hour in range(steps) for j in splitting}
    for j in severity:
        after = predicted(j)
        rising = ((after >= limit - MARGIN) & (after - loading >= RISE)).any(axis=1)
        selections["F"] |= {(hour, j) for hour in range(steps) if not usable[hour] or rising[hour]}
    extra["F"] = estimate_seconds
    try:
        began = time.monotonic()
        selections["P"] = {(hour, index[name]) for hour, name in
                           screen_dc(study_case, branches, vector, start, steps, limit)}
        extra["P"] = time.monotonic() - began
    except Exception as exc:
        report("FAILED", label + " P screening", "{}: {}".format(type(exc).__name__, exc))

    def line(variant, calculated, used, lost):
        truth, missed = score(used, reference, limit)
        emit("  RESULT {}  AC cases {:>6} of {} ({:.1f} %)  hours {:>4} of {}  violations of REF {}  missed {} "
             "(of them splitting contingencies {})  not assessed {}".format(
                 variant, len(calculated), steps * len(names), 100.0 * len(calculated) / (steps * len(names)),
                 len({hour for hour, _ in calculated}), steps, len(truth), len(missed),
                 sum(1 for item in missed if item[0] in splitting), len(lost)))
        for j, element, worst, found in missed[:20]:
            emit("      missed: contingency {} element {}: REF {:.1f} %, found {}".format(
                names[j], keys.get(element, element), worst,
                "below {:.0f} % or not calculated".format(STORE_FROM) if found is None else "{:.1f} %".format(found)))
        if len(missed) > 20:
            emit("      ... {} more missed".format(len(missed) - 20))

    for variant in ("P", "E"):
        if variant in selections:
            chosen[variant] = pieces(selections[variant], steps, PIECE)
            used = {pair for pair in chosen[variant] if converged(*pair)}
            emit("  {} selected {} contingency x hour pairs, {} with the pieces of {} h".format(
                variant, len(selections[variant]), len(chosen[variant]), PIECE))
            line(variant, chosen[variant], used, set(range(len(branches))) - {j for _, j in used})
    chosen["F"] = selections["F"]
    used = {pair for pair in chosen["F"] if converged(*pair)}
    line("F", chosen["F"], used, set(range(len(branches))) - {j for _, j in used})
    truth, missed = score(used, reference, limit)
    anyway = sum(1 for _, element, _, _ in missed
                 for k, branch in enumerate(branches) if key_of(branch) == element and loading[:, k].max() >= limit - MARGIN)
    emit("    of the {} missed by F, {} are elements that are loaded from {:.0f} % on already in n-0".format(
        len(missed), anyway, limit - MARGIN))
    for variant in ("A", "B", "C"):
        requests = requests_for(variant, severity, flows, usable, limit - MARGIN)
        calculated, used, lost = pick(requests, converged, ATTEMPTS)
        chosen[variant] = calculated
        line(variant, calculated, used, lost)
    requests = peak_requests(severity, flows, loading.tolist(), usable)
    calculated, used, lost = pick(requests, converged, max(SCAN_ATTEMPTS))
    chosen["D"], extra["D"] = calculated, estimate_seconds
    line("D", calculated, used, lost)
    emit("  D needs {} run(s) one after the other for its fallbacks; TIME D below calculates all hours at once".format(
        rounds(requests, converged, max(SCAN_ATTEMPTS))))
    ever = {j for j, name in names.items() if any(other == name for _, other in good)}
    for row in scan(severity, flows, loading.tolist(), usable, converged, reference, limit, ever):
        emit("  SCAN  {}  AC cases {:>5}  missed {:>3} (splitting {:>3})  not assessed {:>3} (converging in another "
             "hour {:>3})  below worst {:.1f}".format(*row))
    for variant in ("P", "E", "F", "B", "C", "D"):
        if variant not in chosen:
            continue
        try:
            seconds, blocks = recalculate("{} {}".format(label, variant), study_case, branches, vector, start,
                                          chosen[variant], names, limit, values,
                                          PIECE if variant in ("P", "E") else None)
            emit("  TIME {}  {:.1f} s AC in {} block(s) + {:.1f} s screening = {:.1f} s; REF {:.1f} s".format(
                variant, seconds, blocks, extra[variant], seconds + extra[variant], ref_seconds))
        except Exception as exc:
            report("FAILED", "{} {} recalculation".format(label, variant), "{}: {}".format(type(exc).__name__, exc))


def main():
    global APP, LOG_PATH
    import powerfactory

    APP = powerfactory.GetApplication()
    del RESULTS[:]
    folder = os.path.join(os.path.expanduser("~"), "OutageAssessment", "probes")
    try:
        os.makedirs(folder, exist_ok=True)
        LOG_PATH = os.path.join(folder, "n1_variants_{}.log".format(datetime.now().strftime("%y%m%d-%H%M%S")))
    except OSError:
        LOG_PATH = None
    emit("[n-1 variants] BEGIN")
    emit("Log file: {}".format(LOG_PATH or "could not be written"))
    study_case = APP.GetActiveStudyCase()
    qds = APP.GetFromStudyCase("ComStatsim") if study_case is not None else None
    start = get(qds, "startTime") if qds is not None else None
    if not check(study_case is not None and start is not None, "study case and ComStatsim start time",
                 "{}, {}".format(name_of(study_case), start) if study_case is not None else "no study case"):
        return
    branches = [branch for kind in ("ElmLne", "ElmTr2") for branch in relevant(kind) if get(branch, "outserv", 0) == 0]
    check(bool(branches), "contingencies", str(len(branches)))
    vector = None
    try:
        vector = study_case.CreateObject("IntVec", PREFIX + "_column")
    except Exception:
        report("FAILED", "create an IntVec", "results are read value by value")
    # A quasi-dynamic simulation leaves the study time on its last step.
    study_time = APP.GetFromStudyCase("SetTime")
    clock = [(name, get(study_time, name)) for name in ("cDate", "cTime")]
    try:
        ends, nodes, reactance, rating = network(branches)
        lodf, bridges = lodf_matrix(ends, nodes, reactance)
        for label, steps in STAGES:
            try:
                stage(label, steps, study_case, branches, vector, int(start), (lodf, bridges, rating))
            except Exception as exc:
                report("FAILED", label, "{}: {}".format(type(exc).__name__, exc))
    finally:
        if vector is not None:
            vector.Delete()
        lost = [name for name, value in clock if value is None or not write(study_time, name, value)]
        check(not lost, "put the study time back", ", ".join(lost) or "read back")
        left = [name_of(item) for item in study_case.GetContents("{}*".format(PREFIX)) or []]
        check(not left, "temporary objects removed", ", ".join(left) or "none left")
        emit("SUMMARY  {} OK, {} FAILED".format(sum(1 for item in RESULTS if item[0] == "OK"),
                                                sum(1 for item in RESULTS if item[0] == "FAILED")))
        for status, action, evidence in RESULTS:
            if status != "OK":
                emit("  {} {}: {}".format(status, action, evidence))
        emit("Log file: {}".format(LOG_PATH or "could not be written"))
        emit("[n-1 variants] END")


if __name__ == "__main__":
    main()
