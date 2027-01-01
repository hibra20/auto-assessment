"""Data contract of the report: tables, their fields and field types."""

from __future__ import annotations

import string

FIELD_TYPES = {'string': 0, 'integer': 1, 'number': 2}

CASE_SLOTS = 6
# The detail report shows three scenarios per block (repeated element and n-1 columns).
DETAIL_SLOTS = 3


# Slot names use letters to keep the tables visible in the PowerFactory report
# database. Numeric slot names are incompatible with that interface. Slot 0 is REF.
SLOT_KEYS = ('ref', 'a', 'b', 'c', 'd', 'e', 'f')


def case_text_field(slot):
    return 'case_{}_text'.format(SLOT_KEYS[slot])


def case_name_field(slot):
    return 'case_{}_name'.format(SLOT_KEYS[slot])


def series_name_field(slot):
    return 'series_{}_name'.format(SLOT_KEYS[slot])


def series_value_field(slot):
    return 'value_{}'.format(SLOT_KEYS[slot])


def _slot_fields(field, kind, first=1, last=CASE_SLOTS):
    return tuple((field(index), kind) for index in range(first, last + 1))


# Tables that compare REF with up to CASE_SLOTS cases side by side. Further cases
# continue in the next block; the headers travel with every row so that no data
# relation is needed.
MATRIX_FIELDS = (
    (("block", "integer"), ("row_order", "integer"), ("element_name", "string"), ("ref_text", "string"))
    + _slot_fields(case_text_field, "string") + _slot_fields(case_name_field, "string")
    + (("col_count", "integer"), ("violation", "integer")))
# The appendix matrices name where each element is (contract 7.2), so that equal names are told apart, and rank
# the elements by their worst value (contract 7.3).
APPENDIX_FIELDS = MATRIX_FIELDS + (("location_text", "string"), ("rank", "integer"))
# Charts that draw REF and up to CASE_SLOTS cases: one fixed series per slot.
SERIES_NAME_FIELDS = _slot_fields(series_name_field, "string", 0)
SERIES_VALUE_FIELDS = _slot_fields(series_value_field, "number", 0)
# The time course of H09 draws two series: the n-1 reference (slot ref) and (n-1)' over every scenario (slot a).
TIME_COURSE_FIELDS = (
    (("time_label", "string"), ("timestamp", "number"), ("chart_title", "string"), ("unit", "string"))
    + SERIES_NAME_FIELDS[:2] + SERIES_VALUE_FIELDS[:2])

CHANGE_FIELDS = (
    ("case_order", "integer"), ("row_order", "integer"), ("case_name", "string"), ("element_name", "string"),
    ("location_text", "string"), ("status", "string"), ("reference_text", "string"), ("case_text", "string"),
    ("reference_hours_text", "string"), ("case_hours_text", "string"), ("change_text", "string"),
    ("change_time", "string"), ("violation", "integer"),
    # Contract 7.6: the two peaks of the assessed time, each with the other side at the same time step.
    ("case_peak_text", "string"), ("case_time", "string"), ("reference_at_case_text", "string"),
    ("peak_change_text", "string"), ("reference_peak_text", "string"), ("reference_time", "string"),
    ("case_at_reference_text", "string"), ("maxima_difference_text", "string"),
    # The path of the element: two elements of one name stay two. Not printed; the page links by it.
    ("element_path", "string"))
CHANGE_TABLES = (('line', 'ScriptedChangeLine'), ('transformer', 'ScriptedChangeTransformer'),
                 ('voltage', 'ScriptedChangeVoltage'))

