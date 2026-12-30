"""Standalone ComPython: main_qt.py gegen das Package, mit denselben Fällen im selben Netz, Ergebnisse und Laufzeiten.

Ein Start rechnet beide Versionen nacheinander und vergleicht sie selbst:

  main_qt    main_qt.py, alles in PowerFactory gerechnet, kein eigener Python-Prozess (die Referenz)
  package    outage_assessment, wie start_outage_assessment.py es startet
  vorher     ein älterer Stand des Package, nur mit PACKAGE_BEFORE: zeigt, was ein Umbau gebracht hat

Anleitung
1. Projekt und Study Case aktivieren. Im Case-Manager die Planungsfälle anlegen und mit Strg+S speichern. Für IEEE39
   legt create_ieee39_outages.py passende geplante Ausfälle an.
2. Diese Datei als ComPython direkt im Study Case ausführen, nicht unter einem IntReport: Es wird nichts veröffentlicht.
   Liegt sie nicht im Repository neben outage-assessment, unten REPOSITORY eintragen.
3. Warten, bis "[Vergleich] ENDE" erscheint. Das Ergebnis steht im Ausgabefenster und in
   ~/OutageAssessment/version_comparisons/<Zeit>/report.txt.

Damit der Vergleich gilt, setzt das Skript für jeden Lauf dasselbe: die gespeicherten Fälle, die Verfahren n-0, n-1 und
(n-1)', die n-1-Methode METHOD, keine parallele Rechnung der Zeitpunkte, keinen HTML-Bericht (main_qt.py hat keinen). Die
gespeicherte Datei bleibt unverändert. Die Reihenfolge wechselt mit jedem Durchgang, damit kein Lauf immer der erste ist.

Jeder Lauf behält wie sonst seine Ergebnisobjekte OA_<Zeit>_* im Study Case; der Bericht nennt sie. Eine Version nach der
anderen rechnet in PowerFactory, das Programm reagiert so lange nicht.
"""

# Ordner des Repositorys, in dem outage-assessment liegt. Leer: neben dieser Datei, sonst die installierte Fassung.
REPOSITORY = r''
# Ordner, der einen älteren Stand von outage_assessment enthält. Leer: kein dritter Vergleich.
PACKAGE_BEFORE = r''
# Durchgänge. Mit 2 zeigt sich, wie stark die Zeiten von allein schwanken.
REPEATS = 2
# 'full' = Full AC: beide Versionen rechnen dieselben Lastflüsse. Mit 'P' (DC screening) rechnet das Package Abschnitte neu,
# an denen PowerFactory scheitert, main_qt.py nicht; Unterschiede sind dann zu erwarten.
METHOD = 'full'
# Ab hier gelten zwei Zahlen als verschieden (absolut in % oder p.u.).
TOLERANCE = 1e-6

import contextlib
import gc
import importlib
import importlib.util
import json
import os
import statistics
import sys
import time
import traceback
from datetime import datetime
from pathlib import Path

INSTALLED = r'C:\LocalData\Outage-Assessments\source'
ASSESSMENTS = ['n-0', 'n-1', "(n-1)'"]
FORCED = {'n1_only_critical': False, 'n1_parallel_sweep': False}
CALCULATION = ('QDS calculation (PowerFactory)', 'n-1 contingency analysis (PowerFactory)')
REFERENCE, PACKAGE, BEFORE = 'main_qt', 'package', 'vorher'
EQUAL, KNOWN, DIFFERENT, NOT_COMPARABLE = 'GLEICH', 'GLEICH BIS AUF FAILED', 'ABWEICHEND', 'NICHT VERGLEICHBAR'


class ComparisonError(Exception):
    """Der Vergleich kann so nicht laufen; der Text sagt, was zu tun ist."""


def say(text):
    try:
        import powerfactory
        powerfactory.GetApplication().PrintPlain(text)
    except Exception:
        print(text, flush=True)


