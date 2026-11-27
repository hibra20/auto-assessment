# Outage Assessment – calculation and evaluation, and how Outage Assessment saves time

How Outage Assessment calculates and evaluates, which hours each step covers, where
the filters act, and every measure that saves calculation or evaluation time.
German version:
[`docs/de/BERECHNUNG_UND_AUSWERTUNG.md`](de/BERECHNUNG_UND_AUSWERTUNG.md); both
are maintained together. How Outage Assessment talks to PowerFactory is described in
[`POWERFACTORY.md`](POWERFACTORY.md).

---

## 1. Two phases: calculate everything, then evaluate

```mermaid
flowchart LR
    subgraph P1["Phase 1 · calculation (PowerFactory)"]
        R["REF: QDS<br/>first to last outage"] --> C["every case: QDS<br/>same period"]
        C --> N["n-1 and (n-1)':<br/>only the hours inside<br/>the outage windows"]
    end
    subgraph K["kept in the study case"]
        E1["OA_&lt;stamp&gt;_REF"]
        E2["OA_&lt;stamp&gt;_&lt;case&gt;"]
        E3["OA_&lt;stamp&gt;_&lt;case&gt;_N1 / _N1P"]
    end
    subgraph P2["Phase 2 · evaluation (Python)"]
        V["read, compare with REF,<br/>classify, build report"]
    end
    R --> E1
    C --> E2
    N --> E3
    E1 & E2 & E3 --> V
    K -. "re-evaluate later,<br/>no calculation" .-> V
```

1. **Phase 1** runs every calculation and keeps each result as its own object
   in the study case. Nothing is read in between.
2. **Restore**: every value Outage Assessment wrote is put back and verified.
3. **Phase 2** reads the kept objects and evaluates them.

Because the results are kept, phase 2 can run again at any time **without
phase 1**: the case manager's *Results* choice lists the kept runs. **The
engineer alone decides** whether to calculate again or to re-evaluate a kept
run; Outage Assessment never switches on its own.

---

## 2. Which hours are calculated and evaluated

Example: hourly QDS, *QDS period* = *first to last planned outage* (the
default). Case C1 holds two planned outages, FS1 in calendar week 10 and FS2 in
calendar week 40; the ComStatsim itself is set to one year.

```mermaid
gantt
    title Hours calculated and evaluated for case C1 (example)
    dateFormat YYYY-MM-DD
    axisFormat %b
    section Planned outages
    FS1 window                         :crit, fs1, 2026-03-02, 5d
    FS2 window                         :crit, fs2, 2026-09-28, 5d
    section QDS (phase 1)
    REF, every hour of the outage span :ref, 2026-03-02, 2026-10-03
    C1, every hour of the outage span  :c1, 2026-03-02, 2026-10-03
    section n-1 and (n-1)' (phase 1)
    n-1 and (n-1)' sweep, one period   :n1, 2026-03-02, 2026-10-03
    section Evaluation (phase 2)
    n-0 inside the windows             :active, e1, 2026-03-02, 5d
    n-0 inside the windows             :active, e2, 2026-09-28, 5d
    n-1 inside the windows             :active, e3, 2026-03-02, 5d
    n-1 inside the windows             :active, e4, 2026-09-28, 5d
```

| Step | Hours | Why |
|---|---|---|
| QDS, REF and every case | **every hour from the first to one step after the last outage of the calculated cases** | Outage Assessment sets this period for the run (`calcPeriod` 4); PowerFactory applies each outage in its own window during one QDS and cannot skip hours. With *as set in ComStatsim*: every hour of the configured period |
| n-1 and (n-1)' | **only the QDS steps from the first to the last window hour of the case** | `calcPeriod = 4` with `startTime`/`endTime`; every step outside the windows would only repeat REF |
| evaluation n-0 | the window hours, plus every hour outside in which the case differs from REF (spill-over) | outside the windows case and REF should be equal |
| evaluation n-1 | only the window hours | the steps between windows that lie apart are calculated but not assessed |

