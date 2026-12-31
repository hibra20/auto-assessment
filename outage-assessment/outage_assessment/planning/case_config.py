"""Saved configuration of the planning cases: checking, loading and saving."""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import tempfile
from datetime import datetime

from .. import config as script_config
from ..config import (
    ASSESSMENTS, CASE_CONFIG_SCHEMA, CASE_CONFIG_SCHEMA_VERSION, CONFIG_FOLDER, MAX_CASES, PREVIOUS_CONFIG_FOLDER,
    REFERENCE_ID)
from ..version import PUBLISHER_VERSION
from ..values import finite_number
from ..runtime.errors import OutageAssessmentError
from ..settings import validate_settings
from ..runtime.logger import LOG_LEVELS, LOG_STANDARD, normalized_log_level


# ---------------------------------------------------------------------------
# Planning cases and time planner
#
# A planned outage object (IntPlannedout) is one occurrence: one execution of
# a technical outage with its own window. Occurrences that switch the same
# components belong to the same technical outage (definition). A planning case
# is a set of occurrences the engineer assigns; PowerFactory applies each of
# them in its own window, so one case passes through several network states.
# Everything in planning/ is read-only in PowerFactory and runs before any calculation.
# ---------------------------------------------------------------------------
# Case ids end up in ElmRes names, which PowerFactory keeps short; a dot
# would read as the class separator of a PowerFactory name.
CASE_ID_PATTERN = re.compile(r'^[A-Za-z0-9_-]{1,16}$')
RULE_KINDS = ('not_overlap', 'order', 'together')
DEFAULT_HTML_REPORT = True


def empty_case_config(project_key=''):
    return {'schema': CASE_CONFIG_SCHEMA, 'schema_version': CASE_CONFIG_SCHEMA_VERSION, 'revision': 0,
            'project': project_key, 'saved_at': '', 'saved_by': '', 'assessments': ['n-0'], 'background': [],
            'cases': [], 'rules': [], 'settings': {}, 'log_level': normalized_log_level(script_config.LOG_LEVEL),
            'study_name': '', 'html_report': DEFAULT_HTML_REPORT, 'html_open': False, 'html_folder': '', 'dashboard_export': False,
            'dashboard_folder': '', 'dashboard_database': '',
            'ignored_variations': []}


def _occurrence_window(record, plan_case):
    override = (plan_case.get('overrides') or {}).get(record['key'])
    if override:
        return finite_number(override[0]), finite_number(override[1])
    return record['window']


def upgrade_case_config(config):
    """Read version 1 as independent cases, without changing the saved file.

    Formerly inherited outages become direct assignments once. The old
    parent-first order preserves duplicate handling and effective own dates.
    Dependencies and alternative groups no longer restrict any case.
    """
    if not isinstance(config, dict) or config.get('schema') != CASE_CONFIG_SCHEMA or config.get('schema_version') != 1:
        return config
    upgraded = json.loads(json.dumps(config))
    upgraded['schema_version'] = CASE_CONFIG_SCHEMA_VERSION
    cases = upgraded.get('cases', [])
    if not isinstance(cases, list) or not all(isinstance(case, dict) for case in cases):
        return upgraded  # Structural validation supplies the precise error.
    for case in cases:
        for field in ('includes', 'requires'):
            if not _is_text_list(case.get(field, [])):
                raise OutageAssessmentError('Cannot upgrade case {!r}: {} must be a list of case ids.'.format(case.get('id'), field))
    # Check the ordinary fields before walking the legacy references.
    plain = dict(upgraded, cases=[{key: value for key, value in case.items() if key not in ('includes', 'requires')}
                                 for case in cases])
    plain.pop('exclusive_groups', None)
    problems = validate_case_config(plain, max_cases=None)
    if problems:
        raise OutageAssessmentError('Cannot upgrade case configuration: {}.'.format('; '.join(problems)))
    by_id = {case['id']: case for case in cases}

    def collect(case_id, trail=()):
        if case_id in trail:
            raise OutageAssessmentError('Cannot upgrade cases that include each other: {}.'.format(' -> '.join(trail + (case_id,))))
        if case_id not in by_id:
            raise OutageAssessmentError('Cannot upgrade: included case {!r} does not exist.'.format(case_id))
        part = by_id[case_id]
        yield part
        for child in part.get('includes') or ():
            yield from collect(child, trail + (case_id,))

    for original, case in zip(cases, plain['cases']):
        outages, overrides = [], dict(original.get('overrides') or {})
        for part in collect(original['id']):
            for key in part.get('outages') or ():
                if key not in outages:
                    outages.append(key)
                    # A parent's unused override must not override a child's date.
                    overrides.pop(key, None)
                    if key in (part.get('overrides') or {}):
                        overrides[key] = part['overrides'][key]
        case.update(outages=outages, overrides=overrides)
    if config.get('exclusive_groups') or any(case.get('includes') or case.get('requires') for case in cases):
        plain['migration_note'] = ('Cases are now independent. Previously shared outages were assigned directly; '
                                   'case dependencies and alternatives were removed. Review the case assignments before starting.')
    return plain


