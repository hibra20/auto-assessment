"""Settings of the assessment: definition, checks and the values active in the current run."""

from __future__ import annotations

import math
import re

from . import config as script_config
from .config import (
    CLASSIFICATION_VERSION, ENERGIZED_MIN_PU, LOADING_DELTA_TOLERANCE, LOADING_MAX, LOADING_WARNING,
    N1_METHOD_CHOICES, N1_METHOD_P, N1_STEP_HOURS, VOLTAGE_DELTA_TOLERANCE, VOLTAGE_MAX, VOLTAGE_MIN,
    VOLTAGE_WARNING_MARGIN)
from .values import element_label, format_limit
from .state import timed
from .runtime.errors import OutageAssessmentError


# ---------------------------------------------------------------------------
# Settings: limits, restrictions and classification parameters
#
# Category A changes result evaluation only. Category B affects calculation
# scope or describes PowerFactory calculation settings. Settings marked
# editable=False are read only. Overrides are stored in the case configuration
# under 'settings'; native storage in the PowerFactory project is not verified.
# ---------------------------------------------------------------------------


def voltage_band(nominal_kv=None):
    """Permitted voltage in p.u. of the nominal voltage (lower, upper): one band for every voltage level."""
    return default_voltage_limits()


def voltage_limits(item):
    return item.get('limits') or default_voltage_limits()


SETTINGS_VERSION = '1.0'
# Origin of a setting: the tool's default, PowerFactory (read only) or the engineer.
SOURCE_OUTAGE_ASSESSMENT, SOURCE_POWERFACTORY, SOURCE_USER = 'default', 'PowerFactory', 'user'
CATEGORY_EVALUATION, CATEGORY_CALCULATION = 'A', 'B'
N1_LIMITS_POWERFACTORY, N1_LIMITS_GLOBAL = 'powerfactory', 'global'
N1_LIMIT_CHOICES = ((N1_LIMITS_POWERFACTORY, 'use PowerFactory limits'), (N1_LIMITS_GLOBAL, 'global assessment limit'))
ON_OFF_CHOICES = ((True, 'on'), (False, 'off'))
# Upper bounds of the count settings: beyond them a run takes hours or the report gets unreadable.
COUNT_LIMITS = {'n1_step_hours': 24}
NOT_VERIFIED = 'not verified yet'
CONTINGENCY_SETTINGS_NOTE = (
    'Read only: set in the contingency analysis (ComSimoutage) of the study case; Outage Assessment reads it '
    'and does not change it.')
# A floating-point result that lies this close to a limit is treated as on the limit: PowerFactory writes
# results in single or double precision, and 1e-9 is far below any meaningful %-point or p.u. difference.
NUMERIC_TOLERANCE = 1e-9


def _setting(key, section, label, unit, default, kind, category=CATEGORY_EVALUATION, editable=True, applies='n-0',
             source=SOURCE_OUTAGE_ASSESSMENT, note='', choices=None):
    return {'key': key, 'section': section, 'label': label, 'unit': unit, 'default': default, 'kind': kind,
            'category': category, 'editable': editable, 'applies': applies, 'source': source, 'note': note,
            'choices': choices or (N1_LIMIT_CHOICES if kind == 'choice' else None)}


def _contingency_setting(key, label):
    return _setting(key, 'Contingency analysis', label, '', None, 'text', CATEGORY_CALCULATION, False, "n-1, (n-1)'",
                    SOURCE_POWERFACTORY, CONTINGENCY_SETTINGS_NOTE)


