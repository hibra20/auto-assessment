"""Turns the saved report tables into one interactive HTML file.

The run starts this program in the managed environment and does not wait for it. The program uses only the standard
library. When called directly without `--inside`, it prepares an environment for the report and runs there.

    python make_report.py <tables.json> <report.html> <environment folder> [--inside] [--open]
"""

import heapq
import json
import os
import subprocess
import sys
import tempfile
import time
import webbrowser
from bisect import bisect_left
from pathlib import Path

TEMPLATE = Path(__file__).with_name('template.html')
PLACE = '__DATA__'
ENVIRONMENT_WAIT_S = 300


def environment_python(folder, windows=os.name == 'nt'):
    return Path(folder, 'Scripts', 'python.exe') if windows else Path(folder, 'bin', 'python')


def works(program):
    """Whether this Python starts; a copied or half-created environment does not."""
    try:
        return program.is_file() and subprocess.run(
            [str(program), '-I', '-c', 'pass'], stdin=subprocess.DEVNULL, capture_output=True, timeout=60,
            creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0)).returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


def ensure_environment(folder, note):
    """The Python of the report environment, created when it is missing; this Python when that is impossible."""
    folder = Path(folder)
    program, lock = environment_python(folder), folder.with_name(folder.name + '.lock')
    if works(program):
        return program
    try:
        import venv     # some installations of Python leave it out
        deadline = time.monotonic() + ENVIRONMENT_WAIT_S
        while True:
            try:
                lock.mkdir()
                break
            except FileExistsError:
                # Another report is creating it. A lock older than the wait was left behind by a stopped program.
                try:
                    old = time.time() - lock.stat().st_mtime > ENVIRONMENT_WAIT_S
                except FileNotFoundError:
                    continue    # just finished
                if old:
                    lock.rmdir()
                elif time.monotonic() > deadline:
                    raise TimeoutError('another report still holds {}'.format(lock)) from None
                else:
                    time.sleep(0.5)
        try:
            if not works(program):
                note('Creating the report environment {}'.format(folder))
                venv.EnvBuilder(clear=folder.exists(), with_pip=False).create(folder)
        finally:
            lock.rmdir()
        if works(program):
            return program
        raise OSError('its Python does not start')
    except Exception as error:
        note('The report environment {} could not be created ({}). The report is written with {}.'.format(
            folder, error, sys.executable))
        return Path(sys.executable)


# Rows the page takes from a table that grows with the network, per case where the table has cases. The PowerFactory
# report and the result objects keep everything.
PAGE_ROWS = dict.fromkeys(('ScriptedContingencyEvents', 'ScriptedContingencyEpisodes', 'ScriptedNminusElement',
                           'ScriptedEpisodes', 'ScriptedChangeLine', 'ScriptedChangeTransformer',
                           'ScriptedChangeVoltage', 'ScriptedAppendixLine', 'ScriptedAppendixTransformer',
                           'ScriptedAppendixVoltage', 'ScriptedCriticalLines', 'ScriptedCriticalTransformers',
                           'ScriptedCriticalNodes', 'ScriptedDetailLines', 'ScriptedDetailTransformers',
                           'ScriptedDetailVoltageLow', 'ScriptedDetailVoltageHigh', 'ScriptedClassificationMatrix',
                           'ScriptedReserves'), 2000)
PAGE_ROWS.update(ScriptedContingencyRegister=500, ScriptedContingencyRanking=100, ScriptedLineLoadingBars=30,
                 ScriptedTopLinesByCase=30)


def _severity(row):
    """Sorts what a case causes first, then other findings, then by the size of the violation."""
    size = row.get('excess', row.get('peak'))
    if size is None:      # an n-0 episode carries its peak value as text only
        size = _value(row.get('peak_text')) or 0.0
    return {1: 0, 2: 1}.get(row.get('violation'), 2), -size


