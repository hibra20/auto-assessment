"""Benchmark: wie viel Zeit spart ein eigener Python-Prozess gegenüber dem Python in PowerFactory?

Eigenständiges ComPython mit echten Ergebnissen aus dem aktiven Berechnungsfall. Gerechnet wird nichts neu: erst die
Ausfallanalyse oder die quasi-dynamische Simulation ausführen (auch über ein Jahr) oder das Tool laufen lassen.
Gelesen werden die Auslastungen der Leitungen und Transformatoren aus

1. den aufbewahrten n-1-Ergebnissen (OA_..._N1 ohne und OA_..._N1P mit Freischaltung)
2. den QDS-Zeitreihen (OA_..._REF als Vergleich zu OA_..._<Fall>)

Gibt es zu einem Ergebnis keinen Partner, wird es mit sich selbst verglichen. Andere Ergebnisse lassen sich unten
bei N1_PAIR und QDS_PAIR nennen; die gefundenen stehen mit ihrer Größe im Ausgabefenster.

Die gelesenen Werte werden in Stufen zweimal ausgewertet (neue, verschlechterte und bestehende Überlasten, Maximum,
Stunden und Dauer): im Python von PowerFactory und in einem eigenen python.exe, mit der Übergabe hin und zurück. Aus
den gefundenen Überlasten wird außerdem einmal auf beiden Wegen eine HTML-Datei geschrieben. Die Ergebnisse beider
Wege werden verglichen. Das Lesen bleibt in jedem Fall in PowerFactory und wird getrennt gemessen.

Am Projekt ändert sich nichts außer einem IntVec im Berechnungsfall, mit dem ganze Spalten gelesen werden; er wird
am Ende gelöscht. Diese Datei als Skriptdatei eines ComPython eintragen (nicht den Text einfügen). Das Fenster
reagiert während der Messung nicht. INSIDE_LIMIT_S begrenzt die Wartezeit: eine Stufe, die in PowerFactory länger
dauern würde, wird hochgerechnet (mit * markiert).

Jeder Schritt wird angekündigt; dauert er länger, steht alle PROGRESS_SECONDS da, wie weit er ist. Am Ende jedes
Teils folgt die Tabelle. Alles steht im Ausgabefenster und unter ~/OutageAssessment/benchmark.
"""

import gc
import json
import os
import pickle
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from datetime import datetime

# Nur nötig, wenn PowerFactory __file__ nicht setzt: der volle Pfad dieser Datei.
SCRIPT = r''

N1_PAIR = ('', '')                  # Namen (ohne, mit Freischaltung); leer: das größte Ergebnis
QDS_PAIR = ('', '')                 # Namen (Vergleich, Fall); leer: das größte Ergebnis
STAGES = (24, 168, 730, 2190)       # Zeitschritte je Stufe; die letzte Stufe sind immer alle gelesenen
INSIDE_LIMIT_S = 600
MAX_FINDINGS = 300_000              # Zeilen der HTML-Datei
PROGRESS_SECONDS = 5.0              # so oft meldet sich ein langer Schritt

LIMIT = 100.0                       # % Auslastung
TOLERANCE = 0.2
BYTES_PER_CELL = 450                # Speicher je Wert: beide Seiten und die Kopie im zweiten Prozess (grob)
PAGE_ROWS = 2000                    # Zeilen je Fall in der HTML-Datei
LOADING = ('c:loading', 'm:loading')
BRANCHES = ('ElmLne', 'ElmTr2', 'ElmTr3')
BUFFER_NAME = 'OA_benchmark_buffer'

APP = None
LOG_PATH = None


# ---------------------------------------------------------------- Lesen aus PowerFactory
def usable(value):
    """Eine Auslastung; None für alles, was kein Wert ist (nicht aufgezeichnet, 1e35, keine Zahl)."""
    return value if isinstance(value, float) and 0.0 < value < 1e30 else None


def cell(returned):
    return usable(returned[1]) if returned[0] == 0 else None


