"""Standalone ComPython probe: can the network of the active project be handed to the dashboard as CGMES, and how fast?

It switches no variation and changes no equipment data. The study time is moved and put back. The export runs through a
command of its own, which is deleted afterwards like the exported files. Calculation results in memory are lost. CIM RDF IDs
are written only with ASSIGN_IDS, and these stay in the project. What was put back is checked and printed.

  fast_way                   does IsObjectActive(time) give the same network as moving the study time?
  modified_filter            does IsObjectModifiedByVariation name every object that comes or goes?
  ids_stable                 did objects that had an ID keep it, and does a second export carry the same IDs?
  export_follows_study_time  does the export hold the network of the study time?
  export_ids_match           are the IDs of lines and transformers in the files those of the objects (cimRdfId)?
  gl_profile                 are there positions (profile GL) in the files?
  bulk_read                  does the blockwise reading give the same values as the single one?
  coordinates                does the model itself hold coordinates?
"""

import re
import shutil
import tempfile
import time
import xml.etree.ElementTree as ElementTree
import zipfile
from collections import Counter
from datetime import datetime
from pathlib import Path

ASSIGN_IDS = False    # let PowerFactory write the missing CIM RDF IDs of the whole project; this stays
SHOW_NAMES = False    # print the names of the project, its variations and its equipment
KEEP_FILES = False    # keep the exported files, unencrypted, in the home folder
LOAD_FLOW = True      # a load flow before each export, for the profile SV

DAY = 86400
CLASSES = ("ElmTerm", "ElmSubstat", "ElmTrfstat", "ElmSite", "ElmLne", "ElmBranch", "ElmZpu", "ElmTr2", "ElmTr3", "ElmTr4",
           "ElmSind", "ElmScap", "ElmShnt", "ElmSvs", "ElmVsc", "ElmVscmono", "ElmSym", "ElmAsm", "ElmGenstat", "ElmPvsys",
           "ElmLod", "ElmXnet", "ElmCoup", "StaSwitch")
# The classes whose objects must be found again in the files, with the CIM class they become.
COMPARED = {"ElmLne": "ACLineSegment", "ElmTr2": "PowerTransformer", "ElmTr3": "PowerTransformer"}
PLACES = ("ElmTerm", "ElmSubstat", "ElmTrfstat", "ElmSite")
COMMAND_NAME = "CGMES probe"
EXPORT_QUESTIONS = ("ids_stable", "export_follows_study_time", "export_ids_match", "gl_profile")
EXPORT_CODES = {1: "conversion failed", 2: "export failed"}
RDF = "{http://www.w3.org/1999/02/22-rdf-syntax-ns#}"

APP = None
FOLDER = None
LINES, ANSWERS, SECONDS, POSITIONS = [], {}, {}, {}


def emit(message):
    """Printed at the end in one piece, apart from the messages of PowerFactory."""
    LINES.append(message)


def shown(full_name):
    return full_name if SHOW_NAMES else "one " + full_name.rpartition(".")[2]


def answer(question, found, evidence):
    """`found` None: not decided."""
    ANSWERS[question] = ("UNKNOWN" if found is None else "YES" if found else "NO", evidence)


def timed(label, work, *args):
    started = time.perf_counter()
    value = work(*args)
    SECONDS[label] = round(time.perf_counter() - started, 3)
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
        clock.SetAttribute(name, time.strftime(form, local))   # text, PowerFactory refuses a number


# ------------------------------- variations -------------------------------

def dated_stages():
    """The activation times of the active stages after 1970, each once, the earliest first."""
    found = set()
    for number, variation in enumerate(APP.GetActiveNetworkVariations() or [], 1):
        for position, stage in enumerate(variation.GetContents("*.IntSstage") or [], 1):
            moment = read(stage, "tAcTime") or 0
            excluded = None
            try:
                excluded = bool(stage.IsExcluded())
            except Exception:
                pass
            name = "{} / {}".format(read(variation, "loc_name"), read(stage, "loc_name")) if SHOW_NAMES else \
                "variation {} / stage {}".format(number, position)
            emit("  {}: {}{}".format(name, moment_text(moment) if moment > DAY else "no date, always in force",
                                     ", excluded" if excluded else ""))
            if moment > DAY and not excluded:
                found.add(int(moment))
    return sorted(found)


