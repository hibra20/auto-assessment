# Changelog

Versions of the publisher (`PUBLISHER_VERSION` in `outage-assessment/outage_assessment/version.py`). Template and data
contract versions are named where they change.

## Unreleased

## 9.3.26

- PowerFactory 2026 keeps the study time as text. With expansion stages that take effect in the period, n-1 sets it as text
  there; a number could be refused, and the run stopped with "the study time could not be set to ...".

## 9.3.25

- Equipment a planning case switches off for part of the time is assessed again while it is back in service during another
  planned outage of the case, in (n-0)' and in (n-1)'. Until now it counted as switched off for the whole case, so an
  overload there went unnoticed. Cases with one planned outage are unchanged.
- Flow estimate: the worst study time is chosen by the lines and transformers in the report grids only. An overloaded line
  outside them could take the choice, and the worst study time of the assessed ones was not calculated.
- Full AC writes the AC method into the contingency analysis. A kept analysis someone had switched to DC was calculated in DC.
- DC screening: an absolute limit raised for one block of study times or for n-1 is lowered again where the base case does
  not need it (one more run). A result with a raised limit counts as incomplete, because violations below it that change
  by less than 5 may be missing. The limit is raised three times at most, then the run is calculated in full AC.
- "Not assessed" names a contingency that did not converge as such, with the side, instead of "switched off or cut off".
- At the time step at which a planned outage ends PowerFactory can still keep its equipment off. The contingency of this
  equipment is "not applicable" there, no longer "failed", and the n-0 page of the checks says so as a note, not as a warning
  that windows might be shifted.
- Runs without n-0: equipment without a value after every contingency at one study time, but with values at others, counts
  as not in operation then instead of "not evaluated" (Full AC). The checks no longer warn about missing n-0 results.
- A long n-1 evaluation says every 30 seconds how many study times are done.
- Before n-1 is calculated with Full AC or DC screening, a warning says when comparing its results may need more memory than
  is free. The calculation goes on.
- A contingency analysis in which PowerFactory refused an element is used again by the next run; it was created anew each time.
- A load flow method the contingency analysis does not show is a warning; n-1 is calculated with the method set there.
- PDF: study, model and run were missing in the page header after a chapter without a "no data" note. The header has a
  table of its own, `ScriptedReportHeader` (template 7.7.0, contract 7.7): load the dictionary and pages 01 to 12 again together
  with this version of the package.

## 9.3.24

- "Export to dashboard" in step 3 of the case manager works: after the calculation every n-0/(n-0)' and n-1/(n-1)' result goes
  into the database of the Grid Analysis dashboard, together with the active power, reactive power and current of branches, loads and
  generators, which are recorded only for this. The choice is saved with the cases. An export that fails is a warning; the
  reports do not depend on it.
- "Database" below it chooses the file: an existing one, to which the run is added as a new study, or a new one. The window
  says which of the two it is, how many studies the file holds, and whether a kept run is already in it. Empty: the database
  the dashboard is set up with. "Folder of the dashboard" is needed only when the dashboard is not beside this repository.
  A place that cannot be used is reported before the calculation.
- No folder of a particular computer is written into the programs any more. The start script and the HTML reports used
  `C:\LocalData\Outage-Assessments`; the default is now `Outage-Assessments` in the user folder. An installation that exists
  stays where it is, and its reports stay beside it, as long as PowerFactory starts the script from its `source` folder. A
  new copy of the start script placed elsewhere installs into the user folder, unless `INSTALL_FOLDER` names another one.
- `execute_outage_assessment(app, consumer)` ends after the calculation and hands the native results to `consumer`; the
  dashboard starts its calculations this way.
- Warnings raised while a consumer reads the results appear in the list of warnings at the end of the log.

## 9.3.23

- HTML report: every table whose rows belong to equipment has a grid filter that compares exactly, so "Xy" no longer brings
  "Xys" along; the contingency matrix has it too. A row belongs to the grid of its element, else to the grids of its
  contingency or planned outage. Lists that show only their first rows are searched completely once a grid is chosen.
- HTML report: "=Xy" in a search field or text filter finds exactly Xy; without "=" the text is contained as before.
- The case manager opens without reading the contingencies; "Count now" in step 2 reads them on request. Folders, variations
  and expansion stages are read in one pass instead of two, and grids are no longer looked for in the folders of the
  variations and diagrams. The log gives the seconds of each reading step.
- The network variations open in a window of their own: a time axis that can be scaled and moved, adjustable row height, and
  the names of the expansion stages.

## 9.3.22

- The case manager draws a time axis beside the network variations: when each one is in force, its expansion stages and the
  planned outages, for the outage period or for all stages. The folders and tick boxes stay.
