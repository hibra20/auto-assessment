"""Distribution charts of Thermal and Voltage Assessment and the grid assessment.

Histograms are time-weighted from every time step with a value; their classes sum to the duration with a value. A
cumulative curve is the exact duration beyond each threshold, taken from the values; the area under the overload
curve is the overload intensity. The grid assessment counts the findings of the elements of a grid, keeps the gaps of
the run in every grid and never changes the verdict of the run. Synthetic data only; no PowerFactory.
"""

from __future__ import annotations

import pytest

import test_tabular_report as tr

gl = tr.gl


@pytest.fixture(autouse=True)
def _defaults():
    gl.reset_settings()
    yield
    gl.reset_settings()


def _views(result):
    return result["distribution"]["views"]


def _class(view, label):
    """Index of the class or threshold `label` of a view."""
    return [entry[0] for entry in gl.distribution_axes()[view]].index(label)


# ---------------------------------------------------------------------------
# Histogram and cumulative curve
# ---------------------------------------------------------------------------
def test_three_hundred_hours_at_110_and_one_hundred_at_120_percent():
    # 110 % for 300 h, 120 % for 100 h, 50 % for 100 h: 3,000 + 2,000 = 5,000 PP·h, 400 h above 100 %.
    result = tr._result("REF", [("line", "L1", [110.0] * 300 + [120.0] * 100 + [50.0] * 100)])
    views = _views(result)
    stats = result["stats_by_key"]["line", "\\P\\L1"]
    assert stats["intensity"]["over"] == pytest.approx(5000.0)
    assert views["thermal_full_cum"][_class("thermal_full_cum", "100")] == pytest.approx(400.0)
    assert views["thermal_excess_cum"][_class("thermal_excess_cum", "00")] == pytest.approx(400.0)
    # Overload classes (5, 10] and (15, 20] hold the two durations; the loading classes (100, 110] and (110, 120].
    assert views["thermal_excess"][_class("thermal_excess", "10")] == pytest.approx(300.0)
    assert views["thermal_excess"][_class("thermal_excess", "20")] == pytest.approx(100.0)
    assert views["thermal_full"][_class("thermal_full", "110")] == pytest.approx(300.0)
    assert views["thermal_full"][_class("thermal_full", "120")] == pytest.approx(100.0)
    assert sum(views["thermal_full"]) == pytest.approx(500.0) == result["distribution"]["totals"]["thermal"]["valued"]
    # The area under the overload curve is the intensity (exact here, the values lie on the class edges).
    step = gl.current_setting("loading_excess_width")
    assert sum(views["thermal_excess_cum"]) * step == pytest.approx(stats["intensity"]["over"])


def test_a_class_holds_the_values_above_its_lower_edge_up_to_and_including_its_upper_edge():
    result = tr._result("REF", [("line", "L1", [0.0, 10.0, 10.000001, 150.0, 151.0])])
    views, labels = _views(result)["thermal_full"], [entry[0] for entry in gl.distribution_axes()["thermal_full"]]
    assert labels[0] == "000" and labels[-1] == ">150"
    assert views[labels.index("000")] == 1.0, "0 % is the first class (at or below the lower end)"
    assert views[labels.index("010")] == 1.0 and views[labels.index("020")] == 1.0
    assert views[labels.index("150")] == 1.0 and views[labels.index(">150")] == 1.0


def test_missing_steps_add_no_duration_and_are_counted_apart():
    # Expected 5 h, 2 without a value, 1 h at 110 %: 60 % with a value, 1 h over the limit (10 PP·h, not 30).
    result = tr._result("REF", [("line", "L1", [110.0, None, 50.0, None, 60.0])])
    totals = result["distribution"]["totals"]["thermal"]
    assert (totals["expected"], totals["valued"]) == (5.0, 3.0)
    assert sum(_views(result)["thermal_full"]) == 3.0
    assert result["stats_by_key"]["line", "\\P\\L1"]["intensity"]["over"] == pytest.approx(10.0)
    payload = gl.empty_payload()
    gl._distribution_tables(payload, [result])
    row = next(row for row in payload["ScriptedDistributionTotals"] if row["criterion_group"] == "thermal")
    assert row["missing_text"] == "2.0 element-hours without a value" and row["violation"] == 2
    assert row["valued_text"] == "3.0 of 5.0 element-hours (60.0 %)"
    assert row["check_text"] == "classes sum to the time with a value"


