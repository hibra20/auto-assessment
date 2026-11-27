# Outage Assessment – how every report table is calculated and built

Outage Assessment publishes **36 tables** under data contract 7.6. The report template
`MASTER_GRIDLENS` (pages in `designer-pages/MASTER_GRIDLENS/`, one `.dct` dictionary and one `.pg` file per page)
reads all 36. A run writes the rows of a table only when a printed chapter reads it (section 4); every other table
is created without rows, so the template always finds it. This document describes, table by table, where each row
comes from, how every field is calculated and which chapter shows it. German
version: [de/BERICHTSTABELLEN.md](de/BERICHTSTABELLEN.md). The assessment
itself: [ARCHITECTURE.md](ARCHITECTURE.md) and
[CALCULATION_AND_EVALUATION.md](CALCULATION_AND_EVALUATION.md).

Function names in `code` refer to `outage-assessment/main.py`.

---

`TABLE_INFO` in `main.py` records the contract version, default SQL sort order and purpose of each table.
The dictionary generator `ui/build_master_gridlens.py` uses `DESIGNER_SOURCES` for additional queries against
published tables. Fields listed in `REQUIRED_FIELDS` always have values. Other fields may be `NULL`.

| Designer data source | SQL table | Query behavior |
|---|---|---|
| `ScriptedContingencyEventRegister` | `ScriptedContingencyEvents` | Sort by `case_order`, then `row_order` |
| `ScriptedThermalTotals` | `ScriptedCriterionTotals` | Select `criterion_group = 'thermal'` and sort by `case_order` |

Contract 7.5 adds `ScriptedScopeTotals`, `ScriptedFindingClasses`, `ScriptedCriterionTotals`,
`ScriptedElementRanking`, `ScriptedContingencyElements`, `ScriptedEpisodeRanking` and `ScriptedListCounts`.
The cover reads `ScriptedScopeTotals` in `row_order`. `_scope_totals` builds it from `ScriptedScope`,
which remains the detailed breakdown by case, grid, voltage level and element class. The former
`ScriptedStateComparison` is now part of `ScriptedStateMatrix`. `ScriptedCriterionTotals` carries the
intensity and margin totals previously published as `ScriptedIntensityTotals` and `ScriptedMarginTotals`.

Contract 7.6 removes the 19 tables only the retired 7.3 templates (`MASTER_OUTAGE_ASSESSMENT`, `_DETAIL`,
`_TABLES`) read: `ScriptedAppendixLine`, `ScriptedAppendixTransformer`, `ScriptedAppendixVoltage`, `ScriptedCaseComparison`, `ScriptedCaseCounts`, `ScriptedCaseMetrics`, `ScriptedCaseStatusCounts`, `ScriptedClassificationMatrix`, `ScriptedDetailLines`, `ScriptedDetailTransformers`, `ScriptedDetailVoltageHigh`, `ScriptedDetailVoltageLow`, `ScriptedEpisodes`, `ScriptedPieLines`, `ScriptedPieTransformers`, `ScriptedReferenceFindings`, `ScriptedTimeShare`, `ScriptedTopLinesByCase`, `ScriptedLineLoadingBars`.
The figures they held are in `ScriptedCaseSummary`, `ScriptedElementRanking`, `ScriptedEpisodeRanking`,
`ScriptedCriterionTotals` and `ScriptedFindingClasses`.

## 1. From the results to the report

```mermaid
flowchart LR
    A["phase 2:<br/>one result per run<br/>(REF and every case)"] --> B["build_cases_payload:<br/>36 lists of rows"]
    B --> C["validate_payload:<br/>fields, types, required values"]
    C --> D{"below an<br/>IntReport?"}
    D -- yes --> E["publish_report:<br/>Reset, CreateTable,<br/>CreateField, SetValue"]
    D -- no --> F["standalone run:<br/>tables built, not published"]
    E --> G["Stimulsoft reads Scripted…"]
```

1. **Phase 2** produces one result per run: REF and every planning case, each
   with its series (one per element and variable), their statistics and, for a
   case, the comparison with REF at the same time steps, the verdict and the
   n-1 statistics.
2. **`build_cases_payload`** turns the results and the request (cases,
   outages, settings) into 36 lists of rows.
3. **`validate_payload`** checks every row: only declared fields (`TABLES`),
   the right type (string, integer, finite number), every required field
   (`REQUIRED_FIELDS`) filled, exactly one row in `ScriptedReportMeta`. Names
   and texts are published complete, never shortened.
