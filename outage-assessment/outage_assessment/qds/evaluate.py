"""Evaluation of the kept simulation results, case by case."""

from __future__ import annotations

import time

from .. import state as run_state
from ..core import operation as core_operation
from ..core import compare as core_compare
from ..config import CATEGORY_LABELS, NONCONVERGED_VARIABLE, REFERENCE_CASE_ID, REFERENCE_ID, REFERENCE_NAME
from ..state import timed
from ..runtime.errors import OutageAssessmentError, _friendly_exception
from ..settings import current_setting
from ..runtime.logger import LOG_DETAILED, LOG_STANDARD
from ..pf.objects import grid_scope_text, object_name
from ..pf.columns import READ_SERVICE
from ..core.operation import operation_change_rows, set_offline
from ..core.cases import CONVERGED, case_result, failed_case, is_critical
from ..core.compare import reference_episodes
from ..core.profiles import notable_keys, run_profile
from .outages import _active_text
from .run import _case_info
from .extract import collect_series
from .effects import (
    OUTAGE_NO_EFFECT, OUTAGE_UNCHECKED, outage_component_lines, outage_effects, outage_persistence, release_values,
    result_object_text)


@timed("take over QDS results")
def evaluate_qds(run, description, plan, logger):
    """Phase 2 for one run: read and validate its kept ElmRes into a case result."""
    case_id, name, snapshot, elapsed = run["id"], run["name"], run["snapshot"], run.get("elapsed", 0.0)
    logger.write("EXTRACTION", "Reading and validating {} results from '{}'.".format(case_id, object_name(snapshot)), 6, verbosity=LOG_DETAILED)
    try:
        reading = time.monotonic()
        snapshot.Load()
        counters = {}
        series, labels, plot_times, unit, absolute, origin = collect_series(
            snapshot, counters)
        run_state.RUN_STATS.add(READ_SERVICE, time.monotonic() - reading)
        run_state.RUN_STATS.case_add(case_id, "reading", time.monotonic() - reading)
        run_state.RUN_STATS.count("qds_steps", len(labels))
        run_state.RUN_STATS.count("series", len(series))
        run_state.RUN_STATS.count("values", len(series) * len(labels))
        if current_setting("monitoring_grids"):
            logger.write(
                "EXTRACTION",
                "Grid scope ({}): {} series assessed, {} out of scope and "
                "not read.".format(grid_scope_text(), len(series),
                                   counters.get('out_of_scope', 0)), 6, verbosity=LOG_DETAILED)
        logger.write(
            "EXTRACTION",
            "Validated {} supported series across {} time point(s); time unit '{}'."
            .format(len(series), len(labels), unit), 6, verbosity=LOG_DETAILED)
        logger.write(
            "EXTRACTION",
            "Time axis: {} scale, unit '{}'; first {}; last {}; span {}."
            .format("absolute" if absolute else "relative",
                    unit, labels[0], labels[-1],
                    '{:g} h'.format(plot_times[-1] - plot_times[0])), 6, verbosity=LOG_DETAILED)
        logger.detail(result_object_text(snapshot, counters, labels, plot_times), verbosity=LOG_DETAILED)
        excluded = counters.get('nonconverged_rows') or ()
        if excluded:
            logger.write("EXTRACTION", "The load flow did not converge at {} of {} time step(s) of {} (first: {}); "
                         "they are left out of the assessment.".format(
                             len(excluded), len(labels), case_id, labels[excluded[0]]), 6, "WARNING")
        for key, text, effect in (
                ('convergence_unknown_rows', 'The convergence flag {} has no value'.format(NONCONVERGED_VARIABLE),
                 'they are left out of the assessment'),
                ('unvalued_rows', 'The load flow converged but no line or transformer has a loading value',
                 'they are counted as incomplete')):
            found = counters.get(key) or ()
            if found:
                logger.write("EXTRACTION", "{} at {} of {} time step(s) of {} (first: {}); {}.".format(
                    text, len(found), len(labels), case_id, labels[found[0]], effect), 6, "WARNING")
        _log_extraction_detail(logger, series, counters)
        _log_operation_changes(logger, series, labels, counters)
    except Exception as exc:
        raise OutageAssessmentError(
            "{} was calculated, but Outage Assessment cannot use its result object {}: {}".format(
                case_id, object_name(snapshot), _friendly_exception(exc))) from None
    finally:
        try:
            snapshot.Release()
        except Exception:
            pass
    case = {
        "id": case_id,
        "name": name,
        "kind": "reference" if case_id == REFERENCE_CASE_ID else "planning_case",
        "description": description,
        "status": CONVERGED,
        "error_code": 0,
        "message": "Completed in {:.1f}s.".format(elapsed) if elapsed else "Evaluated from the kept result object.",
        "counters": counters,
        "plan": plan,
        "result_object": object_name(snapshot),
        "hours": [origin + value for value in plot_times] if absolute else list(plot_times),
        "absolute": absolute,
        "elapsed": elapsed,
    }
    result = case_result(case, series, labels, plot_times, unit)
    result["window"] = ((None, None) if origin is None else
                        (origin * 3600.0, (origin + plot_times[-1]) * 3600.0))
    return result


