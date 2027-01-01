"""n-1 calculation and evaluation of all planning cases."""

from __future__ import annotations

import time
from datetime import datetime

from .. import state as run_state
from . import screening as n1_screening
from . import time_series as n1_time_series
from ..config import (
    DEFINED_CONTINGENCIES, N1_CELL_BYTES, N1_METHOD_FULL, N1_METHOD_NAMES, N1_METHOD_P, N1_METHOD_SERIES, N1_PRIME, N1_PRIME_ALONE, N1_REFERENCE, SNAPSHOT_PREFIX,
    n1_prime_alone)
from ..values import clip_text, memory_text, times_text
from ..state import timed
from ..runtime.errors import OutageAssessmentError, _friendly_exception
from ..settings import current_setting
from ..runtime.logger import LOG_DETAILED, LOG_STANDARD, log_error_details
from ..pf.objects import _contents, class_name, object_key, object_name, safe_attr
from ..pf.restore import StateRestoreError, _restore_study_time_after_run, study_moment
from ..core.operation import analysed_contingencies
from ..core.cases import find_reference
from ..core.network_states import changing_stages, moments_to_read, stage_label
from ..qds.period import qds_grid
from ..qds.run_size import assessed_element_counts, memory_problem
from ..qds.outages import case_outages
from .results import N1_COMMAND_CLASS
from .contingencies import (
    N1_PARALLEL_SWEEP_OPTION, contingency_equipment, contingency_grid_selection, contingency_targets,
    create_contingency_analysis, excluded_contingencies, n1_filter_text, own_contingency_analyses, usable_again)
from .calculate import calculate_n1_case
from .describe import n1_study_times
from .evaluate import PendingCase, evaluate_n1_case


UNEXPECTED = "the n-1/(n-1)' {} of the case stopped: {}"


@timed("n-1: find the contingency analysis")
def _n1_command(app, study_case, grid, logger, stages=()):
    """(contingency analysis, reason): always one with the contingencies of the n-1 filter, defined by Outage Assessment.

    One contingency per line, branch, transformer, reactor, compensation, FACTS
    element, generator and load in the n-1 grids. A contingency analysis already in the study case is not used:
    PowerFactory creates one, often empty, as soon as its dialog is opened, and
    its contingencies need not match the grids. A kept analysis of an earlier
    run with exactly these contingencies is used again; otherwise a new one is
    created and kept (OA_<stamp>_N1).
    """
    if grid is None:
        return None, 'the time grid of the n-1/(n-1)\' study times is not known'
    begin, end = grid[0], grid[1]
    moments = moments_to_read(stages, study_moment(app) if stages else None, begin, end)
    try:
        elements = contingency_targets(app, moments=moments)
        if moments:
            within = changing_stages(stages, [begin, moments[-1]])
            logger.write("CALCULATION", "Network variations: the contingencies cover the equipment of {} network "
                         "state(s) of the period{}.".format(len(moments), ': ' + clip_text(', '.join(
                             '{} from {}'.format(stage_label(stage), times_text([stage['time']])) for stage in within),
                             600) if within else ''), 4, verbosity=LOG_DETAILED)
    except OutageAssessmentError as exc:
        return None, str(exc)
    wanted = {object_key(element): element for element in elements}

    def warn_refused(refused, name):
        if refused:
            logger.write("CALCULATION", "PowerFactory accepted no contingency for {} element(s); n-1/(n-1)' says nothing about "
                         "their outage: {}. To try again, delete '{}' in the study case.".format(len(refused), clip_text(', '.join(
                             sorted(map(object_name, refused), key=str.casefold)), 600), name), 4, "WARNING")
    scope = ', '.join(contingency_grid_selection()) or 'every grid'
    for command in reversed(own_contingency_analyses(study_case)):
        refused = usable_again(command, wanted.keys())
        if refused is not None:
            logger.write("CALCULATION", "Using the contingency analysis '{}' of an earlier run again: it holds exactly the "
                         "{} contingencies of the n-1/(n-1)' filter ({} in {}).".format(
                             object_name(command), len(wanted) - len(refused), DEFINED_CONTINGENCIES, scope), 4, verbosity=LOG_DETAILED)
            warn_refused([wanted[key] for key in refused], object_name(command))
            return command, None
    others = [object_name(item) for item in _contents(study_case, '*.' + N1_COMMAND_CLASS)
              if class_name(item) == N1_COMMAND_CLASS and not object_name(item).startswith(SNAPSHOT_PREFIX)]
    name = "{}{}_N1".format(SNAPSHOT_PREFIX, datetime.now().strftime("%y%m%d-%H%M%S"))
    try:
        with run_state.RUN_STATS.measure("n-1: define contingencies"):
            command, made, refused = create_contingency_analysis(study_case, elements, name)
    except OutageAssessmentError as exc:
        return None, str(exc)
    run_state.RUN_STATS.count("n1_created")
    logger.write("CALCULATION", "Outage Assessment created '{}' with {} contingencies ({} in {}; no busbars){}. It "
                 "stays in the study case.{}".format(
                     name, made, DEFINED_CONTINGENCIES, scope,
                     '; {} element(s) refused'.format(len(refused)) if refused else '',
                     " The contingency analysis {} of the study case is not used; its contingencies are left as they "
                     "are.".format(', '.join("'{}'".format(item) for item in others)) if others else ''), 4, verbosity=LOG_DETAILED)
    warn_refused(refused, name)
    return command, None


