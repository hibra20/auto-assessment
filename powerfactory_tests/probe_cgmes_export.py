"""Standalone ComPython probe: can the network of the active project be handed to the dashboard as CGMES, and how fast?

Only active variations count; none is switched, and no equipment data is written. With READ_ONLY nothing at all is written and the
tests that need it are SKIPPED. Without it the study time is moved and put back, and the export runs through a command of its own.

  fast_way_now               does IsObjectActive(time) give the network of the present study time?             read only
  ids_complete               does every object that can be exported have a CIM RDF ID?                          read only
  ids_unique                 is no ID held by two objects?                                                     read only
  coordinates                does the model itself hold coordinates?                                           read only
  fast_way                   do IsObjectModifiedByVariation and IsObjectActive give the network of every stage?
  modified_filter            does IsObjectModifiedByVariation name every object that comes or goes?
  ids_stable                 did objects that had an ID keep it, and does a second export carry the same IDs?
  export_follows_study_time  do exactly the lines and transformers that come or go do so in the files?
  export_ids_match           are the IDs of lines and transformers in the files those of the objects (cimRdfId)?
  gl_profile                 is the profile GL in the files, with positions?
  bulk_read                  does the blockwise reading give the same values as the single one?

YES, NO: tested. UNKNOWN: nothing there to test it with. SKIPPED: not allowed or not safe. FAILED: the test itself broke.

What cannot be undone: a deleted command lies in the recycle bin; IDs of ASSIGN_IDS stay, and while a stage is recording they may
be recorded in it; the former DefineTransferAttributes cannot be read. The state of a calculation cannot be restored either, so
with results in memory nothing is moved or exported.

Assumed, not stated in the Python reference of PowerFactory 2026:
  - GetStudyTimeObject belongs to the Application (the reference names no class for it)
  - SetTime.cDate and cTime are the texts YYYYMMDD and HHMMSS, local time like IntSstage.tAcTime (seen in 2026)
  - cimRdfId holds the CIM RDF IDs, and StaSwitch never gets one (seen in 2026)
  - ConvertAndExport may write missing IDs, needs no load flow, and works with a command that is a copy
  - GetCalcRelevantObjects("*.*") lists every object the export gives an ID to
  - moving the study time and back leaves variations, recording stage and operation scenario as they were (the first two are checked)
"""

import re
import shutil
import tempfile
import time
import uuid
import zipfile
from collections import Counter
from pathlib import Path
from xml.parsers import expat

READ_ONLY = True      # write nothing in PowerFactory; wins over the other switches
ASSIGN_IDS = False    # let PowerFactory write the missing CIM RDF IDs of the whole project; they stay
SHOW_NAMES = False    # print names, dates of stages and the texts of errors
KEEP_FILES = False    # keep the exported files, unencrypted, in the temporary folder
LOAD_FLOW = False     # a load flow before each export, for the profile SV

MAX_DEPTH = 2                     # archives inside each other, below the exported one
MAX_FILES = 500                   # files in all archives
MAX_XML = 1024 ** 3               # bytes of one unpacked file
MAX_BYTES = 4 * 1024 ** 3         # bytes of all unpacked files

DAY = 86400
CLASSES = ("ElmTerm", "ElmSubstat", "ElmTrfstat", "ElmSite", "ElmLne", "ElmBranch", "ElmZpu", "ElmTr2", "ElmTr3", "ElmTr4",
           "ElmSind", "ElmScap", "ElmShnt", "ElmSvs", "ElmVsc", "ElmVscmono", "ElmSym", "ElmAsm", "ElmGenstat", "ElmPvsys",
           "ElmLod", "ElmXnet", "ElmCoup", "StaSwitch")
# The classes whose objects must be found again in the files, with the CIM class they become.
COMPARED = {"ElmLne": "ACLineSegment", "ElmTr2": "PowerTransformer", "ElmTr3": "PowerTransformer"}
PLACES = ("ElmTerm", "ElmSubstat", "ElmTrfstat", "ElmSite")
WITHOUT_ID = ("StaSwitch",)
TIME = {"cDate": "%Y%m%d", "cTime": "%H%M%S"}
EXPORT_CODES = {1: "conversion failed", 2: "export failed"}
RDF = "http://www.w3.org/1999/02/22-rdf-syntax-ns#}"

