"""The HTML page links an element by its PowerFactory path, so that two of one name stay two.

Synthetic data only; no PowerFactory.
"""

from __future__ import annotations

import json
import re

import pytest

from outage_assessment import settings
from outage_assessment.core import profiles as core_profiles
from outage_assessment.html_report import make_report
from test_tabular_report import TIMES, _n1_entry, _n1_side, _report, _run


@pytest.fixture(autouse=True)
def _defaults():
    settings.reset_settings()
    yield
    settings.reset_settings()


def test_the_rows_of_an_element_carry_its_path():
    calm = [("line", "L1", [50.0] * 4)]
    results, plans = _run(calm, {"C1": ([("line", "L1", [50.0, 110.0, 50.0, 50.0])], (0, 4))})
    results[1]["n1"] = _n1_entry(plans[0], _n1_side(), _n1_side({TIMES[0]: 110.0}))
    payload = _report(results, plans, ("n-0", "n-1", "(n-1)'"))
    for table in ("ScriptedChangeLine", "ScriptedNminusElement", "ScriptedContingencyEvents"):
        assert payload[table] and all(row["element_path"] for row in payload[table]), table
    assert payload["ScriptedChangeLine"][0]["element_path"] == "\\P\\L1"
    assert [row["element_path"] for row in payload["ScriptedEpisodes"] if row["row_kind"] == "episode"] == ["\\P\\L1"]


def test_the_page_carries_a_number_for_a_path_and_the_same_one_in_the_profiles(tmp_path):
    source, report = tmp_path / "run.json", tmp_path / "run.html"
    rows = [{"element_name": "T1", "element_path": "\\Grid\\A\\T1"}, {"element_name": "T1", "element_path": "\\Grid\\B\\T1"}]
    profiles = {"runs": [], "elements": [{"name": "T1", "key": "\\Grid\\B\\T1"}, {"name": "T2", "key": "\\Grid\\C\\T2"}]}
    source.write_text(json.dumps({"tables": {"ScriptedChangeTransformer": rows}, "profiles": profiles}), encoding="utf-8")
    make_report.write_report(source, report)
    data = json.loads(re.search(r'id="data">(.*?)</script>', report.read_text(encoding="utf-8"), re.S).group(1))
    table = data["tables"]["ScriptedChangeTransformer"]
    numbers = [row[table["fields"].index("element_path")] for row in table["rows"]]
    assert numbers == [1, 2]
    assert [element["key"] for element in data["profiles"]["elements"]] == [2, 3]
    assert "Grid" not in json.dumps(data["tables"])


def test_the_profiles_name_an_element_by_the_path_of_the_tables():
    values = [50.0, 110.0, 50.0, 50.0]
    results, _plans = _run([("line", "L1", [50.0] * 4)], {"C1": ([("line", "L1", values)], (0, 4))})
    for result in results:
        result["profile"] = core_profiles.run_profile(result, reference=None if result["id"] == "REF" else results[0])
    assert [element["key"] for element in core_profiles.report_profiles(results)["elements"]] == ["\\P\\L1"]