SETTINGS = (
    _setting('monitoring_grids', 'Network scope', 'Report filter: assessed equipment, grids', '', (), 'grids',
             applies="n-0, n-1, (n-1)'",
             note='evaluation only, also in a re-evaluation; no grid selected: every grid'),
    _setting('contingency_grids', 'Network scope', 'n-1/(n-1)\' filter: grids of the outaged equipment', '', None, 'grids',
             CATEGORY_CALCULATION, applies="n-1, (n-1)'", source=SOURCE_OUTAGE_ASSESSMENT,
             note='calculation: one contingency per branch element, generator and load in these grids; none: every grid'),
    _setting('line_warning', 'Thermal limits', 'Warning threshold, lines', '%', LOADING_WARNING, 'limit'),
    _setting('transformer_warning', 'Thermal limits', 'Warning threshold, transformers', '%', LOADING_WARNING, 'limit'),
    _setting('line_limit', 'Thermal limits', "Maximum loading for n-0/(n-0)', lines", '%', LOADING_MAX, 'limit'),
    _setting('transformer_limit', 'Thermal limits', "Maximum loading for n-0/(n-0)', transformers", '%', LOADING_MAX, 'limit'),
    _setting('n1_limit_mode', 'Thermal limits', "Limits for n-1 and (n-1)'", '', N1_LIMITS_POWERFACTORY, 'choice',
             applies="n-1, (n-1)'"),
    _setting('n1_limit_global', 'Thermal limits', "Global assessment limit for n-1 and (n-1)'", '%', LOADING_MAX, 'limit',
             applies="n-1, (n-1)'", note='only used with a global assessment limit'),
    _setting('assess_voltage', 'Voltage limits', 'Assess voltages', '', True, 'choice', applies="n-0, n-1, (n-1)'",
             choices=ON_OFF_CHOICES,
             note='off: only loadings are assessed and no node voltage is recorded or read'),
    _setting('voltage_min_pu', 'Voltage limits', 'Minimum voltage, every voltage level', 'p.u.', VOLTAGE_MIN, 'pu',
             note='Outage Assessment proposal, to be confirmed by the engineer'),
    _setting('voltage_max_pu', 'Voltage limits', 'Maximum voltage, every voltage level', 'p.u.', VOLTAGE_MAX, 'pu',
             note='Outage Assessment proposal, to be confirmed by the engineer'),
    _setting('voltage_warning_margin', 'Voltage limits', 'Warning reserve, voltage', 'p.u.', VOLTAGE_WARNING_MARGIN,
             'tolerance', note='a node this close to a voltage limit is marked in the reserves; no violation'),
    _setting('energized_min_pu', 'Voltage limits', 'De-energised below', 'p.u.', ENERGIZED_MIN_PU, 'pu',
             note='a node below this voltage counts as de-energised at that time step, not as a value'),
    _setting('post_fault_voltage', 'Voltage limits', 'Post-fault voltage limits', '', None, 'text', editable=False,
             applies="n-1, (n-1)'", source=SOURCE_POWERFACTORY, note=CONTINGENCY_SETTINGS_NOTE),
    _setting('loading_change_tolerance', 'Classification', "n-0/(n-0)' change tolerance, loading", '%-points',
             LOADING_DELTA_TOLERANCE, 'tolerance'),
    _setting('voltage_change_tolerance', 'Classification', "n-0/(n-0)' change tolerance, voltage", 'p.u.',
             VOLTAGE_DELTA_TOLERANCE, 'tolerance'),
    _setting('limit_tolerance_loading', 'Classification', 'Limit tolerance, loading', '%-points', 0.0, 'tolerance',
             applies="n-1, (n-1)'"),
    _setting('limit_tolerance_voltage', 'Classification', 'Limit tolerance, voltage', 'p.u.', 0.0, 'tolerance',
             applies="n-1, (n-1)'"),
    _setting('numeric_tolerance', 'Classification', 'Numerical comparison tolerance', 'unit of the value',
             NUMERIC_TOLERANCE, 'tolerance', applies="n-1, (n-1)'"),
    _setting('worsened_tolerance_loading', 'Classification', 'WORSENED versus PRE_EXISTING, loading', '%-points',
             LOADING_DELTA_TOLERANCE, 'tolerance', applies="n-1, (n-1)'"),
    _setting('worsened_tolerance_voltage', 'Classification', 'WORSENED versus PRE_EXISTING, voltage', 'p.u.',
             VOLTAGE_DELTA_TOLERANCE, 'tolerance', applies="n-1, (n-1)'"),
    _setting('improved_tolerance_loading', 'Classification', 'IMPROVED versus PRE_EXISTING, loading', '%-points',
             LOADING_DELTA_TOLERANCE, 'tolerance', applies="n-1, (n-1)'"),
    _setting('improved_tolerance_voltage', 'Classification', 'IMPROVED versus PRE_EXISTING, voltage', 'p.u.',
             VOLTAGE_DELTA_TOLERANCE, 'tolerance', applies="n-1, (n-1)'"),
    _setting('margin_warning_loading', 'Classification', 'Reduced margin warning from, loading', '%', LOADING_WARNING,
             'limit', applies="n-1, (n-1)'"),
    _setting('run_reference', 'Run', 'Reference case (REF)', '', script_config.RUN_REFERENCE_CASE, 'choice', choices=ON_OFF_CHOICES,
             note='off: no comparison with a reference, every violation counts as found in the case'),
    _setting('qds_step_hours', 'Run', 'Simulation time step', 'h', 0, 'whole', CATEGORY_CALCULATION,
             applies="n-0, n-1, (n-1)'",
             note='whole hours, 0 = as set in ComStatsim; written to ComStatsim for the run and restored'),
    _setting('n1_method', 'Run', 'n-1/(n-1)\' method', '', N1_METHOD_P, 'choice', CATEGORY_CALCULATION,
             applies="n-1, (n-1)'", choices=N1_METHOD_CHOICES,
             note='DC screening calculates in AC only the contingencies found critical for a loading, Flow estimate only the '
                  'worst study time of every topology with all contingencies; the rest has no result, also no voltages. '
                  'DC time series calculates nothing in AC: it estimates every study time with distribution factors, and '
                  'the estimates are only in the log and the HTML report'),
    _setting('n1_only_critical', 'Run', "n-1 only where (n-1)' is critical", '', False, 'choice', CATEGORY_CALCULATION,
             applies="(n-1)'", choices=ON_OFF_CHOICES,
             note="on: (n-1)' is calculated first and n-1 only for the contingencies and study times at which it shows a "
                  'violation or does not converge; RESOLVED, OK and the n-1 figures then cover only those'),
    _setting('n1_parallel_sweep', 'Run', 'Parallel computation of the n-1 time sweep', '', False, 'choice',
             CATEGORY_CALCULATION, applies="n-1, (n-1)'", choices=ON_OFF_CHOICES,
             note='on: PowerFactory splits the study times of every n-1/(n-1)\' time sweep over several processes; '
                  'faster only if a sweep takes much longer than starting them'),
    _setting('n1_step_hours', 'Run', "n-1/(n-1)' time step without n-0/(n-0)'", 'h', N1_STEP_HOURS, 'count',
             CATEGORY_CALCULATION, applies="n-1, (n-1)'",
             note="only when n-0/(n-0)' is not ticked: the n-1/(n-1)' time sweep samples the outage windows with this step; "
                  "with n-0/(n-0)' it uses the QDS steps"),
    _contingency_setting('contingency_set', 'Contingency set'),
    _contingency_setting('contingency_categories', 'Equipment categories with contingencies'),
    _contingency_setting('monitored_scope', 'Monitored equipment and network areas'),
    _contingency_setting('calculation_method', 'Load flow method (AC / DC)'),
    _contingency_setting('islanding', 'Islanding'),
    _contingency_setting('unsupplied_load', 'Unsupplied load'),
    _contingency_setting('load_shedding', 'Load shedding'),
    _contingency_setting('post_fault_phases', 'Post-fault time phases'),
    _contingency_setting('remedial_actions', 'Remedial actions'),
)
SETTINGS_BY_KEY = {setting['key']: setting for setting in SETTINGS}
SAME_AS_ASSESSMENT = 'every grid (no n-1/(n-1)\' grid filter)'
# (lower, upper) pairs that must keep lower < upper; (warning, limit) pairs that must keep warning <= limit.
_ORDERED_PAIRS = (('energized_min_pu', 'voltage_min_pu'), ('voltage_min_pu', 'voltage_max_pu'))
_WARNING_PAIRS = (('line_warning', 'line_limit'), ('transformer_warning', 'transformer_limit'))


