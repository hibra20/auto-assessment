"""Benchmark: wie viel Zeit spart ein eigener Python-Prozess gegenüber dem Python in PowerFactory?

Eigenständiges Skript: eine Datei, nur die Standardbibliothek, kein Tool, kein Projekt, keine Änderung am Modell.
Die Arbeit ist der Auswertung nachgebildet, mit erfundenen Daten:

1. n-1: je Stunde, Ausfall und Betriebsmittel den Wert mit Freischaltung gegen den ohne einordnen und je
   Betriebsmittel Maximum, Stunden über der Grenze und längste Dauer sammeln; 24 Stunden bis ein Jahr
2. HTML-Bericht: aus 10 000 bis 300 000 Befunden sortieren, zählen und eine HTML-Datei schreiben

Jede Größe wird zweimal gerechnet: in diesem Python und in einem eigenen python.exe. Bei n-1 zählt für den eigenen
Prozess die Übergabe der Daten hin und zurück mit. Beide Ergebnisse werden verglichen.

In PowerFactory: diese Datei als Skriptdatei eines ComPython eintragen (nicht den Text einfügen) und ausführen. Das
Fenster reagiert während der Messung nicht. INSIDE_LIMIT_S begrenzt die Wartezeit: eine Stufe, die in PowerFactory
länger dauern würde, wird hochgerechnet (mit * markiert).

Außerhalb:   python benchmark_external.py
Das zeigt, wie die Zeiten mit der Datenmenge wachsen und was die Übergabe kostet, nicht den Gewinn gegenüber
PowerFactory.

Die Tabelle steht im Ausgabefenster und unter ~/OutageAssessment/benchmark.
"""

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

# Nur nötig, wenn PowerFactory __file__ nicht setzt: der volle Pfad dieser Datei.
SCRIPT = r''

HOURS = (24, 168, 730, 8760)        # Stunden je Stufe; 8760 = ein Jahr
CONTINGENCIES = 30                  # Werte je Stunde und Seite = CONTINGENCIES x ELEMENTS; an das Netz anpassen
ELEMENTS = 60
FINDINGS = (10_000, 100_000, 300_000)
INSIDE_LIMIT_S = 600

LIMIT = 100.0                       # % Auslastung
RECORDED = 80.0                     # darunter steht kein Wert, wie bei einer Ausfallanalyse
TOLERANCE = 0.2
BYTES_PER_CELL = 450                # Speicher je Wert: beide Seiten und die Kopie im zweiten Prozess (grob)
PAGE_ROWS = 2000                    # Zeilen je Fall in der HTML-Datei

APP = None
LOG_PATH = None


# ---------------------------------------------------------------- die nachgebildete Auswertung
def classify(old, new):
    over_before = old is not None and old > LIMIT
    over_after = new is not None and new > LIMIT
    if over_after and not over_before:
        return 'NEW'
    if over_after:
        return 'WORSENED' if new > old + TOLERANCE else 'PRE_EXISTING'
    return 'RESOLVED' if over_before else 'WITHIN'


def collect(table, name, value, hour):
    """[Maximum, Stunden über der Grenze, längste Dauer, letzte Stunde darüber, laufende Dauer] je Name."""
    entry = table.get(name)
    if entry is None:
        entry = table[name] = [value, 0, 0, None, 0]
    elif value > entry[0]:
        entry[0] = value
    if value > LIMIT and entry[3] != hour:
        entry[4] = entry[4] + 1 if entry[3] == hour - 1 else 1
        entry[1] += 1
        entry[2] = max(entry[2], entry[4])
        entry[3] = hour


def level_statistics(side):
    """Eine Seite für sich: je Betriebsmittel und je Ausfall."""
    elements, outages = {}, {}
    for hour in sorted(side):
        values = {key: value for key, value in side[hour].items() if value is not None}
        for (outage, element), value in values.items():
            collect(elements, element, value, hour)
            collect(outages, outage, value, hour)
    return elements, outages


