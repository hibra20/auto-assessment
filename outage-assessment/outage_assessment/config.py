"""Defaults of the settings, names and fixed values shared by the whole package."""

from __future__ import annotations

# Where the tool itself works; PowerFactory calculates in both cases.
#   False  everything inside PowerFactory: no Python process of its own for the n-1 comparison, the HTML report or the
#          setup. Only what is missing is still installed once with pip.
#   True   the n-1 comparison, the HTML report and the setup run in Python processes beside PowerFactory. Large n-1
#          studies are evaluated much faster this way, but need more memory.
EXTERNAL_PROCESSES = False

HOST_TABLE_PREFIX = 'Scripted'
# Defaults of the settings (SETTINGS); a run uses the active settings
# through loading_limit(), voltage_band(), setting_value() and the other
# helpers, never these names directly (a constant is the default of its setting).
LOADING_MAX = 100.0
# Loading classes start here.
LOADING_WARNING = 80.0
# Smaller changes count as unchanged: %-points for loading, p.u. for voltage.
LOADING_DELTA_TOLERANCE = 0.1
VOLTAGE_DELTA_TOLERANCE = 0.001
# Permitted voltage band in p.u. of the nominal voltage, the same for every voltage level.
VOLTAGE_MIN = 0.9
VOLTAGE_MAX = 1.1
VOLTAGE_WARNING_MARGIN = 0.01  # p.u. from a band edge: a small reserve, no violation
# Below this a node counts as de-energised at that time step, not as a value.
ENERGIZED_MIN_PU = 0.1
# Time step of the n-1 study times when no quasi-dynamic simulation runs (n-1 only): the windows of the planned
# outages are sampled every N1_STEP_HOURS; with n-0 the n-1 study times are the QDS steps instead.
N1_STEP_HOURS = 1
# How n-1 chooses the load flows it calculates in AC.
N1_METHOD_FULL, N1_METHOD_P, N1_METHOD_E, N1_METHOD_SERIES = 'full', 'P', 'E', 'T'
# The names shown to the user; 'P', 'E' and 'T' are the values kept in saved configurations and result objects.
# The DC time series calculates nothing in AC: its results are estimates and enter no finding.
N1_METHOD_NAMES = {N1_METHOD_P: 'DC screening', N1_METHOD_E: 'Flow estimate', N1_METHOD_SERIES: 'DC time series'}
N1_ESTIMATE_ONLY_TEXT = ('only estimated with the DC time series, nothing calculated in AC; the estimates are in the '
                         'log and in the HTML report')
N1_METHOD_CHOICES = tuple(N1_METHOD_NAMES.items()) + ((N1_METHOD_FULL, 'Full AC'),)

TEMPLATE_NAME = 'MASTER_OUTAGE_ASSESSMENT'
TEMPLATE_VERSION = '7.7.0'
DATA_CONTRACT_VERSION = '7.7'
RUN_REFERENCE_CASE = True
# Where the planning cases come from:
#   'gui'        open the case manager; without PyQt the run stops and
#                calculates nothing
#   'saved'      the configuration saved for this project, no dialog
#   'per_outage' one case per planned outage in the simulated period
CASE_SOURCE = 'gui'
# Folder of the saved case configurations; '' is ~/OutageAssessment/cases.
CASE_CONFIG_DIR = ''
# How much the output window shows; chosen per project in the case manager (Calculation -> Log), this is the
# default. 'compact', 'standard', 'detailed' or 'diagnostic'. Warnings and errors are always shown.
LOG_LEVEL = 'standard'
# The folder of the saved cases below the home folder; the one of the former name is read until a save here.
CONFIG_FOLDER, PREVIOUS_CONFIG_FOLDER = 'OutageAssessment', 'GridLens'
# Most planning cases of one run.
# Cases receive IDs C1, C2, ...; the engineer supplies their names.
MAX_CASES = 5
CASE_CONFIG_SCHEMA = 'outage_assessment.cases'
CASE_CONFIG_SCHEMA_VERSION = 2
# Available assessments. (n-1)' is compared with n-1 when both are chosen; alone it is calculated and compared with
# nothing, and its results carry the level N1_PRIME_ALONE.
N1_REFERENCE, N1_PRIME = 'n-1', "(n-1)'"
ASSESSMENTS = ('n-0', N1_REFERENCE, N1_PRIME)
N1_PRIME_ALONE = "(n-1)' only"
# A violation that is not split into new and pre-existing, and the n-1 side of a report without n-1.
N1_EXCEEDED, N1_NOT_CALCULATED = 'EXCEEDED', 'n-1 not calculated'


