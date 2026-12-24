"""Analyse recordings of Monitor-PowerFactory.ps1 / pf_benchmark.py and write an HTML report (standard library only).

    python perf_report.py RUN_FOLDER [RUN_FOLDER ...] [--bench bench.json ...] [--out report.html]

Several folders (for example 8 and 16 vCPUs) are compared and fitted with Amdahl's law.
"""
import argparse
import csv
import html
import json
import statistics
from pathlib import Path

HIGH, MEDIUM, LOW = 'hoch', 'mittel', 'niedrig'


# ---- reading ----------------------------------------------------------------
def number(text):
    try:
        return float(text)
    except (TypeError, ValueError):
        return None


def read_csv(path):
    if not path.is_file():
        return []
    with open(path, newline='', encoding='utf-8-sig') as handle:
        return list(csv.DictReader(handle))


def read_json(path):
    return json.loads(path.read_text(encoding='utf-8-sig')) if path.is_file() else {}


def load_run(folder):
    folder = Path(folder)
    samples = [{k: number(v) for k, v in row.items()} for row in read_csv(folder / 'samples.csv')]
    cores = [dict(row, epoch=number(row['epoch']), util=number(row['util']), mhz=number(row.get('mhz')),
                  performance_pct=number(row.get('performance_pct'))) for row in read_csv(folder / 'cores.csv')]
    return {'folder': folder, 'name': folder.name, 'samples': samples, 'cores': cores,
            'markers': read_csv(folder / 'markers.csv'), 'timings': read_csv(folder / 'timings.csv'),
            'system': read_json(folder / 'system.json'), 'pf': read_json(folder / 'pf.json')}


def phases(markers):
    """[(label, begin, end)] from begin/end markers; a begin without end is dropped."""
    open_at, found = {}, []
    for row in markers:
        key = (row.get('label'), row.get('source'))
        when = number(row.get('epoch'))
        if row.get('event') == 'begin':
            open_at[key] = when
        elif row.get('event') == 'end' and key in open_at:
            found.append((row.get('label'), open_at.pop(key), when))
    return found


def calculating(run):
    """The samples of the calculation: inside the markers; without markers those with a busy PowerFactory."""
    spans = phases(run['markers'])
    if spans:
        # A sample describes the interval before it, so the one right after the end still belongs.
        return [s for s in run['samples'] if any(a + 0.5 <= s['epoch'] <= b + 0.5 for _, a, b in spans)], 'Marker'
    return [s for s in run['samples'] if (s.get('pf_cores') or 0) > 0.5], 'automatisch (PowerFactory > 0,5 Kerne)'


def values(samples, key):
    return [s[key] for s in samples if s.get(key) is not None]


def median(samples, key):
    found = values(samples, key)
    return statistics.median(found) if found else None


def highest(samples, key):
    found = values(samples, key)
    return max(found) if found else None


def average(samples, key):
    found = values(samples, key)
    return statistics.fmean(found) if found else None


def logical_processors(run):
    computer = run['system'].get('computer') or {}
    return computer.get('NumberOfLogicalProcessors') or run['system'].get('computer_logical') or run['pf'].get('logical')


def summarize(run):
    samples, how = calculating(run)
    keys = ('pf_cores', 'pf_busiest_thread_cores', 'pf_active_threads', 'pf_threads', 'cpu_total', 'queue', 'ctx_s',
            'pf_ws_mb', 'pf_private_mb', 'avail_mb', 'commit_mb', 'pages_in_s', 'pagefaults_s', 'disk_busy_pct',
            'disk_read_ms', 'disk_write_ms', 'disk_queue', 'pf_read_bps', 'pf_write_bps', 'sample_ms')
    spans = phases(run['markers'])
    seconds = sum(b - a for _, a, b in spans) if spans else (
        samples[-1]['epoch'] - samples[0]['epoch'] if len(samples) > 1 else None)
    cpu_seconds = None
    used = values(samples, 'pf_cores')
    if used and seconds:
        cpu_seconds = statistics.fmean(used) * seconds
    return {'run': run['name'], 'phase_source': how, 'samples': len(samples), 'duration_s': seconds,
            'start_epoch': spans[0][1] if spans else (samples[0]['epoch'] if samples else None),
            'end_epoch': spans[-1][2] if spans else (samples[-1]['epoch'] if samples else None),
            'cpu_seconds': cpu_seconds, 'logical': logical_processors(run),
            'median': {k: median(samples, k) for k in keys}, 'average': {k: average(samples, k) for k in keys},
            'max': {k: highest(samples, k) for k in keys}}


