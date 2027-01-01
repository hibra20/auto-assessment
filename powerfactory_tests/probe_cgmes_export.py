"""Standalone ComPython probe: can the network be handed to the dashboard as CGMES, and how fast?

USE A COPY OF THE PROJECT. It writes:
  - CIM RDF IDs for objects that have none (ComGridtocim.AssignCimRdfIds), only with ASSIGN_IDS and only if some lack one,
  - the grids to export in the command ComGridtocim of the study case,
  - the study time, which is put back and checked.
It runs a load flow before each export, never switches a variation and changes no equipment data.

1. Activate the copy, its study case and the variations. At least one active stage needs a date after 1970 that adds or
   removes equipment (powerfactory_tests/create_test_variations.py makes stages that remove some).
2. Set PROJECT_NAME to the exact name of the active project (the script prints it when it is wrong).
3. Run this whole file as a ComPython. Send back the folder named in the last line: log, result.json and the ZIP files.
   They contain names of equipment and grids of the project.

Questions, answered YES, NO or UNKNOWN at the end:
  fast_way                   does IsObjectActive(time) give the same network as moving the study time?
  modified_filter            does IsObjectModifiedByVariation name every object that comes or goes?
  ids_stable                 did objects that had an ID keep it, and does a second export carry the same IDs?
  export_follows_study_time  does the export hold the network of the study time?
  export_ids_match           are the IDs in the files those of the objects (cimRdfId)?
  gl_profile                 are there positions (profile GL) in the files?
  bulk_read                  does the blockwise reading give the same values as the single one?
  coordinates                does the model itself hold coordinates?
"""

import json
import re
import time
import xml.etree.ElementTree as ElementTree
import zipfile
from collections import Counter
from datetime import datetime
from pathlib import Path

PROJECT_NAME = ""     # safety: nothing is written unless this is the name of the active project
ASSIGN_IDS = True     # let PowerFactory assign the missing CIM RDF IDs
LOAD_FLOW = True      # a load flow before each export, for the profile SV

DAY = 86400
CLASSES = ("ElmTerm", "ElmSubstat", "ElmTrfstat", "ElmSite", "ElmLne", "ElmBranch", "ElmZpu", "ElmTr2", "ElmTr3", "ElmTr4",
           "ElmSind", "ElmScap", "ElmShnt", "ElmSvs", "ElmVsc", "ElmVscmono", "ElmSym", "ElmAsm", "ElmGenstat", "ElmPvsys",
           "ElmLod", "ElmXnet", "ElmCoup", "StaSwitch")
# The classes whose objects must be found again in the files, with the CIM class they become.
COMPARED = {"ElmLne": "ACLineSegment", "ElmTr2": "PowerTransformer", "ElmTr3": "PowerTransformer"}
PLACES = ("ElmTerm", "ElmSubstat", "ElmTrfstat", "ElmSite")
EXPORT_CODES = {1: "conversion failed", 2: "export failed"}
RDF = "{http://www.w3.org/1999/02/22-rdf-syntax-ns#}"

APP = None
FOLDER = None
RESULT = {"answers": {}, "seconds": {}, "counts": {}, "exports": {}, "commands": {}}


def emit(message):
    if FOLDER is not None:
        with open(FOLDER / "log.txt", "a", encoding="utf-8") as stream:
            stream.write(message + "\n")
    APP.PrintPlain("CGMES PROBE: " + message)


def answer(question, found, evidence):
    """`found` None: not decided."""
    text = "UNKNOWN" if found is None else "YES" if found else "NO"
    RESULT["answers"][question] = {"answer": text, "evidence": evidence}
    emit("  -> {}: {}  ({})".format(question, text, evidence))


def timed(label, work, *args):
    started = time.perf_counter()
    value = work(*args)
    RESULT["seconds"][label] = round(time.perf_counter() - started, 3)
    return value


def read(obj, name, default=None):
    try:
        return obj.GetAttribute(name)
    except Exception:
        return default


def plain_id(value):
    """One object is "_x" where it is described and "#_x" or "urn:uuid:x" elsewhere."""
    text = str(value).strip()
    for start in ("#", "urn:uuid:", "_"):
        text = text[len(start):] if text.startswith(start) else text
    return text


