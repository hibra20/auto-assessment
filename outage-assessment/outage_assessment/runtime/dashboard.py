"""Hands the results of a calculation to the Grid Analysis dashboard, which stores them in its database.

The dashboard is a program of its own. This package only knows its folder and one file in it, EXPORTER, and passes it
what PowerFactory calculated; how it is stored is up to the dashboard. An export that fails is a warning in the log: the
calculation, the PowerFactory report and the HTML report do not depend on it.
"""

from __future__ import annotations

import importlib.util
import os

from .. import state as run_state
from .logger import LOG_COMPACT
from ..values import stamp_text

EXPORTER = os.path.join('powerfactory', 'export_results.py')
DASHBOARD_NAME = 'grid-analysis-dashboard'
DATABASE_SUFFIX = '.sqlite3'


class DashboardProblem(Exception):
    """The results cannot be exported like this; the text says why."""


def default_dashboard_folder():
    """Where the dashboard is expected without a choice: beside the folder of this repository."""
    folder = os.path.abspath(__file__)
    for _level in range(5):
        folder = os.path.dirname(folder)
    return os.path.join(folder, DASHBOARD_NAME)


def load_exporter(folder):
    """The program of the dashboard that stores results; `folder` as chosen, '' for the default place."""
    folder = folder or default_dashboard_folder()
    path = os.path.join(folder, EXPORTER)
    if not os.path.isfile(path):
        raise DashboardProblem('the dashboard was not found in {}. Choose its folder in step 3 of the case manager'.format(folder))
    spec = importlib.util.spec_from_file_location('grid_analysis_export', path)
    exporter = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(exporter)
    return exporter


def database_path(text):
    """The database as entered; a new file without an ending of its own gets the usual one."""
    text = str(text or '').strip()
    if not text or os.path.exists(text) or os.path.splitext(text)[1].lower() in ('.sqlite3', '.sqlite', '.db', '.db3'):
        return text
    return text + DATABASE_SUFFIX


def nearest_folder(path):
    """The folder of `path` that exists already; '' when not even its drive does."""
    folder = os.path.dirname(path)
    while not os.path.isdir(folder):
        parent = os.path.dirname(folder)
        if parent == folder:
            return ''
        folder = parent
    return folder


def database_target(folder, database, stamp=None):
    """(database the results go to, what happens there). Reads only; a DashboardProblem says why it cannot be used.

    `stamp` is the kept run that is evaluated again, None for a new calculation.
    """
    exporter = load_exporter(folder)
    try:
        database = database or exporter.default_database()
        if not os.path.isabs(database):
            raise DashboardProblem('{} is not a complete path'.format(database))
        if os.path.isdir(database):
            raise DashboardProblem('{} is a folder; add a file name'.format(database))
        existing = nearest_folder(database)
        if not existing or not os.access(existing, os.W_OK):
            raise DashboardProblem('no file can be written to {}'.format(os.path.dirname(database)))
        if not os.path.exists(database):
            return database, 'New database, created by the first export{}.'.format(
                '' if existing == os.path.dirname(database) else ' together with its folder')
        found = exporter.describe_database(database)
    except DashboardProblem:
        raise
    except Exception as error:
        raise DashboardProblem('{}: {}'.format(type(error).__name__, error)) from None
    if found['problem']:
        raise DashboardProblem(found['problem'])
    studies = len(found['runs'])
    text = 'Existing database, {} {}. '.format(studies, 'study' if studies == 1 else 'studies')
    if stamp and stamp in found['runs']:
        return database, text + 'The kept run of {} is already in it and would be stored a second time.'.format(stamp_text(stamp))
    return database, text + 'This run is added as a new one.'


def native_results(app, study_case, qds, request, runs, n1_runs, logger, n0, n1_grid):
    """What PowerFactory calculated, before any evaluation: the kept QDS results (`runs`), the n-1 sweeps (`n1_runs`) and
    the request they belong to. The result objects stay in the study case."""
    return {'app': app, 'study_case': study_case, 'qds': qds, 'request': request, 'runs': runs, 'n1_runs': n1_runs,
            'logger': logger, 'n0': n0, 'n1_grid': n1_grid}


def announce_export(request, logger):
    """Say before the calculation where its results will go, or why they cannot go there."""
    try:
        database, text = database_target(request.get('dashboard_folder'), request.get('dashboard_database'),
                                         request.get('evaluate_stamp'))
    except DashboardProblem as problem:
        logger.write("DASHBOARD", "The export to the dashboard will not work like this: {}. The calculation continues; its "
                     "results are kept and can be exported later.".format(problem), 1, "WARNING")
        return
    logger.write("DASHBOARD", "The results will be exported to {}. {}".format(database, text), 1)


def export_to_dashboard(native, logger):
    """Store the results in the database of the dashboard; False with a warning when that is not possible."""
    try:
        with run_state.RUN_STATS.measure("export to the dashboard"):
            database = load_exporter(native['request'].get('dashboard_folder')).export(native)
    except Exception as exc:
        reason = str(exc) if isinstance(exc, DashboardProblem) else '{}: {}'.format(type(exc).__name__, exc)
        logger.write("DASHBOARD", "The results were not exported: {}. The calculation and the reports are not affected; "
                     "the kept results can be exported later: choose the run under Results in step 2.".format(reason), 6,
                     "WARNING")
        return False
    logger.write("DASHBOARD", "Results exported to the dashboard: {}.".format(database), 6, verbosity=LOG_COMPACT)
    return True
