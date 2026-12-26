"""Log of the plan, the settings and the results of a run."""

from __future__ import annotations

from .. import config as script_config
from ..config import ASSESSMENT_NO_DATA, PLAN_READY, REFERENCE_ID
from ..values import clip_text
from ..state import timed
from ..settings import setting_value
from ..runtime.logger import LOG_COMPACT, LOG_DETAILED, LOG_STANDARD
from ..pf.objects import class_name, object_name
from ..core.cases import CONVERGED
from ..core.judgement import judged
from ..planning.requests import INTERVAL_RELATIONS
from ..report.overview import _violation_counts


@timed("describe the run")
def _log_plan(logger, request):
    """The planning cases as a table; source, reference and assessments are in the settings block above."""
    if request.get("disabled"):
        logger.detail("Excluded from the calculation in the case manager: {}".format(", ".join(request["disabled"])))
    for warning in request.get("warnings") or ():
        logger.detail("Warning: " + warning, "WARNING")
    logger.table(("Case", "Name", "Outages", "States", "Status", "Note"), [
        (plan["id"], plan["name"], len(plan["members"]), len(plan["states"]), plan["status"],
         clip_text(plan["reason"] or "; ".join(plan["warnings"]) or "-", 90))
        for plan in request["cases"]], verbosity=LOG_DETAILED)
    if not logger.shows(LOG_DETAILED):
        ready = [plan for plan in request["cases"] if plan["status"] == PLAN_READY]
        left = ["{} ({})".format(plan["name"], plan["reason"].rstrip(".")) for plan in request["cases"] if plan["status"] != PLAN_READY]
        left += ["{} ({})".format(record["name"], record.get("skip_reason", "").rstrip(".")) for record in request.get("skipped") or ()]
        logger.detail("Cases: {} ready{}.".format(
            len(ready), "; not calculated: " + clip_text(", ".join(left), 300) if left else ""), verbosity=LOG_COMPACT)
    for plan in request["cases"]:
        for left, right, code in plan["relations"]:
            logger.detail("{}: {} / {} -> {} ({})".format(plan["id"], left, right, code, INTERVAL_RELATIONS[code]), verbosity=LOG_DETAILED)


@timed("describe the run")
def _log_context(app, study_case, qds, original_result, logger):
    """Step 1: what the run works on, as one block."""
    try:
        project = object_name(app.GetActiveProject())
    except Exception:
        project = "unknown"
    logger.fields("Context", [
        ("Project", project), ("Study case", object_name(study_case)),
        ("Quasi-dynamic simulation", object_name(qds) if qds is not None else "none (only n-1 possible)"),
        ("Result object", "{} ({})".format(object_name(original_result), class_name(original_result) or "ElmRes")
         if original_result is not None else "none bound yet"),
        ("Reference case (REF)", "calculated" if setting_value('run_reference') else "not calculated"),
        ("Planning cases from", {"gui": "case manager", "saved": "saved configuration",
                                 "per_outage": "one case per planned outage"}.get(script_config.CASE_SOURCE, script_config.CASE_SOURCE))],
        verbosity=LOG_DETAILED)
    if not logger.shows(LOG_DETAILED):
        logger.detail("Project {} · Study case {}".format(project, object_name(study_case)), verbosity=LOG_STANDARD)


def _log_results(logger, results, request):
    rows = []
    for result in results:
        if result["id"] == REFERENCE_ID:
            verdict = "BASELINE" if result["status"] == CONVERGED else result["status"]
        elif result["status"] != CONVERGED:
            verdict = result["status"]
        else:
            values = judged(results, result)
            verdict = values["assessment"] if values else ASSESSMENT_NO_DATA
        lines, transformers, nodes = _violation_counts(result) if result["status"] == CONVERGED else (0, 0, 0)
        rows.append((result["id"], result["name"], result["status"],
                     "{:.1f}s".format(result["elapsed"]) if result.get("elapsed") is not None
                     and result.get("provenance", "CALCULATED") == "CALCULATED" else "reused" if result.get("provenance", "").startswith("REUSED") else "-",
                     verdict, lines, transformers, nodes))
    logger.table(("Case", "Name", "Status", "Time", "Assessment", "Lines>100", "Trafos>100", "Nodes out"), rows, verbosity=LOG_COMPACT)
    for result in results:
        if result["status"] != CONVERGED:
            logger.detail("{}: {}".format(result["id"], result["message"]), "WARNING")
    for plan in request["cases"]:
        if plan["status"] != PLAN_READY:
            logger.detail("Not calculated '{}': {}".format(plan["name"], plan["reason"]), "WARNING")
    for record in request.get("skipped") or ():
        logger.detail("Skipped '{}': {}".format(record["name"], record.get("skip_reason", "")), verbosity=LOG_DETAILED)


@timed("log the findings")
def _log_findings(logger, payload):
    metrics = [row for row in payload["ScriptedCaseMetrics"] if row["case_order"]]
    if metrics:
        logger.detail("Largest coincident loading increase per case (same time step as Reference):", verbosity=LOG_DETAILED)
        logger.table(("Case", "Max line", "Coincident delta", "Difference of maxima", "Caused", "Coverage"),
                     [(row["case_name"], row["max_line_text"], row["coincident_delta_text"], row["maxima_difference_text"],
                       row["violation_hours_text"], row["coverage_text"]) for row in metrics], verbosity=LOG_DETAILED)
    checks = [row for row in payload["ScriptedModelQuality"] if row["status"] in ("FAIL", "WARNING")]
    if checks and logger.shows(LOG_DETAILED):
        logger.detail("Model quality findings:")
        logger.table(("Status", "Check", "Details"),
                     [(row["status"], row["check_name"], clip_text(row["message"], 90)) for row in checks])
    for row in checks:
        logger.remember("{}: {}".format(row["check_name"], clip_text(row["message"], 200)))