TABLES = (
    ("ScriptedReportMeta", (
        ("run_id", "string"), ("study_name", "string"), ("study_description", "string"),
        ("model_name", "string"), ("model_version", "string"), ("simulation_start", "string"),
        ("simulation_end", "string"), ("simulation_time_step", "string"), ("generation_date", "string"),
        ("generated_by", "string"), ("run_mode", "string"), ("template_name", "string"),
        ("template_version", "string"), ("data_contract_version", "string"), ("result_name", "string"),
        ("assessment_scope", "string"), ("assessment_status", "string"), ("voltage_limits", "string"),
        ("has_cases", "string"), ("case_source_text", "string"), ("reference_text", "string"), ("qds_mode_text", "string"),
        ("coverage_statement", "string"), ("has_contingency", "string"), ("contingency_text", "string"),
        ("overall_text", "string"), ("critical_note", "string"), ("events_note", "string"), ("empty_tables", "string"),
        # for the HTML report only: the basis of the assessment
        ("powerfactory_version", "string"), ("tool_version", "string"), ("screening_basis_text", "string"))),
    ("ScriptedModelQuality", (
        ("check_id", "string"), ("check_name", "string"), ("status", "string"), ("message", "string"),
        ("affected_element", "string"))),
    ("ScriptedCases", (
        ("case_order", "integer"), ("case_id", "string"), ("case_name", "string"), ("is_reference", "integer"),
        ("simulation_status", "string"), ("period_text", "string"), ("priority", "integer"),
        ("equipment_name", "string"), ("assessment", "string"), ("assessment_detail", "string"),
        ("violation", "integer"), ("case_description", "string"), ("outage_names", "string"),
        ("reference_text", "string"), ("states_text", "string"), ("windows_text", "string"),
        ("coverage_text", "string"), ("provenance_text", "string"))),
    ("ScriptedCaseMetrics", (
        ("case_order", "integer"), ("case_name", "string"), ("max_line_text", "string"),
        ("max_line_element", "string"), ("coincident_delta_text", "string"), ("maxima_difference_text", "string"),
        ("violation_hours_text", "string"), ("voltage_range_text", "string"), ("coverage_text", "string"))),
    ("ScriptedKpis", (
        ("highest_text", "string"), ("highest_caption", "string"), ("highest_violation", "integer"),
        ("delta_text", "string"), ("delta_caption", "string"))),
    ("ScriptedPieLines", (("sort_order", "integer"), ("class_label", "string"), ("element_count", "integer"))),
    ("ScriptedPieTransformers", (
        ("sort_order", "integer"), ("class_label", "string"), ("element_count", "integer"))),
    ("ScriptedCaseCounts", (
        ("case_order", "integer"), ("case_name", "string"), ("line_count", "integer"),
        ("transformer_count", "integer"), ("node_count", "integer"))),
    ("ScriptedLineLoadingBars", (
        ("rank", "integer"), ("element_name", "string"), ("max_value", "number"), ("case_name", "string"),
        ("value_ok", "number"), ("value_warning", "number"), ("value_over", "number"))),
    ("ScriptedCaseComparison", MATRIX_FIELDS),
    ("ScriptedCalculationRuns", (
        ("run_order", "integer"), ("run_id", "string"), ("run_kind", "string"), ("case_name", "string"),
        ("reference_text", "string"), ("period_text", "string"), ("time_steps", "integer"),
        ("elapsed_text", "string"), ("status", "string"), ("provenance_text", "string"), ("result_object", "string"),
        ("result_path", "string"), ("note", "string"))),
    ("ScriptedTopLinesByCase", MATRIX_FIELDS),
    ("ScriptedAppendixLine", APPENDIX_FIELDS),
    ("ScriptedAppendixTransformer", APPENDIX_FIELDS),
    ("ScriptedAppendixVoltage", APPENDIX_FIELDS),
    # --- contract 7.0: statistics of the reporting core (main report H02-H10, detail report D01-D12)
    ("ScriptedCaseStatistics", (
        ("case_order", "integer"), ("case_name", "string"), ("level", "string"), ("assessment", "string"),
        ("critical_lines", "integer"), ("critical_transformers", "integer"), ("critical_nodes", "integer"),
        ("new_elements", "integer"), ("worsened_elements", "integer"), ("new_events", "integer"), ("worsened_events", "integer"),
        ("preexisting_events", "integer"), ("improved_events", "integer"), ("resolved_events", "integer"),
        ("quality_events", "integer"), ("critical_contingencies", "integer"), ("critical_times", "integer"),
        ("episodes", "integer"), ("events_text", "string"), ("contingencies_text", "string"), ("times_text", "string"),
        ("completeness_text", "string"), ("violation", "integer"))),
    ("ScriptedCaseStatusCounts", (
        ("case_order", "integer"), ("case_name", "string"), ("new_count", "integer"), ("worsened_count", "integer"),
        ("improved_count", "integer"), ("resolved_count", "integer"))),
    ("ScriptedCoverage", (
        ("case_order", "integer"), ("case_name", "string"), ("level", "string"), ("times_requested", "integer"),
        ("times_calculated", "integer"), ("contingencies_defined", "integer"), ("contingencies_applicable", "integer"),
        ("pairs_examined", "integer"), ("pairs_not_applicable", "integer"), ("pairs_failed", "integer"),
        ("pairs_missing", "integer"), ("cells_required", "integer"), ("cells_evaluated", "integer"),
        ("failed_cells", "integer"), ("not_evaluated_cells", "integer"), ("not_applicable_cells", "integer"),
        ("not_comparable_cells", "integer"), ("coverage_text", "string"), ("violation", "integer"),
        # Contract 7.6: evaluated of the applicable values (expected without the not applicable ones).
        ("applicable_cells", "integer"), ("evaluated_share_text", "string"), ("open_share_text", "string"),
        ("screened_out_cells", "integer"), ("contingencies_selected", "integer"), ("pairs_theoretical", "integer"),
        ("pairs_applicable_case", "integer"), ("pairs_applicable_reference", "integer"),
        ("pairs_screened_out", "integer"), ("pairs_not_compared", "integer"), ("times_present", "integer"),
        ("times_converged", "integer"), ("times_comparable", "integer"), ("times_in_window", "integer"),
        ("times_usable_in_window", "integer"),
        # for the HTML report only: the pairs of the n-1 reference on its own
        ("reference_pairs_calculated", "integer"), ("reference_pairs_not_applicable", "integer"),
        ("reference_pairs_screened_out", "integer"), ("reference_pairs_not_needed", "integer"),
        ("reference_pairs_failed", "integer"), ("reference_pairs_missing", "integer"))),
    ("ScriptedScope", (
        ("case_order", "integer"), ("case_name", "string"), ("level", "string"), ("grid_name", "string"),
        ("voltage_level", "string"), ("element_class", "string"), ("monitored", "integer"), ("critical", "integer"),
        ("incomplete", "integer"))),
    ("ScriptedOutageWindows", (
        ("row_order", "integer"), ("case_order", "integer"), ("case_name", "string"), ("outage_name", "string"),
        ("outage_path", "string"), ("equipment_name", "string"), ("start_text", "string"), ("end_text", "string"),
        ("start_hours", "number"), ("end_hours", "number"), ("gantt_label", "string"), ("duration_hours", "number"),
        ("duration_text", "string"))),
    ("ScriptedReferenceFindings", (
        ("row_order", "integer"), ("level", "string"), ("criterion_order", "integer"), ("main_rank", "integer"),
        ("element_name", "string"), ("element_type", "string"), ("grid_name", "string"), ("criterion", "string"),
        ("value_text", "string"), ("limit_text", "string"), ("violation_text", "string"), ("time_label", "string"),
        ("contingency_name", "string"), ("status", "string"), ("source_text", "string"), ("violation", "integer"))),
    ("ScriptedCriticalLines", MATRIX_FIELDS),
    ("ScriptedCriticalTransformers", MATRIX_FIELDS),
    ("ScriptedCriticalNodes", MATRIX_FIELDS),
    ("ScriptedDetailLines", MATRIX_FIELDS),
    ("ScriptedDetailTransformers", MATRIX_FIELDS),
    ("ScriptedDetailVoltageLow", MATRIX_FIELDS),
    ("ScriptedDetailVoltageHigh", MATRIX_FIELDS),
    ("ScriptedClassificationMatrix", MATRIX_FIELDS),
    ("ScriptedContingencyRegister", (
        ("case_order", "integer"), ("case_name", "string"), ("row_order", "integer"), ("level", "string"),
        ("contingency_name", "string"), ("equipment_name", "string"), ("examined_times", "integer"),
        ("not_applicable_times", "integer"), ("failed_times", "integer"), ("missing_times", "integer"),
        ("affected_elements", "integer"), ("critical_times", "integer"), ("new_events", "integer"),
        ("worsened_events", "integer"), ("violation_events", "integer"), ("worst_text", "string"), ("violation", "integer"),
        # Contract 7.6: every defined contingency, with what is known about it.
        ("status_text", "string"), ("study_times", "integer"), ("applicable_times", "integer"),
        ("worst_new_text", "string"), ("worst_worsened_text", "string"),
        # for the HTML report only: on which side the DC screening calculated it
        ("selection_text", "string"))),
    ("ScriptedContingencyRanking", (("rank", "integer"), ("contingency_name", "string"), ("finding_count", "integer"))),
    ("ScriptedContingencyEvents", (
        ("case_order", "integer"), ("case_name", "string"), ("row_order", "integer"), ("level", "string"),
        ("main_rank", "integer"), ("criterion_order", "integer"), ("time_label", "string"), ("contingency_name", "string"),
        ("phase", "string"), ("element_name", "string"), ("element_type", "string"), ("criterion", "string"), ("unit", "string"),
        ("reference_text", "string"), ("scenario_text", "string"), ("limit_text", "string"), ("violation_text", "string"),
        ("change_text", "string"), ("status", "string"), ("source_text", "string"),
        ("violation", "integer"),
        ("element_path", "string"), ("excess", "number"), ("scenario_value", "number"), ("reference_value", "number"),
        ("limit_value", "number"), ("change_value", "number"))),
    ("ScriptedContingencyEpisodes", (
        ("case_order", "integer"), ("case_name", "string"), ("row_order", "integer"), ("level", "string"),
        ("contingency_name", "string"), ("element_name", "string"), ("element_type", "string"), ("criterion", "string"),
        ("phase", "string"), ("status", "string"), ("first_text", "string"), ("last_text", "string"), ("points", "integer"),
        ("peak_text", "string"), ("peak_time", "string"), ("source_text", "string"), ("violation", "integer"),
        ("peak", "number"))),
    ("ScriptedQualityRegister", (
        ("row_order", "integer"), ("case_order", "integer"), ("case_name", "string"), ("level", "string"),
        ("status", "string"), ("cause", "string"), ("contingency_name", "string"), ("time_text", "string"),
        ("cells", "integer"), ("violation", "integer"))),
    ("ScriptedTimeCriticality", TIME_COURSE_FIELDS),
    ("ScriptedTimeMatrix", MATRIX_FIELDS),
    ("ScriptedAssessmentSettings", (
        ("row_order", "integer"), ("section", "string"), ("setting_key", "string"), ("label", "string"),
        ("value_text", "string"), ("unit", "string"), ("origin", "string"), ("status", "string"))),
    ("ScriptedResultProvenance", (
        ("row_order", "integer"), ("level", "string"), ("case_name", "string"), ("object_name", "string"),
        ("object_path", "string"), ("content_text", "string"), ("status", "string"))),
    # Contract 7.2, tabular report: every fact about a case in one row, and the n-0 violation episodes.
    ("ScriptedCaseSummary", (
        ("case_order", "integer"), ("case_id", "string"), ("case_name", "string"), ("assessment", "string"),
        ("assessment_reason", "string"), ("max_loading_text", "string"), ("max_loading_element", "string"),
        ("max_loading_location", "string"), ("max_loading_time", "string"), ("coincident_delta_text", "string"),
        ("coincident_delta_element", "string"), ("coincident_delta_time", "string"),
        ("maxima_difference_text", "string"), ("lines_text", "string"), ("transformers_text", "string"),
        ("nodes_text", "string"), ("violation_hours_text", "string"), ("voltage_range_text", "string"),
        ("coverage_text", "string"), ("nminus_text", "string"), ("violation", "integer"))),
    ("ScriptedEpisodes", (
        ("case_order", "integer"), ("row_order", "integer"), ("row_kind", "string"), ("case_name", "string"),
        ("element_name", "string"), ("location_text", "string"), ("element_type", "string"), ("criterion", "string"),
        ("start_text", "string"), ("end_text", "string"), ("duration_text", "string"), ("peak_text", "string"),
        ("peak_time", "string"), ("reference_text", "string"), ("delta_text", "string"), ("status", "string"),
        ("violation", "integer"),
        ("element_path", "string"))),
    # Contract 7.3: lines and transformers over their limit per case, counted by the share of the period over it.
    ("ScriptedTimeShare", (
        ("case_order", "integer"), ("case_name", "string"), ("share_low", "integer"), ("share_mid", "integer"),
        ("share_high", "integer"), ("share_top", "integer"))),
    # One row per planning case and element that violates its limit in REF or in the case (tabular report).
    ("ScriptedChangeLine", CHANGE_FIELDS),
    ("ScriptedChangeTransformer", CHANGE_FIELDS),
    ("ScriptedChangeVoltage", CHANGE_FIELDS),
    # Contract 7.4: n-1 per case, and one row per element and quantity beyond its limit after a contingency.
    ("ScriptedNminusSummary", (
        ("case_order", "integer"), ("case_name", "string"), ("level_text", "string"), ("new_count", "string"),
        ("worsened_count", "string"), ("preexisting_count", "string"), ("improved_count", "string"),
        ("resolved_count", "string"), ("open_count", "string"), ("basis_text", "string"), ("violation", "integer"),
        # Contract 7.6: elements with at least one such finding, whatever their first status is.
        ("any_new_count", "string"), ("any_worsened_count", "string"))),
    ("ScriptedNminusElement", (
        ("case_order", "integer"), ("row_order", "integer"), ("case_name", "string"), ("element_name", "string"),
        ("element_type", "string"), ("criterion", "string"), ("status", "string"), ("contingency_name", "string"),
        ("time_label", "string"), ("reference_text", "string"), ("case_text", "string"), ("limit_text", "string"),
        ("change_text", "string"), ("violation", "integer"),
        # Contract 7.6: what else was observed at the element, so that its first status hides nothing.
        ("observed_text", "string"), ("worst_text", "string"), ("worst_new_text", "string"),
        ("worst_worsened_text", "string"), ("increase_text", "string"),
        ("element_path", "string"), ("excess", "number"),
        # how often the element is critical: for the HTML report only
        ("critical_contingencies", "integer"), ("critical_times", "integer"),
        # the finding with the largest deterioration against n-1 at one study time
        ("increase", "number"), ("increase_time", "string"), ("increase_contingency", "string"),
        ("increase_case_text", "string"), ("increase_reference_text", "string"),
        ("increase_change_text", "string"))),
    # Contract 7.6: how far the elements that matter stay from their limit; rank 1 is the smallest reserve of a type.
    ("ScriptedReserves", (
        ("case_order", "integer"), ("row_order", "integer"), ("rank_in_group", "integer"), ("case_name", "string"),
        ("level", "string"), ("element_name", "string"), ("element_type", "string"),
        ("thermal_reserve_text", "string"), ("lower_reserve_text", "string"), ("upper_reserve_text", "string"),
        ("value_text", "string"), ("limit_text", "string"), ("warning_text", "string"), ("time_text", "string"),
        ("change_text", "string"), ("contingency_name", "string"), ("violation", "integer"))),
    # Contract 7.6: the stretches of time with one set of active planned outages, and the hours of each case.
    ("ScriptedOutageStates", (
        ("case_order", "integer"), ("row_order", "integer"), ("case_name", "string"), ("state_text", "string"),
        ("start_text", "string"), ("end_text", "string"), ("duration_text", "string"),
        ("outage_count_text", "string"), ("outage_text", "string"), ("equipment_text", "string"),
        ("step_count_text", "string"), ("violation_text", "string"), ("caused_text", "string"),
        ("nminus_time_count_text", "string"), ("nminus_violation_text", "string"), ("nminus_caused_text", "string"),
        ("contingency_name", "string"), ("quality_text", "string"), ("violation", "integer"),
        # For the HTML report: the extremes of the state before and after a contingency, and apart from each other what
        # was calculated, compared and screened.
        ("max_line_text", "string"), ("max_transformer_text", "string"), ("min_voltage_text", "string"),
        ("max_voltage_text", "string"), ("nminus_max_line_text", "string"), ("nminus_max_transformer_text", "string"),
        ("nminus_min_voltage_text", "string"), ("nminus_max_voltage_text", "string"), ("valid_steps_text", "string"),
        ("n0_quality_text", "string"), ("nminus_quality_text", "string"), ("comparability_text", "string"),
        ("screening_text", "string"), ("elements_text", "string"), ("nminus_elements_text", "string"),
        ("element_keys", "string"))),
    ("ScriptedDurations", (
        ("case_order", "integer"), ("case_name", "string"), ("period_text", "string"),
        ("outage_window_text", "string"), ("violation_hours_text", "string"),
        ("window_violation_hours_text", "string"), ("new_hours_text", "string"), ("worsened_hours_text", "string"),
        ("element_hours_text", "string"), ("period_share_text", "string"), ("window_share_text", "string"),
        ("nminus_time_count_text", "string"), ("nminus_critical_count_text", "string"),
        ("nminus_new_count_text", "string"), ("violation", "integer"),
        # for the HTML report only: what is counted apart from the hours
        ("affected_elements_text", "string"), ("events_text", "string"), ("episodes_text", "string"),
        ("critical_steps_text", "string"), ("nminus_contingency_count_text", "string"))),
    # Contract 7.6: per case and level the absolute state, the effect of the planned outages and the completeness.
    ("ScriptedCaseOverview", (
        ("case_order", "integer"), ("row_order", "integer"), ("case_name", "string"), ("level", "string"),
        ("summary_text", "string"), ("absolute_text", "string"), ("impact_text", "string"),
        ("completeness_text", "string"), ("max_line_text", "string"), ("max_line_element", "string"),
        ("max_transformer_text", "string"), ("max_transformer_element", "string"), ("min_voltage_text", "string"),
        ("min_voltage_element", "string"), ("max_voltage_text", "string"), ("max_voltage_element", "string"),
        ("critical_text", "string"), ("new_text", "string"), ("worsened_text", "string"),
        ("contingency_name", "string"), ("contingency_count_text", "string"), ("time_count_text", "string"),
        ("violation_hours_text", "string"), ("coverage_text", "string"), ("period_text", "string"),
        ("gap_text", "string"), ("limitation_text", "string"), ("violation", "integer"))),
    # Contract 7.5: which hours n-1 and (n-1)' were calculated for, one row per case, level and day.
    ("ScriptedNminusHours", (
        ("case_order", "integer"), ("row_order", "integer"), ("case_name", "string"), ("day_text", "string"),
        ("level_text", "string"), ("defined_text", "string"),
        *(("hour_" + letter, "string") for letter in string.ascii_lowercase[:24]),
        *(("state_" + letter, "string") for letter in string.ascii_lowercase[:24]))),
    # Contract 7.7: what stands in every page header. A table of its own, because the bands that filter ScriptedReportMeta
    # leave it empty for everything printed after them.
    ("ScriptedReportHeader", (("run_id", "string"), ("study_name", "string"), ("model_name", "string"))),
)
REQUIRED_FIELDS = {
    "ScriptedReportHeader": ("run_id", "study_name", "model_name"),
    "ScriptedReserves": ("case_order", "case_name", "level", "element_name", "value_text", "limit_text"),
    "ScriptedOutageStates": ("case_order", "case_name", "state_text", "start_text", "end_text", "outage_text"),
    "ScriptedDurations": ("case_order", "case_name", "period_text"),
    "ScriptedCaseOverview": (
        "case_order", "row_order", "case_name", "level", "summary_text", "absolute_text", "completeness_text", "violation"),
    "ScriptedNminusHours": ("case_order", "row_order", "case_name", "day_text", "level_text"),
    "ScriptedNminusSummary": ("case_order", "case_name", "basis_text", "violation"),
    "ScriptedNminusElement": ("case_order", "row_order", "case_name", "element_name", "status", "violation"),
    "ScriptedChangeLine": ("case_order", "row_order", "case_name", "element_name", "status", "violation"),
    "ScriptedChangeTransformer": ("case_order", "row_order", "case_name", "element_name", "status", "violation"),
    "ScriptedChangeVoltage": ("case_order", "row_order", "case_name", "element_name", "status", "violation"),
    "ScriptedReportMeta": (
        "run_id", "study_name", "model_name", "model_version", "generation_date", "generated_by", "run_mode",
        "template_name", "template_version", "data_contract_version", "result_name", "assessment_scope",
        "assessment_status", "voltage_limits", "has_cases", "case_source_text", "reference_text",
        "qds_mode_text", "coverage_statement", "has_contingency", "contingency_text"),
    "ScriptedModelQuality": ("check_id", "check_name", "status", "message"),
    "ScriptedCases": ("case_order", "case_id", "case_name", "is_reference", "simulation_status", "assessment",
                      "violation"),
    "ScriptedCaseMetrics": ("case_order", "case_name", "max_line_text", "coincident_delta_text",
                            "maxima_difference_text", "voltage_range_text"),
    "ScriptedKpis": ("highest_text", "highest_caption", "delta_text", "delta_caption"),
    "ScriptedPieLines": ("sort_order", "class_label", "element_count"),
    "ScriptedPieTransformers": ("sort_order", "class_label", "element_count"),
    "ScriptedCaseCounts": ("case_order", "case_name", "line_count", "transformer_count", "node_count"),
    "ScriptedLineLoadingBars": ("rank", "element_name", "max_value"),
    "ScriptedCaseComparison": ("block", "row_order", "element_name", "ref_text", "col_count", "violation"),
    "ScriptedCalculationRuns": ("run_order", "run_id", "run_kind", "case_name", "status"),
    "ScriptedTopLinesByCase": ("block", "row_order", "element_name", "ref_text", "col_count", "violation"),
    "ScriptedAppendixLine": ("block", "row_order", "element_name", "ref_text", "col_count", "violation"),
    "ScriptedAppendixTransformer": ("block", "row_order", "element_name", "ref_text", "col_count", "violation"),
    "ScriptedAppendixVoltage": ("block", "row_order", "element_name", "ref_text", "col_count", "violation"),
    "ScriptedCaseStatistics": ("case_order", "case_name", "level", "assessment", "violation"),
    "ScriptedCaseStatusCounts": ("case_order", "case_name"),
    "ScriptedCoverage": ("case_order", "case_name", "level", "coverage_text"),
    "ScriptedScope": ("case_order", "case_name", "level", "element_class"),
    "ScriptedOutageWindows": ("row_order", "case_name", "outage_name"),
    "ScriptedReferenceFindings": ("row_order", "level", "element_name", "criterion", "status"),
    "ScriptedCriticalLines": ("block", "row_order", "element_name", "ref_text", "col_count", "violation"),
    "ScriptedCriticalTransformers": ("block", "row_order", "element_name", "ref_text", "col_count", "violation"),
    "ScriptedCriticalNodes": ("block", "row_order", "element_name", "ref_text", "col_count", "violation"),
    "ScriptedDetailLines": ("block", "row_order", "element_name", "ref_text", "col_count", "violation"),
    "ScriptedDetailTransformers": ("block", "row_order", "element_name", "ref_text", "col_count", "violation"),
    "ScriptedDetailVoltageLow": ("block", "row_order", "element_name", "ref_text", "col_count", "violation"),
    "ScriptedDetailVoltageHigh": ("block", "row_order", "element_name", "ref_text", "col_count", "violation"),
    "ScriptedClassificationMatrix": ("block", "row_order", "element_name", "ref_text", "col_count", "violation"),
    "ScriptedTimeMatrix": ("block", "row_order", "element_name", "ref_text", "col_count", "violation"),
    "ScriptedContingencyRegister": ("case_order", "case_name", "row_order", "contingency_name"),
    "ScriptedContingencyRanking": ("rank", "contingency_name", "finding_count"),
    "ScriptedContingencyEvents": ("case_order", "case_name", "row_order", "element_name", "status"),
    "ScriptedContingencyEpisodes": ("case_order", "case_name", "row_order", "element_name", "status"),
    "ScriptedQualityRegister": ("row_order", "case_name", "status", "cause"),
    "ScriptedTimeCriticality": ("time_label", "timestamp", "series_ref_name"),
    "ScriptedAssessmentSettings": ("row_order", "setting_key", "label"),
    "ScriptedResultProvenance": ("row_order", "level", "case_name", "object_name"),
    "ScriptedCaseSummary": ("case_order", "case_id", "case_name", "assessment", "violation"),
    # A case row carries only its case name, an episode row no case name.
    "ScriptedEpisodes": ("case_order", "row_order", "row_kind", "violation"),
    "ScriptedTimeShare": ("case_order", "case_name", "share_low", "share_mid", "share_high", "share_top"),
}

