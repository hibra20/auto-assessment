"""Analyse recordings of Monitor-PowerFactory.ps1 / pf_benchmark.py and write an HTML report (standard library only).

    python perf_report.py RUN_FOLDER [RUN_FOLDER ...] [--bench bench.json ...] [--out report.html]

Several folders (for example 8 and 16 vCPUs) are compared; only comparable timings enter the scaling analysis.
Writes new files (.html, .json, .timings.csv) and never overwrites. Recordings, benchmark files and output must lie
inside an approved folder of policy.json next to this script. The HTML loads nothing from anywhere.
"""
import argparse
import csv
import html
import json
import math
import random
import secrets
import statistics
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import pf_benchmark as rules  # noqa: E402  (policy, path and file rules)

HIGH, MEDIUM, LOW = 'hoch', 'mittel', 'niedrig'
YES, NO, MAYBE, UNKNOWN = 'ja', 'nein', 'möglich', 'nicht beurteilbar'
MIN_PHASE_S, MIN_PHASE_SAMPLES = 10.0, 3
SMALL_MODEL_NODES = 5000           # below this a measurement is a function test, not a basis for buying hardware
PREDICT = (8, 16, 24, 32, 48)


# ---- reading ----------------------------------------------------------------
def number(text):
    try:
        value = float(text)
    except (TypeError, ValueError):
        return None
    return value if math.isfinite(value) else None


def read_csv(path):
    if not path.is_file():
        return []
    with open(path, newline='', encoding='utf-8-sig') as handle:
        return list(csv.DictReader(handle))


def read_json(path):
    path = Path(path)
    return json.loads(path.read_text(encoding='utf-8-sig')) if path.is_file() else {}


def load_run(folder):
    folder = Path(folder)

    def numbers(name, text=()):
        return [{k: (v if k in text else number(v)) for k, v in row.items()} for row in read_csv(folder / name)]

    return {'folder': folder, 'name': folder.name, 'samples': numbers('samples.csv'),
            'cores': numbers('cores.csv', ('cpu',)), 'vm': numbers('vm.csv', ('counter',)),
            'processes': numbers('processes.csv', ('name',)), 'markers': read_csv(folder / 'markers.csv'),
            'timings': read_csv(folder / 'timings.csv'),
            'system': read_json(folder / 'system.json'), 'pf': read_json(folder / 'pf.json')}


def phases(markers):
    """[(label, begin, end)] from begin/end markers; a begin without end is dropped."""
    open_at, found = {}, []
    for row in sorted(markers, key=lambda r: number(r.get('epoch')) or 0):
        key = (row.get('label'), row.get('source'))
        when = number(row.get('epoch'))
        if when is None:
            continue
        if row.get('event') == 'begin':
            open_at[key] = when
        elif row.get('event') == 'end' and key in open_at:
            found.append((row.get('label'), open_at.pop(key), when))
    return found


def phase_groups(run):
    """{label: [(begin, end)]}. Without markers: the stretches in which PowerFactory used more than half a core."""
    groups = {}
    for label, begin, end in phases(run['markers']):
        groups.setdefault(label, []).append((begin, end))
    if groups:
        return groups
    spans = []
    for s in run['samples']:
        if (s.get('pf_cores') or 0) > 0.5 and s.get('dt_s') and s.get('epoch'):
            begin = s['epoch'] - s['dt_s']
            if spans and begin - spans[-1][1] < 0.5:
                spans[-1] = (spans[-1][0], s['epoch'])
            else:
                spans.append((begin, s['epoch']))
    return {'automatisch erkannt': spans} if spans else {}


# ---- per phase --------------------------------------------------------------
def overlaps(samples, spans):
    """[(sample, seconds of its interval (epoch - dt, epoch] that lie inside the spans)]"""
    out = []
    for s in samples:
        if s.get('epoch') is None or not s.get('dt_s'):
            continue
        begin, end = s['epoch'] - s['dt_s'], s['epoch']
        inside = sum(max(0.0, min(end, b) - max(begin, a)) for a, b in spans)
        if inside > 0:
            out.append((s, inside))
    return out


def weighted(weights, key):
    found = [(s[key], w) for s, w in weights if s.get(key) is not None]
    total = sum(w for _, w in found)
    return sum(v * w for v, w in found) / total if total else None


def peak(weights, key):
    found = [s[key] for s, _ in weights if s.get(key) is not None]
    return max(found) if found else None


def correlation(weights, first, second):
    pairs = [(s[first], s[second]) for s, _ in weights if s.get(first) is not None and s.get(second) is not None]
    if len(pairs) < 6:
        return None
    x, y = zip(*pairs)
    mx, my = statistics.fmean(x), statistics.fmean(y)
    below = math.sqrt(sum((i - mx) ** 2 for i in x) * sum((j - my) ** 2 for j in y))
    return sum((i - mx) * (j - my) for i, j in pairs) / below if below else None


def logical_processors(run):
    computer = run['system'].get('computer') or {}
    found = computer.get('NumberOfLogicalProcessors') or run['system'].get('computer_logical') or run['pf'].get('logical')
    return int(found) if found else None


def phase_statistics(run, label, spans):
    weights = overlaps(run['samples'], spans)
    covered = sum(w for _, w in weights)
    cpu_parts = [s['pf_cpu_delta_s'] * w / s['dt_s'] for s, w in weights if s.get('pf_cpu_delta_s') is not None]
    cpu_time = sum(w for s, w in weights if s.get('pf_cpu_delta_s') is not None)
    allowed = [p['processors'] for p in run['processes'] if p.get('processors') and p.get('epoch')
               and any(a <= p['epoch'] <= b for a, b in spans)]
    stats = {'label': label, 'seconds': sum(b - a for a, b in spans), 'covered_s': covered, 'samples': len(weights),
             'processors': int(max(allowed)) if allowed else logical_processors(run),
             'cpu_seconds': sum(cpu_parts) if cpu_parts else None,
             'pf_cores': sum(cpu_parts) / cpu_time if cpu_time else None}
    for key in ('pf_busiest_thread_cores', 'pf_active_threads', 'cpu_total', 'queue', 'ctx_s', 'avail_mb', 'total_mb',
                'commit_mb', 'commit_limit_mb', 'pages_in_s', 'disk_busy_pct', 'disk_read_ms', 'disk_write_ms',
                'disk_queue', 'disk_read_bps', 'disk_write_bps', 'pf_io_read_bps', 'pf_private_mb', 'pf_ws_mb',
                'sample_ms'):
        stats[key] = weighted(weights, key)
    stats['pf_private_peak_mb'] = peak(weights, 'pf_private_mb')
    stats['disk_cpu_correlation'] = correlation(weights, 'pf_cores', 'disk_busy_pct')
    own = [s['monitor_cpu_delta_s'] * w / s['dt_s'] for s, w in weights if s.get('monitor_cpu_delta_s') is not None]
    stats['monitor_cores'] = sum(own) / covered if own and covered else None
    stats['performance_pct'] = None
    busy = [c['performance_pct'] for c in run['cores'] if c.get('performance_pct') is not None and (c.get('util') or 0) > 50
            and any(a <= (c.get('epoch') or 0) <= b for a, b in spans)]
    if busy:
        stats['performance_pct'] = statistics.median(busy)
    stats['vm'] = vm_statistics(run, spans, stats['processors'])
    return stats


