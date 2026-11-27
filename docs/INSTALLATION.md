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

MASTER_GRIDLENS 9.1.0 requires publisher 8.8.0 and data contract 7.6. If SQL reports a missing table such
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

## 4. Compatibility test of the report engine

Before MASTER_GRIDLENS is used in production, run the compatibility test once: create a second `IntReport` whose
name contains "compatibility", set up `designer-pages/OA_COMPATIBILITY_TEST` as in section 2, place
`powerfactory_tests/publish_compatibility_test.py` below it and follow the instructions at the top of that script.

## 5. Updating

Replace the script in the `ComPython`. Import again only the pages and the dictionary that `CHANGELOG.md` names as
changed; a release whose template version is unchanged needs no new import.
