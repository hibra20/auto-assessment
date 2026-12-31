"""One complete run from the request to the published report."""

from __future__ import annotations

import contextlib
import time

from .. import config as script_config
from .. import state as run_state
from ..report import payload as report_payload
from . import request as app_request
from ..config import (
    CLASSIFICATION_VERSION, N1_METHOD_E, N1_METHOD_SERIES, N1_PRIME, PLANNED_OUTAGE_OPTION, PLAN_READY, SNAPSHOT_PREFIX, n1_prime_alone, n1_wanted)
from ..contract import TABLES
from ..version import VERSION_TEXT
from ..values import _format_pf_time
from ..runtime.stats import RunStats
from ..state import RUN_CONTEXT, reset_run_context
from ..runtime.errors import OutageAssessmentError
from ..runtime.environment import external_processes, wait_for_numerical_packages
from ..settings import SETTINGS_VERSION, activate_settings, current_setting, overrides_text, setting_value
from ..runtime.logger import LOG_COMPACT, LOG_DETAILED, LOG_STANDARD, RunLogger, log_run_summary, set_log_level
from ..pf.objects import (
    _format_setting_value, _read_setting, _set_scalar_attribute, class_name, grid_scope_text, object_key, object_name, safe_attr)
from ..pf.columns import COLUMN_BUFFER_NAME, close_column_buffer, open_column_buffer
from ..pf.messages import watched
from ..pf.restore import (
    RESTORE_OPTION, RESTORE_PERIOD, RESTORE_STUDY_TIME, RESTORE_VARIABLES, StateGuard, _capture_study_time,
    _format_study_time, _log_kept_results, _log_results_binding, restore_run)
from ..pf.outages import classify_planned_outages
from ..core.cases import apply_reference, n0_skipped_case
from ..core.judgement import judge_cases
from ..planning.topology import read_network_variations, set_aside_stages
from ..planning.scope import contingency_scope_text, project_grids
from ..planning.case_config import assessments_text
from ..planning.requests import assign_definitions
from ..qds.period import (
    follow_outage_statuses, qds_period, qds_period_source, qds_period_text, qds_time_info, set_qds_span, set_qds_step,
    span_grid)
from ..qds.store import ResultStore, kept_studies
from ..qds.recording import divide_parallel_work, enable_parallel_computation, ensure_default_variables
from ..qds.run_size import check_run_size
from ..qds.run import _calculate_case, _calculate_reference, _case_info, _log_qds_settings
from ..qds.effects import release_values
from ..qds.evaluate import evaluate_runs
from ..n1.contingencies import defined_contingencies, n1_filter_text
from ..n1.describe import n1_only_grid
from ..n1.run import calculate_n1, evaluate_n1
from ..report.cases import _reference_text
from ..report.publish import publish_report, validate_payload
from ..html_report.launch import start_html_report, target_folder, work_folder
from ..core.profiles import report_profiles
from ..core.key_figures import report_key_figures
from ..core.study_times import report_study_times
from ..core.network_states import report_stages
from .request import _generated_by, read_once, saved_log_level
from .log_results import _log_context, _log_findings, _log_plan, _log_results
from ..runtime.dashboard import announce_export, export_to_dashboard, native_results
from .kept_runs import kept_runs