YES, NO, UNKNOWN, SKIPPED, FAILED = "YES", "NO", "UNKNOWN", "SKIPPED", "FAILED"
STAGE_TESTS = ("fast_way", "modified_filter")
EXPORT_TESTS = ("ids_stable", "export_follows_study_time", "export_ids_match", "gl_profile")
QUESTIONS = ("fast_way_now", *STAGE_TESTS, "ids_complete", "ids_unique", *EXPORT_TESTS, "bulk_read", "coordinates")

APP = None
LINES, ANSWERS, SECONDS = [], {}, {}
STARTED = time.perf_counter()
UNDO = {}        # {what was changed: what puts it back and returns (put back?, status)}


class Stop(Exception):
    """Ends a test with a status; the text holds no names."""
    def __init__(self, status, why):
        super().__init__(why)
        self.status = status


def writable():
    if READ_ONLY:
        raise Stop(SKIPPED, "READ_ONLY")


def write(work, *args):
    """The only way to anything that writes in PowerFactory."""
    writable()
    return work(*args)


def emit(message):
    """Printed at the end in one piece, apart from the messages of PowerFactory."""
    LINES.append(message)


def progress(message):
    """Printed at once, with the seconds since the start."""
    APP.PrintPlain("... {:>6.1f} s  {}".format(time.perf_counter() - STARTED, message))
    try:
        APP.GetOutputWindow().Flush()
    except Exception:
        return    # shown later then


def answer(question, status, evidence):
    ANSWERS[question] = (status, evidence)


def trouble(exc):
    return "{}: {}".format(type(exc).__name__, exc) if SHOW_NAMES else type(exc).__name__


def shown(full_name):
    return full_name if SHOW_NAMES else "one " + full_name.rpartition(".")[2]


def listed(counts):
    return ", ".join("{} {}".format(kind, n) for kind, n in counts.most_common(25)) or "none"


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
    return frozenset(plain_id(item) for item in values if isinstance(item, str) and item.strip())


def relevant(hidden=False, classes=CLASSES):
    """The objects of the network; `hidden`: with what the active variations hide at the study time."""
    return APP.GetCalcRelevantObjects(",".join("*." + kind for kind in classes), 1, 0, int(hidden)) or []


def by_name(objects):
    found = {item.GetFullName(): item for item in objects}
    if len(found) != len(objects):
        raise Stop(FAILED, "{} objects share their full name".format(len(objects) - len(found)))
    return found


def results_in_memory():
    """The calculations with valid results; one that cannot be asked counts as valid."""
    found = []
    for name, ask in (("load flow", "IsLdfValid"), ("RMS", "IsRmsValid"), ("short-circuit", "IsShcValid"), ("simulation", "IsSimValid")):
        try:
            valid = getattr(APP, ask)()
        except Exception:
            valid = True
        if valid:
            found.append(name)
    return found


def allowed(results):
    """Raises Stop where moving the study time or exporting would write in spite of READ_ONLY or lose results."""
    writable()
    if results:
        raise Stop(SKIPPED, "{} results are in memory and would be lost".format(", ".join(results)))


# ------------------------------- study time -------------------------------

def put_time_back(clock, before):
    """Date and time of day each on its own; (put back?, status)."""
    left = []
    for name, value in before.items():
        try:
            if read(clock, name) != value:
                write(clock.SetAttribute, name, value)
        except Exception:
            pass
        if read(clock, name) != value:
            left.append(name)
    return not left, "NOT PUT BACK: " + ", ".join(left) if left else "put back"


def move_time(clock, before, moment):
    UNDO.setdefault("study time", lambda: put_time_back(clock, before))
    for name, form in TIME.items():
        text = time.strftime(form, time.localtime(moment))
        write(clock.SetAttribute, name, text)   # text, PowerFactory refuses a number
        if int(read(clock, name) or -1) != int(text):
            raise Stop(FAILED, "the study time could not be set")