# ---- diagnosis --------------------------------------------------------------
def diagnose(run, summary, bench=None):
    """[(bottleneck, confidence, evidence, meaning)] from the samples of the calculation phase."""
    found = []

    def add(name, confidence, evidence, meaning):
        found.append({'name': name, 'confidence': confidence, 'evidence': evidence, 'meaning': meaning})

    if summary['samples'] < 10:
        add('Zu wenig Messwerte', HIGH, '{} Sekunden-Messwerte in der Berechnungsphase'.format(summary['samples']),
            'Für eine Diagnose braucht es mindestens 10, besser über 60. Kleine Netze (IEEE39) rechnen zu kurz.')
        return found
    n = summary['logical'] or 0
    m = summary['median']
    cores, busiest = m.get('pf_cores'), m.get('pf_busiest_thread_cores')
    samples, _ = calculating(run)
    total_ram = median(samples, 'total_mb')
    available, commit, limit = m.get('avail_mb'), m.get('commit_mb'), median(samples, 'commit_limit_mb')
    short_of_ram = total_ram and available is not None and available < 0.1 * total_ram
    paging = (m.get('pages_in_s') or 0) > 100
    if short_of_ram and paging:
        add('Memory Paging', HIGH, 'verfügbar {:.0f} MB von {:.0f} MB, {:.0f} Seiten/s von der Platte'.format(
            available, total_ram, m['pages_in_s']), 'Der Arbeitsspeicher reicht nicht; mehr RAM hilft direkt.')
    elif short_of_ram or (commit and limit and commit > 0.9 * limit):
        add('RAM-Kapazität', MEDIUM, 'verfügbar {:.0f} MB, Commit {:.0f} von {:.0f} MB'.format(
            available or 0, commit or 0, limit or 0), 'Knapp; bei größeren Rechnungen droht Paging.')
    elif paging:
        add('Hard Page Faults ohne RAM-Mangel', LOW, '{:.0f} Seiten/s bei {:.0f} MB frei'.format(m['pages_in_s'], available or 0),
            'Meist Dateizugriffe (Programm, Datenbank), kein RAM-Engpass.')
    else:
        add('RAM-Kapazität ausreichend', HIGH if total_ram else LOW,
            'PowerFactory bis {:.0f} MB, verfügbar im Median {:.0f} MB'.format(
                summary['max'].get('pf_private_mb') or 0, available or 0), 'Mehr RAM beschleunigt diese Rechnung nicht.')

    busy_disk = (m.get('disk_busy_pct') or 0) > 80 or (m.get('disk_read_ms') or 0) > 20 or (m.get('disk_write_ms') or 0) > 20
    if busy_disk and (cores is None or cores < 0.7 * max(n, 1)):
        add('Datenträger', MEDIUM, 'Auslastung {:.0f} %, Lesen {:.1f} ms, Schreiben {:.1f} ms'.format(
            m.get('disk_busy_pct') or 0, m.get('disk_read_ms') or 0, m.get('disk_write_ms') or 0),
            'Die Rechnung wartet auf den Datenträger.')

    if cores is None:
        add('PowerFactory nicht gemessen', HIGH, 'keine Prozesswerte', 'Prozessname prüfen (-ProcessName).')
        return found
    evidence = '{:.2f} effektive Kerne von {} (Median), stärkster Thread {}, System-CPU {} %'.format(
        cores, n, '-' if busiest is None else '{:.2f}'.format(busiest),
        '-' if m.get('cpu_total') is None else '{:.0f}'.format(m['cpu_total']))
    if cores < 0.7:
        add('Software-, Solver- oder Wartezeit', MEDIUM, evidence,
            'PowerFactory rechnet die meiste Zeit nicht: Warten auf Datenbank, Netzwerk, Lizenz oder Ausgabe.')
    elif cores <= 1.3:
        share = None if busiest is None else busiest / cores
        add('Single-Core-Limit', HIGH if share is not None and share >= 0.7 else MEDIUM, evidence,
            'Ein Thread bestimmt die Dauer. Mehr Kerne helfen nicht; höhere Single-Core-Leistung hilft.')
    elif n and cores >= 0.85 * n:
        add('Multi-Core-Limit', HIGH if (m.get('queue') or 0) >= 1 else MEDIUM,
            evidence + ', Warteschlange {:.0f}'.format(m.get('queue') or 0),
            'Alle verfügbaren Prozessoren rechnen. Mehr vCPUs können helfen (mit Skalierungsreihe prüfen).')
    else:
        add('Begrenzte Parallelisierung', MEDIUM, evidence,
            'Ein Teil läuft parallel, der Rest seriell. Zusätzliche Kerne bringen wahrscheinlich wenig.')

    virtual = (run['system'].get('computer') or {}).get('HypervisorPresent')
    performance = [c['performance_pct'] for c in run['cores'] if c['performance_pct'] is not None and (c['util'] or 0) > 50]
    if performance and statistics.median(performance) < 90:
        add('CPU-Frequenz / Throttling', LOW if virtual else MEDIUM,
            'ausgelastete Prozessoren bei {:.0f} % der Nennfrequenz'.format(statistics.median(performance)),
            'Energieprofil „Höchstleistung“ und Kühlung prüfen' + (' (in der VM nur ein Hinweis).' if virtual else '.'))
    if virtual:
        add('Virtualisierung nicht ausschließbar', LOW, 'Hypervisor vorhanden',
            'Vom Host entzogene CPU-Zeit ist im Gast nicht sicher messbar. Auf dem Host CPU Ready prüfen lassen '
            '(VMware: Ready über 5 % je vCPU ist auffällig) und vCPU-Reservierung, Sockel/NUMA und Überbuchung erfragen.')
    if len(run['system'].get('numa_nodes') or []) > 1:
        add('NUMA möglich', LOW, '{} NUMA-Knoten'.format(len(run['system']['numa_nodes'])),
            'Speicherzugriffe über Knotengrenzen können bremsen; aus Zählern allein nicht belegbar.')
    if bench:
        triad = sorted((k['threads'], k['median']) for k in bench.get('kernels', []) if k['kernel'] == 'triad')
        if len(triad) > 1 and triad[-1][1] < 0.6 * triad[-1][0] / triad[0][0] * triad[0][1] and cores > 1.3:
            add('Speicherbandbreite möglich', LOW, 'Triad {:.1f} GB/s bei 1, {:.1f} GB/s bei {} Threads'.format(
                triad[0][1], triad[-1][1], triad[-1][0]),
                'Die Bandbreite wächst nicht mit den Kernen; ob PowerFactory das spürt, zeigt nur die Skalierungsreihe.')
    return found