def plan_fingerprint(plan, background):
    """Identity of a calculation: the same active outages with the same windows give the same result."""
    parts = sorted('{}|{}|{}'.format(record['key'], *plan['windows'].get(record['key'], (None, None))) for record in plan['members'])
    parts += sorted('F|{}|{}|{}'.format(record['key'], *record['window']) for record in background)
    return hashlib.sha256('\n'.join(parts).encode('utf-8')).hexdigest()[:16]


def assessments_text(assessments):
    """'n-0/(n-0)' quasi-dynamic simulation, n-1, (n-1)'' for preview and log."""
    return ', '.join("n-0/(n-0)' quasi-dynamic simulation" if item == 'n-0' else item for item in assessments or ['n-0'])


def _is_text_list(value):
    return isinstance(value, list) and all(isinstance(item, str) and item for item in value)


def validate_case_config(config, max_cases=MAX_CASES):
    """Structural problems of a configuration, as messages; [] when it can be used.

    `max_cases` limits the number of planning cases (None: no limit, for the
    one-case-per-outage mode that runs without the case manager).

    A configuration may come from a hand-edited file, so every field is
    checked for its type before anything reads it.
    """
    if not isinstance(config, dict):
        return ['the configuration is not an object']
    problems = []
    if config.get('schema') != CASE_CONFIG_SCHEMA:
        problems.append('unknown schema {!r}'.format(config.get('schema')))
    if config.get('schema_version') != CASE_CONFIG_SCHEMA_VERSION:
        problems.append('schema version {!r} is not {}'.format(config.get('schema_version'), CASE_CONFIG_SCHEMA_VERSION))
    revision = config.get('revision', 0)
    if type(revision) is not int or revision < 0:
        problems.append('revision must be a non-negative integer')
    # 'mode' is a field of earlier versions (time optimisation); it is ignored and no longer saved.
    if config.get('mode', 'conservative') not in ('conservative', 'optimized'):
        problems.append('unknown calculation mode {!r}'.format(config.get('mode')))
    assessments = config.get('assessments', ['n-0'])
    if not _is_text_list(assessments) or not assessments or set(assessments) - set(ASSESSMENTS):
        problems.append('assessments must name at least one of {}'.format(', '.join(ASSESSMENTS)))
    if config.get('log_level', LOG_STANDARD) not in LOG_LEVELS:
        problems.append('log_level must be one of {}'.format(', '.join(LOG_LEVELS)))
    problems += ['{} must be true or false'.format(name) for name in ('html_report', 'html_open', 'dashboard_export')
                 if type(config.get(name, False)) is not bool]
    problems += ['{} must be text in one line'.format(name) for name in (
                     'study_name', 'html_folder', 'dashboard_folder', 'dashboard_database')
                 if not isinstance(config.get(name, ''), str) or len(config.get(name, '').splitlines()) > 1]
    if not _is_text_list(config.get('background', [])):
        problems.append('background must be a list of planned outage paths')
    problems += ['settings: ' + problem for _, problem in validate_settings(config.get('settings', {}))]
    if not _is_text_list(config.get('ignored_variations', [])):
        problems.append('ignored_variations must be a list of variation paths')
    if not isinstance(config.get('migration_note', ''), str):
        problems.append('migration_note must be text')
    if 'exclusive_groups' in config:
        problems.append('case alternatives are no longer supported; assign planned outages directly to each case')
    cases = config.get('cases', [])
    if not isinstance(cases, list) or not all(isinstance(case, dict) for case in cases):
        return problems + ['cases must be a list of objects']
    if max_cases is not None and len(cases) > max_cases:
        problems.append('at most {} planning cases are allowed, the configuration has {}'.format(max_cases, len(cases)))
    seen = set()
    for number, case in enumerate(cases, 1):
        identifier = case.get('id')
        label = 'case {}'.format(identifier if isinstance(identifier, str) and identifier else '#{}'.format(number))
        if not isinstance(identifier, str) or not CASE_ID_PATTERN.match(identifier) or identifier.upper() == REFERENCE_ID:
            problems.append('{}: id {!r} is not allowed (letters, digits, _ and -, up to 16 characters, not REF)'.format(label, identifier))
        elif identifier in seen:
            problems.append('{}: id is used twice'.format(label))
        if isinstance(identifier, str):
            seen.add(identifier)
        if not isinstance(case.get('name', ''), str) or not isinstance(case.get('description', ''), str):
            problems.append('{}: name and description must be text'.format(label))
        if not isinstance(case.get('enabled', True), bool):
            problems.append('{}: enabled must be true or false'.format(label))
        if not _is_text_list(case.get('outages', [])):
            problems.append('{}: outages must be a list of texts'.format(label))
        if 'includes' in case or 'requires' in case:
            problems.append('{}: case relations are no longer supported; assign planned outages directly'.format(label))
        overrides = case.get('overrides', {})
        if not isinstance(overrides, dict):
            problems.append('{}: overrides must be an object'.format(label))
            continue
        for key, window in overrides.items():
            numbers = [finite_number(value) for value in window] if isinstance(window, list) else []
            if len(numbers) != 2 or None in numbers or numbers[1] <= numbers[0]:
                problems.append('{}: own dates of {!r} must be [start, end] in epoch seconds with end after start'.format(label, key))
    rules = config.get('rules', [])
    if not isinstance(rules, list) or not all(isinstance(rule, dict) for rule in rules):
        problems.append('rules must be a list of objects')
    else:
        for rule in rules:
            if rule.get('kind') not in RULE_KINDS:
                problems.append('unknown rule {!r}'.format(rule.get('kind')))
            elif not all(isinstance(rule.get(side), str) and rule.get(side) for side in ('first', 'second')):
                problems.append('rule {} needs a first and a second planned outage'.format(rule['kind']))
    return problems


