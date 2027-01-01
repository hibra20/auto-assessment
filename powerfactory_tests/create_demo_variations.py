"""Standalone ComPython: create demo network variations, one for every way a network can change.

USE A COPY OF THE PROJECT. Made for the 39 Bus New England System and the Transmission System example, but it takes its
lines from whatever network is active. It writes into the folder 'OA demo variations' of the variations folder:

  OA_DEMO_1 parallel line     a second line beside an existing one
  OA_DEMO_2 new substation    a line is cut: new bus in the middle, two lines and a load instead of the one line
  OA_DEMO_3 temporary line    a line that a second stage removes again, so it exists only in between
  OA_DEMO_4 decommissioning   an existing line is deleted
  OA_DEMO_5 out of service    an existing line stays in the model, but out of service

The stages are spread evenly over the period of the quasi-dynamic simulation (ComStatsim, user-defined period), otherwise over
FIRST to LAST. Lines with a planned outage and lines whose loss would cut something off are not used.

1. Set PROJECT_NAME to the exact name of the active project (the script prints it when it is wrong).
2. Numbers 1 to 3 add equipment, and PowerFactory records that only in an ACTIVE stage. Set ALLOW_ACTIVATION = True to let
   the script activate its own new variations while it fills them. It deactivates each one again and puts the study time
   and the recording stage back. It never switches a variation that was there before. With False only 4 and 5 are made.
3. Run this whole file as a ComPython, then activate the new variations by hand (right click, Activate).

Running it again skips what exists. To remove everything, deactivate the variations and delete the folder by hand.
"""

import time

import powerfactory

PROJECT_NAME = ""          # safety: nothing is created unless this is the name of the active project
ALLOW_ACTIVATION = False   # True: numbers 1 to 3, too
FIRST, LAST = (2026, 1, 1), (2026, 12, 31)   # used only when the ComStatsim has no user-defined period of 6 days or more
FOLDER = "OA demo variations"
PREFIX = "OA_DEMO_"

DELETE_OBJECT, DELTA_OBJECT = 1, 2
USER_DEFINED = 4     # ComStatsim.calcPeriod
STAGES = 6           # all variations together
# What connects two terminals, for the check that nothing is cut off.
BRANCHES = ("ElmLne", "ElmTr2", "ElmCoup", "ElmSind", "ElmScap", "ElmZpu")

app = powerfactory.GetApplication()


class NotCreated(Exception):
    """PowerFactory did not do what was asked."""


def say(text):
    app.PrintPlain("DEMO VARIATIONS: " + text)


def read(obj, name, default=None):
    try:
        return obj.GetAttribute(name)
    except Exception:
        return default


def write(obj, name, value):
    obj.SetAttribute(name, value)
    if obj.GetAttribute(name) != value:
        raise NotCreated("{}.{} was not taken".format(obj.GetAttribute("loc_name"), name))


def ends(branch):
    """The two terminals, None when one is missing."""
    try:
        found = [branch.GetCubicle(side).cterm for side in (0, 1)]
    except Exception:
        return None
    return found if all(found) else None


# ------------------------------- which lines, which times -------------------------------

def usable_lines():
    """Lines in service with a type and two terminals, without a planned outage, sorted by name."""
    planned = set()
    folder = app.GetProjectFolder("outage")
    for outage in (folder.GetContents("*.IntPlannedout", 1) or []) if folder is not None else []:
        planned |= {item.GetFullName() for item in read(outage, "components") or [] if item is not None}
    return sorted((line for line in app.GetCalcRelevantObjects("*.ElmLne") or []
                   if read(line, "outserv") == 0 and read(line, "typ_id") is not None and ends(line)
                   and line.GetFullName() not in planned), key=lambda line: line.GetFullName())


def choose(lines, others, removed):
    """`others` lines to build beside or cut, and `removed` lines that can all be missing while their ends stay connected."""
    around = {}
    for branch in app.GetCalcRelevantObjects(",".join("*." + kind for kind in BRANCHES)) or []:
        two = ends(branch) if read(branch, "outserv", 0) == 0 and read(branch, "on_off", 1) != 0 else None
        if two:
            key, (a, b) = branch.GetFullName(), [item.GetFullName() for item in two]
            around.setdefault(a, {})[key] = b
            around.setdefault(b, {})[key] = a
    gone, chosen, used = set(), [], set()

    def connected(a, b):
        seen, waiting = {a}, [a]
        while waiting:
            for key, other in around.get(waiting.pop(), {}).items():
                if key not in gone and other not in seen:
                    seen.add(other)
                    waiting.append(other)
        return b in seen

    # First lines that share no bus with one already chosen, so that the changes lie apart; then any.
    for apart in (True, False):
        for line in lines:
            two = [item.GetFullName() for item in ends(line)]
            if len(chosen) == removed or line in chosen or (apart and used & set(two)):
                continue
            gone.add(line.GetFullName())
            if connected(*two):
                chosen.append(line)
                used |= set(two)
            else:
                gone.discard(line.GetFullName())
    beside = []
    for apart in (True, False):
        for line in lines:
            two = {item.GetFullName() for item in ends(line)}
            if len(beside) < others and line not in chosen and line not in beside and not (apart and used & two):
                beside.append(line)
                used |= two
    return beside + chosen