def network_states(clock, stages, everything):
    """The network by moving the study time against the one of IsObjectActive."""
    emit("2 Network states, {} objects with the hidden ones".format(len(everything)))
    if not stages:
        reason = "no active stage has a date after 1970"
        answer("fast_way", None, reason)
        answer("modified_filter", None, reason)
        return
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
    SECONDS["study time moved, {} states".format(len(moments))] = round(sweep_seconds, 3)

    modified = timed("ask every object IsObjectModifiedByVariation", lambda: {
        key for key, item in everything.items() if item.IsObjectModifiedByVariation(1, 1, 0)})
    emit("  objects per state: {}".format(", ".join(str(len(found)) for found in swept.values())))
    emit("  {} objects added or deleted by variations".format(len(modified)))
    asked = timed("ask the modified ones IsObjectActive, {} states".format(len(moments)), lambda: {
        label: {key for key in modified if everything[key].IsObjectActive(int(moment))} for label, moment in moments})

    wrong = []
    for label, _moment in moments:
        known = modified | set(swept[label]) - set(everything)
        want = {key for key in swept[label] if key in known}
        missing, extra = want - asked[label], asked[label] - want
        if missing or extra:
            wrong.append("{}: {} missing, {} too many".format(label, len(missing), len(extra)))
            for key in sorted(missing | extra)[:3]:
                emit("    differs {}: {}".format(label, shown(key)))
    answer("fast_way", not wrong, "; ".join(wrong) or "{} states alike".format(len(moments)))

    states = [set(found) for found in swept.values()]
    changing = set.union(*states) - set.intersection(*states)
    unseen = changing - modified
    for key in sorted(unseen)[:5]:
        emit("    comes or goes without being named modified: {}".format(shown(key)))
    if changing:
        answer("modified_filter", not unseen, "{} of {} objects that come or go are named".format(len(changing - unseen), len(changing)))
    else:
        answer("modified_filter", None, "no stage adds or removes equipment")


# ------------------------------- IDs and reading -------------------------------

def assign_ids(command, objects):
    emit("1 CIM RDF IDs")
    before = {key: ids_of(item) for key, item in objects.items()}
    missing = sum(not value for value in before.values())
    emit("  {} of {} objects have no ID".format(missing, len(before)))
    if missing and ASSIGN_IDS:
        code = timed("assign the missing IDs", command.AssignCimRdfIds)
        emit("  AssignCimRdfIds: {}".format({0: "OK", 1: "no active project", 2: "duplicate IDs in the project"}.get(code, code)))
    after = {key: ids_of(item) for key, item in objects.items()}
    left = Counter(item.GetClassName() for key, item in objects.items() if not after[key])
    emit("  without ID now: {}".format(", ".join("{} {}".format(kind, n) for kind, n in left.most_common()) or "none"))
    return [key for key, value in before.items() if value and after[key] != value]


def reading(objects):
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
    SECONDS["read values one by one"] = round(single_seconds, 3)
    SECONDS["read values blockwise"] = round(bulk_seconds, 3)
    answer("bulk_read", not wrong if compared or wrong else None, "; ".join(wrong) or "{} objects, {:.2f} s instead of {:.2f} s".format(
        compared, bulk_seconds, single_seconds))
    placed = Counter(item.GetClassName() for item in objects.values() if item.GetClassName() in PLACES
                     and (read(item, "GPSlat") or read(item, "GPSlon")))
    answer("coordinates", bool(placed) if objects else None, ", ".join("{} {}".format(n, kind) for kind, n in sorted(placed.items())) or "none in " + ", ".join(PLACES))


# ------------------------------- export -------------------------------

def own_command(case):
    """A command of the probe itself, with the settings of the one in the study case if there is one."""
    found = case.GetContents("*.ComGridtocim") or []
    return case.AddCopy(found[0], COMMAND_NAME) if found else case.CreateObject("ComGridtocim", COMMAND_NAME)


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
        messages[(command.GetMessageSeverity(index),
                  command.GetMessageDescription(index) if SHOW_NAMES else "text only with SHOW_NAMES")] += 1
    for (severity, text), count in messages.most_common(6):
        emit("    {} x{}: {}".format(severity, count, text))
    if code or not path.is_file():
        emit("  {}: NOT exported: {}".format(label, EXPORT_CODES.get(code, code) if code else "there is no file"))
        return None
    profiles, counts, ids = contents(path)
    POSITIONS[label] = counts["PositionPoint"]
    emit("  {}: {} grid(s), {:,} bytes in {} s, profiles {}".format(
        label, len(grids), path.stat().st_size, SECONDS["export " + label], ", ".join(sorted(profiles)) or "none named"))
    if label == "first":
        emit("    in the files: " + ", ".join("{} {}".format(kind, n) for kind, n in counts.most_common(25)))
        kinds = {identifier: kind for kind, found in ids.items() for identifier in found}
        became = Counter("{} {}".format(item.GetClassName(), "as " + kinds[identifier] if identifier in kinds else "not in the files")
                         for item in relevant().values() for identifier in ids_of(item))
        emit("    objects of the model: " + ", ".join("{} {}".format(text, n) for text, n in sorted(became.items())))
    model = {}
    for key, item in relevant(classes=tuple(COMPARED)).items():
        for identifier in ids_of(item):
            model[identifier] = key
    return ids, model