def loading_columns(result):
    """{voller Pfad der Leitung oder des Trafos: Spalte mit der Auslastung}"""
    found = {}
    for column in range(result.GetNumberOfColumns()):
        variable = result.GetVariable(column)
        element = result.GetObject(column) if variable in LOADING else None
        if element is None or element.GetClassName() not in BRANCHES:
            continue
        path = element.GetFullName()
        if variable == LOADING[0] or path not in found:
            found[path] = column
    return found


def column_values(result, column, rows, vector):
    """Eine ganze Spalte mit einem Aufruf, ohne IntVec oder bei einem Fehler Zelle für Zelle."""
    if vector is not None and result.GetColumnValues(vector, column) == 0:
        found = vector.V
        if len(found) == rows:
            return [usable(value) for value in found]
    return [cell(result.GetValue(row, column)) for row in range(rows)]


def read_series(result, vector, limit, progress=None, what=''):
    """QDS-Ergebnis -> {Zeitschritt: {('n-0', Betriebsmittel): Wert oder None}} der ersten `limit` Schritte."""
    result.Load()
    try:
        rows = result.GetNumberOfRows()
        steps = [{} for _ in range(min(rows, limit))]
        columns = loading_columns(result)
        for number, (path, column) in enumerate(columns.items(), 1):
            for step, value in zip(steps, column_values(result, column, rows, vector)):
                step[('n-0', path)] = value
            if progress:
                progress(what + ', Spalten', number, len(columns))
    finally:
        result.Release()
    return dict(enumerate(steps))


def read_sweep(parts, vector, limit, progress=None, what=''):
    """n-1-Ergebnis -> {Zeitpunkt: {(Ausfall, Betriebsmittel): Wert oder None}} der ersten `limit` Zeitpunkte."""
    found, total = {}, len(parts[:limit])
    for number, part in enumerate(parts[:limit], 1):
        part.Load()
        try:
            rows = part.GetNumberOfRows()
            outages = {}                # Ausfall -> Zeile; die Zeile ohne Ausfall und Wiederholungen fallen weg
            for row in range(rows):
                returned = part.GetObjectValue(row)
                if returned[0] == 0 and returned[1] is not None:
                    outages.setdefault(returned[1].GetFullName(), row)
            values = {}
            for path, column in loading_columns(part).items():
                entries = column_values(part, column, rows, vector)
                for outage, row in outages.items():
                    values[(outage, path)] = entries[row]
            found[part.cnttime] = values
        finally:
            part.Release()
        if progress:
            progress(what + ', Zeitpunkte', number, total)
    return found


def find_results(study_case, progress=None):
    """({Name: (n-1-Ergebnis, Teilergebnisse)}, {Name: (QDS-Ergebnis, Zeitschritte, Spalten)})"""
    sweeps, series, inner = {}, {}, set()
    objects = study_case.GetContents('*.ElmRes', 1)
    for number, result in enumerate(objects, 1):
        if progress:
            progress('Ergebnisobjekte durchsuchen', number, len(objects))
        parts = [part for part in result.GetContents('*.ElmRes') if getattr(part, 'cnttime', None) is not None]
        if parts:
            sweeps[result.loc_name] = result, sorted(parts, key=lambda part: part.cnttime)
            inner.update(part.GetFullName() for part in parts)
    for number, result in enumerate(objects, 1):
        if progress:
            progress('Ergebnisobjekte öffnen', number, len(objects))
        if result.loc_name in sweeps or result.GetFullName() in inner:
            continue
        result.Load()
        try:
            rows = result.GetNumberOfRows()
            columns = len(loading_columns(result)) if rows > 1 else 0
        finally:
            result.Release()
        if columns:
            series[result.loc_name] = result, rows, columns
    return sweeps, series


def pick(found, chosen, size, partner):
    """(Name ohne, Name mit Freischaltung): die genannten, sonst das größte Ergebnis, lieber mit Partner."""
    if chosen[0]:
        pair = chosen[0], chosen[1] or chosen[0]
        missing = [name for name in pair if name not in found]
        if missing:
            raise RuntimeError('Kein Ergebnis mit dem Namen {} im Berechnungsfall.'.format(', '.join(missing)))
        return pair
    pairs = [(partner(name) if partner(name) in found else name, name) for name in found]
    return max(pairs, key=lambda pair: (size(pair[1]), pair[0] != pair[1], pair[1]))