4. **`publish_report`** (only below an `IntReport`): `Reset()` exactly once,
   then per table `CreateTable(name)` with the name **without** the prefix
   `Scripted` (PowerFactory adds it), `CreateField` per field and `SetValue`
   per filled cell. Every row is published: no table, register or list of
   single n-1 findings is cut.

The publisher writes the fields declared in the report contract. `UNPUBLISHED_FIELDS` lists values used
internally by the script. Unused case slots of a matrix row stay empty.

---

## 2. Terms used by every table

| Term | Meaning |
|---|---|
| **REF** | the reference run: R0 (no planned outage) or Rfix (only the fixed outages) |
| **case** | a planning case; *calculated* cases are those whose QDS converged |
| **series** | one element with one variable over time: lines and transformers `c:loading`/`m:loading` in %, terminals `m:u`/`m:u1` in p.u. |
| **statistics** | per series over the **whole** period: minimum, maximum, mean and the time of minimum and maximum |
| **critical** | loading strictly above the limit (*Maximum loading for n-0*, lines and transformers separately), voltage strictly outside the band |
| **time-aligned record** | one element of a case next to the same element in REF, compared at the same time steps inside the outage windows and wherever they differ (`compare_case`); carries the step status, the coincident delta and the caused hours |
| **step status** | `NEW`, `WORSENED`, `PRE-EXISTING`, `IMPROVED`, `RESOLVED`, `EXCEEDED`, `DE-ENERGISED`, `OUT OF SERVICE`, `OK`; an element gets the most severe one |
| **verdict** | per case one of the verdicts of section 2.1, decided once per case and used by every table |
| **violation** | 1 (red): the case caused it (`OVERLOAD`, `VOLTAGE BAND`, both); 2 (yellow): attention (`NO ADDITIONAL VIOLATION`, `DE-ENERGISED NODES`, `INCOMPLETE COVERAGE`); 0: none |
| **report filter** | only elements of the selected grids become series; every table sees only them |
| **level** | `n-0` (QDS), `n-1` (contingency analysis of the reference), `(n-1)'` (contingency analysis of the case) |
| **cell** (n-1) | study time × contingency × monitored element × criterion |

### 2.1 Verdict of a case (`assess_case`), in this order

1. a caused overload (`NEW`, `WORSENED` or `EXCEEDED` of a line or transformer)
   and a caused voltage violation → `OVERLOAD + VOLTAGE BAND`;
2. only a caused overload → `OVERLOAD`; only a caused voltage violation →
   `VOLTAGE BAND`;
3. a node de-energised by the case → `DE-ENERGISED NODES`;
4. the outage time is not completely covered by result rows (< 99.9 %) →
   `INCOMPLETE COVERAGE`;
5. a violation that already exists in REF (`PRE-EXISTING`, `IMPROVED`) →
   `NO ADDITIONAL VIOLATION`;
6. otherwise → `NO LIMIT EXCEEDED`.

A case without any result row inside its windows gets `NO RESULT DATA IN
WINDOW`; a case that could not be calculated gets `NOT EVALUATED` or `NOT
SIMULATED` with the reason. Missing or incomplete results never lead to
`NO LIMIT EXCEEDED`.

### 2.2 Matrix tables

Matrix tables put REF and several cases side by side. Every row repeats the
block number (`block`: cases 1–6, 7–12, …), the number of case columns of its
block (`col_count`), the case names (`case_a_name` … `case_f_name`) and their
texts (`case_a_text` … `case_f_text`). The report has one band pair per column
count, so a block shows only its own columns. 

### 2.3 Chart table in wide format

`ScriptedTimeCriticality` draws Reference and the cases with fixed colours:
slot `ref` is Reference (grey), slots `a`–`f` the cases (`series_ref_name`,
`series_a_name` …, `value_ref`, `value_a` …). Every chart reads its own table
and is never filtered through a data relation, because the PowerFactory report
engine does not apply relations to charts.

---

## 3. The tables

### 3.1 `ScriptedReportMeta` – cover, header, statements

**Chapter:** cover, table of contents, header and footer of every page.
**Rows:** exactly one.

