"""Editing the planning cases, without Qt."""

from __future__ import annotations

import json

from .. import state as run_state
from ..runtime.dashboard import DashboardProblem, database_path, database_target, default_dashboard_folder
from ..planning import requests as planning_requests
from ..config import MAX_CASES, N1_METHOD_CHOICES, N1_METHOD_P, N1_PRIME, N1_REFERENCE, PLAN_READY, RESULTS_CALCULATE
from ..values import _format_pf_time, clip_text, stamp_text
from ..runtime.folders import desktop_folder, folder_problem, study_report_folder
from ..qds.store import study_part
from ..runtime.errors import OutageAssessmentError
from ..settings import (
    SETTINGS_BY_KEY, clean_overrides, current_overrides, default_settings, effective_settings, overrides_text,
    parse_grids, parse_setting, setting_value, validate_settings)
from ..runtime.logger import LOG_LEVELS, LOG_LEVEL_LABELS, normalized_log_level
from ..planning.scope import contingency_scope_text
from ..planning.case_config import (
    DEFAULT_HTML_REPORT, RULE_KINDS, _occurrence_window, assessments_text, upgrade_case_config, validate_case_config)
from ..planning.requests import network_states
from ..planning.topology import set_aside_stages
from ..core.series import merge_intervals
from ..core.network_states import stage_label
from ..qds.period import qds_period_text, qds_time_info
from .texts import CONTINGENCIES_NOT_READ, MARK_FIXED, MARK_FREE, MARK_IN_CASE, OUTAGE_FILTERS, RULE_LABELS
from .tables import _parse_time, outage_days