def default_settings():
    """The editable values as Outage Assessment ships them."""
    return {setting['key']: setting['default'] for setting in SETTINGS if setting['editable']}


def parse_setting(key, text):
    """(value, None) for a valid entry of one field, or (None, message)."""
    setting = SETTINGS_BY_KEY.get(key)
    if setting is None:
        return None, 'unknown setting {!r}'.format(key)
    if not setting['editable']:
        return None, '{} is read only: {}'.format(setting['label'], setting['note'] or NOT_VERIFIED)
    if setting['kind'] == 'grids':
        return parse_grids(key, text)
    if setting['kind'] == 'elements':
        return parse_elements(key, text)
    if setting['kind'] == 'choice':
        return (text, None) if any(text == value and type(text) is type(value) for value, _ in setting['choices']) else (
            None, '{}: choose one of {}'.format(setting['label'], ', '.join(label for _, label in setting['choices'])))
    value = text if isinstance(text, (int, float)) and not isinstance(text, bool) else None
    if isinstance(text, str) and re.match(r'^\s*[+-]?(\d+([.,]\d*)?|[.,]\d+)([eE][+-]?\d+)?\s*$', text):
        value = float(text.strip().replace(',', '.'))
    if value is None or not math.isfinite(float(value)):
        return None, '{}: enter a finite number in {}'.format(setting['label'], setting['unit'] or 'its unit')
    value = float(value)
    if setting['kind'] in ('limit', 'kv', 'pu') and value <= 0:
        return None, '{} must be greater than 0 {}'.format(setting['label'], setting['unit']).rstrip()
    if setting['kind'] == 'tolerance' and value < 0:
        return None, '{} must not be negative'.format(setting['label'])
    if setting['kind'] == 'whole':
        if value != int(value) or value < 0:
            return None, '{}: enter a whole number, 0 or more'.format(setting['label'])
        return int(value), None
    if setting['kind'] == 'count':
        if value != int(value) or not 1 <= value <= COUNT_LIMITS[key]:
            return None, '{}: enter a whole number from 1 to {}'.format(setting['label'], COUNT_LIMITS[key])
        return int(value), None
    return value, None


