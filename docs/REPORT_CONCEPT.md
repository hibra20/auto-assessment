# MASTER_GRIDLENS – central modular report template

MASTER_GRIDLENS (`designer-pages/MASTER_GRIDLENS/`) joins the main, detail and
tabular reports of template version 7.3 into one report. The report profile
chooses which chapters print; the assessment and the published data are the
same in every profile. The three 7.3 templates stay usable unchanged until
MASTER_GRIDLENS has been checked in PowerFactory.

Where every page comes from: [REPORT_PAGES.md](REPORT_PAGES.md); the fields of
every page: [page inventory](DESIGNER_INVENTORY.md). German version:
[de/BERICHTSKONZEPT.md](de/BERICHTSKONZEPT.md).

## 1. Structure and maintenance

| Part | Where |
|---|---|
| Pages (`.pg`) and dictionary (`.dct`) | `designer-pages/MASTER_GRIDLENS/` |
| Chapters, profiles, data contract 7.4 | `REPORT_CHAPTERS`, `REPORT_PROFILE_CHOICES`, `TABLES` in `main.py`/`main_qt.py` |
| Building the pages | `ui/build_master_gridlens.py` (page plan, new chapters, frame) |
| Checks against the data contract | `tests/test_master_gridlens.py`, `tests/test_master_tables.py`, `tests/test_mrt.py` |
| Local rendering (Stimulsoft 2025.3.5, compile mode) | `python3 ui/build_master_gridlens.py --render DIR --profile standard` |

