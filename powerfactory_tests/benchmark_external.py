"""Benchmark: wie viel Zeit spart die Auswertung in einem eigenen Python-Prozess?

Gemessen wird der Code des Tools mit erfundenen Daten, ohne Projekt und ohne Änderung am Modell:

1. n-1: Vergleich (n-1)' gegen n-1 und Statistik, 24 Stunden bis ein ganzes Jahr
2. HTML-Bericht aus 10 000 bis 300 000 Befunden

Jede Größe wird zweimal gerechnet: einmal in diesem Python und einmal im eigenen Prozess, so wie das Tool es tut.
Bei n-1 zählt für den eigenen Prozess auch die Übergabe der Daten hin und zurück. Beide Ergebnisse werden verglichen.

In PowerFactory: diese Datei als Skriptdatei eines ComPython eintragen (nicht den Text einfügen) und ausführen. Sie
darf an jeder Stelle liegen; ohne Code daneben nimmt sie den, den das Startskript heruntergeladen hat. „Im Prozess“
ist dann das Python von PowerFactory; das Fenster reagiert während der Messung nicht. Wie lange höchstens, begrenzt
INSIDE_LIMIT_S: größere Stufen werden hochgerechnet (mit * markiert).

Außerhalb:   python benchmark_external.py [--hours 24 168 8760] [--contingencies 40] [--elements 100]
Das zeigt, wie die Zeiten mit der Datenmenge wachsen und was die Übergabe kostet, nicht den Gewinn gegenüber
PowerFactory.

Die Tabelle steht am Ende im Ausgabefenster und unter ~/OutageAssessment/benchmark.
"""

import argparse
import gc
import json
import math
import os
import pickle
import shutil
import subprocess
import sys
import tempfile
import time
from datetime import datetime

# Der Ordner, in dem der Ordner outage_assessment liegt; leer: outage-assessment neben dem Ordner dieser Datei.
PACKAGE_FOLDER = r''
INSTALLED = r'C:\LocalData\Outage-Assessments\source'

HOURS = (24, 168, 730, 8760)        # Stunden je Stufe; 8760 = ein Jahr
CONTINGENCIES = 30
ELEMENTS = 60                       # überwachte Betriebsmittel; Werte je Stunde = CONTINGENCIES x ELEMENTS
HTML_ROWS = (10_000, 100_000, 300_000)
INSIDE_LIMIT_S = 600                # eine Stufe, die im Prozess länger dauern würde, wird nur hochgerechnet
EPOCH = 1767225600.0                # 01.01.2026 00:00 UTC
BYTES_PER_CELL = 450                # Speicher je Wert: beide Seiten und die Kopie im zweiten Prozess (grob)

NAME = 'benchmark_external'
CHILD = ('import json, sys\n'
         'sys.path[:0] = [sys.argv[1], sys.argv[2]]\n'
         'sys.dont_write_bytecode = True\n'
         'import benchmark_external\n'
         'getattr(benchmark_external, sys.argv[3])(*json.loads(sys.argv[4]))\n')

APP = None
LOG_PATH = None


def script_folder():
    path = globals().get('__file__')
    return os.path.dirname(os.path.abspath(path)) if path else os.path.join(INSTALLED, 'powerfactory_tests')


def package_folder():
    """PACKAGE_FOLDER, else the code of this checkout, else what the start script has downloaded."""
    beside = os.path.join(os.path.dirname(script_folder()), 'outage-assessment')
    return PACKAGE_FOLDER or (beside if os.path.isdir(beside) else os.path.join(INSTALLED, 'outage-assessment'))


def repository():
    return os.path.dirname(package_folder())


def emit(message):
    if LOG_PATH:
        with open(LOG_PATH, 'a', encoding='utf-8') as stream:
            stream.write(message + '\n')
    if APP is not None:
        APP.PrintPlain(message)
    else:
        print(message, flush=True)


