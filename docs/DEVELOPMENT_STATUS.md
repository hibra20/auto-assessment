# Development status of the 45 work items (PDF-001 to PDF-045)

As of 26 Nov 2026, publisher 8.4.0. Based on the development assignment
"GridLensAssessment – Entwicklungsauftrag und technische Spezifikation",
version 1.0. This document maps every item to the current code and is updated
with every development step. German version:
[de/ENTWICKLUNGSSTAND.md](de/ENTWICKLUNGSSTAND.md).

**Status**

| Label | Meaning |
|---|---|
| done | implemented and checked by synthetic tests |
| partial | part of it exists, the rest is open |
| needs work | exists, but is wrong or incomplete in substance or technically |
| open | not implemented yet |

The **Native** column names what can only be checked in PowerFactory 2026 or
in its integrated Stimulsoft. No item has been accepted natively yet (Hadi
checks `main.py` in use and reports problems).

## Versions (checked against the code)

| Component | assignment | code | Where |
|---|---|---|---|
| Publisher | 8.3.1 | **8.4.0** (raised for the logging) | `PUBLISHER_VERSION`, equal in both scripts (test) |
| Template | 7.3.0 | 7.3.0 | `TEMPLATE_VERSION` |
| Data contract | 7.3 | 7.3 (41 tables, 499 fields) | `DATA_CONTRACT_VERSION`, `TABLES` |
| Classification | 1.0 | 1.0 | `CLASSIFICATION_VERSION` |
| Settings | – | 1.0 | `SETTINGS_VERSION` |
| Logging schema | – | 1.0 (new) | `LOG_SCHEMA_VERSION` |

The dictionaries of `MASTER_OUTAGE_ASSESSMENT` and
`MASTER_OUTAGE_ASSESSMENT_TABLES` are byte-identical; the one of
`MASTER_OUTAGE_ASSESSMENT_DETAIL` differs (input for PDF-028).

## Phase 1 – Logging and baseline (P0)

| Item | Status | Current state | Next step, acceptance | Native |
|---|---|---|---|---|
| PDF-035 Central logging engine | done (8.4.0) | `RunLogger` stays the single output; four levels, step and case blocks, clock, run time, version per line, tables, summary as before. New: every line also goes to `run.log`, every `write()` message to `events.jsonl` as an event (hidden ones too). Warnings and errors at every level | Tests: `test_log_levels.py`, `test_run_log.py` | compare window and file in PowerFactory |
| PDF-036 Persistent text log | done (8.4.0) | `RunJournal`: folder `~/OutageAssessment/logs/<run ID>/`, run ID with a random part, `run.log` written in batches; project, study case, settings, cases in `configuration.json`; warnings, outcome, run time, kept result objects in `summary.json`, `performance.json`, `result_inventory.json`. Kept after a failure, a cancel and an interruption. A folder that cannot be written shows once as a WARNING and in *Run outcome* | – | write access in the Windows profile, paths with umlauts |
| PDF-037 JSON logging | done (8.4.0) | `events.jsonl`, schema `outage_assessment.run_log.event` 1.0: run ID, event number, timestamp, run time, wall time, step, case, calculation, severity, event type, message, log level, shown yes/no; diagnosis on a failure. No single cell is logged; 5000 events < 3 s (test) | object identity and parameters per event are filled only where the code passes them today; add fields per call site | – |
| PDF-038 Performance analysis | partial | Existing: time per step, case and phase, per piece of work with parts (column headers, `GetColumnValues`, single cells, conversion, checks), counts (QDS runs, time steps, reused cases, values, n-1 runs, study times, load flows, report rows), case manager waiting apart. New: `performance.json` with the split PowerFactory / reading / assessment / tables / publication / restore / logging, cells per table (`report_manifest.json`), peak memory of the process, guard against double counting of nested measurements. PDF render time is never estimated | Open: own measuring points for classification, aggregation, episodes, outage effect check, table validation and n-1 reference reuse; count of avoided calculations; API calls outside reading | peak memory on Windows (`K32GetProcessMemoryInfo`) |
| PDF-039 Restore protocol | done (8.4.0) | `RestoreProtocol`: every `StateGuard` value (QDS period, parallel computation, *Ignored* flags, n-1 sweep), the *Planned Outages* option, the study time, temporary result variables (created/removed), the result binding (left on purpose). Per entry original, temporary, expected, read back, check; table in step 5, `restore_protocol.json`. Failed or unchecked entries: ERROR at every level, the run ends `RESTORE_FAILED` | – | read-back in PowerFactory, especially `startTime`/`endTime` and `outserv` |
| PDF-040 Failure diagnosis | done (8.4.0) | Failure report as before plus run ID and folder, phase, affected calculation, values not restored, last events; the diagnosis is also in `summary.json`. Outcome per phase (calculation, evaluation, table publication) and overall `SUCCESS`, `SUCCESS_STANDALONE`, `PARTIAL`, `CANCELLED`, `ABORTED`, `FAILED`, `RESTORE_FAILED`. PDF rendering is named "not part of this script" | recommendations stay the `hint` texts of the failing code | – |
| PDF-018 Run time measurement | partial | instruments in place (PDF-038) | measure the baseline on a real model: collect `performance.json` per run, same cases, same settings | yes, native only |
| PDF-045 Logging regression tests | done (8.4.0) | `tests/test_run_log.py` (24 tests): files and schema, text log = window, hidden messages as events, warnings written at once, unique run IDs, folder that cannot be written, failure in calculation, evaluation and publication, cancel, interruption, failed and unchecked restore, partial and standalone outcome, manifest, configuration without a user name, performance, nested measurements, logging overhead | – | – |