- A folder of network variations keeps its tick box when it also holds a variation that is not active in the study case.

## 9.3.21

## 9.3.20

- Everything runs inside PowerFactory by default: the n-1 comparison and the HTML report start no Python process of their
  own, and no setup runs in the background. Missing packages are still installed once with pip. `EXTERNAL_PROCESSES = True`
  in `outage_assessment/config.py` brings the processes beside PowerFactory back; large n-1 studies are evaluated much
  faster that way.
- Before the case manager opens, network variations, grids and planned outages are looked up in the project folders only. The search
  through the whole project could block PowerFactory for a long time. The log names each step before it starts.
- Parallel QDS: PowerFactory chooses the number of processes. Package size and minimum points in time in `ComStatsim` are
  lowered for the run when they would leave processes without work, and put back afterwards. The log names processes, time
  steps and, for both settings, the value of the run and the value before.
- The case manager shows the network variations in their folders, whatever kind of folder PowerFactory uses.
- `main_qt.py` 8.15.4 has the same parallel settings, search and log lines, and its own `EXTERNAL_PROCESSES` switch: the n-1
  comparison runs inside PowerFactory by default. The results are unchanged.
- n-1: a contingency analysis that fails at single study times is no longer taken for a complete one. PowerFactory can
  report such a failure only in its output window, without an error code. A DC screening is then repeated with a higher
  absolute limit or in full AC. What still has no result is named in the log and the report, the case counts as
  incomplete, and the run ends with INCOMPLETE instead of COMPLETE. A side without any result is not evaluated.
- New `powerfactory_tests/compare_versions.py`: calculates the saved cases with `main_qt.py` and the package in turn, with
  the same settings, and reports whether results and run times differ.

## 9.3.19

## 9.3.18

- n-1 results: PowerFactory hands the values to the second Python process as whole columns instead of one by one. The
  results are the same; reading is faster and both programs need far less memory. The columns of a sweep are searched
  once and checked at every study time instead of searched again.

## 9.3.17

- Case manager: the check box of a selected planned outage ticks or unticks all selected ones and keeps the
  selection. The buttons say how many outages they add or remove.

## 9.3.16

- The script file of the ComPython can be the start script inside the downloaded code: it updates that code and itself,
  with the address the code was downloaded from. Nothing has to be copied into PowerFactory any more. A new start script
  takes effect from the start after the one that fetched it.

## 9.3.15

## 9.3.14

- The background Python setup no longer stays behind: a successful run waits for it, a cancelled or failed run stops it
  with the programs it started. NumPy, SciPy or PyQt already loaded from the environment stay locked until PowerFactory
  is closed.
- The start script installs into C:\LocalData\Outage-Assessments, the folder of the HTML reports. The copy of the script
  in PowerFactory has to be replaced; the old C:\LocalData\OutageAssessment can then be deleted.

## 9.3.13

- HTML report: the (n-0)' bottleneck of an outage state is the episode with the highest peak loading, as its explanation
  says. It was the one with the largest change against the reference.
- Cleanup without a change of behaviour: unused function and style rules removed, duplicated code joined.

## 9.3.12

- A PyQt folder left behind by an uninstall (no module 'PyQt5.QtCore') counts as not installed: PyQt6 is installed
  instead of the run stopping with 'could not be loaded'.

## 9.3.11

- Missing PyQt is installed by the tool itself into the Python PowerFactory runs on (PyQt6 6.12.1, for the user when
  that Python is write-protected). The run waits for it. If the installation fails, the copy in the environment of the
  tool is used; without one the run stops. Only inside PowerFactory.

## 9.3.10

- Without PyQt the run stops with an error and calculates nothing. Before, it calculated the saved cases, or one case per
  planned outage, after only a warning. CASE_SOURCE 'saved' and 'per_outage' still run without the window.

## 9.3.9

## 9.3.8

- HTML report, Assessment Overview: restrictions, result and the comparison of the cases come before the key figures and
  pictures. The comparison shows per criterion which case is furthest out and how deep each case was calculated, and
  warns when the depth differs. Tiles 'highest |LODF|' and 'most critical case' removed; 'Findings per case' and
  'Reference network in brief' stay on their own tabs.
- HTML report: new 'bottleneck' of an outage state (element, further outage, time, size, value without the outages,
  duration, gaps): per state on Planning Cases, the worst per case on the overview.
- HTML report: the n-0 and n-1 analyses start with the result per case and the worst findings; the calculation picture
  follows the diagrams. The deeper tabs stand apart in the tab bar.
- HTML report: the network state matrix never says 'within limits' for an incomplete state and shows the count at the
  same time beside its set differences.
- Contingency matrix: topology and n-1 views know which equipment a contingency switches off; where the recording limits
  do not prove a limit, empty cells show '?' instead of OK and no contingency counts as 'not critical'.