@contextlib.contextmanager
def one_application():
    """Im Block bekommen dieses Skript und beide Versionen dasselbe Application-Objekt.

    Jeder Aufruf von GetApplication() liefert sonst ein neues. Wird eines davon frei, etwa nach einer Ausgabezeile oder
    am Ende eines Laufs, gelten in PowerFactory auch die anderen als gelöscht ("app is already deleted").
    """
    import powerfactory
    get, app = powerfactory.GetApplication, powerfactory.GetApplication()
    powerfactory.GetApplication = lambda: app
    try:
        yield app
    finally:
        powerfactory.GetApplication = get


# --------------------------------------------- die Versionen laden ---------------------------------------------

def repository():
    """Der Ordner mit outage-assessment/ und powerfactory_tests/."""
    places = [Path(REPOSITORY)] if REPOSITORY else (
        [Path(__file__).resolve().parents[1]] if '__file__' in globals() else []) + [Path(INSTALLED)]
    for place in places:
        if (place / 'outage-assessment' / 'main_qt.py').is_file():
            return place
    raise ComparisonError('outage-assessment/main_qt.py nicht gefunden in: {}. REPOSITORY oben im Skript eintragen.'.format(
        ', '.join(map(str, places))))


def load_file(name, path):
    if not path.is_file():
        raise ComparisonError('Die Datei {} fehlt.'.format(path))
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def same_request(load, seen):
    """load_case_config einer Version, das für jeden Lauf dieselben Fälle und Einstellungen liefert."""
    def loaded(path):
        config = load(path)
        if config is None:
            return None
        config = dict(config, assessments=list(ASSESSMENTS), html_report=False, log_level='standard',
                      settings=dict(config.get('settings') or {}, n1_method=METHOD, **FORCED))
        seen['config'] = json.dumps({name: config.get(name) for name in ('assessments', 'background', 'cases', 'settings')},
                                    sort_keys=True)
        seen['ignored_variations'] = list(config.get('ignored_variations') or ())
        return config
    return loaded


def kept_results(build, seen):
    """build_cases_payload einer Version, das sich die Ergebnisse des Laufs merkt."""
    def built(study_case, results, *arguments, **options):
        seen['results'] = results
        return build(study_case, results, *arguments, **options)
    return built


def run_reference(root, seen):
    """main_qt.py mit allen Berechnungen in PowerFactory: (veröffentlicht oder fertig, Statistik, Version)."""
    inside = load_file('outage_assessment_reference_starter', root / 'powerfactory_tests' / 'run_main_qt_inside.py')
    module = inside.load_inside(str(root / 'outage-assessment' / 'main_qt.py'))
    module.CASE_SOURCE = 'saved'
    module.load_case_config = same_request(module.load_case_config, seen)
    module.build_cases_payload = kept_results(module.build_cases_payload, seen)
    seconds, finished = clocked(module.main)
    seen['seconds'] = seconds
    return finished, module.RUN_STATS, module.VERSION_TEXT


def run_package(folder, starter, seen):
    """Das Package so, wie das Startskript es startet, ohne vorher zu aktualisieren."""
    entry = starter.load(folder)

    def part(name):
        return importlib.import_module(starter.PACKAGE + '.' + name)
    part('config').CASE_SOURCE = 'saved'
    request, payload = part('app.request'), part('report.payload')
    request.load_case_config = same_request(request.load_case_config, seen)
    payload.build_cases_payload = kept_results(payload.build_cases_payload, seen)
    environment = part('runtime.environment')
    with environment.active_runtime(Path(starter.INSTALL_FOLDER), starter.PYTHON_EXECUTABLE, say):
        environment.finish_setup(say)       # eine laufende Einrichtung gehört nicht in die Laufzeit
        if starter.in_powerfactory():
            seen['worker'] = part('n1.worker').n1_worker_program() or ''
        seconds, finished = clocked(entry.main)
    seen['seconds'] = seconds
    return finished, part('state').RUN_STATS, part('version').VERSION_TEXT


