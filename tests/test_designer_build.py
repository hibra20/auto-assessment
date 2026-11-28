"""The designer build: MASTER_GRIDLENS and the compatibility test report from designer/components/, the page plan
and the data contract (ui/build_master_gridlens.py, ui/build_compatibility_report.py).

Skipped where the development tools are not part of the checkout.
"""

from __future__ import annotations

import importlib.util
import shutil
from xml.etree import ElementTree as ET

import pytest

from _paths import ROOT, tool

MASTER, COMPAT = tool("build_master_gridlens.py"), tool("build_compatibility_report.py")
if MASTER is None or COMPAT is None or not (ROOT / "designer" / "components").is_dir():
    pytest.skip("the designer build tools are not in this checkout", allow_module_level=True)


def _load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


bm = _load("build_master_gridlens", MASTER)
bc = _load("build_compatibility_report", COMPAT)


def test_the_designer_files_are_what_the_build_writes_and_the_build_is_deterministic():
    first, second = bm.files(), bm.files()
    assert first == second
    for path, text in first.items():
        assert path.read_text(encoding="utf-8") == text, "{} is out of date: run python3 ui/build_master_gridlens.py".format(
            path.relative_to(ROOT))
    for name, text in bc.files().items():
        assert (bc.TARGET / name).read_text(encoding="utf-8") == text, name


def test_the_build_state_records_every_generated_file():
    import json
    state = json.loads(bm.STATE.read_text(encoding="utf-8"))
    wanted = bm.files()
    assert set(state) == {str(path.relative_to(ROOT)) for path in wanted}
    assert all(state[str(path.relative_to(ROOT))] == bm.digest(text) for path, text in wanted.items())


def test_the_shared_components_and_standalone_compatibility_report():
    assert "MASTER_OUTAGE_ASSESSMENT" not in COMPAT.read_text(encoding="utf-8")
    for path in (ROOT / "designer" / "components").glob("*.xml"):
        ET.parse(path)


def test_both_dictionaries_declare_writable_host_numbering_counters():
    names = {"ChapterNumber", "CapterNumber", "SectionNumber", "SubsectionNumber", "SubsubsectionNumber"}
    for folder in (bm.TARGET, bc.TARGET):
        root = ET.parse(next(folder.glob("*.dct"))).getroot()
        variables = [(value.text or "").split(",") for value in root.findall("Variables/value")]
        declared = [fields[1] for fields in variables]
        assert names <= set(declared)
        for name in names:
            assert declared.count(name) == 1
        for fields in variables:
            if fields[1] in names:
                assert fields[4:6] == ["System.Int32", "_x0030_"]
                assert fields[6:] == ["False", "False", "False", "False"]


def test_host_counter_upgrade_preserves_other_variables_and_is_idempotent():
    root = ET.fromstring('''<StiSerializer><Variables isList="true" count="2">
        <value>,CustomerCounter,CustomerCounter,,System.Int32,_x0037_,False,False,False,False</value>
        <value>,ChapterNumber,ChapterNumber,,System.String,old,True,False,False,False</value>
    </Variables></StiSerializer>''')
    original = root.find("Variables/value").text
    bm.ensure_host_report_counters(root)
    once = ET.tostring(root)
    bm.ensure_host_report_counters(root)
    assert ET.tostring(root) == once
    assert root.find("Variables/value").text == original
    assert root.find("Variables").get("count") == "6"
    chapter = next(value.text.split(",") for value in root.findall("Variables/value")
                   if value.text.split(",")[1] == "ChapterNumber")
    assert chapter[4:] == ["System.Int32", "_x0030_", "False", "False", "False", "False"]


def test_page_events_do_not_depend_on_names_assigned_during_import():
    pages = list(bm.TARGET.glob("*.pg")) + list(bc.TARGET.glob("*.pg"))
    checked = 0
    for path in pages:
        root = ET.parse(path).getroot()
        for event in root:
            if not event.tag.endswith("Event") or not event.text:
                continue
            page_name = root.findtext("Name").split(":")[0]
            assert page_name + "." not in event.text, path.name
            if ".Skip" in event.text:
                assert "((Stimulsoft.Report.Components.StiPage)sender).Skip" in event.text, path.name
                checked += 1
    assert checked == 13


def test_a_page_changed_in_the_designer_is_not_overwritten(tmp_path, monkeypatch):
    monkeypatch.setattr(bm, "ROOT", tmp_path)
    built = bm.files()[bm.TARGET / "02_Matrix.pg"]
    page = tmp_path / "02_Matrix.pg"
    state = {page.name: bm.digest(built)}
    page.write_text(built.replace("Network State Matrix", "Network State Matrix (edited)"), encoding="utf-8")
    assert bm.edited_by_hand({page: built}, state) == [page.name]
    page.write_text(built, encoding="utf-8")
    assert bm.edited_by_hand({page: built}, state) == [], "unchanged since the build"
    page.write_text("an older build\n", encoding="utf-8")
    assert bm.edited_by_hand({page: built}, {page.name: bm.digest("an older build\n")}) == [], "the build wrote it"
    assert bm.edited_by_hand({page: built}, {}) == [], "a file the build has not recorded is no hand edit"


def test_an_adopted_page_becomes_the_leading_source(tmp_path, monkeypatch):
    target, adopted = tmp_path / "MASTER_GRIDLENS", tmp_path / "pages"
    shutil.copytree(bm.TARGET, target)
    page = target / "07_Method.pg"
    page.write_text(page.read_text(encoding="utf-8").replace("Measured / source", "Source of the value"),
                    encoding="utf-8")
    monkeypatch.setattr(bm, "TARGET", target)
    monkeypatch.setattr(bm, "ADOPTED", adopted)
    bm.adopt(page.stem)
    assert (adopted / page.name).is_file()
    built = {name: ET.tostring(root, encoding="unicode") for name, root, _page in bm.build_pages()}
    assert "Source of the value" in built[page.name], "the adopted page is taken as it is"
    assert "Measured / source" not in built[page.name]
    with pytest.raises(SystemExit):
        bm.adopt("99_Nothing")


def test_every_chapter_of_the_contract_has_pages_in_the_page_plan():
    pages = bm.build_pages()
    chapters = [chapter for chapter, _title, _level in bm.gl.REPORT_CHAPTERS]
    assert [chapter for _name, _root, page in pages for chapter in page.chapters] == chapters
    assert [name for name, _root, _page in pages] == sorted(name for name, _root, _page in pages)