def exports(command, clock, stages, objects, changed_ids):
    emit("3 Export")
    made = {}
    nameless = sum(item.GetClassName() in COMPARED and not ids_of(item) for item in objects.values())
    if nameless and not ASSIGN_IDS:   # the export could write IDs itself
        for question in EXPORT_QUESTIONS:
            answer(question, None, "not exported, {} lines and transformers have no ID".format(nameless))
        return
    for label, moment in ([("first", stages[0] - DAY), ("last", stages[-1] + DAY), ("last_again", stages[-1] + DAY)] if stages
                          else [("first", None), ("first_again", None)]):
        if moment is not None:
            set_study_time(clock, moment)
        found = export(command, label)
        if found is not None:
            made[label] = found
    if not made:
        for question in EXPORT_QUESTIONS:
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
            for identifier in sorted(lost)[:5]:
                emit("    not in {}: {}".format(label, shown(model[identifier])))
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
    answer("gl_profile", any(POSITIONS.values()), ", ".join("{} positions in {}".format(n, label) for label, n in POSITIONS.items()))


# ------------------------------- putting back -------------------------------

def put_back(clock, before, command, objects, ids):
    """Each on its own, so that one failure leaves no other undone."""
    def study_time():
        for name, value in zip(("cDate", "cTime"), before):
            clock.SetAttribute(name, value)
        return (clock.GetAttribute("cDate"), clock.GetAttribute("cTime")) == before

    def files():
        if not KEEP_FILES and FOLDER is not None:
            shutil.rmtree(str(FOLDER))
        return True

    def results():
        APP.ResetCalculation()
        return True

    emit("4 Put back")
    for label, work in (("study time as before", study_time), ("export command deleted", lambda: not command.Delete()),
                        ("calculation reset", results), ("files kept: {}".format(FOLDER) if KEEP_FILES else "files deleted", files)):
        try:
            done, why = work(), ""
        except Exception as exc:
            done, why = False, " ({})".format(type(exc).__name__)
        emit("  {}{}".format(label, "" if done else ": NOT DONE" + why))
    if not KEEP_FILES and FOLDER is not None and FOLDER.exists():
        emit("  the files are still in {}".format(FOLDER))
    changed = sum(ids_of(item) != ids[key] for key, item in objects.items())
    emit("  CIM IDs: {}".format("{} of {} objects CHANGED".format(changed, len(objects)) if changed else "as before"))


# ------------------------------- start -------------------------------

def probe(project, case, clock):
    global FOLDER
    emit("CGMES PROBE" + (" {} / {}".format(read(project, "loc_name"), read(case, "loc_name")) if SHOW_NAMES else ""))
    before = clock.GetAttribute("cDate"), clock.GetAttribute("cTime")
    emit("0 Active variations")
    stages, changed = dated_stages(), []
    objects = timed("list all objects with the hidden ones", relevant, True)
    ids = {key: ids_of(item) for key, item in objects.items()}
    command = own_command(case)
    if command is None:
        emit("stopped: the study case takes no export command")
        return
    try:
        if KEEP_FILES:
            FOLDER = Path.home() / "OutageAssessment" / "probes" / "cgmes" / datetime.now().strftime("%Y%m%d_%H%M%S_%f")
            FOLDER.mkdir(parents=True)
        else:
            FOLDER = Path(tempfile.mkdtemp(prefix="cgmes_probe_"))
        for step in (lambda: changed.extend(assign_ids(command, objects)), lambda: network_states(clock, stages, objects),
                     lambda: reading(objects), lambda: exports(command, clock, stages, objects, changed)):
            try:
                step()
            except Exception as exc:
                emit("  FAILED: {}: {}".format(type(exc).__name__, exc))
    finally:
        put_back(clock, before, command, objects, ids)
    emit("ANSWERS")
    for question in ("fast_way", "modified_filter", *EXPORT_QUESTIONS, "bulk_read", "coordinates"):
        emit("  {:<26} {:<8} {}".format(question, *ANSWERS.get(question, ("UNKNOWN", "the step failed"))))
    emit("SECONDS")
    for label, seconds in SECONDS.items():
        emit("  {:<56} {:>8.3f}".format(label, seconds))


def main():
    global APP
    import powerfactory

    APP = powerfactory.GetApplication()
    project, case = APP.GetActiveProject(), APP.GetActiveStudyCase()
    clock = APP.GetFromStudyCase("SetTime") if case is not None else None
    try:
        if project is None or clock is None:
            emit("no active project or study case")
        else:
            probe(project, case, clock)
    finally:
        for line in LINES:
            APP.PrintPlain(line)


if __name__ == "__main__":
    main()