def clocked(work):
    started = time.monotonic()
    result = work()
    return time.monotonic() - started, result


def measured(kind, root, starter):
    """Ein Lauf: {'kind', 'version', 'seconds', 'services', 'counts', 'cases', ...}; 'cases' ist None nach einem Abbruch."""
    seen = {}
    if kind == REFERENCE:
        finished, stats, version = run_reference(root, seen)
    else:
        folder = Path(PACKAGE_BEFORE) if kind == BEFORE else root / 'outage-assessment'
        finished, stats, version = run_package(folder, starter, seen)
    if not seen.get('config'):
        raise ComparisonError('Es gibt keine gespeicherten Planungsfälle für dieses Projekt. Im Case-Manager die Fälle '
                              'anlegen, mit Strg+S speichern und dieses Skript neu starten.')
    done = finished and seen.get('results') is not None
    run = {'kind': kind, 'version': version, 'seconds': seen['seconds'],
           'services': {name: spent[1] for name, spent in stats.services.items()}, 'counts': dict(stats.counts),
           'config': seen['config'], 'ignored_variations': seen['ignored_variations'], 'worker': seen.get('worker'),
           'cases': snapshot(seen['results']) if done else None}
    seen.clear()
    gc.collect()
    return run


# --------------------------------------------- Ergebnisse festhalten und vergleichen ---------------------------------------------

def plain(value):
    return value if value is None or isinstance(value, (bool, int, float, str)) else str(value)


def snapshot(results):
    """{Fall: Ergebnis} mit allem, was verglichen wird, ohne die Zeitreihen."""
    return {result['id']: {
        'status': plain(result.get('status')),
        'n0': {name: plain(value) for name, value in (result.get('judged') or {}).items()
               if not isinstance(value, (dict, list, tuple, set))},
        'n1': n1_snapshot(result.get('n1'))} for result in results}


def n1_snapshot(entry):
    if not entry:
        return None
    comparison = entry.get('comparison') or {}

    def shown(outcome):
        return None if not outcome else {
            'status': outcome['status'], 'n-1': plain(outcome.get('reference_value')),
            "(n-1)'": plain(outcome.get('scenario_value')), 'contingency': plain(outcome.get('contingency_name'))}
    return {'status': plain(entry.get('status')), 'reason': plain(entry.get('reason')), 'times': entry.get('times'),
            'method': plain(entry.get('method')), 'incomplete': plain(entry.get('incomplete')),
            'counts': dict(comparison.get('counts') or {}),
            'elements': {'{} [{}]'.format(key[0], key[1]): {'name': plain(found.get('name')), 'worst': shown(found.get('worst')),
                                                            'finding': shown(found.get('finding'))}
                         for key, found in (comparison.get('elements') or {}).items()}}


def same(first, second):
    if isinstance(first, float) or isinstance(second, float):
        try:
            return abs(first - second) <= TOLERANCE or first == second
        except TypeError:
            return first == second
    return first == second


def outcome_differs(first, second):
    """Ob sich zwei Befunde in Status oder Werten unterscheiden. Der Ausfall zählt nicht: Bei Gleichstand ist er beliebig."""
    if not first or not second:
        return bool(first) != bool(second)
    return any(not same(first[name], second[name]) for name in ('status', 'n-1', "(n-1)'"))


def outcome_text(outcome):
    if not outcome:
        return 'kein Befund'
    return '{} (n-1 {}, (n-1)\' {}, Ausfall {})'.format(outcome['status'], outcome['n-1'], outcome["(n-1)'"],
                                                      outcome['contingency'])