def vm_statistics(run, spans, processors):
    """VMware guest counters inside the spans: stolen CPU share, ballooned and swapped memory; {} without them."""
    series = {}
    for row in run['vm']:
        if row.get('value') is not None and row.get('epoch') and any(a <= row['epoch'] <= b for a, b in spans):
            series.setdefault(row['counter'].split('.')[-1].lower(), []).append((row['epoch'], row['value']))
    out = {}
    for name, points in series.items():
        points.sort()
        if 'stolen' in name and len(points) > 1 and processors:
            seconds = points[-1][0] - points[0][0]
            if seconds > 0:
                out['stolen_share'] = max(0.0, points[-1][1] - points[0][1]) / (seconds * 1000.0 * processors)
        elif 'balloon' in name:
            out['ballooned_mb'] = max(v for _, v in points)
        elif 'swapped' in name:
            out['swapped_mb'] = max(v for _, v in points)
    return out


# ---- diagnosis --------------------------------------------------------------
def fmt(value, digits=1):
    return '-' if value is None else '{:,.{}f}'.format(value, digits)


def triad_saturates(bench, processors):
    """True when the memory throughput stops growing well below the processor count; None without data."""
    line = sorted((k['threads'], k['median']) for k in (bench or {}).get('kernels', []) if k.get('kernel') == 'triad')
    if len(line) < 3 or (processors and line[-1][0] < processors):
        return None
    return line[-1][1] < 1.15 * line[-2][1]


def diagnose(run, stats, bench=None):
    """One verdict per category for one phase: {category, status, confidence, evidence, meaning}."""
    found = []

    def add(category, status, confidence, evidence, meaning):
        found.append({'category': category, 'status': status, 'confidence': confidence, 'evidence': evidence,
                      'meaning': meaning})

    categories = ('Single-Core', 'Multi-Core', 'RAM', 'Speicherbandbreite', 'Datenträger', 'Software/Parallelisierung')
    if stats['samples'] < MIN_PHASE_SAMPLES or stats['covered_s'] < MIN_PHASE_S:
        for category in categories:
            add(category, UNKNOWN, '-', 'nur {:.0f} s mit {} Messwerten in dieser Phase'.format(
                stats['covered_s'], stats['samples']), 'Länger messen (kleineres -IntervalSeconds, mehr Wiederholungen).')
        return found
    n = stats['processors']
    cores, busiest = stats['pf_cores'], stats['pf_busiest_thread_cores']
    queue, system_cpu = stats['queue'], stats['cpu_total']
    latency = [v for v in (stats['disk_read_ms'], stats['disk_write_ms']) if v is not None]
    disk_known = stats['disk_busy_pct'] is not None or bool(latency) or stats['disk_queue'] is not None
    disk_high = disk_known and ((stats['disk_busy_pct'] or 0) > 80 or max(latency or [0]) > 20
                                or (stats['disk_queue'] or 0) > 2)
    paging = None if stats['pages_in_s'] is None else stats['pages_in_s'] > 100
    share = None if busiest is None or not cores else busiest / cores
    cpu_text = '{} effektive Kerne von {}, stärkster Thread {}, System-CPU {} %, Warteschlange {}'.format(
        fmt(cores, 2), n or '?', fmt(busiest, 2), fmt(system_cpu, 0), fmt(queue, 1))

    single = multi = False
    if cores is None or not n:
        for category in ('Single-Core', 'Multi-Core'):
            add(category, UNKNOWN, '-', 'keine PowerFactory-CPU-Zeit oder Prozessorzahl', 'Prozessname prüfen (-ProcessName).')
    else:
        if 0.7 <= cores <= 1.3 and share is None:
            add('Single-Core', MAYBE, LOW, cpu_text, 'Ohne Thread-Werte nicht sicher von verteilter Teillast zu trennen.')
            single = True
        elif 0.7 <= cores <= 1.3 and share >= 0.7:
            single = True
            add('Single-Core', YES, HIGH if queue is not None and queue < 2 else MEDIUM, cpu_text,
                'Ein Thread bestimmt die Dauer. Höhere Single-Core-Leistung hilft, mehr Kerne nicht.')
        else:
            add('Single-Core', NO, MEDIUM, cpu_text, '-')
        if n > 1 and cores >= 0.85 * n and (system_cpu is None or system_cpu >= 75):
            multi = True
            add('Multi-Core', YES, HIGH if system_cpu is not None and (queue or 0) >= 1 else MEDIUM, cpu_text,
                'Alle verfügbaren Prozessoren rechnen. Mehr Kerne können helfen; die Skalierungsreihe entscheidet.')
        else:
            add('Multi-Core', NO, MEDIUM, cpu_text, '-')

    total, available = stats['total_mb'], stats['avail_mb']
    commit, limit = stats['commit_mb'], stats['commit_limit_mb']
    if not total or available is None or paging is None:
        add('RAM', UNKNOWN, '-', 'Speicherzähler fehlen', '-')
    else:
        short = available < 0.1 * total
        tight = bool(commit and limit and commit > 0.9 * limit)
        evidence = 'frei {} von {} MB, Commit {} von {} MB, {} Seiten/s von der Platte, PowerFactory bis {} MB'.format(
            fmt(available, 0), fmt(total, 0), fmt(commit, 0), fmt(limit, 0), fmt(stats['pages_in_s'], 0),
            fmt(stats['pf_private_peak_mb'], 0))
        if short and paging:
            add('RAM', YES, HIGH, evidence, 'Der Arbeitsspeicher reicht nicht.')
        elif short or tight:
            add('RAM', MAYBE, MEDIUM, evidence, 'Knapp; bei größeren Rechnungen droht Paging.')
        else:
            add('RAM', NO, HIGH if not paging else MEDIUM, evidence, 'Mehr RAM beschleunigt diese Phase nicht.')

    saturates = triad_saturates(bench, n)
    if multi and saturates:
        add('Speicherbandbreite', MAYBE, LOW, 'alle Kerne rechnen; der synthetische Triad wächst am oberen Ende nicht mehr',
            'Nur ein Indiz: Windows-Zähler messen die genutzte Bandbreite nicht. Prüfen mit Skalierungsreihe.')
    else:
        add('Speicherbandbreite', UNKNOWN, '-', 'aus Windows-Zählern nicht messbar'
            + ('' if saturates is None else '; synthetischer Triad {}'.format('gesättigt' if saturates else 'wächst noch')),
            'Belegbar nur mit Hersteller-Werkzeugen auf der Hardware (z. B. AMD uProf) oder Host-Messung.')

    low_cpu = cores is not None and n and cores < 0.7 * n
    evidence = 'Auslastung {} %, Lesen {} ms, Schreiben {} ms, Warteschlange {}, Korrelation mit CPU {}'.format(
        fmt(stats['disk_busy_pct'], 0), fmt(stats['disk_read_ms']), fmt(stats['disk_write_ms']),
        fmt(stats['disk_queue']), fmt(stats['disk_cpu_correlation'], 2))
    if not disk_known:
        add('Datenträger', UNKNOWN, '-', 'Datenträgerzähler fehlen', '-')
    elif disk_high and low_cpu:
        add('Datenträger', YES, HIGH if (stats['disk_cpu_correlation'] or 0) < -0.5 else MEDIUM, evidence,
            'Die Rechnung wartet auf den Datenträger.')
    elif disk_high:
        add('Datenträger', MAYBE, LOW, evidence, 'Datenträger belastet, die CPU rechnet trotzdem.')
    else:
        add('Datenträger', NO, MEDIUM, evidence, '-')

    if cores is None or not n:
        add('Software/Parallelisierung', UNKNOWN, '-', 'keine PowerFactory-CPU-Zeit', '-')
    elif cores < 0.7 and not disk_high and paging is False:
        add('Software/Parallelisierung', YES, MEDIUM, cpu_text,
            'PowerFactory rechnet die meiste Zeit nicht und wartet weder auf Platte noch Paging: Datenbank, Netzwerk, '
            'Lizenz, Ausgabefenster oder Ergebnisschreiben prüfen.')
    elif 1.3 < cores < 0.85 * n:
        add('Software/Parallelisierung', YES, MEDIUM, cpu_text,
            'Nur ein Teil läuft parallel. Mehr Kerne bringen wahrscheinlich wenig.')
    elif single:
        add('Software/Parallelisierung', YES, MEDIUM, cpu_text,
            'Diese Phase läuft seriell. Prüfen, ob PowerFactory hierfür eine Parallelrechnung anbietet.')
    elif cores < 0.7:
        add('Software/Parallelisierung', UNKNOWN, '-', cpu_text, 'Platte oder Paging erklären die Wartezeit möglicherweise.')
    else:
        add('Software/Parallelisierung', NO, MEDIUM, cpu_text, '-')

    virtual = (run['system'].get('computer') or {}).get('HypervisorPresent')
    vm = stats['vm']
    if vm:
        stolen = vm.get('stolen_share')
        taken = (stolen or 0) > 0.05 or (vm.get('ballooned_mb') or 0) > 0 or (vm.get('swapped_mb') or 0) > 0
        add('Virtualisierung', YES if taken else NO, MEDIUM, 'VMware-Gastzähler: entzogene CPU-Zeit {}, '
            'Balloon {} MB, ausgelagert {} MB'.format('-' if stolen is None else '{:.1%}'.format(stolen),
                                                    fmt(vm.get('ballooned_mb'), 0), fmt(vm.get('swapped_mb'), 0)),
            'Host nimmt der VM Ressourcen: mit der IT klären.' if taken else '-')
    elif virtual:
        add('Virtualisierung', UNKNOWN, '-', 'Hypervisor vorhanden, keine Gastzähler',
            'CPU Ready, Überbuchung, Reservierung und NUMA-Zuteilung auf dem Host prüfen lassen.')
    elif virtual is None:
        add('Virtualisierung', UNKNOWN, '-', 'keine Systemangabe', '-')
    else:
        add('Virtualisierung', NO, MEDIUM, 'kein Hypervisor gemeldet', '-')

    performance = stats['performance_pct']
    if performance is None or virtual:
        add('CPU-Frequenz', UNKNOWN, '-', 'in einer VM nicht verlässlich' if virtual else 'keine Frequenzzähler', '-')
    else:
        add('CPU-Frequenz', YES if performance < 90 else NO, MEDIUM,
            'ausgelastete Prozessoren bei {:.0f} % der Nennfrequenz'.format(performance),
            'Energieprofil „Höchstleistung“ und Kühlung prüfen.' if performance < 90 else '-')
    return found


