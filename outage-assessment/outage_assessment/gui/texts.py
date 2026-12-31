"""Help texts, column descriptions and guide of the case manager."""

from __future__ import annotations

from ..config import (
    CLASSIFICATION_VERSION, MAX_CASES, N1_METHOD_E, N1_METHOD_FULL, N1_METHOD_P, N1_METHOD_SERIES)
from ..settings import CATEGORY_CALCULATION, CONTINGENCY_SETTINGS_NOTE, SETTINGS_BY_KEY
from ..runtime.logger import LOG_LEVELS, LOG_LEVEL_HELP, LOG_LEVEL_LABELS

# The first column of the outage list is a check box: ticked = in the selected case.
MARK_IN_CASE, MARK_FIXED, MARK_FREE = '\u2611 in case', 'fixed', '\u2610'
RULE_LABELS = (('not_overlap', 'must not overlap'), ('order', 'second only after the first'), ('together', 'only together'))
OUTAGE_FILTERS = ('All', 'In this case', 'Fixed in every case')
OUTAGE_FILTER_HELP = ('Every planned outage of the PowerFactory project.', 'Only the outages of the selected case.',
                      'Only the outages that are active in the reference and in every case.')
CASE_BUTTONS = ('New case', 'Copy')
# (name, explanation, key in HELP_TEXTS) of the assessments to tick.
ASSESSMENT_CHOICES = (
    ("n-0/(n-0)'", 'Quasi-dynamic simulation of the reference and of every case', 'n0'),
    ('n-1', 'Contingencies without the planned outages of the case', 'n1'),
    ("(n-1)'", 'Contingencies with the planned outages of the case', 'n1_prime'))

ADVANCED_INTRO = ('Rarely needed. Changed values are marked and listed under "Check and start". Settings are saved in the '
                  'case configuration file of this project, not inside the PowerFactory project.')
CONTINGENCIES_NOT_READ = 'not read'
N1_NOTE = ("Calculated with a contingency analysis (ComSimoutage) Outage Assessment defines and keeps: one contingency "
           "per branch element, generator and load of the n-1/(n-1)' grids. Its time sweep covers the outage windows of each case: at the QDS "
           "steps with n-0/(n-0)', every 'Time step without n-0/(n-0)'' of step 2 without n-0/(n-0)' (no quasi-dynamic simulation). Results "
           "appear in the log and in the contingency and quality sections of the reports. A contingency that does not "
           "converge is calculated once more with the standard method and its own start values. With DC time series nothing "
           "is calculated with it: it only says which contingencies are estimated.")