def sweep_partner(name):
    return name[:-1] if name.endswith('_N1P') else name


def series_partner(name):
    stamp = re.match(r'(OA_\d{6}-\d{6})_', name)
    return stamp.group(1) + '_REF' if stamp else name


# ---------------------------------------------------------------- die Auswertung
def classify(old, new):
    over_before = old is not None and old > LIMIT
    over_after = new is not None and new > LIMIT
    if over_after and not over_before:
        return 'NEW'
    if over_after:
        return 'WORSENED' if new > old + TOLERANCE else 'PRE_EXISTING'
    return 'RESOLVED' if over_before else 'WITHIN'


def collect(table, name, value, step):
    """[Maximum, Schritte über der Grenze, längste Dauer, letzter Schritt darüber, laufende Dauer] je Name."""
    entry = table.get(name)
    if entry is None:
        entry = table[name] = [value, 0, 0, None, 0]
    elif value > entry[0]:
        entry[0] = value
    if value > LIMIT and entry[3] != step:
        entry[4] = entry[4] + 1 if entry[3] == step - 1 else 1
        entry[1] += 1
        entry[2] = max(entry[2], entry[4])
        entry[3] = step


def level_statistics(side, progress=None, what=''):
    """Eine Seite für sich: je Betriebsmittel und je Ausfall."""
    elements, outages = {}, {}
    for step, moment in enumerate(sorted(side)):
        values = {key: value for key, value in side[moment].items() if value is not None}
        for (outage, element), value in values.items():
            collect(elements, element, value, step)
            collect(outages, outage, value, step)
        if progress:
            progress(what, step + 1, len(side))
    return elements, outages


def compare(data, progress=None):
    """(ohne, mit Freischaltung) je {Zeitpunkt: {(Ausfall, Betriebsmittel): Wert oder None}} -> die Statistik beider
    Seiten und des Vergleichs. Sortiert wird, damit beide Wege in derselben Reihenfolge rechnen."""
    reference, scenario = data
    counts, pairs, findings = {}, {}, []
    for step, moment in enumerate(sorted(reference)):
        before, after = reference[moment], scenario.get(moment, {})
        present = {outage for outage, _element in after}
        for key in sorted(set(before) | set(after)):
            outage, element = key
            if outage not in present:
                status = 'NOT_APPLICABLE'
            else:
                new = after.get(key)
                status = classify(before.get(key), new)
                if new is not None:
                    collect(pairs, key, new, step)
                    if new > LIMIT:
                        findings.append((moment, outage, element, status, new))
            counts[status] = counts.get(status, 0) + 1
        if progress:
            progress('Vergleich mit und ohne Freischaltung', step + 1, len(reference))
    return (counts, pairs, findings, level_statistics(reference, progress, 'Statistik ohne Freischaltung'),
            level_statistics(scenario, progress, 'Statistik mit Freischaltung'))


def write_html(source, target):
    with open(source, encoding='utf-8') as stream:
        build_html(json.load(stream), target)


def build_html(rows, target):
    """Die Befunde je Fall sortieren und kürzen, zählen und als eine HTML-Datei schreiben."""
    cases, elements = {}, {}
    for row in rows:
        cases.setdefault(row['case'], []).append(row)
        entry = elements.setdefault(row['element'], [0, 0.0])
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


def finding_rows(name, findings):
    def label(moment):      # a QDS step is a row number, a contingency time an epoch
        return datetime.fromtimestamp(moment).strftime('%Y-%m-%d %H:%M') if moment > 1e8 else 'Schritt {}'.format(moment)

    return [{'case': name, 'time': label(moment), 'contingency': outage, 'element': element, 'status': status,
             'peak': peak} for moment, outage, element, status, peak in findings]


# ---------------------------------------------------------------- der eigene Prozess
def child_compare():
    # stdin comes from the process that started this one, nowhere else
    result = compare(pickle.load(sys.stdin.buffer))
    pickle.dump(result, sys.stdout.buffer, pickle.HIGHEST_PROTOCOL)