- The n-1 reference is incomplete only for results the reference lacks, not for gaps of a planning case.
- Check 'Evaluated cases' says 'finished' instead of 'converged' and names calculations with non-converged time steps.
- The reference completeness, the register state and the check message also reach the PowerFactory report. Template and
  data contract unchanged.

## 9.3.7

- New n-1/(n-1)' method 'DC time series' (estimate only): no contingency is calculated in AC. Per topology a matrix of
  distribution factors is applied to the n-0/(n-0)' flows of every study time, after every outage it can estimate. Per
  line and transformer: highest loading, when and after which outage, study times beyond the limit; (n-1)' against n-1
  at the same study time, outage and element (new, worsened, resolved, pre-existing). Outages without estimate are listed
  as not evaluated.
- The estimates are named 'estimated (DC)', stand in the log and the HTML report and enter no AC finding; the
  PowerFactory report says that n-1 was only estimated. A DC time series that fails is reported as not evaluated, full
  AC is not calculated in its place.
- 'How n-1/(n-1)' is calculated' has a tab for it. Template and data contract unchanged.

## 9.3.6

## 9.3.5

- HTML report, Assessment Overview: 'Key figures' (assessment, cases with overload, equipment beyond its loading limit,
  longest overload, highest loading, largest change, highest |LODF|, most critical case) for all cases or one, in the
  time series or after a contingency. The LODF is known only with the flow estimate.
- HTML report: 'Network state matrix' of a case, n-0 to (n-0)' to (n-1)', with the elements beyond a limit in each state
  and what each step adds and removes. On Assessment Overview and Planning Cases.
- HTML report: the (n-1)' analysis starts with one flowchart of how n-1 and (n-1)' were calculated: a column for the
  reference and one per planning case, per topology its study times, its method and the study times calculated in AC,
  with the figures of the run. With the flow estimate every study time taken shows the numbers of its estimate (P_k,
  LODF, P_j, estimated loading). The button 'How it was calculated' at the head of the page leads to it.
- Flowchart and method window show where the topologies of a column come from: the switched-off equipment (outage
  windows) and the expansion stages over the study times, with the topology band below.
- HTML report: the separate screening card and the study times table below the contingency matrix are gone; the
  flowchart holds both.
- HTML report: what belongs to a planning case is named (n-0)' and (n-1)'; n-0 and n-1 are the reference.
- Case manager, window 'How n-1/(n-1)' is calculated': one flowchart per method (Full AC, DC screening, Flow estimate)
  with the reference and two planning cases side by side, one tab each; it opens on the chosen method. No calculation
  changes.

## 9.3.4

- Coverage: equipment that is not in operation counts as not applicable at every study time, whether it was calculated,
  left out by a screening or lost. With the DC screening the register left those study times out of 'not applicable',
  and at a study time without a result they counted as missing. Planned outages handed over without the outages of each
  side count inside their own windows only.
- The n-1 reference has a balance of its own (HTML report, Calculation Quality and Reference Network).
- A simulation with single time steps that did not converge is 'PARTLY CONVERGED', no longer 'CONVERGED'.
- HTML report, contingency matrix: the study times stand right above the matrix and a click on a topology restricts it;
  the screening follows below. Gaps are counted per contingency and element, also beside a finding ('?'); an element is
  not judged after its own outage.
- HTML report: the bar with the selection tells filters from the way the reader came and names an outage state as the
  report does, not by its internal number. Sections not restricted to the chosen state say so. Violation periods and
  single findings are filtered by exactly the chosen contingency.
- HTML report: an element opened from a finding marks its time and says whether the curve is n-0 or n-1.
- HTML report: 'Largest change by the outages' sorts by the largest deterioration at one time and shows that time;
  thermal and voltage reserves are two lists.
- HTML report: findings of an outage state are no longer stored twice; the page says how many contingencies and findings
  of the state, or of the chosen contingency, it shows.
- HTML report, new order: Assessment Overview, Planning Cases, Reference Network, n-0 Analysis, n-1 Analysis,
  Distributions, Time of day, Detailed Analysis, Calculation Quality. A planning case is read in one place; the selection stays across the tabs. The
  screening now follows the n-1 results. What moved where: [docs/html-bericht-aufbau.md](docs/html-bericht-aufbau.md).
  No calculation changed.
- HTML report: on every tab the charts come first and are open; "Distributions" and "Time of day" are tabs again.
- HTML report: table columns no longer cut short names, limits and time stamps.
- A contingency with an element that has no usable value at a study time (unreadable cell, cut off, or beyond the limit
  without a reference) is "incomplete" in the register and shows "?" for that element in the matrix. Before, it counted
  as examined and the cell read as OK.