def ids_of(obj):
    value = read(obj, "cimRdfId")
    values = value if isinstance(value, (list, tuple)) else [value]
    return tuple(sorted({plain_id(item) for item in values if isinstance(item, str) and item.strip()}))


def relevant(hidden=False, classes=CLASSES):
    """{full name: object}; `hidden`: with what the active variations hide at the study time."""
    found = APP.GetCalcRelevantObjects(",".join("*." + kind for kind in classes), 1, 0, int(hidden)) or []
    return {item.GetFullName(): item for item in found}


def moment_text(moment):
    return time.strftime("%d.%m.%Y %H:%M:%S", time.localtime(moment))


def set_study_time(clock, moment):
    local = time.localtime(moment)
    for name, form in (("cDate", "%Y%m%d"), ("cTime", "%H%M%S")):
        clock.SetAttribute(name, int(time.strftime(form, local)))


# ------------------------------- variations -------------------------------

def dated_stages():
    """The activation times of the active stages after 1970, each once, the earliest first."""
    found = set()
    for variation in APP.GetActiveNetworkVariations() or []:
        for stage in variation.GetContents("*.IntSstage") or []:
            moment = read(stage, "tAcTime") or 0
            excluded = None
            try:
                excluded = bool(stage.IsExcluded())
            except Exception:
                pass
            emit("  {} / {}: {}{}".format(read(variation, "loc_name"), read(stage, "loc_name"),
                                          moment_text(moment) if moment > DAY else "no date, always in force",
                                          ", excluded" if excluded else ""))
            if moment > DAY and not excluded:
                found.add(int(moment))
    return sorted(found)


def network_states(clock, stages):
    """The network by moving the study time against the one of IsObjectActive; returns every object of all states."""
    emit("2 Network states")
    everything = timed("list all objects with the hidden ones", relevant, True)
    RESULT["counts"]["objects with the hidden ones"] = len(everything)
    if not stages:
        reason = "no active stage has a date after 1970"
        answer("fast_way", None, reason)
        answer("modified_filter", None, reason)
        return everything
    moments = [("one day before the first stage", stages[0] - DAY)]
    for number, moment in enumerate(stages, 1):
        moments += [("stage {}: one minute before".format(number), moment - 60), ("stage {}: at the stage".format(number), moment),
                    ("stage {}: one day after".format(number), moment + DAY)]
    swept, sweep_seconds = {}, 0.0
    for label, moment in moments:
        started = time.perf_counter()
        set_study_time(clock, moment)
        swept[label] = relevant()
        sweep_seconds += time.perf_counter() - started
        emit("  {} ({}): {} objects".format(label, moment_text(moment), len(swept[label])))
    RESULT["seconds"]["study time moved, {} states".format(len(moments))] = round(sweep_seconds, 3)

    modified = timed("ask every object IsObjectModifiedByVariation", lambda: {
        key for key, item in everything.items() if item.IsObjectModifiedByVariation(1, 1, 0)})
    RESULT["counts"]["objects added or deleted by variations"] = len(modified)
    asked = timed("ask the modified ones IsObjectActive, {} states".format(len(moments)), lambda: {
        label: {key for key in modified if everything[key].IsObjectActive(int(moment))} for label, moment in moments})

    wrong = []
    for label, _moment in moments:
        known = modified | set(swept[label]) - set(everything)
        want = {key for key in swept[label] if key in known}
        missing, extra = want - asked[label], asked[label] - want
        if missing or extra:
            wrong.append("{}: {} missing, {} too many".format(label, len(missing), len(extra)))
            for key in sorted(missing | extra)[:10]:
                emit("    differs {}: {}".format(label, key))
    answer("fast_way", not wrong, "; ".join(wrong) or "{} states alike".format(len(moments)))

    states = [set(found) for found in swept.values()]
    changing = set.union(*states) - set.intersection(*states)
    unseen = changing - modified
    for key in sorted(unseen)[:10]:
        emit("    comes or goes without being named modified: {}".format(key))
    if changing:
        answer("modified_filter", not unseen, "{} of {} objects that come or go are named".format(len(changing - unseen), len(changing)))
    else:
        answer("modified_filter", None, "no stage adds or removes equipment")
    return everything