## Phase 2 – Architecture and release management

| Item | Status | Current state | Next step, acceptance | Native |
|---|---|---|---|---|
| PDF-023 Code architecture | open | `main.py` (tk) and `main_qt.py` (Qt), ~14 000 lines each; byte-identical outside the case manager (`CaseManagerDialog` etc.). Changes are carried to both files as one patch today | derive the module structure from the actual dependencies (candidates: configuration, PowerFactory access/state, calculation, result extraction, assessment, quality, logging, data contract, publication, case manager tk/Qt); after the build prototype (PDF-042) | – |
| PDF-041 Release packages | open | `dist/release/` holds old 8.0.1 zips; `ui/build_release.py` no longer exists; `docs/RELEASE_CHECKLIST.md` exists | release manifest with every version (`run_versions()` already returns them), Git commit, checksums, supported PowerFactory version | check "publisher ↔ installed report" only natively |
| PDF-042 Script build | open | – | prototype: modules below `src/` → assembled `main.py`/`main_qt.py`, deterministic, no runtime imports; test: build output = checked-in scripts | run as ComPython |
| PDF-043 Designer consistency | partial | `tests/test_mrt.py` checks the data contract against `.dct` and pages (fields, types, data sources and more) | chapter IDs, profiles, mandatory chapters, bookmarks, absolute paths, unused fields, once PDF-029/030 define chapters | – |

## Phase 3 – Correctness