| Field | Calculation |
|---|---|
| `run_id` | stamp of the result objects the run keeps or re-evaluates (`OA_<stamp>_…`); in every page header |
| `study_name` | name of the active study case |
| `model_name` | name of the project |
| `model_version` | `PowerFactory 2026` |
| `simulation_start`, `simulation_end` | first and last time label of the first converged run |
| `simulation_time_step` | difference of the first two time steps, e.g. `1 h` |
| `generation_date`, `generated_by` | local time of the run, Windows user |
| `run_mode` | `REFERENCE + PLANNING CASES`, `PLANNING CASES ONLY`, `REFERENCE ONLY - NO PLANNING CASE TO CALCULATE` or `NO CALCULATION - NO PLANNING CASE TO CALCULATE` |
| `template_name`, `template_version`, `data_contract_version` | constants of the script |
| `result_name` | the kept result objects of the run |
| `assessment_scope` | number of planning cases, REF type, report filter |
| `assessment_status` | `PRE-ASSESSMENT - NOT AN OPERATIONAL RELEASE` |
| `case_source_text` | where the cases come from (case manager, saved configuration, one per outage) |
| `reference_text` | R0 or Rfix with the fixed outages |
| `qds_mode_text` | the time base: complete ComStatsim period with its time step |
| `coverage_statement` | statement A (effect of the outages) and statement B (absolute network state, only REF) |
| `contingency_text` | contingency analysis used and contingencies in scope, or why n-1 was not calculated |
| `overall_text` | the overall statement of the run |
| `critical_note`, `events_note` | "shown x of y" of the critical-equipment and finding lists |
| `empty_tables` | the tables without rows; the reports show an empty-state note by it |

### 3.2 `ScriptedModelQuality` – quality checks

**Calculation Quality, Technical Registers.**
**Rows:** one per check, in this order (`_model_quality`):

| Check (`check_id`) | Status rule |
|---|---|
| `planned_outages` | PASS when at least one outage is assigned to a case; message: found, assigned, not calculated |
| `cases` | PASS when every run converged and has series |
| `case_<id>` | FAIL per run that did not converge |
| `case_configuration` | WARNING when a case is not ready |
| `request_warning_<n>`, `case_warning_<id>` | warnings from the case configuration |
| `coverage` | WARNING when a case covers less than 99.9 % of its outage time |
| `outside_window` | WARNING when a case differs from REF outside its windows |
| `series_line`, `series_transformer`, `series_voltage` | evaluated and critical elements per kind |
| `voltage_data` | INFO: DC nodes and nodes without voltage left out |
| `deenergized` | WARNING: nodes de-energised by a case |
| `time_variation` | WARNING when every series is constant (profiles missing) |
| `reference_comparison` | PASS when a converged REF exists |
| `qds_mode` | INFO: complete ComStatsim period |
| `security_scope` | WARNING: what the report does not prove (n-1 security, protection, …) |
| `limit_loading`, `limit_voltage` | INFO: the limits used |
| `network_scope` | INFO: report filter and contingency scope |
| `settings` | INFO, or WARNING when settings differ from the Outage Assessment defaults |
| `outages_<case>` | did each outage take effect (`APPLIED`, `EFFECT SEEN`, `NO EFFECT`, `NOT CHECKABLE`) |
| `outages_after_<case>` | an outage that stays in effect after its window |
| `n1_<case>` | (n-1)' against n-1: counts per status; FAIL when the case causes `NEW` or `WORSENED`, WARNING when results are missing |

`affected_element` names the case or element concerned, `-` otherwise.

### 3.3 `ScriptedCases` – calculated cases and planned outages

**Technical Registers.** **Rows:** REF (`case_order` 0), then every planning case in the order
of the configuration, then every planned outage outside the simulated period
(`case_id` `N/A`) (`_case_rows`).

| Field | REF | Planning case |
|---|---|---|
| `case_id`, `case_name` | `REF`, `Reference` | id and name of the case |
| `is_reference` | 1 | 0 |
| `simulation_status` | status of the run | status of the run, or of the case when it was not calculated |
| `period_text` | first to last time label | from the earliest start to the latest end of its windows |
| `priority` | 0 | highest priority of its outages |
| `equipment_name` | `No planned outage` or the fixed outages | the switched equipment of its outages |
| `assessment` | `BASELINE` | the verdict, or `NOT SIMULATED` / `NOT EVALUATED` with the reason |
| `assessment_detail` | max line loading and voltage range of REF | the sentences behind the verdict: max loading with element, time and REF value, largest coincident increase, overload counts, voltage range, de-energised nodes, caused hours, spill-over, coverage |
| `violation` | 0 | 0, 1 or 2 from the verdict |
| `case_description`, `outage_names` | | description and outages of the case |
| `states_text`, `windows_text` | | network states (active set between window boundaries) and windows |
| `coverage_text` | `full period` | share of the outage time covered by result rows |
| `provenance_text` | `CALCULATED` | `CALCULATED`, `REUSED (…)` or `NOT CALCULATED` |