def n1_wanted(assessments):
    """Whether a contingency analysis is asked for: n-1, (n-1)' or both."""
    return bool({N1_REFERENCE, N1_PRIME} & set(assessments or ()))


def n1_prime_alone(assessments):
    """(n-1)' without n-1."""
    assessments = set(assessments or ())
    return N1_PRIME in assessments and N1_REFERENCE not in assessments


# The time base is the active ComStatsim: every run covers its complete period
# with its own time step. Outage Assessment shortens no window, adds no time step and
# never changes the time step (there is no time optimisation).
# A case may give a planned outage dates of its own; they are written to a copy of the IntPlannedout, never to the
# original.
VARIABLES = {
    'line': ('c:loading', 'm:loading'),
    'transformer': ('c:loading', 'm:loading'),
    'voltage': ('m:u', 'm:u1'),
}
CLASS_CATEGORIES = {
    'ElmLne': ('line',),
    'ElmTr2': ('transformer',),
    'ElmTr3': ('transformer',),
    'ElmTerm': ('voltage',),
}
# Memory a run may use, as a share of the physical memory free when it is checked: before any calculation from the
# equipment in the network scope, and again before each result object is read.
MEMORY_SHARE = 0.8
# Measured memory per assessed element besides its values (8 bytes per time step): REF (item, statistics, keys)
# and every compared case (its statistics and the comparison record with episodes).
RESULT_SERIES_BYTES = 2048
CASE_SERIES_BYTES = 4096
# Memory per n-1 value (study time x contingency x element, each side): 214 MB for 1.38 million pairs of values, reading and
# comparing together (28 December 2026).
N1_CELL_BYTES = 80
PUBLICATION_LOG_INTERVAL_SECONDS = 5.0
SNAPSHOT_PREFIX = 'OA_'

# Report tables and texts are published complete; every value is needed for the assessment. Only the log
# shortens: a diagnostic block, and a value in an object description.
MAX_DIAGNOSTIC_LENGTH = 4000
LOG_VALUE_LENGTH = 80
ABSOLUTE_TIME_THRESHOLD_HOURS = 87600.0

# PowerFactory's flag of a QDS time step whose load flow did not converge (not 0); recorded with every QDS result.
NONCONVERGED_VARIABLE = 'b:noconv'
# The flag of one contingency in a sub-result of the contingency analysis; 0 means converged.
N1_NONCONVERGED_VARIABLE = 'b:inoconv'

CLASSIFICATION_VERSION = '1.1'

# ComStatsim stepUnit: 0 seconds, 1 minutes, 2 hours, 3 days.
STEP_UNIT_SECONDS = {0: 1.0, 1: 60.0, 2: 3600.0, 3: 86400.0}

REFERENCE_ID = 'REF'

CATEGORY_LABELS = (('line', 'Line loading', 'line', 'lines'), ('transformer', 'Transformer loading', 'transformer', 'transformers'), ('voltage', 'Voltage magnitude', 'node', 'nodes'))
REFERENCE_NAME = 'Reference'

COVERAGE_COMPLETE = 0.999

LEVEL_N0 = 'n-0'