class CaseEditor:
    """Every editing step of the case manager, without a window.

    The dialog only shows this state and forwards clicks, so the editing
    rules can be tested without a window toolkit. The configuration is a private copy; it
    reaches the caller only through "Start calculation".
    """

    def __init__(self, records, config, period, qds_text='', qds_info=None, grids=None, contingencies=CONTINGENCIES_NOT_READ,
                 kept=(), elements=(), stages=(), variations=()):
        self.records = list(records)
        self.stages = list(stages or ())
        self.variations = list(variations or ())
        self._stages_by_variation = None
        # Stamps of earlier runs whose result objects are kept in the study case (kept_stamps), newest first,
        # and the one chosen for a re-evaluation without calculation (None: calculate now).
        self.kept_stamps = list(kept or ())
        self.kept_studies = dict(kept) if isinstance(kept, dict) else {}
        self.evaluate_stamp = None
        # (database, what happens there, whether that is a problem) as read by check_dashboard.
        self.dashboard_target = ('', '', False)
        # Names of the active grids (None: not read) and the contingencies of the study case
        # (read_contingencies; None: there is no ComSimoutage; a function that reads them, for count_contingencies).
        # A grid is a name or (name, active); a bare name counts as active.
        pairs = None if grids is None else [(grid, True) if isinstance(grid, str) else (grid[0], bool(grid[1])) for grid in grids]
        self.grids = None if pairs is None else [name for name, _ in pairs]
        self.inactive_grids = {name for name, active in pairs or () if not active}
        self.contingencies = contingencies
        self.by_key = {record['key']: record for record in self.records}
        self._qds_text = qds_text or qds_period_text(period)
        # (label, value) lines of the ComStatsim time base, shown read only.
        self.qds_info = list(qds_info or qds_time_info(None, period))
        self._checked_state = None
        self._outage_choices = None
        self.load(config)

    def load(self, config):
        """Replace the edited configuration, e.g. by the saved one."""
        self.config = json.loads(json.dumps(upgrade_case_config(config)))
        for name in ('cases', 'background', 'rules'):
            self.config.setdefault(name, [])
        self.config.setdefault('assessments', ['n-0'])
        # No time optimisation: every run covers the complete ComStatsim period,
        # so the field of earlier versions is dropped.
        self.config.pop('mode', None)
        self.config.setdefault('settings', {})

    # --- cases ---------------------------------------------------------------
    def case(self, case_id):
        return next((case for case in self.config['cases'] if case['id'] == case_id), None)

    def case_ids(self):
        return [case['id'] for case in self.config['cases']]

    def case_rows(self):
        """(id, include in calculation, name, number of planned outages) per case."""
        return [(case['id'], case.get('enabled', True), case.get('name', ''), len(case.get('outages') or ()))
                for case in self.config['cases']]

    def next_case_id(self):
        """The generated ID of the next case: the lowest free C1, C2, ...; the engineer never types one."""
        used = set(self.case_ids())
        number = 1
        while 'C{}'.format(number) in used:
            number += 1
        return 'C{}'.format(number)

    def limit_problem(self):
        """Why no further case can be created; None while fewer than the case limit exist."""
        if len(self.config['cases']) >= MAX_CASES:
            return 'At most {} planning cases are possible. Delete or reuse a case first.'.format(MAX_CASES)
        return None

    def case_label(self, case_id):
        """The name a person sees; the generated ID only where two cases share a name."""
        case = self.case(case_id)
        if case is None:
            return case_id or ''
        name = case.get('name') or case_id
        twins = sum(1 for other in self.config['cases'] if (other.get('name') or other['id']) == name)
        return name if twins == 1 else '{} ({})'.format(name, case_id)

    def add_case(self, name=''):
        """A new case with a generated ID; (id, None), or (None, problem) at the limit."""
        problem = self.limit_problem()
        if problem:
            return None, problem
        identifier = self.next_case_id()
        self.config['cases'].append({
            'id': identifier,
            'name': name.strip() or 'Case ' + identifier[1:],
            'description': '',
            'enabled': True,
            'outages': [],
            'overrides': {},
        })
        return identifier, None

    def rename_case(self, case_id, name):
        """Only the name changes; the ID used for result objects stays."""
        case = self.case(case_id)
        if case is not None and name.strip():
            case['name'] = name.strip()

    def set_description(self, case_id, text):
        case = self.case(case_id)
        if case is not None:
            case['description'] = text.strip()

    def set_enabled(self, case_id, enabled):
        case = self.case(case_id)
        if case is not None:
            case['enabled'] = bool(enabled)

    def copy_case(self, case_id):
        """A new independent case with the same planned outages and own dates; (id, None) or (None, problem)."""
        case = self.case(case_id)
        if case is None:
            return None, 'Select a planning case first.'
        problem = self.limit_problem()
        if problem:
            return None, problem
        identifier = self.next_case_id()
        copy = json.loads(json.dumps(case))
        copy.update(id=identifier, name=case.get('name', '') + ' (copy)')
        self.config['cases'].append(copy)
        return identifier, None

    def delete_case(self, case_id):
        """Remove only this case; other cases and PowerFactory outages stay unchanged."""
        case = self.case(case_id)
        if case is not None:
            self.config['cases'].remove(case)

    def one_case_per_outage(self):
        """One case per planned outage in the simulated period, up to the case limit; a note when outages were left out."""
        candidates = [record for record in self.records if self.outage_status(record) == 'in simulated period'
                      and record['key'] not in self.config['background']]
        self.config['cases'] = []
        for record in candidates[:MAX_CASES]:
            identifier, _ = self.add_case(record['id'])
            self.case(identifier)['outages'] = [record['key']]
        if len(candidates) > MAX_CASES:
            return 'Only the first {} of {} planned outages got a case (at most {} cases).'.format(
                MAX_CASES, len(candidates), MAX_CASES)
        return None

    # --- planned outages of a case ---------------------------------------------
    def members(self, case_id):
        case = self.case(case_id)
        return [self.by_key[key] for key in (case.get('outages') or ()) if key in self.by_key] if case else []

    def unknown_members(self, case_id):
        """Keys of the case that no longer exist in the project."""
        case = self.case(case_id)
        return [key for key in (case.get('outages') or ()) if key not in self.by_key] if case else []

    def window_text(self, case, record):
        override = (case.get('overrides') or {}).get(record['key']) if case else None
        if override:
            return _format_pf_time(override[0]) + ' *', _format_pf_time(override[1]) + ' *'
        return record.get('start_time') or '?', record.get('end_time') or '?'

    def add_outage(self, case_id, key):
        """Assign a planned outage to a case; a problem as text, else None."""
        case = self.case(case_id)
        if case is None:
            return 'Select a planning case first.'
        if key not in self.by_key:
            return 'This planned outage no longer exists in the project.'
        name = self.by_key[key]['id']
        if key in (case.get('outages') or ()):
            return '{} is already part of {}.'.format(name, self.case_label(case_id))
        if key in self.config['background']:
            return '{} is a fixed background outage and already active in every case.'.format(name)
        case.setdefault('outages', []).append(key)
        return None

    def toggle_outage(self, case_id, key):
        """The check box in the outage list: adds the outage to the case, or removes it when it is part of it.

        A problem as text (no case, fixed outage, missing outage), else None.
        """
        case = self.case(case_id)
        if case is not None and key in (case.get('outages') or ()):
            self.remove_outage(case_id, key)
            return None
        return self.add_outage(case_id, key)

    def remove_outage(self, case_id, key):
        """Remove the assignment only; the planned outage in PowerFactory stays as it is."""
        case = self.case(case_id)
        if case is not None and key in (case.get('outages') or ()):
            case['outages'].remove(key)
            (case.get('overrides') or {}).pop(key, None)

    def set_own_dates(self, case_id, key, start_text, end_text):
        """Record own dates ('YYYY-MM-DD HH:MM'); an empty start removes them. A problem as text, else None."""
        case = self.case(case_id)
        if case is None or key not in (case.get('outages') or ()):
            return 'Select a planned outage that belongs to the selected case.'
        overrides = case.setdefault('overrides', {})
        if not start_text.strip():
            overrides.pop(key, None)
            return None
        try:
            window = [_parse_time(start_text), _parse_time(end_text or '')]
        except (ValueError, OverflowError):
            return 'Use the format YYYY-MM-DD HH:MM.'
        if window[1] <= window[0]:
            return 'The end must lie after the start.'
        overrides[key] = window
        return None

    # --- fixed background outages ------------------------------------------------
    def ignored_variations(self):
        return set(self.config.get('ignored_variations') or ())

    def set_variation_used(self, keys, used):
        """Count the variations `keys` in the topology (`used`) or ignore them."""
        ignored = self.ignored_variations()
        ignored = ignored - set(keys) if used else ignored | set(keys)
        self.config['ignored_variations'] = sorted(ignored)

    def stages_used(self):
        """The expansion stages, those of an ignored variation counted as not active."""
        return set_aside_stages(self.stages, self.ignored_variations())

    def stages_of(self, key):
        """[(time, name)] of the expansion stages of the variation `key`, the earliest first."""
        if self._stages_by_variation is None:
            self._stages_by_variation = {}
            for stage in self.stages:
                self._stages_by_variation.setdefault(stage.get('variation_key'), []).append((stage['time'], stage['name']))
        return sorted(self._stages_by_variation.get(key, ()))

    def outage_windows(self):
        """The periods in which at least one planned outage of the project is planned."""
        return merge_intervals([record['window'] for record in self.records if None not in record['window']])

    def variation_summary(self):
        active = [row for row in self.variations if row['active']]
        left = sum(1 for row in active if row['key'] in self.ignored_variations())
        return '{} of {} active variations count for the topology{}'.format(
            len(active) - left, len(active), '; {} ignored'.format(left) if left else '')

    def fixed(self):
        return [self.by_key[key] for key in self.config['background'] if key in self.by_key]

    def cases_with(self, key):
        return [case['id'] for case in self.config['cases'] if key in (case.get('outages') or ())]

    def set_fixed(self, key, fixed):
        """Mark or unmark a fixed background outage; a problem as text, else None."""
        if key not in self.by_key:
            return 'This planned outage no longer exists in the project.'
        background = self.config['background']
        if not fixed:
            if key in background:
                background.remove(key)
            return None
        if key in background:
            return None
        cases = self.cases_with(key)
        if cases:
            return ('{} is assigned to {}. A fixed outage is active in every case; remove it from {} first.'.format(
                self.by_key[key]['id'], ', '.join(self.case_label(item) for item in cases), 'that case' if len(cases) == 1 else 'those cases'))
        background.append(key)
        return None

    # --- the list of planned outages -----------------------------------------------
    def outage_status(self, record):
        if record.get('originally_ignored'):
            return 'Ignored in PowerFactory'
        return 'in simulated period'

    def outage_rows(self, case_id, show=OUTAGE_FILTERS[0]):
        """(key, cells) of the planned outages: mark, name, equipment, start, end, days, status, priority.

        `show` is one of OUTAGE_FILTERS. An outage of the case shows its own dates in this case, marked with *.
        """
        case = self.case(case_id)
        members = set(case.get('outages') or ()) if case else set()
        background = set(self.config['background'])
        wanted = {OUTAGE_FILTERS[1]: members, OUTAGE_FILTERS[2]: background}.get(show)
        rows = []
        for record in self.records:
            key = record['key']
            if wanted is not None and key not in wanted:
                continue
            mark = MARK_IN_CASE if key in members else MARK_FIXED if key in background else MARK_FREE
            start, end = self.window_text(case if key in members else None, record)
            rows.append((key, (mark, record['id'], clip_text(record.get('equipment_name') or '-', 60), start, end,
                               outage_days(start, end), self.outage_status(record), int(record.get('priority') or 0))))
        return rows

    def outage_counts(self, case_id):
        """How many outages each of OUTAGE_FILTERS shows."""
        return len(self.records), len(self.members(case_id)), len(self.fixed())

    def details(self, key):
        """(label, value) lines about one planned outage, as read from PowerFactory."""
        record = self.by_key[key]
        return [('Planned outage', record['id']), ('PowerFactory object', key), ('Class', record.get('source_class') or '-'),
                ('Equipment', record.get('equipment_name') or '-'), ('Equipment types', record.get('equipment_type') or '-'),
                ('Switching actions', record.get('switching_actions') or '-'), ('Start', record.get('start_time') or '?'),
                ('End', record.get('end_time') or '?'), ('Priority', str(int(record.get('priority') or 0))),
                ('Status', self.outage_status(record)), ('Fixed background outage', 'yes' if key in self.config['background'] else 'no'),
                ('Used in cases', ', '.join(self.case_label(item) for item in self.cases_with(key)) or 'none')]

    # --- rules between planned outages -------------------------------------------
    def outage_choices(self):
        """(label, key) of every planned outage, sorted; the PowerFactory path is added where names repeat.

        The records do not change while the window is open, so the list is built once.
        """
        if self._outage_choices is not None:
            return self._outage_choices
        counts = {}
        for record in self.records:
            counts[record['id']] = counts.get(record['id'], 0) + 1
        choices = [(record['id'] if counts[record['id']] == 1 else '{} ({})'.format(record['id'], record['key']), record['key'])
                   for record in self.records]
        self._outage_choices = sorted(choices, key=lambda item: item[0].casefold())
        return self._outage_choices

    def rule_rows(self):
        if not self.config['rules']:
            return []
        labels = dict(RULE_LABELS)
        names = {key: label for label, key in self.outage_choices()}
        name = lambda key: names.get(key, key)
        return [(index, (name(rule['first']), labels.get(rule['kind'], rule['kind']), name(rule['second'])))
                for index, rule in enumerate(self.config['rules'])]

    def add_rule(self, kind, first, second):
        """A rule between two planned outages; a problem as text, else None."""
        if kind not in RULE_KINDS:
            return 'Choose a rule.'
        if first not in self.by_key or second not in self.by_key:
            return 'Choose two planned outages.'
        if first == second:
            return 'A rule needs two different planned outages.'
        rule = {'kind': kind, 'first': first, 'second': second}
        if rule in self.config['rules']:
            return 'This rule exists already.'
        self.config['rules'].append(rule)
        return None

    def remove_rule(self, index):
        if 0 <= index < len(self.config['rules']):
            del self.config['rules'][index]

    # --- settings ----------------------------------------------------------------
    def settings_overrides(self):
        return current_overrides(self.config.get('settings'))

    @property
    def qds_text(self):
        return self.period_line()

    def period_line(self, ready=()):
        """The QDS period of the run as text: the span of the outages of the `ready` cases."""
        windows = [window for plan in ready for window in plan['windows'].values()]
        if windows and not any(None in window for window in windows):
            span = '{} - {}'.format(_format_pf_time(min(window[0] for window in windows)),
                                    _format_pf_time(max(window[1] for window in windows)))
            return 'planned outages {}, plus one QDS step after (ComStatsim: {})'.format(span, self._qds_text)
        return 'from the first to the last planned outage of the calculated cases, plus one QDS step after ' \
               '(ComStatsim: {})'.format(self._qds_text)

    def set_settings(self, values):
        """Take the edited settings; [(key, problem)] and nothing changes when one is invalid."""
        parsed, problems = {}, []
        try:
            current = effective_settings(self.settings_overrides())
        except OutageAssessmentError:
            current = default_settings()
        for key, value in values.items():
            number, problem = parse_setting(key, value)
            if problem:
                problems.append((key, problem))
            else:
                parsed[key] = number
        if problems:
            return problems
        overrides = clean_overrides(dict(current, **parsed))
        problems = validate_settings(overrides)
        if not problems:
            self.config['settings'] = overrides
        return problems

    def restore_default_settings(self):
        """Remove every user override; the Outage Assessment defaults apply again."""
        self.config['settings'] = {}

    # --- network scope ---------------------------------------------------------------
    def selected_grids(self, key):
        """The grid selection of 'monitoring_grids' or 'contingency_grids'; None: as the assessed equipment."""
        value = self.settings_overrides().get(key, SETTINGS_BY_KEY[key]['default'])
        return None if value is None else tuple(value)

    def grid_choices(self):
        """The grids to choose from: every grid of the model, plus selected ones the project no longer has."""
        chosen = set(self.selected_grids('monitoring_grids')) | set(self.selected_grids('contingency_grids') or ())
        return sorted(set(self.grids or ()) | chosen, key=str.casefold)

    def set_grids(self, key, names):
        """Select grids at once (no Apply needed); None for the contingencies means 'as assessed'. A problem or None."""
        value, problem = parse_grids(key, None if names is None else list(names))
        if problem:
            return problem
        try:
            current = effective_settings(self.settings_overrides())
        except OutageAssessmentError:
            current = default_settings()
        current[key] = value
        self.config['settings'] = clean_overrides(current)
        return None

    def grid_problems(self):
        """(where, warning) for selected grids that are missing or inactive in the project."""
        if self.grids is None:
            return []
        known = set(self.grids)
        rows = []
        for key, what in (('monitoring_grids', 'assessed equipment'), ('contingency_grids', 'contingencies')):
            for name in self.selected_grids(key) or ():
                if name not in known:
                    rows.append(('network scope', 'Warning: grid {!r} of the {} no longer exists in the project; '
                                                  'it selects nothing'.format(name, what)))
                elif name in self.inactive_grids:
                    rows.append(('network scope', 'Warning: grid {!r} of the {} is not active in this study case; '
                                                  'its equipment is not calculated'.format(name, what)))
        return rows

    def count_contingencies(self):
        """Read the contingencies from PowerFactory now; takes long in a large model, so only on request."""
        if callable(self.contingencies):
            self.contingencies = self.contingencies()

    def contingency_preview(self):
        if self.contingencies == CONTINGENCIES_NOT_READ or callable(self.contingencies):
            return 'The contingencies are counted when the run starts.'
        text = contingency_scope_text(self.contingencies, self.selected_grids('contingency_grids'),
                                      self.selected_grids('monitoring_grids'))
        return text

    def filter_note(self):
        """What the filters do for the chosen results: a calculation, or a re-evaluation of a kept run."""
        if not self.evaluate_stamp:
            return ('Calculate now: the report filter acts on the evaluation only; the n-1/(n-1)\' filters decide which '
                    'contingencies PowerFactory calculates.')
        return ('Re-evaluate the kept run of {}: the report filter applies in full. The n-1/(n-1)\' filters leave '
                'contingencies out of the evaluation; contingencies that were not calculated then cannot be added '
                'without calculating again.'.format(self.kept_text(self.evaluate_stamp)))

    def monitoring_text(self):
        grids = self.selected_grids('monitoring_grids')
        if grids:
            return ', '.join(grids)
        return 'every grid'

    # --- assessment and preview ------------------------------------------------
    def set_log_level(self, level):
        """How much the output window shows during the run; saved with the cases. A problem as text, else None."""
        if level not in LOG_LEVELS:
            return 'Choose one of the log levels: {}.'.format(', '.join(LOG_LEVEL_LABELS[item] for item in LOG_LEVELS))
        self.config['log_level'] = level
        return None

    def log_level(self):
        return normalized_log_level(self.config.get('log_level'))

    def set_html_report(self, write, open_it):
        """Whether the run also writes the interactive HTML report, and whether the browser then shows it."""
        self.config.update(html_report=bool(write), html_open=bool(open_it))

    def html_report(self):
        """(write it, open it when it is finished)"""
        return bool(self.config.get('html_report', DEFAULT_HTML_REPORT)), bool(self.config.get('html_open'))

    def set_html_folder(self, folder):
        self.config['html_folder'] = str(folder or '').strip()

    def html_folder(self):
        """The folder of the HTML report as chosen; '' stands for the folder of the study."""
        return self.config.get('html_folder') or ''

    def default_html_folder(self):
        """Where the report goes without a choice, or when the chosen folder cannot be used."""
        return study_report_folder(self.study_name()) or desktop_folder()

    def html_folder_note(self):
        """(what happens with the report, whether the chosen folder is a problem)"""
        chosen = self.html_folder()
        problem = folder_problem(chosen) if chosen else ''
        if problem:
            target = study_report_folder(self.study_name()) or 'the desktop'
            return 'The report would go to {}: {}.'.format(target, problem), True
        return 'Saved as {}_<date-time>.html'.format(self.study_name() or '<project>'), False

    def set_dashboard_export(self, export):
        """Whether the run also stores its results in the database of the dashboard."""
        self.config['dashboard_export'] = bool(export)

    def dashboard_export(self):
        return bool(self.config.get('dashboard_export')) and not self.for_dashboard()

    @staticmethod
    def for_dashboard():
        """Whether the dashboard started this run: its results then always go into the database it has open."""
        return bool(run_state.RUN_CONTEXT.get('consumer'))

    def set_dashboard_folder(self, folder):
        self.config['dashboard_folder'] = str(folder or '').strip()

    def dashboard_folder(self):
        """The folder of the dashboard as chosen; '' stands for the default place."""
        return self.config.get('dashboard_folder') or ''

    def default_dashboard_folder(self):
        return default_dashboard_folder()

    def set_dashboard_database(self, path):
        self.config['dashboard_database'] = database_path(path)

    def dashboard_database(self):
        """The database file as chosen; '' stands for the one the dashboard is set up with."""
        return self.config.get('dashboard_database') or ''

    def check_dashboard(self):
        """Look at the chosen database once; every page shows this answer until something about it changes."""
        self.dashboard_target = ('', '', False)
        if self.dashboard_export():
            try:
                self.dashboard_target = (*database_target(self.dashboard_folder(), self.dashboard_database(),
                                                          self.evaluate_stamp), False)
            except DashboardProblem as problem:
                self.dashboard_target = ('', 'The export would fail: {}.'.format(problem), True)
        return self.dashboard_target

    def set_study_name(self, name):
        self.config['study_name'] = ' '.join(str(name or '').split())

    def study_name(self):
        return self.config.get('study_name') or ''

    def report_text(self):
        if self.for_dashboard():
            return 'database of the dashboard, no PowerFactory or HTML report'
        write, open_it = self.html_report()
        found = ['PowerFactory report (PDF)']
        if write:
            folder = self.html_folder()
            found.append('interactive HTML report in {}{}'.format(
                self.default_html_folder() if not folder or folder_problem(folder) else folder,
                ', opened when finished' if open_it else ''))
        if self.dashboard_export():
            database = self.dashboard_target[0]
            found.append('export to the dashboard' + (' ({})'.format(database) if database else ''))
        return ', '.join(found[:-1]) + ' and ' + found[-1] if len(found) > 1 else found[0]

    def study_text(self):
        """The study name and how the result objects of this run will begin."""
        if not self.study_name():
            return 'no name'
        part = study_part(self.study_name(), self.case_ids())
        return '{} \u00b7 results OA_<date-time>_{}<case>'.format(self.study_name(), part + '_' if part else '')

    def set_assessments(self, n0, n1=False, n1_prime=False):
        """The requested assessments; a problem as text, else None."""
        if not n0 and not n1 and not n1_prime:
            return 'Select at least one assessment.'
        self.config['assessments'] = (['n-0'] if n0 else []) + ([N1_REFERENCE] if n1 else []) + (
            [N1_PRIME] if n1_prime else [])
        return None

    def nothing_ready_text(self, request):
        """The question of "Start calculation" when no case can be calculated, with the reason."""
        if not self.config['cases']:
            why = 'There is no planning case.'
        elif not request['cases']:
            why = 'Every planning case is unticked (excluded from the calculation).'
        else:
            lines = ['{}: {}'.format(self.case_label(plan['id']), clip_text(plan['reason'], 200))
                     for plan in request['cases'][:5]]
            if len(request['cases']) > 5:
                lines.append('and {} more.'.format(len(request['cases']) - 5))
            why = '\n'.join(lines)
        return 'No case can be calculated.\n\n{}\n\nCalculate the reference only?'.format(why)

    def request(self):
        request = planning_requests.resolve_request(self.config, self.records, (None, None), 'gui')
        request['evaluate_stamp'] = self.evaluate_stamp
        return request

    def result_choices(self):
        """(label, stamp) of the Results choice: calculate now, or re-evaluate a kept run."""
        return [(RESULTS_CALCULATE, None)] + [('Re-evaluate the kept run of ' + self.kept_text(stamp), stamp)
                                              for stamp in self.kept_stamps]

    def kept_text(self, stamp):
        """When a kept run was calculated and, when it has one, its study."""
        study = self.kept_studies.get(stamp, ('',))[0]
        return stamp_text(stamp) + (' \u00b7 ' + study if study else '')

    def set_evaluate_stamp(self, stamp):
        """Choose a kept run to re-evaluate (None: calculate now); a problem as text, else None."""
        if stamp is not None and stamp not in self.kept_stamps:
            return 'No kept run {} in this study case.'.format(stamp)
        self.evaluate_stamp = stamp
        return None

    def checked(self):
        """(problems, request or None) of the configuration as it is now; resolved once per change.

        Every refresh reads statuses, problems and the preview; they share one
        resolution instead of resolving the whole configuration each.
        """
        snapshot = json.dumps(self.config, sort_keys=True)
        if self._checked_state is None or self._checked_state[0] != snapshot:
            problems = validate_case_config(self.config)
            self._checked_state = (snapshot, problems, None if problems else self.request())
        return self._checked_state[1], self._checked_state[2]

    def case_statuses(self):
        """Case id -> 'ready', 'not calculated' or 'excluded', as the calculation would see it."""
        problems, request = self.checked()
        if problems:
            return {case['id']: 'excluded' if case.get('enabled', True) is False else 'not calculated'
                    for case in self.config['cases']}
        statuses = {plan['id']: 'ready' if plan['status'] == PLAN_READY else 'not calculated' for plan in request['cases']}
        statuses.update({identifier: 'excluded' for identifier in request['disabled']})
        return statuses

    def problem_rows(self):
        """(where, problem) for everything that stops or limits the calculation."""
        problems, request = self.checked()
        if problems:
            return [('configuration', problem) for problem in problems]
        rows = [(self.case_label(plan['id']), plan['reason']) for plan in request['cases'] if plan['status'] != PLAN_READY]
        rows += [(self.case_label(plan['id']), 'Warning: ' + warning) for plan in request['cases'] for warning in plan['warnings']]
        rows += [('configuration' if warning == self.config.get('migration_note') else 'fixed outages', warning)
                 for warning in request['warnings']]
        rows += self.grid_problems()
        if self.dashboard_target[2]:
            rows.append(('dashboard', 'Warning: ' + self.dashboard_target[1]))
        return rows

    def timeline(self, case_id):
        """(name, start, end, kind) of the case's and the fixed outages with readable windows, and the overlaps.

        An expansion stage that takes effect between the first start and the last end follows as kind 'variation',
        from its activation to the last end."""
        case = self.case(case_id)
        items = []
        for record in self.members(case_id):
            start, end = _occurrence_window(record, case)
            if start is not None and end is not None and end > start:
                items.append((record['id'], start, end, 'case'))
        for record in self.fixed():
            start, end = record['window']
            if start is not None and end is not None and end > start:
                items.append((record['id'], start, end, 'fixed'))
        windows = {index: (start, end) for index, (_, start, end, _) in enumerate(items)}
        overlaps = [(start, end) for start, end, active in network_states(windows) if len(active) > 1]
        if items:
            first, last = min(item[1] for item in items), max(item[2] for item in items)
            items += [(stage_label(stage), stage['time'], last, 'variation') for stage in self.stages_used()
                      if stage.get('active') is not False and first < stage['time'] < last]
        return items, overlaps

    def _calculation_text(self, source=None):
        """How the preview names the calculation of a case; `source` is an identical case calculated before it."""
        levels = self.config['assessments']
        reused = 'reuse result from ' + source if source else ''
        if 'n-0' in levels:
            what, new = "(n-0)'; complete QDS period", 'separate QDS run'
        else:
            what, new = '{}; study times in the outage windows'.format(' and '.join(levels)), 'no QDS run'
        return '{}; {}'.format(what, 'evaluated from the kept run' if self.evaluate_stamp else reused or new)

    def _runs_text(self, calculated, reused):
        """The quasi-dynamic simulations "Start calculation" would run."""
        if self.evaluate_stamp:
            return 'none, the kept run of {} is evaluated again'.format(self.kept_text(self.evaluate_stamp))
        if 'n-0' not in self.config['assessments']:
            return 'no QDS run, only {}'.format(' and '.join(self.config['assessments']))
        return '{} reference + {} case run(s){}'.format(
            1 if setting_value('run_reference', self.settings_overrides()) else 0, calculated,
            ', {} identical case(s) reused'.format(reused) if reused else '')

    def calculation_preview(self):
        """Read-only plan of ready cases and their effective settings; never calculates."""
        problems, request = self.checked()
        if problems:
            return 'Fix the configuration problems below before starting.'
        def window_text(window):
            return ' to '.join(_format_pf_time(value) if value is not None else '?' for value in window)
        background = request['background']
        fixed = ', '.join(record['name'] for record in background) or 'none'
        lines = ['Results: ' + (RESULTS_CALCULATE if not self.evaluate_stamp else
                                'Re-evaluate the kept run of {} (no calculation)'.format(self.kept_text(self.evaluate_stamp))),
                 'Study: ' + self.study_text(),
                 'Assessment: ' + assessments_text(self.config.get('assessments')),
                 'Log: ' + LOG_LEVEL_LABELS[self.log_level()],
                 'Report: ' + self.report_text(),
                 'QDS period: ' + (self.qds_text if 'n-0' in self.config['assessments'] else
                                   'none, no quasi-dynamic simulation in this run'),
                 'Reference: ' + (('Rfix' if background else 'R0') if setting_value('run_reference', self.settings_overrides())
                                  else 'off'),
                 'Shared background: ' + fixed,
                 'Report filter: ' + self.monitoring_text(),
                 'Contingencies: ' + self.contingency_preview(),
                 'Filters: ' + self.filter_note(),
                 'Settings: ' + overrides_text(self.settings_overrides())]
        for record in background:
            lines.append('  {}: {}'.format(record['name'], window_text(record['window'])))
        for _, (first, rule, second) in self.rule_rows():
            lines.append('Rule: {} / {} / {}'.format(first, rule, second))
        calculated = {}
        ready = [plan for plan in request['cases'] if plan['status'] == PLAN_READY]
        for plan in ready:
            source = calculated.setdefault(plan['fingerprint'], plan['id'])
            lines += ['', '{} ({})'.format(plan['name'], plan['id']),
                      '  ' + self._calculation_text(source if source != plan['id'] else None),
                      '  Shared background: ' + fixed]
            if plan['description']:
                lines.append('  Description: ' + plan['description'])
            for record in plan['members']:
                lines.append('  {}: {}'.format(record['name'], window_text(plan['windows'][record['key']])))
        if not ready:
            lines += ['', 'No planning case is ready to calculate.']
        for plan in request['cases']:
            if plan['status'] != PLAN_READY:
                lines += ['', 'Not calculated: {} — {}'.format(plan['name'], plan['reason'])]
        if request['disabled']:
            lines += ['', 'Excluded (Run flag off): ' + ', '.join(self.case_label(item) for item in request['disabled'])]
        return '\n'.join(lines)

    def summary(self):
        """Short (label, value) lines of what "Start calculation" would calculate, and the problems found."""
        problems, request = self.checked()
        if problems:
            return [('QDS period', self.qds_text)], problems
        plans = request['cases']
        ready = [plan for plan in plans if plan['status'] == PLAN_READY]
        problems = ['{}: {}'.format(self.case_label(plan['id']), plan['reason']) for plan in plans if plan['status'] != PLAN_READY]
        problems += request['warnings']
        reused = len(ready) - len({plan['fingerprint'] for plan in ready})
        outages = {record['key'] for plan in plans for record in plan['members']}
        background = request['background']
        lines = [
            ('Cases selected', '{} of {}{}'.format(len(plans), len(self.config['cases']),
                                                   ': ' + ', '.join(self.case_label(plan['id']) for plan in plans) if plans else '')),
            ('Valid cases', str(len(ready))),
            ('Planned outages in cases', str(len(outages))),
            ('Fixed background outages', ', '.join(record['id'] for record in background) or 'none'),
            ('Reference', 'Rfix - with the fixed background outages' if background else 'R0 - no planned outage'),
            ('QDS period', self.period_line(ready)),
            ('Assessment', assessments_text(self.config.get('assessments'))),
            ('Assessed equipment', self.monitoring_text()),
            ('Settings', overrides_text(self.settings_overrides())),
            ('Calculation runs', self._runs_text(len(ready) - reused, reused)),
        ]
        return lines, problems

    def overview(self):
        """(step, caption, text) of what "Start calculation" would do; `step` is where it is chosen."""
        lines, _ = self.summary()
        values = dict(lines)
        if 'Cases selected' not in values:
            return [('cases', 'Cases', 'The configuration has problems; see below.')]
        overrides = self.settings_overrides()
        contingencies = any(item != 'n-0' for item in self.config['assessments'])
        rows = [('cases', 'Study', self.study_text()),
                ('cases', 'Cases', values['Cases selected']),
                ('cases', 'Fixed in every case', values['Fixed background outages']),
                ('calculation', 'Calculation', values['Assessment'])]
        if contingencies:
            rows += [('calculation', 'Method', dict(N1_METHOD_CHOICES)[overrides.get('n1_method', N1_METHOD_P)]),
                     ('calculation', 'Contingencies', self.contingency_preview())]
        rows += [('calculation', 'Reference', values['Reference'] if setting_value('run_reference', overrides) else
                  'off - violations are not split into new and pre-existing'),
                 ('calculation', 'Period', values['QDS period'])]
        if self.evaluate_stamp:
            rows.append(('calculation', 'Results', 'Nothing is calculated: the kept run of {} is evaluated again'.format(
                self.kept_text(self.evaluate_stamp))))
        elif 'n-0' in self.config['assessments']:
            rows.append(('calculation', 'QDS runs', values['Calculation runs']))
        rows += [('report', 'Assessed equipment', values['Assessed equipment']),
                 ('report', 'Report', self.report_text()),
                 ('advanced', 'Changed settings', values['Settings'])]
        return rows