# Fields the builders compute for the script itself (summaries, log, checks) that no template shows: they are not
# declared to PowerFactory and never written, so the report database holds only what the two reports print.
DETAIL_MATRICES = ("ScriptedDetailLines", "ScriptedDetailTransformers", "ScriptedDetailVoltageLow", "ScriptedDetailVoltageHigh",
                   "ScriptedClassificationMatrix")
UNPUBLISHED_FIELDS = {
    "ScriptedReportMeta": ("study_description", "voltage_limits", "has_cases", "has_contingency",
                           "powerfactory_version", "tool_version", "screening_basis_text"),
    "ScriptedModelQuality": ("check_id",),
    "ScriptedCases": ("case_id", "is_reference", "simulation_status", "case_description", "windows_text"),
    "ScriptedCaseMetrics": ("coverage_text",),
    # The bars draw the three class values; the maximum and the window end stay the script's own figures.
    "ScriptedLineLoadingBars": ("case_name", "max_value"),
    "ScriptedOutageWindows": ("end_hours",),
    "ScriptedCalculationRuns": ("reference_text", "period_text", "provenance_text"),
    "ScriptedTopLinesByCase": ("violation",),
    "ScriptedCaseStatistics": ("new_events", "worsened_events", "preexisting_events", "improved_events", "resolved_events",
                               "quality_events", "critical_contingencies", "critical_times", "episodes"),
    "ScriptedCoverage": ("pairs_examined", "pairs_not_applicable", "pairs_failed", "pairs_missing",
                         "contingencies_selected", "pairs_theoretical", "pairs_applicable_case",
                         "pairs_applicable_reference", "pairs_screened_out", "pairs_not_compared", "times_present",
                         "times_converged", "times_comparable", "times_in_window", "times_usable_in_window",
                         "reference_pairs_calculated", "reference_pairs_not_applicable", "reference_pairs_screened_out",
                         "reference_pairs_not_needed", "reference_pairs_failed", "reference_pairs_missing"),
    "ScriptedReferenceFindings": ("status", "source_text"),
    "ScriptedContingencyRegister": ("violation_events", "selection_text", "unread_element_keys", "unread_times",
                                    "equipment_keys"),
    "ScriptedContingencyEvents": ("phase", "unit", "source_text", "element_type", "element_path", "excess",
                                  "scenario_value", "reference_value", "limit_value", "change_value"),
    "ScriptedEpisodes": ("element_path",),
    "ScriptedNminusElement": ("element_path", "excess", "critical_contingencies", "critical_times", "increase",
                              "increase_time", "increase_contingency", "increase_case_text", "increase_reference_text",
                              "increase_change_text"),
    "ScriptedChangeLine": ("element_path",),
    "ScriptedChangeTransformer": ("element_path",),
    "ScriptedChangeVoltage": ("element_path",),
    "ScriptedContingencyEpisodes": ("phase", "source_text", "element_type", "peak"),
    "ScriptedTimeCriticality": ("chart_title", "unit"),
    "ScriptedOutageStates": (
        "max_line_text", "max_transformer_text", "min_voltage_text", "max_voltage_text", "nminus_max_line_text",
        "nminus_max_transformer_text", "nminus_min_voltage_text", "nminus_max_voltage_text", "valid_steps_text",
        "n0_quality_text", "nminus_quality_text", "comparability_text", "screening_text", "elements_text",
        "nminus_elements_text", "element_keys"),
    "ScriptedAssessmentSettings": ("setting_key",),
    "ScriptedDurations": ("affected_elements_text", "events_text", "episodes_text", "critical_steps_text",
                          "nminus_contingency_count_text"),
}
UNPUBLISHED_FIELDS.update({name: tuple(field(slot) for slot in range(DETAIL_SLOTS + 1, CASE_SLOTS + 1)
                                       for field in (case_text_field, case_name_field)) for name in DETAIL_MATRICES})
TABLES = tuple((name, tuple(item for item in fields if item[0] not in UNPUBLISHED_FIELDS.get(name, ()))) for name, fields in TABLES)
REQUIRED_FIELDS = {name: tuple(field for field in fields if field not in UNPUBLISHED_FIELDS.get(name, ()))
                   for name, fields in REQUIRED_FIELDS.items()}