TOTAL_STEPS = 4
# Only planned outages are read. IntOutage is PowerFactory's obsolete outage
# class, which also holds demand transfers (load moved between loads); those
# switch no equipment out of service and are no outage case.
OUTAGE_CLASSES = ("IntPlannedout",)
# PowerFactory describes this ComStatsim option as "Planned Outages". Setting
# it is how planned outages are applied; IntPlannedout exposes no Apply method.
PLANNED_OUTAGE_OPTION = "iopt_maint"
OUTAGE_CONSIDERED = "CONSIDERED"
ASSESSMENT_OK = "NO LIMIT EXCEEDED"
ASSESSMENT_PREEXISTING = "NO ADDITIONAL VIOLATION"
ASSESSMENT_LOADING = "OVERLOAD"
ASSESSMENT_VOLTAGE = "VOLTAGE BAND"
ASSESSMENT_BOTH = "OVERLOAD + VOLTAGE BAND"
ASSESSMENT_SKIPPED = "NOT SIMULATED"
ASSESSMENT_NO_DATA = "NO RESULT DATA IN WINDOW"
ASSESSMENT_NOT_EVALUATED = "NOT EVALUATED"
ASSESSMENT_DEENERGIZED = "DE-ENERGISED NODES"
# Only lines or transformers lose their connection, no assessed node its voltage.
ASSESSMENT_CUT_OFF = "DE-ENERGISED"
ASSESSMENT_INCOMPLETE = "INCOMPLETE COVERAGE"
# Appended to a verdict without findings when the screening left contingencies out: they are not proven within limits.
VERDICT_IN_SELECTED = " IN SELECTED"
ASSESSMENT_CAUSED = (ASSESSMENT_LOADING, ASSESSMENT_VOLTAGE, ASSESSMENT_BOTH)
ASSESSMENT_ATTENTION = (ASSESSMENT_PREEXISTING, ASSESSMENT_DEENERGIZED, ASSESSMENT_CUT_OFF, ASSESSMENT_INCOMPLETE,
                        ASSESSMENT_NOT_EVALUATED, ASSESSMENT_NO_DATA, ASSESSMENT_OK + VERDICT_IN_SELECTED,
                        ASSESSMENT_PREEXISTING + VERDICT_IN_SELECTED)
PLAN_READY = "READY"
PLAN_NOT_EVALUATED = "NOT EVALUATED"
LOADING_CATEGORIES = ("line", "transformer")
OUTAGE_SKIPPED = "SKIPPED"
OUTAGE_START_ATTRIBUTES = (
    "starttime", "tStart", "t_start", "date_start", "time_start")
OUTAGE_END_ATTRIBUTES = (
    "endtime", "tEnd", "t_end", "date_end", "time_end")
# PowerFactory labels IntPlannedout.components "Components"; it holds the
# equipment the outage switches. The remaining names are legacy fallbacks.
OUTAGE_EQUIPMENT_ATTRIBUTES = (
    "components", "p_target", "pTarget", "pObject", "p_object", "obj_id",
    "pDevice", "cpObject", "pElm", "p_target1", "p_target2")
# ComStatsim carries the simulated period as epoch seconds.
QDS_PERIOD_ATTRIBUTES = (("startTime", "endTime"), ("starttime", "endtime"))
# The kind of time period (calcPeriod). 0 runs stepNumber steps from the day in `date` (YYYYMMDD); startTime and
# endTime then keep the values of an earlier user-defined period (seen in PowerFactory). 4 runs from startTime to
# endTime, as for ComSimoutage. Other kinds are not verified: the period is then unknown and the planned outages
# are judged against the result time axis.
QDS_PERIOD_FROM_DATE, QDS_PERIOD_USER_DEFINED = 0, 4
REFERENCE_CASE_ID = "REF"
OUTAGE_CASE_PREFIX = "OUT"
QDS_CORE_SETTINGS = (
    ("Time period", "calcPeriod"),
    ("Step size", "stepSize"),
    ("Step unit", "stepUnit"),
)
QDS_OPTION_ATTRIBUTES = (
    "iopt_asht", "iopt_at", "iopt_circ", "iopt_cont", "iopt_ctrl",
    "iopt_event", "iopt_fast", "iopt_lim", "iopt_lod", "iopt_method",
    "iopt_net", "iopt_plim", "iopt_pq", "iopt_prot", "iopt_show",
    "iopt_stamode", "iopt_tem", "iopt_time",
)

# Planned outages that carry the own dates of a case. They stay in the project next to the original, one per case
# and outage, always 'Ignored' outside the calculation; the discovery of planned outages leaves them out.
OWN_DATES_PREFIX = SNAPSHOT_PREFIX + 'OWN_'

DEFINED_CONTINGENCIES = ('one contingency per line, branch, transformer, reactor, compensation, FACTS element, '
                         'generator and load')

RESULTS_CALCULATE = 'Calculate now'
