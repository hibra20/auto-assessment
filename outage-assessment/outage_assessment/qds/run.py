"""Quasi-dynamic simulation of the reference and of the planning cases."""

from __future__ import annotations

import hashlib
import json
import time

from .. import state as run_state
from ..config import PLANNED_OUTAGE_OPTION, QDS_OPTION_ATTRIBUTES, REFERENCE_CASE_ID, REFERENCE_NAME
from ..values import _format_pf_time, clip_text, period_text, states_text
from ..state import RUN_CONTEXT, timed
from ..runtime.errors import OutageAssessmentError, REFUSED_HINT, RecordingError, _friendly_exception
from ..runtime.logger import LOG_COMPACT, LOG_DETAILED, log_error_details
from ..pf.objects import (
    _format_setting_value, _read_setting, _same_object, _set_scalar_attribute, attribute_label,
    class_name, object_name, return_code, safe_attr)
from ..pf.restore import StateGuard, StateRestoreError, _format_study_time, _restore_study_time_after_run
from ..pf.outages import switch_changes_text, switch_states
from .period import _step_words, qds_period, qds_period_source, qds_step
from .store import _case_result_object, mark_result_object
from .recording import check_recording, ensure_default_variables, monitor_text
from .outages import _active_text, _isolate_outages, applied_text, case_outages


def _calculate_qds(app, study_case, qds, case_id, name, run_guard, logger, result_objects,
                   fingerprint='', announce=True):
    """Phase 1 for one run: the QDS as configured, then a kept copy of its result object. Returns the run.

    PowerFactory writes a QDS into its own result object of the study case
    (it creates one with its default variable selection when the bound object
    has none) and overwrites it with the next run. Outage Assessment therefore keeps
    every run as a copy made right after it, named OA_<stamp>_<case>.
    Nothing is read here. `run_guard` puts back at the end of the run what stays changed until then.
    """
    if announce:
        logger.case("Case {} \u00b7 {}".format(case_id, name), verbosity=LOG_DETAILED)
    logger.write(
        "CALCULATION",
        "Starting {} with the active ComStatsim settings; only the "
        "'Planned Outages' option and the outages' 'Ignored' flags "
        "differ between the cases.".format(case_id), 4, verbosity=LOG_DETAILED)
    progress = RUN_CONTEXT.setdefault('progress', [0, 0])
    progress[0] += 1
    counter = "[{}/{}]".format(progress[0], max(progress))
    logger.write("CALCULATION", "{} {} \u00b7 {}: calculating (quasi-dynamic simulation) ...".format(counter, case_id, name), 4)
    with run_state.RUN_STATS.measure("read switch states"):
        switches_before = switch_states(app)
    started = time.monotonic()
    try:
        returned = qds.Execute()
    except Exception as exc:
        run_state.RUN_STATS.add("QDS calculation (PowerFactory)", time.monotonic() - started)
        raise OutageAssessmentError(
            "{} calculation was interrupted or failed: {}. {}".format(
                case_id, _friendly_exception(exc), REFUSED_HINT)) from None
    elapsed = time.monotonic() - started
    run_state.RUN_STATS.add("QDS calculation (PowerFactory)", elapsed)
    run_state.RUN_STATS.case_add(case_id, "calculation", elapsed)
    run_state.RUN_STATS.count("qds_runs")
    code = return_code(returned)
    if code is None or code != 0.0:
        raise OutageAssessmentError(
            "{} calculation ended after {:.1f}s with {}. Review the "
            "PowerFactory calculation messages and QDS configuration.".format(
                case_id, elapsed,
                "an unreadable return value" if code is None
                else "error code {:g}".format(code)))
    known, produced = _read_setting(qds, "results")
    if not known:
        raise OutageAssessmentError("{} was calculated, but ComStatsim.results could not be read afterwards.".format(case_id))
    if produced is None:
        produced, returned = _bind_empty_result(study_case, qds, case_id, run_guard, logger)
        elapsed = time.monotonic() - started
    if produced is None or class_name(produced) != "ElmRes":
        raise OutageAssessmentError(
            "{} was calculated, but ComStatsim.results names no result object afterwards.".format(case_id),
            details=["ComStatsim.results after the run: {}".format(
                "none" if produced is None else "{} ({})".format(object_name(produced), class_name(produced)))])
    logger.write(
        "CALCULATION", "{} {} done in {:.1f} s.".format(counter, case_id, elapsed), 4, verbosity=LOG_COMPACT)
    with run_state.RUN_STATS.measure("read switch states"):
        changed = switch_changes_text(switches_before, switch_states(app))
    if changed:
        logger.detail("Switches in another state after the QDS than before it ({}): {}. PowerFactory left them so; "
                      "Outage Assessment does not change switches.".format(len(changed), clip_text(", ".join(changed), 400)),
                      "WARNING")
    elif switches_before:
        logger.detail("Switch states after the QDS: all {} switches as before it.".format(len(switches_before)), verbosity=LOG_DETAILED)
    else:
        logger.detail("Switch states could not be read (no ElmCoup/StaSwitch with on_off).", verbosity=LOG_DETAILED)
    with run_state.RUN_STATS.measure("keep a copy of each QDS result"):
        snapshot = _case_result_object(study_case, produced, case_id, result_objects.name_for(case_id))
    result_objects.append(snapshot, case_id)
    logger.detail("PowerFactory wrote {} into '{}'; kept as '{}' ({}).".format(
        case_id, object_name(produced), object_name(snapshot), monitor_text(snapshot)), verbosity=LOG_DETAILED)
    mark_result_object(snapshot, case_id, fingerprint, result_objects.study_mark())
    if not RUN_CONTEXT.get('recording_checked'):
        RUN_CONTEXT['recording_checked'] = True
        check_recording(snapshot, produced, qds, case_id, logger)
    return {"id": case_id, "name": name, "snapshot": snapshot, "elapsed": elapsed,
            "result_object": object_name(snapshot)}


