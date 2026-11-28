# Installing Outage Assessment in PowerFactory

For PowerFactory 2026. German version: [de/INSTALLATION.md](de/INSTALLATION.md). A release package
(`ui/build_release.py`) holds every file named here; `release-manifest.json` names the versions and whether the
release has been validated in PowerFactory.

## 1. Script

1. In the project, create an `IntReport` (for example "Outage Assessment").
2. Below it, create a `ComPython` and paste the complete `main.py` into it. With the PyQt case manager use
   `main_qt.py` instead; PyQt6 or PyQt5 must then be installed in PowerFactory's Python.
3. Nothing else is installed: the script needs only Python's standard library and PowerFactory's module.

## 2. Report template MASTER_GRIDLENS

1. Open the designer of the `IntReport`.
2. Open the dictionary `designer-pages/MASTER_GRIDLENS/MASTER_GRIDLENS.dct`.
3. Open every `.pg` of that folder with *Open Page*, in file order (`00_Cover.pg` to `24_Registermethod.pg`).
4. Set the report culture to en-US and the report property **NumberOfPass** to **DoublePass** (page numbers in
   the contents).
5. Save the report.

MASTER_GRIDLENS 9.2.2 requires publisher 8.9.2 and data contract 7.7. If SQL reports a missing table such
as `ScriptedScopeTotals`, check the publisher and contract versions in the run's `report_manifest.json`.
Update `main.py` or `main_qt.py` in the same `IntReport`, load the matching dictionary and pages, and run
the script again to republish the tables. The script passes `ScopeTotals` to `CreateTable`, and PowerFactory
exposes it to SQL as `ScriptedScopeTotals`.

The 7.3 templates `MASTER_OUTAGE_ASSESSMENT`, `_DETAIL` and `_TABLES` are retired. Publisher 8.8.0 no longer
publishes the tables only they read; remove their `IntReport` objects or keep them with publisher 8.7.0.

## 3. Run

1. Activate the study case with a configured `ComStatsim`.
2. Execute the `ComPython`. In the case manager choose the planning cases and, under *Settings → Report and run*,
   the report profile and the chapters of the decision report. Cover and Executive Summary always print; a chapter
   that is left out is not printed and its tables are written without rows, so publication and PDF are faster.
3. When the output window says "Report published successfully", generate the report from the `IntReport`.
4. The log files of the run are in `~/OutageAssessment/logs/<run ID>/`; the evidence chapter of the report names
   the run ID.

### Designer preview and report generation

The delivered dictionaries contain no fixed SQLite file path. The publisher writes the `Scripted...` tables
through the containing `IntReport` API; report generation is intended for that PowerFactory context. Save and
close the designer after editing, then generate the report from the same `IntReport` whose `ComPython`
published the tables.

A direct Stimulsoft preview needs a valid connection to the report database. With
`Invalid ConnectionString format for part "#%#", no equal sign found`, the SQLite parser receives `#%#`
instead of a connection made of key/value pairs. This text is not a database path. It does not occur in the
delivered dictionaries, which carry an empty connection string.

For a separately configured preview, use **Dictionary → Databases → SQLite** to connect to the actual report
database containing the `Scripted...` tables. A syntax example is
`Data Source=<path to the report database>;Version=3;`; the actual file path must come from the execution
environment. Keep workstation-specific paths out of the shared dictionary sources.

Local compilation/render checks replace SQL sources with test tables and therefore do not validate
PowerFactory's SQLite connection. If generation through `IntReport` also fails with this message, its native
data binding needs separate investigation.

## 4. Compatibility test of the report engine

Before MASTER_GRIDLENS is used in production, run the compatibility test once: create a second `IntReport` whose
name contains "compatibility", set up `designer-pages/OA_COMPATIBILITY_TEST` as in section 2, place
`powerfactory_tests/publish_compatibility_test.py` below it and follow the instructions at the top of that script.

## 5. Updating

For CS0103 on `PageMatrix`, `PageGrids` or another page name, replace the affected pages with the pages of
MASTER_GRIDLENS 9.2.1. Save a copy of the report first and replace the old pages rather than adding duplicates.
The events now use `((Stimulsoft.Report.Components.StiPage)sender)` and therefore do not depend on names assigned
by the designer during import. The optional compatibility-test page has the same correction.

For CS0103 in the **Report component's BeginRender event** on `ChapterNumber`, `CapterNumber`, `SectionNumber`,
`SubsectionNumber` or `SubsubsectionNumber`, reload the dictionary from version 9.2.2. Importing pages and loading
the dictionary are separate steps; importing pages leaves a host report's BeginRender event in place. The
dictionaries now declare these counters as writable integers initialized to `0`. Both chapter-counter spellings
are supported as separate variables. C# names are case-sensitive. This correction does not require deleting
the event.

To repair an existing report directly, add the same names under **Dictionary → Variables**, type `int`/`Int32`,
initialized by value `0`, not read-only and without requesting user input. Declaring an `int` only inside
BeginRender would limit it to that event instead of providing a report variable. MASTER_GRIDLENS still reads
its chapter numbers from `ScriptedChapters.number_text`; the extra variables support host numbering scripts.

Replace the script in the `ComPython`. Import again only the pages and the dictionary that `CHANGELOG.md` names as
changed; a release whose template version is unchanged needs no new import.