CHILDREN = {'--compare': child_compare, '--html': write_html}


# ---------------------------------------------------------------- Messung
def repaint():
    """PowerFactory zeichnet sein Fenster nicht, solange das Skript läuft: anstehende Zeichenbefehle abarbeiten."""
    if os.name != 'nt':
        return
    import ctypes
    from ctypes import wintypes
    user32, message = ctypes.windll.user32, wintypes.MSG()
    for _ in range(32):
        if not user32.PeekMessageW(ctypes.byref(message), None, 0x000F, 0x000F, 1):     # WM_PAINT, PM_REMOVE
            break
        user32.DispatchMessageW(ctypes.byref(message))


def emit(message):
    if LOG_PATH:
        with open(LOG_PATH, 'a', encoding='utf-8') as stream:
            stream.write(message + '\n')
    APP.PrintPlain(message)
    repaint()


class Progress:
    """Höchstens alle PROGRESS_SECONDS eine Zeile je Schritt: wie weit, wie lange schon, wie lange noch etwa."""

    def __init__(self):
        self.what, self.began, self.said = None, 0.0, 0.0

    def __call__(self, what, done, total):
        now = time.perf_counter()
        if what != self.what:
            self.what, self.began, self.said = what, now, now
        if now - self.said < PROGRESS_SECONDS:
            return
        self.said = now
        left = (now - self.began) / max(1, done) * (total - done)
        emit('    {}: {} von {} ({:.0f} %), seit {:.0f} s, noch etwa {:.0f} s'.format(
            what, done, total, 100.0 * done / total, now - self.began, left))


def own_process(script, arguments, data=None):
    command = [os.path.join(sys.base_prefix, 'python.exe'), '-I', '-B', script, *arguments]
    outcome = []

    def work():     # a thread only waits for the process; PowerFactory is called from the script alone
        try:
            outcome.append(subprocess.run(command, input=data, capture_output=True,
                                          creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0)))
        except BaseException as error:
            outcome.append(error)

    waiting = threading.Thread(target=work)
    began = time.perf_counter()
    waiting.start()
    while True:
        waiting.join(PROGRESS_SECONDS)
        if not waiting.is_alive():
            break
        emit('    der eigene Prozess arbeitet seit {:.0f} s'.format(time.perf_counter() - began))
    done = outcome[0]
    if isinstance(done, BaseException):
        raise done
    if done.returncode:
        raise RuntimeError(done.stderr.decode(errors='replace').strip()[-800:])
    return done.stdout


def free_memory():
    """Freier Speicher in Byte; None, wenn unbekannt."""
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


def fitting_steps(cells_per_step):
    """So viele Zeitschritte passen in den Speicher."""
    free = free_memory()
    return 10 ** 9 if free is None else max(1, int(0.7 * free / (BYTES_PER_CELL * max(1, cells_per_step))))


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
        self.rate = seconds / max(1, size)
        return found, seconds, False


def line(size, count, inside, estimated, own, same):
    return '{:>10} {:>11} {:>13} {:>11} {:>9} {:>11}  {}'.format(
        size, count, '{:.1f} s{}'.format(inside, '*' if estimated else ''), '{:.1f} s'.format(own),
        '{:.1f} x'.format(inside / own), '{:.1f} s'.format(inside - own),
        {True: 'Ergebnis gleich', False: 'ERGEBNIS VERSCHIEDEN', None: ''}[same])


def table(first, second, rows):
    emit('')
    emit('{:>10} {:>11} {:>13} {:>11} {:>9} {:>11}'.format(first, second, 'PowerFactory', 'eig. Proz.', 'Faktor',
                                                       'gespart'))
    for row in rows:
        emit(row)