# ------------------------------- IDs and reading -------------------------------

def assign_ids(command, objects):
    emit("1 CIM RDF IDs")
    before = {key: ids_of(item) for key, item in objects.items()}
    missing = sum(not value for value in before.values())
    emit("  {} of {} objects have no ID".format(missing, len(before)))
    RESULT["counts"]["objects without ID"] = missing
    try:
        stage = APP.GetRecordingStage()
        emit("  recording stage: {}".format(read(stage, "loc_name") if stage is not None else "none"))
    except Exception as exc:
        emit("  recording stage not readable: {}".format(exc))
    if missing and ASSIGN_IDS:
        code = timed("assign the missing IDs", command.AssignCimRdfIds)
        emit("  AssignCimRdfIds: {}".format({0: "OK", 1: "no active project", 2: "duplicate IDs in the project"}.get(code, code)))
    after = {key: ids_of(item) for key, item in objects.items()}
    changed = [key for key, value in before.items() if value and after[key] != value]
    left = [key for key, value in after.items() if not value]
    RESULT["counts"]["objects without ID afterwards"] = len(left)
    RESULT["counts"]["classes without ID afterwards"] = dict(Counter(key.rpartition(".")[2] for key in left))
    several = Counter(len(value) for value in after.values())
    emit("  IDs per object: {}".format(dict(several)))
    return changed


def reading(objects):
    emit("3 Reading the values of the equipment")
    kinds = {}
    for item in objects.values():
        kinds.setdefault(item.GetClassName(), []).append(item)
    wrong, compared = [], 0
    single_seconds = bulk_seconds = 0.0
    for kind, items in kinds.items():
        names = [name for name in ("loc_name", "cimRdfId", "outserv", "GPSlat", "GPSlon") if read(items[0], name) is not None]
        started = time.perf_counter()
        single = [[read(item, name) for name in names] for item in items]
        single_seconds += time.perf_counter() - started
        try:
            APP.DefineTransferAttributes(kind, ",".join(names))
            started = time.perf_counter()
            bulk = [list(item.GetAttributes()) for item in items]
            bulk_seconds += time.perf_counter() - started
        except Exception as exc:
            wrong.append("{}: {}".format(kind, exc))
            continue
        compared += len(items)
        if bulk != single:
            wrong.append("{}: other values".format(kind))
    RESULT["seconds"]["read values one by one"] = round(single_seconds, 3)
    RESULT["seconds"]["read values blockwise"] = round(bulk_seconds, 3)
    answer("bulk_read", not wrong if compared or wrong else None, "; ".join(wrong) or "{} objects, {:.2f} s instead of {:.2f} s".format(
        compared, bulk_seconds, single_seconds))
    placed = Counter(item.GetClassName() for item in objects.values() if item.GetClassName() in PLACES
                     and (read(item, "GPSlat") or read(item, "GPSlon")))
    answer("coordinates", bool(placed), ", ".join("{} {}".format(n, kind) for kind, n in sorted(placed.items())) or "none in " + ", ".join(PLACES))


# ------------------------------- export -------------------------------

def catalogue(command):
    """Every setting of a command with its meaning and value: the names of the profile options are not documented."""
    kind = command.GetClassName()
    try:
        raw = json.loads(APP.GetAvailableAttributesAsJson(kind, "", 1, "e", "description,data_type,unit"))
        entries = raw.get("attributes") or []
    except Exception as exc:
        emit("  settings of {} not readable: {}".format(kind, exc))
        return
    emit("  {} settings of {}:".format(len(entries), kind))
    found = {}
    for entry in sorted(entries, key=lambda item: str(item.get("name"))):
        name = str(entry.get("name")).split(":")[-1]
        meaning = " | ".join(str(item.get("description") or "") for item in entry.get("instances") or [])
        value = read(command, name, "<unreadable>")
        shown = repr(value) if value is None or isinstance(value, (bool, int, float, str)) else "object or list"
        found[name] = {"meaning": " ".join(meaning.split()), "value": shown}
        emit("    {} = {}  {}".format(name, shown, found[name]["meaning"]))
    RESULT["commands"][kind] = found


