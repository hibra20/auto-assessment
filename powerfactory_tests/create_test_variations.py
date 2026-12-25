"""Standalone ComPython: create random network variations with expansion stages in 2026, for tests.

WRITES INTO THE PROJECT. It adds, in the folder 'OA test variations' of the variations folder, COUNT variations with one
expansion stage each. A stage takes lines out of service (outserv = 1) or deletes them from its date on.

It never activates or deactivates a variation, so no calculation changes until you activate one by hand. After the tests
deactivate and delete the variations by hand; the script removes nothing.

1. Set PROJECT_NAME to the exact name of the active project (the script prints it when it is wrong).
2. Run this whole file as a ComPython and send back the output window.

It adds no new equipment: PowerFactory records that only in an active stage.
"""

import random
import time

import powerfactory

PROJECT_NAME = ''           # safety: nothing is created unless this is the name of the active project
COUNT = 3                   # number of variations
LINES_PER_STAGE = (1, 2)    # smallest and largest number of lines a stage changes
FIRST, LAST = (2026, 1, 1), (2026, 12, 31)
SEED = 2026                 # the same seed gives the same variations; None: different ones every time
FOLDER = 'OA test variations'
PREFIX = 'OA_TEST_'
DELETE_OBJECT, DELTA_OBJECT = 1, 2

app = powerfactory.GetApplication()


def say(text):
    app.PrintPlain('TEST VARIATIONS: ' + text)


def moment(date):
    return int(time.mktime(date + (0, 0, 0, 0, 0, -1)))


def meshed_lines():
    """Lines in service whose two ends have other connections too, so that switching one off cuts nothing off."""
    found = []
    for line in app.GetCalcRelevantObjects('*.ElmLne') or []:
        if line.GetAttribute('outserv') != 0:
            continue
        try:
            ends = [line.GetCubicle(side).cterm for side in (0, 1)]
            if any(len(end.GetConnectedElements() or []) < 3 for end in ends):
                continue
        except Exception:
            continue
        found.append(line)
    return sorted(found, key=lambda line: line.GetFullName())


def test_folder():
    root = app.GetProjectFolder('scheme')
    if root is None:
        return None
    found = root.GetContents(FOLDER + '.IntPrjfolder') or []
    return found[0] if found else root.CreateObject('IntPrjfolder', FOLDER)


def next_name(folder):
    taken = {item.loc_name for item in folder.GetContents('*.IntScheme') or []}
    number = 1
    while '{}{:02d}'.format(PREFIX, number) in taken:
        number += 1
    return '{}{:02d}'.format(PREFIX, number)


def change(stage, line, delete):
    """One line in the stage; what was done, None when PowerFactory refused it."""
    item = stage.CreateStageObject(DELETE_OBJECT if delete else DELTA_OBJECT, line)
    if item is None:
        return None
    if delete:
        return 'deletes ' + line.loc_name
    if stage.WriteValue(1, line, 'outserv') != 0:
        return None
    return 'takes {} out of service'.format(line.loc_name)


def main():
    project = app.GetActiveProject()
    if project is None or app.GetActiveStudyCase() is None:
        say('no active project or study case')
        return
    if project.loc_name != PROJECT_NAME:
        say('nothing created: set PROJECT_NAME = {!r} in the script to confirm the project'.format(project.loc_name))
        return
    lines = meshed_lines()
    folder = test_folder()
    if not lines or folder is None:
        say('nothing created: {}'.format('no meshed line in service' if not lines else 'no variations folder'))
        return
    chance = random.Random(SEED)
    chance.shuffle(lines)
    active_before = sorted(item.GetFullName() for item in app.GetActiveNetworkVariations() or [])
    first, last = moment(FIRST), moment(LAST)
    for _ in range(COUNT):
        wanted = chance.randint(*LINES_PER_STAGE)
        chosen, lines = lines[:wanted], lines[wanted:]
        if not chosen:
            say('no line left for another variation')
            break
        date = first + chance.randrange(0, (last - first) // 3600 + 1) * 3600
        name = next_name(folder)
        scheme = folder.CreateObject('IntScheme', name)
        stage = scheme.NewStage(name + ' stage', date, 0) if scheme is not None else None
        if stage is None:
            say('{}: the variation or its stage could not be created'.format(name))
            break
        stamp = time.strftime('%d.%m.%Y %H:%M', time.localtime(date))
        say('{}, stage from {}'.format(name, stamp))
        for line in chosen:
            done = change(stage, line, chance.random() < 0.5)
            say('  ' + (done or 'FAILED for {}: PowerFactory refused the change'.format(line.loc_name)))
    active_after = sorted(item.GetFullName() for item in app.GetActiveNetworkVariations() or [])
    say('active variations: {}'.format('unchanged' if active_after == active_before else
                                       'CHANGED - check the study case'))
    say("activate the new variations by hand (right click, Activate) when you want to test with them")


main()
