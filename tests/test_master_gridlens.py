"""The central modular report MASTER_GRIDLENS (designer-pages/MASTER_GRIDLENS) against the data contract 7.4.

Every page is checked as the designer assembles the report (dictionary, then Open Page in file order): fields and
sources against main.py, chapters, anchors, profile events, page frame, unique names and the PowerFactory rules of
the 7.3 reports. Nothing here renders: the local render check is ui/build_master_gridlens.py --render, the native
check in PowerFactory is still open (docs/de/BERICHTSSEITEN.md).
"""

from __future__ import annotations

import importlib.util
import re
from xml.etree import ElementTree as ET

import pytest

from _paths import delivered, report_files, report_text

SPEC = importlib.util.spec_from_file_location("outage_assessment_master_gridlens", delivered("main.py"))
gl = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(gl)

NAME = "MASTER_GRIDLENS"
TYPES = {"System.String": "string", "System.Int32": "integer", "System.Double": "number"}
PAGE_WIDTH = 26.7


def _decode(text):
    return re.sub(r"_x([0-9A-Fa-f]{4})_", lambda match: chr(int(match.group(1), 16)), text or "")


def _dictionary():
    dictionary, _pages = report_files(NAME)
    return ET.parse(dictionary).getroot()


def _pages():
    _dictionary_path, pages = report_files(NAME)
    return [(path, ET.parse(path).getroot()) for path in pages]


def _sources():
    """{source name: (table, ((field, kind), ...))}: each source names its table in its SQL."""
    found = {}
    for source in _dictionary().find("DataSources"):
        table = re.search(r'FROM "([^"]+)"', source.findtext("SqlCommand")).group(1)
        columns = tuple((value.text.split(",")[0], TYPES[value.text.split(",")[1]]) for value in source.findall("Columns/value"))
        found[source.findtext("Name")] = (table, columns)
    return found


def _chapter_of(root):
    """The chapter a page anchors (AddAnchor in its first title band), or None for a continuation page."""
    found = re.findall(r'AddAnchor\("([a-z]+)"\);', ET.tostring(root, encoding="unicode"))
    return found[0] if found else None


def test_the_dictionary_holds_the_whole_contract_and_the_event_register():
    sources = _sources()
    tables = dict(gl.TABLES)
    for name, (table, columns) in sources.items():
        assert table in tables, name
        assert columns == tables[table], name
    assert {table for table, _columns in sources.values()} == set(tables), "every table of contract 7.4"
    assert {name for name, (table, _c) in sources.items() if name != table} == {"ScriptedContingencyEventRegister"}
    for source in _dictionary().find("DataSources"):
        if source.findtext("Name") not in ("ScriptedReportMeta", "ScriptedModelQuality", "ScriptedKpis",
                                           "ScriptedPageHeader"):
            assert "ORDER BY" in source.findtext("SqlCommand"), source.findtext("Name")


def test_every_field_a_page_uses_is_in_its_source():
    sources = _sources()
    declared = {(name, field) for name, (_table, columns) in sources.items() for field, _kind in columns}
    used = set(re.findall(r"\b(Scripted[A-Za-z]+)\.([a-z_]+)\b", _decode(report_text(NAME))))
    assert sorted(used - declared) == []
    bound = {element.text for _path, root in _pages() for element in root.iter("DataSourceName")}
    assert bound <= set(sources), sorted(bound - set(sources))


def test_every_contract_7_4_field_is_printed():
    text = _decode(re.sub(r"<Columns isList.*?</Columns>", "", report_text(NAME), flags=re.S))
    master_only = ("ScriptedPageHeader", "ScriptedChapters", "ScriptedStateMatrix", "ScriptedStateComparison",
                   "ScriptedIntensity", "ScriptedIntensityTotals", "ScriptedMargins", "ScriptedMarginTotals",
                   "ScriptedOutageEffects", "ScriptedPerformance")
    # A field counts as printed when a page shows it or the source's SQL orders by it.
    missing = [(name, field) for name in master_only for field, _kind in dict(gl.TABLES)[name]
               if not re.search(r'({}\.{}\b)|("{}")'.format(name, field, field), text)]
    assert missing == []


def test_pages_are_numbered_landscape_and_named_after_their_files():
    pages = _pages()
    assert [path.name[:2] for path, _root in pages] == ["{:02d}".format(index) for index in range(len(pages))]
    for path, root in pages:
        assert root.findtext("Name") == "Page{}:Unit:Stimulsoft.Report.Units.StiCentimetersUnit".format(path.stem[3:])
        assert root.findtext("Orientation") == "Landscape"
        assert (float(root.findtext("PageWidth")), float(root.findtext("PageHeight"))) == (29.7, 21.0)
    assert len({root.findtext("Guid") for _path, root in pages}) == len(pages)


def test_every_chapter_has_one_first_page_in_report_order():
    anchored = [_chapter_of(root) for _path, root in _pages()]
    first_pages = [chapter for chapter in anchored if chapter]
    assert first_pages == [chapter for chapter, _title, _level, _group in gl.REPORT_CHAPTERS]
    assert anchored[0] == "cover" and anchored[1] == "contents"


def test_optional_chapters_skip_their_pages_and_mandatory_ones_never_do():
    levels = {chapter: level for chapter, _title, level, _group in gl.REPORT_CHAPTERS}
    chapter = None
    for path, root in _pages():
        chapter = _chapter_of(root) or chapter
        event = root.findtext("BeforePrintEvent") or ""
        if levels[chapter] == "mandatory":
            assert not event, path.name
        else:
            # The page header table is one row no band runs through: readable whenever the page starts.
            assert event == 'Page{}.Skip = !ScriptedPageHeader.included_chapters.Contains(",{},");'.format(
                path.stem[3:], chapter), path.name


