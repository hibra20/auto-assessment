"""Turns the saved report tables into one interactive HTML file.

The run starts this program in the managed environment and does not wait for it. The program uses only the standard
library. When called directly without `--inside`, it prepares an environment for the report and runs there.

    python make_report.py <tables.json> <report.html> <environment folder> [--inside] [--open]
"""

import json
import os
import subprocess
import sys
import tempfile
import time
import webbrowser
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


# The assessments of a case as the report tables write them; this program reads the tables only.
CAUSED = ('OVERLOAD', 'VOLTAGE BAND', 'OVERLOAD + VOLTAGE BAND', 'DE-ENERGISED NODES', 'DE-ENERGISED')
UNFINISHED = ('INCOMPLETE COVERAGE', 'NOT EVALUATED', 'NO RESULT DATA IN WINDOW')
NOT_JUDGED = ('NOT SIMULATED', 'NOT EVALUATED', 'NO RESULT DATA IN WINDOW')
STATUSES = ('new', 'worsened', 'de-energised', 'exceeded', 'pre-existing', 'improved', 'resolved')


def _status_counts(texts):
    """{status: elements} of texts such as '2 new · 1 pre-existing'."""
    counts = dict.fromkeys(STATUSES, 0)
    for text in texts:
        for part in str(text or '').split(' \u00b7 '):
            number, _, status = part.partition(' ')
            if status in counts and number.isdigit():
                counts[status] += int(number)
    return counts


def _counts_text(counts):
    return ' \u00b7 '.join('{} {}'.format(counts[status], status) for status in STATUSES if counts[status]) or 'no violation'


def _worst_loading(elements):
    """The highest loading after a contingency with its element and contingency; '-' without one."""
    worst = None
    for row in elements:
        text = row.get('case_text') if row.get('case_text') not in (None, '', '-') else row.get('reference_text')
        try:
            value = float(str(text).split()[0])
        except (ValueError, IndexError):
            continue
        if row.get('criterion') == 'loading' and (worst is None or value > worst[0]):
            worst = value, '{} \u00b7 {} after {}'.format(text, row.get('element_name'), row.get('contingency_name'))
    return worst[1] if worst else '-'


def _case_assessment(case, summaries, elements, coverage):
    reference = case.get('case_order') == 0
    assessment = case.get('assessment')
    n0_judged = assessment not in NOT_JUDGED
    n0 = _status_counts(case.get(field) for field in ('lines_text', 'transformers_text', 'nodes_text'))
    n1 = _status_counts('1 ' + str(row.get('status', '')).lower() for row in elements)
    issues = []
    if assessment in UNFINISHED:
        issues.append("(n-0)': {}{}".format(assessment.lower(), ' (' + case['assessment_reason'] + ')'
                                            if case.get('assessment_reason') else ''))
    if reference and case.get('coverage_text') not in (None, '', 'whole period'):
        issues.append('n-0: ' + case['coverage_text'])
    if case.get('nodes_text') == 'not assessed':
        issues.append('voltages not assessed')
    evaluated = [row for row in summaries if row.get('level_text') != '-']
    for row in summaries:
        basis = str(row.get('basis_text') or '')
        if row.get('level_text') == '-':
            issues.append('n-1 ' + basis.replace('NOT EVALUATED', 'not evaluated'))
        elif 'INCOMPLETE:' in basis:
            issues.append('n-1 incomplete: ' + basis.split('INCOMPLETE:', 1)[1].strip())
        if str(row.get('open_count') or '').isdigit() and int(row['open_count']):
            issues.append('n-1: {} element(s) not fully assessable'.format(row['open_count']))
    if not summaries and str(case.get('nminus_text') or '').endswith('NOT EVALUATED'):
        issues.append('n-1 not evaluated')
    for row in coverage:
        level, required = row.get('level'), row.get('cells_required') or 0
        if level == 'n-0':
            continue
        gaps = sum(row.get(field) or 0 for field in ('failed_cells', 'not_evaluated_cells', 'not_comparable_cells'))
        if gaps and required:
            share = 100 * gaps / required
            issues.append('{}: {} of the values not assessable'.format(
                level, 'less than 0.1 %' if share < 0.1 else '{:.1f} %'.format(share)))
        missed = (row.get('times_requested') or 0) - (row.get('times_calculated') or 0)
        if missed > 0:
            issues.append('{}: {} of {} study times not calculated'.format(level, missed, row['times_requested']))

    if not n0_judged and not evaluated:
        result = 'NOT CALCULATED'
    elif assessment in CAUSED or any(counts[status] for counts in (n0, n1)
                                     for status in ('new', 'worsened', 'de-energised')):
        result = 'NEW OR WORSE'
    elif n0['exceeded'] or n1['exceeded']:
        result = 'LIMIT VIOLATED'
    elif assessment == 'NO ADDITIONAL VIOLATION' or any(counts[status] for counts in (n0, n1)
                                                        for status in ('pre-existing', 'improved')):
        result = 'EXISTING VIOLATIONS'
    elif issues:
        result = 'INCOMPLETE'
    elif not reference and not evaluated:
        result = "NO VIOLATION IN (N-0)'"
    elif not n0_judged:
        result = 'NO VIOLATION IN N-1'
    else:
        result = 'NO VIOLATION FOUND'
    n1_text = ('-' if reference else _counts_text(n1) if evaluated else
               'not evaluated' if summaries or issues and str(case.get('nminus_text') or '').endswith('NOT EVALUATED')
               else 'not calculated')
    return {'case_name': case.get('case_name'), 'result': result,
            'n0': _counts_text(n0) if n0_judged else 'not calculated', 'n1': n1_text,
            'n0_loading': ' \u00b7 '.join(str(case[field]) for field in ('max_loading_text', 'max_loading_element')
                                          if case.get(field) not in (None, '', '-')) or '-',
            'n0_hours': case.get('violation_hours_text') or '-', 'n1_worst': _worst_loading(elements),
            'quality': '; '.join(issues) or 'complete'}


