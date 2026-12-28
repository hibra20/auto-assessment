"""Benchmark: wie viel Zeit spart ein eigener Python-Prozess gegenüber dem Python in PowerFactory?

Eigenständiges ComPython mit echten Ergebnissen aus dem aktiven Berechnungsfall. Gerechnet wird nichts neu: erst die
Ausfallanalyse oder die quasi-dynamische Simulation ausführen (auch über ein Jahr) oder das Tool laufen lassen.
Gelesen werden die Auslastungen der Leitungen und Transformatoren aus

1. den aufbewahrten n-1-Ergebnissen (OA_..._N1 ohne und OA_..._N1P mit Freischaltung)
2. den QDS-Zeitreihen (OA_..._REF als Vergleich zu OA_..._<Fall>)

Gibt es zu einem Ergebnis keinen Partner, wird es mit sich selbst verglichen. Andere Ergebnisse lassen sich unten
bei N1_PAIR und QDS_PAIR nennen; die gefundenen stehen mit ihrer Größe im Ausgabefenster.

Die gelesenen Werte werden in Stufen auf drei Wegen ausgewertet (neue, verschlechterte und bestehende Überlasten,
Maximum, Stunden und Dauer): im Python von PowerFactory, in einem eigenen python.exe am Stück und in einem eigenen
python.exe in Blöcken von BLOCK_STEPS Zeitschritten, jeweils mit der Übergabe hin und zurück. Beim Blockweg nimmt ein
einziger Prozess die Blöcke nacheinander an und hält nur den Zwischenstand. Aus den gefundenen Überlasten wird
außerdem in PowerFactory und im eigenen Prozess eine HTML-Datei geschrieben. Das Lesen bleibt in jedem Fall in
PowerFactory und wird getrennt gemessen.

Davor läuft der durchgehende Blockweg: lesen, übergeben, freigeben. Gemessen wird die Gesamtzeit samt Lesen. Die Spalten
gehen dabei roh mit ihren Namen hinüber, erst der eigene Prozess ordnet sie zu. Bei n-1 wird ein Block von Zeitpunkten
nach dem anderen gelesen, je Lauf in zwei Fassungen: Entweder merkt sich das Skript, in welchen Spalten die Auslastungen
stehen, und prüft je Teilergebnis nur diese, oder es sucht sie jedes Mal unter allen Spalten. Die gemerkte Fassung läuft
zuerst, ein warmer Zwischenspeicher hilft also höchstens der anderen. Bei der QDS liest PowerFactory ganze Spalten über
alle Zeitschritte, übergeben werden sie in Blöcken. Nur hier zeigt der Arbeitsspeicher von PowerFactory, was der
Blockweg spart; in den Stufen liegen alle Werte ohnehin schon dort. Verglichen wird später mit dem ungeteilten Weg, die Zeilen
stehen deshalb erst nach den Stufen in der CSV-Datei. Beim späteren Lesen am Stück ist der Zwischenspeicher schon warm.

Wiederholbarkeit: jede Messung läuft RUNS-mal. Angegeben werden Median, kleinster und größter Wert,
Standardabweichung, der erste Lauf für sich (kalter Zwischenspeicher, die späteren sind warm), CPU-Zeit, genutzte
Kerne und der größte belegte Arbeitsspeicher. Jeder einzelne Lauf steht zusätzlich in laeufe_<Zeit>.csv. Für einen
echten Kaltstart PowerFactory vorher neu starten; beim Suchen wird jede Zeitreihe einmal geöffnet, ihr erster Lauf
ist deshalb schon halb warm.

Gleichheit: alle Wege rechnen mit demselben Code und derselben Python-Installation, erwartet ist bitgleich.
PowerFactory und der eigene Prozess am Stück werden miteinander verglichen, die Blockwege immer mit dem eigenen Prozess
am Stück. Zahlen dürfen höchstens COMPARE_TOLERANCE abweichen; Schlüssel, Kategorien und Anzahlen müssen identisch
sein. Das ist etwas anderes als TOLERANCE, die Schwelle, ab der eine Überlast als verschlechtert gilt.

Datenzugriff: nach den Messungen wird an einer Stichprobe verglichen, was Zelle-für-Zelle-Lesen, das Lesen ganzer
Spalten und der Ergebnisexport (ComRes) kosten und wie viele PowerFactory-Aufrufe sie brauchen.

Am Projekt ändert sich nichts: ein IntVec und für den Export ein ComRes im Berechnungsfall werden am Ende gelöscht.
Diese Datei als Skriptdatei eines ComPython eintragen (nicht den Text einfügen). Das Fenster reagiert während der
Messung nicht. Mit RUNS = 5 und Jahresergebnissen dauert ein Lauf Stunden; RUNS = 1 für einen kurzen Durchlauf.
INSIDE_LIMIT_S begrenzt eine einzelne Auswertung: was in PowerFactory länger dauern würde, wird nicht gemessen,
sondern linear hochgerechnet, mit * markiert und nicht verglichen. Die Blockwege werden auch dann verglichen.

Jeder Schritt wird angekündigt; dauert er länger, steht alle PROGRESS_SECONDS da, wie weit er ist. Am Ende jedes
Teils folgt die Tabelle. Alles steht im Ausgabefenster und unter ~/OutageAssessment/benchmark.
"""

import contextlib
import csv
import functools
import gc
import json
import os
import pickle
import re
import shutil
import statistics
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
BLOCK_STEPS = 730                   # Zeitschritte je Block in den Blockwegen
RUNS = 5                            # Läufe je Testfall
INSIDE_LIMIT_S = 3600               # längste einzelne Auswertung in PowerFactory, die noch gemessen wird
COMPARE_TOLERANCE = 1e-9            # größte erlaubte Abweichung einer Zahl zwischen beiden Wegen
PROFILE = True                      # am Ende den Datenzugriff vergleichen
PROFILE_PARTS = 24                  # Stichprobe n-1: Zeitpunkte
PROFILE_COLUMNS = 4                 # Stichprobe QDS: Spalten
EXPORT_TOLERANCE = 1e-3             # der Export schreibt gerundete Zahlen
MAX_FINDINGS = 300_000              # Zeilen der HTML-Datei
PROGRESS_SECONDS = 5.0              # so oft meldet sich ein langer Schritt

LIMIT = 100.0                       # % Auslastung
TOLERANCE = 0.2
BYTES_PER_CELL = 450                # Speicher je Wert: beide Seiten und die Kopie im zweiten Prozess (grob)
PAGE_ROWS = 2000                    # Zeilen je Fall in der HTML-Datei
LOADING = ('c:loading', 'm:loading')
BRANCHES = ('ElmLne', 'ElmTr2', 'ElmTr3')
BUFFER_NAME = 'OA_benchmark_buffer'
EXPORT_NAME = 'OA_benchmark_export'

APP = None
LOG_PATH = None
RUNS_PATH = None

INSIDE_WAY = 'PowerFactory'         # Namen der Wege in Tabelle und CSV-Datei
OWN_WAY = 'eigener Prozess'
BLOCK_WAY = 'eigener Prozess in Blöcken'
RAW_WAY = 'durchgehend, rohe Spalten'
KNOWN_WAY = 'durchgehend, Spalten gemerkt'


# ---------------------------------------------------------------- Lesen aus PowerFactory
def usable(value):
    """Eine Auslastung; None für alles, was kein Wert ist (nicht aufgezeichnet, 1e35, keine Zahl)."""
    return value if isinstance(value, float) and 0.0 < value < 1e30 else None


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


