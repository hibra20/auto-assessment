"""Standalone ComPython probe: why do load flows of single outages not converge?

Activate the project and study case, then run this whole file as a separate ComPython. Nothing has to be set in a
dialog. Send back the output window, or the log file named in the first and last lines.

For every line and two-winding transformer it switches the element out (outserv), runs one load flow at the current
study time and switches it back. For the outages without convergence it repeats the load flow with one setting of the
load flow command changed at a time. The settings are changed on a temporary copy of the command (OA_probe*), so the
command of the study case stays as it is. Every outserv is put back and read back.
"""

import os
from datetime import datetime

APP = None
LOG_PATH = None
PREFIX = "OA_probe"
SETTINGS = ("iopt_net", "iopt_apdist", "iPbalancing", "iopt_lim", "iopt_plim", "iopt_at", "iopt_asht", "iopt_pq",
            "iopt_flat", "itrlx", "ictrlx", "erreq", "errlf")
CHANGES = tuple(("iopt_apdist", value) for value in range(4)) + tuple(("iPbalancing", value) for value in range(6)) + (
    ("iopt_lim", 0), ("iopt_plim", 0), ("iopt_at", 0), ("iopt_asht", 0), ("iopt_flat", 1), ("itrlx", 100))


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


def key_of(obj):
    return obj.GetFullName()


def described(obj, attribute):
    try:
        return str(obj.GetAttributeDescription(attribute))
    except Exception:
        return ""


def settings_of(command):
    emit("  load flow command '{}'".format(name_of(command)))
    for name in SETTINGS:
        value = get(command, name)
        if value is not None:
            emit("    {:<12} = {!r:<8} {}".format(name, value, described(command, name)))


def generators():
    """[(object, MW in service)] of synchronous machines and static generators."""
    found = []
    for kind in ("ElmSym", "ElmGenstat"):
        for item in relevant(kind):
            if get(item, "outserv", 0) == 0:
                found.append((item, get(item, "pgini", 0.0) * get(item, "ngnum", 1)))
    return found


def references():
    machines = [item for item in relevant("ElmSym") if get(item, "ip_ctrl") == 1]
    return machines + [item for item in relevant("ElmXnet") if get(item, "bustp") == "SL"]


def cut_off(element, machines, reference):
    """MW of generation that loses its connection to the reference machine when `element` is out."""
    parent = {}

    def root(key):
        parent.setdefault(key, key)
        while parent[key] != key:
            parent[key] = parent[parent[key]]
            key = parent[key]
        return key

    def join(cubicles):
        nodes = [key_of(c.GetAttribute("cterm")) for c in cubicles if c is not None and c.IsClosed()]
        for other in nodes[1:]:
            parent[root(other)] = root(nodes[0])

    for switch in relevant("ElmCoup"):
        if get(switch, "on_off") == 1 and get(switch, "outserv", 0) == 0:
            join([get(switch, "bus1"), get(switch, "bus2")])
    for kind, sides in (("ElmLne", ("bus1", "bus2")), ("ElmTr2", ("bushv", "buslv")),
                        ("ElmTr3", ("bushv", "busmv", "buslv"))):
        for branch in relevant(kind):
            if get(branch, "outserv", 0) == 0 and key_of(branch) != key_of(element):
                join([get(branch, side) for side in sides])

    def island(item):
        cubicle = get(item, "bus1")
        return root(key_of(cubicle.GetAttribute("cterm"))) if cubicle is not None and cubicle.IsClosed() else None

    home = island(reference)
    return sum(power for item, power in machines if island(item) != home)


def solve(command, reference):
    """(return code, text): the load flow, and for a converged one the reference machine and the voltage range."""
    code = command.Execute()
    if code != 0:
        return code, "code {}".format(code)
    voltages = [value for value in (get(node, "m:u") for node in relevant("ElmTerm")) if value]
    text = "converged"
    if reference is not None:
        power = get(reference, "m:P:bus1")
        if power is not None:
            text += ", {} {:.0f} MW".format(name_of(reference), power)
    if voltages:
        text += ", u {:.3f} to {:.3f}".format(min(voltages), max(voltages))
    return code, text


def without(element, command, reference):
    """One load flow with `element` out of service; None when it cannot be switched."""
    before = get(element, "outserv")
    if before != 0 or not write(element, "outserv", 1):
        return None
    try:
        return solve(command, reference)
    finally:
        if not write(element, "outserv", before):
            emit("FAILED  switch {} back: outserv should be {!r}".format(name_of(element), before))


def probe(command, study_case):
    machines, found = generators(), references()
    for item in found:
        kind = get(item, "typ_id")
        emit("  reference: {} ({}), dispatch {} MW, rating {} MVA".format(
            name_of(item), item.GetClassName(), get(item, "pgini"), get(kind, "sgn") if kind is not None else None))
    reference = found[0] if found else None
    emit("  generation in service: {:.0f} MW from {} machines".format(sum(p for _, p in machines), len(machines)))
    emit("  base case: {}".format(solve(command, reference)[1]))

    elements = [item for kind in ("ElmLne", "ElmTr2") for item in relevant(kind) if get(item, "outserv", 0) == 0]
    emit("")
    emit("=== {} single outages with the settings as they are".format(len(elements)))
    failed = []
    for element in elements:
        result = without(element, command, reference)
        if result is None:
            emit("  {}: outserv could not be set".format(name_of(element)))
            continue
        lost = cut_off(element, machines, reference) if reference is not None else 0.0
        if result[0] != 0 or lost:
            emit("  {:<24} cuts off {:>6.0f} MW  {}".format(name_of(element), lost, result[1]))
        if result[0] != 0:
            failed.append(element)
    emit("  {} of {} without convergence".format(len(failed), len(elements)))
    if not failed:
        return

    emit("")
    emit("=== the {} without convergence, one setting changed at a time".format(len(failed)))
    for attribute, value in CHANGES:
        if get(command, attribute) is None or get(command, attribute) == value:
            continue
        trial = study_case.AddCopy(command, PREFIX + "_trial")
        try:
            label = "{} = {}".format(attribute, value)
            if not write(trial, attribute, value):
                emit("  {:<18} not taken".format(label))
                continue
            results = [(element, without(element, trial, reference)) for element in failed]
            good = [(element, result) for element, result in results if result is not None and result[0] == 0]
            emit("  {:<18} {:>2} of {} converge  {}".format(label, len(good), len(failed), described(trial, attribute)))
            for element, result in good[:3]:
                emit("      {}: {}".format(name_of(element), result[1]))
        finally:
            trial.Delete()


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
    ldf = APP.GetFromStudyCase("ComLdf") if study_case is not None else None
    if ldf is None:
        emit("FAILED  no active study case or no load flow command")
        return
    emit("  study case {}".format(name_of(study_case)))
    settings_of(ldf)
    for owner in ("ComSimoutage", "ComStatsim"):
        other = APP.GetFromStudyCase(owner)
        for item in (other.GetContents("*.ComLdf", 1) or []) if other is not None else []:
            emit("  inside {}:".format(owner))
            settings_of(item)
    command = study_case.AddCopy(ldf, PREFIX + "_ldf")
    try:
        probe(command, study_case)
    finally:
        command.Delete()
        left = [name_of(item) for item in study_case.GetContents(PREFIX + "*") or []]
        emit("")
        emit("temporary objects left: {}".format(", ".join(left) or "none"))
        emit("Log file: {}".format(LOG_PATH or "could not be written"))
        emit("[convergence] END")


if __name__ == "__main__":
    main()
