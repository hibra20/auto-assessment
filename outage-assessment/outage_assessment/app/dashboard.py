"""Hands the results of a calculation to the Grid Analysis dashboard, which stores them in its database.

The dashboard is a program of its own. This package only knows its folder and one file in it, EXPORTER, and passes it
what PowerFactory calculated; how it is stored is up to the dashboard. An export that fails is a warning in the log: the
calculation, the PowerFactory report and the HTML report do not depend on it.
"""

from __future__ import annotations

import importlib.util
import os

from .. import config as script_config
from .. import state as run_state
from ..runtime.logger import LOG_COMPACT

EXPORTER = os.path.join('powerfactory', 'export_results.py')


def dashboard_folder():
    """The folder of the dashboard: DASHBOARD_FOLDER, else grid-analysis-dashboard beside this repository; '' when it is
    in neither place."""
    beside = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(
        os.path.dirname(os.path.abspath(__file__)))))), 'grid-analysis-dashboard')
    for folder in filter(None, (script_config.DASHBOARD_FOLDER, beside)):
        if os.path.isfile(os.path.join(folder, EXPORTER)):
            return folder
    return ''


def native_results(app, study_case, qds, request, runs, n1_runs, logger, n0, n1_grid):
    """What PowerFactory calculated, before any evaluation: the kept QDS results (`runs`), the n-1 sweeps (`n1_runs`) and
    the request they belong to. The result objects stay in the study case."""
    return {'app': app, 'study_case': study_case, 'qds': qds, 'request': request, 'runs': runs, 'n1_runs': n1_runs,
            'logger': logger, 'n0': n0, 'n1_grid': n1_grid}


def export_to_dashboard(native, logger):
    """Store the results in the database of the dashboard; False with a warning when that is not possible."""
    folder = dashboard_folder()
    if not folder:
        logger.write("DASHBOARD", "The results were not exported: the dashboard was not found. Enter its folder as "
                     "DASHBOARD_FOLDER in outage_assessment/config.py.", 6, "WARNING")
        return False
    try:
        with run_state.RUN_STATS.measure("export to the dashboard"):
            spec = importlib.util.spec_from_file_location('grid_analysis_export', os.path.join(folder, EXPORTER))
            exporter = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(exporter)
            database = exporter.export(native)
    except Exception as exc:
        logger.write("DASHBOARD", "The results were not exported to the dashboard ({}: {}). The calculation and the "
                     "reports are not affected; the kept results can be exported later with 'Evaluate again'.".format(
                         type(exc).__name__, exc), 6, "WARNING")
        return False
    logger.write("DASHBOARD", "Results exported to the dashboard: {}.".format(database), 6, verbosity=LOG_COMPACT)
    return True