# Case-manager help texts describing each control's effect on the calculation.
HELP_TEXTS = {
    'description': "Click to write or change the description of the case: Enter or a click elsewhere "
                   "applies, Escape restores it.",
    'enabled': "Run flag: include this case in the calculation\n"
               "Ticked: the case is calculated and reported, in its own QDS run with the result object "
               "OA_<date-time>_<study>_<case>. A case with exactly the same outages and windows as another is calculated "
               "once and reported as REUSED.\n"
               "Unticked: status 'excluded'. The case stays in the configuration but is neither calculated nor "
               "reported. Other cases stay unchanged.",
    'case_limit': "At most {} planning cases. Each case is one more QDS run over the complete period.".format(MAX_CASES),
    'New case': "Creates the next case (C1, C2, ...) with the name 'Case n'. Double-click it to rename it. Key: Ctrl+N.",
    'Copy': "New independent case with the same planned outages and own dates. Changes affect only the copy.",
    'Rename': "Changes only the name; the generated case ID stays. Same as a double-click on the case. Key: F2.",
    'more': "Rename, delete, or one case per planned outage.",
    'Delete': "Removes only the selected case after confirmation. Other cases and the planned outages in PowerFactory "
              "stay unchanged. Key: Delete in the case list.",
    'One case per planned outage': "Replaces all cases by one case per planned outage in the simulated period (Outage Assessment 7 "
                      "behaviour), up to the case limit. Ignored and fixed outages get none. Asks "
                      "before replacing.",
    'add': "Assigns all selected planned outages to the selected case at once. Same as Enter.\n"
           "Select several by dragging with the mouse, or with Ctrl-click and Shift-click. The box in the first column "
           "ticks one outage; the box of a selected row ticks all selected ones.\n"
           "An outage already in the case or fixed is refused with the reason.",
    'fix': "A fixed outage is active in the reference (Rfix) and in every case, within its own time window. Use it for "
           "outages that are already certain. Not possible while the outage is assigned to a case, so it never acts "
           "twice. When all selected outages are fixed, the button releases them; without any the reference is R0.",
    'details': "What PowerFactory holds for the planned outage: object, equipment, window, priority, status and "
               "the cases that use it. Own dates per case are entered there. Same as a double-click on the row.",
    'remove': "Ends only the assignment to this case; the planned outage in PowerFactory stays unchanged. "
              "Same as the Delete key.",
    'timeline': "Planning check only, no load flow and no dates: which outages of this case are active at the same "
                "time and in which order. Blue: case outage, "
                "grey: fixed background outage, shaded: several outages at the same time (normal, no problem), light band: a "
                "long empty period drawn short, violet: a network variation that takes effect in the period.",
    'network_states': "When the planned topology changes, from outage windows and expansion stages, for all outages or "
                      "for the selected case. Equal states share a letter and a colour. Switching by characteristics, "
                      "scripts or events is not included.",
    'variations': "Which active network variations count as a change of the topology. For an unticked one the tool does not "
                  "go to its study time to read the network and its LODF again, and shows no state of its own for it. "
                  "PowerFactory switches its active variations itself and keeps doing so in every calculation: nothing "
                  "is activated or deactivated. A folder ticks or unticks everything in it.\n"
                  "On the right: when each variation is in force. The bar starts at its first expansion stage, every line "
                  "in it is a stage; yellow: planned outages.",
    'variation_window': "The same variations in a window of their own: more room, a time axis that can be scaled and moved, higher "
                        "rows, and the names of the expansion stages. Ticks count here and there.",
    'variation_scale': "Time axis: Ctrl and mouse wheel over it scales it around the mouse, dragging moves it, a double-click shows "
                       "all of it again. The stages carry their names where there is room.",
    'count_contingencies': "Reads every calculated element from PowerFactory now. This can take long in a large model, so the "
                           "window opens without it. The run counts them in any case.",
    'variation_period': "The time axis covers the planned outages of the project. A variation that takes effect later shows "
                        "its date, one that took effect before has a bar over the whole width.",
    'variation_all': "The time axis covers the planned outages and every dated expansion stage.",
    'output': "The result tables are always published for the PowerFactory report. The PDF is created in PowerFactory as "
              "a separate step.",
    'study_name': "The name of this study, saved with the cases. With the date and time of the run it names the HTML report and "
                  "the kept result objects: OA_<date-time>_<study>_<case>. PowerFactory keeps at most 40 characters of a "
                  "name, so a long study name is shortened there; the description of the object has it in full.\n"
                  "Empty: the HTML report is named after the project.",
    'dashboard': "After the calculation every n-0/(n-0)' and n-1/(n-1)' result is stored in the database of the Grid Analysis "
                 "dashboard on this computer, with the active power, reactive power and current of every branch, load and "
                 "generator, which are then recorded too.\n"
                 "The reports do not depend on it: an export that fails is a warning in the log.",
    'dashboard_database': "The database file the results go into. Browse to an existing one, and this run is added as a new "
                          "study; or enter a new name, and the file is created. Nothing in an existing database is replaced.\n"
                          "Empty: the database the dashboard is set up with. Use a folder of this computer, not a network drive.",
    'dashboard_folder': "Where the Grid Analysis dashboard is installed on this computer. Empty: the folder shown here, beside "
                        "the folder of Outage Assessment.",
    'html_folder': "Leave blank to save the HTML report in the default folder shown here. The folder is named after the "
                   "study or project. If the chosen folder is unavailable, the report uses the default and logs a warning.",
    'html_report': "One HTML file for the browser: overview, distributions, courses over time, violations, n-1 results, every "
                   "table with search and filter. It needs no internet and can be passed on.\n"
                   "A separate Python process writes it after the run. In PowerFactory it uses the Outage Assessment "
                   "environment prepared by the start script.",
    'rule_kind': "must not overlap: a case with both outages is refused if their windows overlap.\n"
                 "second only after the first: the second may only start after the first has ended.\n"
                 "only together: a case with one of them must contain the other, at the same time.\n"
                 "Rules apply to every case; a case that breaks one is not calculated and is reported.",
    'n0': "n-0/(n-0)' - quasi-dynamic simulation\nn-0 is the reference without planned outages, (n-0)' the grid of "
          "a planning case with its planned outages; both without an unplanned failure. Calculated with the "
          "quasi-dynamic simulation (ComStatsim). Untick it for an n-1/(n-1)' analysis only: then no QDS runs, the n-1/(n-1)' "
          "time sweep samples the outage windows with the time step chosen for it in step 2.",
    'n1': "n-1 - reference contingency analysis\nAssesses the security of the base network without planned outages. "
          "Every defined unplanned single contingency is assessed at the chosen points in time.\n" + N1_NOTE,
    'n1_prime': "(n-1)' - contingency analysis with planned-outage scenarios\nAssesses a planned-outage scenario with "
                "the planned outages valid at each point in time and one additional unplanned contingency. The results "
                "are compared with n-1. Without n-1 ticked nothing is compared: violations are shown as EXCEEDED and "
                "not split into new and pre-existing.\n" + N1_NOTE,
    'planned_outages': "Planned outages from the PowerFactory Outage Management library. Their validity in time and "
                       "their switching effect are taken into account in the assigned scenarios.",
    'qds': "The time step is taken from PowerFactory. With a QDS time step of two hours, n-1 and (n-1)' are assessed "
           "at the same points in time. The simulated period is set from the first to the last planned outage of the "
           "calculated cases for the run and put back afterwards; the time step is not changed.",
    'log': "How much the output window shows during the run; saved with the cases of this project. Errors always "
           "show; warnings are listed once at the end, from Detailed on also where they happen.\n" + "\n".join('{}: {}.'.format(LOG_LEVEL_LABELS[level], LOG_LEVEL_HELP[level])
                                                for level in LOG_LEVELS),
    'results': "Calculate now: every case is calculated into a new kept result object OA_<date-time>_<study>_<case>, then "
               "evaluated.\nRe-evaluate a kept run: nothing is calculated and PowerFactory is not changed; the result "
               "objects of that run are read again and assessed with the current settings (limits, tolerances, grids). "
               "A case whose outages or windows changed since that run is reported as NOT EVALUATED.",
    'status_line': "Click to open \"Check and start\": what will be calculated and every problem or warning.",
    'preview': "Switches between the short summary and the complete plan: which cases are calculated, with which reference, settings and "
               "planned outages. It never calculates anything.",
    'save': "Writes the configuration file of this project (cases, fixed outages, rules and settings, with revision, "
            "user and time). The project is not touched. Key: Ctrl+S.",
    'load': "Reads the saved configuration file again; unsaved changes in the window are replaced. Key: Ctrl+O.",
    'start': "Checks the configuration and the settings, closes the window and runs the selected PowerFactory "
             "calculations: the reference and one QDS run per case. The results stay in PowerFactory as result objects "
             "and are published to the Outage Assessment report tables; the PDF report is created in PowerFactory as a separate "
             "step. Key: Ctrl+Enter.",
    'cancel': "Closes the window: nothing is calculated, saved or changed in the project. Key: Escape.",
}
# Hover texts of the settings; a read-only setting adds why it is read only.
SETTING_HELP = {
    'line_warning': "From this loading Outage Assessment marks a line as conspicuous (pie chart class, appendix). The warning "
                    "threshold does not change the physical capability of the equipment.",
    'transformer_warning': "From this loading Outage Assessment marks a transformer as conspicuous (pie chart class, appendix). "
                           "The warning threshold does not change the physical capability of the equipment.",
    'line_limit': "Maximum n-0/(n-0)' loading of lines: limit without an unplanned failure. The default comes "
                  "from the existing Outage Assessment configuration (100 %). Loading above it is a violation; exactly on it is none.",
    'transformer_limit': "Maximum n-0/(n-0)' loading of transformers: limit without an unplanned failure. The "
                         "default comes from the existing Outage Assessment configuration (100 %).",
    'n1_limit_mode': "Maximum n-1/(n-1)' loading: limit for assessing equipment after an additional unplanned outage. n-1/(n-1)' and "
                     "(n-1)' must use a comparable limit definition. 'use PowerFactory limits' keeps the equipment "
                     "ratings modelled in PowerFactory; a global assessment limit only changes the assessment, never a "
                     "rating, a model parameter or the load flow.",
    'n1_limit_global': "Assessment limit for n-1 and (n-1)' when 'global assessment limit' is chosen. It is an "
                       "assessment limit only: ratings and thermal data in PowerFactory stay unchanged.",
    'assess_voltage': "Off: only the loading of lines and transformers is assessed. No node is checked against the "
                      "voltage band and de-energised nodes are not reported; the report says 'not assessed'. No node "
                      "voltage is recorded or read (the AC load flow itself always solves it). To assess voltages later, "
                      "calculate the case again; 'Re-evaluate' has none.",
    'voltage_min_pu': "Lower permitted voltage in p.u. of the nominal voltage, the same for every voltage level. "
                      "Voltages below it are assessed as a limit violation. Outage Assessment proposal, to be confirmed.",
    'voltage_max_pu': "Upper permitted voltage in p.u. of the nominal voltage, the same for every voltage level. "
                      "Voltages above it are assessed as a limit violation. Outage Assessment proposal, to be confirmed.",
    'voltage_warning_margin': "A node whose voltage lies this close to a limit of the band, or closer, is marked in the reserves "
                              "as a warning. It is no violation and changes no status.",
    'energized_min_pu': "Below this voltage a node counts as de-energised at that time step: it is no measured value "
                        "and the node is reported as DE-ENERGISED, not as a voltage violation.",
    'n1_only_critical': "Off (default): n-1 is calculated for every contingency at every study time. On: (n-1)' is "
                        "calculated first, and n-1 only where (n-1)' has a value beyond its limit, does not converge or "
                        "has no result. NEW, WORSENED, PRE_EXISTING and IMPROVED are the same as with everything "
                        "calculated; OK, RESOLVED and the figures of n-1 on its own cover only what was calculated. It "
                        "saves time only when few contingencies are critical.",
    'n1_parallel_sweep': "Off (default). On: 'Parallel Computation of Time Sweep' of the contingency analysis is "
                         "switched on for every n-1/(n-1)' run and put back. Starting the processes costs several "
                         "seconds in every run: on the IEEE39 test grid (46 contingencies) a week took about three "
                         "times as long with it. It can pay off on large grids (not measured); many short runs "
                         "(Flow estimate, n-1 only where critical) lose the most.",
    'run_reference': "On: Outage Assessment calculates the reference REF (R0 or Rfix) and compares every case with it. Off: "
                     "no reference; violations cannot be split into new and pre-existing.",
    'qds_step_hours': "Time step of the run in whole hours, for example 1 or 4; 0 keeps the step set in ComStatsim. A "
                "smaller step resolves short outages better and lengthens the run in proportion. Outage Assessment "
                "writes it to ComStatsim for the run and restores it afterwards. With n-0/(n-0)' not ticked, the time step of the "
                "contingency analysis applies instead.",
    'n1_step_hours': "Only for a run without n-0/(n-0)' (n-1 only, no quasi-dynamic simulation): the n-1/(n-1)' time sweep "
               "samples the windows of the planned outages of the calculated cases every this many hours, from "
               "local midnight of the first window on. With n-0/(n-0)' the n-1/(n-1)' study times are the QDS steps inside the "
               "windows and this setting is not used.",
    'post_fault_voltage': "Post-fault voltage limits per post-fault time phase. PowerFactory's post-fault phases are "
                          "not verified yet, so no separate limit can be set.",
    'loading_change_tolerance': "n-0/(n-0)' QDS: a loading change smaller than this (in %-points) counts as unchanged when a "
                                "case is compared with the reference at the same time step.",
    'voltage_change_tolerance': "n-0/(n-0)' QDS: a voltage change smaller than this (in p.u.) counts as unchanged when a case "
                                "is compared with the reference at the same time step.",
    'limit_tolerance': "n-1 / (n-1)' classification: a value counts as a violation only when it lies more than this "
                       "beyond the limit. 0 keeps the rule 'exactly on the limit is no violation'.",
    'numeric_tolerance': "Numerical comparison tolerance for rounding noise of the results; far below any meaningful "
                         "difference. It is added to every other tolerance of the classification.",
    'worsened_tolerance': "Classification tolerance: from which numerical increase an existing limit violation counts "
                          "as WORSENED instead of PRE_EXISTING.",
    'improved_tolerance': "Classification tolerance: from which numerical decrease an existing limit violation counts "
                          "as IMPROVED instead of PRE_EXISTING.",
    'margin_warning_loading': "Marks an OK result with MARGIN_REDUCED when its loading reaches at least this value and "
                              "its reserve to the limit shrank by more than the WORSENED tolerance.",
    'contingency_set': "Defines which additional unplanned equipment outages are analysed in PowerFactory.",
    'contingency_categories': "Equipment categories for which PowerFactory creates contingencies.",
    'monitored_scope': "Equipment and network areas whose results the contingency analysis monitors.",
    'calculation_method': "AC or DC load flow of the contingency analysis. Outage Assessment prefers an AC load flow for the "
                          "final security assessment.",
    'islanding': "Takes into account whether an additional outage splits the network into electrically separate parts.",
    'unsupplied_load': "Takes into account supply interruptions, i.e. the load that can no longer be supplied after a "
                       "fault, as far as PowerFactory can determine it.",
    'load_shedding': "How load shedding after a contingency is treated.",
    'post_fault_phases': "The post-fault time phases defined in PowerFactory.",
    'remedial_actions': "The remedial actions defined in PowerFactory. They can change the calculated result.",
    'limits': "Defines from when Outage Assessment assesses a calculated state as critical. Changing assessment limits does not "
              "change the physical network model.",
    'classification': "Compares n-1 and (n-1)' at the same point in time, for the same contingency and the same "
                      "monitored equipment. Rules version " + CLASSIFICATION_VERSION + ".",
    'calculation_parameters': "Category B: these parameters can change what PowerFactory calculates. " + CONTINGENCY_SETTINGS_NOTE,
    'restore_defaults': "Puts every setting of all steps back to the default of Outage Assessment, including the grid filters.",
    'monitoring_grids': "Report filter. Only lines, transformers and terminals in the selected grids are assessed: "
                        "their QDS results and the monitored elements of n-1 and (n-1)'. Every other element is "
                        "left out of the report. No grid selected: every grid. It never changes the calculation "
                        "(PowerFactory calculates the whole network) and applies in full when a kept run is "
                        "re-evaluated.",
    'contingency_grids': "n-1/(n-1)' filter for the calculation. Outage Assessment defines one contingency for every line, "
                         "branch, transformer, reactor, compensation, FACTS element, generator and load in the selected grids; a "
                         "contingency analysis already in the study case is not used. 'Every grid' defines one for "
                         "every such element of the whole model, independent of the report filter. In a re-evaluation it leaves "
                         "contingencies out of the evaluation; it cannot add ones that were not calculated.",
    'contingency_preview': "How many contingencies Outage Assessment defines for the n-1/(n-1)' grids: one per line, branch, "
                           "transformer, reactor, compensation, FACTS element, generator and load. Read only; nothing is created here.",
    'grid_buttons': "Selects every grid, or clears the selection so that every grid is assessed. Takes effect at once.",
    'source': "You changed this setting; its default is shown under \"Check and start\".",
}