def contents(path):
    """(profiles, number of objects by class, {class: ids}) of an exported ZIP file, or of ZIP files in it."""
    profiles, counts, ids, pending = {}, Counter(), {}, [zipfile.ZipFile(path)]
    while pending:
        with pending.pop() as archive:
            for name in archive.namelist():
                if name.lower().endswith(".zip"):
                    pending.append(zipfile.ZipFile(archive.open(name)))
                if not name.lower().endswith(".xml"):
                    continue
                with archive.open(name) as stream:
                    for element in ElementTree.parse(stream).getroot():
                        kind = element.tag.rpartition("}")[2]
                        if kind == "FullModel":
                            for child in element:
                                if child.tag.rpartition("}")[2] == "Model.profile":
                                    uri = re.sub(r"/[\d./]+$", "", (child.text or "").strip())
                                    profiles.setdefault(uri.rpartition("/")[2], []).append(name)
                            continue
                        described = element.get(RDF + "ID")
                        if described:
                            counts[kind] += 1
                            ids.setdefault(kind, set()).add(plain_id(described))
    return profiles, counts, ids


def export(command, label):
    """Exports the network of the study time; (ids by CIM class, {id: object name}) or None."""
    path = FOLDER / "{}.zip".format(label)
    if LOAD_FLOW:
        code = timed("load flow " + label, APP.GetFromStudyCase("ComLdf").Execute)
        emit("  {}: load flow returned {}".format(label, code))
    grids = [grid for grid in APP.GetCalcRelevantObjects("*.ElmNet") or [] if not read(grid, "fictborder")]
    command.SetGridsToExport(grids)
    code = timed("export " + label, command.ConvertAndExport, str(path), 0)
    messages = Counter()
    for index in range(command.GetNumberOfMessages() or 0):
        messages[(command.GetMessageSeverity(index), command.GetMessageDescription(index))] += 1
    for (severity, text), count in messages.most_common(25):
        emit("    {} x{}: {}".format(severity, count, text))
    if code or not path.is_file():
        emit("  {}: NOT exported: {}".format(label, EXPORT_CODES.get(code, code) if code else "there is no file"))
        return None
    profiles, counts, ids = contents(path)
    RESULT["exports"][label] = {"file": path.name, "bytes": path.stat().st_size, "grids": len(grids), "profiles": profiles,
                                "objects": dict(counts), "messages": sum(messages.values())}
    emit("  {}: {} grid(s), {:,} bytes in {} s, profiles {}".format(
        label, len(grids), path.stat().st_size, RESULT["seconds"]["export " + label], ", ".join(sorted(profiles)) or "none named"))
    emit("    " + ", ".join("{} {}".format(n, kind) for kind, n in counts.most_common(15)))
    model = {}
    for key, item in relevant(classes=tuple(COMPARED)).items():
        for identifier in ids_of(item):
            model[identifier] = key
    return ids, model