def test_unequal_steps_weigh_each_value_by_its_duration():
    ordered = gl.SortedValues(gl.value_array([3.0, None, 1.0, 2.0]), [3.0, 4.0, 1.0, 2.0])
    assert ordered.total == 6.0, "the step without a value adds nothing"
    assert (ordered.at_most(2.0), ordered.below(2.0), ordered.above(1.0)) == (3.0, 1.0, 5.0)


def test_voltage_below_and_above_the_band_are_kept_apart():
    # Band 0.95 to 1.05 p.u.: 2 h at 0.93 (0.02 below), 2 h at 1.00, 1 h at 1.08 (0.03 above).
    result = tr._result("REF", [("voltage", "N1", [0.93, 0.93, 1.0, 1.0, 1.08])])
    views = _views(result)
    assert views["voltage_low"][_class("voltage_low", "0.02")] == 2.0
    assert views["voltage_high"][_class("voltage_high", "0.03")] == 1.0
    assert sum(views["voltage_low"]) == 2.0 and sum(views["voltage_high"]) == 1.0
    assert views["voltage_low_cum"][_class("voltage_low_cum", "0.00")] == 2.0
    assert views["voltage_low_cum"][_class("voltage_low_cum", "0.02")] == 0.0, "exactly 0.02 below is not more"
    assert views["voltage_high_cum"][_class("voltage_high_cum", "0.02")] == 1.0
    assert sum(views["voltage_full"]) == 5.0


def test_every_label_sorts_like_its_value_because_a_chart_orders_its_categories_alphabetically():
    gl.activate_settings({"loading_class_width": 2.5, "voltage_class_from": 0.8, "loading_excess_to": 100.0})
    for view, entries in gl.distribution_axes().items():
        labels = [entry[0] for entry in entries]
        assert labels == sorted(labels), view
        assert len(set(labels)) == len(labels), view


def test_too_many_classes_are_refused_and_the_range_must_be_ordered():
    problems = dict(gl.validate_settings({"loading_class_width": 0.1}))
    assert "at most 100 can be read" in problems["loading_class_width"]
    problems = dict(gl.validate_settings({"voltage_class_from": 1.2}))
    assert "must be below" in problems["voltage_class_from"]


def test_switched_off_charts_are_not_computed_and_print_nothing():
    gl.activate_settings({"distribution_charts": gl.CHARTS_OFF})
    result = tr._result("REF", [("line", "L1", [110.0, 50.0])])
    assert result["distribution"] is None
    assert gl.distribution_options(1) == []


# ---------------------------------------------------------------------------
# Tables and the options the pages filter on
# ---------------------------------------------------------------------------
def _cases(count):
    reference = tr._result("REF", [("line", "L1", [50.0, 110.0])])
    cases = [tr._result("C{}".format(index), [("line", "L1", [50.0 + index, 110.0])]) for index in range(1, count + 1)]
    return [reference] + cases


def test_reference_and_up_to_six_cases_share_one_chart_and_further_cases_follow_in_blocks():
    payload = gl.empty_payload()
    assert gl._distribution_tables(payload, _cases(7)) == 2
    rows = [row for row in payload["ScriptedDistribution"] if row["view"] == "thermal_full"]
    first = [row for row in rows if row["block"] == 1]
    second = [row for row in rows if row["block"] == 2]
    assert len(first) == len(second) == len(gl.distribution_axes()["thermal_full"])
    assert first[0]["series_ref_name"] == second[0]["series_ref_name"] == "Reference"
    assert (first[0]["series_f_name"], second[0]["series_a_name"], second[0]["series_b_name"]) == ("Case C6", "Case C7", "")
    assert second[0]["value_b"] is None, "an empty slot has no value, not 0"
    # Totals: REF and every case for both groups, nothing cut.
    assert len(payload["ScriptedDistributionTotals"]) == 2 * 8


def test_the_options_say_which_chart_bands_print():
    assert gl.distribution_options(2) == [
        "thermal_full_pair_a", "thermal_full_pair_b", "thermal_excess_pair_a", "thermal_excess_pair_b",
        "voltage_full_alone_a", "voltage_full_alone_b", "voltage_low_pair_a", "voltage_low_pair_b",
        "voltage_high_pair_a", "voltage_high_pair_b"]
    gl.activate_settings({"distribution_arrangement": gl.ARRANGE_STACKED, "distribution_range": gl.RANGE_VIOLATION})
    assert gl.distribution_options(1) == [
        "thermal_excess_alone_a", "thermal_excess_cum_alone_a", "voltage_low_alone_a", "voltage_low_cum_alone_a",
        "voltage_high_alone_a", "voltage_high_cum_alone_a"]
    gl.activate_settings({"distribution_charts": gl.CHARTS_CUMULATIVE, "distribution_range": gl.RANGE_FULL})
    assert gl.distribution_options(1) == ["thermal_full_cum_alone_a"]