def shorten(tables):
    """(the tables as the page carries them, {name: [rows on the page, rows in all]} of the shortened ones)."""
    shown, shortened = {}, {}
    for name, rows in tables.items():
        kept = rows
        limit = PAGE_ROWS.get(name)
        if limit is not None and len(kept) > limit:
            cases = {}
            for place, row in enumerate(kept):
                cases.setdefault(row.get('case_order'), []).append(place)
            taken = set()
            for places in cases.values():
                # Episodes come ordered by element, not by severity; every other list has its worst rows first.
                if name in ('ScriptedContingencyEpisodes', 'ScriptedEpisodes'):
                    places = sorted(places, key=lambda place: _severity(kept[place]))
                # Reserves come grouped by level and type; the smallest of every group stay.
                elif name == 'ScriptedReserves':
                    places = sorted(places, key=lambda place: kept[place]['rank_in_group'])
                taken.update(places[:limit])
            kept = [row for place, row in enumerate(kept) if place in taken]
        shown[name] = kept
        if len(kept) < len(rows):
            shortened[name] = [len(kept), len(rows)]
    return shown, shortened


# What the charts show is counted from the complete tables, before long lists are cut for the page.
EVENT_STATUSES = ('NEW', 'WORSENED', 'PRE_EXISTING', 'EXCEEDED', 'IMPROVED', 'RESOLVED')
RANKED = 20
FLOW_NAMES = 14


def _case_groups(rows):
    """{'': every row, case name: its rows}."""
    groups = {'': list(rows)}
    for row in rows:
        if row.get('case_name'):
            groups.setdefault(row['case_name'], []).append(row)
    return groups


def _overloads(events):
    """[(percentage points above the limit, status, row)] of every single finding with a loading beyond its limit."""
    found = []
    for row in events:
        status = str(row.get('status') or '').replace('-', '_')
        if str(row.get('criterion', '')).lower() != 'loading' or status not in EVENT_STATUSES:
            continue
        excess = row.get('excess')
        if excess is not None and excess > 0:
            found.append((excess, status, row))
    return found


def _ranking(found, field):
    """([name, worst excess, status, findings, element, value, time, contingency] of the worst names, names in all)."""
    best, count = {}, {}
    for excess, status, row in found:
        name = row.get(field)
        count[name] = count.get(name, 0) + 1
        if name not in best or excess > best[name][0]:
            best[name] = excess, status, row
    order = sorted(best, key=lambda name: (-best[name][0], -count[name], str(name)))
    return [[name, best[name][0], best[name][1], count[name], *(best[name][2].get(key) for key in (
        'element_name', 'scenario_text', 'time_label', 'contingency_name'))] for name in order[:RANKED]], len(order)