- Faster evaluation of n-1 results and a faster HTML report (long tables are built when opened, the time axis is
  drawn once); results unchanged by this. Measured on synthetic data with `performance/report_benchmark.py`, not in
  PowerFactory.
- HTML report: the screening opens the n-1/(n-1)' page. It explains the method of the case in steps and draws study times
  against contingencies, with the topologies above and the selected study times marked.
- An element without a value in the reference is NOT COMPARABLE (before: EXCEEDED). It no longer counts as new or as
  a caused violation; beyond its limit it makes the case INCOMPLETE, never "NO LIMIT EXCEEDED".
- Output window at the level 'standard': four steps (Setup, Calculation, Evaluation, Result), a counted start and end
  line per simulation, the result at the end and every warning once below it. Settings, internal names and the time
  tables show from 'detailed' on. Errors and the failure report are unchanged.
- n-1/(n-1)', method 'Flow estimate': per topology only the study time with the highest estimated loading is calculated
  in AC, with every contingency (before: every study time with the contingencies near a limit). A contingency that does
  not converge there is calculated at the next-highest study time, at most three. The other study times are shown as
  screened out, not as missing and not as free of violations; violation durations and their voltages are unknown. Not
  verified in PowerFactory.
- HTML report, flow estimate: per topology every study time with its rank, which ones were selected and why, and the
  outages calculated there.
- Coverage is counted as one balance: every contingency and study time is evaluated, not compared, failed, missing,
  screened out or not applicable. The new column 'Screened out' needs the pages or the `.mrt` imported again.
- A case whose n-1 was only partly calculated says 'SCREENED – SELECTED AC', a verdict without findings 'IN SELECTED'.
- Violations smaller than the shown precision read '< 0.1 pp' instead of '0.0 pp'; time steps, contingencies and values
  are counted apart; the reference value at the same time step stands beside the highest reference value.
- A violation beyond a limit where the reference has no value is listed as before and now makes the case overview
  'INCOMPLETE' with the reason 'not comparable'.
- HTML report, outage states: highest and lowest values of (n-0)' and (n-1)', completeness of time series and
  contingencies apart, comparability, screening, and in the window of a row the affected elements with a link to each.
- HTML report: an improved violation is shown as 'IMPROVED, STILL EXCEEDED' and never green; an engineering summary per
  case that prepares a decision and gives no release; 'Assessment basis' with versions, limits, tolerances, screening
  thresholds and what was not determined.
- HTML report: elements after a contingency with the number of critical contingencies and study times and the worst
  findings as columns to sort by; affected elements, events, episodes and critical time steps beside the durations;
  whether a reserve only warns or violates; on which side the DC screening calculated a contingency and which side
  selected a study time of the flow estimate.
- New setting 'Warning reserve, voltage' (0.01 p.u., before fixed): a node this close to its band is a warning in the
  reserves, no violation.

## 9.3.3

- Network variations: the tool no longer activates or deactivates them (9.3.2 did for an unticked one). Unticking now
  only means that the variation gets no network state of its own: no study time is set to read the network and its LODF
  for it, and it is not shown in the timelines. PowerFactory keeps applying its active variations in every calculation.

## 9.3.2

- Network variations beside the planned outages: a violet bar in the case timeline, the cause of every change in
  'Network states', and a lane per case in the HTML report.
- HTML report: refined type, spacing and depth with unchanged colours. Status labels are no longer cut off and words in
  narrow columns are no longer broken in the middle.

## 9.3.1

## 9.3.0

- Network variations: an expansion stage of an active variation that takes effect during the period is now taken into
  account. The n-1 contingencies cover the equipment of every network state, the flow estimate reads the network at a
  study time of each state, the HTML report names the stages per topology and the model quality table names them in the
  PDF and HTML. Before, only the preview bar of the case manager read them. Not verified in PowerFactory.
- 'Assess voltages' off: no node voltage is selected for recording, read or counted in the size check. 'Re-evaluate'
  of such a run cannot add voltages; it reports them as not recorded and the assessment as incomplete. The model
  quality table says 'not assessed' instead of warning that no node was evaluated.
- HTML report, page n-1/(n-1)': 'Screening by topology' shows the topologies over the study times and, per topology,
  the way from the study times over estimate and AC calculation to the findings. With the flow estimate it also shows
  how many picked pairs were beyond a loading limit and which pairs beyond it were not picked.
- HTML report: the contingency matrix can be shown per topology and has the n-1 side of compared cases.
- HTML report: the columns of every table can be dragged wider or narrower.

## 9.2.1

## 9.2.0

Data contract and template version 7.6: import the pages or `MASTER_OUTAGE_ASSESSMENT_TABLES.mrt` again.