def parse_elements(key, value):
    """An element selection: a list of distinct element keys (full PowerFactory names)."""
    if not isinstance(value, (list, tuple)) or not all(isinstance(name, str) and name.strip() for name in value):
        return None, '{}: a list of elements is needed'.format(SETTINGS_BY_KEY[key]['label'])
    names = tuple(name.strip() for name in value)
    if len(set(names)) != len(names):
        return None, '{}: an element is selected twice'.format(SETTINGS_BY_KEY[key]['label'])
    return tuple(sorted(names, key=str.casefold)), None


def parse_grids(key, value):
    """A grid selection: a list of distinct grid names; None for the contingencies means every grid (no filter)."""
    if value is None and key == 'contingency_grids':
        return None, None
    if not isinstance(value, (list, tuple)) or not all(isinstance(name, str) and name.strip() for name in value):
        return None, '{}: a list of grid names is needed'.format(SETTINGS_BY_KEY[key]['label'])
    names = tuple(name.strip() for name in value)
    if len(set(names)) != len(names):
        return None, '{}: a grid is selected twice'.format(SETTINGS_BY_KEY[key]['label'])
    return tuple(sorted(names, key=str.casefold)), None


# Settings of earlier versions that no longer exist; a saved value is ignored, not an error. n-1 has only the grid
# filter and defines a contingency for every element there, and the element tables list exactly the elements over
# their limit. The number of planning cases is fixed at MAX_CASES; study times are not limited.
RETIRED_SETTINGS = ('contingency_elements', 'loading_appendix_delta', 'voltage_appendix_delta', 'max_cases',
                    'max_n1_times', 'top_n', 'max_plot_points',
                    'qds_step', 'n1_step', 'qds_period')