# ---- timings, comparability, scaling ----------------------------------------
def cpu_name(run):
    cpu = (run['system'].get('cpu') or [{}])[0] or {}
    return cpu.get('Name')


def powerfactory_version(run):
    return ', '.join(sorted({str(p.get('version')) for p in run['system'].get('powerfactory') or [] if p}))


def timing_rows(runs):
    """(usable rows, excluded rows with 'reason') of all runs together."""
    rows, excluded = [], []

    def drop(row, reason):
        excluded.append(dict(row, reason=reason))

    for run in runs:
        for raw in run['timings']:
            row = dict(raw, run=run['name'], cpu=cpu_name(run))
            for key in ('processors', 'repeat', 'init_s', 'calc_s', 'output_s', 'total_s', 'start_epoch', 'end_epoch'):
                row[key] = number(raw.get(key))
            row['processors'] = int(row['processors']) if row['processors'] else logical_processors(run)
            if row.get('status') not in ('ok', 'partial') or row['calc_s'] is None:
                drop(row, 'Status {}: {}'.format(row.get('status'), row.get('message') or ''))
            elif row.get('affinity_verified') == 'no':
                drop(row, 'Affinität weicht von der Angabe ab')
            elif row.get('kind') == 'affinity' and row.get('affinity_verified') != 'yes':
                drop(row, 'Affinität nicht nachgewiesen')
            elif row.get('equivalent') == 'no':
                drop(row, 'Ergebnisse weichen von der ersten Wiederholung ab')
            else:
                seen = [p['processors'] for p in run['processes'] if p.get('processors') and p.get('epoch')
                        and row['start_epoch'] is not None and row['start_epoch'] <= p['epoch'] <= row['end_epoch']]
                if row.get('kind') == 'affinity' and seen and max(seen) > row['processors']:
                    drop(row, 'Monitor sah einen PowerFactory-Prozess mit {:.0f} Prozessoren'.format(max(seen)))
                else:
                    rows.append(row)
    # Warm repetitions count; cold ones only where there is nothing else.
    warm = {(r['run'], r['calculation'], r['processors']) for r in rows if r.get('state') == 'warm'}
    for row in [r for r in rows if r.get('state') == 'cold' and (r['run'], r['calculation'], r['processors']) in warm]:
        rows.remove(row)
        drop(row, 'Kaltlauf')
    # One model, one set of settings, one CPU model, one PowerFactory version and the same results per calculation.
    # No result values are stored: runs are compared through the keyed fingerprint of each run's reference result.
    versions = {run['name']: powerfactory_version(run) for run in runs}
    for calculation in sorted({r['calculation'] for r in rows}):
        group = [r for r in rows if r['calculation'] == calculation]
        keys = [(r.get('signature'), r['cpu'], versions[r['run']]) for r in group]
        reference = max(keys, key=keys.count)
        prints = {}
        for row in group:
            if row.get('fingerprint') and row.get('equivalent') == 'yes':
                prints.setdefault(row['run'], row['fingerprint'])
        expected = next((prints[r['run']] for r, k in zip(group, keys) if k == reference and r['run'] in prints), None)
        for row, key in zip(group, keys):
            reason = None
            if key[0] != reference[0]:
                reason = 'anderes Netz oder andere Einstellungen'
            elif key[2] != reference[2]:
                reason = 'andere PowerFactory-Version ({})'.format(key[2])
            elif key[1] != reference[1]:
                reason = 'andere CPU ({})'.format(key[1])
            elif expected and prints.get(row['run'], expected) != expected:
                reason = 'Ergebnisgleichheit zwischen den Läufen nicht nachweisbar (Prüfsumme weicht ab)'
            if reason:
                rows.remove(row)
                drop(row, reason)
    return rows, excluded