**Known limit:** windows far apart (as FS1 and FS2 above) make the n-1 period
long: every hour in between is calculated. A period longer than *n-1 study
times, at most* (Settings) is refused with a message. Splitting such a case, or
one sweep per window, avoids this.

---

## 3. Measures that save time

| Measure | What it saves | Where | Status |
|---|---|---|---|
| **Re-evaluate a kept run** | the whole phase 1: no QDS, no n-1 | *Results* in the case manager, `kept_runs` | used |
| **QDS period from the planned outages** | every QDS step before the first and after the last outage of the cases (one step after is kept) (in the example above: January, February, October to December) | `outage_span`, `set_qds_span` | used, not yet run in PowerFactory |
| **Identical cases calculated once** | one QDS and one n-1 per distinct set of outages and windows; the others are `REUSED` | `plan_fingerprint` | used |
| **Shared n-1 reference** | the n-1 sweep is calculated once per set of study times and shared by every case with the same hours | `references` in `calculate_n1_case` | used |
| **n-1 only inside the windows** | instead of every hour of the period, only the window hours (first run: 2 of 8784) | `n1_study_times`, `sweep_period` | verified 24 Oct 2026 |
| **One column per call** | `GetColumnValues` reads a whole column instead of one call per value | `read_column` | used |
| **Report filter before reading** | series of grids outside the report filter are not read at all | `collect_series` | used |
| **Comparison only where needed** | the window hours and the hours where case and REF differ, not every hour | `compare_case` | used |
| **Stop after the first run** | if the first kept result records no loading or voltage, no further run is started | `check_recording` | verified 24 Oct 2026 |
| **Plot points** | time plots use at most *Plot points* points per series | `MAX_PLOT_POINTS` setting | used |
| **n-1 filters** | only contingencies inside the n-1 grids and outaging a selected element are calculated | `excluded_contingencies` | used |

The run summary at the end of every log shows the time per service and the
number of calculations, so the effect of each measure can be read off a run.

---

## 4. Calculation in detail

1. **REF**: R0 (`iopt_maint = 0`, no planned outage) or Rfix (`iopt_maint = 1`,
   only the fixed outages).
2. **Every case**: `iopt_maint = 1`; the case's outages and the fixed ones have
   `outserv = 0`, every other planned outage `outserv = 1`. One QDS over the
   period of the run: by default from the first to one QDS step after the last
   planned outage of the calculated cases (REF the same). Right after it Outage Assessment copies the result object PowerFactory wrote
   into as `OA_<stamp>_<case>`.
3. **n-1**: per case one sweep with `isPlannedOutages = 0` (or only the fixed
   outages), over the period from the first to the last window hour.
4. **(n-1)'**: the same period with the case's outages applied.
5. The n-1 results are kept as `…_N1` and `…_N1P`; their description holds the
   n-1 filters they were calculated with.

## 5. Evaluation in detail

1. Read the kept QDS results; the report filter decides which series are read.
2. Compare every case with REF **at the same time step**: the window hours and
   every hour where they differ; classify each step (`NEW`, `WORSENED`, …).
3. Check that every outage took effect (`APPLIED`, `NO EFFECT`, …) and whether
   it stays in effect after its window.
4. Read the kept n-1 results, leave out the contingencies outside the current
   n-1 filters, classify (n-1)' against n-1 per study time and contingency.
5. Build the report tables (and publish them below an `IntReport`).

---

## 6. Where the filters act

| Filter (Settings → Network scope) | Calculation | Evaluation | Re-evaluation of a kept run |
|---|---|---|---|
| **Report filter: assessed equipment, grids** | no effect: PowerFactory calculates the whole network | only lines, transformers and terminals of these grids are assessed (n-0 and the elements watched in n-1) | applies in full |
| **n-1 filter: grids of the outaged equipment** | one contingency is defined per line, branch, transformer, reactor, compensation, FACTS element, generator and load in these grids; none outside | – | narrows: contingencies now outside are left out of the evaluation |
| *(no filter on the QDS)* | the QDS always calculates the whole network | | |