# Name of the result object Outage Assessment creates when ComStatsim.results is empty and PowerFactory binds none.
EMPTY_RESULT_NAME = 'Quasi-Dynamic Simulation AC'


def _bind_empty_result(study_case, qds, case_id, run_guard, logger):
    """ComStatsim.results was empty and PowerFactory bound nothing: an empty ElmRes, bound, and the run once more.

    The object stays bound after the run, as one created by hand would; the next runs use it. Returns the
    result object and the return value of the repeated run.
    """
    with StateGuard() as guard:
        try:
            created = guard.create(study_case, 'ElmRes', EMPTY_RESULT_NAME, "empty result object of the QDS")
        except Exception:
            created = None
        if created is None or not guard.set(qds, 'results', created, "ComStatsim.results") or not _same_object(
                safe_attr(qds, 'results'), created):
            raise OutageAssessmentError("{} was calculated, but ComStatsim.results stays empty and no result object could be "
                                "created and bound in the study case.".format(case_id),
                                hint="Bind a result object to the quasi-dynamic simulation once, then run again.")
        guard.keep()
    logger.write("CALCULATION", "PowerFactory bound no result object, so Outage Assessment created the empty result object "
                 "'{}' in the study case and bound it to ComStatsim.results (it stays bound). {} is calculated "
                 "once more into it.".format(object_name(created), case_id), 4, "WARNING")
    # Without a variable selection PowerFactory records only its status columns.
    ensure_default_variables(run_guard, created, logger)
    try:
        returned = qds.Execute()
    except Exception as exc:
        raise OutageAssessmentError("{} calculation was interrupted or failed: {}. {}".format(
            case_id, _friendly_exception(exc), REFUSED_HINT)) from None
    code = return_code(returned)
    if code is None or code != 0.0:
        raise OutageAssessmentError("{} calculation into the new result object ended with {}.".format(
            case_id, "an unreadable return value" if code is None else "error code {:g}".format(code)))
    run_state.RUN_STATS.count("qds_runs")
    return safe_attr(qds, 'results'), returned