def dated_stages():
    """The activation times of the active stages after 1970, each once, the earliest first."""
    found, kinds = set(), Counter()
    for variation in APP.GetActiveNetworkVariations() or []:
        for stage in variation.GetContents("*.IntSstage") or []:
            moment = read(stage, "tAcTime") or 0
            try:
                excluded = bool(stage.IsExcluded())
            except Exception:
                excluded = False
            kind = "excluded" if excluded else "dated" if moment > DAY else "without a date"
            kinds[kind] += 1
            if kind == "dated":
                found.add(int(moment))
            if SHOW_NAMES:
                emit("  {} / {}: {}".format(read(variation, "loc_name"), read(stage, "loc_name"), time.strftime(
                    "%d.%m.%Y %H:%M:%S", time.localtime(moment)) if kind == "dated" else kind))
    emit("  {} active variations, stages: {}".format(len(APP.GetActiveNetworkVariations() or []), listed(kinds)))
    return sorted(found)


def state_now(clock, objects):
    """IsObjectActive against the network of the present study time."""
    moment = time.mktime(time.strptime("{:08d}{:06d}".format(*(int(read(clock, name)) for name in TIME)), "".join(TIME.values())))
    everything, there = by_name(objects), set(by_name(relevant()))
    active = timed("ask every object IsObjectActive", lambda: {
        key for key, item in everything.items() if item.IsObjectActive(int(moment))})
    wrong, hidden = active ^ there, len(set(everything) - there)
    answer("fast_way_now", NO if wrong else YES if hidden else UNKNOWN,
           "{} of {} objects differ".format(len(wrong), len(everything)) if wrong else
           "{} objects alike, {} of them hidden".format(len(everything), hidden) if hidden else "no object is hidden at the study time")


def network_states(clock, before, stages, objects, results):
    """The network by moving the study time against the one put together from the questions to the objects."""
    allowed(results)
    if not stages:
        raise Stop(UNKNOWN, "no active stage has a date after 1970")
    everything = by_name(objects)
    moments = [("one day before the first stage", stages[0] - DAY)]
    for number, moment in enumerate(stages, 1):
        moments += [("stage {}: one minute before".format(number), moment - 60), ("stage {}: at the stage".format(number), moment),
                    ("stage {}: one day after".format(number), moment + DAY)]
    swept = {}

    def sweep():
        for number, (label, moment) in enumerate(moments, 1):
            progress("network state {} of {}".format(number, len(moments)))
            move_time(clock, before, moment)
            swept[label] = set(by_name(relevant()))
    try:
        timed("study time moved, {} states".format(len(moments)), sweep)
    finally:
        put_time_back(clock, before)

    modified = timed("ask every object IsObjectModifiedByVariation", lambda: {
        key for key, item in everything.items() if item.IsObjectModifiedByVariation(1, 1, 0)})
    asked = timed("ask the modified ones IsObjectActive, {} states".format(len(moments)), lambda: {
        label: {key for key in modified if everything[key].IsObjectActive(int(moment))} for label, moment in moments})
    changing = set.union(*swept.values()) - set.intersection(*swept.values())
    emit("  objects per state: {}".format(", ".join(str(len(found)) for found in swept.values())))
    emit("  {} objects come or go, {} are named modified".format(len(changing), len(modified)))

    always, wrong = set(everything) - modified, []
    for label, found in swept.items():
        differing = (always | asked[label]) ^ found
        if differing:
            wrong.append("{}: {}".format(label, len(differing)))
            emit("    differs {}: {}".format(label, shown(min(differing))))
    unseen = changing - modified
    if not changing and not wrong:
        raise Stop(UNKNOWN, "no stage adds or removes equipment")
    answer("fast_way", NO if wrong else YES, "objects that differ, " + "; ".join(wrong[:4]) if wrong else "{} states alike".format(len(moments)))
    answer("modified_filter", NO if unseen else YES if changing else UNKNOWN,
           "{} of {} objects that come or go are named".format(len(changing - unseen), len(changing)))


# ------------------------------- IDs and reading -------------------------------

def id_holders():
    """[(object, its IDs)] of everything that can be exported and have an ID."""
    has, found = {}, []
    for number, item in enumerate(relevant(True, ("*",)), 1):
        if not number % 20000:
            progress("IDs of {:,} objects read".format(number))
        kind = item.GetClassName()
        if kind not in has:
            try:
                has[kind] = bool(item.HasAttribute("cimRdfId"))
            except Exception:
                has[kind] = True
        if has[kind]:
            found.append((item, ids_of(item)))
    return found


