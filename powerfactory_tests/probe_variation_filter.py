"""Standalone ComPython probe: can a script deactivate a network variation and activate it again?

The case manager leaves unticked variations out of a run this way. CHANGES THE STUDY CASE: with SWITCH = True it
deactivates one active variation and activates it again at once. Use a copy of the project. With SWITCH = False it only
lists the variations.

Activate the project and study case, run this file as a ComPython and send back the output window.
"""

import powerfactory

SWITCH = True
NAME = ''  # loc_name of the variation to switch; empty: the first active one

CLASSES = ('ElmLne', 'ElmTr2', 'ElmTr3', 'ElmTerm', 'ElmSym', 'ElmLod')

app = powerfactory.GetApplication()


def say(text):
    app.PrintPlain('FILTER PROBE: ' + text)


def folder(item):
    names, parent = [], item.GetParent()
    while parent is not None and parent.GetClassName() == 'IntPrjfolder':
        names.append(parent.loc_name)
        parent = parent.GetParent()
    return ' / '.join(reversed(names))


def active():
    return [item.GetFullName() for item in app.GetActiveNetworkVariations() or []]


def counts():
    return ', '.join('{} {}'.format(len(app.GetCalcRelevantObjects('*.' + kind) or []), kind) for kind in CLASSES)


def main():
    project = app.GetActiveProject()
    if project is None or app.GetActiveStudyCase() is None:
        say('no active project or study case')
        return
    schemes = list(project.GetContents('*.IntScheme', 1) or [])
    before = active()
    say('{} variation(s), {} active'.format(len(schemes), len(before)))
    for item in schemes:
        say('  {} | folders: {} | {}'.format(item.loc_name, folder(item),
                                             'active' if item.GetFullName() in before else 'not active'))
    try:
        stage = app.GetRecordingStage()
        say('recording stage: {}'.format(stage.loc_name if stage is not None else 'none'))
    except Exception as exc:
        say('recording stage not readable: {}'.format(exc))
    chosen = [item for item in schemes if item.GetFullName() in before and (not NAME or item.loc_name == NAME)]
    if not SWITCH or not chosen:
        say('nothing switched')
        return
    scheme = chosen[0]
    say('equipment before: ' + counts())
    try:
        say('Deactivate({}) returned {!r}, IsActive now {!r}'.format(scheme.loc_name, scheme.Deactivate(),
                                                                     scheme.IsActive()))
        say('equipment without it: ' + counts())
    finally:
        say('Activate returned {!r}, IsActive now {!r}'.format(scheme.Activate(), scheme.IsActive()))
    say('equipment after: ' + counts())
    after = active()
    say('RESULT: active variations are {}'.format('the same as before, same order' if after == before else
        'the same set in another order' if sorted(after) == sorted(before) else 'DIFFERENT - check the study case'))


main()
