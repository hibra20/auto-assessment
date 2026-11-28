# MASTER_GRIDLENS – the report template

MASTER_GRIDLENS (`designer-pages/MASTER_GRIDLENS/`) is the one report template of Outage Assessment; it replaced
the main, detail and tabular reports of template version 7.3, which are retired. The report profile decides
whether the technical registers print, the chapter selection which chapters of the decision report print. The
calculation and the assessment are the same for every choice.

Where every page comes from: [REPORT_PAGES.md](REPORT_PAGES.md); the fields of
every page: [page inventory](DESIGNER_INVENTORY.md). German version:
[de/BERICHTSKONZEPT.md](de/BERICHTSKONZEPT.md).

## 1. Structure and maintenance

| Part | Where |
|---|---|
| Pages (`.pg`) and dictionary (`.dct`) | `designer-pages/MASTER_GRIDLENS/` |
| Chapters, profiles, chapter selection, tables per chapter | `REPORT_CHAPTERS`, `MANDATORY_CHAPTERS`, `REPORT_PROFILE_CHOICES`, `CHAPTER_TABLES` in `main.py`/`main_qt.py` |
| Data contract 7.7 | `TABLES`, `TABLE_INFO`, `DESIGNER_SOURCES` in `main.py` |
| Building the pages | `ui/build_master_gridlens.py` (page plan, components, band library, chapter filters) |
| Components and band library | `designer/components/` (frame, titles, tables, charts), `designer/bands/` (bands taken over from the 7.3 reports) |
| Checks against the data contract | `tests/test_master_gridlens.py`, `tests/test_master_tables.py`, `tests/test_report_contract.py` |
| Local rendering (Stimulsoft 2025.3.5, compile mode) | `python3 ui/build_master_gridlens.py --render DIR [--profile detailed] [--payload large] [--chapters matrix,thermal]` |

The frame of every page and every new chapter are built from the components in `designer/components/`; the bands
taken over from the retired 7.3 reports lie in the band library `designer/bands/<report>/<former page>.xml`, one
file per former page with only the bands MASTER_GRIDLENS uses. A layout change is made in a component, the band
library or the generator; `--check` names files that differ. A page changed and saved in the designer is not
overwritten: the generator names it and stops; `--adopt <page>` takes it over as the leading source into
`designer/pages/`.

Setting up in the designer: `MASTER_GRIDLENS.dct` first, then every `.pg` in
file order (*Open Page*), report culture en-US, report property
**NumberOfPass = DoublePass** (page numbers in the contents).

## 2. Chapters, profiles and chapter selection

| No. | Chapter | Printed | Page file |
|---|---|---|---|
| 1 | Cover and Scope | always | `00_Cover.pg` |
| 2 | Executive Summary | always | `01_Summary.pg` |
| 3 | Network State Matrix | if selected | `02_Matrix.pg` |
| 4 | Planned Outages | if selected | `03_Cases.pg` |
| 5 | Scenario Comparison | if selected | `03_Cases.pg` |
| 6 | Thermal Assessment | if selected | `04_Assessment.pg` |
| 7 | Voltage Assessment | if selected | `04_Assessment.pg` |
| 8 | Contingency Assessment | if selected | `05_Contingency.pg` |
| 9 | Time Criticality | if selected | `05_Contingency.pg` |
| 10 | Outage Effectiveness | if selected | `06_Quality.pg` |
| 11 | Calculation Quality | if selected | `06_Quality.pg` |
| 12 | Methodology and Evidence | if selected | `07_Method.pg` |
| 13 | Grid Assessment | setting *Grid assessment in the report* | `08_Grids.pg` |
| 14 | Technical Registers | detailed profile | `20_Registerelements.pg` |

- **Profile compact** (default): the chosen chapters of the decision report, rankings instead of complete lists.
- **Profile detailed**: in addition the Technical Registers with every row of every list.
- **Chapter selection** (*Settings → Report and run → Chapters of the decision report*, check boxes in the Qt and
  the tkinter case manager, buttons *Every chapter* and *Summary only*): every chapter except Cover and Executive
  Summary can be left out. The summary always prints the verdict, every class of negative finding and every
  quality restriction; a class whose chapter is left out says "(not printed)", so leaving out a chapter never hides
  a finding.

A chapter that is left out costs nothing in the report: its pages are skipped, its bands filtered, it has no entry
and no number in the contents, and the tables only it reads are written without rows (`CHAPTER_TABLES`). In the
compact profile this applies to the register tables as well (single n-1 findings, critical elements per case, the
time matrix …), which are by far the largest tables. Another profile or chapter selection needs no new
calculation: re-evaluate the kept run (*Evaluate kept run*) and publish. The settings, the quality register,
`report_manifest.json` (printed chapters, rows built and written per table) and the run log name the choice.