def _warn_about_memory(app, ready, grid, contingencies, both_sides, logger):
    """Say before the calculation that comparing the largest case would need more memory than is free.

    Only a warning: the results are kept and can be evaluated later with more memory free. The flow estimate and the DC
    time series calculate few or no study times in AC, so nothing is known about them beforehand.
    """
    if current_setting('n1_method') not in (N1_METHOD_FULL, N1_METHOD_P):
        return
    times = max((len(n1_study_times([plan['windows'][record['key']] for record in plan['members']], grid)) for plan in ready), default=0)
    elements = sum(assessed_element_counts(app).values())
    needed = times * contingencies * elements * (2 if both_sides else 1) * N1_CELL_BYTES
    problem = memory_problem(needed)
    if problem:
        logger.write("CALCULATION", "Comparing the n-1/(n-1)' results of the largest case can need up to {} of memory ({} study "
                     "times x {} contingencies x {} elements), {}. The calculation goes on and its results are kept; if the "
                     "evaluation stops, evaluate them again with fewer grids under 'Equipment in the report'.".format(
                         memory_text(needed), times, contingencies, elements, problem), 4, "WARNING")


@timed("n-1: other work of the calculation")
def calculate_n1(app, study_case, qds, request, records, ready, logger, study_time_state, result_objects, grid='qds'):
    """Phase 1 of n-1 and, if requested, (n-1)' for every ready planning case: {case id: entry}.

    Every sweep is kept as a copy (OA_<stamp>_<case>_N1 and _N1P) and
    read in phase 2. A case that cannot be calculated gets status NOT
    EVALUATED with the reason and the others continue; a state that cannot be
    restored stops the run. Cases with the same outages and windows share one
    calculation.
    """
    prime = N1_PRIME in (request.get('assessments') or ())
    alone = n1_prime_alone(request.get('assessments'))
    # With n-0 the n-1 study times are the QDS steps; without it (n-1 only) the caller passes the n-1 time grid.
    grid = qds_grid(qds) if grid == 'qds' else grid
    command, reason = _n1_command(app, study_case, grid, logger, request.get('network_stages') or ())
    if reason:
        logger.write("CALCULATION", "n-1/(n-1)' is not evaluated: {}.".format(reason), 4, "WARNING")
        return {plan['id']: dict({'status': 'NOT EVALUATED', 'reason': reason, 'times': 0},
                                 **({'kind': N1_PRIME_ALONE} if alone else {})) for plan in ready}
    equipment = contingency_equipment(command)
    filtered = excluded_contingencies(equipment)
    excluded = [outage for outage, _ in equipment
                if object_key(outage) in filtered and safe_attr(outage, 'outserv', 0) in (0, False)]
    elements_of = {object_key(outage): {object_key(element) for element in elements} for outage, elements in equipment}
    names = {object_key(outage): object_name(outage) for outage, _elements in equipment}
    logger.write("CALCULATION", "{} with contingency analysis '{}': {} contingencies, {} set to 'Not analysed' for the "
                 "run by the {}.".format(N1_PRIME + (" without n-1" if alone else " against n-1") if prime else N1_REFERENCE, object_name(command),
                                         len(equipment), len(excluded), n1_filter_text()), 4)
    if current_setting('n1_parallel_sweep'):
        logger.write("CALCULATION", "Parallel computation of the time sweep [{}] is on for the n-1/(n-1)' runs, as "
                     "chosen; put back after each run.".format(N1_PARALLEL_SWEEP_OPTION), 4, verbosity=LOG_DETAILED)
    if excluded:
        logger.detail("Not analysed for the run: {}.".format(clip_text(", ".join(
            "{} ({})".format(object_name(outage), filtered[object_key(outage)]) for outage in excluded), 600)), verbosity=LOG_DETAILED)
    if grid is not None:
        _warn_about_memory(app, ready, grid, len(equipment) - len(excluded), prime and not alone, logger)
    entries, references, done = {}, {}, {}
    for number, plan in enumerate(ready, 1):
        if plan['fingerprint'] in done:
            entries[plan['id']] = done[plan['fingerprint']]
            continue
        logger.case("n-1/(n-1)' · Case {} · {} ({} of {})".format(plan['id'], plan['name'], number, len(ready)))
        started = time.monotonic()

        def screen(method, times, sides, plan):
            began = time.monotonic()
            if method == N1_METHOD_SERIES:      # `sides` = [(level, active outage keys)]
                with run_state.RUN_STATS.measure("n-1: DC time series"):
                    found = n1_time_series.estimate_time_series(app, study_case, qds, command, times, grid[2], sides,
                                                                own_records, plan['windows'], excluded, say,
                                                                request.get('network_stages') or ())
                say('{} took {:.1f}s.'.format(N1_METHOD_NAMES[method], time.monotonic() - began))
                return found
            with run_state.RUN_STATS.measure("n-1: screening"):
                found = n1_screening.screen_n1_e(app, study_case, qds, command, times, grid[2], sides, own_records,
                                    plan['windows'], excluded, say, request.get('network_stages') or ())
            say('{} took {:.1f}s: {} of {} study time(s) are calculated in AC, with every contingency.'.format(
                N1_METHOD_NAMES[method], time.monotonic() - began, len(found), len(times)))
            return found

        def say(message):
            logger.write("CALCULATION", message, 4, "WARNING" if message.startswith('WARNING') else "INFO",
                         verbosity=n1_message_level(message))
        try:
            with case_outages(plan, records, logger) as own:
                own_records = own
                entry = calculate_n1_case(command, plan, request, own, grid, excluded, prime, references,
                                          (study_case, result_objects.name_for(plan['id']), result_objects.study_mark()), notify=say, screen=screen)
        except StateRestoreError:
            raise
        except OutageAssessmentError as exc:
            entry = {'status': 'NOT EVALUATED', 'reason': str(exc), 'times': 0, 'error': exc}
        except Exception as exc:  # PowerFactory refused a read; the other cases are not affected
            entry = {'status': 'NOT EVALUATED', 'reason': UNEXPECTED.format('calculation', _friendly_exception(exc)),
                     'times': 0}
        clock_errors = _restore_study_time_after_run(study_time_state, logger)
        if clock_errors:
            raise OutageAssessmentError("The initial Study Case time could not be restored after the n-1/(n-1)' run of {}: {}.".format(
                plan['id'], "; ".join(clock_errors)))
        if alone and entry['status'] != 'CALCULATED':
            entry['kind'] = N1_PRIME_ALONE
        if entry['status'] == 'CALCULATED':
            cut = {names[key] for keys in entry['cut_off'].values() for key in keys} if prime else ()
            if cut:
                logger.write("CALCULATION", "(n-1)': not applicable, cut off by the planned outages of case {}: {}.".format(
                    plan['id'], clip_text(', '.join(sorted(cut, key=str.casefold)), 600)), 4)
            entry.update(elements_of=elements_of, names=names, filtered_out=dict(filtered),
                         defined=analysed_contingencies(equipment, filtered))
            for kind, sweep in ((N1_REFERENCE, entry['reference']), (N1_PRIME, entry['scenario'])):
                if sweep and sweep.get('applied'):
                    logger.detail("{}: {}".format(kind, sweep['applied']), verbosity=LOG_DETAILED)
                    logger.detail("{}: time sweep read back before the run: {}".format(kind, sweep.get('settings', '-')), verbosity=LOG_DETAILED)
                    logger.detail("{}: study times calculated: {}".format(kind, times_text(sweep.get('calculated_times') or ())), verbosity=LOG_DETAILED)
            logger.detail("Calculated at {} study time(s) in {:.1f}s.".format(entry['times'], time.monotonic() - started))
        elif entry.get('dc_series'):
            for text, warning in n1_time_series.series_lines(entry['dc_series']):
                logger.write("CALCULATION", text, 4, "WARNING" if warning else "INFO")
            if not request.get('html_report'):
                logger.write("CALCULATION", "The estimates of the DC time series are only in this log: no HTML report was "
                             "chosen.", 4, "WARNING")
        else:
            logger.detail("n-1/(n-1)' not evaluated: {}".format(entry['reason']), "WARNING")
            log_error_details(logger, entry.pop('error', None), "WARNING")
        entries[plan['id']] = done[plan['fingerprint']] = entry
    return entries