### 3.5 `ScriptedKpis` – key figures

**Executive Summary.** **Rows:** one (none when no line was
evaluated).

- `highest_text`: the highest line maximum of all rows of 3.4 with its line;
  `highest_violation` 1 when it exceeds the line limit.
- `delta_text`: the largest coincident increase of all cases above the change
  tolerance (*n-0 change tolerance, loading*), with the case; otherwise
  `no increase`.

### 3.10 `ScriptedCalculationRuns` – calculation evidence

**Technical Registers.** **Rows:** every run (REF and every case), then
every planning case that was not run (`_calculation_runs`).

| Field | Calculation |
|---|---|
| `run_kind` | `REFERENCE`, `CASE`, `… (reused)` or `NOT RUN` |
| `reference_text` | for REF R0/Rfix, for a case `REF` |
| `period_text`, `time_steps` | first to last time label, number of time steps |
| `elapsed_text` | QDS time in s; `-` for a reused run, `0.0 s` for a run re-evaluated from its kept result object |
| `status`, `provenance_text` | status of the run; `CALCULATED`, `REUSED` or `NOT CALCULATED` |
| `result_object` | the kept result object `OA_<stamp>_<case>` |
| `note` | what was applied (`iopt_maint=1; active: …`) or that the run was re-evaluated |

### 3.14–3.34 Statistics per level, element, contingency and time

Built by `_reporting_tables` from the statistics every evaluated case carries
(`evaluate_n1_case`: `statistics` = `compare_scenario` of (n-1)' against n-1,
or of n-1 with itself when only n-1 was calculated; `reference_statistics` =
`level_statistics` of the n-1 reference), all over the study times inside the
case's outage windows. The n-0 rows come from the QDS results. Every count is
taken from the complete statistics before any display limit. Elements are
distinct equipment.