| Item | Status | Current state | Next step, acceptance | Native |
|---|---|---|---|---|
| PDF-010 Sparse result classification | partial | `classify_n1()`, `classify_criterion()`, `_proves_within()` place unrecorded values by the recording limits; `ScenarioAggregate` counts unrecorded cells over the monitored elements as a whole | check the count in `ScenarioAggregate` against the ten value kinds of the assignment (missing row/column/time separately); one test per kind | sparse semantics of `ComSimoutage` |
| PDF-011 Outage effectiveness | needs work | `outage_effects()` takes "no load in its window" as APPLIED; `_magnitude()` takes a missing value as 0, so a missing value counts as "no load" | check the native switch state (probe `inspect_qds_topology.py` exists), name indirect hints apart | yes |
| PDF-012 Spill-over and persistence | partial | `compare_case()` with `_spill_rows()`, `outage_persistence()` (from the window end, also through `_magnitude()`) | effect before the window start, planned against observed period, return to the reference | yes |
| PDF-013 Convergence and completeness | needs work | `_coverage()` takes the present study times of REF as the expected ones too (`steps, steps`); `window_coverage()` measures window coverage through `row_steps()` | expected times from period and step of the ComStatsim; the five time classes and seven n-1 classes of the assignment | yes |
| PDF-026 Intervals with data gaps | needs work | `row_steps()` takes the distance to the next present time; a missing time step lengthens the one before. Missing values in present rows are skipped correctly in `compare_element()` and `hours_beyond_limit()` | interval from the expected grid, at most one step; gaps as a class of their own; tests with the assignment's example (110 % at 01:00, 02:00–03:00 missing) | variable QDS step |
| PDF-027 Measured value and operating state | needs work | `_magnitude()`: missing value = 0.0; `_classify()` takes "only in REF" as DEENERGIZED | keep value quality apart (measured 0, out of service, de-energised, unrecorded, missing, invalid, not converged, unknown) | yes |

## Phase 4 – Assessment method

| Item | Status | Current state | Next step, acceptance | Native |
|---|---|---|---|---|
| PDF-001 Absolute and relative assessment | partial | statements A/B (architecture 7.7), n-0 against n-0' (QDS), n-1 against (n-1)' (`compare_n1()`); fixed background outages in the reference | an absolute assessment per state; comparisons n-0 ↔ n-1 and n-0' ↔ (n-1)' with a comparability check | – |
| PDF-003 Differentiated verdict | partial | classes OK … NOT_COMPARABLE exist; `assess_case()`/`judge_cases()` | separate the three levels; MARGIN_REDUCED apart. **Open decision:** admissibility despite existing n-1 violations – implement no release rule | – |
| PDF-004 Overload intensity | open | overload duration (`hours_beyond_limit()`, `violation_hours`) exists, no PP·h | `I_L` per element, episode, case, REF, difference; after PDF-026 | – |
| PDF-005 Voltage intensity | open | voltage band 0.9–1.1 p.u. | `I_U_low`, `I_U_high` apart in p.u.·h | – |
| PDF-006 Episode analysis | partial | `build_episodes()`: start/end by rows, duration, extreme with time and REF value, status; ends at a missing row | unique ID, coincident difference, intensity, result quality, counts; gap rule of PDF-026 | – |
| PDF-007 Margins | partial | `_reserve()` in the classification | minimum margin with time, largest worsening/improvement, newly critical equipment | – |
| PDF-008 Coincident worsening/relief | partial | `compare_element()`: `coincident_delta` = largest increase (voltage: magnitude), `maxima_difference` apart | also the largest coincident decrease with value pairs; judge voltage against the band | – |
| PDF-009 n-1 intensities | open | n-1 statistics per contingency/element/time (`level_statistics()`) | define the figures; a study time is not the duration of a real outage | – |

## Phase 5 – Modular report