In a re-evaluation the n-1 filters can only **narrow**: a contingency that was
"Not analysed" at the calculation has no result, and only a new calculation
adds it. The log names the filters the kept run was calculated with and the
contingencies the current filters leave out; the case manager's preview says
what applies for the chosen *Results*.

---

## 7. Re-evaluating in practice

1. Open the case manager.
2. *Results*: choose the kept run (`OA_<stamp>_…`), or *Calculate now*.
3. Change the report filter, limits or thresholds as needed; change the n-1
   filters to narrow the evaluation.
4. *Start calculation*: with a kept run, PowerFactory calculates nothing.

The report states that it is a re-evaluation of the kept run; the result
objects are the same as before.

---

## 8. Open question: evaluating in the template with SQL

Stimulsoft reads the report database (SQLite) and could compare and evaluate
with SQL in the template. For that, the QDS time series would have to be in the
report database: Python still reads them from PowerFactory (Stimulsoft cannot
read `ElmRes`) and would then write every value with `IntReport.SetValue`, one
call per cell. One year hourly with 450 series, REF and five cases are about
24 million calls; today Outage Assessment writes a few thousand result cells.

Whether that is acceptable depends on how fast `SetValue` is in PowerFactory,
which has not been measured. `powerfactory_tests/benchmark_report_writes.py` measures it: it runs
below a **separate** IntReport whose name contains "probe" (its `Reset()`
clears that report), writes numbers, integers and texts in growing stages and a
narrow long-format table, and prints cells per second and estimates for the
cases above. The decision follows from its numbers.

## 9. Figures of the MASTER_GRIDLENS template (contract 7.4)

Every figure comes from the values the evaluation reads anyway; there is no
additional PowerFactory calculation.

**Overload intensity** of a line or transformer:
`I_L = Σ max(0, L(t) − L_limit) · Δt` in percentage points × hours (PP·h).
105 % for one hour against 100 % gives 5 PP·h, 120 % for 20 hours 400 PP·h. A
priority figure, not a thermal model.

**Voltage violation intensity** of a node, kept apart:
`I_U,low = Σ max(0, U_min − U(t)) · Δt` and
`I_U,high = Σ max(0, U(t) − U_max) · Δt` in p.u. × hours. Under- and
overvoltage are never added.

`Δt` is the same step duration as for the hours over the limit (`row_steps`).
The nominal step of a result axis is its most frequent spacing (when at least
half of the spacings have it; a QDS has a fixed grid). A row stands for the time
to the next row, but a spacing of 1.5 nominal steps or more means time steps
without a result: the row before such a gap stands only for one nominal step,
and the missing time belongs to no row. A value is never carried over a gap.
The last row stands for one nominal step. A step without a value adds nothing.
A gap in the time grid and a step without a value both end an episode.

**Missing results.** A value without a result is no value, never zero: it is
no evidence of a switched-off branch (effect check, persistence), it adds no
duration or intensity, and an unknown REF value proves no worsening (an
intensity or margin against it reads "not comparable", a negative margin is
not "newly negative"). The coverage table counts per QDS result the expected
time steps (its nominal grid from the first to the last row), the present ones
and those with a converged load flow. A state without a violation but with
missing time steps, non-converged load flows or n-1 cells FAILED, NOT EVALUATED
or NOT COMPARABLE reads INCOMPLETE, the (n-1)' verdict "NOT CONCLUSIVE:
INCOMPLETE RESULTS"; NEW or WORSENED findings stay certain also with gaps.

**Margins**: thermal `limit − highest loading` (%-points), voltage
`lowest voltage − U_min` and `U_max − highest voltage` (p.u.). Listed are
margins from the warning threshold of loading on, or closer than 0.02 p.u. to
the band, in REF or the case; every case row says how many of how many assessed
elements are listed. The change is the difference of the two minima and need
not lie at the same time step. *Newly negative*: below zero in the case, not in
REF.

