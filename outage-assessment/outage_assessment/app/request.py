"""Which planning cases a run calculates: from the case manager, saved, or one per outage."""

from __future__ import annotations

import getpass
import json
import os
import time

from .. import config as script_config
from .. import state as run_state
from ..planning import requests as planning_requests
from ..gui import window as gui_window
from ..config import PLAN_READY, n1_wanted
from ..state import timed
from ..runtime.errors import OutageAssessmentCancelled, OutageAssessmentError
from ..runtime.logger import normalized_log_level
from ..pf.objects import object_key
from ..planning.case_config import DEFAULT_HTML_REPORT, case_config_path, empty_case_config, load_case_config
from ..planning.requests import per_outage_request
from ..qds.period import qds_period_text
from ..gui.texts import CONTINGENCIES_NOT_READ
from ..gui.qt import CaseManagerUnavailable


def _generated_by():
    try:
        value = getpass.getuser()
    except Exception:
        value = ""
    return value or os.environ.get("USERNAME") or os.environ.get("USER") or "Unknown user"


def saved_log_level(app):
    """The log level saved with the cases of the active project, so that steps 1 to 3 already use it."""
    try:
        saved = load_case_config(case_config_path(object_key(app.GetActiveProject())))
    except Exception:
        saved = None
    return normalized_log_level((saved or {}).get('log_level'))


def read_once(function):
    """A function that calls `function` the first time and returns that value from then on."""
    found = []

    def read():
        if not found:
            found.append(function())
        return found[0]
    return read


def log_saved_cases(logger, saved, path, records, period):
    """What the case manager opens with, and why a saved case cannot be calculated."""
    if saved is None:
        logger.write("CASES", "No saved case configuration yet for this project (looked for {}).".format(path), 3)
        return
    try:
        plans = planning_requests.resolve_request(saved, records, period, "saved")["cases"]
    except OutageAssessmentError as exc:
        logger.write("CASES", "The saved case configuration has a problem: {}".format(exc), 3, "WARNING")
        return
    logger.write("CASES", "Saved case configuration revision {} with {} case(s), {} of them ready: {}".format(
        saved.get("revision"), len(saved.get("cases") or ()),
        sum(1 for plan in plans if plan["status"] == PLAN_READY), path), 3)
    for plan in plans:
        if plan["status"] != PLAN_READY:
            logger.write("CASES", "Case '{}': {}".format(plan["name"], plan["reason"]), 3, "WARNING")


def _as_saved(config):
    """What decides about the calculation, as the file holds it: a selection is a list there, a missing field its default."""
    found = {name: config.get(name) or empty for name, empty in (
        ("cases", []), ("background", []), ("rules", []), ("settings", {}), ("assessments", ["n-0"]), ("ignored_variations", []))}
    found["assessments"] = sorted(found["assessments"])
    return json.loads(json.dumps(dict(found, log_level=normalized_log_level(config.get("log_level")),
                                      html_report=bool(config.get("html_report", DEFAULT_HTML_REPORT)),
                                      html_open=bool(config.get("html_open")),
                                      **{name: str(config.get(name) or "") for name in ("study_name", "html_folder")})))


@timed("prepare the request")
def obtain_case_request(app, records, candidates, period, logger, qds_info=None, grids=None,
                        contingencies=CONTINGENCIES_NOT_READ, kept=(), elements=(), stages=(), variations=()):
    """The planning cases of this run: from the case manager, the saved configuration or one per outage."""
    try:
        project_key = object_key(app.GetActiveProject())
    except Exception:
        project_key = "project"
    path = case_config_path(project_key)
    if script_config.CASE_SOURCE == "per_outage":
        return per_outage_request(records, candidates, period, project_key)
    damage = None
    try:
        saved = load_case_config(path)
    except OutageAssessmentError as exc:
        if script_config.CASE_SOURCE != "gui":
            raise
        saved, damage = None, exc
    if script_config.CASE_SOURCE == "saved":
        if saved is None:
            raise OutageAssessmentError("CASE_SOURCE is 'saved' but there is no saved case configuration at {}. Open the case "
                                "manager once (CASE_SOURCE = 'gui') and save the cases.".format(path))
        return planning_requests.resolve_request(saved, records, period, "saved",
                               "saved configuration revision {} ({})".format(saved.get("revision"), path))
    if script_config.CASE_SOURCE != "gui":
        raise OutageAssessmentError("CASE_SOURCE must be 'gui', 'saved' or 'per_outage', not {!r}.".format(script_config.CASE_SOURCE))
    if damage is None:
        log_saved_cases(logger, saved, path, records, period)
    else:
        logger.write("CASES", "{} The case manager opens without cases; the file stays as it is until you save.".format(
            damage), 3, "WARNING")
    if callable(contingencies):
        # Reading every element takes long in a large model and only the n-1 preview shows it.
        wanted = n1_wanted((saved or {}).get("assessments"))
        started = time.monotonic()
        contingencies = contingencies() if wanted else CONTINGENCIES_NOT_READ
        if wanted:
            logger.write("CASES", "Read the n-1/(n-1)' contingencies for the preview in {:.1f}s.".format(
                time.monotonic() - started), 3)
    logger.write("CASES", "Opening the case manager. PowerFactory waits until it is closed; nothing has been "
                 "changed or calculated yet.", 3)
    try:
        with run_state.RUN_STATS.wait():
            config = gui_window.run_case_manager(records, saved or empty_case_config(project_key), period, path, _generated_by(),
                                      qds_text=qds_period_text(period), qds_info=qds_info, grids=grids,
                                      contingencies=contingencies, kept=kept, elements=elements,
                                      stages=stages, variations=variations, damage=str(damage or ""))
    except CaseManagerUnavailable as exc:
        if damage is not None:
            # Without the window nobody can decide; another set of cases must not be calculated instead.
            raise OutageAssessmentError("{} {}".format(exc, damage)) from None
        if saved is not None:
            logger.write("CASES", "{} Using the saved configuration revision {} instead.".format(exc, saved.get("revision")), 3, "WARNING")
            return planning_requests.resolve_request(saved, records, period, "saved",
                                   "saved configuration revision {} (case manager unavailable)".format(saved.get("revision")))
        logger.write("CASES", "{} No saved configuration exists, so every planned outage in the simulated period is "
                     "calculated as its own case.".format(exc), 3, "WARNING")
        request = per_outage_request(records, candidates, period, project_key)
        request["source_text"] += " (case manager unavailable)"
        return request
    if config is None:
        raise OutageAssessmentCancelled("Cancelled in the case manager. Nothing was calculated and nothing was changed.")
    try:
        latest = load_case_config(path)
    except OutageAssessmentError:
        latest = None
    unsaved = latest is None or _as_saved(latest) != _as_saved(config)
    config = dict(config)
    stamp = config.pop("evaluate_stamp", None)
    request = planning_requests.resolve_request(config, records, period, "gui", "case manager, configuration revision {}{}".format(
        config.get("revision") or 0, " with unsaved changes" if unsaved else ""))
    request["evaluate_stamp"] = stamp
    return request