def assessment(tables):
    """One row per case that joins (n-0)', n-1 and the data quality: the result at a glance."""
    def of(name, case):
        return [row for row in tables.get(name) or () if row.get('case_name') == case.get('case_name')]

    return [_case_assessment(case, of('ScriptedNminusSummary', case), of('ScriptedNminusElement', case),
                             of('ScriptedCoverage', case))
            for case in tables.get('ScriptedCaseSummary') or ()]


# Rows the page takes from a table that grows with the network, per case where the table has cases. The PowerFactory
# report and the result objects keep everything.
PAGE_ROWS = dict.fromkeys(('ScriptedContingencyEvents', 'ScriptedContingencyEpisodes', 'ScriptedNminusElement',
                           'ScriptedEpisodes', 'ScriptedChangeLine', 'ScriptedChangeTransformer',
                           'ScriptedChangeVoltage', 'ScriptedAppendixLine', 'ScriptedAppendixTransformer',
                           'ScriptedAppendixVoltage', 'ScriptedCriticalLines', 'ScriptedCriticalTransformers',
                           'ScriptedCriticalNodes', 'ScriptedDetailLines', 'ScriptedDetailTransformers',
                           'ScriptedDetailVoltageLow', 'ScriptedDetailVoltageHigh', 'ScriptedClassificationMatrix'), 2000)
PAGE_ROWS.update(ScriptedContingencyRegister=500, ScriptedContingencyRanking=100, ScriptedLineLoadingBars=30,
                 ScriptedTopLinesByCase=30)
QUIET = ('violation_events', 'critical_times', 'failed_times', 'missing_times')


def _severity(row):
    """Sorts what a case causes first, then other findings, then by the size of the violation."""
    words = str(row.get('peak_text') or row.get('violation_text') or '').split()
    try:
        size = float(words[0])
    except (ValueError, IndexError):
        size = 0.0
    return {1: 0, 2: 1}.get(row.get('violation'), 2), -size


def shorten(tables):
    """(the tables as the page carries them, {name: [rows on the page, rows in all]} of the shortened ones)."""
    shown, shortened = {}, {}
    for name, rows in tables.items():
        kept = rows
        if name == 'ScriptedContingencyRegister':
            # Without a finding, a failure or a gap a contingency says nothing here.
            kept = [row for row in rows if any(row.get(field) for field in QUIET)]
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
                taken.update(places[:limit])
            kept = [row for place, row in enumerate(kept) if place in taken]
        shown[name] = kept
        if len(kept) < len(rows):
            shortened[name] = [len(kept), len(rows)]
    return shown, shortened


def compact(tables):
    """Each table as its field names and rows of values; the names stand in the file once."""
    result = {}
    for name, rows in tables.items():
        fields = list(dict.fromkeys(field for row in rows for field in row))
        result[name] = {'fields': fields, 'rows': [[row.get(field) for field in fields] for row in rows]}
    return result


def write_report(source, target):
    """Write the HTML file; it appears complete or not at all."""
    with open(source, encoding='utf-8') as stream:
        saved = json.load(stream)
    # "<" would allow a name of the network to end the script element that holds the data.
    # The overall result is counted from the complete tables, the page shows the worst rows of the long ones.
    shown, shortened = shorten(saved['tables'])
    data = json.dumps(dict(saved, tables=compact(shown), assessment=assessment(saved['tables']), shortened=shortened), ensure_ascii=False, separators=(',', ':'), allow_nan=False)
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