# ---- timings and scaling ----------------------------------------------------
def timing_statistics(run):
    """One row per calculation and processor count of one recording."""
    groups = {}
    for row in run['timings']:
        count = int(number(row.get('affinity')) or 0)
        key = (row['calculation'], count or logical_processors(run), 'Affinität' if count else 'vCPU')
        groups.setdefault(key, []).append(row)
    out = []
    for (calculation, processors, kind), rows in groups.items():
        times = [number(r['calc_s']) for r in rows if number(r['calc_s']) is not None]
        if not times:
            continue

        def middle(column):
            found = [number(r.get(column)) for r in rows if number(r.get(column)) is not None]
            return statistics.median(found) if found else None

        out.append({'run': run['name'], 'calculation': calculation, 'processors': processors, 'kind': kind,
                    'n': len(times), 'median_s': statistics.median(times), 'min_s': min(times), 'max_s': max(times),
                    'stdev_s': statistics.stdev(times) if len(times) > 1 else 0.0,
                    'init_s': middle('init_s'), 'output_s': middle('output_s')})
    return out


def amdahl(points):
    """Fit T(n) = a + b/n to [(processors, seconds)]; (serial fraction, T1) or None with fewer than two counts."""
    if len({n for n, _ in points}) < 2:
        return None
    x = [1.0 / n for n, _ in points]
    y = [t for _, t in points]
    mx, my = statistics.fmean(x), statistics.fmean(y)
    b = sum((i - mx) * (j - my) for i, j in zip(x, y)) / sum((i - mx) ** 2 for i in x)
    a = my - b * mx
    a, b = max(a, 0.0), max(b, 0.0)
    if a + b <= 0:
        return None
    return a / (a + b), a + b