def legacy_case_config_path(project_key):
    """Where Outage Assessment 8.0 (schema 1) keeps the cases of a project; this version only reads that file."""
    folder = script_config.CASE_CONFIG_DIR or os.path.join(os.path.expanduser('~'), CONFIG_FOLDER, 'cases')
    stem = re.sub(r'[^A-Za-z0-9_.-]+', '_', project_key.rsplit('\\', 1)[-1])[:40] or 'project'
    digest = hashlib.sha256(project_key.encode('utf-8')).hexdigest()[:8]
    return os.path.join(folder, '{}_{}.json'.format(stem, digest))


def case_config_path(project_key):
    """The file this version saves to. It has its own name, so a schema-2 file never replaces the
    schema-1 file that the delivered gridlens-powerfactory script reads for the same project."""
    stem, extension = os.path.splitext(legacy_case_config_path(project_key))
    return '{}.v{}{}'.format(stem, CASE_CONFIG_SCHEMA_VERSION, extension)


def guide_mark_path():
    """The file that says this user has finished or skipped the guided tour; next to the cases folder."""
    folder = script_config.CASE_CONFIG_DIR or os.path.join(os.path.expanduser('~'), CONFIG_FOLDER)
    return os.path.join(folder, 'guide_seen')


def guide_seen():
    return os.path.exists(guide_mark_path())


def mark_guide_seen():
    """False when the mark cannot be written; the tour then shows again next time."""
    try:
        os.makedirs(os.path.dirname(guide_mark_path()), exist_ok=True)
        with open(guide_mark_path(), 'w', encoding='utf-8') as stream:
            stream.write(PUBLISHER_VERSION + '\n')
    except OSError:
        return False
    return True