| # | Table | Chapter (MASTER_GRIDLENS) | Rows | Built by | Rule |
|---|---|---|---|---|---|
| 3.14 | `ScriptedCaseStatistics` | Contingency Assessment | per case and level (n-0, n-1, (n-1)') | `_case_statistics` | critical lines/transformers/nodes, distinct NEW/WORSENED elements, findings per status, critical contingencies and study times, episodes, completeness; `assessment` for (n-1)': NEW OR WORSENED FINDINGS, INCOMPLETE COVERAGE, NO ADDITIONAL VIOLATION or NO LIMIT EXCEEDED |
| 3.16 | `ScriptedCoverage` | Calculation Quality | per case and level | `_coverage` | three axes: requested/calculated study times, defined/applicable contingencies, required/evaluated cells and the cells per quality status |
| 3.17 | `ScriptedScope` | Technical Registers | per case, level, grid, voltage level, class | `_scope` | monitored, critical and not completely evaluable elements |
| 3.18 | `ScriptedOutageWindows` | Planned Outages | per planned outage of every case | `_outage_windows` | PowerFactory path, equipment, start, end; chart: `start_hours` (invisible bar up to the start) and `duration_hours` (the window), hours from the first outage start |
| 3.20–3.22 | `ScriptedCriticalLines`, `…Transformers`, `…Nodes` | Technical Registers | up to 20 / 15 / 20 conspicuous elements, most critical first | `_critical_elements` | n-1 reference extreme with limit, absolute (n-1)' extreme per case with counters N/W/P/I/R/Q; "shown x of y" in `critical_note` |
| 3.28 | `ScriptedContingencyRegister` | Technical Registers | per case and contingency with a finding or quality status | `_contingency_register` | examined, not applicable, failed and missing study times; affected elements, critical times, worst finding |
| 3.29 | `ScriptedContingencyRanking` | Contingency Assessment | top 10 contingencies | `_contingency_register` | critical findings over every (n-1)' case |
| 3.30 | `ScriptedContingencyEvents` | Technical Registers | the prioritised selection per case (up to 500) | `_contingency_events` | complete comparison key, n-1 and (n-1)' value, limit, violation, coincident change, status; `events_note` names "x of y" |
| 3.31 | `ScriptedContingencyEpisodes` | Technical Registers | every critical episode | `_episodes` | first and last examined study time, points, peak |
| 3.32 | `ScriptedQualityRegister` | Technical Registers | per case, quality status, cause and contingency | `_quality_register` | study time range and cells; cases not evaluated as a whole |
| 3.33 | `ScriptedTimeCriticality`, `ScriptedTimeMatrix` | Time Criticality | per study time | `_time_criticality` | with n-1: distinct critical elements in n-1 and in (n-1)' over every case (two series), per case E = critical elements, C = critical contingencies. Without n-1: Reference and all cases per QDS time step (the chart takes the largest count since the previous plot point); the table lists the steps where a case has other critical elements than Reference |
| 3.34 | `ScriptedAssessmentSettings`, `ScriptedResultProvenance` | Methodology and Evidence, Technical Registers | per setting; per result object | `_assessment_settings`, `_result_provenance` | value, unit, origin, status; object name and PowerFactory path where known |

**No cuts.** Every table holds every row: the registers, the episodes and every
critical element (`main_rank` only marks the top rows the decision report prints). Every planning case keeps its rows, also
when its QDS or its n-1 failed; `ScriptedQualityRegister` also holds
NOT APPLICABLE per contingency.

### 3.35 `ScriptedCaseSummary` – case summary

One row per case, Reference first (`case_order` 0), then every planning case in the order of the case manager,
also those not calculated (`_case_summary`). Every fact about a case stands only here: verdict
(`assess_case`) and, when it was not assessed, the reason; highest loading with element, location and time;
largest coincident increase against Reference with element and time (`-` when it lies within the n-0 change
tolerance); difference of the maxima; lines, transformers and nodes over the limit as `new`, `exceeded`
(no Reference value), `worsened`, `pre-existing`, `de-energised`; caused violation time; voltage range;
share of the outage time covered by result rows. Reference: verdict BASELINE, its own violations as `exceeded`.

### 3.38 Tables for MASTER_GRIDLENS

`_master_tables` uses the assessment results to build these tables. They contain formatted report text,
sort keys and numeric values used by charts and other consumers.

| Table | Rows | Fields (type) and meaning |
|---|---|---|
| `ScriptedPageHeader` | exactly one | `study_name`, `model_name`, `run_id` (page header), `log_run_id` (log folder), `publisher_version`, `template_version`, `data_contract_version` (page footer), `report_profile`, `included_chapters` (chapter IDs read by page events) |
| `ScriptedChapters` | one per chapter, in report order | `chapter_order`, `chapter_id`, `number_text` (number among printed chapters), `title`, `profile_text`, `included` ("1"/"0") |
| `ScriptedStateMatrix` | one per planning case | `case_order`, `case_name`, status and text per state in `ref_*`, `scenario_*`, `nminus_*`, and `prime_*`. `outage_change_text` and `contingency_change_text` describe the horizontal comparisons (n-0 -> n-0' per element, n-1 -> (n-1)' per finding), `reference_vertical_text` and `scenario_vertical_text` the vertical ones (n-0 -> n-1, n-0' -> (n-1)', or "not comparable: …"), `verdict_text` the relative verdicts, `technical_verdict` the technical verdict (NOT ADMISSIBLE, NOT CONCLUSIVE, CONDITIONALLY ADMISSIBLE, TECHNICALLY ADMISSIBLE; `technical_verdict`, rules `VERDICT_RULES_VERSION`), `verdict_reasons` every negative, open and conditional point, `assessed_states` the states that were assessed. |
| `ScriptedIntensity` | per case every element over its limit in REF or the case | `criterion` (loading, voltage low, voltage high), `ref_text`, `case_text` (PP·h or p.u.·h, "0" without a violation, "-" without a result), `delta_text` (case − REF), `hours_text` (hours over the limit in the case), `violation` (1 case higher than REF, 2 equal or lower but present) |
| `ScriptedMargins` | per case every margin from the warning threshold (loading) or closer than 0.02 p.u. to the band, in REF or the case | `criterion` (thermal, voltage low, voltage high), `ref_text`, `case_text` (%-points or p.u., negative = beyond the limit), `change_text` (difference of the minima, not at the same time step), `time_text` (time of the smallest margin in the case), `status` (NEGATIVE, REDUCED, LOW), `violation` |
| `ScriptedOutageEffects` | per case and planned outage | `window_text`, `status` (APPLIED, EFFECT SEEN, NO EFFECT, NOT CHECKABLE), `evidence` (stated as indirect: loading of the components, no switching state), `after_text` (effect after the window), `violation` |
| `ScriptedPerformance` | one per measured item | `section`, `item`, `value_text`, `note` (measured, counted or "not measured"; no estimate) |
| `ScriptedScopeTotals` | one per assessment level and element class | `row_order`, `level`, `element_class`, `monitored` (largest count across the runs), `grids_text`, `critical_text` (REF and worst case when available), `incomplete` (largest count across the runs) |
| `ScriptedFindingClasses` | one per finding or quality class | `class_order`, `area`, `finding_class`, `count_text`, `cases_text`, `read_in`, `violation` |
| `ScriptedCriterionTotals` | one per calculated case and criterion group | `group_order`, `case_order`, `criterion_group`, `case_name`, `elements_text`, `intensity_ref`, `intensity_case`, `intensity_text`, `margin_text`, `newly_negative`, `violation` |
| `ScriptedElementRanking` | one per n-0 element beyond its limit | `group_order`, `criterion_group`, `rank`, `shown`, `element_name`, `element_type`, `location_text`, `status`, `cases_text`, `worst_case`, `peak_text`, `hours_text`, `intensity_text`, `ref_text`, `violation` |
| `ScriptedContingencyElements` | one per element and criterion with an n-1 finding | Ranked findings with affected cases, worst occurrence and the reference result |
| `ScriptedEpisodeRanking` | one per n-0 episode | Ranked episodes with the case, element, criterion, period, duration, peak, change and status |
| `ScriptedListCounts` | one per list with a count line | `list_id`, `shown`, `total`, `text` |

---

## 4. Chapters and their tables

Each chapter of `MASTER_GRIDLENS` reads the tables below (`CHAPTER_TABLES` in `main.py`; a test checks the map
against the pages). `ScriptedReportMeta`, `ScriptedPageHeader` and `ScriptedChapters` are read on every page.
Cover and Executive Summary always print; every other chapter of the decision report can be left out in the case
manager (*Settings → Report and run → Chapters of the decision report*), the Technical Registers print only in the
detailed profile. A chapter left out has no page, no band and no entry in the contents, and a table that no printed
chapter reads is written without rows: publication and PDF get faster, the calculation and the assessment stay
the same. `report_manifest.json` of the run lists the printed chapters and, per table, the rows built and written.

| Chapter | Printed | Tables |
|---|---|---|
| Cover and Scope | always | `ScriptedScopeTotals` |
| Executive Summary | always | `ScriptedFindingClasses`, `ScriptedKpis` |
| Network State Matrix | if selected | `ScriptedStateMatrix` |
| Planned Outages | if selected | `ScriptedOutageWindows` |
| Scenario Comparison | if selected | `ScriptedCaseSummary` |
| Thermal Assessment | if selected | `ScriptedCriterionTotals`, `ScriptedElementRanking`, `ScriptedListCounts` |
| Voltage Assessment | if selected | `ScriptedCriterionTotals`, `ScriptedElementRanking`, `ScriptedListCounts` |
| Contingency Assessment | if selected | `ScriptedCaseStatistics`, `ScriptedContingencyElements`, `ScriptedContingencyRanking`, `ScriptedListCounts` |
| Time Criticality | if selected | `ScriptedEpisodeRanking`, `ScriptedListCounts`, `ScriptedTimeCriticality` |
| Outage Effectiveness | if selected | `ScriptedOutageEffects` |
| Calculation Quality | if selected | `ScriptedCoverage`, `ScriptedListCounts`, `ScriptedModelQuality` |
| Methodology and Evidence | if selected | `ScriptedAssessmentSettings`, `ScriptedListCounts`, `ScriptedPerformance`, `ScriptedResultProvenance` |
| Technical Registers | detailed profile | `ScriptedAssessmentSettings`, `ScriptedCalculationRuns`, `ScriptedCases`, `ScriptedContingencyElements`, `ScriptedContingencyEpisodes`, `ScriptedContingencyEvents`, `ScriptedContingencyRegister`, `ScriptedCriticalLines`, `ScriptedCriticalNodes`, `ScriptedCriticalTransformers`, `ScriptedElementRanking`, `ScriptedEpisodeRanking`, `ScriptedIntensity`, `ScriptedMargins`, `ScriptedModelQuality`, `ScriptedQualityRegister`, `ScriptedScope`, `ScriptedTimeMatrix` |
## 5. Assembling a report in the Stimulsoft designer

Open the `.dct` dictionary first, then the `.pg` pages in file
order (`00_Cover.pg`, `01_Contents.pg`, …) with *Open Page*. The report culture
is `en-US`; numbers use their own format, so the decimal separator does not
depend on the Windows settings.