def without_id(holders):
    return Counter(item.GetClassName() for item, _ids in holders if not ids_of(item) and item.GetClassName() not in WITHOUT_ID)


def changed_ids(holders):
    return sum(ids_of(item) != ids for item, ids in holders)


def identifiers(holders):
    missing = without_id(holders)
    answer("ids_complete", NO if missing else YES if holders else UNKNOWN, "without ID: {}".format(listed(missing)) if missing else
           "{} objects with an ID".format(sum(bool(ids) for _item, ids in holders)))
    held = Counter(identifier for _item, ids in holders for identifier in ids)
    twice = {identifier for identifier, n in held.items() if n > 1}
    kinds = Counter(item.GetClassName() for item, ids in holders if ids & twice)
    answer("ids_unique", NO if twice else YES if held else UNKNOWN,
           "{} IDs held more than once, by {}".format(len(twice), listed(kinds)) if twice else "{} IDs".format(len(held)))


def coordinates(objects):
    placed = Counter(item.GetClassName() for item in objects if item.GetClassName() in PLACES and (read(item, "GPSlat") or read(item, "GPSlon")))
    answer("coordinates", YES if placed else NO if objects else UNKNOWN, listed(placed) if placed else "none in " + ", ".join(PLACES))


def bulk_read(objects):
    writable()
    UNDO["transfer attributes"] = lambda: (False, "changed for this session, the former ones cannot be read")
    kinds, wrong, seconds = {}, [], [0.0, 0.0]
    for item in objects:
        kinds.setdefault(item.GetClassName(), []).append(item)
    for kind, items in kinds.items():
        names = [name for name in ("loc_name", "cimRdfId", "outserv", "GPSlat", "GPSlon") if read(items[0], name) is not None]
        write(APP.DefineTransferAttributes, kind, ",".join(names))
        started = time.perf_counter()
        single = [[read(item, name) for name in names] for item in items]
        between = time.perf_counter()
        bulk = [list(item.GetAttributes()) for item in items]
        seconds = [seconds[0] + between - started, seconds[1] + time.perf_counter() - between]
        if bulk != single:
            wrong.append(kind)
    answer("bulk_read", NO if wrong else YES if objects else UNKNOWN, "other values: " + ", ".join(wrong) if wrong else
           "{} objects, {:.3f} s instead of {:.3f} s".format(len(objects), seconds[1], seconds[0]))


# ------------------------------- files -------------------------------

class Contents:
    def __init__(self):
        self.profiles, self.counts, self.ids, self.twice = set(), Counter(), {}, 0
        self.positions = self.files = self.bytes = 0


def contents(path):
    """What an exported ZIP file holds; nothing is unpacked to the disk."""
    found = Contents()
    unpack(str(path), found, 0)
    return found


def unpack(source, found, depth):
    if depth > MAX_DEPTH:
        raise Stop(FAILED, "the exported files are beyond the limit: archives inside each other")
    with zipfile.ZipFile(source) as archive:
        for entry in archive.infolist():
            found.files += 1
            found.bytes += entry.file_size
            if found.files > MAX_FILES or found.bytes > MAX_BYTES or entry.file_size > MAX_XML:
                raise Stop(FAILED, "the exported files are beyond the limit: number or size")
            if entry.filename.lower().endswith((".zip", ".xml")):
                with archive.open(entry) as stream:
                    if entry.filename.lower().endswith(".zip"):
                        unpack(stream, found, depth + 1)
                    else:
                        parse(stream, found)


def parse(stream, found):
    """One CIM XML file, read as a stream."""
    depth, text, profiles, positions, seen = 0, None, set(), 0, set()

    def start(tag, attributes):
        nonlocal depth, text, positions
        depth += 1
        kind = tag.rpartition("}")[2]
        described = attributes.get(RDF + "ID")
        if depth == 2 and kind == "PositionPoint" and (described or attributes.get(RDF + "about")):
            positions += 1
        if depth == 2 and described:
            identifier = plain_id(described)
            found.counts[kind] += 1
            found.ids.setdefault(kind, set()).add(identifier)
            found.twice += identifier in seen
            seen.add(identifier)
        text = "" if depth == 3 and kind == "Model.profile" else None

    def characters(part):
        nonlocal text
        text = None if text is None else text + part

    def end(_tag):
        nonlocal depth, text
        depth -= 1
        if text is not None:
            profiles.add(re.sub(r"/[\d./]+$", "", text.strip()).rpartition("/")[2])
        text = None

    def document_type(*_args):
        raise Stop(FAILED, "an exported file declares a document type")

    parser = expat.ParserCreate(namespace_separator="}")
    parser.StartElementHandler, parser.EndElementHandler, parser.CharacterDataHandler = start, end, characters
    parser.StartDoctypeDeclHandler = document_type
    parser.ParseFile(stream)
    found.profiles |= profiles
    if any(name.startswith("GeographicalLocation") for name in profiles):
        found.positions += positions