New chapters and the frame of every page (page header and footer) are built
from the components in `designer/components/` (page frame, header, footer,
chapter title, subheading, table header, table row, text block, chart, "no
data" note); they are the bands PowerFactory already draws in the 7.3 reports.
Chapters taken over or merged still read their bands from the 7.3 pages. A
layout change is made in the component or the generator; `--check` names files
that differ. A page changed and saved in the designer is not overwritten: the
generator names it and stops; `--adopt <page>` takes it over as the leading
source into `designer/pages/` (architecture, section 16).

Setting up in the designer: `MASTER_GRIDLENS.dct` first, then every `.pg` in
file order (*Open Page*), report culture en-US, report property
**NumberOfPass = DoublePass** (page numbers in the contents).

## 2. Chapters and profiles

| No. | Chapter | Mandatory / from profile | Page type |
|---|---|---|---|
| 1 | Cover | mandatory | overview |
| 2 | Contents | mandatory | overview |
| 3 | Executive Summary | mandatory | overview |
| 4 | Network State Matrix | mandatory | overview |
| 5 | Scope and Coverage | mandatory | evidence |
| 6 | Planned Outages | standard | analysis |
| 7 | Network States | standard | analysis |
| 8 | Reference Assessment | standard | analysis |
| 9 | Scenario Assessment | standard | analysis |
| 10 | Relative Impact | standard | analysis |
| 11 | Scenario Comparison | compact | analysis |
| 12 | Line Loading | standard | analysis |
| 13 | Transformer Loading | standard | analysis |
| 14 | Voltage Assessment | standard | analysis |
| 15 | Contingency Assessment | standard | analysis |
| 16 | Overload Intensity | standard | analysis |
| 17 | Voltage Violation Intensity | standard | analysis |
| 18 | Network Margins | standard | analysis |
| 19 | Violation Episodes | standard | analysis |
| 20 | Time Criticality | standard | analysis |
| 21 | Outage Effectiveness | standard | analysis |
| 22 | Calculation Quality | mandatory | evidence |
| 23 | Performance | standard | evidence |
| 24 | Methodology | mandatory | evidence |
| 25 | Calculation Evidence | mandatory | evidence |
| 26 | Technical Appendix | full | evidence |

- **compact**: the mandatory chapters and Scenario Comparison.
- **standard** (default): compact and every analysis chapter.
- **full**: standard and the technical appendix with the complete n-1
  registers (every contingency, every n-1 episode, every single finding).
- **custom**: the mandatory chapters and the chapter groups switched on. Eight
  groups are chosen, not every chapter on its own; a choice per chapter needs
  its own control in the case manager and is still open.

Profile and groups are set in the case manager under *Settings → Report and
run*. Another profile needs no new calculation: re-evaluate the kept run
(*Evaluate kept run*) and publish. The evidence names the choice (settings,
quality register).

How it works: every page of a chapter that is not mandatory has the page event
`Page<Name>.Skip = !ScriptedPageHeader.included_chapters.Contains(",<id>,")`.
The first page of each chapter calls `AddAnchor("<id>")` in its title band; the
contents reads `ScriptedChapters` (only `included == "1"`), links to the
bookmark of the chapter title and names the page with
`GetAnchorPageNumber(chapter_id)`.

### Size on a large model

Synthetic test grid (5000 nodes, 3400 lines, 320 contingencies, 84 study
times, 6 cases), rendered locally:

| Profile | Sheets |
|---|---|
| compact | 31 |
| standard | 70 |
| full | 1244 (as main + detail + tabular report 7.3 together) |

Almost all of *full* are the complete n-1 registers; they are never cut and
therefore stand in the appendix.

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
| Page breaks | every chapter starts on a page of its own; a case of the matrix does not break |
| Warnings | method text and subtitles state the limits of the statement; no text suggests an operational release |

Rules learned from PowerFactory runs still hold: no GroupHeaderBands, no digits
in field names, empty lists self-closing, no connection string in the
dictionary, no component named like a data source.

The page header reads `ScriptedPageHeader`, a one-row table no band runs
through. A header on `ScriptedReportMeta` is empty after the first band on that
table; in the 7.3 reports this affects most sheets (shown locally).

## 5. Chapters in detail

| Chapter | Content | Data sources | Empty / many cases / large sets |
|---|---|---|---|
| Executive Summary | overall statement, figures, verdict per case (n-0', (n-1)', text) | ScriptedReportMeta, ScriptedKpis, ScriptedCaseStatistics, ScriptedStateMatrix | one verdict per case |
| Network State Matrix | per case four boxes (n-0, n-0', n-1, (n-1)') with the absolute assessment, the relative changes between them; the four states as a table below | ScriptedStateMatrix, ScriptedStateComparison | one block per case, unbroken; without a case only the note |
| Scope and Coverage | scope, coverage, study times | ScriptedScope, ScriptedCoverage | complete |
| Planned Outages | windows and register of the planned outages | ScriptedOutageWindows | complete |
| Network States | cases, network states, case definition | ScriptedCases, ScriptedOutageWindows | complete |
| Reference / Scenario / Relative | findings in the reference, per case, classification | ScriptedReferenceFindings, ScriptedPieLines, ScriptedPieTransformers, ScriptedCaseSummary, ScriptedClassificationMatrix | column blocks for many cases |
| Line / Transformer / Voltage | every element over its limit, by its highest value | ScriptedAppendixLine/-Transformer/-Voltage | complete, no threshold |
| Contingency Assessment | critical contingencies and findings by rank | ScriptedContingencyRanking, ScriptedContingencyEvents | complete registers in the appendix |
| Overload Intensity | totals per case (chart, table) and every element over its limit | ScriptedIntensityTotals, ScriptedIntensity | complete |
| Voltage Violation Intensity | as above, below and above the band apart | ScriptedIntensityTotals, ScriptedIntensity | complete |
| Network Margins | listed margins with the number of assessed elements, lowest margin, newly negative | ScriptedMarginTotals, ScriptedMargins | selection rule and number in every case row |
| Violation Episodes | n-0 episodes with start, end, duration, extreme | ScriptedEpisodes | n-1 episodes in the appendix |
| Time Criticality | critical time steps | ScriptedTimeCriticality, ScriptedTimeMatrix | complete |
| Outage Effectiveness | effect of every planned outage in its window, what remains after it; evidence stated as indirect | ScriptedOutageEffects | a note without checks |
| Calculation Quality | model and run checks, quality register | ScriptedModelQuality, ScriptedQualityRegister, ScriptedCoverage | complete |
| Performance | time measurement until the tables are built | ScriptedPerformance | see section 6 |
| Methodology | assessment rules, figures, limits of the statement | ScriptedReportMeta (text) | – |
| Calculation Evidence | settings, result objects, runs, log folder and versions | ScriptedAssessmentSettings, ScriptedResultProvenance, ScriptedCalculationRuns, ScriptedPageHeader | complete |
| Technical Appendix | matrices and complete n-1 registers | ScriptedCritical*, ScriptedDetail*, ScriptedContingencyRegister, ScriptedContingencyEpisodes, ScriptedContingencyEventRegister, ScriptedTopLinesByCase | full profile only |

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
| T2 | optional page skipped by `Skip`, no empty sheet | yes (20 → 19 sheets) | open |
| T3 | contents from a chapter table, with links | yes | open |
| T4 | page numbers in the contents, "Page n of m" | yes, also without DoublePass | open |
| T5 | multi-sheet table, header on every sheet, status colours with words | yes | open |
| T6 | empty register without an orphan header | yes | open |
| T7 | chart on a table of its own | yes | open |
| T8 | data sources from the IntReport database | not checkable locally | open |
| T9 | PDF bookmarks per printed chapter | yes | open |
| T10 | contract version visible | yes | open |
| T11 | page header filled on every sheet | yes | open |

How to run it: instructions at the top of the script; two runs
(`SHOW_OPTIONAL` True and False), fill in the checklist on the last page. The
Stimulsoft *Table of Contents* component is not used: it stayed empty locally
and is not confirmed.

Fallback if `Skip` does not work in PowerFactory: the generator assembles a page
sequence per profile (the same pages, without the chapters the profile leaves
out); pages, data contract and Python code stay one source.

## 8. Migration

1. Compatibility test in PowerFactory (section 7); record the result.
2. Set up MASTER_GRIDLENS below an IntReport of its own and re-evaluate a kept
   run; generate one PDF per profile.
3. Compare the content with the 7.3 reports of the same run (every 7.3 page is
   assigned to a chapter in [REPORT_PAGES.md](REPORT_PAGES.md)).
4. Only then take the 7.3 folders out of the delivery. Until then the 7.3
   templates read only the tables of contract 7.3; they fit 7.3 and 7.4 scripts.

Native rendering tests are **open** until step 2; every figure on sheets and
layout above comes from local rendering.