def n1_message_level(message):
    """What a long n-1 run shows at the standard level: each calculation as it starts and ends, and how far a long evaluation
    is; the rest is detail."""
    return LOG_STANDARD if message.startswith(('Calculating ', 'Finished ', 'Still ', 'WARNING')) else LOG_DETAILED


def _attempt(entry, work):
    """What `work` returns; a failure becomes the entry of this case, the others are not affected."""
    try:
        return work()
    except OutageAssessmentError as exc:
        reason = str(exc)
    except Exception as exc:  # PowerFactory refused a read
        reason = UNEXPECTED.format('evaluation', _friendly_exception(exc))
    return {'status': 'NOT EVALUATED', 'reason': reason, 'times': 0, 'kind': entry.get('kind')}


def _log_evaluation(entry, evaluated, logger):
    for line in evaluated.get('details') or ():
        logger.detail(line)
    if evaluated['status'] == 'EVALUATED':
        logger.detail("{} at {} study time(s).".format(evaluated['summary'], evaluated['times']))
    elif entry.get('status') == 'CALCULATED':
        logger.detail("n-1/(n-1)' not evaluated: {}".format(evaluated['reason']), "WARNING")


@timed("n-1: other work of the evaluation")
def evaluate_n1(entries, request, ready, results, logger):
    """Phase 2 of n-1: read every kept n-1 result and classify; the entry goes to result['n1'].

    With EXTERNAL_PROCESSES a second process compares one case while PowerFactory reads the next, if the memory holds both.
    """
    by_id = {result['id']: result for result in results}
    done, waiting = {}, None
    without_ref = find_reference(results) is None

    def notify(message):
        logger.write("EXTRACTION", message, 6, "WARNING" if message.startswith('WARNING') else "INFO",
                     verbosity=n1_message_level(message))

    def finish(heading=False):
        """Complete the case whose comparison still runs."""
        nonlocal waiting
        if waiting is None:
            return
        entry, title, pending = waiting
        evaluated = done[id(entry)] = _attempt(entry, pending.result)
        waiting = None
        if heading:
            logger.case(title + ' · result')
        _log_evaluation(entry, evaluated, logger)

    run_state.RUN_CONTEXT['say'] = notify
    try:
        for plan in ready:
            entry = entries.get(plan['id'])
            if entry is None or plan['id'] not in by_id or id(entry) in done:
                continue
            title = "n-1/(n-1)' evaluation · Case {} · {}".format(plan['id'], plan['name'])
            if waiting is not None and memory_problem(waiting[2].memory()):
                finish()
            if entry.get('status') == 'CALCULATED':
                logger.case(title)
            found = _attempt(entry, lambda entry=entry, plan=plan: evaluate_n1_case(
                entry, plan, entry.get('elements_of') or {}, request.get('run_id') or '', notify=notify, wait=False,
                without_ref=without_ref))
            if waiting is not None:
                finish(heading=True)
                logger.case(title)
            done[id(entry)] = found
            if isinstance(found, PendingCase):
                waiting = (entry, title, found)
            else:
                _log_evaluation(entry, found, logger)
        finish()
    finally:
        run_state.RUN_CONTEXT.pop('say', None)
        if waiting is not None:
            waiting[2].stop()
    for plan in ready:
        entry, result = entries.get(plan['id']), by_id.get(plan['id'])
        if entry is not None and result is not None:
            result['n1'] = dict(done[id(entry)])