def _legacy_sibling(path):
    """The schema-1 file next to a versioned path, or None."""
    marker = '.v{}.json'.format(CASE_CONFIG_SCHEMA_VERSION)
    return path[:-len(marker)] + '.json' if path.endswith(marker) else None


def _previous_folder_paths(path):
    """The same file (and its schema-1 sibling) in the folder of the former name; none with CASE_CONFIG_DIR."""
    if script_config.CASE_CONFIG_DIR:
        return []
    earlier = os.path.join(os.path.expanduser('~'), PREVIOUS_CONFIG_FOLDER, 'cases', os.path.basename(path))
    return [earlier, _legacy_sibling(earlier)]


def load_case_config(path):
    """The saved configuration, or None when there is none; a damaged file raises.

    Only the structure is checked here, not the number of cases: a file with
    more cases than MAX_CASES (e.g. saved by Outage Assessment 8.0) must still open in
    the case manager, where cases can be deleted. Calculating and saving it is
    refused with the reason (resolve_request, save_case_config).
    """
    if not os.path.isfile(path):
        # Not saved by this version yet: start from an earlier file, read only (schema 1, or the folder of the
        # former name); the next save writes here.
        earlier = [candidate for candidate in [_legacy_sibling(path)] + _previous_folder_paths(path)
                   if candidate and os.path.isfile(candidate)]
        if not earlier:
            return None
        path = earlier[0]
    try:
        with open(path, 'r', encoding='utf-8') as handle:
            config = json.load(handle)
    except (OSError, ValueError) as exc:
        raise OutageAssessmentError('The saved case configuration {} cannot be read: {}'.format(path, exc)) from None
    try:
        config = upgrade_case_config(config)
    except OutageAssessmentError as exc:
        raise OutageAssessmentError('The saved case configuration {} cannot be upgraded: {}'.format(path, exc)) from None
    problems = validate_case_config(config, max_cases=None)
    if problems:
        raise OutageAssessmentError('The saved case configuration {} is invalid: {}'.format(path, '; '.join(problems)))
    return config


def _keep_damaged_file(path):
    """Copy a saved file that cannot be read to a name of its own beside it; the name, or None when there is no damage."""
    if not os.path.isfile(path):
        return None
    try:
        load_case_config(path)
        return None
    except OutageAssessmentError:
        name = '{}.damaged-{}'.format(path, datetime.now().strftime('%Y%m%d-%H%M%S'))
    copy, number = name, 1
    while os.path.exists(copy):
        number += 1
        copy = '{}-{}'.format(name, number)
    shutil.copy2(path, copy)
    return copy


def save_case_config(path, config, user=''):
    """Write the configuration with the next revision; the project itself is not touched.

    A damaged file is never lost: it is copied before it is replaced, and nothing is saved when that fails.
    Returns what was written; 'damaged_copy' (not in the file) names such a copy.
    """
    path = os.fspath(path)
    problems = validate_case_config(config)
    if problems:
        raise OutageAssessmentError('The case configuration was not saved: {}'.format('; '.join(problems)))
    stored = dict(config, revision=int(config.get('revision') or 0) + 1,
                  saved_at=datetime.now().astimezone().strftime('%Y-%m-%d %H:%M:%S %z'), saved_by=user)
    # The upgrade note is a one-time hint; once saved, the cases are the reviewed ones.
    stored.pop('migration_note', None)
    stored.pop('mode', None)
    folder = os.path.dirname(path)
    if folder:
        os.makedirs(folder, exist_ok=True)
    temporary = damaged = None
    try:
        with tempfile.NamedTemporaryFile(mode='w', encoding='utf-8', dir=folder or '.',
                                         prefix=os.path.basename(path) + '.', suffix='.tmp', delete=False) as handle:
            temporary = handle.name
            json.dump(stored, handle, indent=2, sort_keys=True, allow_nan=False)
            handle.flush()
            os.fsync(handle.fileno())
        damaged = _keep_damaged_file(path)
        os.replace(temporary, path)
    except (OSError, TypeError, ValueError) as exc:
        raise OutageAssessmentError('The case configuration {} was not saved: {}'.format(path, exc)) from exc
    finally:
        if temporary is not None and os.path.exists(temporary):
            os.remove(temporary)
    config['revision'] = stored['revision']
    config.pop('migration_note', None)
    return dict(stored, damaged_copy=damaged) if damaged else stored