def measure_evaluation(script, reference, scenario):
    """Die Stufen der Auswertung; zurück kommt das Ergebnis des eigenen Prozesses über alle Zeitschritte."""
    moments = sorted(reference)
    stages = [stage for stage in STAGES if stage < len(moments)] + [len(moments)]
    inside, there, rows = Inside(), None, []
    for number, stage in enumerate(stages, 1):
        data = tuple({moment: side[moment] for moment in moments[:stage] if moment in side}
                     for side in (reference, scenario))
        cells = sum(len(values) for values in data[0].values())
        emit('')
        emit('  Stufe {} von {}: {} Zeitschritte, {} Werte je Seite'.format(number, len(stages), stage, cells))
        emit('    a) eigener Prozess: Werte übergeben, auswerten, Ergebnis zurückholen ...')

        def outside():
            packed = pickle.dumps(data, pickle.HIGHEST_PROTOCOL)
            return pickle.loads(own_process(script, ['--compare'], packed))

        there, own = clocked(outside)
        emit('    a) fertig nach {:.1f} s'.format(own))
        if inside.rate is None:
            emit('    b) PowerFactory wertet dieselben Werte aus ...')
        elif inside.rate * cells <= INSIDE_LIMIT_S:
            emit('    b) PowerFactory wertet dieselben Werte aus, etwa {:.0f} s ...'.format(inside.rate * cells))
        else:
            emit('    b) in PowerFactory wären es etwa {:.0f} s, mehr als {} s: wird nur hochgerechnet'.format(
                inside.rate * cells, INSIDE_LIMIT_S))
        here, seconds, estimated = inside.measure(cells, compare, data, Progress())
        if not estimated:
            emit('    b) fertig nach {:.1f} s'.format(seconds))
        rows.append(line(stage, cells, seconds, estimated, own, None if estimated else here == there))
    table('Schritte', 'Werte/Seite', rows)
    return there


def measure_html(script, rows):
    emit('')
    emit('  HTML-Datei aus {} Überlasten'.format(len(rows)))
    folder = tempfile.mkdtemp(prefix='oa_benchmark_')
    try:
        source, there, here = (os.path.join(folder, name) for name in ('findings.json', 'own.html', 'here.html'))

        def outside():      # as with n-1: handing the rows over counts
            with open(source, 'w', encoding='utf-8') as stream:
                json.dump(rows, stream, ensure_ascii=False)
            own_process(script, ['--html', source, there])

        emit('    a) eigener Prozess: Befunde übergeben und HTML schreiben ...')
        _done, own = clocked(outside)
        emit('    a) fertig nach {:.1f} s'.format(own))
        emit('    b) PowerFactory schreibt dieselbe HTML-Datei ...')
        _none, seconds = clocked(build_html, rows, here)
        emit('    b) fertig nach {:.1f} s'.format(seconds))
        with open(there, 'rb') as first, open(here, 'rb') as second:
            same = first.read() == second.read()
        table('Befunde', 'Daten', [line(len(rows), '{:.0f} MB'.format(os.path.getsize(source) / 1e6), seconds, False,
                                        own, same)])
    finally:
        shutil.rmtree(folder, ignore_errors=True)


def measure(script, title, name, read, limit, total):
    """Ein Paar lesen, die Auswertung in Stufen messen und die HTML-Datei aus seinen Befunden."""
    emit('')
    emit('=== {}: {} gegen {}'.format(title, name[1], name[0]))
    if limit < total:
        emit('Nur die ersten {} von {} Zeitschritten: mehr passt nicht in den Speicher.'.format(limit, total))
    emit('  Lese die Auslastungen aus PowerFactory ...')
    collecting = gc.isenabled()
    gc.disable()        # millions of values in one go; nothing to collect while reading
    try:
        (reference, scenario), seconds = clocked(read)
    finally:
        if collecting:
            gc.enable()
    cells = sum(len(values) for side in (reference, scenario) for values in side.values())
    emit('  Gelesen in PowerFactory: {} Werte in {:.1f} s. Das bleibt in jedem Fall dort.'.format(cells, seconds))
    if not set(reference) & set(scenario):
        emit('Die beiden Ergebnisse haben keinen gemeinsamen Zeitschritt: nicht vergleichbar.')
        return
    found = measure_evaluation(script, reference, scenario)
    findings = found[2][:MAX_FINDINGS]
    emit('  Einordnung aller Werte: {}'.format(', '.join('{} {}'.format(status, count)
                                                       for status, count in sorted(found[0].items()))))
    if findings:
        measure_html(script, finding_rows(name[1], findings))
    else:
        emit('Keine Auslastung über {:.0f} %: kein HTML-Vergleich.'.format(LIMIT))