# ---------------------------------------------------------------- erfundene Daten (laufen im eigenen Prozess)
def synthetic_job(hours, contingencies, elements):
    """Wie aus PowerFactory gelesen: je Stunde eine Zelle pro Ausfall und Betriebsmittel, None innerhalb der
    Aufzeichnungsgrenze. Jeder Ausfall belastet drei feste Betriebsmittel im Tagesgang."""
    lines = ['\\Benchmark\\Netz\\Leitung {:04d}.ElmLne'.format(number) for number in range(elements)]
    outages = ['\\Benchmark\\Ausfaelle\\Ausfall {:04d}.ComOutage'.format(number) for number in range(contingencies)]
    weak = {outage: {lines[(number * 7 + step * 13) % elements]: 66.0 + (number * 11 + step * 5) % 34
                     for step in range(3)} for number, outage in enumerate(outages)}
    elements_of = {outage: {lines[number % elements]} for number, outage in enumerate(outages)}
    off = set(lines[:3])
    gone = {outage for outage, members in elements_of.items() if members & off}
    times = [EPOCH + hour * 3600.0 for hour in range(hours)]

    def side(shift, resting):
        found = {'times': {}, 'present': {}, 'absent': {}, 'elements': {key: key.split('\\')[-1] for key in lines},
                 'categories': {key: 'line' for key in lines}, 'grids': {key: 'Netz' for key in lines},
                 'contingencies': {key: key.split('\\')[-1] for key in outages}, 'nominal_kv': {},
                 'recording_limits': {'loading': (80.0, 80.0), 'voltage': None}}
        for hour, moment in enumerate(times):
            day = 14.0 * math.sin(2.0 * math.pi * hour / 24.0) + 6.0 * math.sin(2.0 * math.pi * hour / 8760.0)
            values = {}
            for outage in outages:
                if outage in resting:
                    continue
                loaded = weak[outage]
                for key in lines:
                    base = loaded.get(key)
                    value = None
                    if base is not None and base + day + shift > 80.0:
                        value = base + day + shift
                    values[(outage, key, 'loading')] = value
            found['times'][moment] = values
            found['present'][moment] = set(outages) - resting
            found['absent'][moment] = set()
        return found

    return {'reference': side(0.0, set()), 'scenario': side(6.0, gone), 'run_id': 'BENCHMARK', 'case_id': 'C1',
            'requested': times, 'screened': False, 'targets': None, 'switched_off': off, 'elements_of': elements_of,
            'contingencies': {key: key.split('\\')[-1] for key in outages},
            'gone': {'reference': {}, 'scenario': {moment: set(gone) for moment in times}}}


def prepare_job(path, hours, contingencies, elements):
    gc.disable()
    with open(path, 'wb') as stream:
        pickle.dump(synthetic_job(hours, contingencies, elements), stream, protocol=pickle.HIGHEST_PROTOCOL)


def prepare_tables(path, count):
    """Die Berichtstabellen des Beispiels (ui/build_html_example.py), mit den Befunden auf `count` vervielfacht."""
    sys.path.insert(0, os.path.join(repository(), 'ui'))
    import build_html_example as example
    tables, extras = example.example()
    name = 'ScriptedContingencyEvents'
    base = tables[name]
    rows = []
    for number in range(count):
        row = dict(base[number % len(base)])
        copy = number // len(base)
        if copy:
            for field in ('contingency_name', 'element_name', 'element_path'):
                if row.get(field):
                    row[field] = '{} #{}'.format(row[field], copy)
        rows.append(row)
    tables[name] = rows
    with open(path, 'w', encoding='utf-8') as stream:
        json.dump(dict(extras, tables={table: example.launch._json_rows(found) for table, found in tables.items()}),
                  stream, ensure_ascii=False, default=str)


