"""Outage Assessment probe: what does the report engine inside PowerFactory support for the modular report?

Diagnostic tool, not part of the Outage Assessment delivery. It publishes SYNTHETIC TEST DATA (no network result)
into its own IntReport so that the compatibility test report (designer-pages/OA_COMPATIBILITY_TEST) can be generated
there. The report tests, one construct per page:

    T1  a mandatory page that is always printed (cover, mandatory chapter)
    T2  an optional page left out by its page event (Skip) without an empty sheet
    T3  a contents list built from a published chapter table, with links to the chapters
    T4  page numbers in the contents (GetAnchorPageNumber, needs NumberOfPass = DoublePass) and "Page n of m"
    T5  a table over several sheets with its header repeated and status colours with words
    T6  an empty register: no orphan table header, an explicit "no entries" note instead
    T7  a chart that reads its own table directly
    T8  every data source from the IntReport database (tables published by this script)
    T9  PDF bookmarks per chapter; an omitted chapter has none
    T10 the contract version published by the script against the one the report expects
    T11 the page header filled on every sheet: it reads a one-row table no band runs through
        (ScriptedCompatHeader); a header on a table that bands run through is empty after them
    T12 the chapter selection of MASTER_GRIDLENS: a band filtered on
        ScriptedCompatHeader.included_chapters.Contains(",<id>,") prints only with its chapter, and the page
        event of T2 skips a page with an OR of such tests (as on the page files of MASTER_GRIDLENS)

How to run it:
1. In PowerFactory create a NEW IntReport whose name contains "compatibility", e.g. "OA compatibility test".
   Never use the Outage Assessment report: Reset() clears the tables of the IntReport the probe runs below.
2. Assemble the test report in the Stimulsoft designer of that IntReport: open
   OA_COMPATIBILITY_TEST.dct, then every .pg in file order (Open Page), report culture en-US, and set the report
   property NumberOfPass = DoublePass (needed by T4).
3. Place this file as a ComPython directly below that IntReport, set ENABLED = True and execute it.
4. Generate the report from the IntReport, then run again with SHOW_OPTIONAL = False and generate it again.
5. Fill in the checklist on the last page of both PDFs and send the PDFs and the output of this script.

Only the probe's own table and field names and numbers are printed; no project data is read.
"""

import time

ENABLED = False
REPORT_NAME_MARKER = "compatibility"
# T2: True prints the optional chapter, False leaves it out (contents, page numbers and bookmarks must follow).
SHOW_OPTIONAL = True
# T5: rows of the multi-sheet register (about 22 rows fit on one sheet).
REGISTER_ROWS = 300
PROBE_VERSION = "1.1"
# T10: the version of this test data contract; the report prints it and expects this version.
CONTRACT_VERSION = "1.1"
DATA_MARKER = "SYNTHETIC TEST DATA - NOT A NETWORK ASSESSMENT"
FIELD_TYPES = {"string": 0, "integer": 1, "number": 2}
HOST_TABLE_PREFIX = "Scripted"

# The data contract of the test report; field names without digits (tables with digits were missing in PowerFactory).
TABLES = (
    ("ScriptedCompatMeta", (
        ("run_id", "string"), ("publisher_version", "string"), ("contract_version", "string"),
        ("generated", "string"), ("data_marker", "string"), ("show_optional", "string"),
        ("register_rows", "integer"), ("empty_tables", "string"))),
    ("ScriptedCompatHeader", (
        ("run_id", "string"), ("contract_version", "string"), ("publisher_version", "string"),
        ("included_chapters", "string"))),
    ("ScriptedCompatChapters", (
        ("chapter_order", "integer"), ("anchor", "string"), ("title", "string"), ("included", "string"),
        ("mandatory", "string"))),
    ("ScriptedCompatRegister", (
        ("row_order", "integer"), ("element_name", "string"), ("loading", "number"), ("status", "string"))),
    ("ScriptedCompatEmpty", (
        ("row_order", "integer"), ("element_name", "string"), ("status", "string"))),
    ("ScriptedCompatChart", (
        ("category_order", "integer"), ("category", "string"), ("reference_value", "number"),
        ("scenario_value", "number"), ("limit_value", "number"))),
)
# (anchor, title, mandatory) of every chapter in report order; the anchor names the page's AddAnchor call.
CHAPTERS = (
    ("compat-cover", "Compatibility Test Report", True),
    ("compat-contents", "Contents", True),
    ("compat-mandatory", "Mandatory Chapter", True),
    ("compat-optional", "Optional Chapter", False),
    ("compat-register", "Multi-sheet Register", True),
    ("compat-empty", "Empty Register", True),
    ("compat-chart", "Chart", True),
    ("compat-checklist", "Checklist", True),
)
STATUSES = ("VIOLATION", "WITHIN LIMIT", "NOT AVAILABLE")