def test_the_first_page_of_a_chapter_carries_its_title_as_bookmark():
    titles = {chapter: title for chapter, title, _level, _group in gl.REPORT_CHAPTERS}
    for path, root in _pages():
        chapter = _chapter_of(root)
        if chapter and chapter != "cover":
            bookmarks = [element.text for element in root.iter("Bookmark") if element.text]
            assert bookmarks[0] == titles[chapter], path.name


def test_header_and_footer_are_the_same_on_every_page():
    for path, root in _pages():
        bands = {band.get("type"): band for band in root.find("Components")}
        footer = ET.tostring(bands["PageFooterBand"], encoding="unicode")
        assert "Page {PageNumber} of {TotalPageCount}" in footer, path.name
        assert "{ScriptedPageHeader.data_contract_version}" in footer and "{ScriptedPageHeader.publisher_version}" in footer
        if path.stem.endswith("Cover"):
            assert "PageHeaderBand" not in bands
            continue
        header = ET.tostring(bands["PageHeaderBand"], encoding="unicode")
        # A header on ScriptedReportMeta is empty on every sheet after the bands that run through that table.
        assert "{ScriptedPageHeader.study_name}" in header and "ScriptedReportMeta" not in header, path.name


def test_the_contents_lists_the_printed_chapters_with_links_and_pages():
    _path, root = _pages()[1]
    text = _decode(ET.tostring(root, encoding="unicode"))
    assert 'ScriptedChapters.included == "1"' in text
    assert "{GetAnchorPageNumber(ScriptedChapters.chapter_id)}" in text
    assert "<Hyperlink>#{ScriptedChapters.title}</Hyperlink>" in text


def test_names_and_refs_are_unique_and_lists_self_closing():
    names = []
    for path, root in _pages():
        names += [element.findtext("Name") for element in root.iter() if element.get("type") and element.findtext("Name")]
        refs = [element.get("Ref") for element in root.iter() if element.get("Ref")]
        assert len(refs) == len(set(refs)), path.name
        assert {element.get("isRef") for element in root.iter() if element.get("isRef")} <= set(refs) | {"0"}, path.name
        raw = path.read_text(encoding="utf-8-sig")
        assert not re.search(r'isList="true" count="0">\s*</', raw), path.name
        for element in root.iter():
            if element.get("isList") == "true":
                assert int(element.get("count")) == len(element), (path.name, element.tag)
    # The report is compiled as one class: every component name once in the whole report.
    assert len(names) == len(set(names)), sorted({name for name in names if names.count(name) > 1})[:5]
    sources = set(_sources())
    assert not sources & set(names), "a component named like a data source does not compile"


def test_the_powerfactory_rules_of_the_7_3_reports_hold():
    text = report_text(NAME)
    assert "GroupHeaderBand" not in text, "PowerFactory cannot compile group conditions"
    assert "NewPageBefore" not in text, "the pages break the chapters"
    assert not re.search(r"[A-Za-z]:\\\\|/Users/|/home/", text), "no local path"
    assert "<ConnectionStringEncrypted />" in _decode(ET.tostring(_dictionary(), encoding="unicode")).replace(
        "<ConnectionStringEncrypted/>", "<ConnectionStringEncrypted />") or "ConnectionStringEncrypted" not in text
    fields = [field for _name, (_table, columns) in _sources().items() for field, _kind in columns]
    assert not [field for field in fields if re.search(r"\d", field)], "field names without digits"


def test_the_new_tables_fill_the_page_width():
    for path, root in _pages():
        for band in root.find("Components"):
            if band.get("type") != "HeaderBand":
                continue
            cells = [cell for cell in band.find("Components") if cell.get("type") == "Text"]
            if len(cells) < 2:
                continue
            widths = [float(cell.findtext("ClientRectangle").split(",")[2]) for cell in cells]
            if re.match(r"G\d\d_\d+_", band.tag):  # built by the generator: one row of cells across the page
                assert sum(widths) == pytest.approx(PAGE_WIDTH), (path.name, band.tag)


@pytest.mark.parametrize("profile, printed, left_out", [
    ("compact", {"summary", "matrix", "scope", "comparison", "quality", "method", "evidence"},
     {"lines", "intensity", "performance", "appendix"}),
    ("standard", {"lines", "intensity", "margins", "effectiveness", "performance"}, {"appendix"}),
    ("full", {"appendix", "lines"}, set()),
])
def test_profiles_choose_chapters_and_always_keep_the_mandatory_ones(profile, printed, left_out):
    chosen = set(gl.included_chapters(profile))
    mandatory = {chapter for chapter, _title, level, _group in gl.REPORT_CHAPTERS if level == "mandatory"}
    assert mandatory <= chosen and printed <= chosen and not left_out & chosen
    assert set(gl.included_chapters("compact")) <= set(gl.included_chapters("standard")) <= set(gl.included_chapters("full"))


def test_the_custom_profile_follows_its_chapter_groups():
    try:
        gl.activate_settings({"report_profile": "custom", "chapters_elements": False, "chapters_appendix": True})
        chosen = gl.included_chapters()
    finally:
        gl.reset_settings()
    assert "appendix" in chosen and "lines" not in chosen and "voltages" not in chosen
    assert {"cover", "contents", "summary", "matrix", "scope", "quality", "method", "evidence"} <= set(chosen)