@timed("describe the run")
def _log_qds_settings(qds, study_time_state, logger):
    """Step 2: the settings of the quasi-dynamic simulation as one block; what Outage Assessment changes is said."""
    found, kind = _read_setting(qds, "calcPeriod")
    step = qds_step(qds)
    fields = [("Kind of time period [calcPeriod]", _format_setting_value(kind) if found else "not exposed"),
              ("Time step [stepSize, stepUnit]", "{} {}".format(*_step_words(step)) if step else "not readable")]
    period_start, period_end = qds_period(qds)
    fields.append(("Simulated period", "{} .. {} [{}]".format(_format_pf_time(period_start), _format_pf_time(period_end),
                                                              qds_period_source(qds))
                   if period_start is not None else "not readable ({})".format(qds_period_source(qds))))
    for attribute in ("iopt_maint", "ciopt_maint", "iopt_action", "iopt_rep"):
        found, value = _read_setting(qds, attribute)
        if found:
            fields.append(("{} [{}]".format(attribute_label(qds, attribute) or "Planned outages", attribute),
                           _format_setting_value(value)))
    fields.append(("Initial study time", _format_study_time(study_time_state["date"], study_time_state["time"])))
    logger.fields("Quasi-dynamic simulation (ComStatsim)", fields, verbosity=LOG_DETAILED)
    logger.detail("These are the values stored in ComStatsim. For the run Outage Assessment sets 'Planned Outages' and, "
                  "from the outages of the cases, the period, and, if set in Settings, the time step; "
                  "everything is restored afterwards.", verbosity=LOG_DETAILED)
    option_names = set(QDS_OPTION_ATTRIBUTES)
    try:
        option_names.update(
            name for name in dir(qds) if name.startswith("iopt_"))
    except Exception:
        pass
    options = []
    for attribute in sorted(option_names):
        found, value = _read_setting(qds, attribute)
        if found:
            options.append("{}={}".format(
                attribute, _format_setting_value(value)))
    logger.write(
        "SETTINGS",
        "Calculation options: {}".format(
            ", ".join(options) if options else "<no exposed iopt_* attributes>"),
        2, verbosity=LOG_DETAILED)
    if period_start is None:
        logger.write(
            "SETTINGS",
            "Simulated period is not readable from this ComStatsim ({}); planned "
            "outages will be judged against the reference time axis.".format(qds_period_source(qds)), 2, "WARNING")


@timed("prepare the QDS runs")
def _calculate_reference(app, study_case, qds, request, records, run_guard, logger,
                         result_objects, study_time_state):
    """Phase 1 for REF: R0 without planned outages, or Rfix with exactly the fixed outages."""
    background = request["background"]
    name = REFERENCE_NAME if not background else "Reference (fixed outages)"
    if not background:
        if not _set_scalar_attribute(qds, PLANNED_OUTAGE_OPTION, 0):
            raise OutageAssessmentError(
                "The 'Planned Outages' option [{}] could not be switched off, so a reference free of planned "
                "outages could not be guaranteed. No calculation was started.".format(PLANNED_OUTAGE_OPTION))
        result = _calculate_qds(app, study_case, qds, REFERENCE_CASE_ID, name, run_guard, logger, result_objects,
                                reference_fingerprint(request))
        result.update(description="Network state without planned outages.", run_note="iopt_maint=0: no planned outage applied")
    else:
        if not _set_scalar_attribute(qds, PLANNED_OUTAGE_OPTION, 1):
            raise OutageAssessmentError("The 'Planned Outages' option [{}] could not be switched on for the reference with "
                                "fixed outages. No calculation was started.".format(PLANNED_OUTAGE_OPTION))
        logger.case("Case {} · {}".format(REFERENCE_CASE_ID, name), verbosity=LOG_DETAILED)
        logger.detail("Fixed outages active in the reference and in every case: {}".format(
            ", ".join(record["name"] for record in background)), verbosity=LOG_DETAILED)
        with StateGuard() as guard:
            _isolate_outages(guard, {record["key"] for record in background}, records, "the reference")
            logger.detail(applied_text(qds, records), verbosity=LOG_DETAILED)
            result = _calculate_qds(app, study_case, qds, REFERENCE_CASE_ID, name, run_guard, logger,
                                    result_objects, reference_fingerprint(request), announce=False)
        result.update(description="Network state with the fixed planned outages.",
                      run_note="iopt_maint=1; " + _active_text(None, background))
    clock_errors = _restore_study_time_after_run(study_time_state, logger)
    if clock_errors:
        raise OutageAssessmentError("The initial Study Case time could not be restored after REF: {}. The case runs were "
                            "not started.".format("; ".join(clock_errors)))
    return result


