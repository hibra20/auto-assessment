"""Finding the kept results that match the current request."""

from __future__ import annotations

from ..config import (
    N1_PRIME, N1_PRIME_ALONE, N1_REFERENCE, REFERENCE_CASE_ID, REFERENCE_NAME, n1_prime_alone,
    n1_wanted)
from ..state import timed
from ..runtime.errors import OutageAssessmentError
from ..settings import setting_value
from ..runtime.logger import LOG_COMPACT
from ..pf.objects import _contents, object_description, object_key, object_name
from ..core.operation import outage_windows
from ..qds.store import result_fingerprint, run_prefix
from ..qds.run import _case_info, reference_fingerprint
from ..n1.results import N1_COMMAND_CLASS
from ..n1.contingencies import contingency_equipment, excluded_contingencies
from ..n1.describe import N1_WORST_TIME_MARK, n1_filter_of, n1_study_times, recording_limits_of
from ..n1.sweep import N1_ADDED_SUFFIX, N1_RETRY_SUFFIX


def _kept_sweep(objects, name, window_times):
    """The kept n-1 result `name` with its further blocks <name>_2, <name>_3, ... for a later evaluation."""
    found = [objects[name]]
    while '{}_{}'.format(name, len(found) + 1) in objects:
        found.append(objects['{}_{}'.format(name, len(found) + 1)])
    parts = [{'kept': obj, 'recording_limits': recording_limits_of(obj)} for obj in found]
    sweep = dict(parts[0], window_times=window_times) if len(parts) == 1 else {
        'parts': parts, 'window_times': window_times}
    if N1_WORST_TIME_MARK in object_description(objects[name]):
        sweep['chosen_times'] = True
    if name + N1_RETRY_SUFFIX in objects:
        # The repetition calculated only some of the study times, so its own are not checked against the windows.
        sweep['retry'] = _kept_sweep(objects, name + N1_RETRY_SUFFIX, None)
    if name + N1_ADDED_SUFFIX in objects:
        sweep['added'] = _kept_sweep(objects, name + N1_ADDED_SUFFIX, None)
    return sweep


def _not_usable(obj, level, plan, stamp):
    """Why the kept n-1 result `obj` does not answer for `plan`; '' when it does."""
    if obj is None:
        return 'the run {} kept no {} result for this case'.format(stamp, level)
    if result_fingerprint(obj) is None:
        return 'its kept {} result has no verifiable fingerprint; calculate again'.format(level)
    if result_fingerprint(obj) != plan['fingerprint']:
        return 'its outages or windows changed since the run {}; calculate again'.format(stamp)
    return ''