def _overload_summary(rows):
    found = _overloads(rows)
    sizes = {}
    for excess, status, _row in found:
        counted = sizes.setdefault(str(int(excess // 5)), {})
        counted[status] = counted.get(status, 0) + 1
    contingencies, elements = _ranking(found, 'contingency_name'), _ranking(found, 'element_name')
    return {'sizes': sizes, 'contingency_name': contingencies[0], 'element_name': elements[0],
            'total': {'contingency_name': contingencies[1], 'element_name': elements[1]}}


def _flow(rows):
    """[contingency, element, status, elements] of the elements beyond a limit; rare names joined as 'others'."""
    def grouped(field):
        count = {}
        for row in rows:
            count[row.get(field)] = count.get(row.get(field), 0) + 1
        top = sorted(count, key=lambda name: -count[name])
        kept = set(top[:FLOW_NAMES])
        others = '{} others'.format(len(top) - FLOW_NAMES)
        return lambda row: (str(row.get(field) or '-') if len(top) <= FLOW_NAMES + 1 or row.get(field) in kept
                            else others)
    contingency, element = grouped('contingency_name'), grouped('element_name')
    links = {}
    for row in rows:
        key = contingency(row), element(row), str(row.get('status') or '').replace('-', '_')
        links[key] = links.get(key, 0) + 1
    return [[*key, number] for key, number in links.items()]


# The contingency matrix shows the worst contingencies against the worst affected elements; the register has them all.
MATRIX_ROWS, MATRIX_COLUMNS = 15, 10
_STATUS_ORDER = ('NEW', 'WORSENED', 'EXCEEDED', 'PRE-EXISTING', 'IMPROVED', 'RESOLVED')


def _value(text):
    """The number a cell such as '+0.030 p.u.' starts with, None without one."""
    try:
        return float(str(text).split()[0])
    except (ValueError, IndexError):
        return None


def _status_rank(status):
    text = str(status).replace('_', '-')
    return _STATUS_ORDER.index(text) if text in _STATUS_ORDER else len(_STATUS_ORDER)


def _take(cell, event):
    """Add one finding to the cell of a contingency and element."""
    cell['moments'].add(event.get('time_label'))
    excess = event.get('excess')
    if excess is not None and (cell['size'] is None or excess > cell['size']):
        cell.update(size=excess, value=event.get('scenario_text'), excess=event.get('violation_text'))
    change = event.get('change_value')
    if change is not None:
        worse = -change if str(event.get('criterion')).lower().endswith('low') else change
        if cell['worse'] is None or worse > cell['worse']:
            cell.update(worse=worse, change=event.get('change_text'))
    if cell['status'] is None or _status_rank(event.get('status')) < _status_rank(cell['status']):
        cell['status'] = event.get('status')


def _lines(row, field):
    """The entries of a field that holds one per line."""
    return [line for line in str(row.get(field) or '').split('\n') if line]


def _register_times(row):
    """The study times of one contingency in the register; 'open' = neither calculated nor lost nor not applicable."""
    if row.get('study_times') is None:
        return None
    times = {'study': row['study_times']}
    times.update((name, row.get(name + '_times') or 0) for name in ('examined', 'not_applicable', 'failed', 'missing'))
    times['open'] = times['study'] - sum(times[name] for name in ('examined', 'not_applicable', 'failed', 'missing'))
    return times


def _matrix(events, register, screened=()):
    """Per case, level and quantity: contingencies against elements, counted from every finding.

    A row without any finding is listed when its contingency is incomplete: its cells are unknown, not clear.
    `screened` = the (case, level) whose screening left contingencies out.
    """
    groups = {}
    for event in events:
        quantity = 'Loading' if str(event.get('criterion', '')).lower() == 'loading' else 'Voltage'
        key = event.get('case_order'), event.get('case_name'), event.get('level'), quantity
        element = event.get('element_path') or event.get('element_name')
        cells = groups.setdefault(key, ({}, {}))
        cells[1][element] = event.get('element_name')
        cell = cells[0].setdefault((event.get('contingency_name'), element), {
            'size': None, 'value': None, 'excess': None, 'worse': None, 'change': None, 'status': None,
            'moments': set()})
        _take(cell, event)
    found = []
    for (case_order, case, level, quantity), (cells, names) in groups.items():
        listed = {row.get('contingency_name'): row for row in register
                  if (row.get('case_name'), row.get('level')) == (case, level)}
        states = {name: str(row.get('status_text') or '') for name, row in listed.items()}
        worst_of = lambda side: {name: max(cell['size'] or 0.0 for key, cell in cells.items() if key[side] == name)
                                 for name in {key[side] for key in cells}}
        contingencies, elements = worst_of(0), worst_of(1)
        order = lambda sizes: sorted(sizes, key=lambda name: (-sizes[name], str(name)))
        columns = order(elements)[:MATRIX_COLUMNS]
        unknown = [name for name, state in states.items() if 'incomplete' in state and name not in contingencies]
        rows = []
        for name in (order(contingencies) + unknown)[:MATRIX_ROWS]:
            line = []
            for element in columns:
                cell = cells.get((name, element))
                line.append(cell and {'value': cell['value'], 'excess': cell['excess'], 'change': cell['change'],
                                      'status': cell['status'], 'times': len(cell['moments'])})
            known = listed.get(name, {})
            # per element the study times without a usable value after this contingency: unknown there, not clear
            unread = dict(zip(_lines(known, 'unread_element_keys'), map(int, _lines(known, 'unread_times'))))
            outaged = _lines(known, 'equipment_keys')
            rows.append({'name': name, 'state': states.get(name, ''), 'cells': line,
                         'unread': [unread.get(str(element), 0) for element in columns],
                         'itself': [str(element) in outaged for element in columns],
                         'times': _register_times(listed.get(name, {}))})
        found.append({'case_order': case_order, 'case': case, 'level': level, 'quantity': quantity,
                      'elements': [names[element] for element in columns], 'rows': rows,
                      'findings': len(contingencies), 'element_count': len(elements), 'incomplete': len(unknown),
                      'not_applicable': sum(1 for state in states.values() if state == 'not applicable'),
                      'screened': (case, level) in screened,
                      'screened_only': sum(1 for state in states.values() if state == 'not selected by screening')})
    return sorted(found, key=lambda group: (group['case_order'] or 0, str(group['level']), group['quantity']))


# Findings of (n-1)' whose element is beyond the limit without the outages of the case already.
_REFERENCE_STATUSES = ('PRE-EXISTING', 'WORSENED', 'IMPROVED', 'RESOLVED')


def _reference_side(events):
    """The n-1 side of the compared cases as findings of level n-1, from the value before the outages of the case."""
    own = {row.get('case_name') for row in events if row.get('level') == 'n-1'}
    found = []
    for row in events:
        if (row.get('level') != "(n-1)'" or row.get('case_name') in own
                or str(row.get('status')).replace('_', '-') not in _REFERENCE_STATUSES):
            continue
        criterion = str(row.get('criterion', '')).lower()
        value, limit = row.get('reference_value'), row.get('limit_value')
        if value is None or limit is None:
            continue
        excess = limit - value if criterion.endswith('low') else value - limit
        if excess > 0:
            form = '{:.1f} pp' if criterion == 'loading' else '{:.3f} p.u.'
            found.append(dict(row, level='n-1', status='n-1', scenario_text=row.get('reference_text'),
                              violation_text=form.format(excess), change_text='-'))
    return found


def _outaged_only(register):
    """The register without its counts: only which equipment each contingency switches off."""
    return [{name: row.get(name) for name in ('case_name', 'level', 'contingency_name', 'equipment_keys')}
            for row in register]


def _with_reference(register):
    """The register, and for the n-1 side of the compared cases what each contingency switches off."""
    return register + [dict(row, level='n-1') for row in _outaged_only(register) if row['level'] == "(n-1)'"]


def topology_summaries(events, register, blocks):
    """Per block of the study times: what was calculated, what is beyond a limit and its matrix."""
    findings = events + _reference_side(events)
    found = []
    for block in blocks:
        stamps = set(block.get('stamps') or ())
        mine = [row for row in findings if row.get('time_label') in stamps
                and (row.get('case_name'), row.get('level')) == (block.get('case'), block.get('level'))]
        beyond = [row for row in mine
                  if row.get('status') != 'RESOLVED' and (row.get('excess') or 0.0) > 0]
        summary = {'calculated': sum(block.get('counts') or ()), 'findings': len(beyond),
                   'contingencies': len({row.get('contingency_name') for row in beyond}),
                   'elements': len({row.get('element_path') or row.get('element_name') for row in beyond}),
                   # without an open study time every contingency of the register is known here
                   'matrix': _matrix(mine, _with_reference(register if 'open' in (block.get('states') or ())
                                                           else _outaged_only(register)))}
        found.append(summary)
    return found


def aggregates(tables, shown):
    """What the page shows of the complete lists: distributions, rankings, flows and what the page leaves out."""
    events = tables.get('ScriptedContingencyEvents') or []
    worst = {}
    for excess, _status, row in _overloads(events):
        key = '\n'.join(str(row.get(name)) for name in ('case_name', 'level', 'contingency_name'))
        if key not in worst or excess > worst[key][0]:
            worst[key] = excess, '{} \u00b7 {}'.format(row.get('scenario_text'), row.get('element_name'))
    left_out = {}
    for name, rows in tables.items():
        if len(shown.get(name, rows)) < len(rows):
            all_rows, kept = _case_groups(rows), _case_groups(shown[name])
            left_out[name] = {case: [len(kept.get(case, ())), len(found)] for case, found in all_rows.items()}
    return {'overloads': {case: _overload_summary(rows) for case, rows in _case_groups(events).items()},
            'flow': {case: _flow(rows) for case, rows in
                     _case_groups(tables.get('ScriptedNminusElement') or []).items()},
            'worst': {key: text for key, (_excess, text) in worst.items()}, 'left_out': left_out,
            'matrix': _matrix(events + _reference_side(events),
                              _with_reference(tables.get('ScriptedContingencyRegister') or []),
                              {(row.get('case_name'), row.get('level'))
                               for row in tables.get('ScriptedCoverage') or [] if row.get('screened_out_cells')})}


# Of one outage state the page lists these many worst new or worsened findings and contingencies, and of each listed
# contingency its worst ones; the counts beside them are of all.
STATE_FINDINGS, STATE_CONTINGENCIES, PER_CONTINGENCY = 50, 30, 3
_STATE_FIELDS = ('time_label', 'contingency_name', 'element_name', 'element_path', 'criterion', 'status',
                 'scenario_text', 'reference_text', 'limit_text', 'change_text', 'violation_text')


def _severity_of(row):
    """Loadings before voltages, then the size beyond the limit."""
    return str(row.get('criterion')).lower() == 'loading', row.get('excess') or 0.0


def _caused_within(events):
    """A function (state) -> the new and worsened findings of (n-1)' of its case that fall into its time."""
    caused = {}
    for row in events:
        if row.get('level') == "(n-1)'" and row.get('status') in ('NEW', 'WORSENED'):
            caused.setdefault(row.get('case_name'), []).append(row)
    for rows in caused.values():
        rows.sort(key=lambda row: str(row.get('time_label')))
    times = {case: [str(row.get('time_label')) for row in rows] for case, rows in caused.items()}

    def within(state):
        case = state.get('case_name')
        stamps = times.get(case, [])
        return caused.get(case, [])[bisect_left(stamps, str(state.get('start_text'))):
                                    bisect_left(stamps, str(state.get('end_text')))]
    return within


def state_findings(events, states, listed_events):
    """({'case_order|state number': what the outages add or enlarge after a contingency while the state holds},
    [findings the list of the page lacks]).

    The findings of a state are numbers: the place in `listed_events`, the list the page carries anyway, and after its
    end the place in the second result. So no finding stands in the file twice.
    """
    places, further = {id(row): place for place, row in enumerate(listed_events)}, []

    def place(row):
        if id(row) not in places:
            places[id(row)] = len(listed_events) + len(further)
            further.append({field: row.get(field) for field in _STATE_FIELDS})
        return places[id(row)]

    within, found = _caused_within(events), {}
    for state in states:
        inside = within(state)
        by_contingency = {}
        for row in inside:
            by_contingency.setdefault(row.get('contingency_name'), []).append(row)
        worst = {name: max(rows, key=_severity_of) for name, rows in by_contingency.items()}
        listed = sorted(worst, key=lambda name: (_severity_of(worst[name]), str(name)), reverse=True)[:STATE_CONTINGENCIES]
        rows = {id(row): row for row in heapq.nlargest(STATE_FINDINGS, inside, key=_severity_of)}
        for name in listed:
            rows.update((id(row), row) for row in heapq.nlargest(PER_CONTINGENCY, by_contingency[name], key=_severity_of))
        found['{}|{}'.format(state.get('case_order'), state.get('row_order'))] = {
            'total': len(inside), 'contingencies': len(by_contingency),
            'by_contingency': [[name, len(by_contingency[name])] for name in listed],
            'rows': [place(row) for row in sorted(rows.values(), key=_severity_of, reverse=True)]}
    return found, further


def bottlenecks(events, episodes, states):
    """{'case_order|state number': {'n0': the worst episode of (n-0)', 'n1': the worst finding of (n-1)'}}.

    Only what the planned outages add or enlarge. 'n0' also holds where no further failure is needed; 'n1' counts the
    study times of the state at which the same element is affected after the same contingency. A state with neither
    has no entry.
    """
    stretches = {}
    for row in episodes:
        if row.get('row_kind') == 'episode' and row.get('status') in ('NEW', 'WORSENED'):
            stretches.setdefault(row.get('case_order'), []).append(row)
    element = lambda row: row.get('element_path') or row.get('element_name')

    def size(row):      # an episode carries no excess: its peak loading, for a voltage its change
        loading = str(row.get('criterion')).lower() == 'loading'
        return loading, abs(_value(row.get('peak_text' if loading else 'delta_text')) or 0.0)

    within, found = _caused_within(events), {}
    for state in states:
        start, end = str(state.get('start_text')), str(state.get('end_text'))
        entry = {}
        here = [row for row in stretches.get(state.get('case_order'), ())
                if str(row.get('start_text')) < end and str(row.get('end_text')) > start]
        if here:
            worst = max(here, key=size)
            entry['n0'] = {name: worst.get(name) for name in (
                'element_name', 'criterion', 'status', 'start_text', 'end_text', 'duration_text', 'peak_text',
                'peak_time', 'reference_text', 'delta_text')}
        inside = within(state)
        if inside:
            worst = max(inside, key=_severity_of)
            entry['n1'] = {name: worst.get(name) for name in (
                'element_name', 'criterion', 'status', 'contingency_name', 'time_label', 'scenario_text', 'limit_text',
                'violation_text', 'reference_text')}
            entry['n1']['times'] = len({row.get('time_label') for row in inside
                                        if element(row) == element(worst)
                                        and row.get('contingency_name') == worst.get('contingency_name')
                                        and row.get('criterion') == worst.get('criterion')})
        if entry:
            found['{}|{}'.format(state.get('case_order'), state.get('row_order'))] = entry
    return found


def critical_times(events):
    """{case: {study time: 1 with a new or worsened finding after a contingency, else 2}} of (n-1)'."""
    found = {}
    for row in events:
        if row.get('level') != "(n-1)'" or not (row.get('excess') or 0.0) > 0:
            continue
        times = found.setdefault(row.get('case_name'), {})
        caused = 1 if row.get('status') in ('NEW', 'WORSENED') else 2
        times[row.get('time_label')] = min(caused, times.get(row.get('time_label'), 2))
    return found


def numbered(tables, profiles, numbers=None):
    """(tables, profiles) with a number in place of every element path: the page needs only to tell them apart."""
    numbers = {} if numbers is None else numbers

    def number(path):
        return numbers.setdefault(path, len(numbers) + 1) if path else None

    def renumbered(row):
        if 'element_path' in row:
            row = dict(row, element_path=number(row['element_path']))
        for field in ('element_keys', 'unread_element_keys', 'equipment_keys'):     # several elements, one per line
            if field in row:
                row = dict(row, **{field: '\n'.join(str(number(key)) for key in (row[field] or '').split('\n') if key)})
        return row

    tables = {name: [renumbered(row) for row in rows] for name, rows in tables.items()}
    if profiles and profiles.get('elements'):
        profiles = dict(profiles, elements=[dict(element, key=number(element.get('key')))
                                            for element in profiles['elements']])
    return tables, profiles


def _grid_of_path(path):
    """The grid folder in the path of an element; None for an element that lies in an expansion stage."""
    return next((part[:-len('.ElmNet')] for part in reversed((path or '').split('\\')) if part.endswith('.ElmNet')), None)


def grid_index(tables, shown, profiles, numbers):
    """The grids of everything the tables of the page name, for the grid filter of each table.

    {'names': [grid], 'elements': {number: place}, 'by_name': {element: [places]}, 'contingencies': {name: [places]},
    'outages': {name: [places]}}. A name that stands in two grids has both places. `tables` is complete, `shown` is
    what the page holds: only names that occur there are listed.
    """
    paths, by_name = {}, {}

    def note(name, path, grid):
        grid = grid if grid and grid != '-' else _grid_of_path(path)
        if grid and path:
            paths[path] = grid
        if name and (grid or path in paths):
            by_name.setdefault(name, set()).add(grid or paths[path])

    for element in (profiles or {}).get('elements') or ():
        note(element.get('name'), element.get('key'), element.get('grid'))
    for name, rows in tables.items():
        for row in rows:
            element, below = str(row.get('element_name') or ''), ''
            if name.startswith('ScriptedDetail'):       # 'name, new line, grid · voltage level · limit'
                element, _, below = element.partition('\n')
            location = str(row.get('location_text') or '').split(' / ')[0]
            grid = row.get('grid_name') or location or (below.split(' \u00b7 ')[0] if ' \u00b7 ' in below else '')
            if grid or row.get('element_path'):
                note(element, row.get('element_path'), grid)

    def named(text):
        text = str(text or '')
        return by_name.get(text) or set().union(*(by_name.get(part.strip(), ()) for part in text.split(',')))

    contingencies, outages = {}, {}
    for row in tables.get('ScriptedContingencyRegister') or ():
        keys = [key for key in str(row.get('equipment_keys') or '').split('\n') if key]
        found = {paths.get(key) or _grid_of_path(key) for key in keys} - {None}
        contingencies.setdefault(row.get('contingency_name'), set()).update(found or named(row.get('equipment_name')))
    for row in tables.get('ScriptedOutageWindows') or ():
        outages.setdefault(row.get('outage_name'), set()).update(named(row.get('equipment_name')))
    used = {str(value).split('\n')[0] for rows in shown.values() for row in rows for field, value in row.items()
            if field == 'element_name' and value}
    names = sorted(set(paths.values()).union(*by_name.values(), *contingencies.values()), key=lambda name: (name.casefold(), name))
    place = {name: number for number, name in enumerate(names)}

    def places(found, wanted=None):
        return {name: sorted(place[grid] for grid in grids) for name, grids in found.items()
                if name and grids and (wanted is None or name in wanted)}
    return {'names': names,
            'elements': {str(number): place[paths.get(path) or _grid_of_path(path)] for path, number in numbers.items()
                         if (paths.get(path) or _grid_of_path(path)) in place},
            'by_name': places(by_name, used), 'contingencies': places(contingencies), 'outages': places(outages)}


def compact(tables):
    """Each table as its field names and rows of values; the names stand in the file once."""
    result = {}
    for name, rows in tables.items():
        fields = list(dict.fromkeys(field for row in rows for field in row))
        result[name] = {'fields': fields, 'rows': [[row.get(field) for field in fields] for row in rows]}
    return result


def case_elements(events):
    """{case_order: {status: names of the elements with a finding of that status after a contingency}}, complete."""
    found = {}
    for event in events:
        found.setdefault(str(event.get('case_order')), {}).setdefault(event.get('status'), set()).add(
            event.get('element_name'))
    return {case: {status: sorted(names, key=str) for status, names in by.items()} for case, by in found.items()}


def write_report(source, target):
    """Write the HTML file; it appears complete or not at all."""
    with open(source, encoding='utf-8') as stream:
        saved = json.load(stream)
    # "<" would allow a name of the network to end the script element that holds the data.
    # The assessment is in the tables already (counted from the complete results); here only long lists are cut.
    shown, shortened = shorten(saved['tables'])
    counted = aggregates(saved['tables'], shown)
    # counted from the complete findings; the elements get the numbers the tables of the page use
    events = saved['tables'].get('ScriptedContingencyEvents') or []
    counted['state_findings'], further = state_findings(
        events, saved['tables'].get('ScriptedOutageStates') or [], shown.get('ScriptedContingencyEvents') or [])
    counted['bottlenecks'] = bottlenecks(events, saved['tables'].get('ScriptedEpisodes') or [],
                                         saved['tables'].get('ScriptedOutageStates') or [])
    numbers = {}
    shown, profiles = numbered(shown, saved.get('profiles'), numbers)
    counted['state_events'] = compact({'': numbered({'': further}, None, numbers)[0]['']})['']
    counted['grids'] = grid_index(saved['tables'], shown, saved.get('profiles'), numbers)
    counted['critical_times'] = critical_times(events)
    counted['case_elements'] = case_elements(events)
    if saved.get('study_times'):
        counted['topologies'] = topology_summaries(
            saved['tables'].get('ScriptedContingencyEvents') or [],
            saved['tables'].get('ScriptedContingencyRegister') or [], saved['study_times'])
        blocks = [{key: value for key, value in block.items() if key != 'stamps'} for block in saved['study_times']]
        saved = dict(saved, study_times=blocks)
    if profiles is not None:
        saved = dict(saved, profiles=profiles)
    data = json.dumps(dict(saved, tables=compact(shown), shortened=shortened,
                           aggregates=counted), ensure_ascii=False, separators=(',', ':'), allow_nan=False)
    before, after = TEMPLATE.read_text(encoding='utf-8').split(PLACE)
    handle, partial = tempfile.mkstemp(prefix=Path(target).name, suffix='.part', dir=Path(target).parent)
    try:
        with os.fdopen(handle, 'w', encoding='utf-8') as stream:
            stream.write(before)
            stream.write(data.replace('<', '\\u003c').replace('\u2028', '\\u2028').replace('\u2029', '\\u2029'))
            stream.write(after)
        os.replace(partial, target)
    except BaseException:
        Path(partial).unlink(missing_ok=True)
        raise


def main(arguments):
    source, target, environment = (Path(item).absolute() for item in arguments[:3])
    log = source.with_suffix('.log')

    def note(text):
        with open(log, 'a', encoding='utf-8') as stream:
            stream.write('{} {}\n'.format(time.strftime('%Y-%m-%d %H:%M:%S'), text))

    try:
        if '--inside' not in arguments:
            program = ensure_environment(environment, note)
            return subprocess.run([str(program), '-I', '-B', '-X', 'utf8', str(Path(__file__).absolute()), *arguments,
                                   '--inside'], stdin=subprocess.DEVNULL,
                                  creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0)).returncode
        write_report(source, target)
        source.unlink(missing_ok=True)
        note('Report written with {}: {}'.format(sys.executable, target))
        if '--open' in arguments:
            webbrowser.open(target.as_uri())
        return 0
    except Exception as error:
        note('The HTML report was not written. The tables stay in {} ({}: {}).'.format(
            source, type(error).__name__, error))
        return 1


if __name__ == '__main__':
    raise SystemExit(main(sys.argv[1:]))