def reference_fingerprint(request):
    """Identity of the reference, including the windows of its fixed background outages."""
    background = sorted((record['key'], tuple(record['window'])) for record in request['background'])
    if not background:
        # R0 has no time-dependent background; its existing result identity remains valid.
        return hashlib.sha1(b'').hexdigest()[:12]
    return hashlib.sha256(json.dumps(background, separators=(',', ':')).encode('utf-8')).hexdigest()[:16]


def _case_info(plan):
    return {"id": plan["id"], "name": plan["name"], "kind": "planning_case", "plan": plan,
            "description": plan.get("description") or "Planned outages: {}.".format(
                ", ".join(record["name"] for record in plan["members"]))}


@timed("prepare the QDS runs")
def _calculate_case(app, study_case, qds, plan, request, records, run_guard, logger, result_objects,
                    study_time_state):
    """Phase 1 for one planning case with all its outages: the run, or a failed run with its reason.

    A state that cannot be restored stops the whole run.
    """
    background = request["background"]
    info = _case_info(plan)
    logger.case("Case {} · {}".format(plan["id"], plan["name"]), verbosity=LOG_DETAILED)
    logger.detail(verbosity=LOG_DETAILED, message="Outages: {}".format("; ".join("{} ({})".format(
        record["name"], period_text(*(_format_pf_time(value) for value in plan["windows"][record["key"]])) or "unknown window")
        for record in plan["members"])))
    if plan.get("states"):
        logger.detail("Network states: {}".format(clip_text(states_text(plan), 300)), verbosity=LOG_DETAILED)
    active = {record["key"] for record in plan["members"]} | {record["key"] for record in background}
    note = "iopt_maint=1; " + _active_text(plan, background)
    try:
        with case_outages(plan, records, logger) as own, StateGuard() as guard:
            _isolate_outages(guard, active, own, "case " + plan["id"])
            logger.detail(applied_text(qds, own), verbosity=LOG_DETAILED)
            run = _calculate_qds(app, study_case, qds, plan["id"], plan["name"], run_guard, logger,
                                 result_objects, plan["fingerprint"], announce=False)
        run.update(info, run_note=note)
    except (StateRestoreError, RecordingError):
        raise
    except OutageAssessmentError as exc:
        logger.write("CALCULATION", "{} could not be calculated: {}".format(plan["id"], exc), 4, "ERROR")
        log_error_details(logger, exc)
        run = dict(info, failed=str(exc), run_note=note, result_object=result_objects.by_case.get(plan["id"], ""))
    clock_errors = _restore_study_time_after_run(study_time_state, logger)
    if clock_errors:
        raise OutageAssessmentError(
            "The initial Study Case time could not be restored after {}: {}. "
            "The next case was not started.".format(plan["id"], "; ".join(clock_errors)))
    return run