def current_overrides(overrides):
    """The overrides without settings that no longer exist; a saved configuration may still hold them."""
    return {key: value for key, value in (overrides or {}).items() if key not in RETIRED_SETTINGS}


def validate_settings(overrides):
    """(key, message) for every problem of a set of overrides; [] when they can be used."""
    if not isinstance(overrides, dict):
        return [('settings', 'settings must be an object of overrides')]
    problems = []
    values = default_settings()
    for key, value in overrides.items():
        if key in RETIRED_SETTINGS:
            continue
        parsed, problem = parse_setting(key, value)
        if problem:
            problems.append((key, problem))
        else:
            values[key] = parsed
    if problems:
        return problems
    for lower, upper in _ORDERED_PAIRS:
        if values[lower] >= values[upper]:
            problems.append((lower, '{} ({} {}) must be below {} ({} {})'.format(
                SETTINGS_BY_KEY[lower]['label'], format_limit(values[lower]), SETTINGS_BY_KEY[lower]['unit'],
                SETTINGS_BY_KEY[upper]['label'], format_limit(values[upper]), SETTINGS_BY_KEY[upper]['unit'])))
    for warning, limit in _WARNING_PAIRS:
        if values[warning] > values[limit]:
            problems.append((warning, '{} ({} %) must not exceed {} ({} %)'.format(
                SETTINGS_BY_KEY[warning]['label'], format_limit(values[warning]), SETTINGS_BY_KEY[limit]['label'],
                format_limit(values[limit]))))
    return problems


def effective_settings(overrides=None):
    """Every editable value with the overrides applied; raises OutageAssessmentError for invalid overrides."""
    overrides = overrides or {}
    problems = validate_settings(overrides)
    if problems:
        raise OutageAssessmentError('The settings cannot be used: {}.'.format('; '.join(message for _, message in problems)))
    values = default_settings()
    for key, value in overrides.items():
        if key not in RETIRED_SETTINGS:
            values[key] = parse_setting(key, value)[0]
    return values


def clean_overrides(values):
    """Only the values that differ from the Outage Assessment default; equal values are no override."""
    defaults = default_settings()
    return {key: value for key, value in values.items() if key in defaults and value != defaults[key]}


def setting_source(key, overrides=None):
    return SOURCE_USER if key in (overrides or {}) else SETTINGS_BY_KEY[key]['source']


def setting_text(key, value):
    setting = SETTINGS_BY_KEY[key]
    if setting['kind'] == 'grids':
        if value is None:
            return SAME_AS_ASSESSMENT
        return ', '.join(value) if value else 'every grid'
    if setting['kind'] == 'elements':
        return ', '.join(element_label(key) for key in value) if value else 'every element'
    if value is None:
        return NOT_VERIFIED
    if setting['kind'] == 'whole' and not value:
        return 'as set in ComStatsim'
    if setting['kind'] == 'choice':
        return dict(setting['choices']).get(value, str(value))
    return '{} {}'.format(format_limit(value) if setting['kind'] != 'tolerance' else '{:g}'.format(value),
                          setting['unit']).strip()


def overrides_text(overrides):
    """'line limit 110 % (Outage Assessment 100 %); ...' or 'Outage Assessment defaults'."""
    if not overrides:
        return 'Outage Assessment defaults, no user override'
    return '; '.join('{} = {} (Outage Assessment default {})'.format(
        SETTINGS_BY_KEY[key]['label'], setting_text(key, value), setting_text(key, SETTINGS_BY_KEY[key]['default']))
        for key, value in sorted(overrides.items()))