@timed("find kept results")
def kept_runs(study_case, stamp, request, ready, logger, grid=None, n0=True, part=''):
    """Phase 1 without a calculation: the runs and n-1 entries from the result objects of an earlier run.

    Every object is found by its name OA_<stamp>_<case>, with a study OA_<stamp>_<part>_<case>; a case whose
    outages or windows changed since (another fingerprint) or whose object is
    missing is not evaluated, with the reason. A changed REF stops the run.
    """
    objects = {object_name(obj): obj for obj in _contents(study_case, '*.ElmRes')}
    prefix = run_prefix(stamp, part)
    logger.write("CALCULATION", "Re-evaluating the kept results of the run {}: no calculation, PowerFactory is not "
                 "changed.".format(stamp), 4, verbosity=LOG_COMPACT)
    runs = []
    if setting_value('run_reference') and n0:
        obj = objects.get(prefix + REFERENCE_CASE_ID)
        if obj is None:
            raise OutageAssessmentError("The run {} kept no reference result object '{}'.".format(stamp, prefix + REFERENCE_CASE_ID))
        if result_fingerprint(obj) is None:
            raise OutageAssessmentError('The kept reference has no verifiable fingerprint. Calculate again.')
        if result_fingerprint(obj) != reference_fingerprint(request):
            raise OutageAssessmentError("The fixed background outages changed since the run {}, so its reference does not fit "
                                "the cases any more. Calculate again.".format(stamp))
        runs.append({'id': REFERENCE_CASE_ID, 'name': REFERENCE_NAME, 'snapshot': obj, 'elapsed': 0.0,
                     'result_object': object_name(obj), 'description': 'Kept reference of the run {}.'.format(stamp),
                     'run_note': 'evaluated from the kept result object'})
    found_by_fingerprint = {}
    n1 = {}
    prime = N1_PRIME in (request.get('assessments') or ())
    analyses = [contingency_equipment(command) for command in _contents(study_case, '*.' + N1_COMMAND_CLASS)]
    contingencies = [pair for equipment in analyses for pair in equipment]
    elements_of = {object_key(outage): {object_key(element) for element in elements} for outage, elements in contingencies}
    filtered = excluded_contingencies(contingencies)
    background = request.get('background') or []
    fixed = {record['key'] for record in background}
    n1_by_fingerprint = {}
    for plan in ready:
        info = _case_info(plan)
        obj = objects.get(prefix + plan['id'])
        if n0 and obj is None and plan['fingerprint'] in found_by_fingerprint:
            runs.append({'id': plan['id'], 'plan': plan, 'reuse_of': found_by_fingerprint[plan['fingerprint']]})
            n1[plan['id']] = n1.get(found_by_fingerprint[plan['fingerprint']], {'status': 'NOT EVALUATED',
                                                                                'reason': 'no kept n-1 result', 'times': 0})
            continue
        if not n0:
            pass  # n-1 only: no QDS result object is read
        elif obj is None:
            runs.append(dict(info, failed="the run {} kept no result object '{}'".format(stamp, prefix + plan['id'])))
        elif result_fingerprint(obj) is None:
            runs.append(dict(info, failed='its kept result has no verifiable fingerprint; calculate again',
                             result_object=object_name(obj)))
        elif result_fingerprint(obj) != plan['fingerprint']:
            runs.append(dict(info, failed="its outages or windows changed since the run {}; calculate again".format(stamp),
                             result_object=object_name(obj)))
        else:
            found_by_fingerprint[plan['fingerprint']] = plan['id']
            runs.append(dict(info, snapshot=obj, elapsed=0.0, result_object=object_name(obj),
                             run_note='evaluated from the kept result object of the run {}'.format(stamp)))
        if not n1_wanted(request.get('assessments')):
            continue
        alone = n1_prime_alone(request.get('assessments'))
        reference, scenario = objects.get(prefix + plan['id'] + '_N1'), objects.get(prefix + plan['id'] + '_N1P')
        if reference is None and scenario is None and plan['fingerprint'] in n1_by_fingerprint:
            # Cases with the same outages and windows share one calculation, kept under the first of them.
            n1[plan['id']] = n1_by_fingerprint[plan['fingerprint']]
            continue
        kind = N1_PRIME_ALONE if alone else N1_PRIME if prime else N1_REFERENCE
        used = ([] if alone else [(N1_REFERENCE, reference)]) + ([(N1_PRIME, scenario)] if prime else [])
        reason = next((_not_usable(obj, level, plan, stamp) for level, obj in used if _not_usable(obj, level, plan, stamp)), '')
        if reason:
            n1[plan['id']] = {'status': 'NOT EVALUATED', 'times': 0, 'kind': kind, 'reason': reason}
            continue
        window_times = n1_study_times([plan['windows'][record['key']] for record in plan['members']], grid) if grid else None
        records = background + plan['members']
        active = fixed | {record['key'] for record in plan['members']}
        n1[plan['id']] = n1_by_fingerprint[plan['fingerprint']] = {
            'status': 'CALCULATED', 'times': 0, 'elements_of': elements_of, 'filtered_out': filtered, 'analyses': analyses,
            'off': {level: outage_windows(records, keys, plan['windows'])
                    for level, keys in ((N1_REFERENCE, fixed), (N1_PRIME, active))},
            'calculated_with': n1_filter_of(scenario if alone else reference), 'kind': kind,
            'reference': None if alone else _kept_sweep(objects, prefix + plan['id'] + '_N1', window_times),
            'scenario': _kept_sweep(objects, prefix + plan['id'] + '_N1P', window_times) if prime else None}
    return runs, n1