def timing_statistics(rows):
    """One line per run, calculation, processor count and kind."""
    groups = {}
    for row in rows:
        groups.setdefault((row['run'], row['calculation'], row['processors'], row['kind']), []).append(row)
    out = []
    for (run, calculation, processors, kind), members in groups.items():
        times = [r['calc_s'] for r in members]

        def middle(column):
            found = [r[column] for r in members if r.get(column) is not None]
            return statistics.median(found) if found else None

        notes = []
        if any(r.get('status') == 'partial' for r in members):
            notes.append('teilweise nicht konvergiert')
        if any(r.get('converged') == 'unknown' for r in members):
            notes.append('Konvergenz nicht prüfbar')
        if any(r.get('equivalent') == 'unknown' for r in members):
            notes.append('Ergebnisgleichheit nicht geprüft')
        if all(r.get('state') == 'cold' for r in members):
            notes.append('nur Kaltlauf')
        out.append({'run': run, 'calculation': calculation, 'processors': processors, 'kind': kind, 'n': len(times),
                    'median_s': statistics.median(times), 'min_s': min(times), 'max_s': max(times),
                    'stdev_s': statistics.stdev(times) if len(times) > 1 else None, 'init_s': middle('init_s'),
                    'output_s': middle('output_s'), 'total_s': middle('total_s'), 'notes': ', '.join(notes)})
    return out


def least_squares(points):
    """(a, b) of T(n) = a + b / n."""
    x = [1.0 / n for n, _ in points]
    y = [t for _, t in points]
    mx, my = statistics.fmean(x), statistics.fmean(y)
    b = sum((i - mx) * (j - my) for i, j in zip(x, y)) / sum((i - mx) ** 2 for i in x)
    return my - b * mx, b


def amdahl(times):
    """Fit Amdahl's law to {processors: [seconds]}. Returns {'fit': ...} or {'rejected': reason}."""
    if len(times) < 3:
        return {'rejected': 'weniger als drei Prozessorzahlen: zwei Punkte passen immer, eine Güte gibt es nicht'}
    points = sorted((n, statistics.median(t)) for n, t in times.items())
    seconds = [t for _, t in points]
    if max(seconds) < 1.05 * min(seconds):
        return {'rejected': 'keine messbare Beschleunigung (Unterschiede unter 5 %)'}
    a, b = least_squares(points)
    if a + b <= 0 or not -0.05 <= a / (a + b) <= 1.05:
        return {'rejected': 'Messwerte folgen nicht dem Modell (serieller Anteil außerhalb 0 bis 100 %)'}
    mean = statistics.fmean(seconds)
    residual = [t - (a + b / n) for n, t in points]
    r2 = 1 - sum(r * r for r in residual) / sum((t - mean) ** 2 for t in seconds)
    worst = max(abs(r) / t for r, (_, t) in zip(residual, points))
    if r2 < 0.9 or worst > 0.10:
        return {'rejected': 'Modellgüte zu gering (R² {:.2f}, größte Abweichung {:.0%})'.format(r2, worst)}
    a = max(a, 0.0)
    b = max(b, 0.0)
    draw = random.Random(1)
    serial, predicted = [], {n: [] for n in PREDICT}
    for _ in range(1000):
        sample = [(n, statistics.median(draw.choices(t, k=len(t)))) for n, t in times.items()]
        x, y = least_squares(sample)
        x, y = max(x, 0.0), max(y, 0.0)
        if x + y > 0:
            serial.append(x / (x + y))
            for n in PREDICT:
                predicted[n].append(x + y / n)

    def band(values):
        values = sorted(values)
        return values[int(0.05 * (len(values) - 1))], values[int(0.95 * (len(values) - 1))]

    largest = max(times)
    return {'fit': {'serial': a / (a + b), 'serial_band': band(serial), 'r2': r2, 'worst_residual': worst,
                    'repetitions': min(len(t) for t in times.values()),
                    'predicted': {n: {'seconds': a + b / n, 'band': band(predicted[n]),
                                      'far': n > 2 * largest} for n in PREDICT}}}


def scaling(rows):
    """Per calculation and kind ('vcpu' or 'affinity'): measured speedup, efficiency and the model."""
    out = []
    for calculation, kind in sorted({(r['calculation'], r['kind']) for r in rows}):
        times = {}
        for r in rows:
            if r['calculation'] == calculation and r['kind'] == kind and r['processors']:
                times.setdefault(r['processors'], []).append(r['calc_s'])
        if len(times) < 2:
            continue
        points = sorted((n, statistics.median(t)) for n, t in times.items())
        base_n, base_t = points[0]
        measured = [{'processors': n, 'seconds': t, 'speedup': base_t / t, 'efficiency': base_t / t / (n / base_n),
                     'n': len(times[n])} for n, t in points]
        useful = points[0][0]
        for (_, before), (n, after) in zip(points, points[1:]):
            if after < 0.9 * before:
                useful = n
        out.append({'calculation': calculation, 'kind': kind, 'measured': measured, 'useful': useful,
                    'largest': points[-1][0], 'model': amdahl(times)})
    return out


# ---- hardware recommendation ------------------------------------------------
CPUS = [
    # name, cores, boost GHz, L3 MB, memory channels, class rank (price order), class. Manufacturer data.
    ('AMD Ryzen 7 9800X3D', 8, 5.2, 96, 2, 1, 'Desktop'),
    ('AMD Ryzen 9 9950X3D', 16, 5.7, 128, 2, 1, 'Desktop'),
    ('Intel Core Ultra 9 285K', 24, 5.7, 36, 2, 1, 'Desktop (8P+16E)'),
    ('AMD Threadripper 9960X', 24, 5.4, 128, 4, 2, 'HEDT'),
    ('AMD Threadripper 9970X', 32, 5.4, 128, 4, 2, 'HEDT'),
    ('AMD Threadripper PRO 9955WX', 16, 5.4, 64, 8, 3, 'Workstation'),
    ('AMD Threadripper PRO 9975WX', 32, 5.4, 128, 8, 3, 'Workstation'),
    ('AMD Threadripper PRO 9985WX', 64, 5.4, 256, 8, 3, 'Workstation'),
    ('AMD EPYC 9175F', 16, 5.0, 512, 12, 4, 'Server'),
    ('AMD EPYC 9475F', 48, 4.8, 256, 12, 4, 'Server'),
    ('AMD EPYC 9575F', 64, 5.0, 256, 12, 4, 'Server'),
]


def ram_step(gigabytes):
    return next((s for s in (32, 64, 96, 128, 192, 256, 384, 512, 768) if s >= gigabytes), 1024)