| Item | Status | Current state | Next step, acceptance | Native |
|---|---|---|---|---|
| PDF-002 Network state matrix | open | – | table of the four states in the data contract, page in the designer | rendering |
| PDF-014 Summary | partial | `02_Overall.pg`, `overall_text()` | rebuild after PDF-001/003 | rendering |
| PDF-015 Detail chapters | partial | pages for lines, transformers, voltages, n-1, episodes, time, quality | after PDF-004 to PDF-012 | rendering |
| PDF-016 Technical evidence | partial | detail report without cuts (rule: no limits) | check mandatory fields per finding; top N with "shown / total" | – |
| PDF-017 Data contract | partial | `TABLES`, `REQUIRED_FIELDS`, `validate_payload()`, version 7.3 | per field type, unit, meaning, null semantics, origin, definition | – |
| PDF-028 Redundancy | open | three reports (main, detail, tables), two byte-identical dictionaries | inventory of shared pages and data sources | – |
| PDF-029 Central template | open | archived `MASTER_GRIDLENS_*.mrt` in `templates/archive/` | after PDF-044 (feasibility) | yes |
| PDF-030 Report profiles | open | – | chapter list per profile in the data contract | yes |
| PDF-031 Chapter configuration in the case manager | open | settings area *Report and run* exists | profile choice, saving, re-publication without recalculation (through *Evaluate kept run*) | GUI |
| PDF-032 Contents, page numbers | open | – | feasibility in the integrated Stimulsoft version | yes |
| PDF-033 Mandatory chapters | open | quality and method pages exist | mandatory whatever the profile | yes |
| PDF-034 Design standard | open | existing rules (fixed colours, no relations in charts) | write the standard down | yes |
| PDF-044 Native Stimulsoft tests | open | local check with Stimulsoft 2025.3.5 (`ui/stimulsoft_harness`) | small test report in PowerFactory | yes, native only |

## Phase 6 – Calculation optimisation

| Item | Status | Current state | Next step, acceptance | Native |
|---|---|---|---|---|
| PDF-019 n-1 calculations | partial | cases with the same fingerprint share one calculation; equal time sets share the n-1 reference (`references` in `calculate_n1_case()`); the shared reference is copied again per case as `…_N1` | union of reference times; avoid needless copies – only with proof of equal conditions | equal results |
| PDF-020 QDS calculations | partial | reuse of equal cases; QDS period from the first to after the last outage (`set_qds_span()`) | lead and lag, separate windows – only with proof of equivalence | yes |
| PDF-021 Parallel computation | partial | `enable_parallel_computation()` sets `iEnableParal` per run, restored and now in the protocol; probe `test_qds_parallel.py` | measure run time and equal results | yes, native only |
| PDF-022 Report publication | partial | `publish_report()` with progress messages; benchmark script exists; cells per table now in the manifest | benchmark in PowerFactory, find the bottleneck | yes |

## Phase 7 – Validation and acceptance

| Item | Status | Current state | Next step, acceptance | Native |
|---|---|---|---|---|
| PDF-024 Regression tests | partial | 842 tests without a desktop per runtime (tk and qt) plus 45 GUI tests, among them `test_classification.py`, `test_n1_core.py`, `test_reporting_core.py`, `synthetic_grid.py` | synthetic cases with computable targets for every phase 3/4 change | – |
| PDF-025 Native validation | open | probes in `powerfactory_tests/` | write the acceptance plan; mark every check "synthetic" or "run natively" | yes |

## Section 14 – Reusing kept results

Existing: re-evaluation of a kept run (`kept_runs()`, fingerprints
`plan_fingerprint()`/`reference_fingerprint()`), reuse within a run, the
engineer decides. New: `result_inventory.json` per run. Open: provenance with
model state, solver version, result variables and recording limits per result
object; telling "re-publication" apart from "changed assessment criteria".

## Open decisions

1. When an outage counts as technically admissible despite existing n-1
   violations (PDF-003). The code reports findings, no release.
2. Interval rule for missing time steps (PDF-026): proposal – a value stands
   for at most one step of the expected grid; the rest is "no value" and
   counts neither as a violation nor as safe.
3. `_magnitude()` = 0 for missing values (PDF-027): a change affects
   APPLIED/NO EFFECT and persistence; align with native switch states first.

## Changes in 8.4.0

- Run log files per run ID (architecture, section 12.1).
- Restore protocol for every changed value (architecture, section 4).
- Outcome per phase and overall; `RESTORE_FAILED` is never a success.
- `_format_setting_value()` prints whole numbers exactly (before: six digits,
  `20140501` → `2.01405e+07`, epoch times likewise).
- Nested time measurements are counted once.