def settings_snapshot(overrides=None):
    """The immutable record of the settings one run uses: values, sources, overrides and versions.

    It is built once at the start of a run, after the case manager has closed;
    later changes in the window cannot change what a published result meant.
    """
    overrides = dict(overrides or {})
    values = effective_settings(overrides)
    return {
        'settings_version': SETTINGS_VERSION,
        'classification_version': CLASSIFICATION_VERSION,
        'values': values,
        'sources': {key: setting_source(key, overrides) for key in values},
        'overrides': clean_overrides(dict((key, values[key]) for key in overrides if key in values)),
        'calculation_parameters': {setting['key']: NOT_VERIFIED if not setting['editable'] else
                                       setting_text(setting['key'], values[setting['key']])
                                       for setting in SETTINGS if setting['category'] == CATEGORY_CALCULATION},
        'storage': 'provisional: case configuration file (JSON); native PowerFactory storage not verified yet',
    }


# The settings of the running assessment; None means the Outage Assessment defaults.
_ACTIVE_SETTINGS = None


@timed("prepare the request")
def activate_settings(overrides=None):
    """Use these settings for the assessment that follows; returns the snapshot."""
    global _ACTIVE_SETTINGS
    snapshot = settings_snapshot(overrides)
    _ACTIVE_SETTINGS = dict(snapshot['values'])
    return snapshot


def reset_settings():
    global _ACTIVE_SETTINGS
    _ACTIVE_SETTINGS = None


def active_overrides():
    """The overrides of the active settings; {} with the Outage Assessment defaults."""
    return clean_overrides(_ACTIVE_SETTINGS or {})


# Settings whose default is a script constant: setting_value() reads the user override, else the constant.
_SETTING_CONSTANTS = {
    'energized_min_pu': 'ENERGIZED_MIN_PU',
    'run_reference': 'RUN_REFERENCE_CASE',
    'n1_step_hours': 'N1_STEP_HOURS',
}


def setting_value(key, overrides=None):
    """A setting of _SETTING_CONSTANTS: the override of `overrides` (default: the active settings), else the constant."""
    found = active_overrides() if overrides is None else overrides
    if key in found:
        value, problem = parse_setting(key, found[key])
        if problem is None:
            return value
    return getattr(script_config, _SETTING_CONSTANTS[key])


def current_setting(key):
    if _ACTIVE_SETTINGS is not None and key in _ACTIVE_SETTINGS:
        return _ACTIVE_SETTINGS[key]
    return SETTINGS_BY_KEY[key]['default']


def loading_limit(category):
    return current_setting('transformer_limit' if category == 'transformer' else 'line_limit')


def loading_warning(category):
    return current_setting('transformer_warning' if category == 'transformer' else 'line_warning')


def voltage_warning_margin():
    return current_setting('voltage_warning_margin')


def default_voltage_limits():
    return current_setting('voltage_min_pu'), current_setting('voltage_max_pu')


def change_tolerance(category):
    """The n-0 change tolerance: %-points for loading, p.u. for voltage."""
    return current_setting('voltage_change_tolerance' if category == 'voltage' else 'loading_change_tolerance')


def loading_limits_text():
    line, transformer = loading_limit('line'), loading_limit('transformer')
    if line == transformer:
        return 'Violation when loading > {} %.'.format(format_limit(line))
    return 'Violation when loading > {} % (lines) or > {} % (transformers).'.format(format_limit(line), format_limit(transformer))


def voltages_assessed():
    return current_setting('assess_voltage')


VOLTAGES_OFF_TEXT = "Voltages not assessed ('Assess voltages' is off)."


def voltage_limits_text():
    if not voltages_assessed():
        return VOLTAGES_OFF_TEXT
    lower, upper = default_voltage_limits()
    return ('Permitted voltage band: {} to {} p.u. of the nominal voltage, for every voltage level. Values on the band '
            'limit are no violation.'.format(format_limit(lower), format_limit(upper)))