def add_profile(result, others, logger, reference=None):
    """Keep the distributions and courses for the HTML report; without them it shows its tables only."""
    if result.get('status') != CONVERGED:
        return
    try:
        with run_state.RUN_STATS.measure("distributions for the HTML report"):
            result['profile'] = run_profile(result, others, reference)
    except Exception as exc:
        logger.write("EXTRACTION", "The HTML report shows no distributions and courses of {}: {}. The assessment is not "
                     "affected.".format(result['id'], _friendly_exception(exc)), 6, "WARNING")


@timed("evaluate each case")
def evaluate_case(run, reference, logger, profiled=False):
    """Phase 2 for one planning case: read its kept ElmRes and compare it with REF; a failure becomes a failed case."""
    plan = run["plan"]
    info = _case_info(plan)
    logger.case("Evaluation · Case {} · {}".format(plan["id"], plan["name"]), verbosity=LOG_DETAILED)
    if run.get("failed"):
        result = failed_case(info, run["failed"])
        result.update(result_object=run.get("result_object", ""), run_note=run.get("run_note", ""))
        return result
    try:
        result = evaluate_qds(run, info["description"], plan, logger)
        result["run_note"] = run.get("run_note", "")
        checking = time.monotonic()
        try:
            result["outage_checks"] = outage_effects(result, reference, plan)
        except Exception as exc:
            result["outage_checks"] = [(record["name"], OUTAGE_UNCHECKED, "check failed: " + _friendly_exception(exc))
                                       for record in plan["members"]]
        for name, status, reason in result["outage_checks"]:
            logger.detail("Outage '{}': {} - {}.".format(name, status, reason),
                          "WARNING" if status == OUTAGE_NO_EFFECT else "INFO",
                          verbosity=LOG_STANDARD if status == OUTAGE_NO_EFFECT else LOG_DETAILED)
        try:
            for line in outage_component_lines(result, reference, plan):
                logger.detail(line, verbosity=LOG_DETAILED)
        except Exception as exc:
            logger.detail("The components of the outages could not be listed: {}.".format(_friendly_exception(exc)),
                          "WARNING")
        try:
            result["outage_persistence"] = outage_persistence(result, reference, plan)
        except Exception as exc:
            result["outage_persistence"] = []
            logger.detail("Whether the outages stay in effect after their windows could not be checked: {}.".format(
                _friendly_exception(exc)), "WARNING")
        for name, stretch, total, until, back in result["outage_persistence"]:
            if stretch:
                logger.detail(
                    "Outage '{}' stays in effect after its window: its components carry no load for {:g} h from the "
                    "window end (until {}), while REF carries load; {}. The switching state of the outage persists "
                    "after its window in the QDS.".format(
                        name, stretch, until, "back in service at " + back if back else
                        "not back in service until the end of the period"), "WARNING")
            else:
                logger.detail("Outage '{}': back in service right at its window end{}.".format(
                    name, "" if not total else " ({:g} h later without load again)".format(total)), verbosity=LOG_DETAILED)
        run_state.RUN_STATS.add("check the effect of the outages", time.monotonic() - checking)
        out_of_service = {}
        for record in plan["members"]:
            for key in record.get("component_keys") or ():
                out_of_service.setdefault(key, []).append(plan["windows"][record["key"]])
        started = time.monotonic()
        try:
            with run_state.RUN_STATS.measure("compare case with REF"):
                core_compare.compare_case(result, reference, [plan["windows"][record["key"]] for record in plan["members"]], out_of_service)
            run_state.RUN_STATS.case_add(plan["id"], "comparison", time.monotonic() - started)
        except Exception as exc:
            # The QDS ran and its ElmRes is kept; only this case's assessment is lost.
            raise OutageAssessmentError("{} was calculated, but its comparison with the reference failed: {}".format(
                plan["id"], _friendly_exception(exc))) from None
        finally:
            if profiled:
                add_profile(result, notable_keys(reference), logger, reference)
            release_values(result)
        assessment = result.get("assessment") or {}
        if not assessment.get("mapped", True):
            logger.detail("The outage windows of {} cannot be placed on the time axis, so every time step of the "
                          "period is compared; this takes longer and is shown in the report.".format(plan["id"]), "WARNING")
        logger.detail("Compared with {} at {} time step(s) ({} inside the outage windows, {} outside where the case "
                      "differs) in {:.1f}s.".format(REFERENCE_ID if reference else "no reference", assessment.get("rows", 0),
                                                    assessment.get("window_rows", 0), assessment.get("spill_rows", 0),
                                                    time.monotonic() - started), verbosity=LOG_DETAILED)
        return result
    except OutageAssessmentError as exc:
        logger.write("EXTRACTION", "{} could not be evaluated: {}".format(plan["id"], exc), 6, "ERROR")
        result = failed_case(info, str(exc))
        result.update(result_object=run.get("result_object", ""), run_note=run.get("run_note", ""))
        return result