# ------------------------------- export -------------------------------

def own_command(case):
    """A command under a name of its own, with the settings of the one in the study case if there is one."""
    name = "CGMES_probe_" + uuid.uuid4().hex[:12]
    pattern = name + ".ComGridtocim"

    def delete():
        for item in case.GetContents(pattern) or []:
            write(item.Delete)
        left = case.GetContents(pattern)
        return not left, "NOT DELETED" if left else "deleted, in the recycle bin"

    present = case.GetContents("*.ComGridtocim") or []
    UNDO["export command"] = delete
    write(case.AddCopy, present[0], name) if present else write(case.CreateObject, "ComGridtocim", name)
    made = case.GetContents(pattern) or []
    if len(made) != 1:
        raise Stop(FAILED, "the study case takes no export command")
    return made[0]


def own_folder():
    folder = Path(tempfile.mkdtemp(prefix="cgmes_probe_"))

    def delete():
        if KEEP_FILES:
            return False, "kept in the temporary folder, " + folder.name
        shutil.rmtree(str(folder), ignore_errors=True)
        return not folder.exists(), "NOT DELETED, in the temporary folder, " + folder.name if folder.exists() else "deleted"
    UNDO["exported files"] = delete
    return folder


def load_flow(case, label):
    found = case.GetContents("*.ComLdf") or []
    if not found:
        raise Stop(FAILED, "the study case has no load flow command")

    def reset():
        if APP.IsLdfValid():
            write(APP.ResetCalculation)
        return not APP.IsLdfValid(), "STILL THERE" if APP.IsLdfValid() else "load flow of the probe reset, there were no results before"
    UNDO["calculation"] = reset
    code = timed("load flow " + label, write, found[0].Execute)
    if code:
        raise Stop(FAILED, "load flow failed with code {}".format(code))


def export(case, command, folder, label, holders):
    """Exports the network of the study time; (Contents, {object name: its IDs})."""
    if LOAD_FLOW:
        load_flow(case, label)
    path = folder / "{}.zip".format(label)
    grids = [grid for grid in APP.GetCalcRelevantObjects("*.ElmNet") or [] if not read(grid, "fictborder")]
    write(command.SetGridsToExport, grids)
    ids = [ids_of(item) for item, _before in holders]
    code = timed("export " + label, write, command.ConvertAndExport, str(path), 0)
    if not ASSIGN_IDS and ids != [ids_of(item) for item, _before in holders]:
        raise Stop(FAILED, "the export wrote CIM IDs")
    messages = Counter("{}{}".format(command.GetMessageSeverity(index), ": " + command.GetMessageDescription(index) if SHOW_NAMES else "")
                       for index in range(command.GetNumberOfMessages() or 0))
    emit("  {}: messages: {}".format(label, listed(messages)))
    if code or not path.is_file():
        raise Stop(FAILED, EXPORT_CODES.get(code, "code {}".format(code)) if code else "the export wrote no file")
    found = contents(path)
    model = {key: ids_of(item) for key, item in by_name(relevant()).items()}
    emit("  {}: {} grids, {:,} bytes, profiles {}".format(label, len(grids), path.stat().st_size, ", ".join(sorted(found.profiles)) or "none"))
    if label == "first":
        kinds = {identifier: kind for kind, ids in found.ids.items() for identifier in ids}
        emit("    in the files: " + listed(found.counts))
        emit("    objects of the model: " + listed(Counter("{} {}".format(
            key.rpartition(".")[2], next(("as " + kinds[identifier] for identifier in sorted(ids) if identifier in kinds), "not in the files"))
            for key, ids in model.items())))
    return found, model


