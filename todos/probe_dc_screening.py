"""Probe: what does a DC contingency analysis write when the same command is executed a second time?

The DC screening of the script gets results from the first execution only. Run
this whole file in PowerFactory with the study case active (IEEE39) and send
the whole output window.

It creates a temporary contingency analysis (OA_probe_DC) with three line
outages, executes it twice for different hours, then a new one once, lists what
the result attributes hold after every run and deletes both.
"""
import time

import powerfactory

ATTRIBUTES = ('p_rescnt', 'p_rescntDC')
HOUR = 3600

app = powerfactory.GetApplication()


def say(text):
    app.PrintPlain('DC PROBE: ' + text)


def create(study_case, name, lines):
    command = study_case.CreateObject('ComSimoutage', name)
    for line in lines:
        command.CreateObject('ComOutage', line.loc_name).SetObjs([line])
    command.iopt_Linear = 1
    command.iEnableTS = 1
    command.calcPeriod = 4
    command.stepUnit = 2
    command.stepSize = 1
    return command


def run(command, start, hours, label):
    end = start + hours * HOUR
    bounds = [('startTime', start), ('endTime', end)]
    if end > (command.endTime or 0):
        bounds.reverse()
    for name, value in bounds:
        setattr(command, name, value)
    code = command.Execute()
    say('{}: asked {} to {}, Execute returned {}'.format(label, clock(start), clock(end - HOUR), code))
    for attribute in ATTRIBUTES:
        result = getattr(command, attribute, None)
        if result is None:
            say('  {}: empty'.format(attribute))
            continue
        moments = sorted(sub.cnttime for sub in result.GetContents('*.ElmRes') or [])
        say('  {}: {} ({}), {} sub-result(s){}'.format(
            attribute, result.loc_name, result.GetFullName(), len(moments),
            ', {} to {}'.format(clock(moments[0]), clock(moments[-1])) if moments else ''))


def clock(moment):
    return time.strftime('%d.%m.%Y %H:%M', time.localtime(moment))


def main():
    study_case = app.GetActiveStudyCase()
    study_time = app.GetFromStudyCase('SetTime')
    lines = sorted(app.GetCalcRelevantObjects('*.ElmLne') or [], key=lambda line: line.loc_name)[:3]
    if study_case is None or study_time is None or not lines:
        say('no active study case or no line')
        return
    date, saved_clock = study_time.cDate, study_time.cTime
    say('study time: cDate = {!r}, cTime = {!r}'.format(date, saved_clock))
    # Any hours will do: the question is only whether a second execution writes results.
    first = int(time.mktime((2014, 1, 2, 0, 0, 0, 0, 0, -1)))
    made = []
    try:
        command = create(study_case, 'OA_probe_DC', lines)
        made.append(command)
        run(command, first, 3, 'first run')
        run(command, first + 24 * HOUR, 5, 'second run of the same command')
        command = create(study_case, 'OA_probe_DC_new', lines)
        made.append(command)
        run(command, first + 48 * HOUR, 4, 'first run of a new command')
    finally:
        for command in made:
            command.Delete()
        study_time.cDate, study_time.cTime = date, saved_clock
        say('temporary analyses deleted, study time put back')


main()