def compare(data):
    """(ohne, mit Freischaltung) je {Stunde: {(Ausfall, Betriebsmittel): Wert oder None}} -> die Statistik beider
    Seiten und des Vergleichs. Sortiert wird, damit beide Wege in derselben Reihenfolge rechnen."""
    reference, scenario = data
    counts, pairs, hours = {}, {}, {}
    for hour in sorted(reference):
        before, after = reference[hour], scenario[hour]
        present = {outage for outage, _element in after}
        for key in sorted(set(before) | set(after)):
            outage, element = key
            if outage not in present:
                status = 'NOT_APPLICABLE'
            else:
                new = after.get(key)
                status = classify(before.get(key), new)
                if new is not None:
                    collect(pairs, key, new, hour)
            counts[status] = counts.get(status, 0) + 1
            if status == 'NEW' or status == 'WORSENED':
                hours.setdefault(hour, []).append((element, outage, status))
    return counts, pairs, hours, level_statistics(reference), level_statistics(scenario)


def write_html(source, target):
    """Die Befunde lesen, je Fall sortieren und kürzen, zählen und als eine HTML-Datei schreiben."""
    with open(source, encoding='utf-8') as stream:
        rows = json.load(stream)
    cases, elements = {}, {}
    for row in rows:
        cases.setdefault(row['case'], []).append(row)
        key = row['element']
        entry = elements.setdefault(key, [0, 0.0])
        entry[0] += 1
        entry[1] = max(entry[1], row['peak'])
    shown = {case: sorted(found, key=lambda row: (row['status'] != 'NEW', -row['peak'], row['time']))[:PAGE_ROWS]
             for case, found in cases.items()}
    ranking = sorted(elements.items(), key=lambda item: (-item[1][0], item[0]))[:20]
    data = json.dumps({'rows': shown, 'ranking': ranking, 'all': rows}, ensure_ascii=False, separators=(',', ':'))
    with open(target, 'w', encoding='utf-8') as stream:
        stream.write('<!doctype html><meta charset="utf-8"><title>Benchmark</title><script>const DATA=')
        stream.write(data.replace('<', '\\u003c'))
        stream.write('</script>')


# ---------------------------------------------------------------- erfundene Daten (im eigenen Prozess erzeugt)
def synthetic(hours, contingencies, elements):
    """Jeder Ausfall belastet drei feste Betriebsmittel im Tagesgang; die Freischaltung hebt die Auslastung."""
    lines = ['Leitung {:04d}'.format(number) for number in range(elements)]
    outages = ['Ausfall {:04d}'.format(number) for number in range(contingencies)]
    weak = [{lines[(number * 7 + step * 13) % elements]: 66.0 + (number * 11 + step * 5) % 34 for step in range(3)}
            for number in range(contingencies)]
    sides = []
    for shift, switched_off in ((0.0, ()), (6.0, outages[:3])):
        side = {}
        for hour in range(hours):
            day = 14.0 * math.sin(2.0 * math.pi * hour / 24.0) + 6.0 * math.sin(2.0 * math.pi * hour / 8760.0)
            values = {}
            for outage, loaded in zip(outages, weak):
                if outage in switched_off:
                    continue
                for key in lines:
                    base = loaded.get(key)
                    value = None if base is None or base + day + shift <= RECORDED else base + day + shift
                    values[(outage, key)] = value
            side[hour] = values
        sides.append(side)
    return tuple(sides)