def exports(case, clock, before, stages, holders, results):
    allowed(results)
    missing, reassigned = without_id(holders), 0
    if missing and not ASSIGN_IDS:
        raise Stop(SKIPPED, "the export could write the missing IDs of " + listed(missing))
    command = own_command(case)
    if missing:
        recording = APP.GetRecordingStage() is not None
        code = timed("assign the missing IDs", write, command.AssignCimRdfIds)
        reassigned = sum(bool(ids) and ids_of(item) != ids for item, ids in holders)
        emit("  AssignCimRdfIds: {}{}, still without ID: {}".format(
            {0: "OK", 1: "no active project", 2: "duplicate IDs in the project"}.get(code, code),
            ", a stage is recording and may hold them" if recording else "", listed(without_id(holders))))
        if code:
            raise Stop(FAILED, "the IDs could not be assigned, code {}".format(code))
    folder, made, failures = own_folder(), {}, []
    plan = [("first", stages[0] - DAY), ("last", stages[-1] + DAY), ("last_again", stages[-1] + DAY)] if stages else [
        ("first", None), ("first_again", None)]
    try:
        for label, moment in plan:
            if label.endswith("_again") and label[:-6] not in made:
                continue
            progress("export {}".format(label))
            try:
                if moment is not None:
                    move_time(clock, before, moment)
                made[label] = export(case, command, folder, label, holders)
            except Stop as stop:
                emit("  {}: {}".format(label, stop))
                failures.append(stop)
                if not ASSIGN_IDS and changed_ids(holders):
                    raise
    finally:
        put_time_back(clock, before)
    if not made:
        raise failures[0]
    judge(made, reassigned, stages)


def judge(made, reassigned, stages):
    held = {label: set().union(*(found.ids.get(kind, ()) for kind in COMPARED.values())) for label, (found, _model) in made.items()}
    again = next((label for label in made if label.endswith("_again")), None)
    if again:
        same = held[again] == held[again[:-6]]
        answer("ids_stable", YES if same and not reassigned else NO, "{} IDs changed by the assignment, second export {}".format(
            reassigned, "alike" if same else "different"))
    else:
        answer("ids_stable", FAILED, "there is no second export")

    gaps, some = [], False
    for label, (found, model) in made.items():
        compared = {key: ids for key, ids in model.items() if key.rpartition(".")[2] in COMPARED}
        some = some or bool(compared)
        owners = Counter(identifier for ids in model.values() for identifier in ids)
        lost = sorted(key for key, ids in compared.items() if not ids & held[label])
        foreign = held[label] - set(owners)
        twice = sum(n > 1 for n in owners.values()) + found.twice
        if lost or foreign or twice:
            gaps.append("{}: {} of {} objects not in the files, {} IDs unknown to the model, {} IDs twice".format(
                label, len(lost), len(compared), len(foreign), twice))
            for key in lost[:3]:
                emit("    not in {}: {}".format(label, shown(key)))
    answer("export_ids_match", NO if gaps else YES if some else UNKNOWN,
           "; ".join(gaps) if gaps else "lines and transformers of {} exports".format(len(made)) if some else "no line or transformer")

    if "first" in made and "last" in made:
        right, expected = True, 0
        for old, new in (("first", "last"), ("last", "first")):     # what comes, then what goes
            came = {key: ids for key, ids in made[new][1].items() if key not in made[old][1]}
            wanted = [ids for key, ids in came.items() if key.rpartition(".")[2] in COMPARED]
            got = held[new] - held[old]
            expected += len(wanted)
            right = right and all(ids & got for ids in wanted) and got <= set().union(*came.values())
        answer("export_follows_study_time", NO if not right else YES if expected else UNKNOWN,
               "{} lines and transformers come or go in the model, {} in the files".format(expected, len(held["first"] ^ held["last"])))
    elif not stages:
        answer("export_follows_study_time", UNKNOWN, "no active stage has a date after 1970")
    else:
        answer("export_follows_study_time", FAILED, "one of the two exports is missing")

    profile = any(name.startswith("GeographicalLocation") for found, _model in made.values() for name in found.profiles)
    answer("gl_profile", YES if any(found.positions for found, _model in made.values()) else NO, ", ".join(
        "{} positions in {}".format(found.positions, label) for label, (found, _model) in made.items()) if profile else "no GL profile")