def write_html_report(payload, request, project, logger, results=()):
    """Write the HTML report or start the program that does, if it was asked for. The run does not depend on it."""
    if not request.get("html_report"):
        return
    try:
        study = request.get("study_name") or ""
        folder, problem = target_folder(request.get("html_folder"), study or project)
        if problem:
            logger.write("REPORT", "The HTML report cannot be saved there ({}). It goes to {} instead.".format(
                problem, folder), 7, "WARNING")
        with run_state.RUN_STATS.measure("hand over the HTML report"):
            path = start_html_report(payload, study or project, request["run_id"], request.get("html_open"), folder,
                                     {"study": study, "profiles": report_profiles(results),
                                      "key_figures": report_key_figures(results),
                                      "study_times": report_study_times(results, request.get("background") or [],
                                                                        request.get("network_stages") or ()),
                                      "network_stages": report_stages(request.get("network_stages")),
                                      "dc_series": [dict(result["n1"]["dc_series"], case=result["name"])
                                                    for result in results
                                                    if (result.get("n1") or {}).get("dc_series")]})
    except Exception as exc:
        logger.write("REPORT", "The HTML report could not be written ({}: {}). The calculation and the PowerFactory report "
                     "are not affected.".format(type(exc).__name__, exc), 7, "WARNING")
        return
    if not external_processes():
        logger.write("REPORT", "Interactive HTML report: {}.".format(path), 7, verbosity=LOG_COMPACT)
        return
    logger.write("REPORT", "A separate program is writing the interactive HTML report: {} (if it is missing after a minute, "
                 "the .log file in {} says why).".format(path, work_folder()), 7, verbosity=LOG_COMPACT)


def log_reading(app, logger, what):
    """Say what is read next, before it is read: when PowerFactory takes long, the last line names the reason."""
    logger.write("CASES", "Reading {} ...".format(what), 3)
    with contextlib.suppress(Exception):
        app.GetOutputWindow().Flush()


def run_outcome(results):
    """(stage, first sentence) of the closing message: INCOMPLETE when PowerFactory failed at n-1 study times."""
    cases = [result['id'] for result in results if (result.get('n1') or {}).get('uncalculated')]
    if not cases:
        return "COMPLETE", ""
    return "INCOMPLETE", ("PowerFactory did not calculate every n-1/(n-1)' study time of case(s) {}: their n-1 results are "
                          "not complete, see the warnings above. ".format(", ".join(cases)))