def test_the_page_header_carries_the_options_of_the_run():
    import test_cases as tc

    payload, *_ = tc._payload()
    options = payload["ScriptedPageHeader"][0]["report_options"]
    assert options.startswith(",") and options.endswith(",") and ",thermal_full_pair_a," in options


# ---------------------------------------------------------------------------
# Grid assessment
# ---------------------------------------------------------------------------
def _grid_result(case_id, series):
    """A result whose series are (category, name, grid, values)."""
    result = tr._result(case_id, [(category, name, values) for category, name, _grid, values in series])
    grids = {name: grid for _category, name, grid, _values in series}
    for entries in result["by_category"].values():
        for item, _stats in entries:
            item["grid"] = grids[item["element_name"]]
    return result


def _grid_run(case_values):
    reference = _grid_result("REF", [("line", "LA", "North", [50.0] * 4), ("line", "LB", "South", [50.0] * 4)])
    case = _grid_result("C1", [("line", "LA", "North", [50.0] * 4), ("line", "LB", "South", case_values)])
    gl.compare_case(case, reference, [(reference["hours"][0] * 3600.0, (reference["hours"][-1] + 1) * 3600.0)])
    case["outage_checks"] = [("Outage A", gl.OUTAGE_APPLIED, "without load in its window")]
    return gl.judge_cases([reference, case])


def test_a_violation_outside_a_grid_is_not_in_its_verdict():
    results = _grid_run([50.0, 120.0, 50.0, 50.0])
    case = results[1]
    assert gl.technical_verdict(results, case)[0] == gl.VERDICT_NOT_ADMISSIBLE
    assert gl.technical_verdict(results, case, "South")[0] == gl.VERDICT_NOT_ADMISSIBLE
    assert gl.technical_verdict(results, case, "North") == (
        gl.VERDICT_ADMISSIBLE, ["no NEW, WORSENED or remaining violation in the assessed states"], "n-0'")


def test_a_gap_of_the_run_stays_visible_in_every_grid():
    results = _grid_run([50.0, 120.0, 50.0, 50.0])
    case = results[1]
    case["assessment"]["nonconverged_rows"] = 1
    verdict, reasons, _scope = gl.technical_verdict(results, case, "North")
    assert verdict == gl.VERDICT_NOT_CONCLUSIVE
    assert any("results incomplete" in reason for reason in reasons)


def test_the_grid_tables_print_only_the_chosen_grids_and_name_one_outside_the_assessed_equipment():
    results = _grid_run([50.0, 120.0, 50.0, 50.0])
    payload = gl.empty_payload()
    gl._grid_tables(payload, results)
    assert payload["ScriptedGridMatrix"] == [] and payload["ScriptedGridSummary"] == [], "off by default"
    gl.activate_settings({"grid_report": gl.GRID_REPORT_BOTH, "report_grids": ["South", "West"]})
    gl._grid_tables(payload, results)
    matrix = {row["element_name"]: row for row in payload["ScriptedGridMatrix"]}
    assert set(matrix) == {"South", "West"}
    assert matrix["South"]["case_a_text"].startswith(gl.VERDICT_NOT_ADMISSIBLE) and matrix["South"]["violation"] == 1
    assert matrix["West"]["ref_text"].startswith("not assessed") and matrix["West"]["case_a_text"] == "NOT EVALUATED"
    summary = [(row["grid_name"], row["case_name"], row["verdict"]) for row in payload["ScriptedGridSummary"]]
    assert summary == [("South", "Reference", gl.STATE_WITHIN), ("South", "Case C1", gl.VERDICT_NOT_ADMISSIBLE)]
    assert gl.grid_options() == ["grid_overview", "grid_single"]


def test_the_grid_chapter_prints_only_with_the_setting():
    assert "grids" not in gl.included_chapters()
    gl.activate_settings({"grid_report": gl.GRID_REPORT_OVERVIEW})
    assert gl.included_chapters()[-1] == "grids" and gl.grid_options() == ["grid_overview"]