# ---------------------------------------------------------------- Messung
def child(program, function, *arguments):
    done = subprocess.run([program, '-I', '-c', CHILD, script_folder(), package_folder(), function,
                           json.dumps(arguments)], capture_output=True,
                          creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
    if done.returncode:
        raise RuntimeError(done.stderr.decode(errors='replace').strip()[-800:])


def clocked(function, *arguments):
    began = time.perf_counter()
    found = function(*arguments)
    return found, time.perf_counter() - began


class Inside:
    """Die Messung im eigenen Python, solange sie in INSIDE_LIMIT_S passt; danach linear hochgerechnet."""

    def __init__(self, limit):
        self.limit, self.rate = limit, None

    def measure(self, size, function, *arguments):
        """(Ergebnis oder None, Sekunden, hochgerechnet)"""
        if self.rate is not None and self.rate * size > self.limit:
            return None, self.rate * size, True
        found, seconds = clocked(function, *arguments)
        self.rate = seconds / size
        return found, seconds, False


def line(size, data, inside, estimated, own, same):
    return '{:>16} {:>9} {:>13} {:>11} {:>9} {:>11}  {}'.format(
        size, '{:.0f} MB'.format(data / 1e6), '{:.1f} s{}'.format(inside, '*' if estimated else ''),
        '{:.1f} s'.format(own), '{:.1f} x'.format(inside / own), '{:.1f} s'.format(inside - own),
        {True: 'Ergebnis gleich', False: 'ERGEBNIS VERSCHIEDEN', None: ''}[same])


def measure_n1(options, program, folder, label):
    from outage_assessment.n1 import worker
    from outage_assessment.qds.run_size import available_memory_bytes
    emit('')
    emit('n-1: {} Ausfälle x {} Betriebsmittel je Stunde, n-1 und (n-1)\''.format(options.contingencies,
                                                                             options.elements))
    emit('{:>16} {:>9} {:>13} {:>11} {:>9} {:>11}'.format('Stunden', 'Daten', label, 'eig. Proz.', 'Faktor',
                                                      'gespart'))
    inside = Inside(options.limit)
    path = os.path.join(folder, 'job.pickle')
    for hours in options.hours:
        cells = hours * options.contingencies * options.elements
        free = available_memory_bytes()
        if free is None and hasattr(os, 'sysconf'):     # macOS does not tell what is free: all of it
            free = os.sysconf('SC_PHYS_PAGES') * os.sysconf('SC_PAGE_SIZE')
        if free is not None and cells * BYTES_PER_CELL > 0.7 * free:
            emit('{:>16}  ausgelassen: etwa {:.0f} GB nötig, {:.0f} GB frei'.format(
                hours, cells * BYTES_PER_CELL / 1e9, free / 1e9))
            continue
        child(program, 'prepare_job', path, hours, options.contingencies, options.elements)
        # pickle only reads the file the line above wrote into this run's own new temporary folder
        collecting = gc.isenabled()
        gc.disable()
        try:
            with open(path, 'rb') as stream:
                job = pickle.load(stream)
        finally:
            if collecting:
                gc.enable()
        os.remove(path)
        notes = []

        def in_own_process():
            calculation = worker.N1Calculation(job, notes.append)
            return calculation.result()[0], calculation.size

        (there, size), own = clocked(in_own_process)
        if notes:
            raise RuntimeError(notes[0])
        here, seconds, estimated = inside.measure(cells, worker.n1_calculations, job)
        same = None if here is None else here[0] == there
        emit(line(hours, size, seconds, estimated, own, same))
        job = there = here = None


def measure_html(options, program, folder, label):
    from outage_assessment.html_report import make_report
    emit('')
    emit('HTML-Bericht')
    emit('{:>16} {:>9} {:>13} {:>11} {:>9} {:>11}'.format('Befunde', 'Daten', label, 'eig. Proz.', 'Faktor',
                                                      'gespart'))
    inside = Inside(options.limit)
    source = os.path.join(folder, 'tables.json')
    for count in options.rows:
        child(program, 'prepare_tables', source, count)
        size = os.path.getsize(source)
        for_child = os.path.join(folder, 'tables_child.json')
        shutil.copyfile(source, for_child)      # the program deletes its source
        there, here = os.path.join(folder, 'own.html'), os.path.join(folder, 'here.html')
        done, own = clocked(subprocess.run, [program, '-I', '-B', '-X', 'utf8', make_report.__file__, for_child, there,
                                             os.path.join(folder, 'report_env'), '--inside'])
        if done.returncode:
            raise RuntimeError('make_report.py ended with {}'.format(done.returncode))
        _none, seconds, estimated = inside.measure(count, make_report.write_report, source, here)
        same = None
        if not estimated:
            with open(there, 'rb') as first, open(here, 'rb') as second:
                same = first.read() == second.read()
        emit(line(count, size, seconds, estimated, own, same))


def options_from(arguments):
    parser = argparse.ArgumentParser(description='Zeit der Auswertung: im Prozess gegen eigenen Prozess')
    parser.add_argument('--hours', type=int, nargs='*', default=list(HOURS))
    parser.add_argument('--contingencies', type=int, default=CONTINGENCIES)
    parser.add_argument('--elements', type=int, default=ELEMENTS)
    parser.add_argument('--rows', type=int, nargs='*', default=list(HTML_ROWS))
    parser.add_argument('--limit', type=float, default=INSIDE_LIMIT_S)
    return parser.parse_args(arguments)


def main():
    global APP, LOG_PATH
    folder = package_folder()
    if not os.path.isdir(os.path.join(folder, 'outage_assessment')):
        raise SystemExit('outage_assessment liegt nicht in {}; PACKAGE_FOLDER in dieser Datei eintragen.'.format(folder))
    # PowerFactory keeps modules between two runs: measure the code that lies in the folder now.
    for name in [name for name in sys.modules if name.split('.')[0] == 'outage_assessment']:
        del sys.modules[name]
    sys.path.insert(0, folder)
    from outage_assessment.n1 import worker
    from outage_assessment.runtime.environment import in_powerfactory
    from outage_assessment.version import VERSION_TEXT

    inside_powerfactory = in_powerfactory()
    if inside_powerfactory:
        import powerfactory
        APP = powerfactory.GetApplication()
    options = options_from([] if inside_powerfactory else sys.argv[1:])
    program = worker.n1_worker_program()
    if program is None:     # outside PowerFactory the tool calculates itself; the benchmark still hands over
        program = sys.executable
        worker.n1_worker_program = lambda: sys.executable

    target = os.path.join(os.path.expanduser('~'), 'OutageAssessment', 'benchmark')
    os.makedirs(target, exist_ok=True)
    LOG_PATH = os.path.join(target, 'benchmark_{}.txt'.format(datetime.now().strftime('%Y%m%d_%H%M%S')))
    emit('BENCHMARK Auswertung, Version {}, Python {}, {} Prozessoren{}'.format(
        VERSION_TEXT, sys.version.split()[0], os.cpu_count(), ', in PowerFactory' if inside_powerfactory else ''))
    label = 'PowerFactory' if inside_powerfactory else 'selber Proz.'
    temporary = tempfile.mkdtemp(prefix='oa_benchmark_')
    try:
        if options.hours:
            measure_n1(options, program, temporary, label)
        if options.rows:
            measure_html(options, program, temporary, label)
    finally:
        shutil.rmtree(temporary, ignore_errors=True)
    emit('')
    emit('* hochgerechnet aus der letzten gemessenen Stufe. Protokoll: {}'.format(LOG_PATH))


if __name__ != NAME:        # imported under its own name it only lends its data to a second process
    main()