def findings(count):
    return [{'case': 'Fall {}'.format(number % 5 + 1), 'time': '2027-{:02d}-{:02d} {:02d}:00'.format(
                 number // 700 % 12 + 1, number // 24 % 28 + 1, number % 24),
             'contingency': 'Ausfall {:04d}'.format(number % 97), 'element': 'Leitung {:04d}'.format(number % 613),
             'status': ('NEW', 'WORSENED', 'PRE_EXISTING')[number % 3], 'peak': 100.0 + number % 351 / 10.0,
             'limit': '100 %', 'path': 'Netz\\Umspannwerk {:03d}\\Leitung {:04d}'.format(number % 211, number % 613)}
            for number in range(count)]


# ---------------------------------------------------------------- der eigene Prozess
def child_prepare_n1(path, hours, contingencies, elements):
    gc.disable()
    with open(path, 'wb') as stream:
        pickle.dump(synthetic(int(hours), int(contingencies), int(elements)), stream, pickle.HIGHEST_PROTOCOL)


def child_prepare_html(path, count):
    with open(path, 'w', encoding='utf-8') as stream:
        json.dump(findings(int(count)), stream, ensure_ascii=False)


def child_compare():
    # stdin comes from the process that started this one, nowhere else
    result = compare(pickle.load(sys.stdin.buffer))
    pickle.dump(result, sys.stdout.buffer, pickle.HIGHEST_PROTOCOL)


CHILDREN = {'--prepare-n1': child_prepare_n1, '--prepare-html': child_prepare_html, '--compare': child_compare,
            '--html': write_html}


# ---------------------------------------------------------------- Messung
def emit(message):
    if LOG_PATH:
        with open(LOG_PATH, 'a', encoding='utf-8') as stream:
            stream.write(message + '\n')
    if APP is not None:
        APP.PrintPlain(message)
    else:
        print(message, flush=True)


def own_process(program, script, arguments, data=None):
    done = subprocess.run([program, '-I', '-B', script, *[str(item) for item in arguments]], input=data,
                          capture_output=True, creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
    if done.returncode:
        raise RuntimeError(done.stderr.decode(errors='replace').strip()[-800:])
    return done.stdout


def free_memory():
    """Freier Speicher in Byte; unter macOS der gesamte; None, wenn unbekannt."""
    try:
        if os.name == 'nt':
            import ctypes

            class Status(ctypes.Structure):
                _fields_ = [('length', ctypes.c_ulong), ('load', ctypes.c_ulong)] + [
                    (name, ctypes.c_ulonglong) for name in ('total', 'free', 'page', 'page_free', 'virtual',
                                                            'virtual_free', 'extended')]
            status = Status()
            status.length = ctypes.sizeof(Status)
            return status.free if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status)) else None
        return os.sysconf('SC_PHYS_PAGES') * os.sysconf('SC_PAGE_SIZE')
    except (AttributeError, ValueError, OSError):
        return None


def clocked(function, *arguments):
    began = time.perf_counter()
    found = function(*arguments)
    return found, time.perf_counter() - began


class Inside:
    """Die Messung in diesem Python, solange sie in INSIDE_LIMIT_S passt; danach linear hochgerechnet."""

    def __init__(self):
        self.rate = None

    def measure(self, size, function, *arguments):
        """(Ergebnis oder None, Sekunden, hochgerechnet)"""
        if self.rate is not None and self.rate * size > INSIDE_LIMIT_S:
            return None, self.rate * size, True
        found, seconds = clocked(function, *arguments)
        self.rate = seconds / size
        return found, seconds, False


def header(title, first, label):
    emit('')
    emit(title)
    emit('{:>10} {:>9} {:>13} {:>11} {:>9} {:>11}'.format(first, 'Daten', label, 'eig. Proz.', 'Faktor', 'gespart'))


def line(size, data, inside, estimated, own, same):
    emit('{:>10} {:>9} {:>13} {:>11} {:>9} {:>11}  {}'.format(
        size, '{:.0f} MB'.format(data / 1e6), '{:.1f} s{}'.format(inside, '*' if estimated else ''),
        '{:.1f} s'.format(own), '{:.1f} x'.format(inside / own), '{:.1f} s'.format(inside - own),
        {True: 'Ergebnis gleich', False: 'ERGEBNIS VERSCHIEDEN', None: ''}[same]))