- The assessment separates three statements per case and level: limits kept, effect of the planned outages against the
  reference at the same time step, and completeness. The reference is assessed for n-0 and n-1.
- Values at both maxima with the other side at the same time step, and both differences.
- New tables: outage states, violation durations, reserves, contingency register with a result per contingency. n-1
  element findings list every class observed. Coverage counts evaluated against applicable values.
- The PDF has these as additional sections on the existing pages.
- HTML report: overall assessment first, difference curve per element, contingency matrix, totals counted before long
  lists are cut, shortened lists and CSV files are marked, every table explains its calculation.
- HTML report, flow estimate: per topology which outage was picked at which study time and because of which line or
  transformer.
- Method limits (screening, post-fault limits, rating, islanding, remedial actions) are named as quality checks.
- The start script says when Git is missing, also for an update.

## 9.1.11

- HTML report, page n-1/(n-1)': the study times calculated, grouped by topology (equipment switched off), with the number
  of contingencies per study time and, with the flow estimate, how many it found critical. A row opens days and hours.
- HTML report: the Overview shows the convergence of n-0 and (n-0)' as one small heatmap per run. A click opens every
  day and hour and lists the time steps without a usable result.

## 9.1.10

- HTML report: the Overview starts with what was calculated (every case with all of its planned outages as timeline and
  list, the limits applied) and one overall result per case from (n-0)′, n-1 and data quality. Tables come before charts, every table
  can be filtered column by column, every section can be folded, and the charts start folded.
  Explanations open in a window with a blurred background instead of standing on the page.
- HTML report: 'not calculated', 'not evaluated' and 'nothing found' are separate messages; a loading above the warning
  threshold is marked apart from a violation; contingencies and elements are ranked by their worst overload instead of
  the number of findings. 'Episodes' are now called violation periods.
- The quality check 'Planned outages' no longer reports a negative number of outages that were not calculated, and it is
  no PASS when an outage belongs only to a case that was not calculated.
- HTML report for large networks: per kind of element only the 200 most critical have their own values and course, long
  lists carry their worst rows and say so; distributions and the overall result still cover everything. The PDF and the
  result objects stay complete.
- The settings table says that PowerFactory's post-fault voltage limits are not read and which band applies instead.
- HTML report: charts are never drawn larger than they were laid out, so their text has the size of the page's text. The
  page 'Planned outages' is gone; its timeline and list are on the Overview.
- HTML report: elements that n-1 could not fully assess are named under the data quality of the case.

## 9.1.9

- Step 3 shows 'Export to dashboard', still without a function and greyed out.

## 9.1.8

- HTML report: without a chosen folder it goes to `C:\LocalData\Outage-Assessments\<study>` instead of the desktop.

- The start script puts the code and its Python environment into `C:\LocalData\OutageAssessment`.

## 9.1.7

- CSV export of the HTML report: a name such as `+1+…` is no longer read by Excel as a formula.
- The start script installs fixed versions of PyQt6, NumPy and SciPy.

## 9.1.6

## 9.1.5

## 9.1.4

- The start script updates the downloaded code on every start. `setup_outage_assessment.py` and its `.ini` are removed.

## 9.1.3

- One `ComPython` gets Outage Assessment from Git and starts a background process to set up a per-user venv. The
  case manager opens as soon as Qt is available. The process finishes installing NumPy and SciPy alongside it.
  The HTML report and the n-1 worker reuse the venv once it is ready.

## 9.1.2

- HTML report: new tab 'Time of day'. By part of the day, weekday and weekend or month, reference beside case: share of
  the time with a violation, affected elements, highest and typical value; the course over the 24 hours of a day; which
  element is affected when.
- HTML report: the heat maps by hour and day and of contingency against element are removed.
- HTML report: where the Python of PowerFactory has numpy, the values are counted into their classes with it. Without
  numpy as before; both give the same report.

## 9.1.1

- HTML report: the heat map with one row per element over time is removed; on a large network it was unreadable.
- HTML report: the distributions are built about twice as fast during the run (measured outside PowerFactory, invented
  network of 3000 elements over a year in steps of one hour: 7.8 s to 3.8 s per calculation). The results are the same.

## 9.1.0

- Study name in step 1. It names the HTML report and the kept result objects, `OA_<date-time>_<study>_<case>`, shortened to
  the 40 characters PowerFactory keeps; the description of the object has it in full. The list of kept runs shows it. Runs
  kept without a study name are still found.
- The HTML report is saved in a folder chosen in step 3, by default on the desktop. A folder that cannot be used at the end
  of the run is replaced by the desktop, with a warning. The log of its program stays in `~/OutageAssessment/reports`.