class KnownColumns:
    """Wie loading_columns(), merkt sich aber die Fundstellen. Ein Ergebnis mit gleich vielen Spalten gilt als gleich
    aufgebaut, wenn an allen gemerkten Stellen noch dieselbe Variable desselben Betriebsmittels steht; sonst wird neu
    gesucht. Eine zusätzliche Auslastung an anderer Stelle fiele bei gleicher Spaltenzahl nicht auf, das zeigt erst der
    Ergebnisvergleich mit dem ungeteilten Weg."""

    def __init__(self):
        self.known, self.searches = {}, 0

    def __call__(self, result):
        layouts = self.known.setdefault(result.GetNumberOfColumns(), [])
        for columns, variables in layouts:
            if all(result.GetVariable(column) == variables[path] and self.path(result, column) == path
                   for path, column in columns.items()):
                return columns
        self.searches += 1
        columns = loading_columns(result)
        if columns:     # nothing to check later without a column
            layouts.append((columns, {path: result.GetVariable(column) for path, column in columns.items()}))
        return columns

    @staticmethod
    def path(result, column):
        element = result.GetObject(column)
        return None if element is None else element.GetFullName()


def raw_values(result, column, rows, vector):
    """Eine ganze Spalte ungeprüft mit einem Aufruf, ohne IntVec oder bei einem Fehler Zelle für Zelle."""
    if vector is not None and result.GetColumnValues(vector, column) == 0:
        found = vector.V
        if len(found) == rows:
            return list(found)
    cells = (result.GetValue(row, column) for row in range(rows))
    return [returned[1] if returned[0] == 0 else None for returned in cells]


def column_values(result, column, rows, vector):
    return [usable(value) for value in raw_values(result, column, rows, vector)]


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


def read_raw_series(result, vector, progress=None):
    """QDS-Ergebnis roh: {Betriebsmittel: ganze Spalte}"""
    result.Load()
    try:
        rows, found = result.GetNumberOfRows(), {}
        for path, column in loading_columns(result).items():
            found[path] = raw_values(result, column, rows, vector)
            if progress:
                progress()
        return found
    finally:
        result.Release()


def arranged_series(raw):
    """(erster Schritt, Anzahl, {Betriebsmittel: Spaltenstück}) -> was read_series() für diese Schritte liefert"""
    first, count, columns = raw
    steps = [{} for _ in range(count)]
    for path, column in columns.items():
        for step, value in zip(steps, column):
            step[('n-0', path)] = usable(value)
    return dict(enumerate(steps, first))


def read_part(part, vector, find=loading_columns):
    """Ein n-1-Teilergebnis roh: (Zeitpunkt, {Ausfall: Zeile}, {Betriebsmittel: ganze Spalte})"""
    part.Load()
    try:
        rows = part.GetNumberOfRows()
        outages = {}                # die Zeile ohne Ausfall und Wiederholungen fallen weg
        for row in range(rows):
            returned = part.GetObjectValue(row)
            if returned[0] == 0 and returned[1] is not None:
                outages.setdefault(returned[1].GetFullName(), row)
        return part.cnttime, outages, {path: raw_values(part, column, rows, vector)
                                       for path, column in find(part).items()}
    finally:
        part.Release()


def arranged(raw):
    """Rohes Teilergebnis -> {(Ausfall, Betriebsmittel): Wert oder None}; in PowerFactory oder im eigenen Prozess."""
    _moment, outages, columns = raw
    values = {}
    for path, column in columns.items():
        entries = [usable(value) for value in column]
        for outage, row in outages.items():
            values[(outage, path)] = entries[row]
    return values


def read_sweep(parts, vector, limit, progress=None, what=''):
    """n-1-Ergebnis -> {Zeitpunkt: {(Ausfall, Betriebsmittel): Wert oder None}} der ersten `limit` Zeitpunkte."""
    found, total = {}, len(parts[:limit])
    for number, part in enumerate(parts[:limit], 1):
        raw = read_part(part, vector)
        found[raw[0]] = arranged(raw)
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


class Comparison:
    """Die Auswertung als Zwischenstand, der Block für Block wächst. Die Blöcke kommen in zeitlicher Reihenfolge, und
    ein Zeitpunkt liegt auf beiden Seiten im selben Block."""

    def __init__(self):
        self.counts, self.pairs, self.findings = {}, {}, []
        self.levels = ({}, {}), ({}, {})        # je Seite: Betriebsmittel, Ausfälle
        self.steps = [0, 0]                     # je Seite: Zeitpunkte aller bisherigen Blöcke

    def add(self, reference, scenario, progress=None):
        # sorted, so every way calculates in the same order
        for step, moment in enumerate(sorted(reference), self.steps[0]):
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
                        collect(self.pairs, key, new, step)
                        if new > LIMIT:
                            self.findings.append((moment, outage, element, status, new))
                self.counts[status] = self.counts.get(status, 0) + 1
            if progress:
                progress('Vergleich mit und ohne Freischaltung', step + 1 - self.steps[0], len(reference))
        self.add_level(0, reference, progress, 'Statistik ohne Freischaltung')
        self.add_level(1, scenario, progress, 'Statistik mit Freischaltung')

    def add_level(self, number, side, progress, what):
        """Eine Seite für sich: je Betriebsmittel und je Ausfall."""
        elements, outages = self.levels[number]
        first = self.steps[number]
        for step, moment in enumerate(sorted(side), first):
            values = {key: value for key, value in side[moment].items() if value is not None}
            for (outage, element), value in values.items():
                collect(elements, element, value, step)
                collect(outages, outage, value, step)
            if progress:
                progress(what, step + 1 - first, len(side))
        self.steps[number] += len(side)

    def result(self):
        return self.counts, self.pairs, self.findings, *self.levels


def compare(data, progress=None):
    """(ohne, mit Freischaltung) je {Zeitpunkt: {(Ausfall, Betriebsmittel): Wert oder None}} -> die Statistik beider
    Seiten und des Vergleichs, alles als ein einziger Block."""
    comparison = Comparison()
    comparison.add(*data, progress)
    return comparison.result()


def chunks(moments):
    size = max(1, BLOCK_STEPS)
    return [moments[start:start + size] for start in range(0, len(moments), size)]


def blocks(data):
    """Beide Seiten in Blöcken von BLOCK_STEPS Zeitpunkten; geteilt wird die gemeinsame Zeitachse."""
    for moments in chunks(sorted(set(data[0]) | set(data[1]))):
        yield tuple({moment: side[moment] for moment in moments if moment in side} for side in data)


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


# ---------------------------------------------------------------- Ressourcen
@functools.lru_cache(maxsize=None)
def windows_memory():
    """Die Windows-Abfrage des eigenen Arbeitsspeichers, einmal eingerichtet."""
    import ctypes
    from ctypes import wintypes

    class Counters(ctypes.Structure):
        _fields_ = [('cb', wintypes.DWORD), ('faults', wintypes.DWORD)] + [
            (name, ctypes.c_size_t) for name in ('peak', 'current', 'paged_peak', 'paged', 'nonpaged_peak',
                                                 'nonpaged', 'pagefile', 'pagefile_peak')]
    kernel32, psapi = ctypes.WinDLL('kernel32'), ctypes.WinDLL('psapi')
    kernel32.GetCurrentProcess.restype = wintypes.HANDLE
    psapi.GetProcessMemoryInfo.argtypes = [wintypes.HANDLE, ctypes.POINTER(Counters), wintypes.DWORD]

    def read():
        counters = Counters()
        counters.cb = ctypes.sizeof(counters)
        if not psapi.GetProcessMemoryInfo(kernel32.GetCurrentProcess(), ctypes.byref(counters), counters.cb):
            return None, None
        return counters.current, counters.peak
    return read


