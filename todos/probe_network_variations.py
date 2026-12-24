"""Probe: which equipment is calculation relevant before and after the expansion stages?

n-1 defines its contingencies once, from the equipment that is calculation
relevant at the study time of the study case. This probe shows whether that
list changes with the study time. Run it in PowerFactory with the study case
active and send the whole output window.

It calculates and creates nothing. It changes only the study time of the
study case and puts it back at the end.
"""
import time

import powerfactory

CLASSES = ('ElmLne', 'ElmBranch', 'ElmZpu', 'ElmTr2', 'ElmTr3', 'ElmTr4', 'ElmSind', 'ElmScap', 'ElmShnt',
           'ElmSvs', 'ElmVsc', 'ElmVscmono', 'ElmSym', 'ElmAsm', 'ElmGenstat', 'ElmPvsys', 'ElmLod')
DAY = 86400

app = powerfactory.GetApplication()


def say(text):
    app.PrintPlain('VARIATION PROBE: ' + text)


def equipment():
    found = {}
    for kind in CLASSES:
        for item in app.GetCalcRelevantObjects('*.' + kind) or []:
            if item.GetClassName() == kind:
                found[item.GetFullName()] = '{} ({})'.format(item.loc_name, kind)
    return found


def set_clock(study_time, date, clock):
    study_time.cDate = date
    study_time.cTime = clock


def main():
    project = app.GetActiveProject()
    study_time = app.GetFromStudyCase('SetTime')
    if project is None or study_time is None:
        say('no active project or study case')
        return

    stages = sorted(project.GetContents('*.IntSstage', 1) or [], key=lambda stage: stage.tAcTime)
    active = {item.GetFullName() for item in app.GetActiveNetworkVariations() or []}
    say('{} active variation(s), {} expansion stage(s) in the project'.format(len(active), len(stages)))
    for stage in stages:
        variation = stage.GetParent()
        say('  stage {} of {} ({}), activation {}'.format(
            stage.loc_name, variation.loc_name,
            'active' if variation.GetFullName() in active else 'not active',
            time.strftime('%d.%m.%Y %H:%M', time.localtime(stage.tAcTime))))

    # An activation time of 0 (01.01.1970) means the stage has no date and is always in force.
    times = [stage.tAcTime for stage in stages
             if stage.GetParent().GetFullName() in active and stage.tAcTime > DAY]
    if not times:
        say('no active stage has a date after 1970, so the study time cannot change the equipment. In a copy of the '
            'project set the activation date of a stage that adds equipment into the report period, then run again')
        return

    start_date, start_clock = study_time.cDate, study_time.cTime
    say('study time of the study case: cDate {} cTime {}'.format(start_date, start_clock))
    seen = {'at the current study time': equipment()}
    try:
        for label, moment in (('one day before the first stage', min(times) - DAY),
                              ('one day after the last stage', max(times) + DAY)):
            local = time.localtime(moment)
            set_clock(study_time, int(time.strftime('%Y%m%d', local)), int(time.strftime('%H%M%S', local)))
            seen[label] = equipment()
    finally:
        set_clock(study_time, start_date, start_clock)
        say('study time put back: cDate {} cTime {}'.format(study_time.cDate, study_time.cTime))

    for label, found in seen.items():
        say('{}: {} element(s)'.format(label, len(found)))
    before = seen['one day before the first stage']
    after = seen['one day after the last stage']
    for title, names in (('only after the stages', sorted(set(after) - set(before))),
                         ('only before the stages', sorted(set(before) - set(after)))):
        say('{}: {}'.format(title, len(names)))
        for name in names:
            say('  ' + (after.get(name) or before.get(name)))


main()