def _reused_result(source, plan, request):
    """A case whose outages and windows equal an already calculated case: the same PowerFactory state, the same result."""
    result = dict(source)
    result.update(id=plan["id"], name=plan["name"], plan=plan, is_reference=0,
                  provenance="REUSED from {} (identical outages and windows)".format(source["id"]),
                  description=plan.get("description") or source.get("description", ""))
    result["run_note"] = "not recalculated; " + _active_text(plan, request["background"])
    result["result_object"] = "{} (shared with {})".format(source.get("result_object") or "-", source["id"])
    return result


def _series_overview(series):
    """Rows (category, series, highest value, element, limit violations) of one case."""
    rows = []
    for category, label, _, _ in CATEGORY_LABELS:
        items = [item for item in series if item["category"] == category]
        if not items:
            rows.append((label, "0", "-", "-", "-"))
            continue
        if category == "voltage":
            lowest = min(items, key=lambda item: item["statistics"]["min"] if item.get("statistics") else 9)
            stats = lowest.get("statistics")
            rows.append((label, str(len(items)),
                         "min {:.3f} p.u.".format(stats["min"]) if stats else "-",
                         lowest["element_name"],
                         str(sum(1 for item in items if is_critical(item, item.get("statistics"))))))
            continue
        top = max(items, key=lambda item: item["statistics"]["max"] if item.get("statistics") else -1)
        stats = top.get("statistics")
        rows.append((label, str(len(items)),
                     "max {:.1f} %".format(stats["max"]) if stats else "-",
                     top["element_name"],
                     str(sum(1 for item in items if is_critical(item, item.get("statistics"))))))
    return rows