- HTML report: histograms, duration curves, reference against case, highest loading and voltages over time with zoom, heat
  maps, a page per element, ranking and size of the violations after a contingency, contingency against element. The
  comparison covers the hours of the planned outages or the whole period.
- `ui/build_html_example.py` writes an example with an invented network.

## 9.0.0

- The script is now the package `outage-assessment/outage_assessment`, started by `start_outage_assessment.py`.
  `main_qt.py` stays as the archive of 8.15.0 and keeps the errors corrected below. `setup_outage_assessment.py` checks
  the installation and, when `setup.ini` says so, installs missing packages and fetches the code.
- Case manager in four steps (cases, calculation, evaluation and report, check and start); every setting appears once.
- Interactive HTML report, off by default (step 3): one file in the look of the PowerFactory report, written after the run
  by a program of its own with its own environment `report_env`. The Python of PowerFactory needs nothing for it.
- n-1: a result of screening no longer reports a false FAILED; the raised screening limit of one case does not reach the
  next; a kept result with another or no fingerprint is NOT EVALUATED; a screened result judged with a stricter limit is
  marked incomplete (also every kept screened result of 8.15.0 and older); outages count only in their own window.
- After an error or a stop the project is put back completely; what cannot be put back is named as an error.
- Rules 1.1: a voltage that changes from below to above the band, or the other way round, is NEW. A line or transformer a
  case cuts off is DE-ENERGISED. Runs of n-1 alone no longer report a failed simulation.
- `case_order` is the place in the list of cases in every table. The PowerFactory report does not print it.
- A damaged case file no longer stops the start; the window opens without cases and saving keeps a copy of the file.
- Speed: the second process compares one case while PowerFactory reads the next; the check of the report tables no longer
  writes out the place of every cell (2.5 times faster outside PowerFactory).

## 8.9.2

- MASTER_GRIDLENS 9.2.2: the dictionary declares writable integer counters `ChapterNumber`, `CapterNumber`,
  `SectionNumber`, `SubsectionNumber` and `SubsubsectionNumber`, each initialized to zero. This keeps host report
  BeginRender scripts that initialize these counters compilable after loading the dictionary. The counters
  support both spellings of the chapter counter; the report's own chapter numbers still come from
  `ScriptedChapters.number_text`. Other existing dictionary variables are preserved by the builder.
- Reload `MASTER_GRIDLENS.dct` in the report designer. The compatibility dictionary carries the same counters;
  reload `OA_COMPATIBILITY_TEST.dct` for that report as well. Page files and data contract 7.7 are unchanged.

## 8.9.1

- MASTER_GRIDLENS 9.2.1: page selection events address the page through the event's `sender`, so importing a page
  under another name no longer causes C# compilation errors such as CS0103 for `PageMatrix` or `PageGrids`.
  The optional page of OA_COMPATIBILITY_TEST uses the same correction. Re-import the optional MASTER_GRIDLENS
  pages (`02_Matrix.pg` through `24_Registermethod.pg`) and `OA_COMPATIBILITY_TEST/03_Optional.pg`; the dictionaries
  and data contract 7.7 are unchanged.
- Local render checks use positional page names to expose page-name dependencies during compilation.

## 8.9.0

- Distribution charts in Thermal and Voltage Assessment (contract 7.7, MASTER_GRIDLENS 9.2.0): a time-weighted
  histogram and the cumulative duration curve for REF and every case on the same classes, from every QDS time step
  with a value (`result_distribution`). Full range (loading in %, voltage in p.u.) and violation range (overload
  beyond the limit in %-points, voltage below and above the band in p.u., so elements with different limits share
  the classes); a class (a, b] holds the values above a up to and including b, the first and the last class hold
  everything beyond the range. A cumulative point is the exact duration above (below) the threshold, taken from the
  sorted values, never from the classes; the area under the overload curve is the overload intensity. Up to six
  cases per chart, further cases in the next chart (designer sources `ScriptedDist<View><Block>`). A table under the
  charts gives per result the element-hours with and without a value, beyond the limit and whether the classes sum
  to the time with a value.
- New settings page *Charts and grids* in both case managers (settings 1.3): which charts (histogram, cumulative
  curve, both, none), which range (full, violation, both), side by side or one below the other, the class widths and
  ranges of loading, overload and voltage, the thresholds of the cumulative loading curve. Off, the distributions are
  not computed. Too many classes for a chart are refused.
- n-1 exceedance (Contingency Assessment): per (n-1)' case, level and criterion the element-hours with the largest
  violation over the contingencies of a study time beyond the limit and beyond one, two and four classes of the
  violation range (`ScriptedNminusExceedance`), the points of the cumulative curve of the n-1 intensity. A study time
  counts once, whatever number of contingencies violate the limit then.