def recommend(runs, statistics_rows, scale, diagnoses):
    """Requirements and three configurations derived from the measurements, or what is missing for them."""
    nodes = max((run['pf'].get('elements', {}).get('ElmTerm') or 0 for run in runs), default=0)
    calculations = sorted({r['calculation'] for r in statistics_rows})
    # Per calculation the phases with the most processors; phases that only read results ('x:output') do not count.
    chosen, verdicts = {}, {}
    for label, items in diagnoses.items():
        name, _, limit = label.split(' | ')[-1].partition('@')
        if ':' in name or ':' in limit:
            continue
        size = int(limit) if limit.isdigit() else 10 ** 6
        if size >= chosen.get(name, 0):
            chosen[name] = size
            for item in items:
                if item['status'] != UNKNOWN or item['category'] not in verdicts.setdefault(name, {}):
                    verdicts.setdefault(name, {})[item['category']] = item['status']
    missing = []
    if nodes < SMALL_MODEL_NODES:
        missing.append('Messung mit dem großen Netz (gemessen: {} Knoten; ein kleines Netz passt in den '
                       'CPU-Cache und sagt nichts über das große)'.format(nodes or 'unbekannt'))
    if not calculations:
        missing.append('gültige Berechnungszeiten aus pf_benchmark.py')
    if not any(v.get('Single-Core') in (YES, NO, MAYBE) for v in verdicts.values()):
        missing.append('Monitor-Aufzeichnung mit ausreichend langen Berechnungsphasen')
    if missing:
        return {'possible': False, 'missing': missing}

    requirements, open_points = [], []
    serial = [c for c in calculations if verdicts.get(c, {}).get('Single-Core') in (YES, MAYBE)]
    parallel = [c for c in calculations if verdicts.get(c, {}).get('Multi-Core') == YES
                or any(s['calculation'] == c and s['measured'][-1]['speedup'] >= 1.5 for s in scale)]
    need = 8
    for c in parallel:
        series = sorted((s for s in scale if s['calculation'] == c), key=lambda s: s['kind'] != 'vcpu')
        if not series:
            open_points.append('{}: alle Kerne ausgelastet, aber keine Skalierungsreihe: die sinnvolle Kernzahl ist '
                               'offen (mindestens die heutige).'.format(c))
            need = max([need] + [r['processors'] for r in statistics_rows if r['calculation'] == c])
            continue
        best = series[0]
        need = max(need, best['useful'])
        requirements.append('{}: Zeitgewinn gemessen bis {} Prozessoren ({}){}.'.format(
            c, best['useful'], 'echte vCPU-Reihe' if best['kind'] == 'vcpu' else 'nur Affinitätsreihe',
            '; am Ende der Reihe noch steigend' if best['useful'] == best['largest'] else ''))
    for c in serial:
        requirements.append('{}: ein Thread begrenzt, Takt und Cache zählen.'.format(c))
    requirements.insert(0, 'Physische Kerne: mindestens {} (in einer VM je vCPU ein reservierter Kern).'.format(need))

    peaks = [run_peak for run_peak in (max((s.get('pf_private_mb') or 0 for s in run['samples']), default=0)
                                       for run in runs) if run_peak]
    ram = None
    if peaks:
        ram = ram_step((max(peaks) / 1024 + 8) * 1.3)
        if any(v.get('RAM') == YES for v in verdicts.values()):
            current = max(((run['system'].get('computer') or {}).get('TotalPhysicalMemory') or 0) / 2 ** 30 for run in runs)
            ram = max(ram, ram_step(current * 1.5))
        requirements.append('RAM: {} GB (gemessene Spitze PowerFactory {:.1f} GB, plus 8 GB System, plus 30 % Reserve).'
                            .format(ram, max(peaks) / 1024))
    else:
        open_points.append('Speicherbedarf von PowerFactory wurde nicht gemessen.')
    disk = {v.get('Datenträger') for v in verdicts.values()}
    if YES in disk:
        requirements.append('Datenträger: lokale NVMe-SSD (Warten auf den Datenträger gemessen).')
    elif disk <= {NO}:
        requirements.append('Datenträger: kein Engpass gemessen; eine vorhandene SSD genügt.')
    else:
        open_points.append('Datenträger nicht eindeutig beurteilbar.')
    bandwidth = any(v.get('Speicherbandbreite') == MAYBE for v in verdicts.values())
    channels = 4 if bandwidth else 2
    if bandwidth:
        requirements.append('Speicherkanäle: mindestens 4 (Indiz für Bandbreitengrenze, nicht belegt).')

    serial_first = len(serial) > len(parallel)
    fitting = [c for c in CPUS if c[1] >= need and c[4] >= channels]
    options = []
    if fitting:
        cheap = min(fitting, key=lambda c: (c[5], c[1], -c[2]))
        station = [c for c in fitting if c[5] in (2, 3)] or fitting
        engineering = min(station, key=lambda c: (-c[2], c[1], c[5]))
        big = [c for c in fitting if c[5] >= 3] or fitting
        maximum = (max(big, key=lambda c: (c[2], c[3] / c[1])) if serial_first
                   else max(big, key=lambda c: (c[1], c[4], c[2])))
        for title, cpu, memory in (('1. Preis-Leistung', cheap, ram),
                                   ('2. Engineering-Workstation', engineering, ram and ram_step(ram * 1.5)),
                                   ('3. Maximum', maximum, ram and ram_step(ram * 2))):
            options.append({'option': title, 'cpu': cpu[0], 'cores': cpu[1], 'boost_ghz': cpu[2], 'l3_mb': cpu[3],
                            'channels': cpu[4], 'class': cpu[6],
                            'ram_gb': memory or 'offen', 'storage': 'NVMe-SSD'})
    else:
        open_points.append('Keine CPU der Kandidatenliste erfüllt {} Kerne und {} Kanäle.'.format(need, channels))
    sure = bool(scale) and all(any(s['calculation'] == c and s['kind'] == 'vcpu' and 'fit' in s['model'] for s in scale)
                               for c in parallel)
    return {'possible': True, 'confidence': 'durch Skalierungsreihe gestützt' if sure and parallel else 'vorläufig',
            'requirements': requirements, 'options': options, 'open': open_points}


# ---- HTML -------------------------------------------------------------------
def esc(value):
    return html.escape(str(value))


def table(header, rows):
    return '<div class="scroll"><table><tr>{}</tr>{}</table></div>'.format(
        ''.join('<th>{}</th>'.format(esc(h)) for h in header),
        ''.join('<tr>{}</tr>'.format(''.join('<td>{}</td>'.format(esc(c)) for c in row)) for row in rows))