def setting_help(key):
    """The hover text of one setting, with the reason when it is read only."""
    setting = SETTINGS_BY_KEY[key]
    family = key
    for prefix in ('limit_tolerance', 'worsened_tolerance', 'improved_tolerance'):
        if key.startswith(prefix):
            family = prefix
    text = SETTING_HELP.get(family, setting['label'])
    details = ['Applies to: {}.'.format(setting['applies'])]
    if setting['note'] and setting['note'] not in text:
        details.append(setting['note'])
    if setting['category'] == CATEGORY_CALCULATION:
        details.insert(0, 'Category B (calculation parameter).')
    return text + '\n' + ' '.join(details)


COLUMN_HELP = {
    'case_name': "Double-click a case (or press F2) to rename it in place: Enter or a click elsewhere applies, "
                 "Escape cancels. The generated case ID stays.",
    'case_status': "ready: will be calculated.\n"
                   "not calculated: reported as NOT EVALUATED, e.g. no planned outage assigned, "
                   "an outage missing in the project, a broken outage rule, or outside the "
                   "simulated period. The reason is under \"Check and start\".\n"
                   "excluded: the Run flag is unticked.",
    'case_count': "Number of planned outages assigned to this case.",
    'mark': "Check box: tick to add the planned outage to the selected case, untick to remove it (also Space).\n"
            "\u2611 in case: part of the selected case.\n\u2610: free.\nfixed: fixed background outage of every case, "
            "cannot be ticked.",
    'dates': "Window of the planned outage in PowerFactory. * marks own dates of the selected case.",
    'outage_status': "in simulated period: the QDS period of the run follows the outages of the cases.\n"
                     "Ignored in PowerFactory: set to Ignored there; Outage Assessment applies it only for a case that "
                     "contains it.",
    'prio': "Priority of the planned outage in PowerFactory.",
}