def scaling(rows):
    """Per calculation and kind (vCPU or affinity): measured speedup and efficiency against the smallest count."""
    out = []
    for calculation, kind in sorted({(r['calculation'], r['kind']) for r in rows}):
        points = {}
        for r in rows:
            if r['calculation'] == calculation and r['kind'] == kind:
                points.setdefault(r['processors'], []).append(r['median_s'])
        points = sorted((n, statistics.median(t)) for n, t in points.items() if n)
        if len(points) < 2:
            continue
        base_n, base_t = points[0]
        measured = [{'processors': n, 'seconds': t, 'speedup': base_t / t, 'efficiency': base_t / t / (n / base_n)}
                    for n, t in points]
        fit = amdahl(points)
        model = None
        if fit:
            serial, one = fit
            model = {'serial_fraction': serial, 'parallel_degree': 1.0 - serial,
                     'predicted': {n: one * (serial + (1 - serial) / n) for n in (8, 16, 24, 32, 48)}}
        # The last count that still brought at least 10 % is the sensible one.
        useful = points[0][0]
        for (_, before), (n, after) in zip(points, points[1:]):
            if after < 0.9 * before:
                useful = n
        out.append({'calculation': calculation, 'kind': kind, 'measured': measured, 'amdahl': model, 'useful': useful})
    return out


def settings_differ(runs):
    seen = {}
    for run in runs:
        for calculation, settings in run['pf'].get('settings', {}).items():
            seen.setdefault(calculation, {})[json.dumps(settings, sort_keys=True)] = run['name']
    return sorted(name for name, variants in seen.items() if len(variants) > 1)


# ---- hardware recommendations (manufacturer data, not measured here) ---------
CPUS = [
    # name, cores, base GHz, boost GHz, L3 MB, memory channels, class
    ('AMD EPYC 9475F (heute)', 48, 3.65, 4.8, 256, 12, 'Server'),
    ('AMD EPYC 9175F', 16, 4.2, 5.0, 512, 12, 'Server'),
    ('AMD EPYC 9575F', 64, 3.3, 5.0, 256, 12, 'Server'),
    ('AMD Ryzen 9 9950X3D', 16, 4.3, 5.7, 128, 2, 'Desktop'),
    ('AMD Threadripper 9960X', 24, 4.2, 5.4, 128, 4, 'HEDT'),
    ('AMD Threadripper PRO 9975WX', 32, 4.0, 5.4, 128, 8, 'Workstation'),
    ('Intel Core Ultra 9 285K', 24, 3.7, 5.7, 36, 2, 'Desktop (8P+16E)'),
    ('Intel Xeon 600 (Workstation)', None, None, None, None, None, 'Daten beim Hersteller prüfen'),
]
RECOMMENDATIONS = [
    ('1. Preis-Leistung', 'Ryzen 9 9950X3D, 128 GB DDR5, NVMe-SSD, physisch (ohne VM)',
     'Hoher Takt und großer Cache; 16 Kerne. Sinnvoll, wenn die Messung Single-Core-Limit oder wenig Parallelität zeigt. '
     'Nur 2 Speicherkanäle; 128 GB laufen je nach Board mit reduziertem Speichertakt.'),
    ('2. Engineering-Workstation', 'Threadripper PRO 9975WX (oder TR 9960X), 256 GB ECC DDR5, NVMe-SSD',
     'Hoher Takt, 8 (bzw. 4) Speicherkanäle, Reserve für parallele Ausfallrechnungen.'),
    ('3. Maximum', 'EPYC 9575F bzw. 9175F je nach Parallelität, alle 12 Kanäle bestückt, ohne Überbuchung',
     '9175F: viel Cache und Takt je Kern (wenig Parallelität). 9575F: viele schnelle Kerne (viele Ausfallfälle).'),
]