def _log_extraction_detail(logger, series, counters):
    logger.table(("Result series", "Count", "Extreme", "Element", "Violating"),
                 _series_overview(series), verbosity=LOG_DETAILED)
    grids = counters.get("grids") or {}
    if grids and not getattr(logger, "grids_shown", False):
        logger.grids_shown = True
        ordered = sorted(grids.items(), key=lambda entry: (-entry[1][0], entry[0]))
        logger.detail("Grids in the result file (series per grid):", verbosity=LOG_DETAILED)
        logger.table(("Grid", "Series", "Scope"),
                     [(name, count, "assessed" if inside else "ignored")
                      for name, (count, inside) in ordered[:12]], verbosity=LOG_DETAILED)
        if len(ordered) > 12:
            logger.detail("... and {} more grid(s).".format(len(ordered) - 12), verbosity=LOG_DETAILED)
    skipped = []
    if counters.get("dc_nodes"):
        skipped.append("{} DC node(s)".format(counters["dc_nodes"]))
    if counters.get("internal_nodes"):
        skipped.append("{} internal station node(s) (ElmTerm usage 'internal node'; they carry their busbar's "
                       "voltage)".format(counters["internal_nodes"]))
    if counters.get("deenergized_nodes"):
        skipped.append("{} node(s) without voltage".format(counters["deenergized_nodes"]))
    if counters.get("unvalued_branches"):
        skipped.append("{} line(s) or transformer(s) without any loading value (not in operation during the whole "
                       "period)".format(counters["unvalued_branches"]))
    if skipped:
        logger.detail("Not assessed: {}.".format(", ".join(skipped)))


def _log_operation_changes(logger, series, labels, counters, limit=40):
    """When series get or lose their values over time: equipment put into or taken out of operation."""
    rows = operation_change_rows(series, labels)
    if not rows:
        return
    logger.detail("Time-dependent operation: {} series have values only during part of the period ({} loading "
                  "step(s) without a value). Cause: expansion or switching stages; in a case also equipment it switches "
                  "off or cuts off. They are assessed only where they have a value. Changes by time:".format(
                      counters.get('partial_series', 0), counters.get('loading_gap_steps', 0)))
    logger.table(("Time", "Values from here on (into operation)", "No values from here on (out of operation)"),
                 rows[:limit])
    if len(rows) > limit:
        logger.detail("... and {} more change time(s).".format(len(rows) - limit))


@timed("evaluate the runs")
def evaluate_runs(runs, request, logger):
    """Phase 2 of the QDS: REF first, then every case from its kept result object, compared with REF."""
    results, by_id, reference = [], {}, None
    core_operation.OFFLINE.clear()
    profiled = bool(request.get("html_report"))
    for run in runs:
        if run['id'] == REFERENCE_CASE_ID:
            logger.case("Evaluation · {} · {}".format(REFERENCE_CASE_ID, run.get('name', REFERENCE_NAME)), verbosity=LOG_DETAILED)
            if run.get('failed'):
                raise OutageAssessmentError(run['failed'])
            reference = evaluate_qds(run, run.get('description', ''), None, logger)
            set_offline(reference)
            if reference.get('status') == CONVERGED:
                reference_episodes(reference)
            reference['run_note'] = run.get('run_note', '')
            results.append(reference)
            continue
        if run.get('reuse_of'):
            source = by_id.get(run['reuse_of'])
            if source is not None and source['status'] == CONVERGED:
                logger.case("Evaluation · Case {} · {}".format(run['id'], run['plan']['name']), verbosity=LOG_DETAILED)
                logger.detail("Same outages and windows as {}; its result is reused.".format(source['id']), verbosity=LOG_DETAILED)
                results.append(_reused_result(source, run['plan'], request))
                continue
            run = dict(run, failed='the case it shares its result with ({}) could not be evaluated'.format(run['reuse_of']))
        result = evaluate_case(run, reference, logger, profiled)
        by_id[run['id']] = result
        results.append(result)
    if profiled and reference is not None:
        # REF last: it also shows the courses of the elements that only a case drives to their limit.
        add_profile(reference, {key for result in results for key in (result.get('profile') or {}).get('courses', ())}, logger)
    return results