def chart(title, series, unit, xlabel='Sekunden', marks=()):
    """An SVG line chart of {name: [(x, y)]}; `marks` are x positions of begin/end markers."""
    points = [p for line in series.values() for p in line]
    if not points:
        return '<h3>{}</h3><p class="mut">nicht gemessen</p>'.format(esc(title))
    x0, x1 = min(x for x, _ in points), max(x for x, _ in points)
    top = max(y for _, y in points) or 1.0
    span = (x1 - x0) or 1.0

    def place(x, y):
        return '{:.1f},{:.1f}'.format(60 + 820 * (x - x0) / span, 190 - 170 * y / top)

    colours = ['#0b6bcb', '#c0392b', '#2e7d4f', '#9a6300', '#7a4fb0']
    out = ['<h3>{}</h3><svg viewBox="0 0 900 215"><line x1="60" y1="190" x2="880" y2="190" class="ax"/>'
           '<line x1="60" y1="20" x2="60" y2="190" class="ax"/>'
           '<text x="54" y="24" text-anchor="end">{:,.1f}</text><text x="54" y="193" text-anchor="end">0</text>'
           '<text x="60" y="208">{:,.0f}</text><text x="880" y="208" text-anchor="end">{:,.0f} {}</text>'.format(
               esc(title), top, x0, x1, esc(xlabel))]
    for mark in marks:
        if x0 <= mark <= x1:
            out.append('<line x1="{0:.1f}" y1="20" x2="{0:.1f}" y2="190" class="mk"/>'.format(
                60 + 820 * (mark - x0) / span))
    for index, (name, line) in enumerate(series.items()):
        colour = colours[index % len(colours)]
        out.append('<polyline fill="none" stroke="{}" stroke-width="1.6" points="{}"/>'.format(
            colour, ' '.join(place(x, y) for x, y in line)))
        for x, y in line if len(line) < 12 else ():
            px, py = place(x, y).split(',')
            out.append('<circle cx="{}" cy="{}" r="3" fill="{}"/>'.format(px, py, colour))
    out.append('</svg><p class="mut">{} · {}</p>'.format(esc(unit), ' &nbsp; '.join(
        '<span style="color:{}">■</span> {}'.format(colours[i % len(colours)], esc(n)) for i, n in enumerate(series))))
    return ''.join(out)