# The n-1 methods as the window draws them: the reference and two planning cases side by side, per topology the steps of
# the method. A step is (picture, title, detail line); pictures: 'matrix', 'bars', 'taken', 'some', 'all', 'ask'.
# FLOW_KINDS: fill, border, text.
FLOW_KINDS = {'data': ('#EEF3F7', '#9FB4C4', '#1B2F44'), 'matrix': ('#FFF3E0', '#C47D20', '#1B2F44'),
              'screen': ('#D6EDF7', '#7FBCD8', '#1B2F44'), 'ac': ('#1D4F7A', '#1D4F7A', '#FFFFFF'),
              'taken': ('#FFFBEB', '#D97706', '#1B2F44')}
FLOW_LEGEND = (('data', 'Data'), ('matrix', 'Sensitivities'), ('screen', 'Pre-selection (cheap)'),
               ('taken', 'Study time taken'), ('ac', 'AC load flow (expensive)'))
# (title, line under it, its topologies as (name, colour, study times of 24 it holds at),
#  its planned outages as (name, study times of 24))
FLOW_COLUMNS = (
    ('Reference \u00b7 n-1', 'no planned outage', (('Topology 1', '#2563EB', tuple(range(1, 25))),), ()),
    ('Planning case 1 \u00b7 (n-1)\'', 'outage A all day, outage B h 10 to 17',
     (('Topology 1: A', '#0D9488', tuple(range(1, 10)) + tuple(range(18, 25))),
      ('Topology 2: A + B', '#9333EA', tuple(range(10, 18)))),
     (('A', tuple(range(1, 25))), ('B', tuple(range(10, 18))))),
    ('Planning case 2 \u00b7 (n-1)\'', 'outage C all day, outage D h 13 to 20',
     (('Topology 1: C', '#BE185D', tuple(range(1, 13)) + tuple(range(21, 25))),
      ('Topology 2: C + D', '#7C2D12', tuple(range(13, 21)))),
     (('C', tuple(range(1, 25))), ('D', tuple(range(13, 21))))),
)
# (key, title, steps per topology, the AC load flow of a column (None: there is none), paragraphs)
N1_METHODS = (
    (N1_METHOD_FULL, 'Full AC',
     (('all', 'Study times \u00d7 contingencies', 'no pre-selection: all of them go to AC'),),
     'every contingency at every study time',
     ('Every contingency that applies is calculated in AC at every study time, on the reference and on the case.',
      'Loadings, voltages and durations are known for every study time. The longest run time.')),
    (N1_METHOD_P, 'DC screening (PowerFactory)',
     (('some', 'DC load flow of every contingency, every study time', 'calculated by PowerFactory'),
      ('ask', 'Near a limit?', 'loading \u2265 limit, or \u2265 80 % and changed by 5')),
     'what was selected, on both sides',
     ("PowerFactory's own screening: it screens and calculates the critical outages in one run, at every study time. "
      "What only n-1 or only (n-1)' picked is calculated on the other side too.",
      'If the DC base case already exceeds the limit, the absolute limit is raised above it; the log says so.',
      'Voltages are not screened. An outage that would not converge in AC but looks harmless in DC is not seen.',
      'Not measured in PowerFactory yet in this form.')),
    (N1_METHOD_SERIES, 'DC time series (estimate only)',
     (('matrix', 'LODF matrix of this topology', 'from a DC model of lines and transformers'),
      ('bars', 'Estimate: every study time, every contingency', 'P after = P_k + LODF \u00d7 P_j')),
     None,
     ('No contingency is calculated in AC: the estimate is the result. Per line and transformer the highest value, when '
      'and after which outage it was, and at how many study times it was beyond its limit.',
      "(n-1)' is compared with n-1 only where both have the same study time, outage and element. The results are named "
      'estimated (DC), are in the log and the HTML report and enter no AC finding; the PowerFactory report says that '
      'n-1 was only estimated.',
      'Generators, loads, three-winding transformers and outages that split the network are not evaluated. The estimate '
      'contains no voltages, no reactive redistribution and no controller reactions.',
      'Not measured in PowerFactory yet.')),
    (N1_METHOD_E, "Flow estimate (own n-0/(n-0)' simulation)",
     (('matrix', 'LODF matrix of this topology', 'from a DC model of lines and transformers'),
      ('bars', 'Estimate: every study time, every contingency', 'P after = P_k + LODF \u00d7 P_j'),
      ('taken', 'Study time with the highest estimate', 'relative to the limit')),
     'every contingency at the study times taken',
     ('Per topology one study time is taken: the one the estimate ranks worst. The study times taken for the reference '
      'and for the case are calculated in AC on both sides with every contingency.',
      'Generators, loads, three-winding transformers and outages that split the network have no estimate: they do not '
      'decide which study time is taken. A contingency that does not converge is calculated at the next-worst study '
      'time, at most three.',
      'DC model: B = A\u1d40 \u00b7 diag(1/x) \u00b7 A, PTDF = diag(1/x) \u00b7 A \u00b7 B\u207b\u00b9 \u00b7 A\u1d40, '
      "LODF_k,j = PTDF_k,j / (1 \u2212 PTDF_j,j). Loading = 100 % \u00b7 \u221a(P\u00b2 + Q_k\u00b2) / S_max,k, "
      "corrected with the n-0/(n-0)' loading. x: series reactance per unit from the type, A: incidence matrix, "
      'S_max: rated apparent power.',
      'The estimate contains no voltages, no reactive redistribution and no controller reactions. The other study times '
      'have no n-1 result: nothing is known about their violations, voltages or durations.',
      'Not measured in PowerFactory yet.')),
)
N1_METHODS_NOTE = ('The method is chosen in step 2, Calculation: DC screening (default), Flow estimate, DC time series or '
                   'Full AC. Every planning case is calculated on its own; the reference is calculated for each case at the '
                   'study times of that case. The study times of the picture are an example. If a pre-selection fails, Full '
                   'AC is calculated; a DC time series that fails is reported as not evaluated. A contingency that does not '
                   'converge in AC is calculated once more with other start values; if it still does not, it is reported as '
                   'not evaluated.')