def exports(command, clock, stages, changed_ids):
    emit("4 Export")
    for other in (command, APP.GetFromStudyCase("ComCimdbexp")):
        if other is not None:
            catalogue(other)
    made = {}
    for label, moment in ([("first", stages[0] - DAY), ("last", stages[-1] + DAY), ("last_again", stages[-1] + DAY)] if stages
                          else [("first", None), ("first_again", None)]):
        if moment is not None:
            set_study_time(clock, moment)
        found = export(command, label)
        if found is not None:
            made[label] = found
    if not made:
        for question in ("ids_stable", "export_follows_study_time", "export_ids_match", "gl_profile"):
            answer(question, None, "nothing was exported")
        return
    held = {label: set().union(*(ids.get(kind, ()) for kind in set(COMPARED.values()))) for label, (ids, _model) in made.items()}
    again = [label for label in made if label.endswith("_again") and label[:-6] in made]
    same = all(held[label] == held[label[:-6]] for label in again)
    answer("ids_stable", None if not again and not changed_ids else not changed_ids and same,
           "{} IDs changed by the assignment, second export {}".format(
               len(changed_ids), "alike" if same and again else "different" if again else "not made"))
    gaps = []
    for label, (_ids, model) in made.items():
        lost, foreign = set(model) - held[label], held[label] - set(model)
        if lost or foreign:
            gaps.append("{}: {} of {} objects not in the files, {} IDs unknown to the model".format(
                label, len(lost), len(model), len(foreign)))
            for identifier in sorted(lost)[:10]:
                emit("    not in {}: {}".format(label, model[identifier]))
    some = any(model for _ids, model in made.values())
    answer("export_ids_match", not gaps if some else None, "; ".join(gaps) or "lines and transformers of {} export(s)".format(len(made)))
    if "first" in made and "last" in made:
        wanted = set(made["first"][1]) ^ set(made["last"][1])
        got = held["first"] ^ held["last"]
        if wanted:
            answer("export_follows_study_time", wanted <= got, "{} of {} lines and transformers that come or go do so in the files".format(
                len(wanted & got), len(wanted)))
        else:
            answer("export_follows_study_time", None, "no line or transformer comes or goes between the first and the last state")
    else:
        answer("export_follows_study_time", None, "needs an export of the first and of the last state")
    points = {label: RESULT["exports"][label]["objects"].get("PositionPoint", 0) for label in made}
    answer("gl_profile", any(points.values()), "positions: {}".format(points))


# ------------------------------- start -------------------------------

def main():
    global APP, FOLDER
    import powerfactory

    APP = powerfactory.GetApplication()
    project, case = APP.GetActiveProject(), APP.GetActiveStudyCase()
    clock = APP.GetFromStudyCase("SetTime") if case is not None else None
    if project is None or clock is None:
        emit("no active project or study case")
        return
    if read(project, "loc_name") != PROJECT_NAME:
        emit("nothing done. In a COPY of the project set PROJECT_NAME = {!r} in the script to confirm it".format(read(project, "loc_name")))
        return
    FOLDER = Path.home() / "OutageAssessment" / "probes" / "cgmes" / datetime.now().strftime("%Y%m%d_%H%M%S_%f")
    FOLDER.mkdir(parents=True)
    emit("BEGIN {} / {}".format(PROJECT_NAME, read(case, "loc_name")))
    before = clock.GetAttribute("cDate"), clock.GetAttribute("cTime")
    command = APP.GetFromStudyCase("ComGridtocim")
    emit("0 Active variations")
    found = {"stages": [], "changed": [], "objects": {}}

    def states():
        found["objects"] = network_states(clock, found["stages"])
    try:
        found["stages"] = dated_stages()
        for step in (lambda: found.update(changed=assign_ids(command, relevant(True))), states,
                     lambda: reading(found["objects"]), lambda: exports(command, clock, found["stages"], found["changed"])):
            try:
                step()
            except Exception as exc:
                emit("  FAILED: {}: {}".format(type(exc).__name__, exc))
                RESULT.setdefault("failures", []).append("{}: {}".format(type(exc).__name__, exc))
    finally:
        for name, value in zip(("cDate", "cTime"), before):
            clock.SetAttribute(name, value)
        after = clock.GetAttribute("cDate"), clock.GetAttribute("cTime")
        emit("study time {}".format("put back" if after == before else "NOT PUT BACK: set it to {} {} by hand".format(*before)))
    emit("ANSWERS")
    for question in ("fast_way", "modified_filter", "ids_stable", "export_follows_study_time", "export_ids_match", "gl_profile",
                     "bulk_read", "coordinates"):
        given = RESULT["answers"].setdefault(question, {"answer": "UNKNOWN", "evidence": "the step failed, see above"})
        emit("  {:<26} {:<8} {}".format(question, given["answer"], given["evidence"]))
    emit("SECONDS")
    for label, seconds in RESULT["seconds"].items():
        emit("  {:<60} {:>9.3f}".format(label, seconds))
    (FOLDER / "result.json").write_text(json.dumps(RESULT, indent=1, ensure_ascii=False), encoding="utf-8")
    emit("END. Send back this folder: {}".format(FOLDER))


if __name__ == "__main__":
    main()