def case_differences(first, second):
    """([Unterschiede], [Unterschiede nur durch FAILED]) eines Falls zwischen zwei Läufen."""
    found, known = [], []
    if first['status'] != second['status']:
        found.append('QDS: Status {} / {}'.format(first['status'], second['status']))
    for name in sorted(first['n0'].keys() & second['n0'].keys()):
        if not same(first['n0'][name], second['n0'][name]):
            found.append('n-0, {}: {} / {}'.format(name, first['n0'][name], second['n0'][name]))
    if bool(first['n0']) != bool(second['n0']):
        found.append('n-0: nur eine Seite hat eine Bewertung')
    one, two = first['n1'], second['n1']
    if not one or not two:
        return found + (['n-1: nur eine Seite hat ein Ergebnis'] if bool(one) != bool(two) else []), known
    for name, label in (('status', 'Status'), ('times', 'Zeitpunkte'), ('method', 'Methode')):
        if one[name] != two[name]:
            found.append('n-1, {}: {} / {}'.format(label, one[name], two[name]))
    for status in sorted(one['counts'].keys() | two['counts'].keys()):
        numbers = one['counts'].get(status, 0), two['counts'].get(status, 0)
        if numbers[0] != numbers[1]:
            (known if status == 'FAILED' else found).append('n-1, Anzahl {}: {} / {}'.format(status, *numbers))
    for key in sorted(one['elements'].keys() | two['elements'].keys()):
        left, right = one['elements'].get(key), two['elements'].get(key)
        if left is None or right is None:
            found.append('n-1, {}: nur in {}'.format(key, 'der ersten' if right is None else 'der zweiten'))
            continue
        for kind in ('finding', 'worst'):
            if outcome_differs(left[kind], right[kind]):
                failed = kind == 'worst' and 'FAILED' in [(side[kind] or {}).get('status') for side in (left, right)]
                (known if failed else found).append('n-1, {} ({}): {} / {}'.format(
                    left['name'], 'Verletzung' if kind == 'finding' else 'schlechtester Status',
                    outcome_text(left[kind]), outcome_text(right[kind])))
    return found, known


def compared(first, second):
    """{'verdict', 'reasons', 'cases': {Fall: (Unterschiede, bekannte)}} zweier Läufe."""
    reasons = ['{}: der Lauf wurde nicht fertig'.format(run['kind']) for run in (first, second) if run['cases'] is None]
    if not reasons:
        if first['config'] != second['config']:
            reasons.append('die Fälle oder Einstellungen wurden zwischen den Läufen geändert')
        if first['cases'].keys() != second['cases'].keys():
            reasons.append('andere Fälle: {} / {}'.format(', '.join(first['cases']), ', '.join(second['cases'])))
        if not any((case['n1'] or {}).get('counts') for case in first['cases'].values()):
            reasons.append('kein Fall hat ein n-1-Ergebnis, es gibt nichts zu vergleichen')
    if reasons:
        return {'verdict': NOT_COMPARABLE, 'reasons': reasons, 'cases': {}}
    cases = {name: case_differences(case, second['cases'][name]) for name, case in first['cases'].items()}
    verdict = DIFFERENT if any(found for found, _known in cases.values()) else (
        KNOWN if any(known for _found, known in cases.values()) else EQUAL)
    return {'verdict': verdict, 'reasons': [], 'cases': cases}


# --------------------------------------------- Bericht ---------------------------------------------

def times_of(run):
    """(gesamt, Rechnung in PowerFactory, alles andere) in Sekunden."""
    calculation = sum(run['services'].get(name, 0.0) for name in CALCULATION)
    return run['seconds'], calculation, run['seconds'] - calculation


def by_kind(runs):
    kinds = {}
    for run in runs:
        if run['cases'] is not None:
            kinds.setdefault(run['kind'], []).append(run)
    return kinds


def table(rows):
    widths = [max(len(str(row[place])) for row in rows) for place in range(len(rows[0]))]
    return ['  ' + '  '.join(str(cell).ljust(width) if place == 0 else str(cell).rjust(width)
                             for place, (cell, width) in enumerate(zip(row, widths))).rstrip() for row in rows]