**Network state matrix**: n-0 (reference network with the fixed background
outages), n-0' (with the planned outages of the case), n-1 and (n-1)'
(contingency analysis of both). Each state is assessed on its own against the
limits. Across: what the planned outage changes (n-0 → n-0' per element, n-1 →
(n-1)' per finding). Down: n-0 and n-1 only side by side, because n-1 looks at
the study times in the windows and n-0 at the whole period, and with
PowerFactory ratings other thermal limits apply. An improvement is not a safe
state; new and improved violations of a case both stay visible. When an outage
is admissible despite existing n-1 violations is not decided by the tool; the
report gives findings, no release.

**Effectiveness of a planned outage**: from the loading of its components in
its window (APPLIED, EFFECT SEEN, NO EFFECT, NOT CHECKABLE) and what remains
after it. The evidence is indirect; no switching state is read.

## 10. Convergence, comparisons and the technical verdict

**Convergence** is read from PowerFactory's flag `b:noconv` of the QDS alone, never from the values. A step with
the flag not 0 did not converge; a step whose flag has no value, and every step of a result without the flag, has
an unknown convergence. Both are left out of the assessment and make the result incomplete. A step reported as
converged where no line or transformer has a value is no non-convergence: its values stay "no value", the step is
counted as "converged without any branch value" and the result is incomplete there. The log, the quality checks
and the coverage table name the three kinds apart. (n-1): a contingency without a result row is FAILED; a
convergence flag of the contingency analysis is not read yet.

**Four states, four directions.** Each state (n-0, n-0', n-1, (n-1)') is assessed on its own against the limits.
Horizontal: n-0 -> n-0' and n-1 -> (n-1)' compare the same time step, element, criterion (and for n-1 contingency
and phase); the coincident change is the change, the difference of two maxima at other times is printed apart.
Vertical: n-0 -> n-1 and n-0' -> (n-1)' (`vertical_comparison`) count only study times that are a QDS time step
with a usable result, only elements both record, and only criteria with the same limits (`vertical_criteria`):
voltage while the n-1 voltage limit tolerance is 0; loading only with a global n-1 assessment limit equal to both
n-0 limits and a tolerance of 0. With "use PowerFactory limits" n-1 refers to a rating whose post-fault definition
is not verified, so loading reads "not comparable". Counted are distinct elements critical only with a
contingency, and critical already without one.

**Technical verdict per case** (`technical_verdict`, `VERDICT_RULES_VERSION` 1.0), in this order and without
offsetting one element against another:

| Verdict | When |
|---|---|
| NOT ADMISSIBLE | a NEW or WORSENED finding in n-0' or (n-1)' (EXCEEDED without a REF value counts as NEW); certain also with gaps |
| NOT CONCLUSIVE | incomplete or not comparable results: n-0' coverage below 100 % or unusable steps in the windows, n-1 incomplete (study times, failed or missing runs, cells FAILED, NOT EVALUATED, NOT COMPARABLE), a requested calculation without result, no REF; or a planned outage without effect in the results |
| CONDITIONALLY ADMISSIBLE | violations that remain PRE-EXISTING or IMPROVED, nodes the case de-energises (the supply interruption has to be intended), a planned outage whose effect cannot be checked |
| TECHNICALLY ADMISSIBLE | none of the above in the assessed states (OK, RESOLVED) |

**n-1 intensity** (`n1_intensity_text`), for n-1 and (n-1)' apart: per element and criterion the largest
violation over every contingency at a study time, times the duration that study time stands for (`row_steps` of the
requested study times), summed; loading in PP·h, voltage low and voltage high apart in p.u.·h. A cell without a
value adds nothing, so with missing cells the figure is called a lower bound; a single study time has no duration.

**Outside the windows.** (n-1)' is calculated at the study times inside the outage windows. Where n-0' shows the case
differing from REF outside them (spill-over) or an outage lasting after its window, the contingency security of
those hours is not assessed: the technical verdict names it as a condition.

The reasons name every negative, open and conditional point, not only the deciding one; the scope names the
assessed states. The tolerances are the settings of the run. No verdict is an operational release.