def execute_outage_assessment(app, consumer=None):
    """Execute one assessment in the active PowerFactory study case.

    Resolve and validate the request before calculation. Keep native results,
    restore written settings, then evaluate and publish the report tables.
    Return table row counts; a standalone run returns the built counts without
    publication. Cancellation and runtime failures propagate to the entry point.

    With a `consumer` the run ends after the calculation: once PowerFactory is restored it gets the native results
    (native_results) and what it returns is returned. Nothing is evaluated or published then.
    """
    run_state.RUN_STATS = RunStats()
    reset_run_context()
    RUN_CONTEXT['consumer'] = consumer is not None
    set_log_level(saved_log_level(app))
    logger = RunLogger(app)
    logger.step(1, "Setup")
    logger.write(
        "STARTUP", "Outage Assessment publisher {} started.".format(VERSION_TEXT), 1, verbosity=LOG_COMPACT)
    logger.write("STARTUP", "Outage Assessment evaluates {}.".format(
        "in Python processes beside PowerFactory" if external_processes() else "inside PowerFactory, without other processes"), 1)
    script = app.GetCurrentScript()
    study_case = app.GetActiveStudyCase()
    if script is None:
        raise OutageAssessmentError("No active ComPython script was found.")
    if study_case is None:
        raise OutageAssessmentError(
            "No active study case was found. Activate a study case and retry.")
    # Calculation and publication are separate: without an IntReport above the
    # script Outage Assessment calculates, builds and checks every report table and logs
    # the results, but publishes nothing.
    report = script.GetParent()
    if report is None or class_name(report) != "IntReport":
        report = None
        logger.write("CONTEXT", "This ComPython is not below an IntReport: Outage Assessment calculates and builds the report "
                     "tables but does not publish them (standalone run). Place it below the IntReport to publish.", 1)
    try:
        qds = app.GetFromStudyCase("ComStatsim")
    except Exception:
        qds = None
    original_result = safe_attr(qds, "results") if qds is not None else None
    if qds is None:
        # n-0 needs the quasi-dynamic simulation; n-1 only does not (checked once the assessments are chosen).
        logger.write("CONTEXT", "No ComStatsim was found in the active study case: only n-1/(n-1)' can be calculated "
                     "(untick n-0/(n-0)' in the case manager).", 1, "WARNING")
    elif original_result is None:
        logger.write("CONTEXT", "ComStatsim.results is empty. The first run (REF) lets PowerFactory bind its own result "
                     "object; if it binds none, Outage Assessment creates an empty one in the study case. Nothing to do.",
                     1, "WARNING")
    elif object_name(original_result).startswith(SNAPSHOT_PREFIX):
        # The QDS writes into the bound result object; a kept run would be overwritten.
        raise OutageAssessmentError(
            "ComStatsim.results is bound to '{}', a kept result object of an earlier Outage Assessment run; the QDS would "
            "overwrite it. No calculation was started.".format(object_name(original_result)),
            details=["Bound result object: " + object_key(original_result)],
            hint="Bind ComStatsim.results to another result object, or run the quasi-dynamic simulation once by hand "
                 "so that PowerFactory binds its own, then run Outage Assessment again.")
    option_found, original_option = _read_setting(qds, PLANNED_OUTAGE_OPTION) if qds is not None else (True, None)
    if not option_found:
        raise OutageAssessmentError(
            "The active ComStatsim does not expose the 'Planned Outages' "
            "option [{}]. Outage Assessment cannot control whether PowerFactory applies "
            "planned outages, so no calculation was started.".format(
                PLANNED_OUTAGE_OPTION))
    study_time_state = _capture_study_time(app)
    _log_context(app, study_case, qds, original_result, logger)
    if qds is not None:
        _log_qds_settings(qds, study_time_state, logger)
    period = qds_period(qds) if qds is not None else (None, None)
    results = []
    started = time.monotonic()
    with run_state.RUN_STATS.measure("read planned outages"):
        records, candidates = classify_planned_outages(app, logger, period)
    assign_definitions(records)
    marks = [time.monotonic()]

    def read_contingency_preview():
        log_reading(app, logger, "the equipment for the n-1 contingencies")
        with run_state.RUN_STATS.measure("read grids and contingencies"):
            return defined_contingencies(app)
    # Read only, for the network scope of the case manager.
    with run_state.RUN_STATS.measure("read grids and contingencies"):
        log_reading(app, logger, "the grids")
        grids = project_grids(app)
        marks.append(time.monotonic())
        elements = []
        log_reading(app, logger, "the earlier runs kept in the study case")
        kept = kept_studies(study_case)
        marks.append(time.monotonic())
        log_reading(app, logger, "the network variations")
        variations, stages = read_network_variations(app)
        marks.append(time.monotonic())
    seconds = ["{:.1f} s".format(end - begin) for begin, end in zip([started, *marks], marks)]
    logger.write("CASES", "Read {} planned outage(s) in {}, {} grid(s) in {}, the kept runs in {} and {} network variation(s) "
                 "with {} stage(s) in {}.".format(len(records), seconds[0], len(grids), seconds[1], seconds[2],
                                                  len(variations), len(stages), seconds[3]), 3)
    # n-1 always defines its own contingencies from the n-1 filter (_n1_command); the preview shows those.
    contingencies = read_once(read_contingency_preview)
    request = app_request.obtain_case_request(app, records, candidates, period, logger, qds_time_info(qds, period), grids,
                                  contingencies, kept, elements, stages, variations)
    # An ignored variation gets no network state of its own. PowerFactory keeps applying it: nothing is switched.
    ignored = [row for row in variations if row["active"] and row["key"] in set(request.get("ignored_variations") or ())]
    request["ignored_variation_names"] = ['/'.join(filter(None, (row["folder"], row["name"]))) for row in ignored]
    for name in request["ignored_variation_names"]:
        logger.write("CASES", "Network variation '{}' is ignored in the topology, as chosen in the case manager; "
                     "PowerFactory still applies it.".format(name), 3)
    stages = set_aside_stages(stages, [row["key"] for row in ignored])
    request["network_stages"] = stages
    if request.get("evaluate_stamp") and not request.get("study_name"):
        request["study_name"] = kept.get(request["evaluate_stamp"], ('',))[0]
    result_objects = ResultStore(study_case=study_case, study=request.get("study_name", ""),
                                 case_ids=[plan["id"] for plan in request["cases"]])
    # n-0 is the quasi-dynamic simulation (ComStatsim), n-1 the contingency analysis with its own time sweep
    # (ComSimoutage). Without n-0 no QDS runs: the n-1 study times then come from the outage windows.
    n0 = 'n-0' in (request.get("assessments") or ['n-0'])
    if n0 and qds is None:
        raise OutageAssessmentError(
            "No ComStatsim was found in the active study case, so n-0/(n-0)' (the quasi-dynamic simulation) cannot be "
            "calculated.", hint="Configure the quasi-dynamic simulation, or untick n-0/(n-0)' in the case manager to "
                                "calculate n-1/(n-1)' only.")
    if not n0:
        RUN_CONTEXT['n1_steps'] = 'n-1/(n-1)\' time steps'
    RUN_CONTEXT['for_database'] = consumer is not None or bool(request.get("dashboard_export"))
    set_log_level(request.get("log_level"))
    # The settings are fixed here, after the case manager has closed, and apply to the whole run.
    request["settings_snapshot"] = activate_settings(request.get("settings"))
    if not request.get("evaluate_stamp") and n1_wanted(request.get("assessments")) and current_setting("n1_method") in (N1_METHOD_E, N1_METHOD_SERIES):
        wait_for_numerical_packages()
    request["contingency_scope"] = contingency_scope_text(
        contingencies(), current_setting("contingency_grids"), current_setting("monitoring_grids")) \
        if n1_wanted(request.get("assessments")) else "not read: n-1/(n-1)' is not selected"
    logger.fields("Settings of this run", [
        ("Study", request.get("study_name") or "no name"),
        ("Assessments", assessments_text(request.get("assessments"))),
        ("Reference", _reference_text(request)),
        ("Planning cases from", request["source_text"]),
        ("Settings", "{} (rules {}): {}".format(SETTINGS_VERSION, CLASSIFICATION_VERSION,
                                               overrides_text(request["settings_snapshot"]["overrides"]))),
        ("Assessed equipment", grid_scope_text()),
        ("Contingencies (n-1)", "{} {}".format(request["contingency_scope"], n1_filter_text())
         if n1_wanted(request.get("assessments")) else "not calculated"),
        ("Log", request.get("log_level") or script_config.LOG_LEVEL)], verbosity=LOG_DETAILED)
    if not logger.shows(LOG_DETAILED):
        logger.detail("Assessments: {}.".format(assessments_text(request.get("assessments"))))
    if request.get("dashboard_export") and consumer is None:
        announce_export(request, logger)
    follow_outage_statuses(records)
    _log_plan(logger, request)
    ready = [plan for plan in request["cases"] if plan["status"] == PLAN_READY]
    logger.step(2, "Calculation")
    # One quasi-dynamic simulation per different case and one for the reference, counted in their progress lines.
    RUN_CONTEXT['progress'] = [0, len({plan["fingerprint"] for plan in ready}) + bool(setting_value('run_reference'))]
    # Everything the run changes and puts back only at its end; what a single calculation changes has its own guard.
    run_guard = StateGuard(RESTORE_PERIOD)
    if qds is not None:
        run_guard.remember(qds, PLANNED_OUTAGE_OPTION, original_option,
                           "the 'Planned Outages' option [{}]".format(PLANNED_OUTAGE_OPTION), RESTORE_OPTION, (0, 1))
    # PowerFactory itself moves the study time in every calculation.
    for attribute, value in (("cDate", study_time_state["date"]), ("cTime", study_time_state["time"])):
        run_guard.remember(study_time_state["object"], attribute, value, "SetTime." + attribute, RESTORE_STUDY_TIME)
    span = None
    runs = []
    n1_runs = {}
    evaluate_stamp = request.get("evaluate_stamp")
    # The run ID of both reports: the stamp of the result objects the run keeps (or re-evaluates).
    request["run_id"] = evaluate_stamp or result_objects.stamp
    n1_grid = None if n0 else n1_only_grid(ready)
    try:
        if evaluate_stamp:
            runs, n1_runs = kept_runs(study_case, evaluate_stamp, request, ready, logger,
                                      span_grid(qds, ready) if n0 else n1_grid, n0, kept.get(evaluate_stamp, ("", ""))[1])
        elif not n0:
            request["qds_run_period"] = ("No quasi-dynamic simulation in this run: n-0/(n-0)' is not ticked, n-1/(n-1)' only. The n-1/(n-1)' "
                                         "time sweep samples the outage windows every {} h.".format(
                                             setting_value('n1_step_hours')))
            logger.write("CALCULATION", "n-0/(n-0)' is not ticked: no quasi-dynamic simulation (ComStatsim) runs. n-1/(n-1)' is "
                         "calculated with the contingency analysis alone; its time sweep samples the windows of the "
                         "planned outages every {} h ({}).".format(
                             setting_value('n1_step_hours'), 'grid {} to {}'.format(_format_pf_time(n1_grid[0]), _format_pf_time(
                                 n1_grid[1])) if n1_grid else 'no outage window is known'), 4, verbosity=LOG_COMPACT)
            if not n1_wanted(request.get("assessments")):
                logger.write("CALCULATION", "n-1/(n-1)' is not calculated: it is not ticked.", 4, "WARNING")
            elif not ready:
                logger.write("CALCULATION", "n-1/(n-1)' is not calculated: no planning case can be calculated.", 4, "WARNING")
            else:
                with watched(app):
                    n1_runs = calculate_n1(app, study_case, qds, request, records, ready, logger, study_time_state,
                                           result_objects, grid=n1_grid)
        else:
            ensure_default_variables(run_guard, original_result, logger)
            parallel = enable_parallel_computation(run_guard, qds, logger)
            period_as_set = "{} [{}]".format(qds_period_text(qds_period(qds)), qds_period_source(qds))
            set_qds_step(run_guard, qds, logger)
            check_run_size(app, span_grid(qds, ready), len({plan["fingerprint"] for plan in ready}), logger)
            span = set_qds_span(run_guard, qds, ready, logger, period_as_set)
            if parallel:
                divide_parallel_work(app, run_guard, qds, span_grid(qds, ready), logger)
            request["qds_run_period"] = (
                "QDS period {}, set for the run from the first planned outage of the calculated cases to one QDS "
                "step after the last (as set in ComStatsim: {}).".format(qds_period_text(span["span"]), span["before"])
                if span else "QDS period as set in ComStatsim: {}.".format(period_as_set))
            if setting_value('run_reference'):
                runs.append(_calculate_reference(app, study_case, qds, request, records, run_guard, logger,
                                                 result_objects, study_time_state))
            if ready:
                if not _set_scalar_attribute(qds, PLANNED_OUTAGE_OPTION, 1):
                    raise OutageAssessmentError(
                        "The 'Planned Outages' option [{}] could not be switched "
                        "on, so no case run was started.".format(
                            PLANNED_OUTAGE_OPTION))
                logger.write(
                    "CALCULATION",
                    "Switched the 'Planned Outages' option [{}] on; every planning "
                    "case is calculated with exactly its own planned outages, one "
                    "after the other.".format(PLANNED_OUTAGE_OPTION), 4, verbosity=LOG_DETAILED)
                calculated = {}
                for plan in ready:
                    source = calculated.get(plan["fingerprint"])
                    if source is not None and not source.get("failed"):
                        logger.case("Case {} · {}".format(plan["id"], plan["name"]), verbosity=LOG_DETAILED)
                        logger.detail("{} · {}: same outages and windows as {}; its result is reused, no QDS run.".format(
                            plan["id"], plan["name"], source["id"]))
                        runs.append({"id": plan["id"], "plan": plan, "reuse_of": source["id"]})
                        run_state.RUN_STATS.count("reused_cases")
                        continue
                    run = _calculate_case(app, study_case, qds, plan, request, records, run_guard, logger,
                                          result_objects, study_time_state)
                    calculated.setdefault(plan["fingerprint"], run)
                    runs.append(run)
            else:
                logger.write(
                    "CALCULATION",
                    "No planning case can be calculated; the case runs were skipped.", 4, "WARNING")
            if not n1_wanted(request.get("assessments")):
                logger.write("CALCULATION", "n-1/(n-1)' is not calculated: it is not ticked in the case manager "
                             "(Assessments: n-1, (n-1)').", 4, verbosity=LOG_DETAILED)
            elif not ready:
                logger.write("CALCULATION", "n-1/(n-1)' is not calculated: no planning case can be calculated.", 4, "WARNING")
            else:
                with watched(app):
                    n1_runs = calculate_n1(app, study_case, qds, request, records, ready, logger, study_time_state,
                                           result_objects)
    except BaseException:
        # The restore step follows; the failure report names where the run was when it failed.
        RUN_CONTEXT['failed_at'] = (RUN_CONTEXT.get('step'), RUN_CONTEXT.get('case'))
        raise
    finally:
        said = [(RESTORE_STUDY_TIME, "Restored Study Case time to {}.".format(
                    _format_study_time(study_time_state["date"], study_time_state["time"])), LOG_DETAILED),
                (RESTORE_VARIABLES, "Removed the default variables added to the QDS result object for this run.", LOG_DETAILED),
                (RESTORE_OPTION, "Restored the 'Planned Outages' option [{}] to {}.".format(
                    PLANNED_OUTAGE_OPTION, _format_setting_value(original_option)), LOG_DETAILED)]
        if span is not None:
            said.append((RESTORE_PERIOD, "Restored the QDS period [calcPeriod, startTime, endTime] to {}.".format(
                span["before"]), LOG_DETAILED))
        try:
            logger.write("RESTORE", "Restoring the original PowerFactory state.", 5)
        finally:
            state_errors = restore_run(run_guard, said, logger)
        if qds is not None:
            _log_results_binding(qds, original_result, logger)
        _log_kept_results(result_objects, logger)
        if run_guard.stopped is not None:
            raise run_guard.stopped
    if state_errors:
        raise OutageAssessmentError(
            "Outage Assessment could not fully restore PowerFactory state: {}. Stop and "
            "verify the study case manually before continuing.".format(
                "; ".join(state_errors)))
    logger.write("RESTORE", "Original PowerFactory state restored and verified.", 5, verbosity=LOG_COMPACT)
    if consumer is not None or request.get("dashboard_export"):
        RUN_CONTEXT['case'] = ''     # a warning of the export belongs to no case
        native = native_results(app, study_case, qds, request, runs, n1_runs, logger, n0, n1_grid)
        if consumer is not None:
            logger.write("RESULTS", "This run only calculates: its results go to the dashboard, without a PowerFactory or "
                         "HTML report.", 6)
            try:
                return consumer(native)
            finally:
                logger.check_list()
        export_to_dashboard(native, logger)
    logger.step(3, "Evaluation")
    if open_column_buffer(app) is None:
        logger.write("EXTRACTION", "No IntVec could be created in the study case or in this ComPython, so results are "
                     "read value by value (slow). The run summary counts these reads.", 6, "WARNING")
    try:
        results = evaluate_runs(runs, request, logger)
        if not n0:
            # n-1 only: one result per calculated case without QDS data; its n-1 entry follows.
            results = [n0_skipped_case(_case_info(plan)) for plan in ready]
        if n1_runs:
            evaluate_n1(n1_runs, request, ready, results, logger)
    finally:
        if not close_column_buffer():
            left = "the helper object '{}' (IntVec) could not be deleted".format(COLUMN_BUFFER_NAME)
            RUN_CONTEXT['restore'] = "NOT fully restored: " + left
            logger.write("RESTORE", "PowerFactory state could not be restored: {}. It has no effect on calculations; delete "
                         "it by hand.".format(left), 6, "ERROR")
    for result in results:
        release_values(result)
    with run_state.RUN_STATS.measure("judge the cases"):
        apply_reference(results)
        judge_cases(results)
    try:
        project = app.GetActiveProject()
    except Exception:
        project = None
    if not n0:
        run_mode = "{} ONLY - NO QUASI-DYNAMIC SIMULATION".format(
            "(n-1)'" if n1_prime_alone(request.get("assessments")) else
            "n-1/(n-1)'" if N1_PRIME in (request.get("assessments") or ()) else "n-1")
    elif ready and setting_value('run_reference'):
        run_mode = "REFERENCE + PLANNING CASES"
    elif ready:
        run_mode = "PLANNING CASES ONLY"
    elif setting_value('run_reference'):
        run_mode = "REFERENCE ONLY - NO PLANNING CASE TO CALCULATE"
    else:
        run_mode = "NO CALCULATION - NO PLANNING CASE TO CALCULATE"
    with run_state.RUN_STATS.measure("build report tables"):
        payload = report_payload.build_cases_payload(
            study_case, results,
            object_name(project) if project else "Active PowerFactory model",
            "{} result object(s) kept in study case '{}': {}".format(
                len(result_objects), object_name(study_case), result_objects.name_for("*"))
            if result_objects else "No calculation executed",
            request, _generated_by(), run_mode)
        # publish_report() validates before it writes; without a report the tables are checked here.
        if report is None:
            validate_payload(payload)
    run_state.RUN_STATS.count("report_rows", sum(len(payload.get(name) or []) for name, _ in TABLES))

    def show_result():
        """The last step: the result, then everything to check."""
        logger.step(4, "Result")
        with run_state.RUN_STATS.measure("log the results"):
            _log_results(logger, results, request)
        _log_findings(logger, payload)
        logger.check_list()
    outcome, lacking = run_outcome(results)
    if report is None:
        counts = {name: len(payload.get(name) or []) for name, _ in TABLES}
        show_result()
        logger.write(
            outcome,
            lacking + "Standalone run finished: {} report table(s) built, none published; {} planning case(s), {} "
            "calculated case(s).".format(len(counts), len(request["cases"]), len(results)), 7, verbosity=LOG_COMPACT)
        write_html_report(payload, request, object_name(project) if project else "", logger, results)
        logger.table(("Table", "Rows (built, not published)"), [(name, count) for name, count in counts.items() if count], verbosity=LOG_DETAILED)
        log_run_summary(logger)
        return counts
    logger.write(
        "REPORT", "Preparing publication of {} report tables.".format(len(TABLES)), 7, verbosity=LOG_DETAILED)
    try:
        with run_state.RUN_STATS.measure("publish report tables"):
            counts = publish_report(report, payload, log=lambda message: logger.write(
                "REPORT", message, 7, verbosity=LOG_STANDARD if message.startswith('Publication finished') else LOG_DETAILED))
    except BaseException:
        show_result()       # the results exist, also when the report cannot take them
        raise
    show_result()
    logger.write(
        outcome,
        lacking + "Report published successfully: {} table(s), {} planning case(s), "
        "{} calculated case(s). Generate the report now from the IntReport "
        "'{}' that contains this script.".format(
            len(counts), len(request["cases"]), len(results), object_name(report)), 7, verbosity=LOG_COMPACT)
    write_html_report(payload, request, object_name(project) if project else "", logger, results)
    logger.table(
        ("Table", "Rows"),
        [(name, count) for name, count in counts.items() if count], verbosity=LOG_DETAILED)
    log_run_summary(logger)
    return counts