- Grid assessment, a chapter of its own (setting *Grid assessment in the report*: overview, one summary per grid, or
  both; *Grids printed in the grid assessment*): the technical verdict of every case for the elements of each grid
  (`technical_verdict(results, case, grid)`) and the findings per grid and case (`ScriptedGridMatrix`,
  `ScriptedGridSummary`). Gaps of the run (missing or non-converged results, n-1 gaps, a planned outage without
  effect) stay in every grid; a grid without an assessed element reads NOT EVALUATED; a chosen grid outside the
  assessed equipment is named, not assessed. The verdict of the run is unchanged.
- Time steps of the run's QDS period missing before the first or after the last result row now make a result
  incomplete (`edge_steps`); the last step of the period is not counted, since whether PowerFactory writes a row at
  the period end is not verified. Not applied to a re-evaluated kept run.
- An intensity of an element with time steps without a value is called a lower bound in the intensity register
  (`bound_text`).
- Margin changes are coincident: the margin of the case and of REF at the time step where the case comes closest to
  its limit (`compare_element`, `coincident_margin`); REDUCED only where the case has less margin than REF at that
  time step. Without a pair the difference of the lowest margins is printed as such.
- The margins register lists the smallest recorded (n-1)' and n-1 margin of every element close to its n-1
  threshold (`_n1_margins`, column Level).

## 8.8.0

- Chapter selection: under *Settings → Report and run → Chapters of the decision report* (check boxes in the Qt and
  the tkinter case manager, *Every chapter*, *Summary only*) every chapter of MASTER_GRIDLENS except Cover and
  Executive Summary can be left out. A chapter left out is not printed (band filters and page events on
  `ScriptedPageHeader.included_chapters`), has no entry in the contents, and the tables only it reads are written
  without rows. The summary still names every class of negative finding; one whose chapter is left out says
  "(not printed)". Setting `report_chapters`, settings version 1.2.
- The same rule for the profile: compact writes no row of the tables only the Technical Registers read (single n-1
  findings, critical elements per case, time matrix, scope, intensity and margin registers, calculation runs). The
  calculation and the assessment are unchanged; another profile or chapter selection needs a re-evaluation of the
  kept run. `report_manifest.json` lists the printed chapters and, per table, the rows built and written.
- The 7.3 templates MASTER_OUTAGE_ASSESSMENT, _DETAIL and _TABLES are retired and deleted. Data contract 7.6 no
  longer publishes the 19 tables only they read (`ScriptedAppendix*`, `ScriptedCaseComparison`,
  `ScriptedCaseCounts`, `ScriptedCaseMetrics`, `ScriptedCaseStatusCounts`, `ScriptedClassificationMatrix`,
  `ScriptedDetail*`, `ScriptedEpisodes`, `ScriptedPie*`, `ScriptedReferenceFindings`, `ScriptedTimeShare`,
  `ScriptedTopLinesByCase`, `ScriptedLineLoadingBars`) and no fields no page prints; their builders are removed.
  36 tables remain.
- MASTER_GRIDLENS 9.1.0: chapter filters, page events per page file, dictionary of contract 7.6. The bands taken
  over from the 7.3 reports now lie in the band library `designer/bands/`; the pages are built from it unchanged.
- Release package without `designer-pages/legacy/`; the manifest no longer names a legacy template version.
- Missing results are no measurement: a value without a result never counts as zero load (`_magnitude` returns
  None), so the effect check no longer calls a component without values switched off (NOT CHECKABLE instead) and a
  missing value ends the persistence stretch. Time steps missing from the regular QDS grid belong to no row
  (`row_steps`, `axis_gap_rows`): no duration, intensity or coverage is carried over a gap, and a gap ends an
  episode.
- Incomplete results give no positive verdict: new state INCOMPLETE (amber) in the state matrix when a state has no
  violation but missing time steps, non-converged load flows or n-1 cells FAILED, NOT EVALUATED or NOT COMPARABLE;
  (n-1)' verdict "NOT CONCLUSIVE: INCOMPLETE RESULTS"; the n-0 case verdict counts non-converged steps in its windows
  as incomplete. The coverage table counts expected, present and converged QDS time steps apart.
- An unknown REF value proves no worsening: intensities without a REF value are counted apart, not summed as zero,
  and never called higher than REF; a negative margin without a REF margin is not "newly negative" (amber, not red).
- The verdict caveat of the state matrix and the method text say how missing results are treated.
- Convergence is read from the `b:noconv` flag alone, never from the data: a flagged step did not converge, a step
  without a flag value (or a result without the flag) has an unknown convergence; both are left out and make the
  result incomplete. A converged step without any branch value is no longer called non-converged: its values stay
  "no value" and it is counted apart. Log, quality checks and coverage name the three kinds apart.
