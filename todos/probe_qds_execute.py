"""Probe: why does ComStatsim.Execute() answer "method call failed"?

Run in PowerFactory with the same project and study case as the failed assessment. Each test sets one thing the
assessment sets before the REF run, calculates, and puts it back. Send the whole output window, including the
messages of PowerFactory between the tests. Every test is a full quasi-dynamic simulation.
"""
import powerfactory

app = powerfactory.GetApplication()
study = app.GetActiveStudyCase()
qds = app.GetFromStudyCase('ComStatsim')
NAMES = ('results', 'iopt_maint', 'iEnableParal', 'calcPeriod', 'startTime', 'endTime', 'stepSize', 'stepUnit')


def read(name):
    try:
        value = qds.GetAttribute(name)
    except Exception as exc:
        return 'unreadable ({})'.format(exc)
    return value.GetFullName() if hasattr(value, 'GetFullName') else value


def attempt(title, changes):
    app.PrintPlain('')
    app.PrintPlain('===== TEST: {} ====='.format(title))
    before = []
    try:
        for name, value in changes:
            before.append((name, qds.GetAttribute(name)))
            qds.SetAttribute(name, value)
            app.PrintPlain('set {} -> reads {}'.format(name, read(name)))
        app.PrintPlain('Execute returned {!r}'.format(qds.Execute()))
        app.PrintPlain('results afterwards: {}'.format(read('results')))
    except Exception as exc:
        app.PrintPlain('FAILED: {}: {}'.format(type(exc).__name__, exc))
    finally:
        for name, value in reversed(before):
            try:
                qds.SetAttribute(name, value)
            except Exception as exc:
                app.PrintPlain('NOT RESTORED {} = {!r}: {}'.format(name, value, exc))


if study is None or qds is None:
    app.PrintPlain('No active study case or no ComStatsim.')
else:
    app.PrintPlain('study case: {}'.format(study.GetFullName()))
    for name in NAMES:
        app.PrintPlain('{} = {}'.format(name, read(name)))
    attempt('1 as set', [])
    attempt('2 without planned outages (as for REF)', [('iopt_maint', 0)])
    attempt('3 parallel computation on', [('iopt_maint', 0), ('iEnableParal', 1)])
    attempt('4 parallel computation off', [('iopt_maint', 0), ('iEnableParal', 0)])
    own = study.CreateObject('ElmRes', 'OA_probe_result')
    try:
        attempt('5 with a new empty result object', [('iopt_maint', 0), ('results', own)])
    finally:
        own.Delete()
    app.PrintPlain('')
    app.PrintPlain('===== PROBE END =====')