# ------------------------------- start -------------------------------

def surroundings(project, case):
    """What must be the same afterwards: ({object name}, active variations and recording stage)."""
    there = [*(project.GetContents() or []), *(case.GetContents() or []), *(project.GetContents("*.CimArchive", 1) or [])]
    recording = APP.GetRecordingStage()
    return {item.GetFullName() for item in there}, (sorted(item.GetFullName() for item in APP.GetActiveNetworkVariations() or []),
                                                    recording and recording.GetFullName())


def closing(project, case, holders, before):
    """Puts everything back, each on its own, and tells what stays."""
    progress("put everything back")
    emit("CHANGES")
    stays = []

    def tell(what, work):
        try:
            clean, status = work()
        except BaseException as exc:     # an abort must not keep the rest from being put back
            clean, status = False, "NOT CHECKED, " + trouble(exc)
        emit("  {}: {}".format(what, status))
        if not clean:
            stays.append(what)

    def ids():
        n = changed_ids(holders)
        return not n, "{} of {} objects changed, they stay".format(n, len(holders)) if n else "as before"

    def others():
        new = Counter(name.rpartition(".")[2] for name in surroundings(project, case)[0] - before[0])
        return not new, listed(new)

    def variations():
        same = surroundings(project, case)[1] == before[1]
        return same, "as before" if same else "CHANGED"

    for what in ("study time", "calculation", "export command", "exported files", "transfer attributes"):
        tell(what, UNDO.get(what, lambda: (True, "not touched")))
    tell("CIM IDs", ids)
    tell("active variations and recording stage", variations)
    tell("other new objects", others)
    emit("  what stays: {}".format(", ".join(stays) or "nothing known"))


def probe(project, case, clock):
    emit("CGMES PROBE{}{}".format(" {} / {}".format(read(project, "loc_name"), read(case, "loc_name")) if SHOW_NAMES else "",
                                  ", read only" if READ_ONLY else ""))
    before = {name: read(clock, name) for name in TIME}
    if None in before.values():
        raise Stop(FAILED, "the study time cannot be read")
    progress("list the objects")
    around, results, stages = surroundings(project, case), results_in_memory(), dated_stages()
    objects = timed("list all objects with the hidden ones", relevant, True)
    progress("read the IDs of all objects")
    holders = timed("read all IDs", id_holders)
    emit("  {} objects, {} with room for an ID, results in memory: {}".format(len(objects), len(holders), ", ".join(results) or "none"))
    try:
        for questions, work in (
                (("fast_way_now",), lambda: state_now(clock, objects)),
                (("ids_complete", "ids_unique"), lambda: identifiers(holders)),
                (("coordinates",), lambda: coordinates(objects)),
                (STAGE_TESTS, lambda: network_states(clock, before, stages, objects, results)),
                (EXPORT_TESTS, lambda: exports(case, clock, before, stages, holders, results)),
                (("bulk_read",), lambda: bulk_read(objects))):
            progress("test " + ", ".join(questions))
            try:
                work()
            except Stop as stop:
                status, why = stop.status, str(stop)
            except Exception as exc:
                status, why = FAILED, trouble(exc)
            else:
                continue
            for question in questions:
                ANSWERS.setdefault(question, (status, why))
    finally:
        closing(project, case, holders, around)
    emit("ANSWERS")
    for question in QUESTIONS:
        emit("  {:<26} {:<8} {}".format(question, *ANSWERS.get(question, (FAILED, "no answer"))))
    emit("SECONDS")
    for label, seconds in SECONDS.items():
        emit("  {:<56} {:>8.3f}".format(label, seconds))


def main():
    global APP
    import powerfactory

    APP = powerfactory.GetApplication()
    try:
        project, case = APP.GetActiveProject(), APP.GetActiveStudyCase()
        clock = APP.GetStudyTimeObject() if case is not None else None
        if project is None or clock is None:
            emit("no active project or study case")
        else:
            probe(project, case, clock)
    except Exception as exc:
        emit("stopped: {}".format(exc if isinstance(exc, Stop) else trouble(exc)))
    finally:
        for line in LINES:
            APP.PrintPlain(line)


if __name__ == "__main__":
    main()