def payload(show_optional=SHOW_OPTIONAL, register_rows=REGISTER_ROWS, run_id="", generated=""):
    """The rows of every test table; every value is synthetic."""
    rows = {name: [] for name, _ in TABLES}
    rows["ScriptedCompatRegister"] = [
        {"row_order": index + 1, "element_name": "TEST element {:03d}".format(index + 1),
         "loading": None if index % 3 == 2 else round(70.0 + (index * 7) % 60, 1), "status": STATUSES[index % 3]}
        for index in range(register_rows)]
    rows["ScriptedCompatChart"] = [
        {"category_order": index + 1, "category": "TEST {}".format(letter), "reference_value": reference,
         "scenario_value": scenario, "limit_value": 100.0}
        for index, (letter, reference, scenario) in enumerate((("A", 82.0, 104.0), ("B", 95.0, 91.0), ("C", 60.0, 77.5)))]
    rows["ScriptedCompatChapters"] = [
        {"chapter_order": index + 1, "anchor": anchor, "title": title,
         "included": "1" if mandatory or show_optional else "0", "mandatory": "1" if mandatory else "0"}
        for index, (anchor, title, mandatory) in enumerate(CHAPTERS)]
    empty = [name for name, _ in TABLES if not rows[name] and name not in ("ScriptedCompatMeta", "ScriptedCompatHeader")]
    rows["ScriptedCompatMeta"] = [{
        "run_id": run_id or time.strftime("%Y%m%d-%H%M%S"), "publisher_version": "probe " + PROBE_VERSION,
        "contract_version": CONTRACT_VERSION, "generated": generated or time.strftime("%Y-%m-%d %H:%M:%S"),
        "data_marker": DATA_MARKER, "show_optional": "1" if show_optional else "0",
        "register_rows": register_rows, "empty_tables": "," + ",".join(empty) + ","}]
    meta = rows["ScriptedCompatMeta"][0]
    rows["ScriptedCompatHeader"] = [{"run_id": meta["run_id"], "contract_version": CONTRACT_VERSION,
                                     "publisher_version": meta["publisher_version"],
                                     "included_chapters": "," + ",".join(row["anchor"] for row in rows["ScriptedCompatChapters"]
                                                                         if row["included"] == "1") + ","}]
    return rows


def _code(returned):
    """The return code of an IntReport call; None counts as success (some versions return nothing)."""
    if isinstance(returned, (list, tuple)):
        returned = returned[0] if returned else None
    try:
        return 0 if returned is None else int(returned)
    except (TypeError, ValueError):
        return 0


def publish(report, rows, line):
    """Reset the IntReport and write every test table; the number of cells written."""
    for method in ("Reset", "CreateTable", "CreateField", "SetValue"):
        if not callable(getattr(report, method, None)):
            raise RuntimeError("IntReport has no method " + method)
    if _code(report.Reset()):
        raise RuntimeError("IntReport.Reset() failed")
    cells = 0
    for name, fields in TABLES:
        native = name[len(HOST_TABLE_PREFIX):]
        if _code(report.CreateTable(native)):
            raise RuntimeError("CreateTable({}) failed".format(native))
        for field, kind in fields:
            if _code(report.CreateField(native, field, FIELD_TYPES[kind])):
                raise RuntimeError("CreateField({}.{}) failed".format(native, field))
        for index, row in enumerate(rows[name]):
            for field, _kind in fields:
                if row.get(field) is None:
                    continue
                if _code(report.SetValue(native, field, index, row[field])):
                    raise RuntimeError("SetValue({}.{}, row {}) failed".format(native, field, index))
                cells += 1
        line("{} -> {}: {} row(s), {} field(s)".format(native, name, len(rows[name]), len(fields)))
    return cells


def main():
    import powerfactory
    app = powerfactory.GetApplication()
    printer = getattr(app, "PrintPlain", print)

    def line(text):
        printer("[compatibility probe] " + text)

    line("BEGIN probe {} · contract {} · SHOW_OPTIONAL={} · REGISTER_ROWS={}".format(
        PROBE_VERSION, CONTRACT_VERSION, SHOW_OPTIONAL, REGISTER_ROWS))
    if not ENABLED:
        line("ENABLED is False: nothing was published. Read the instructions at the top of the script.")
        return
    report = app.GetCurrentScript().GetParent()
    kind = report.GetClassName() if report is not None else ""
    name = getattr(report, "loc_name", "") if report is not None else ""
    if kind != "IntReport" or REPORT_NAME_MARKER not in name.lower():
        line("STOP: the script must lie directly below an IntReport whose name contains '{}' (found: {} '{}'). "
             "Nothing was published.".format(REPORT_NAME_MARKER, kind or "nothing", name))
        return
    started = time.monotonic()
    cells = publish(report, payload(), line)
    line("PUBLISHED {} cell(s) in {:.1f} s. Generate the report from this IntReport now; the last page is the "
         "checklist.".format(cells, time.monotonic() - started))
    line("END")


if __name__ == "__main__":
    main()