- Technical verdict per planning case (`technical_verdict`, verdict rules 1.0, new `VERDICT_RULES_VERSION` in the
  run log and release manifest): NOT ADMISSIBLE (NEW, WORSENED), NOT CONCLUSIVE (incomplete or not comparable
  results, an outage without effect), CONDITIONALLY ADMISSIBLE (remaining PRE-EXISTING or IMPROVED violations,
  de-energised nodes, effect not checkable), TECHNICALLY ADMISSIBLE; no compensation between elements, every reason
  named, no operational release. Printed in colour in the state matrix and summed up in the summary.
- Vertical comparisons n-0 -> n-1 and n-0' -> (n-1)' (`vertical_comparison`): only at study times that are QDS steps
  with a usable result, for elements both record and for criteria with the same limits; loading only with a global
  n-1 limit equal to the n-0 limits, otherwise "not comparable" with the reason.
- n-1 intensities for n-1 and (n-1)' apart (largest violation over the contingencies per study time times its
  duration; loading PP·h, voltage low and high p.u.·h), printed in the n-1 and (n-1)' state texts; called a lower
  bound with missing cells. Where n-0' shows spill-over or an outage lasting after its window, the verdict names
  the hours (n-1)' did not assess as a condition.
- Case summary headers say what is compared: "Largest coincident increase vs REF", "Difference of maxima (other
  times)".
- Faster publication: the tables are validated once after building them; the publication validates only what it
  writes, and the validation forms an error text only for a value that needs converting (large demo: compact
  validation and publication 1.67 s -> 0.32 s). n-1 reference statistics read the thresholds once per element.
- Native probes: `run_contingency_checks.py` T7 (does an n-1 result depend on the start of the sweep) and T8 (the
  status variables of the contingency analysis); compatibility test 1.1 with T12 (chapter selection: band filter on
  the chapter list, page skip with an OR), T2 now uses the page event form of MASTER_GRIDLENS.
- `DEV.md`: development state, open points and planned work.
- `ScriptedStateMatrix` gains `reference_vertical_text`, `scenario_vertical_text`, `technical_verdict`,
  `verdict_reasons` and `assessed_states` (data contract 7.6).

## 8.7.0

- MASTER_GRIDLENS 9.0.0 uses data contract 7.5. The Tk and Qt scripts publish the same 55 report tables.
- Contract 7.5 adds `ScriptedScopeTotals`, `ScriptedFindingClasses`, `ScriptedCriterionTotals`,
  `ScriptedElementRanking`, `ScriptedContingencyElements`, `ScriptedEpisodeRanking` and `ScriptedListCounts`.
- `ScriptedStateMatrix` now includes the four-state comparison. `ScriptedCriterionTotals` carries the
  intensity and margin totals. Use the 9.0.0 dictionary and pages together with the 7.5 publisher.

## 8.6.0

- `main.py` is the one source of the program; `ui/build_runtime.py` derives `main_qt.py` from it and keeps only
  the PyQt case manager window of its own. CI fails when `main_qt.py` is out of date.
- All versions are set in one section of `main.py` (publisher, templates, data contract, settings,
  classification, log schema, case configuration).
- The data contract describes every table centrally (`TABLE_INFO`: contract version, order, purpose) and the
  extra template data source on an existing table (`DESIGNER_SOURCES`); the dictionaries are generated from it.
- The 7.3 templates read only the tables of contract 7.3 again, so they work with 7.3 and 7.4 scripts alike.
- Designer pages: reusable components in `designer/components/`; pages changed in the designer are detected and
  can be adopted as the leading source (`ui/build_master_gridlens.py --adopt`).
- Run log: a log file that cannot be written no longer stops the other files; memory is reported as now, at the
  start of the run and as the process peak since PowerFactory started (no longer as the need of the run).
- The verdict of the network state matrix says that values and time steps without a result are not yet assessed
  as gaps.
- Release build `ui/build_release.py` with manifest, checksums and compatibility matrix.
- Templates: MASTER_GRIDLENS 8.0.0 unchanged; compatibility test report rebuilt from the shared components.
  Data contract 7.4 unchanged.

## 8.5.0

- Central modular template MASTER_GRIDLENS 8.0.0 (26 chapters, report profiles compact, standard, full, custom).
- Data contract 7.4: network state matrix, intensities, margins, outage effectiveness, performance, chapters and
  page header.
- Compatibility test report for the report engine in PowerFactory.

## 8.4.0

- Run log files per run ID: text log, events, configuration, performance, restore protocol, result inventory,
  report manifest, summary; outcome per phase; restore protocol for every value changed for a run.

## 8.3.1 and earlier

See the git history.