def memory():
    """(belegt, bisher größter Wert) dieses Prozesses in Byte; (None, None), wenn unbekannt."""
    if os.name == 'nt':
        return windows_memory()()
    try:
        import resource
    except ImportError:
        return None, None
    peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss * (1 if sys.platform == 'darwin' else 1024)
    return peak, peak


class PeakMemory:
    """Der größte belegte Arbeitsspeicher während eines Blocks, alle 50 ms nachgesehen."""

    def __enter__(self):
        self.peak, self.done = memory()[0], threading.Event()
        self.thread = threading.Thread(target=self.watch)
        self.thread.start()
        return self

    def watch(self):
        while not self.done.wait(0.05):
            self.sample()

    def sample(self):
        now = memory()[0]
        if now is not None and (self.peak is None or now > self.peak):
            self.peak = now

    def __exit__(self, *_error):
        self.done.set()
        self.thread.join()
        self.sample()


def timed(function, *arguments):
    """(Ergebnis, {'seconds', 'cpu', 'ram'}) eines Aufrufs in diesem Prozess."""
    with PeakMemory() as watched:
        cpu, began = time.process_time(), time.perf_counter()
        found = function(*arguments)
        spent = {'seconds': time.perf_counter() - began, 'cpu': time.process_time() - cpu}
    spent['ram'] = watched.peak
    return found, spent


# ---------------------------------------------------------------- der eigene Prozess
def report_usage():
    sys.stderr.write('\nUSAGE ' + json.dumps({'cpu': time.process_time(), 'ram': memory()[1]}) + '\n')


def child_compare():
    # stdin comes from the process that started this one, nowhere else
    result = compare(pickle.load(sys.stdin.buffer))
    pickle.dump(result, sys.stdout.buffer, pickle.HIGHEST_PROTOCOL)


def child_compare_blocks(prepare=tuple):
    """Blöcke annehmen, bis None kommt; `prepare` macht daraus die beiden Seiten. Bricht
    die Eingabe vorher ab, endet der Prozess mit EOFError."""
    comparison = Comparison()
    while True:
        block = None        # free it before the next one arrives
        block = pickle.load(sys.stdin.buffer)
        if block is None:
            break
        comparison.add(*prepare(block))
    pickle.dump(comparison.result(), sys.stdout.buffer, pickle.HIGHEST_PROTOCOL)


def child_compare_raw():
    child_compare_blocks(lambda block: [{raw[0]: arranged(raw) for raw in side} for side in block])


def child_compare_raw_series():
    child_compare_blocks(lambda block: [arranged_series(raw) for raw in block])


def child_parse(*paths):
    sys.stdout.write(str(sum(len(parse_export(path)) for path in paths)))


CHILDREN = {'--compare': child_compare, '--compare-blocks': child_compare_blocks, '--compare-raw': child_compare_raw,
            '--compare-raw-series': child_compare_raw_series, '--html': write_html, '--parse': child_parse}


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
        self.what, self.done, self.began, self.said = None, 0, 0.0, 0.0

    def __call__(self, what, done, total):
        now = time.perf_counter()
        if what != self.what or done <= self.done:      # both sides may have the same name
            self.what, self.began, self.said = what, now, now
        self.done = done
        if now - self.said < PROGRESS_SECONDS:
            return
        self.said = now
        left = (now - self.began) / max(1, done) * (total - done)
        emit('    {}: {} von {} ({:.0f} %), seit {:.0f} s, noch etwa {:.0f} s'.format(
            what, done, total, 100.0 * done / total, now - self.began, left))