def heatmap(cores):
    """Logical processors x time; at most 600 columns, each the mean of its samples."""
    cores = [c for c in cores if c.get('epoch') is not None and c.get('util') is not None]
    if not cores:
        return '<p class="mut">nicht gemessen</p>'
    names = sorted({c['cpu'] for c in cores}, key=lambda n: [int(p) for p in n.split(':') if p.isdigit()])
    times = sorted({c['epoch'] for c in cores})
    width = min(600, len(times))
    column = {t: i * width // len(times) for i, t in enumerate(times)}
    cells = {}
    for c in cores:
        cells.setdefault((c['cpu'], column[c['epoch']]), []).append(c['util'])
    out = ['<svg viewBox="0 0 900 {}">'.format(14 * len(names) + 4)]
    for row, name in enumerate(names):
        out.append('<text x="54" y="{}" text-anchor="end">CPU {}</text>'.format(14 * row + 11, esc(name)))
        for x in range(width):
            found = cells.get((name, x))
            if found:
                out.append('<rect x="{:.2f}" y="{}" width="{:.2f}" height="13" fill="#0b6bcb" fill-opacity="{:.2f}"/>'.format(
                    60 + 820 * x / width, 14 * row + 1, 820 / width + 0.3, max(0.03, statistics.fmean(found) / 100)))
    return ''.join(out) + '</svg><p class="mut">dunkel = ausgelastet</p>'


def lines(samples, start, keys):
    out = {}
    for name, (key, factor) in keys.items():
        found = [(s['epoch'] - start, s[key] * factor) for s in samples
                 if s.get(key) is not None and s.get('epoch') is not None]
        if found:
            out[name] = found
    return out


def run_section(run, stats):
    samples = run['samples']
    start = samples[0]['epoch'] if samples else 0
    marks = [t - start for _, a, b in phases(run['markers']) for t in (a, b)]
    system = run['system']
    computer, cpu = system.get('computer') or {}, (system.get('cpu') or [{}])[0] or {}
    pf = run['pf']
    overview = [('CPU', cpu.get('Name')), ('logische Prozessoren', logical_processors(run)),
                ('Sockel / Kerne', '{} / {}'.format(computer.get('NumberOfProcessors'),
                                                   sum(c.get('NumberOfCores') or 0 for c in system.get('cpu') or []))),
                ('L2 / L3 (KB)', '{} / {}'.format(cpu.get('L2CacheSize'), cpu.get('L3CacheSize'))),
                ('Takt max (MHz)', cpu.get('MaxClockSpeed')),
                ('RAM (GB)', fmt((computer.get('TotalPhysicalMemory') or 0) / 2 ** 30)),
                ('Speichertakt', ', '.join(sorted({str(x.get('ConfiguredClockSpeed'))
                                                   for x in system.get('memory_modules') or [] if x})) or '-'),
                ('NUMA-Knoten', len(system.get('numa_nodes') or []) or '-'),
                ('Datenträger', ', '.join('{} ({})'.format(d.get('MediaType'), d.get('BusType'))
                                          for d in system.get('disks') or [] if d) or '-'),
                ('Energieprofil', system.get('power_plan') or '-'),
                ('Plattform', '{} {}'.format(computer.get('Manufacturer'), computer.get('Model'))),
                ('PowerFactory', powerfactory_version(run) or '-'),
                ('Projekt / Studienfall (Pseudonym)', '{} / {}'.format(pf.get('project'), pf.get('study_case'))),
                ('Elemente (gerundet)', pf.get('elements') or '-'),
                ('Worker konfiguriert / Benutzerprozesse', '{} / {}'.format(pf.get('workers_configured'),
                                                                          pf.get('user_processes')))]
    notes = ''.join('<li>{}</li>'.format(esc(n)) for n in system.get('notes') or [])
    settings = ''.join('<h4>{} · {}</h4>'.format(esc(name), esc(kind)) + table(['Einstellung', 'Wert'], sorted(values.items()))
                       for name, kinds in (pf.get('settings') or {}).items() for kind, values in kinds.items() if values)
    phase_rows = [(s['label'], fmt(s['seconds'], 0), s['samples'], s['processors'] or '-', fmt(s['cpu_seconds']),
                   fmt(s['pf_cores'], 2), fmt(s['pf_busiest_thread_cores'], 2), fmt(s['cpu_total'], 0),
                   fmt(s['pf_private_peak_mb'], 0), fmt(None if s['monitor_cores'] is None else 100 * s['monitor_cores']))
                  for s in stats]
    vm = {}
    for row in run['vm']:
        if row.get('value') is not None:
            vm.setdefault(row['counter'], []).append(row['value'])
    return ''.join([
        '<h2>Messung {}</h2>'.format(esc(run['name'])),
        table(['Phase', 'Dauer s', 'Messwerte', 'Prozessoren', 'CPU-Zeit s', 'Kerne', 'stärkster Thread', 'System-CPU %',
               'PF privat max MB', 'Monitor % eines Kerns'], phase_rows) if stats else '<p class="mut">keine Phasen</p>',
        '<details><summary>Systemübersicht</summary>', table(['Eigenschaft', 'Wert'], overview), '<ul>', notes,
        '</ul></details>',
        '<details><summary>Berechnungseinstellungen</summary>', settings or '<p class="mut">keine pf.json</p>', '</details>',
        '<details><summary>Gastzähler der Virtualisierung (vm.csv)</summary>',
        table(['Zähler', 'Median', 'min', 'max'], [(k, fmt(statistics.median(v)), fmt(min(v)), fmt(max(v)))
                                                  for k, v in sorted(vm.items())]) if vm else '<p class="mut">nicht gemessen</p>',
        '</details>',
        chart('PowerFactory: effektive Kerne', lines(samples, start, {'alle Threads': ('pf_cores', 1), 'stärkster Thread': ('pf_busiest_thread_cores', 1)}), 'Kerne', marks=marks),
        chart('CPU gesamt und Warteschlange', lines(samples, start, {'CPU %': ('cpu_total', 1), 'Warteschlange': ('queue', 1)}), '% / Anzahl', marks=marks),
        '<h3>Heatmap je logischem Prozessor</h3>', heatmap(run['cores']),
        chart('Arbeitsspeicher', lines(samples, start, {'PowerFactory Working Set': ('pf_ws_mb', 1), 'Private Bytes': ('pf_private_mb', 1), 'verfügbar': ('avail_mb', 1), 'Commit': ('commit_mb', 1)}), 'MB', marks=marks),
        chart('Paging', lines(samples, start, {'Seiten von Platte/s': ('pages_in_s', 1)}), 'Seiten/s', marks=marks),
        chart('Physischer Datenträger: Durchsatz', lines(samples, start, {'Lesen': ('disk_read_bps', 1 / 2 ** 20), 'Schreiben': ('disk_write_bps', 1 / 2 ** 20)}), 'MB/s', marks=marks),
        chart('Datenträger: Latenz und Auslastung', lines(samples, start, {'Lesen ms': ('disk_read_ms', 1), 'Schreiben ms': ('disk_write_ms', 1), 'Auslastung %': ('disk_busy_pct', 1)}), 'ms / %', marks=marks),
        chart('PowerFactory Prozess-I/O (Datei, Netzwerk, Cache - nicht die Platte)', lines(samples, start, {'Lesen': ('pf_io_read_bps', 1 / 2 ** 20), 'Schreiben': ('pf_io_write_bps', 1 / 2 ** 20)}), 'MB/s', marks=marks),
    ])


def bench_section(bench):
    out = ['<h2>Synthetische Benchmarks: {} (nachrangig, kein PowerFactory)</h2>'.format(esc(bench.get('label')))]
    environment = dict(bench.get('environment') or {}, **(bench.get('parameters') or {}))
    out.append('<details><summary>Laufzeitumgebung und Konfiguration</summary>'
               + table(['Eigenschaft', 'Wert'], sorted(environment.items())) + '</details>')
    kernels = bench.get('kernels', [])
    for mode, title in (('independent', 'Unabhängige Threads (Durchsatz der Maschine)'),
                        ('shared', 'Ein gemeinsames Sparse-System (paralleler Löser)')):
        chosen = [k for k in kernels if k.get('mode', 'independent') == mode]
        if not chosen:
            continue
        out.append('<h3>{}</h3>'.format(title))
        out.append(table(['Test', 'Threads', 'Median', 'Min', 'Max', 'Einheit'], [
            (k['kernel'], k['threads'], fmt(k['median'], 4), fmt(k['min'], 4), fmt(k['max'], 4), k['unit']) for k in chosen]))
        for kernel in sorted({k['kernel'] for k in chosen}):
            line = sorted((k['threads'], k['median']) for k in chosen if k['kernel'] == kernel)
            if mode == 'shared' and line[0][1]:
                line = [(n, line[0][1] / t) for n, t in line]
                out.append(chart(kernel + ': Speedup', {'gemessen': line}, 'Faktor gegen die kleinste Threadzahl', 'Threads'))
            else:
                out.append(chart(kernel, {kernel: line}, chosen[0]['unit'] if kernel != 'triad' else 'GB/s', 'Threads'))
        if mode == 'shared' and any(k.get('same_result') is False for k in chosen):
            out.append('<p class="warn">Der Löser lieferte mit verschiedenen Threadzahlen verschiedene Ergebnisse.</p>')
    if bench.get('skipped'):
        out.append(table(['Nicht gemessen', 'Threads', 'Grund'],
                         [(s['kernel'], s['threads'], s['reason']) for s in bench['skipped']]))
    out.append(table(['Datenmenge KB', 'Latenz ns'], [(x['kb'], fmt(x['ns'])) for x in bench.get('latency') or []]))
    if bench.get('disk'):
        out.append(table(['Datenträgertest', 'Wert'], [(k, v if isinstance(v, (str, bool)) else fmt(v, 2))
                                                      for k, v in bench['disk'].items()]))
    return ''.join(out)


def scaling_section(scale):
    body = ['<h2>Skalierung</h2>']
    if not scale:
        body.append('<p class="mut">Noch keine Reihe: dieselbe Berechnung mit mindestens zwei, für eine Prognose mit '
                    'mindestens drei Prozessorzahlen messen.</p>')
    for s in scale:
        affinity = s['kind'] == 'affinity'
        body.append('<h3>{} - {}</h3>'.format(esc(s['calculation']),
                                              'Affinitätsreihe' if affinity else 'vCPU-Reihe'))
        if affinity:
            body.append('<p class="warn">Affinität begrenzt Prozessoren innerhalb der bestehenden VM. Das ist keine '
                        'geänderte vCPU-Zuteilung und kein Nachweis dafür.</p>')
        body.append(table(['Prozessoren', 'Sekunden (gemessen)', 'n', 'Speedup', 'Effizienz'], [
            (p['processors'], fmt(p['seconds'], 4), p['n'], fmt(p['speedup'], 2), fmt(p['efficiency'], 2))
            for p in s['measured']]))
        body.append(chart('Speedup', {'gemessen': [(p['processors'], p['speedup']) for p in s['measured']],
                                     'ideal': [(p['processors'], p['processors'] / s['measured'][0]['processors'])
                                               for p in s['measured']]}, 'Faktor', 'Prozessoren'))
        body.append('<p>Letzter Schritt mit mindestens 10 % Zeitgewinn: <b>{}</b> Prozessoren.</p>'.format(s['useful']))
        if 'rejected' in s['model']:
            body.append('<p class="mut">Keine Amdahl-Prognose: {}.</p>'.format(esc(s['model']['rejected'])))
            continue
        fit = s['model']['fit']
        body.append('<p class="warn">Modellrechnung nach Amdahl, nicht gemessen: serieller Anteil {:.0%} (90-%-Bereich '
                    '{:.0%} bis {:.0%}), R² {:.3f}, {} Wiederholung(en) je Punkt.</p>'.format(
                        fit['serial'], fit['serial_band'][0], fit['serial_band'][1], fit['r2'], fit['repetitions']))
        if not affinity:
            body.append(table(['vCPUs', 'Prognose s', '90-%-Bereich s', 'Hinweis'], [
                (n, fmt(v['seconds'], 4), '{} bis {}'.format(fmt(v['band'][0], 4), fmt(v['band'][1], 4)),
                 'weit über die Messung hinaus, unbelastbar' if v['far'] else '')
                for n, v in fit['predicted'].items()]))
    return ''.join(body)


def recommendation_section(result):
    body = ['<h2>Hardwareempfehlung</h2>']
    if not result['possible']:
        body.append('<p class="warn">Aus diesen Messungen lässt sich keine Empfehlung ableiten. Es fehlt:</p><ul>{}</ul>'
                    .format(''.join('<li>{}</li>'.format(esc(m)) for m in result['missing'])))
        return ''.join(body)
    body.append('<p>Stand: <b>{}</b>. Die Anforderungen folgen aus den Messungen; die CPU-Daten sind Herstellerangaben '
                'ohne Preise (Reihenfolge Desktop, HEDT, Workstation, Server als grobe Preisordnung) und vor einem Kauf '
                'zu prüfen. Ein Zeitgewinn ist nicht zugesagt.</p>'.format(esc(result['confidence'])))
    body.append('<ul>{}</ul>'.format(''.join('<li>{}</li>'.format(esc(r)) for r in result['requirements'])))
    body.append(table(['Option', 'CPU', 'Kerne', 'Boost GHz', 'L3 MB', 'Kanäle', 'Klasse', 'RAM GB', 'Datenträger'],
                      [[o[k] for k in ('option', 'cpu', 'cores', 'boost_ghz', 'l3_mb', 'channels', 'class', 'ram_gb',
                                       'storage')] for o in result['options']]))
    if result['open']:
        body.append('<p>Offen:</p><ul>{}</ul>'.format(''.join('<li>{}</li>'.format(esc(o)) for o in result['open'])))
    return ''.join(body)


def checked_input(path, policy, folder=False):
    """An approved recording folder or benchmark file whose files are plain and not larger than the limit."""
    path = rules.approved_path(Path(path).absolute(), policy)
    if folder and not path.is_dir():
        raise rules.Refused('{} is not a folder.'.format(path.name))
    files = [p for p in path.iterdir() if p.suffix in ('.csv', '.json')] if folder else [path]
    for file in files:
        if rules.safe_file(file).stat().st_size > policy['max_output_mb'] * 2 ** 20:
            raise rules.Refused('{} is larger than the size limit.'.format(file.name))
    return path


def output_names(folder, out, policy):
    """(.html, .json, .timings.csv): approved, and none of them exists."""
    if out is None:
        out = folder / 'report_{}_{}.html'.format(datetime.now().strftime('%Y%m%d-%H%M%S'), secrets.token_hex(3))
    out = rules.approved_path(Path(out).absolute(), policy)
    names = (out, out.with_suffix('.json'), out.with_suffix('.timings.csv'))
    if out.suffix != '.html' or not out.parent.is_dir():
        raise rules.Refused('--out must be a .html file in an existing approved folder.')
    if any(name.exists() or name.is_symlink() for name in names):
        raise rules.Refused('The report files exist already; nothing is overwritten.')
    return names


def report(folders, bench_files=(), out=None):
    policy = rules.load_policy()
    folders = [checked_input(f, policy, folder=True) for f in folders]
    bench_files = [checked_input(f, policy) for f in bench_files]
    html_file, json_file, csv_file = output_names(folders[0], out, policy)
    runs = [load_run(f) for f in folders]
    benches = [read_json(f) for f in bench_files]
    rows, excluded = timing_rows(runs)
    times = timing_statistics(rows)
    scale = scaling(rows)
    diagnoses, sections, all_stats = {}, [], {}
    for run in runs:
        stats = [phase_statistics(run, label, spans) for label, spans in phase_groups(run).items()]
        for s in stats:
            key = s['label'] if len(runs) == 1 else '{} | {}'.format(run['name'], s['label'])
            diagnoses[key] = diagnose(run, s, benches[0] if benches else None)
        all_stats[run['name']] = stats
        sections.append(run_section(run, stats))
    advice = recommend(runs, times, scale, diagnoses)
    body = ['<h1>PowerFactory Performance-Report</h1><p class="mut">Gemessen, Modellrechnung und Vermutung sind '
            'getrennt gekennzeichnet. „nicht beurteilbar“ heißt: die Messdaten reichen nicht.</p>']
    body.append(recommendation_section(advice))
    body.append('<h2>Engpässe je Berechnung und Phase</h2>')
    if not diagnoses:
        body.append('<p class="mut">keine Berechnungsphasen aufgezeichnet</p>')
    for key, items in diagnoses.items():
        body.append('<h3>{}</h3>'.format(esc(key)))
        body.append(table(['Kategorie', 'Befund', 'Sicherheit', 'Messwerte', 'Bedeutung'], [
            (d['category'], d['status'], d['confidence'], d['evidence'], d['meaning']) for d in items]))
    if times:
        body.append('<h2>Berechnungszeiten in PowerFactory (gemessen, vergleichbare Läufe)</h2>' + table(
            ['Messung', 'Berechnung', 'Prozessoren', 'Art', 'n', 'Median s', 'Min s', 'Max s', 'Streuung s',
             'Initialisierung s', 'Ergebnis lesen s', 'Gesamt je Wiederholung s', 'Hinweise'],
            [(r['run'], r['calculation'], r['processors'], r['kind'], r['n'], fmt(r['median_s'], 4), fmt(r['min_s'], 4),
              fmt(r['max_s'], 4), fmt(r['stdev_s'], 4), fmt(r['init_s'], 4), fmt(r['output_s'], 4), fmt(r['total_s'], 1),
              r['notes']) for r in times]))
    if excluded:
        body.append('<h2>Nicht berücksichtigte Läufe</h2>' + table(
            ['Messung', 'Berechnung', 'Prozessoren', 'Wiederholung', 'Grund'],
            [(r['run'], r.get('calculation'), r['processors'], fmt(r['repeat'], 0), r['reason']) for r in excluded]))
    body.append(scaling_section(scale))
    body.extend(sections)
    body.extend(bench_section(bench) for bench in benches)
    style = ('body{font:14px/1.5 system-ui,sans-serif;max-width:1100px;margin:24px auto;padding:0 16px;color:#17212b}'
             '.scroll{overflow-x:auto}table{border-collapse:collapse;width:100%;margin:8px 0}'
             'th,td{border:1px solid #cfd7de;padding:4px 8px;text-align:left;vertical-align:top}'
             'svg{width:100%;height:auto}svg text{font-size:11px;fill:#5d6b78}.ax{stroke:#8795a1}'
             '.mk{stroke:#c0392b;stroke-dasharray:4 3}.mut{color:#5d6b78;font-size:12.5px}'
             '.warn{background:#fdf1da;padding:6px 10px;border-radius:6px}summary{cursor:pointer}')
    csp = "default-src 'none'; style-src 'unsafe-inline'"
    rules.write_new(html_file, '<!doctype html><html lang="de"><meta charset="utf-8">'
                    '<meta http-equiv="Content-Security-Policy" content="{}"><title>PowerFactory Performance</title>'
                    '<style>{}</style><body>{}</body></html>'.format(csp, style, ''.join(body)))
    rules.write_new(json_file, json.dumps(
        {'phases': all_stats, 'diagnoses': diagnoses, 'timings': times, 'excluded': excluded, 'scaling': scale,
         'recommendation': advice}, indent=2, default=str))
    with open(csv_file, 'x', newline='', encoding='utf-8') as handle:
        columns = ['run', 'calculation', 'processors', 'kind', 'n', 'median_s', 'min_s', 'max_s', 'stdev_s', 'init_s',
                   'output_s', 'total_s', 'notes']
        writer = csv.writer(handle)
        writer.writerow(columns)
        writer.writerows([rules.csv_value(row[c]) for c in columns] for row in times)
    return html_file


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('folders', nargs='+')
    parser.add_argument('--bench', nargs='*', default=[])
    parser.add_argument('--out')
    arguments = parser.parse_args()
    try:
        print(report(arguments.folders, arguments.bench, arguments.out))
    except rules.Refused as exc:
        sys.exit('Not done: {}'.format(exc))