# ---- HTML -------------------------------------------------------------------
def esc(value):
    return html.escape(str(value))


def fmt(value, digits=1):
    return '-' if value is None else '{:,.{}f}'.format(value, digits)


def table(header, rows):
    return '<table><tr>{}</tr>{}</table>'.format(
        ''.join('<th>{}</th>'.format(esc(h)) for h in header),
        ''.join('<tr>{}</tr>'.format(''.join('<td>{}</td>'.format(esc(c)) for c in row)) for row in rows))


def chart(title, series, unit, xlabel='Sekunden', marks=()):
    """An SVG line chart of {name: [(x, y)]}; `marks` are x positions of begin/end markers."""
    points = [p for line in series.values() for p in line]
    if not points:
        return '<h3>{}</h3><p class="mut">keine Messwerte</p>'.format(esc(title))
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
            x = 60 + 820 * (mark - x0) / span
            out.append('<line x1="{0:.1f}" y1="20" x2="{0:.1f}" y2="190" class="mk"/>'.format(x))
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
    if not cores:
        return '<p class="mut">keine Messwerte je Prozessor</p>'
    names = sorted({c['cpu'] for c in cores}, key=lambda n: [int(p) for p in n.split(':') if p.isdigit()])
    times = sorted({c['epoch'] for c in cores})
    width = min(600, len(times))
    column = {t: i * width // len(times) for i, t in enumerate(times)}
    cells = {}
    for c in cores:
        if c['util'] is not None:
            cells.setdefault((c['cpu'], column[c['epoch']]), []).append(c['util'])
    out = ['<svg viewBox="0 0 900 {}">'.format(14 * len(names) + 4)]
    for row, name in enumerate(names):
        out.append('<text x="54" y="{}" text-anchor="end">CPU {}</text>'.format(14 * row + 11, esc(name)))
        for x in range(width):
            found = cells.get((name, x))
            if found:
                out.append('<rect x="{:.2f}" y="{}" width="{:.2f}" height="13" fill="#0b6bcb" fill-opacity="{:.2f}"/>'.format(
                    60 + 820 * x / width, 14 * row + 1, 820 / width + 0.3, max(0.03, statistics.fmean(found) / 100)))
    return ''.join(out) + '</svg><p class="mut">dunkel = ausgelastet. Wandert die Last zwischen den Zeilen, ist es ein wandernder Thread.</p>'


def lines(samples, start, **keys):
    return {name: [(s['epoch'] - start, s[key] * factor) for s in samples if s.get(key) is not None]
            for name, (key, factor) in keys.items() if any(s.get(key) is not None for s in samples)}


def run_section(run, summary, diagnoses):
    samples = run['samples']
    start = samples[0]['epoch'] if samples else 0
    marks = [t - start for _, a, b in phases(run['markers']) for t in (a, b)]
    system, m = run['system'], summary['median']
    computer, cpu = system.get('computer') or {}, (system.get('cpu') or [{}])[0]
    overview = [('CPU', cpu.get('Name')), ('logische Prozessoren', summary['logical']),
                ('Sockel / Kerne', '{} / {}'.format(computer.get('NumberOfProcessors'),
                                                   sum(c.get('NumberOfCores') or 0 for c in system.get('cpu') or []))),
                ('L2 / L3 (KB)', '{} / {}'.format(cpu.get('L2CacheSize'), cpu.get('L3CacheSize'))),
                ('Takt max (MHz)', cpu.get('MaxClockSpeed')),
                ('RAM (GB)', fmt((computer.get('TotalPhysicalMemory') or 0) / 2 ** 30)),
                ('Speichertakt', ', '.join(sorted({str(x.get('ConfiguredClockSpeed')) for x in system.get('memory_modules') or []})) or '-'),
                ('NUMA-Knoten', len(system.get('numa_nodes') or []) or '-'),
                ('Auslagerungsdatei', ', '.join('{} {} MB'.format(p.get('Name'), p.get('AllocatedBaseSize')) for p in system.get('pagefile') or []) or '-'),
                ('Datenträger', ', '.join('{} ({})'.format(d.get('FriendlyName'), d.get('MediaType')) for d in system.get('disks') or []) or '-'),
                ('Energieprofil', system.get('power_plan') or '-'),
                ('Plattform', '{} {}'.format(computer.get('Manufacturer'), computer.get('Model'))),
                ('PowerFactory', ', '.join(sorted({str(p.get('version')) for p in system.get('powerfactory') or []})) or '-'),
                ('Projekt', '{} / {} {}'.format(run['pf'].get('project'), run['pf'].get('study_case'), run['pf'].get('elements') or ''))]
    notes = ''.join('<li>{}</li>'.format(esc(n)) for n in system.get('notes') or [])
    key_figures = [('Berechnungsdauer (s)', fmt(summary['duration_s'])), ('CPU-Zeit (s)', fmt(summary['cpu_seconds'])),
                   ('effektive Kerne Median / max', '{} / {}'.format(fmt(m['pf_cores'], 2), fmt(summary['max']['pf_cores'], 2))),
                   ('System-CPU % Mittel / max', '{} / {}'.format(fmt(summary['average']['cpu_total']), fmt(summary['max']['cpu_total']))),
                   ('PowerFactory RAM MB Mittel / max', '{} / {}'.format(fmt(summary['average']['pf_ws_mb'], 0), fmt(summary['max']['pf_ws_mb'], 0))),
                   ('Phasen aus', summary['phase_source']), ('Messaufwand je Sample (ms)', fmt(m['sample_ms'], 0))]
    return ''.join([
        '<h2>Messung {}</h2>'.format(esc(run['name'])),
        table(['Kennzahl', 'Wert'], key_figures),
        '<h3>Diagnose</h3>', table(['Befund', 'Sicherheit', 'Messwerte', 'Bedeutung'],
                                   [(d['name'], d['confidence'], d['evidence'], d['meaning']) for d in diagnoses]),
        '<details><summary>Systemübersicht</summary>', table(['Eigenschaft', 'Wert'], overview), '<ul>', notes, '</ul></details>',
        chart('PowerFactory: effektive Kerne', lines(samples, start, **{'alle Threads': ('pf_cores', 1), 'stärkster Thread': ('pf_busiest_thread_cores', 1)}), 'Kerne', marks=marks),
        chart('CPU gesamt und Warteschlange', lines(samples, start, **{'CPU %': ('cpu_total', 1), 'Warteschlange': ('queue', 1)}), '% / Anzahl', marks=marks),
        '<h3>Heatmap je logischem Prozessor</h3>', heatmap(run['cores']),
        chart('Arbeitsspeicher', lines(samples, start, **{'PowerFactory Working Set': ('pf_ws_mb', 1), 'Private Bytes': ('pf_private_mb', 1), 'verfügbar': ('avail_mb', 1), 'Commit': ('commit_mb', 1)}), 'MB', marks=marks),
        chart('Paging', lines(samples, start, **{'Seiten von Platte/s': ('pages_in_s', 1)}), 'Seiten/s', marks=marks),
        chart('Datenträger: Durchsatz', lines(samples, start, **{'Lesen': ('disk_read_bps', 1 / 2 ** 20), 'Schreiben': ('disk_write_bps', 1 / 2 ** 20), 'PowerFactory Lesen': ('pf_read_bps', 1 / 2 ** 20)}), 'MB/s', marks=marks),
        chart('Datenträger: IOPS', lines(samples, start, **{'Lesen': ('disk_reads_s', 1), 'Schreiben': ('disk_writes_s', 1)}), 'IOPS', marks=marks),
        chart('Datenträger: Latenz und Auslastung', lines(samples, start, **{'Lesen ms': ('disk_read_ms', 1), 'Schreiben ms': ('disk_write_ms', 1), 'Auslastung %': ('disk_busy_pct', 1)}), 'ms / %', marks=marks),
    ])


def measures(diagnoses):
    """Optimisation steps, most important first, from the findings."""
    names = {d['name'] for d in diagnoses}
    steps = []
    if names & {'Memory Paging', 'RAM-Kapazität'}:
        steps.append('Mehr RAM zuweisen (mindestens so viel, dass 10 bis 20 % frei bleiben).')
    if 'Datenträger' in names:
        steps.append('Projekt-Datenbank und Ergebnisse auf eine lokale NVMe-SSD; Virenscanner-Ausnahmen mit der IT klären.')
    if 'Software-, Solver- oder Wartezeit' in names:
        steps.append('Ausgabefenster und Ergebnisumfang verringern, Datenbank/Lizenzserver/Netzlaufwerk prüfen.')
    if 'Single-Core-Limit' in names:
        steps.append('Höherer Takt je Kern statt mehr vCPUs; für Ausfallanalyse und EMT die Parallelrechnung in PowerFactory (Parallel Computing Manager) prüfen.')
    if 'Multi-Core-Limit' in names:
        steps.append('Skalierungsreihe messen (8, 16, 24 vCPUs) und vCPUs erhöhen, solange jeder Schritt mindestens 10 % bringt.')
    if 'Virtualisierung nicht ausschließbar' in names:
        steps.append('Mit der IT klären: CPU Ready, Überbuchung, Reservierung, vCPU-Sockelaufteilung (bei 8 vCPUs 1 Sockel), Energieprofil des Hosts.')
    if 'CPU-Frequenz / Throttling' in names:
        steps.append('Windows-Energieprofil „Höchstleistung“ (Gast und Host).')
    return steps or ['Erst eine längere, repräsentative Berechnung aufzeichnen.']


def report(folders, bench_files=(), out=None):
    runs = [load_run(f) for f in folders]
    benches = [read_json(Path(f)) for f in bench_files]
    timing = [row for run in runs for row in timing_statistics(run)]
    scale = scaling(timing)
    summaries, findings, sections = [], {}, []
    for run in runs:
        if not run['samples']:
            continue
        summary = summarize(run)
        found = diagnose(run, summary, benches[0] if benches else None)
        summaries.append(summary)
        findings[run['name']] = found
        sections.append(run_section(run, summary, found))
    body = ['<h1>PowerFactory Performance-Report</h1><p class="mut">Gemessenes und Modellrechnungen sind getrennt '
            'gekennzeichnet. Ein Ergebnis auf dem IEEE39-Netz gilt nicht für ein Netz mit 30.000 Knoten.</p>']
    steps = measures([d for found in findings.values() for d in found])
    body.append('<h2>Maßnahmen nach Priorität</h2><ol>{}</ol>'.format(''.join('<li>{}</li>'.format(esc(s)) for s in steps)))
    differ = settings_differ(runs)
    if differ:
        body.append('<p class="warn">Achtung: unterschiedliche Berechnungseinstellungen zwischen den Läufen bei: {}. '
                    'Diese Zeiten sind nicht vergleichbar.</p>'.format(esc(', '.join(differ))))
    if timing:
        body.append('<h2>Berechnungszeiten (gemessen)</h2>' + table(
            ['Messung', 'Berechnung', 'Prozessoren', 'Art', 'n', 'Median s', 'Min s', 'Max s', 'Streuung s', 'Initialisierung s', 'Ergebnis laden s'],
            [(r['run'], r['calculation'], r['processors'], r['kind'], r['n'], fmt(r['median_s'], 4), fmt(r['min_s'], 4),
              fmt(r['max_s'], 4), fmt(r['stdev_s'], 4), fmt(r['init_s'], 4), fmt(r['output_s'], 4)) for r in timing]))
    body.append('<h2>Skalierung</h2>')
    if not scale:
        body.append('<p class="mut">Noch keine Reihe: dieselbe Berechnung mit mindestens zwei Prozessorzahlen messen.</p>')
    for s in scale:
        body.append('<h3>{} ({})</h3>'.format(esc(s['calculation']), esc(s['kind'])))
        if s['kind'] == 'Affinität':
            body.append('<p class="warn">Affinität begrenzt Prozessoren innerhalb der bestehenden VM; das ist keine geänderte vCPU-Zuteilung.</p>')
        body.append(table(['Prozessoren', 'Sekunden', 'Speedup', 'Effizienz'],
                          [(p['processors'], fmt(p['seconds'], 4), fmt(p['speedup'], 2), fmt(p['efficiency'], 2)) for p in s['measured']]))
        body.append(chart('Speedup', {'gemessen': [(p['processors'], p['speedup']) for p in s['measured']],
                                     'ideal': [(p['processors'], p['processors'] / s['measured'][0]['processors']) for p in s['measured']]},
                          'Faktor', 'Prozessoren'))
        body.append(chart('Berechnungsdauer', {'gemessen': [(p['processors'], p['seconds']) for p in s['measured']]}, 's', 'Prozessoren'))
        if s['amdahl']:
            a = s['amdahl']
            body.append('<p>Sinnvoller Einsatz (letzter Schritt mit mindestens 10 % Gewinn): <b>{}</b> Prozessoren.</p>'
                        '<p class="warn">Prognose nach Amdahl (Modell, nicht gemessen): serieller Anteil {:.0%}, paralleler {:.0%}.</p>'.format(
                            s['useful'], a['serial_fraction'], a['parallel_degree']))
            body.append(table(['Konfiguration', 'Prognose s'], [('{} vCPUs'.format(n), fmt(t, 4)) for n, t in a['predicted'].items()]))
    body.extend(sections)
    for bench in benches:
        body.append('<h2>Synthetische Benchmarks: {} ({} logische Prozessoren)</h2>'.format(esc(bench.get('label')), esc(bench.get('logical'))))
        body.append(table(['Kern', 'Threads', 'Median', 'Min', 'Max', 'Einheit'],
                          [(k['kernel'], k['threads'], fmt(k['median'], 2), fmt(k['min'], 2), fmt(k['max'], 2), k['unit']) for k in bench.get('kernels', [])]))
        for kernel in sorted({k['kernel'] for k in bench.get('kernels', [])}):
            line = sorted((k['threads'], k['median']) for k in bench['kernels'] if k['kernel'] == kernel)
            body.append(chart(kernel, {kernel: line}, 'GB/s' if kernel == 'triad' else 'GFLOP/s', 'Threads'))
        body.append(table(['Datenmenge KB', 'Latenz ns'], [(x['kb'], fmt(x['ns'])) for x in bench.get('latency') or []]))
        if bench.get('disk'):
            body.append(table(['Datenträgertest', 'Wert'], [(k, v if isinstance(v, str) else fmt(v, 2)) for k, v in bench['disk'].items()]))
    body.append('<h2>Hardwarevergleich (Herstellerangaben, hier nicht gemessen; vor dem Kauf prüfen)</h2>' + table(
        ['CPU', 'Kerne', 'Basis GHz', 'Boost GHz', 'L3 MB', 'Speicherkanäle', 'Klasse'],
        [['-' if v is None else v for v in row] for row in CPUS]))
    body.append(table(['Empfehlung', 'Konfiguration', 'Begründung und Bedingung'], RECOMMENDATIONS))
    body.append('<p class="mut">Welche der drei passt, entscheidet die Messung am echten Netz. Ohne Messung ist kein Zeitgewinn zugesagt.</p>')
    style = ('body{font:14px/1.5 system-ui,sans-serif;max-width:1000px;margin:24px auto;padding:0 16px;color:#17212b}'
             'table{border-collapse:collapse;width:100%;margin:8px 0}th,td{border:1px solid #cfd7de;padding:4px 8px;text-align:left;vertical-align:top}'
             'svg{width:100%;height:auto}svg text{font-size:11px;fill:#5d6b78}.ax{stroke:#8795a1}.mk{stroke:#c0392b;stroke-dasharray:4 3}'
             '.mut{color:#5d6b78;font-size:12.5px}.warn{background:#fdf1da;padding:6px 10px;border-radius:6px}summary{cursor:pointer}')
    out = Path(out or Path(folders[0]) / 'report.html')
    out.write_text('<!doctype html><html lang="de"><meta charset="utf-8"><title>PowerFactory Performance</title>'
                   '<style>{}</style><body>{}</body></html>'.format(style, ''.join(body)), encoding='utf-8')
    out.with_suffix('.json').write_text(json.dumps({'summaries': summaries, 'diagnoses': findings, 'timings': timing,
                                                    'scaling': scale, 'measures': steps}, indent=2), encoding='utf-8')
    return out


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('folders', nargs='+')
    parser.add_argument('--bench', nargs='*', default=[])
    parser.add_argument('--out')
    arguments = parser.parse_args()
    print(report(arguments.folders, arguments.bench, arguments.out))