- **Distribution charts** (*Settings → Charts and grids*): Thermal and Voltage Assessment print a histogram and its
  cumulative curve for REF and the cases, full range and/or violation range, side by side or one below the other.
  Every chart band exists once per arrangement and block of six cases; the band filter reads
  `ScriptedPageHeader.report_options` (`thermal_full_pair_a`, `voltage_low_cum_alone_b` …), which the publisher fills
  from the settings and the number of cases (`distribution_options`).
- **Grid Assessment**: printed only with the setting; `report_options` carries `grid_overview` and/or `grid_single`.

How it works: every data band of a chapter that can be left out has the filter
`ScriptedPageHeader.included_chapters.Contains(",<id>,")` (a header band prints only with the rows of its data
band); a page file whose chapters can all be left out has the page event
`((Stimulsoft.Report.Components.StiPage)sender).Skip = !(<the same test for each of its chapters>)`.
The event uses its sender because Open Page can assign another name to an imported page. The first band of each chapter calls
`AddAnchor("<id>")`; the contents reads `ScriptedChapters` (only `included == "1"`), links to the bookmark of the
chapter title and names the page with `GetAnchorPageNumber(chapter_id)`.

### Size

Synthetic test grids, rendered locally with the Stimulsoft engine 2025.3.5 (`--render`); the PDF in PowerFactory is
not measured yet:

| Test grid (`--payload`) | Cases | Profile | Chapters | Sheets | Rows written | Local run |
|---|---|---|---|---|---|---|
| single | 1 | compact | every chapter | 11 | 329 | 6.6 s |
| single | 1 | detailed | every chapter | 229 | 9,626 | 7.8 s |
| standard | 6 | compact | every chapter | 14 | 408 | 9.1 s |
| standard | 6 | compact | matrix, thermal, quality | 7 | 113 | 9.1 s |
| standard | 6 | compact | cover and summary only | 4 | 44 | 9.0 s |
| standard | 6 | detailed | every chapter | 1189 | 52,616 | 17.2 s |
| large | 20 | compact | every chapter | 23 | 616 | 18.8 s |
| large | 20 | compact | matrix, scenario, thermal, voltage | 12 | 155 | 18.6 s |
| large | 20 | detailed | every chapter | 4023 | 180,513 | 43.4 s |

*Rows written* are the rows a run writes into the IntReport (one `SetValue` per filled cell in PowerFactory); *local run* is the whole local pipeline (fictitious payload, .NET start, compile, render, PDF) on a development machine, not the time in PowerFactory.

Almost all sheets of the detailed profile are the complete registers; they are never cut.

## 3. Page types

| Type | Purpose | Layout |
|---|---|---|
| Overview | the result at a glance | few figures, matrix, short tables; no registers |
| Analysis | findings per topic, complete for the topic | explanation, totals per case, a chart where it shows a comparison, complete table |
| Evidence | origin, quality, method, raw registers | tables and text, no charts |

## 4. Design standard

| Element | Rule |
|---|---|
| Format | A4 landscape (29.7 × 21 cm), margins 1.5 / 1.2 / 1.5 / 1.2 cm, usable width 26.7 cm |
| Page header | logo, "NETWORK STATE AND PLANNED OUTAGE ANALYSIS", right: Study, Model, Run from `ScriptedPageHeader`; not on the cover |
| Page footer | "PRE-ASSESSMENT \| NOT FOR OPERATIONAL USE", template, data contract, publisher version; right: "Page n of m" |
| Chapter heading | accent bar, title Segoe UI 20 bold, subtitle Segoe UI 9 grey; the title is the PDF bookmark |
| Typography | Segoe UI; tables 8.5, header 8.5 bold, notes 7.5 |
| Tables | grey header (120,120,120) with white text, 0.5 pt grey borders, columns fill 26.7 cm; header on every sheet; a row does not break |
| Status colours | red: a violation the case causes or worsens, a negative margin. Amber: an existing violation or one to watch. Green: limit shown to be kept. Grey: not evaluated, not requested, not available. Every colour stands with its word (VIOLATION, WITHIN LIMITS, NOT EVALUATED …) |
| Numbers and units | loading in %, voltage in p.u. with three decimals, intensity in PP·h and p.u.·h, duration in h; unit in the column heading or with the value |
| Missing data | "-" for no value, "not comparable: …" with the reason, a note line of its own for an empty table; never an empty row without text |
| Charts | grouped columns for REF/case comparisons, fixed colours, one data source per chart without relations, legend always shown |
| Page breaks | a chapter title starts a new sheet when the title and the first rows do not fit; a case of the matrix does not break |
| Warnings | method text and subtitles state the limits of the statement; no text suggests an operational release |

Rules learned from PowerFactory runs still hold: no GroupHeaderBands, no digits
in field names, empty lists self-closing, no connection string in the
dictionary, no component named like a data source.

The page header reads `ScriptedPageHeader`, a one-row table no band runs
through. A header on `ScriptedReportMeta` is empty after the first band on that
table; in the retired 7.3 reports this affected most sheets (shown locally).

## 5. Chapters and their data sources

