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


def test_new_pages_come_from_the_components_not_from_the_old_reports():
    import re
    # Pages of the 7.3 reports are only read where a chapter takes one over (Builder.take, from the page plan);
    # no band is loaded from a fixed 7.3 page any more.
    assert not re.search(r'page_root\("', MASTER.read_text(encoding="utf-8"))
    assert "MASTER_OUTAGE_ASSESSMENT" not in COMPAT.read_text(encoding="utf-8")
    for path in (ROOT / "designer" / "components").glob("*.xml"):
        ET.parse(path)


def test_a_page_changed_in_the_designer_is_not_overwritten(tmp_path, monkeypatch):
    monkeypatch.setattr(bm, "ROOT", tmp_path)
    built = bm.files()[bm.TARGET / "03_Matrix.pg"]
    page = tmp_path / "03_Matrix.pg"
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
    page = target / "22_Performance.pg"
    page.write_text(page.read_text(encoding="utf-8").replace("Measured / source", "Source of the value"),
                    encoding="utf-8")
    monkeypatch.setattr(bm, "TARGET", target)
    monkeypatch.setattr(bm, "ADOPTED", adopted)
    bm.adopt("22_Performance")
    assert (adopted / "22_Performance.pg").is_file()
    built = {name: ET.tostring(root, encoding="unicode") for name, root in bm.build_pages()}
    assert "Source of the value" in built["22_Performance.pg"], "the adopted page is taken as it is"
    assert "Measured / source" not in built["22_Performance.pg"]
    with pytest.raises(SystemExit):
        bm.adopt("99_Nothing")


def test_every_chapter_of_the_contract_has_pages_in_the_page_plan():
    plan = [chapter for _stem, chapter, _action, _sources in bm.PAGE_PLAN]
    chapters = [chapter for chapter, _title, _level, _group in bm.gl.REPORT_CHAPTERS]
    assert [chapter for index, chapter in enumerate(plan) if chapter not in plan[:index]] == chapters
    stems = [stem for stem, _chapter, _action, _sources in bm.PAGE_PLAN]
    assert stems == ["{:02d}_{}".format(index, stem[3:]) for index, stem in enumerate(stems)]