class OwnProcess:
    """Ein eigener python.exe, dem nacheinander Daten übergeben werden. Nach dem with-Block läuft er nicht mehr, auch
    nicht nach einem Fehler. Threads bedienen nur die Pipes; PowerFactory wird allein vom Skript aufgerufen."""

    def __init__(self, script, arguments):
        self.began = time.perf_counter()
        self.process = subprocess.Popen(
            [os.path.join(sys.base_prefix, 'python.exe'), '-I', '-B', script, *arguments], stdin=subprocess.PIPE,
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
        self.output, self.errors, self.threads, self.broken = [], [], [], []
        try:        # both are read from the start: a full pipe would stop the process
            self.readers = [self.start(lambda: self.output.append(self.process.stdout.read()), self.broken),
                            self.start(lambda: self.errors.append(self.process.stderr.read()), self.broken)]
        except BaseException:
            self.__exit__()
            raise

    def __enter__(self):
        return self

    def __exit__(self, *_error):
        if self.process.poll() is None:
            try:
                self.process.kill()
            except OSError:     # Windows refuses it for a process that is ending right now
                pass
        self.process.wait()
        for thread in self.threads:
            thread.join()
        for stream in (self.process.stdin, self.process.stdout, self.process.stderr):
            try:
                stream.close()
            except OSError:     # what a dead process did not take
                pass

    def start(self, work, broken):
        """`work` in einem Thread; ein Fehler daraus landet in der Liste `broken`."""
        def guarded():
            try:
                work()
            except BaseException as error:
                broken.append(error)

        thread = threading.Thread(target=guarded)
        thread.start()
        self.threads.append(thread)
        return thread

    def wait(self, thread):
        while True:
            thread.join(PROGRESS_SECONDS)
            if not thread.is_alive():
                return
            emit('    der eigene Prozess arbeitet seit {:.0f} s'.format(time.perf_counter() - self.began))

    def send(self, data):
        """Kehrt zurück, wenn der Prozess die Daten bis auf den Rest in der Pipe abgeholt hat."""
        def work():
            self.process.stdin.write(data)
            self.process.stdin.flush()

        failed = []
        writer = self.start(work, failed)
        self.wait(writer)
        self.threads.remove(writer)
        if failed:
            if isinstance(failed[0], OSError):      # it ended early: its own message says why
                self.finish()
            raise failed[0]

    def finish(self):
        """(Ausgabe, {'cpu', 'ram'} des eigenen Prozesses)"""
        try:
            self.process.stdin.close()
        except OSError:
            pass
        for reader in self.readers:
            self.wait(reader)
            if self.broken:
                raise self.broken[0]
        errors = self.errors[0].decode(errors='replace').strip()
        if self.process.wait():
            raise RuntimeError(errors[-800:] or 'Der eigene Prozess endete mit {}.'.format(self.process.returncode))
        said = [line for line in errors.splitlines() if line.startswith('USAGE ')]
        return self.output[0], json.loads(said[-1][6:]) if said else {'cpu': 0.0, 'ram': None}


def own_process(script, arguments, data=None):
    """(Ausgabe, {'cpu', 'ram'} des eigenen Prozesses)"""
    with OwnProcess(script, arguments) as process:
        if data is not None:
            process.send(data)
        return process.finish()


def compare_blocks(script, parts, child='--compare-blocks'):
    """(Ergebnis, {'cpu', 'ram'}): die Blöcke aus `parts` nacheinander in einem einzigen eigenen Prozess auswerten."""
    with OwnProcess(script, [child]) as process:
        parts = iter(parts)
        while True:
            block = next(parts, None)
            packed = pickle.dumps(block, pickle.HIGHEST_PROTOCOL)
            last, block = block is None, None       # free it before the hand-over and the next one
            process.send(packed)
            packed = None
            if last:
                break
        output, usage = process.finish()
    return pickle.loads(output), usage


def timed_own(function, *arguments):
    """Wie timed() für einen Aufruf, der (Ergebnis, Verbrauch des eigenen Prozesses) liefert; beides zusammen."""
    (found, usage), spent = timed(function, *arguments)
    spent['cpu'] += usage['cpu']
    spent['child'] = usage['ram']
    return found, spent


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


# ---------------------------------------------------------------- Läufe festhalten und zusammenfassen
def german(number, places=3):
    return '' if number is None else '{:.{}f}'.format(number, places).replace('.', ',')


def record(part, steps, values, way, run, spent, same=''):
    """Ein Lauf als Zeile der CSV-Datei, sofort geschrieben: ein Abbruch verliert nichts."""
    megabytes = lambda size: None if size is None else size / 1e6
    with open(RUNS_PATH, 'a', encoding='utf-8-sig' if not os.path.exists(RUNS_PATH) else 'utf-8', newline='') as stream:
        writer = csv.writer(stream, delimiter=';')
        if not stream.tell():
            writer.writerow(['teil', 'schritte', 'werte_je_seite', 'weg', 'lauf', 'sekunden', 'cpu_sekunden',
                             'ram_powerfactory_mb', 'ram_eigener_prozess_mb', 'gleich'])
        writer.writerow([part, steps, values, way, run, german(spent['seconds']), german(spent['cpu']),
                         german(megabytes(spent.get('ram')), 0), german(megabytes(spent.get('child')), 0), same])


def summary(runs):
    """Median, Grenzen und Streuung der Sekunden; CPU und Speicher über alle Läufe."""
    seconds = [run['seconds'] for run in runs]
    peak = lambda key: max((run[key] for run in runs if run.get(key) is not None), default=None)
    cpu = statistics.median(run['cpu'] for run in runs)
    median = statistics.median(seconds)
    return {'median': median, 'low': min(seconds), 'high': max(seconds), 'first': seconds[0],
            'spread': statistics.stdev(seconds) if len(seconds) > 1 else 0.0, 'cpu': cpu,
            'cores': cpu / median if median else 0.0, 'ram': peak('ram'), 'child': peak('child')}


def shown(size):
    return '-' if size is None else '{:.0f} MB'.format(size / 1e6)


COLUMNS = '{:>10} {:>11}  {:<28}{:>10}{:>10}{:>10}{:>10}{:>10}{:>9}{:>7}{:>10}{:>11}'


def table(first, second, stages):
    """`stages` = [(Größe, Menge, [(Weg, Läufe, Ergebnisvergleich)], hochgerechnete Sekunden in PowerFactory)]"""
    emit('')
    emit(COLUMNS.format(first, second, 'Weg', 'Median', 'min', 'max', 'Streuung', '1. Lauf', 'CPU', 'Kerne',
                        'RAM PF', 'RAM Proz.'))
    for size, count, ways, estimate in stages:
        medians = {}
        for name, runs, _verdict in ways:
            found = summary(runs)
            medians[name] = found['median']
            emit(COLUMNS.format(size, count, name, *['{:.1f} s'.format(found[key]) for key in
                                                     ('median', 'low', 'high', 'spread', 'first', 'cpu')],
                                '{:.1f}'.format(found['cores']), shown(found['ram']), shown(found['child'])))
            size = count = ''
        inner = medians.get(INSIDE_WAY, estimate)
        for name, _runs, verdict in ways:
            said = []
            if name != INSIDE_WAY and inner is not None:
                outer = medians[name]
                said.append('Faktor {:.1f} x, gespart {:.1f} s{}'.format(
                    inner / outer if outer else 0.0, inner - outer, '' if INSIDE_WAY in medians else
                    '  (PowerFactory * = {:.1f} s hochgerechnet, nicht gemessen)'.format(inner)))
            if verdict:
                said.append(verdict)
            if said:
                emit('{:>24}{}: {}'.format('', name, '  '.join(said)))


def differences(first, second):
    """(Zahl der abweichenden Einträge, größte Abweichung einer Zahl) zweier Ergebnisstrukturen."""
    if isinstance(first, float) and isinstance(second, float):
        gap = abs(first - second)
        return int(gap > COMPARE_TOLERANCE), gap
    if isinstance(first, dict) and isinstance(second, dict):
        pairs = [(first[key], second[key]) for key in first if key in second]
        count = len(first) + len(second) - 2 * len(pairs)
    elif isinstance(first, (list, tuple)) and isinstance(second, (list, tuple)):
        pairs = list(zip(first, second))
        count = abs(len(first) - len(second))
    else:
        return int(first != second), 0.0
    worst = 0.0
    for one, other in pairs:
        found, gap = differences(one, other)
        count, worst = count + found, max(worst, gap)
    return count, worst


def check(here, there):
    """(innerhalb der Toleranz, abweichende Einträge, größte Abweichung)"""
    if here == there:
        return True, 0, 0.0
    count, worst = differences(here, there)
    return count == 0, count, worst


def verdict_of(checks, against):
    """Der Ergebnisvergleich mehrerer Läufe in einem Satz; leer ohne Vergleich."""
    if not checks:
        return ''
    equal = sum(1 for within, _count, _worst in checks if within)
    return '{} ({} von {} Läufen, abweichende Einträge {}, größte Abweichung {:g}, verglichen mit: {})'.format(
        'Ergebnis gleich' if equal == len(checks) else 'ERGEBNIS VERSCHIEDEN', equal, len(checks),
        max(count for _within, count, _worst in checks), max(worst for _within, _count, worst in checks), against)


def yes(checked):
    return 'ja' if checked[0] else 'nein'


class Inside:
    """Wie teuer ein Wert in diesem Python ist, aus der letzten gemessenen Stufe."""

    def __init__(self):
        self.rate = None

    def estimate(self, size):
        return None if self.rate is None else self.rate * size

    def too_long(self, size):
        return self.rate is not None and self.rate * size > INSIDE_LIMIT_S


def measure_evaluation(script, part, reference, scenario):
    """Die Stufen der Auswertung; zurück kommt (Ergebnis, Läufe) des eigenen Prozesses über alle Zeitschritte."""
    moments = sorted(reference)
    stages = [stage for stage in STAGES if stage < len(moments)] + [len(moments)]
    inside, there, found = Inside(), None, []
    for number, stage in enumerate(stages, 1):
        data = tuple({moment: side[moment] for moment in moments[:stage] if moment in side}
                     for side in (reference, scenario))
        cells = sum(len(values) for values in data[0].values())
        emit('')
        emit('  Stufe {} von {}: {} Zeitschritte, {} Werte je Seite, {} Läufe'.format(number, len(stages), stage,
                                                                                    cells, RUNS))
        estimated = inside.too_long(cells)
        if estimated:
            emit('    b) in PowerFactory wären es etwa {:.0f} s je Lauf, mehr als {} s: wird nur hochgerechnet'
                 .format(inside.estimate(cells), INSIDE_LIMIT_S))
        elif inside.rate is not None:
            emit('    in PowerFactory etwa {:.0f} s je Lauf, zusammen etwa {:.0f} min'.format(
                inside.estimate(cells), RUNS * inside.estimate(cells) / 60.0))

        def outside():
            packed = pickle.dumps(data, pickle.HIGHEST_PROTOCOL)
            output, usage = own_process(script, ['--compare'], packed)
            return pickle.loads(output), usage

        owns, insides, splits, checks, split_checks = [], [], [], [], []
        for run in range(1, RUNS + 1):
            emit('    Lauf {} von {}, a) eigener Prozess: Werte übergeben, auswerten, Ergebnis zurückholen ...'
                 .format(run, RUNS))
            there = None        # free the last run first
            there, spent = timed_own(outside)
            owns.append(spent)
            emit('    a) fertig nach {:.1f} s'.format(spent['seconds']))
            same = ''
            if not estimated:
                emit('    Lauf {} von {}, b) PowerFactory wertet dieselben Werte aus ...'.format(run, RUNS))
                here, spent_here = timed(compare, data, Progress())
                checks.append(check(here, there))
                here = None
                same = yes(checks[-1])
                insides.append(spent_here)
                record(part, stage, cells, INSIDE_WAY, run, spent_here, same)
                emit('    b) fertig nach {:.1f} s'.format(spent_here['seconds']))
            record(part, stage, cells, OWN_WAY, run, spent, same)
            emit('    Lauf {} von {}, c) eigener Prozess in Blöcken zu {} Zeitschritten ...'.format(run, RUNS,
                                                                                                BLOCK_STEPS))
            split, spent_split = timed_own(compare_blocks, script, blocks(data))
            split_checks.append(check(there, split))
            split = None
            splits.append(spent_split)
            record(part, stage, cells, BLOCK_WAY, run, spent_split, yes(split_checks[-1]))
            emit('    c) fertig nach {:.1f} s'.format(spent_split['seconds']))
        if insides:
            inside.rate = statistics.median(run['seconds'] for run in insides) / max(1, cells)
        ways = [(INSIDE_WAY, insides, '')] if insides else []
        ways += [(OWN_WAY, owns, verdict_of(checks, INSIDE_WAY)),
                 (BLOCK_WAY, splits, verdict_of(split_checks, OWN_WAY))]
        found.append((stage, cells, ways, inside.estimate(cells)))
    everything = sum(len(reference[moment]) + sum(1 for key in scenario.get(moment, {}) if key not in reference[moment])
                     for moment in reference)
    table('Schritte', 'Werte/Seite', found)
    emit('  Vollständigkeit: {} von {} Wertepaaren eingeordnet'.format(sum(there[0].values()), everything))
    return there, owns


def measure_html(script, part, rows):
    emit('')
    emit('  HTML-Datei aus {} Überlasten, {} Läufe'.format(len(rows), RUNS))
    folder = tempfile.mkdtemp(prefix='oa_benchmark_')
    try:
        source, there, here = (os.path.join(folder, name) for name in ('findings.json', 'own.html', 'here.html'))

        def hand_over():
            with open(source, 'w', encoding='utf-8') as stream:
                stream.write(json.dumps(rows, ensure_ascii=False))      # json.dump never uses the fast C encoder

        def outside():      # as with n-1: handing the rows over counts
            writes.append(timed(hand_over)[1])
            return own_process(script, ['--html', source, there])

        owns, insides, writes, equal = [], [], [], 0
        for run in range(1, RUNS + 1):
            emit('    Lauf {} von {}: eigener Prozess, dann PowerFactory ...'.format(run, RUNS))
            _none, spent = timed_own(outside)
            _none, spent_here = timed(build_html, rows, here)
            with open(there, 'rb') as first, open(here, 'rb') as second:
                same = first.read() == second.read()
            equal += same
            owns.append(spent)
            insides.append(spent_here)
            record(part + ' HTML', len(rows), len(rows), 'PowerFactory', run, spent_here, 'ja' if same else 'nein')
            record(part + ' HTML, davon Übergabedatei schreiben', len(rows), len(rows), INSIDE_WAY, run, writes[-1])
            record(part + ' HTML', len(rows), len(rows), 'eigener Prozess', run, spent, 'ja' if same else 'nein')
        verdict = '{} ({} von {} Läufen, Byte für Byte)'.format(
            'Ergebnis gleich' if equal == RUNS else 'ERGEBNIS VERSCHIEDEN', equal, RUNS)
        table('Befunde', 'Daten', [(len(rows), '{:.0f} MB'.format(os.path.getsize(source) / 1e6),
                                    [(INSIDE_WAY, insides, ''), (OWN_WAY, owns, verdict)], None)])
        written = summary(writes)
        emit('{:>24}{}: davon Übergabedatei schreiben (in PowerFactory) Median {:.1f} s, min {:.1f} s, max {:.1f} s'
             .format('', OWN_WAY, written['median'], written['low'], written['high']))
    finally:
        shutil.rmtree(folder, ignore_errors=True)


def fingerprint(sides):
    """(Werte, davon mit Zahl, deren Summe): zwei Lesedurchgänge müssen dasselbe liefern."""
    count = used = 0
    total = 0.0
    for side in sides:
        for values in side.values():
            numbers = [value for value in values.values() if value is not None]
            count, used, total = count + len(values), used + len(numbers), total + sum(numbers)
    return count, used, total


@contextlib.contextmanager
def no_collection():
    """Beim Lesen entstehen Millionen Werte, von denen keiner aufzuräumen ist: der Sammler würde nur suchen."""
    collecting = gc.isenabled()
    gc.disable()
    try:
        yield
    finally:
        if collecting:
            gc.enable()


def announce(title, name, limit, total):
    emit('')
    emit('=== {}: {} gegen {}'.format(title, name[1], name[0]))
    if limit < total:
        emit('Nur die ersten {} von {} Zeitschritten: mehr passt nicht in den Speicher.'.format(limit, total))


def measure(script, part, name, read, first='kalt'):
    """Ein Paar RUNS-mal lesen, die Auswertung in Stufen messen und die HTML-Datei aus seinen Befunden. Zurück kommt
    (Ergebnis des eigenen Prozesses, Median Lesen + Auswerten am Stück) oder None, wenn nichts zu vergleichen ist."""
    sides, reads, marks = None, [], []
    for run in range(1, RUNS + 1):
        emit('  Lese die Auslastungen aus PowerFactory, Lauf {} von {} ...'.format(run, RUNS))
        sides = None        # one copy at a time
        with no_collection():
            sides, spent = timed(read)
        reads.append(spent)
        marks.append(fingerprint(sides))
        record(part + ' Lesen', len(sides[1]), marks[-1][0] // 2, 'PowerFactory', run, spent,
               'ja' if marks[-1] == marks[0] else 'nein')
    reference, scenario = sides
    cells, found = marks[0][0], summary(reads)
    later = [run['seconds'] for run in reads[1:]]
    emit('  Gelesen in PowerFactory: {} Werte. Das bleibt in jedem Fall dort.'.format(cells))
    emit('    alle Läufe: Median {:.1f} s, min {:.1f} s, max {:.1f} s, Streuung {:.1f} s'.format(
        found['median'], found['low'], found['high'], found['spread']))
    if later:
        emit('    1. Lauf ({}) {:.1f} s, Läufe 2 bis {} (warm) Median {:.1f} s'.format(first, found['first'], RUNS,
                                                                                  statistics.median(later)))
    emit('    CPU {:.1f} s, Kerne {:.1f}, RAM PowerFactory {}; alle Läufe dieselben Werte: {}'.format(
        found['cpu'], found['cores'], shown(found['ram']), 'ja' if len(set(marks)) == 1 else 'NEIN'))
    if not set(reference) & set(scenario):
        emit('Die beiden Ergebnisse haben keinen gemeinsamen Zeitschritt: nicht vergleichbar.')
        return None
    result, owns = measure_evaluation(script, part, reference, scenario)
    findings = result[2][:MAX_FINDINGS]
    emit('  Einordnung aller Werte: {}'.format(', '.join('{} {}'.format(status, count)
                                                       for status, count in sorted(result[0].items()))))
    if findings:
        measure_html(script, part, finding_rows(name[1], findings))
    else:
        emit('Keine Auslastung über {:.0f} %: kein HTML-Vergleich.'.format(LIMIT))
    return result, found['median'] + summary(owns)['median']


# ---------------------------------------------------------------- Datenzugriff
class Counted:
    """Ein PowerFactory-Objekt, dessen Zugriffe in `book` = {Name: [Anzahl, Sekunden]} gezählt und gestoppt werden."""

    def __init__(self, target, book):
        self._target, self._book = target, book

    def _note(self, name, began):
        entry = self._book.setdefault(name, [0, 0.0])
        entry[0] += 1
        entry[1] += time.perf_counter() - began

    def __getattr__(self, name):
        began = time.perf_counter()
        found = getattr(self._target, name)
        if not callable(found):
            self._note(name, began)
            return found

        def call(*arguments):
            plain = [argument._target if isinstance(argument, Counted) else argument for argument in arguments]
            began = time.perf_counter()
            returned = found(*plain)
            self._note(name, began)
            return wrapped(returned, self._book)
        return call


def wrapped(value, book):
    if value is None or isinstance(value, (bool, int, float, str, bytes)):
        return value
    if isinstance(value, (list, tuple)):
        return type(value)(wrapped(entry, book) for entry in value)
    return Counted(value, book)


def raw_columns(results, vector, most=None):
    """Die Auslastungsspalten der Ergebnisse, so wie sie gespeichert sind."""
    found = []
    for result in results:
        result.Load()
        try:
            rows = result.GetNumberOfRows()
            for column in list(loading_columns(result).values())[:most]:
                found.append(column_values(result, column, rows, vector))
        finally:
            result.Release()
    return found


def parse_export(path):
    """Die CSV-Datei des Exports als Spalten; Kopfzeilen (erstes Feld keine Zahl) fallen weg."""
    def number(text):
        try:
            return float(text.replace(',', '.'))
        except ValueError:
            return None

    with open(path, encoding='latin-1', newline='') as stream:
        rows = [[number(text) for text in row] for row in csv.reader(stream, delimiter=';')
                if row and number(row[0]) is not None]
    return [list(column) for column in zip(*rows)]


def matching(expected, exported):
    """(wie viele erwartete Spalten im Export vorkommen, größte Abweichung darin)"""
    found, worst = 0, 0.0
    for column in expected:
        for other in exported:
            if len(other) != len(column):
                continue
            gap = 0.0
            for one, two in zip(column, other):
                two = None if two is None else usable(two)
                if (one is None) != (two is None) or (one is not None and abs(one - two) > EXPORT_TOLERANCE):
                    break
                if one is not None:
                    gap = max(gap, abs(one - two))
            else:
                found, worst = found + 1, max(worst, gap)
                break
    return found, worst


def raw_lines(path, count=3):
    with open(path, encoding='latin-1') as stream:
        return [line.rstrip('\r\n') for _number, line in zip(range(count), stream)]


def profile_export(script, study_case, results, expected, part, used):
    """Der Ergebnisexport (ComRes) als CSV: exportieren, dann in PowerFactory und im eigenen Prozess einlesen. `used` =
    so viele Werte braucht die Auswertung davon; der Export schreibt immer alle Spalten."""
    folder = tempfile.mkdtemp(prefix='oa_benchmark_')
    command = None
    try:
        command = study_case.CreateObject('ComRes', EXPORT_NAME)
        paths = [os.path.join(folder, '{}.csv'.format(number)) for number in range(len(results))]

        def export():
            for result, path in zip(results, paths):
                for name, value in (('pResult', result), ('iopt_exp', 6), ('iopt_sep', 0), ('ciopt_head', 1),
                                    ('dec_Sep', ','), ('col_Sep', ';'), ('f_name', path)):
                    command.SetAttribute(name, value)
                if command.Execute() or not os.path.isfile(path):
                    raise RuntimeError('Execute hat keine Datei geschrieben')

        _none, exported = timed(export)
        record(part + ' ComRes-Export', len(results), used, 'PowerFactory', 1, exported)
        tables, parsed = timed(lambda: [parse_export(path) for path in paths])
        for path, found in zip(paths, tables):
            if not found:
                emit('  FEHLER ComRes-Export: {:.2f} s, {:.1f} MB geschrieben, aber keine Zeile beginnt mit einer '
                     'Zahl. Nichts eingelesen. Die ersten Zeilen (je höchstens 300 Zeichen):'.format(
                         exported['seconds'], os.path.getsize(path) / 1e6))
                for line in raw_lines(path):
                    emit('    ' + repr(line[:300]))
                return
        columns = [column for found in tables for column in found]
        _output, parsed_outside = timed(own_process, script, ['--parse', *paths])
        found, worst = matching(expected, columns)
        size = sum(os.path.getsize(path) for path in paths)
        written = sum(len(column) for column in columns)
        emit('  ComRes-Export (CSV): {} Execute, {:.2f} s, {:.1f} MB, {} Zahlen'.format(
            len(paths), exported['seconds'], size / 1e6, written))
        emit('    Einlesen und Umwandeln: in PowerFactory {:.2f} s, im eigenen Prozess {:.2f} s'.format(
            parsed['seconds'], parsed_outside['seconds']))
        emit('    Gebraucht werden davon {} Werte. Export und Einlesen im eigenen Prozess samt Start: {:.1f} s je '
             '1 Mio. gebrauchter Werte'.format(used, (exported['seconds'] + parsed_outside['seconds']) / max(1, used) * 1e6))
        emit('    {} von {} Spalten wiedergefunden, größte Abweichung {:g} (erlaubt {:g})'.format(
            found, len(expected), worst, EXPORT_TOLERANCE))
        record(part + ' ComRes einlesen', len(results), used, 'PowerFactory', 1, parsed)
        record(part + ' ComRes einlesen', len(results), used, 'eigener Prozess', 1, parsed_outside)
    except Exception as error:      # an export PowerFactory does not take this way must not end the benchmark
        emit('  ComRes-Export nicht möglich: {}: {}'.format(type(error).__name__, error))
    finally:
        if command is not None:
            command.Delete()
        shutil.rmtree(folder, ignore_errors=True)


def profile_ways(script, study_case, part, results, read, vector, most=None):
    """`read(Ergebnisse, IntVec oder None)` einmal Zelle für Zelle und einmal spaltenweise, dann der Export."""
    read(results, vector)       # warm up, so no way meets a cold cache
    emit('  {:<18}{:>10}{:>12}{:>16}{:>14}'.format('Weg', 'Aufrufe', 'gesamt', 'davon in API', 'je 1 Mio.'))
    ways, books, kept = [('Zelle für Zelle', None)], {}, []
    if vector is not None:
        ways.append(('ganze Spalte', vector))
    for name, buffer in ways:
        found, spent = timed(read, results, buffer)
        book = books[name] = {}
        _again, counted = timed(read, [Counted(result, book) for result in results],
                                None if buffer is None else Counted(buffer, book))
        values = sum(len(entry) for entry in (found.values() if isinstance(found, dict) else found))
        inside = sum(seconds for _count, seconds in book.values())
        emit('  {:<18}{:>10}{:>12}{:>16}{:>14}'.format(
            name, sum(count for count, _seconds in book.values()), '{:.2f} s'.format(spent['seconds']),
            '{:.0f} %'.format(100.0 * inside / counted['seconds'] if counted['seconds'] else 0.0),
            '{:.1f} s'.format(spent['seconds'] / max(1, values) * 1e6)))
        record(part + ' Zugriff ' + name, len(results), values, 'PowerFactory', 1, spent)
        kept.append(found)
    emit('  Werte gleich auf beiden Wegen: {}'.format('ja' if all(found == kept[0] for found in kept) else 'NEIN'))
    name, book = list(books.items())[-1]
    emit('  häufigste Aufrufe ({}):'.format(name))
    for call, (count, seconds) in sorted(book.items(), key=lambda item: -item[1][1])[:6]:
        emit('    {:<22}{:>9} x {:>10}'.format(call, count, '{:.2f} s'.format(seconds)))
    profile_export(script, study_case, results, raw_columns(results, vector, most), part, values)


def profile_access(script, study_case, sweeps, series, vector):
    emit('')
    emit('=== Datenzugriff: Aufrufe und Umwandlungskosten an einer Stichprobe')
    emit('"davon in API" = Anteil der Zeit in PowerFactory-Aufrufen, der Rest ist Python (Umwandeln, Ablegen).')
    if sweeps:
        parts = sweeps[sweep_pair(sweeps)[1]][1][:PROFILE_PARTS]
        emit('')
        emit('  n-1, Stichprobe {} Zeitpunkte'.format(len(parts)))
        profile_ways(script, study_case, 'n-1', parts,
                     lambda results, buffer: read_sweep(results, buffer, len(results)), vector)
    if series:
        name = series_pair(series)[1]
        emit('')
        emit('  Zeitreihe, Stichprobe {} Spalten mit je {} Zeilen'.format(
            min(PROFILE_COLUMNS, series[name][2]), series[name][1]))
        profile_ways(script, study_case, 'QDS', [series[name][0]],
                     lambda results, buffer: raw_columns(results, buffer, PROFILE_COLUMNS), vector, PROFILE_COLUMNS)


class Direct:
    """Durchgehend in Blöcken: lesen, übergeben, freigeben. Die Ergebnisse warten in Dateien auf den Vergleich mit dem
    ungeteilten Weg, sonst zählten sie bei dessen Arbeitsspeicher mit. Abgeleitete Klassen setzen `steps` (Schritte der
    Vergleichsseite) und liefern in read() die rohen Blöcke."""

    def __init__(self, script, part, child, ways, folder):
        self.script, self.part, self.child, self.folder = script, part, child, folder
        self.runs = {way: [] for way in ways}
        self.steps = self.cells = self.counted = 0
        self.reading, self.note = 0.0, ''

    def read(self, way):
        raise NotImplementedError

    def path(self, way, run):
        return os.path.join(self.folder, '{}_{}.pickle'.format(list(self.runs).index(way), run))

    def measure(self):
        emit('  Durchgehend in Blöcken zu {} Zeitschritten: lesen, übergeben, freigeben. PowerFactory belegt vorher {}.'
             .format(BLOCK_STEPS, shown(memory()[0])))
        for run in range(1, RUNS + 1):
            for way in self.runs:
                emit('    Lauf {} von {}, {} ...'.format(run, RUNS, way))
                self.counted, self.reading, self.note = 0, 0.0, ''
                result, spent = timed_own(compare_blocks, self.script, self.read(way), self.child)
                with open(self.path(way, run), 'wb') as stream:
                    pickle.dump(result, stream, pickle.HIGHEST_PROTOCOL)
                result = None
                self.runs[way].append(spent)
                self.cells = self.counted
                emit('    fertig nach {:.1f} s, davon {:.1f} s Lesen in PowerFactory{}; RAM PowerFactory {}, eigener '
                     'Prozess {}'.format(spent['seconds'], self.reading, self.note, shown(spent['ram']),
                                         shown(spent['child'])))

    def report(self, whole):
        """Läufe festhalten und zeigen; `whole` = was measure() liefert, None ohne ungeteiltes Ergebnis."""
        ways = []
        for way, runs in self.runs.items():
            checks = []
            for run, spent in enumerate(runs, 1):
                if whole:
                    with open(self.path(way, run), 'rb') as stream:     # written by measure() above
                        checks.append(check(whole[0], pickle.load(stream)))
                record(self.part + ' Lesen und Auswerten', self.steps, self.cells, way, run, spent,
                       yes(checks[-1]) if whole else '')
            if runs:
                ways.append((way, runs, verdict_of(checks, OWN_WAY)))
        if not ways:
            return
        emit('')
        emit('  {} durchgehend in Blöcken zu {} Zeitschritten, Zeiten samt Lesen'.format(self.part, BLOCK_STEPS))
        table('Schritte', 'Werte/Seite', [(self.steps, self.cells, ways, None)])
        if whole:
            emit('{:>24}zum Vergleich am Stück: Lesen und eigener Prozess zusammen {:.1f} s (Mediane)'.format(
                '', whole[1]))


class DirectSweep(Direct):
    """n-1: ein Block von Zeitpunkten nach dem anderen."""

    def __init__(self, script, parts, limit, vector, folder):
        super().__init__(script, 'n-1', '--compare-raw', (KNOWN_WAY, RAW_WAY), folder)
        self.vector = vector
        # the same selection as reading in one go: the last of equal times, only times the reference has
        self.sides = [{part.cnttime: part for part in side[:limit]} for side in parts]
        self.moments = sorted(self.sides[0])
        self.steps = len(self.moments)
        self.comparable = any(moment in self.sides[1] for moment in self.moments)

    def read_block(self, moments, find, progress):
        """Je Seite [read_part()]"""
        began, block = time.perf_counter(), ([], [])
        with no_collection():
            for side, raws in zip(self.sides, block):
                for moment in moments:
                    if moment in side:
                        raws.append(read_part(side[moment], self.vector, find))
                        progress()
        self.reading += time.perf_counter() - began
        self.counted += sum(len(outages) * len(columns) for _moment, outages, columns in block[0])
        return block

    def read(self, way):
        said, done = Progress(), [0, len(self.moments) + sum(moment in self.sides[1] for moment in self.moments)]
        find = KnownColumns() if way == KNOWN_WAY else loading_columns

        def progress():
            done[0] += 1
            said('Blockweise lesen und auswerten, Teilergebnisse', *done)

        for moments in chunks(self.moments):
            yield self.read_block(moments, find, progress)      # not kept here, or it would outlive the hand-over
        if way == KNOWN_WAY:
            self.note = ' (Spalten in {} von {} Teilergebnissen gesucht)'.format(find.searches, done[1])


class DirectSeries(Direct):
    """QDS: ganze Spalten lesen, in Blöcken von Zeitschritten übergeben."""

    comparable = True       # both start with step 0

    def __init__(self, script, sides, limit, vector, folder):
        """`sides` = [(Ergebnis, Zeitschritte, Spalten)]"""
        super().__init__(script, 'QDS', '--compare-raw-series', (RAW_WAY,), folder)
        self.sides, self.vector = sides, vector
        self.steps = min(sides[0][1], limit)

    def read(self, way):
        said, done = Progress(), [0, sum(columns for _result, _rows, columns in self.sides)]

        def progress():
            done[0] += 1
            said('Rohe Spalten lesen', *done)

        began = time.perf_counter()
        with no_collection():
            sides = [read_raw_series(result, self.vector, progress) for result, _rows, _columns in self.sides]
        self.reading = time.perf_counter() - began
        self.counted = self.steps * len(sides[0])
        for moments in chunks(range(self.steps)):       # steps only the scenario has are left out, as in one go
            ends = [max(moments.start, min(moments.stop, rows)) for _result, rows, _columns in self.sides]
            yield [(moments.start, end - moments.start,
                    {path: column[moments.start:end] for path, column in side.items()})
                   for side, end in zip(sides, ends)]


def measure_pair(script, direct, pair, read):
    """Erst durchgehend in Blöcken, solange PowerFactory noch nicht alle Werte hält, dann am Stück und in Stufen."""
    whole = None
    try:
        if direct.comparable:
            direct.measure()
        whole = measure(script, direct.part, pair, read, 'nach dem Blockweg')
    finally:
        direct.report(whole)


def sweep_pair(sweeps):
    return pick(sweeps, N1_PAIR, lambda name: len(sweeps[name][1]), sweep_partner)


def series_pair(series):
    return pick(series, QDS_PAIR, lambda name: series[name][1] * series[name][2], series_partner)


def run_n1(script, sweeps, vector, folder):
    pair = sweep_pair(sweeps)
    parts = [sweeps[name][1] for name in pair]
    first = parts[1][0]
    first.Load()
    try:
        cells = first.GetNumberOfRows() * len(loading_columns(first))
    finally:
        first.Release()
    total, limit = len(parts[1]), fitting_steps(cells)
    progress = Progress()
    announce('n-1-Ergebnisse', pair, min(limit, total), total)
    measure_pair(script, DirectSweep(script, parts, limit, vector, folder), pair,
                 lambda: [read_sweep(side, vector, limit, progress, 'Lesen {}'.format(name))
                          for name, side in zip(pair, parts)])


def run_qds(script, series, vector, folder):
    pair = series_pair(series)
    _result, total, columns = series[pair[1]]
    limit = fitting_steps(columns)
    progress = Progress()
    announce('QDS-Zeitreihen', pair, min(limit, total), total)
    measure_pair(script, DirectSeries(script, [series[name] for name in pair], limit, vector, folder), pair,
                 lambda: [read_series(series[name][0], vector, limit, progress, 'Lesen {}'.format(name))
                          for name in pair])


def wrong_settings():
    """Was an den Einstellungen oben nicht stimmt, je ein Satz."""
    def number(value, whole=False):
        return isinstance(value, int if whole else (int, float)) and not isinstance(value, bool)

    found = []
    if not isinstance(STAGES, (tuple, list)) or not all(number(stage, True) and stage > 0 for stage in STAGES):
        found.append('STAGES = {!r}: ganze Zahlen über 0 in Klammern, eine einzelne mit Komma: (24,)'.format(STAGES))
    for name in ('BLOCK_STEPS', 'RUNS', 'PROFILE_PARTS', 'PROFILE_COLUMNS', 'MAX_FINDINGS'):
        value = globals()[name]
        if not number(value, True) or value < 1:
            found.append('{} = {!r}: eine ganze Zahl ab 1'.format(name, value))
    for name in ('INSIDE_LIMIT_S', 'COMPARE_TOLERANCE', 'EXPORT_TOLERANCE'):
        value = globals()[name]
        if not number(value) or not value >= 0:
            found.append('{} = {!r}: eine Zahl ab 0'.format(name, value))
    if not number(PROGRESS_SECONDS) or not PROGRESS_SECONDS > 0:
        found.append('PROGRESS_SECONDS = {!r}: eine Zahl über 0'.format(PROGRESS_SECONDS))
    for name in ('N1_PAIR', 'QDS_PAIR'):
        value = globals()[name]
        if not isinstance(value, (tuple, list)) or len(value) != 2 or not all(isinstance(one, str) for one in value):
            found.append("{} = {!r}: zwei Namen in Klammern, leer: ('', '')".format(name, value))
    return found


def run():
    global APP, LOG_PATH, RUNS_PATH
    import powerfactory
    APP = powerfactory.GetApplication()
    wrong = wrong_settings()
    if wrong:
        emit('Einstellungen oben im Skript korrigieren, es wurde nichts gemessen:')
        for sentence in wrong:
            emit('  ' + sentence)
        return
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
    stamp = datetime.now().strftime('%Y%m%d_%H%M%S')
    LOG_PATH = os.path.join(target, 'benchmark_{}.txt'.format(stamp))
    RUNS_PATH = os.path.join(target, 'laeufe_{}.csv'.format(stamp))
    emit('BENCHMARK eigener Prozess, Python {}, {} Prozessoren'.format(sys.version.split()[0], os.cpu_count()))
    emit('{} Läufe je Messung; Vergleich der Wege: bitgleich erwartet, Zahlen höchstens {:g} verschieden. Für '
         'einen echten Kaltstart PowerFactory vorher neu starten.'.format(RUNS, COMPARE_TOLERANCE))
    emit('Ablauf: Ergebnisse suchen, durchgehend in Blöcken lesen und auswerten, dann alle Auslastungen lesen, in '
         'Stufen auf drei Wegen auswerten (eigener Prozess am Stück, PowerFactory, eigener Prozess in Blöcken), aus '
         'den Überlasten zweimal eine HTML-Datei schreiben. Gerechnet wird nichts neu am Netz.')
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
    if sweeps:      # a wrong name ends the script here, not after the first measurements
        sweep_pair(sweeps)
    if series:
        series_pair(series)
    folder = tempfile.mkdtemp(prefix='oa_benchmark_')
    vector = None
    try:
        vector = study_case.CreateObject('IntVec', BUFFER_NAME)
        if sweeps:
            os.mkdir(os.path.join(folder, 'n1'))
            run_n1(script, sweeps, vector, os.path.join(folder, 'n1'))
        if series:
            os.mkdir(os.path.join(folder, 'qds'))
            run_qds(script, series, vector, os.path.join(folder, 'qds'))
        if PROFILE:     # last: it would warm the cache for the measurements
            profile_access(script, study_case, sweeps, series, vector)
    finally:
        shutil.rmtree(folder, ignore_errors=True)
        if vector is not None:
            vector.Delete()
    emit('')
    emit('Fertig. * = nicht gemessen, sondern linear aus der letzten gemessenen Stufe hochgerechnet, weil ein Lauf '
         'länger als INSIDE_LIMIT_S gedauert hätte; dort fehlt der Vergleich mit PowerFactory, die Blockwege '
         'sind trotzdem mit dem eigenen Prozess am Stück verglichen.')
    emit('Protokoll: {}'.format(LOG_PATH))
    emit('Einzelne Läufe: {}'.format(RUNS_PATH))


ARGUMENTS = getattr(sys, 'argv', [])[1:]     # PowerFactory's Python may have none
if ARGUMENTS and ARGUMENTS[0] in CHILDREN:
    CHILDREN[ARGUMENTS[0]](*ARGUMENTS[1:])
    report_usage()
else:
    run()