The tables each chapter reads (`CHAPTER_TABLES`; a test checks it against the pages). `ScriptedReportMeta`,
`ScriptedPageHeader` and `ScriptedChapters` are read on every page. Field by field:
[REPORT_TABLES.md](REPORT_TABLES.md).

| Chapter | Data sources |
|---|---|
| Cover and Scope | ScriptedScopeTotals |
| Executive Summary | ScriptedFindingClasses, ScriptedKpis |
| Network State Matrix | ScriptedStateMatrix |
| Planned Outages | ScriptedOutageWindows |
| Scenario Comparison | ScriptedCaseSummary |
| Thermal Assessment | ScriptedCriterionTotals, ScriptedDistribution, ScriptedDistributionTotals, ScriptedElementRanking, ScriptedListCounts |
| Voltage Assessment | ScriptedCriterionTotals, ScriptedDistribution, ScriptedDistributionTotals, ScriptedElementRanking, ScriptedListCounts |
| Contingency Assessment | ScriptedCaseStatistics, ScriptedContingencyElements, ScriptedContingencyRanking, ScriptedListCounts, ScriptedNminusExceedance |
| Time Criticality | ScriptedEpisodeRanking, ScriptedListCounts, ScriptedTimeCriticality |
| Outage Effectiveness | ScriptedOutageEffects |
| Calculation Quality | ScriptedCoverage, ScriptedListCounts, ScriptedModelQuality |
| Methodology and Evidence | ScriptedAssessmentSettings, ScriptedListCounts, ScriptedPerformance, ScriptedResultProvenance |
| Grid Assessment | ScriptedGridMatrix, ScriptedGridSummary |
| Technical Registers | ScriptedAssessmentSettings, ScriptedCalculationRuns, ScriptedCases, ScriptedContingencyElements, ScriptedContingencyEpisodes, ScriptedContingencyEvents, ScriptedContingencyRegister, ScriptedCriticalLines, ScriptedCriticalNodes, ScriptedCriticalTransformers, ScriptedElementRanking, ScriptedEpisodeRanking, ScriptedIntensity, ScriptedMargins, ScriptedModelQuality, ScriptedQualityRegister, ScriptedScope, ScriptedTimeMatrix |

Python forms every figure and text; the pages only select fields, filter by
published keys and colour by published status words. There is no second
assessment in the designer.

## 6. Performance page

The table is built just before publication. It holds what is measured at that
moment: run time without the case manager, QDS and n-1 calculation time with
their number, reused cases, time steps, study times, contingencies, reading,
assessment, restore, peak memory of the process (where readable), publisher
version and run ID of the log files.

The publication time (in `performance.json` of the run) and the PDF (render
time not measured) follow later. Both rows say so; no figure is an estimate.
The complete logs stay local files.

## 7. Compatibility test in PowerFactory

`designer-pages/OA_COMPATIBILITY_TEST/` is a small report with synthetic data;
`powerfactory_tests/publish_compatibility_test.py` publishes it into an IntReport
of its own. Every page checks one construct MASTER_GRIDLENS needs:

| Test | Construct | local (engine 2025.3.5) | PowerFactory |
|---|---|---|---|
| T1 | mandatory page always printed | yes | open |
| T2 | optional page skipped by `Skip` (OR over the chapter list, as MASTER_GRIDLENS), no empty sheet | yes (20 → 19 sheets) | open |
| T3 | contents from a chapter table, with links | yes | open |
| T4 | page numbers in the contents, "Page n of m" | yes, also without DoublePass | open |
| T5 | multi-sheet table, header on every sheet, status colours with words | yes | open |
| T6 | empty register without an orphan header | yes | open |
| T7 | chart on a table of its own | yes | open |
| T8 | data sources from the IntReport database | not checkable locally | open |
| T9 | PDF bookmarks per printed chapter | yes | open |
| T10 | contract version visible | yes | open |
| T11 | page header filled on every sheet | yes | open |
| T12 | band filtered on `included_chapters.Contains(",<id>,")` of the one-row header table prints only with its chapter | yes (both directions) | open |

How to run it: instructions at the top of the script; two runs
(`SHOW_OPTIONAL` True and False), fill in the checklist on the last page. The
Stimulsoft *Table of Contents* component is not used: it stayed empty locally
and is not confirmed.

Fallback if `Skip` does not work in PowerFactory: the generator assembles a page
sequence per profile (the same pages, without the chapters the profile leaves
out); pages, data contract and Python code stay one source.

## 8. Migration from the 7.3 reports

1. Compatibility test in PowerFactory (section 7); record the result.
2. Set up MASTER_GRIDLENS below an IntReport, import the 9.1.0 dictionary and pages, update the script to
   publisher 8.8.0 and re-evaluate a kept run; generate one PDF per profile and one with a chapter selection.
3. Remove the IntReport objects of the 7.3 reports: publisher 8.8.0 (data contract 7.6) no longer publishes the
   19 tables only they read.

Native rendering tests are **open** until step 2; every figure on sheets and
layout above comes from local rendering.