def stage_times():
    """STAGES full hours, evenly over the period, none at its begin or end."""
    qds = app.GetFromStudyCase("ComStatsim")
    begin, end = (read(qds, name) for name in ("startTime", "endTime")) if qds is not None else (None, None)
    if read(qds, "calcPeriod") == USER_DEFINED and begin and end and end - begin >= STAGES * 86400:
        source = "period of the ComStatsim"
    else:
        begin, end = (int(time.mktime(date + (0, 0, 0, 0, 0, -1))) for date in (FIRST, LAST))
        source = "FIRST and LAST of the script: the ComStatsim has no user-defined period of {} days or more".format(STAGES)
    say("stages between {} and {} ({})".format(text_of(begin), text_of(end), source))
    return [int(begin) + int((end - begin) * number / (STAGES + 1)) // 3600 * 3600 for number in range(1, STAGES + 1)]


def text_of(moment):
    return time.strftime("%d.%m.%Y %H:%M", time.localtime(moment))


# ------------------------------- new equipment, only in the recording stage -------------------------------

def connect(item, name, attribute, terminal):
    cubicle = terminal.CreateObject("StaCubic", name)
    if cubicle is None:
        raise NotCreated("no cubicle at {}".format(terminal.GetAttribute("loc_name")))
    item.SetAttribute(attribute, cubicle)


def new_line(name, like, terminals, length):
    line = like.GetAttribute("cpGrid").CreateObject("ElmLne", name)
    if line is None:
        raise NotCreated("no line " + name)
    write(line, "typ_id", like.GetAttribute("typ_id"))
    write(line, "dline", length)
    for attribute, terminal in zip(("bus1", "bus2"), terminals):
        connect(line, name, attribute, terminal)
    got = ends(line)
    if got is None or [item.GetFullName() for item in got] != [item.GetFullName() for item in terminals]:
        raise NotCreated("{} is not connected at both ends".format(name))
    return line


def delete(stage, item):
    if stage.CreateStageObject(DELETE_OBJECT, item) is None:
        raise NotCreated("{} could not be deleted".format(item.GetAttribute("loc_name")))


def parallel_line(name, stages, line):
    new_line(name, line, ends(line), line.GetAttribute("dline"))
    return ["adds a line beside {}".format(line.loc_name)]


def new_substation(name, stages, line):
    first, second = ends(line)
    bus = line.GetAttribute("cpGrid").CreateObject("ElmTerm", name + " bus")
    if bus is None:
        raise NotCreated("no bus")
    write(bus, "uknom", first.GetAttribute("uknom"))
    places = [[read(end, axis) or 0.0 for end in (first, second)] for axis in ("GPSlat", "GPSlon")]
    if all(any(read(end, axis) for axis in ("GPSlat", "GPSlon")) for end in (first, second)):
        for axis, pair in zip(("GPSlat", "GPSlon"), places):
            bus.SetAttribute(axis, sum(pair) / 2.0)
    half = line.GetAttribute("dline") / 2.0
    new_line(name + " a", line, (first, bus), half)
    new_line(name + " b", line, (bus, second), half)
    load = line.GetAttribute("cpGrid").CreateObject("ElmLod", name + " load")
    load.SetAttribute("plini", 10.0)
    load.SetAttribute("qlini", 2.0)
    connect(load, name + " load", "bus1", bus)
    delete(stages[0], line)
    return ["cuts {} at a new bus with a load of 10 MW".format(line.loc_name)]


def temporary_line(name, stages, line):
    made = new_line(name, line, ends(line), line.GetAttribute("dline"))
    delete(stages[1], made)
    return ["adds a line beside {}".format(line.loc_name), "removes it again"]


def decommissioning(_name, stages, line):
    delete(stages[0], line)
    return ["deletes {}".format(line.loc_name)]


def out_of_service(_name, stages, line):
    if stages[0].CreateStageObject(DELTA_OBJECT, line) is None or stages[0].WriteValue(1, line, "outserv") != 0:
        raise NotCreated("{} could not be taken out of service".format(line.loc_name))
    return ["takes {} out of service".format(line.loc_name)]


# name, what fills it, the numbers of its stages in time, does it add equipment
VARIATIONS = (
    ("1 parallel line", parallel_line, (0,), True),
    ("2 new substation", new_substation, (1,), True),
    ("3 temporary line", temporary_line, (2, 4), True),
    ("4 decommissioning", decommissioning, (3,), False),
    ("5 out of service", out_of_service, (5,), False),
)


def create(folder, name, fill, moments, adds, line):
    """One variation with its stages; it is deactivated again, and removed when it could not be finished."""
    scheme = folder.CreateObject("IntScheme", name)
    try:
        # Only the first stage records. The others get their delete objects directly.
        made = [scheme.NewStage("{} stage {}".format(name, number), moment, int(adds and number == 1))
                for number, moment in enumerate(moments, 1)]
        stages = [stage for stage in made if hasattr(stage, "CreateStageObject")]
        if len(stages) != len(moments):   # the reference names an int as the return value
            stages = sorted(scheme.GetContents("*.IntSstage") or [], key=lambda stage: stage.GetAttribute("tAcTime"))
        if len(stages) != len(moments):
            raise NotCreated("the stages could not be created")
        if adds:
            recording = app.GetRecordingStage()
            if recording is None or recording.GetFullName() != stages[0].GetFullName():
                raise NotCreated("its stage is not the recording one, so nothing was added")
        for moment, text in zip(moments, fill(name, stages, line)):
            say("  {}  {}".format(text_of(moment), text))
    except Exception as exc:
        say("  FAILED {}: {}".format(name, exc))
        if adds:
            scheme.Deactivate()
        scheme.Delete()
        return False
    if adds:
        scheme.Deactivate()
    return True


def main():
    project = app.GetActiveProject()
    clock = app.GetFromStudyCase("SetTime") if app.GetActiveStudyCase() is not None else None
    if project is None or clock is None:
        say("no active project or study case")
        return
    if project.GetAttribute("loc_name") != PROJECT_NAME:
        say("nothing created. In a COPY of the project set PROJECT_NAME = {!r} in the script to confirm it".format(
            project.GetAttribute("loc_name")))
        return
    root = app.GetProjectFolder("scheme")
    removed = sum(not adds for *_rest, adds in VARIATIONS)   # these come last in VARIATIONS
    lines = choose(usable_lines(), len(VARIATIONS) - removed, removed)
    if root is None or len(lines) < len(VARIATIONS):
        say("nothing created: {}".format("no variations folder" if root is None else
                                         "only {} of {} suitable lines".format(len(lines), len(VARIATIONS))))
        return
    folder = next(iter(root.GetContents(FOLDER + ".IntPrjfolder") or []), None) or root.CreateObject("IntPrjfolder", FOLDER)
    existing = {item.GetAttribute("loc_name") for item in folder.GetContents("*.IntScheme") or []}
    times = stage_times()
    before = clock.GetAttribute("cDate"), clock.GetAttribute("cTime")
    active = sorted(item.GetFullName() for item in app.GetActiveNetworkVariations() or [])
    recording = app.GetRecordingStage()
    created = 0
    try:
        for (title, fill, numbers, adds), line in zip(VARIATIONS, lines):
            name = PREFIX + title
            if name in existing:
                say("{} exists, skipped".format(name))
            elif adds and not ALLOW_ACTIVATION:
                say("{} left out: it adds equipment, which needs ALLOW_ACTIVATION = True".format(name))
            else:
                say(name)
                created += create(folder, name, fill, [times[number] for number in numbers], adds, line)
    finally:
        now = app.GetRecordingStage()
        if recording is not None and (now is None or now.GetFullName() != recording.GetFullName()):
            recording.Activate(1)
        for attribute, value in zip(("cDate", "cTime"), before):
            clock.SetAttribute(attribute, value)
        now = app.GetRecordingStage()
        checks = (("study time", (clock.GetAttribute("cDate"), clock.GetAttribute("cTime")) == before),
                  ("active variations", sorted(item.GetFullName() for item in app.GetActiveNetworkVariations() or []) == active),
                  ("recording stage", (now and now.GetFullName()) == (recording and recording.GetFullName())))
        for label, same in checks:
            say("{}: {}".format(label, "as before" if same else "CHANGED - check the study case"))
    say("{} variation(s) created in '{}'. Activate them by hand (right click, Activate) before you calculate".format(created, FOLDER))


main()