def time_lines(runs):
    kinds = by_kind(runs)
    lines = ['LAUFZEITEN in Sekunden (Mittelwert, in Klammern kürzester bis längster Lauf)', '']
    rows = [('',) + tuple(kinds)]
    for place, label in enumerate(('gesamt', 'Rechnung in PowerFactory (QDS, n-1)', 'alles andere')):
        cells = []
        for found in kinds.values():
            values = [times_of(run)[place] for run in found]
            cells.append('{:.1f} ({:.1f} bis {:.1f})'.format(statistics.mean(values), min(values), max(values)))
        rows.append((label,) + tuple(cells))
    lines += table(rows) + ['']

    def mean(kind, place):
        return statistics.mean(times_of(run)[place] for run in kinds[kind])
    for kind in (REFERENCE, BEFORE):
        if kind not in kinds or PACKAGE not in kinds:
            continue
        for place, label in ((0, 'gesamt'), (2, 'ohne die Rechnung in PowerFactory')):
            old, new = mean(kind, place), mean(PACKAGE, place)
            apart = min(times_of(run)[place] for run in kinds[kind]) > max(times_of(run)[place] for run in kinds[PACKAGE])
            behind = max(times_of(run)[place] for run in kinds[kind]) < min(times_of(run)[place] for run in kinds[PACKAGE])
            verdict = 'schneller' if apart else 'LANGSAMER' if behind else 'nicht unterscheidbar, die Läufe überschneiden sich'
            lines.append('  package gegen {}, {}: {:.1f} statt {:.1f} s ({:+.0f} %), {}'.format(
                kind, label, new, old, 100.0 * (new - old) / old if old else 0.0, verdict))
        old, new = mean(kind, 1), mean(PACKAGE, 1)
        if max(old, new) > 1.0 and abs(new - old) > 0.2 * max(old, new):
            lines.append('  ACHTUNG: Die Rechnung in PowerFactory dauerte {:.1f} und {:.1f} s, obwohl beide dasselbe rechnen. Der '
                         'Rechner war wohl unterschiedlich belastet; besser wiederholen.'.format(old, new))
    if any(len(found) < 2 for found in kinds.values()):
        lines.append('  Nur ein Durchgang: Wie stark die Zeiten von allein schwanken, ist nicht bekannt.')
    names = {name for found in kinds.values() for run in found for name, spent in run['services'].items() if spent >= 0.5}
    steps = [(name, [statistics.mean(run['services'].get(name, 0.0) for run in found) for found in kinds.values()])
             for name in names]
    steps.sort(key=lambda row: -max(row[1]))
    lines += ['', 'EINZELNE SCHRITTE ab 0,5 s (Mittelwert in Sekunden)', ''] + table(
        [('',) + tuple(kinds)] + [(name,) + tuple('{:.1f}'.format(value) for value in values) for name, values in steps])
    return lines


def comparison_lines(title, first, second):
    result = compared(first, second)
    lines = ['{}: {}'.format(title, result['verdict'])]
    lines += ['  ' + reason for reason in result['reasons']]
    for name, (found, known) in result['cases'].items():
        lines.append('  {}: {}'.format(name, '{} Unterschied(e)'.format(len(found)) if found else 'gleich') + (
            ', dazu {} nur durch FAILED'.format(len(known)) if known else ''))
        lines += ['    ' + text for text in found + known]
    if any(known for _found, known in result['cases'].values()):
        lines.append('  FAILED: bekannte Abweichung, wenn ein Ausfall endet, während ein anderer noch läuft (B1).')
    return lines