def measure_n1(program, script, folder, label):
    header('n-1: {} Ausfälle x {} Betriebsmittel je Stunde, ohne und mit Freischaltung'.format(CONTINGENCIES, ELEMENTS),
           'Stunden', label)
    inside, path = Inside(), os.path.join(folder, 'n1.pickle')
    for hours in HOURS:
        needed, free = hours * CONTINGENCIES * ELEMENTS * BYTES_PER_CELL, free_memory()
        if free is not None and needed > 0.7 * free:
            emit('{:>10}  ausgelassen: etwa {:.0f} GB nötig, {:.0f} GB frei'.format(hours, needed / 1e9, free / 1e9))
            continue
        own_process(program, script, ['--prepare-n1', path, hours, CONTINGENCIES, ELEMENTS])
        collecting = gc.isenabled()
        gc.disable()        # loading only; the data come from the line above, in this run's own temporary folder
        try:
            with open(path, 'rb') as stream:
                data = pickle.load(stream)
        finally:
            if collecting:
                gc.enable()
        os.remove(path)
        sizes = []

        def outside():
            packed = pickle.dumps(data, pickle.HIGHEST_PROTOCOL)
            sizes.append(len(packed))
            return pickle.loads(own_process(program, script, ['--compare'], packed))

        there, own = clocked(outside)
        here, seconds, estimated = inside.measure(hours, compare, data)
        line(hours, sizes[0], seconds, estimated, own, None if estimated else here == there)
        data = here = there = None


def measure_html(program, script, folder, label):
    header('HTML-Bericht', 'Befunde', label)
    inside, source = Inside(), os.path.join(folder, 'findings.json')
    there, here = os.path.join(folder, 'own.html'), os.path.join(folder, 'here.html')
    for count in FINDINGS:
        own_process(program, script, ['--prepare-html', source, count])
        _done, own = clocked(own_process, program, script, ['--html', source, there])
        _none, seconds, estimated = inside.measure(count, write_html, source, here)
        same = None
        if not estimated:
            with open(there, 'rb') as first, open(here, 'rb') as second:
                same = first.read() == second.read()
        line(count, os.path.getsize(source), seconds, estimated, own, same)


def run():
    global APP, LOG_PATH
    in_powerfactory = os.path.basename(sys.executable or '').lower().startswith('powerfactory')
    if in_powerfactory:
        import powerfactory
        APP = powerfactory.GetApplication()
    script = SCRIPT or globals().get('__file__')
    if not script or not os.path.isfile(script):
        emit('Der Pfad dieser Datei ist unbekannt: oben bei SCRIPT eintragen.')
        return
    script = os.path.abspath(script)
    program = os.path.join(sys.base_prefix, 'python.exe') if in_powerfactory else sys.executable

    target = os.path.join(os.path.expanduser('~'), 'OutageAssessment', 'benchmark')
    os.makedirs(target, exist_ok=True)
    LOG_PATH = os.path.join(target, 'benchmark_{}.txt'.format(datetime.now().strftime('%Y%m%d_%H%M%S')))
    emit('BENCHMARK eigener Prozess, Python {}, {} Prozessoren{}'.format(
        sys.version.split()[0], os.cpu_count(), ', in PowerFactory' if in_powerfactory else ''))
    label = 'PowerFactory' if in_powerfactory else 'selber Proz.'
    folder = tempfile.mkdtemp(prefix='oa_benchmark_')
    try:
        measure_n1(program, script, folder, label)
        measure_html(program, script, folder, label)
    finally:
        shutil.rmtree(folder, ignore_errors=True)
    emit('')
    emit('* hochgerechnet aus der letzten gemessenen Stufe. Protokoll: {}'.format(LOG_PATH))


ARGUMENTS = getattr(sys, 'argv', [])[1:]     # PowerFactory's Python may have none
if ARGUMENTS and ARGUMENTS[0] in CHILDREN:
    CHILDREN[ARGUMENTS[0]](*ARGUMENTS[1:])
else:
    run()