def run_n1(script, sweeps, vector):
    pair = pick(sweeps, N1_PAIR, lambda name: len(sweeps[name][1]), sweep_partner)
    parts = [sweeps[name][1] for name in pair]
    first = parts[1][0]
    first.Load()
    try:
        cells = first.GetNumberOfRows() * len(loading_columns(first))
    finally:
        first.Release()
    total, limit = len(parts[1]), fitting_steps(cells)
    progress = Progress()
    measure(script, 'n-1-Ergebnisse', pair,
            lambda: [read_sweep(side, vector, limit, progress, 'Lesen {}'.format(name))
                     for name, side in zip(pair, parts)], min(limit, total), total)


def run_qds(script, series, vector):
    pair = pick(series, QDS_PAIR, lambda name: series[name][1] * series[name][2], series_partner)
    _result, total, columns = series[pair[1]]
    limit = fitting_steps(columns)
    progress = Progress()
    measure(script, 'QDS-Zeitreihen', pair,
            lambda: [read_series(series[name][0], vector, limit, progress, 'Lesen {}'.format(name)) for name in pair],
            min(limit, total), total)


def run():
    global APP, LOG_PATH
    import powerfactory
    APP = powerfactory.GetApplication()
    script = SCRIPT or globals().get('__file__')
    if not script or not os.path.isfile(script):
        emit('Der Pfad dieser Datei ist unbekannt: oben bei SCRIPT eintragen.')
        return
    script = os.path.abspath(script)
    study_case = APP.GetActiveStudyCase()
    if study_case is None:
        emit('Erst ein Projekt und einen Berechnungsfall aktivieren.')
        return
    target = os.path.join(os.path.expanduser('~'), 'OutageAssessment', 'benchmark')
    os.makedirs(target, exist_ok=True)
    LOG_PATH = os.path.join(target, 'benchmark_{}.txt'.format(datetime.now().strftime('%Y%m%d_%H%M%S')))
    emit('BENCHMARK eigener Prozess, Python {}, {} Prozessoren'.format(sys.version.split()[0], os.cpu_count()))
    emit('Ablauf: Ergebnisse suchen, ihre Auslastungen lesen, in Stufen zweimal auswerten (eigener Prozess und '
         'PowerFactory), aus den Überlasten zweimal eine HTML-Datei schreiben. Gerechnet wird nichts neu am Netz.')
    emit('Ausgewertet wird je Wert: Überlast über {:.0f} % neu, verschlechtert, schon vorhanden oder behoben; je '
         'Betriebsmittel und Ausfall Maximum, Schritte über der Grenze und längste Dauer.'.format(LIMIT))
    emit('Suche Ergebnisobjekte im Berechnungsfall ...')
    sweeps, series = find_results(study_case, Progress())
    for name, (_result, parts) in sorted(sweeps.items()):
        emit('  n-1  {}: {} Zeitpunkte'.format(name, len(parts)))
    for name, (_result, rows, columns) in sorted(series.items()):
        emit('  QDS  {}: {} Zeitschritte, {} Leitungen und Trafos'.format(name, rows, columns))
    if not sweeps and not series:
        emit('Keine Ergebnisse mit Auslastungen: erst die Ausfallanalyse oder die QDS rechnen.')
        return
    vector = study_case.CreateObject('IntVec', BUFFER_NAME)
    try:
        if sweeps:
            run_n1(script, sweeps, vector)
        if series:
            run_qds(script, series, vector)
    finally:
        if vector is not None:
            vector.Delete()
    emit('')
    emit('Fertig. * = hochgerechnet aus der letzten gemessenen Stufe. Protokoll: {}'.format(LOG_PATH))


ARGUMENTS = getattr(sys, 'argv', [])[1:]     # PowerFactory's Python may have none
if ARGUMENTS and ARGUMENTS[0] in CHILDREN:
    CHILDREN[ARGUMENTS[0]](*ARGUMENTS[1:])
else:
    run()