def run_lines(runs):
    lines = []
    for number, run in enumerate(runs, 1):
        lines.append('  {}. {:<8} {:>8.1f} s   {}{}'.format(number, run['kind'], run['seconds'], run['version'],
                                                           '' if run['cases'] is not None else '   NICHT FERTIG'))
        for name, case in (run['cases'] or {}).items():
            entry = case['n1']
            if entry:
                lines.append('       {}: {}'.format(name, ', '.join(
                    '{} {}'.format(status, count) for status, count in sorted(entry['counts'].items()))
                    or entry['reason'] or 'kein Ergebnis'))
                if entry['incomplete']:
                    lines.append('         unvollständig: ' + entry['incomplete'])
        if run['worker'] == '':
            lines.append('       Kein eigener Python-Prozess: Auch das Package verglich in PowerFactory (EXTERNAL_PROCESSES in config.py).')
        if run['kind'] == REFERENCE and run['ignored_variations']:
            lines.append('       ACHTUNG: Im Case-Manager sind Variationen ausgenommen; main_qt.py kennt das nicht.')
    return lines


def report_lines(runs):
    """Der ganze Bericht: Urteil zuerst, dann Zeiten, dann die Läufe."""
    kinds = {}
    for run in runs:
        kinds.setdefault(run['kind'], []).append(run)
    lines = ['VERGLEICH DER VERSIONEN, n-1-Methode {}'.format('Full AC' if METHOD == 'full' else METHOD), '', 'ERGEBNISSE', '']
    for kind in (REFERENCE, BEFORE):
        if kind in kinds and PACKAGE in kinds:
            lines += comparison_lines('{} / package'.format(kind), kinds[kind][0], kinds[PACKAGE][0]) + ['']
    for kind, found in kinds.items():
        for number, again in enumerate(found[1:], 2):
            lines += comparison_lines('{}, Durchgang 1 / {}'.format(kind, number), found[0], again) + ['']
    if by_kind(runs):
        lines += time_lines(runs) + ['']
    return lines + ['LÄUFE', ''] + run_lines(runs)


def planned():
    """Die Reihenfolge der Läufe; jeder zweite Durchgang läuft rückwärts."""
    kinds = [REFERENCE] + ([BEFORE] if PACKAGE_BEFORE else []) + [PACKAGE]
    return [kind for number in range(REPEATS) for kind in (kinds if number % 2 == 0 else reversed(kinds))]


def main():
    with one_application() as app:
        return compare(app)


def compare(app):
    say('[Vergleich] BEGINN')
    runs, folder = [], None
    try:
        script = app.GetCurrentScript()
        parent = script.GetParent() if script is not None else None
        if parent is not None and parent.GetClassName() == 'IntReport':
            raise ComparisonError('Dieses Skript liegt unter einem IntReport und würde dessen Tabellen überschreiben. Das '
                                  'ComPython direkt in den Study Case legen.')
        root = repository()
        starter = load_file('outage_assessment_package_starter', root / 'outage-assessment' / 'start_outage_assessment.py')
        order = planned()
        folder = Path.home() / 'OutageAssessment' / 'version_comparisons' / datetime.now().strftime('%y%m%d-%H%M%S')
        folder.mkdir(parents=True, exist_ok=True)
        for number, kind in enumerate(order, 1):
            say('[Vergleich] Lauf {} von {}: {}'.format(number, len(order), kind))
            runs.append(measured(kind, root, starter))
            # Nach jedem Lauf, damit ein Absturz nichts verliert.
            (folder / 'runs.json').write_text(json.dumps(runs, ensure_ascii=False, indent=1), encoding='utf-8')
            if runs[-1]['cases'] is None:
                say('[Vergleich] Lauf {} wurde nicht fertig, die übrigen entfallen. Der Grund steht darüber.'.format(number))
                break
    except ComparisonError as error:
        say('[Vergleich] FEHLER: {}'.format(error))
    except Exception:
        say('[Vergleich] FEHLER:\n' + traceback.format_exc())
    if runs:
        lines = report_lines(runs)
        (folder / 'report.txt').write_text('\n'.join(lines) + '\n', encoding='utf-8')
        say('\n'.join(['[Vergleich] ERGEBNIS', ''] + lines))
        say('[Vergleich] Bericht: {}'.format(folder / 'report.txt'))
    say('[Vergleich] ENDE')
    return runs


if __name__ == '__main__':
    main()