# The guided tour of the case manager: (highlighted part or None, page, title, text). The parts are the names of
# CaseManagerDialog.guide_parts, the pages the steps from 0; 4 is "Advanced".
GUIDE_STEPS = (
    (None, 0, 'Welcome to Outage Assessment',
     'This tool answers one question: what happens to the grid while the planned outages are in effect?\n\n'
     'The four steps on the left lead there: build cases, choose the calculation, check limits and report, start. You can '
     'open any step at any time. PowerFactory does the load flows; the results appear in the log and the reports.\n\n'
     'Nothing is calculated or changed until you press "Start calculation".'),
    ('study', 0, 'Study name',
     'Give the study a name. It names the HTML report and, with the date, the results that stay in PowerFactory, so you find '
     'them again.'),
    ('cases', 0, 'Step 1: planning cases',
     'Each case is one variant to compare against the reference, at most five. "New case" creates one, "Copy" starts from '
     'the selected one, a double-click renames it. "More" can also create one case per planned outage.\n\n'
     'Only ticked cases are calculated.'),
    ('outages', 0, 'Planned outages of the case',
     'All planned outages of the PowerFactory project. Tick those that belong to the selected case, or select several and '
     'press Enter. The buttons above the list show only the outages of this case, or only the fixed ones.\n\n'
     '"Fix in every case" makes an outage active in the reference and in every case.\n\n'
     'Double-click an outage for its details. There you can give it its own start and end for this case; the outage in '
     'PowerFactory is not changed.\n\nNo outage here? Create it in PowerFactory first.'),
    ('timeline', 0, 'Timeline',
     '"This case" shows when the outages of the case are active and where they overlap. "Network states" shows when the '
     'planned topology changes; click a block to see what is switched off then.'),
    ('assessments', 1, 'Step 2: what to calculate',
     "n-0/(n-0)': no unplanned failure, simulated over time (quasi-dynamic simulation). n-0 is the reference without the "
     "planned outages (one run), (n-0)' the grid with the planned outages (one run per case).\n\n"
     'n-1: on top of that, what if one more piece of equipment fails? Every single one in the chosen grids is tried, '
     'here without the planned outages.\n\n'
     "(n-1)': the same with the planned outages of the case. Comparing the two shows what the outages add; "
     'ticked without n-1 it is calculated alone and nothing is compared.'),
    ('contingency', 1, 'The contingency analysis',
     'It means very many load flows: every failure at every time step. "AC" is the exact load flow.\n\n'
     'DC screening (preselected): PowerFactory first checks every failure with a quick, simplified load flow (DC). Only those '
     'that load an element over its limit, or highly and noticeably more than without the failure, are then calculated '
     'exactly.\n\n'
     "Flow estimate: the tool estimates from its own n-0/(n-0)' simulation where the power goes when an element fails, and "
     'looks for the worst time step of every grid state (topology). Only that time step is calculated exactly, with every '
     'failure.\n\n'
     'DC time series: nothing is calculated exactly. Every failure at every time step is estimated the same way as in '
     'the flow estimate. That answers for the whole period, but only approximately: no voltages, and no estimate for '
     'generators, loads or failures that split the grid.\n\n'
     'Full AC: every failure exactly. Nothing is left out, but it takes by far the longest.\n\n'
     'With DC screening a failure that was not picked has no result, with the flow estimate a time step that was not '
     'picked: also no voltages there. "How the methods work" shows the details.'),
    ('results', 1, 'Time and results',
     'The simulated period follows the planned outages; you do not have to set it in PowerFactory.\n\n'
     'The results of a run are kept in the study case. Next time you can choose "Re-evaluate the kept run" here to assess '
     'them again with other limits, without calculating.'),
    ('limits', 2, 'Step 3: evaluation and report',
     'From when a loading or a voltage counts as a violation, and which grids the report covers. An entry takes effect when '
     'you leave the field; an invalid one turns red.\n\n'
     'Under "Output" you can also have an interactive HTML report written and choose its folder.'),
    ('summary', 3, 'Step 4: check',
     'What will be calculated, in short. "Change" leads to the step a line comes from, "Show details" lists the plan of '
     'every case.'),
    ('problems', 3, 'Problems and warnings',
     'Check this list before you start. An error stops a case from being calculated; a warning tells you what to keep in '
     'mind. A double-click shows the whole text.'),
    ('advanced', 4, 'Advanced',
     'Rarely needed: tolerances of the comparison, rules between planned outages and how much the log shows.'),
    ('start', 3, 'Start',
     '"Start calculation" works from every step (Ctrl+Enter). It closes this window and runs PowerFactory. Large runs take '
     'a while; the output window shows progress and warnings.\n\n'
     'Open this tour again at any time with the "?" button at the top right.'),
)
