# Inventar der Designer-Seiten

Erzeugt von `ui/inventory_designer_pages.py` aus `designer-pages/` (22 Seiten, 2 Berichte, 85 Datenquellen in den Dictionaries). Nicht von Hand bearbeiten. Englisch: [../DESIGNER_INVENTORY.md](../DESIGNER_INVENTORY.md).

## Übersicht

| Bericht | Datei | Titel / Zweck | Datenquellen | Tabellen | Diagramme | Größe |
|---|---|---|---|---|---|---|
| Gridlens | 00_Cover.pg | Network State and Planned Outage Analysis | 4 | 2 | 0 | 29.7 × 21 cm, Landscape |
| Gridlens | 01_Summary.pg | Executive Summary | 4 | 2 | 0 | 29.7 × 21 cm, Landscape |
| Gridlens | 02_Matrix.pg | Network State Matrix | 3 | 1 | 0 | 29.7 × 21 cm, Landscape |
| Gridlens | 03_Cases.pg | Planned Outages | 4 | 2 | 1 | 29.7 × 21 cm, Landscape |
| Gridlens | 04_Assessment.pg | Thermal Assessment | 43 | 6 | 69 | 29.7 × 21 cm, Landscape |
| Gridlens | 05_Contingency.pg | Contingency Assessment | 9 | 5 | 1 | 29.7 × 21 cm, Landscape |
| Gridlens | 06_Quality.pg | Outage Effectiveness | 6 | 3 | 0 | 29.7 × 21 cm, Landscape |
| Gridlens | 07_Method.pg | Methodology and Evidence | 6 | 3 | 0 | 29.7 × 21 cm, Landscape |
| Gridlens | 08_Grids.pg | Grid Assessment | 4 | 25 | 0 | 29.7 × 21 cm, Landscape |
| Gridlens | 20_Registerelements.pg | Technical Registers | 5 | 4 | 0 | 29.7 × 21 cm, Landscape |
| Gridlens | 21_Registercontingencies.pg | Elements with n-1 findings over all planning cases (complete) | 9 | 31 | 0 | 29.7 × 21 cm, Landscape |
| Gridlens | 22_Registertime.pg | n-0 violation episodes of REF and the planning cases (complete) | 4 | 10 | 0 | 29.7 × 21 cm, Landscape |
| Gridlens | 23_Registerrecords.pg | Planning cases and their definition | 8 | 6 | 0 | 29.7 × 21 cm, Landscape |
| Gridlens | 24_Registermethod.pg | Method details | 2 | 0 | 0 | 29.7 × 21 cm, Landscape |
| Compat | 00_Cover.pg | Compatibility Test Report | 2 | 1 | 0 | 29.7 × 21 cm, Landscape |
| Compat | 01_Contents.pg | Contents | 3 | 2 | 0 | 29.7 × 21 cm, Landscape |
| Compat | 02_Mandatory.pg | Mandatory Chapter | 2 | 1 | 0 | 29.7 × 21 cm, Landscape |
| Compat | 03_Optional.pg | Optional Chapter | 2 | 1 | 0 | 29.7 × 21 cm, Landscape |
| Compat | 04_Register.pg | Multi-sheet Register | 3 | 2 | 0 | 29.7 × 21 cm, Landscape |
| Compat | 05_Empty.pg | Empty Register | 3 | 2 | 0 | 29.7 × 21 cm, Landscape |
| Compat | 06_Chart.pg | Chart | 3 | 1 | 1 | 29.7 × 21 cm, Landscape |
| Compat | 07_Checklist.pg | Checklist | 2 | 1 | 0 | 29.7 × 21 cm, Landscape |

## Dictionaries

| Bericht | Datenquellen | Spalten | SHA-256 (erste 12) | gleich wie |
|---|---|---|---|---|
| Gridlens | 79 | 1193 | 4221e093035b | – |
| Compat | 6 | 29 | 500b41485e37 | – |

## Gridlens · 00_Cover.pg

- **Titel / Zweck**: Network State and Planned Outage Analysis
- **Seite**: 29.7 × 21 cm, Landscape · Ränder (links, oben, rechts, unten): 1.5,1.2,1.5,1.2
- **Kopfzeile**: NETWORK STATE AND PLANNED OUTAGE ANALYSIS \| Study: {ScriptedPageHeader.study_name}  \|  Model: {ScriptedPageHeader.model_name}  \|  Run: {ScriptedPageHeader.run_id}
- **Fußzeile**: PRE-ASSESSMENT \| NOT FOR OPERATIONAL USE  ·  {ScriptedPageHeader.template_version} · contract {ScriptedPageHeader.data_contract_version} · publisher {ScriptedPageHeader.publisher_version} \| Page {PageNumber} of {TotalPageCount}
- **Lesezeichen**: Cover and Scope
- **Verweise**: #{ScriptedChapters.title}
- **Abhängig von**: ScriptedChapters, ScriptedPageHeader, ScriptedReportMeta, ScriptedScopeTotals
- **Verwendete Felder**: ScriptedChapters: chapter_id, included, number_text, profile_text, title; ScriptedPageHeader: data_contract_version, model_name, publisher_version, report_profile, run_id, study_name, template_version; ScriptedReportMeta: assessment_scope, assessment_status, case_source_text, contingency_text, coverage_statement, empty_tables, generated_by, generation_date, model_name, model_version, qds_mode_text, reference_text, result_name, run_mode, simulation_end, simulation_start, simulation_time_step, study_name; ScriptedScopeTotals: critical_text, element_class, grids_text, incomplete, level, monitored
- **Ausdrücke**: {GetAnchorPageNumber(ScriptedChapters.chapter_id)} {PageNumber} {TotalPageCount}
- **Bedingte Formatierung**: 0 Bedingung(en), Farben keine
- **Schriften**: Segoe UI,9 (24), Segoe UI,8 (11), Segoe UI,8,Bold (10), Segoe UI,11,Bold (3), Segoe UI,7.5 (3), Segoe UI,8.5,Bold (1), Segoe UI,30,Bold (1), Segoe UI,13 (1), Segoe UI,8.5 (1)
- **PowerFactory-Kompatibilität**: kein GroupHeaderBand; Feldnamen ohne Ziffern; leere Listen selbstschließend; 1 C#-Ausdruck/Ausdrücke (PowerFactory kompiliert); eingebettetes Logo 54 kB

**Bänder**

| Band | Art | Datenquelle | Filter | Sortierung | CanBreak | PrintOnAllPages |
|---|---|---|---|---|---|---|
| G00_1_BandCover (25 Texte) | DataBand | ScriptedReportMeta | – | – | Standard | – |
| G00_2_Quality_SubheadingBand (1 Texte) | HeaderBand | – | – | – | Standard | False |
| G00_3_Quality_HeaderBand (4 Texte) | HeaderBand | – | – | – | Standard | Standard |
| G00_4_Quality_DataBand (4 Texte) | DataBand | ScriptedChapters | ScriptedChapters.included == "1" | – | True | – |
| G00_5_Quality_SubheadingBand (1 Texte) | HeaderBand | – | – | – | Standard | False |
| G00_6_MethodLevels_Band (1 Texte) | DataBand | ScriptedReportMeta | – | – | Standard | – |
| G00_7_Quality_HeaderBand (6 Texte) | HeaderBand | – | – | – | Standard | Standard |
| G00_8_Quality_DataBand (6 Texte) | DataBand | ScriptedScopeTotals | – | – | True | – |
| G00_9_OverloadCountsNone_Band (1 Texte) | DataBand | ScriptedReportMeta | ScriptedReportMeta.empty_tables.Contains(",ScriptedScopeTotals,") | – | Standard | – |

## Gridlens · 01_Summary.pg

- **Titel / Zweck**: Executive Summary – What the planned outages change, what is already there and how complete the evaluation is; technical findings, no operational release.
- **Seite**: 29.7 × 21 cm, Landscape · Ränder (links, oben, rechts, unten): 1.5,1.2,1.5,1.2
- **Kopfzeile**: NETWORK STATE AND PLANNED OUTAGE ANALYSIS \| Study: {ScriptedPageHeader.study_name}  \|  Model: {ScriptedPageHeader.model_name}  \|  Run: {ScriptedPageHeader.run_id}
- **Fußzeile**: PRE-ASSESSMENT \| NOT FOR OPERATIONAL USE  ·  {ScriptedPageHeader.template_version} · contract {ScriptedPageHeader.data_contract_version} · publisher {ScriptedPageHeader.publisher_version} \| Page {PageNumber} of {TotalPageCount}
- **Lesezeichen**: Executive Summary
- **Verweise**: keine
- **Abhängig von**: ScriptedFindingClasses, ScriptedKpis, ScriptedPageHeader, ScriptedReportMeta
- **Verwendete Felder**: ScriptedFindingClasses: area, cases_text, count_text, finding_class, read_in, violation; ScriptedKpis: delta_caption, delta_text, highest_caption, highest_text, highest_violation; ScriptedPageHeader: data_contract_version, model_name, publisher_version, run_id, study_name, template_version; ScriptedReportMeta: overall_text
- **Ausdrücke**: {PageNumber} {TotalPageCount}
- **Bedingte Formatierung**: 3 Bedingung(en), Farben 122:86:0, 145:13:48, 248:222:230, 255:232:237, 255:243:205
- **Schriften**: Segoe UI,9 (7), Segoe UI,8 (6), Segoe UI,8,Bold (5), Segoe UI,16,Bold (2), Segoe UI,7.5 (2), Segoe UI,8.5,Bold (1), Segoe UI,15,Bold (1), Segoe UI,11,Bold (1)
- **PowerFactory-Kompatibilität**: kein GroupHeaderBand; Feldnamen ohne Ziffern; leere Listen selbstschließend; eingebettetes Logo 27 kB

**Bänder**

| Band | Art | Datenquelle | Filter | Sortierung | CanBreak | PrintOnAllPages |
|---|---|---|---|---|---|---|
| G01_1_quality_TitleBand (3 Texte) | DataBand | ScriptedReportMeta | – | – | Standard | – |
| G01_2_KpiBand (4 Texte) | DataBand | ScriptedKpis | – | – | Standard | – |
| G01_3_OverallText_Band (1 Texte) | DataBand | ScriptedReportMeta | – | – | Standard | – |
| G01_4_Quality_SubheadingBand (1 Texte) | HeaderBand | – | – | – | Standard | False |
| G01_5_Quality_HeaderBand (5 Texte) | HeaderBand | – | – | – | Standard | Standard |
| G01_6_Quality_DataBand (5 Texte) | DataBand | ScriptedFindingClasses | – | – | True | – |

## Gridlens · 02_Matrix.pg

- **Titel / Zweck**: Network State Matrix – Each network state assessed on its own against the limits, and what the planned outage changes; n-0 of the reference network is the same for every case. Technical findings only, no operational release. A state without a violation but with missing results (time steps, load flows, n-1 cells) reads INCOMPLETE, never WITHIN LIMITS.
- **Seite**: 29.7 × 21 cm, Landscape · Ränder (links, oben, rechts, unten): 1.5,1.2,1.5,1.2
- **Kopfzeile**: NETWORK STATE AND PLANNED OUTAGE ANALYSIS \| Study: {ScriptedPageHeader.study_name}  \|  Model: {ScriptedPageHeader.model_name}  \|  Run: {ScriptedPageHeader.run_id}
- **Fußzeile**: PRE-ASSESSMENT \| NOT FOR OPERATIONAL USE  ·  {ScriptedPageHeader.template_version} · contract {ScriptedPageHeader.data_contract_version} · publisher {ScriptedPageHeader.publisher_version} \| Page {PageNumber} of {TotalPageCount}
- **Lesezeichen**: Network State Matrix
- **Verweise**: keine
- **Abhängig von**: ScriptedPageHeader, ScriptedReportMeta, ScriptedStateMatrix
- **Verwendete Felder**: ScriptedPageHeader: data_contract_version, included_chapters, model_name, publisher_version, run_id, study_name, template_version; ScriptedReportMeta: empty_tables; ScriptedStateMatrix: assessed_states, case_name, case_order, contingency_change_text, nminus_status, nminus_text, outage_change_text, prime_status, prime_text, ref_status, ref_text, reference_vertical_text, scenario_status, scenario_text, scenario_vertical_text, technical_verdict, verdict_reasons, verdict_text
- **Ausdrücke**: {PageNumber} {TotalPageCount}
- **Bedingte Formatierung**: 24 Bedingung(en), Farben 0:97:48, 122:86:0, 145:13:48, 226:240:230, 235:235:235, 255:232:237, 255:243:205, 90:90:90
- **Schriften**: Segoe UI,7.5 (11), Segoe UI,9 (4), Segoe UI,8.5,Bold (3), Segoe UI,8 (1), Segoe UI,15,Bold (1), Segoe UI,8.5 (1)
- **PowerFactory-Kompatibilität**: kein GroupHeaderBand; Feldnamen ohne Ziffern; leere Listen selbstschließend; eingebettetes Logo 27 kB

**Bänder**

| Band | Art | Datenquelle | Filter | Sortierung | CanBreak | PrintOnAllPages |
|---|---|---|---|---|---|---|
| G02_1_quality_TitleBand (3 Texte) | DataBand | ScriptedReportMeta | ScriptedPageHeader.included_chapters.Contains(",matrix,") | – | Standard | – |
| G02_2_Quality_DataBand (1 Texte) | DataBand | ScriptedStateMatrix | ScriptedStateMatrix.case_order == 1; ScriptedPageHeader.included_chapters.Contains(",matrix,") | – | True | – |
| G02_3_Quality_DataBand (10 Texte) | DataBand | ScriptedStateMatrix | ScriptedPageHeader.included_chapters.Contains(",matrix,") | – | False | – |
| G02_4_OverloadCountsNone_Band (1 Texte) | DataBand | ScriptedReportMeta | ScriptedReportMeta.empty_tables.Contains(",ScriptedStateMatrix,"); ScriptedPageHeader.included_chapters.Contains(",matrix,") | – | Standard | – |

## Gridlens · 03_Cases.pg

- **Titel / Zweck**: Planned Outages – Every planned outage of every planning case with its window as PowerFactory applies it.
- **Seite**: 29.7 × 21 cm, Landscape · Ränder (links, oben, rechts, unten): 1.5,1.2,1.5,1.2
- **Kopfzeile**: NETWORK STATE AND PLANNED OUTAGE ANALYSIS \| Study: {ScriptedPageHeader.study_name}  \|  Model: {ScriptedPageHeader.model_name}  \|  Run: {ScriptedPageHeader.run_id}
- **Fußzeile**: PRE-ASSESSMENT \| NOT FOR OPERATIONAL USE  ·  {ScriptedPageHeader.template_version} · contract {ScriptedPageHeader.data_contract_version} · publisher {ScriptedPageHeader.publisher_version} \| Page {PageNumber} of {TotalPageCount}
- **Lesezeichen**: Planned Outages, Scenario Comparison
- **Verweise**: keine
- **Abhängig von**: ScriptedCaseSummary, ScriptedOutageWindows, ScriptedPageHeader, ScriptedReportMeta
- **Verwendete Felder**: ScriptedCaseSummary: assessment, assessment_reason, case_id, case_name, coincident_delta_element, coincident_delta_text, coincident_delta_time, coverage_text, lines_text, max_loading_element, max_loading_location, max_loading_text, max_loading_time, maxima_difference_text, nodes_text, transformers_text, violation, violation_hours_text, voltage_range_text; ScriptedOutageWindows: case_name, duration_hours, duration_text, end_text, equipment_name, gantt_label, outage_name, start_hours, start_text; ScriptedPageHeader: data_contract_version, included_chapters, model_name, publisher_version, run_id, study_name, template_version; ScriptedReportMeta: empty_tables
- **Ausdrücke**: {PageNumber} {ScriptedCaseSummary.assessment_reason == "" ? "" : "\n" + ScriptedCaseSummary.assessment_reason} {TotalPageCount}
- **Bedingte Formatierung**: 2 Bedingung(en), Farben 122:86:0, 145:13:48, 255:232:237, 255:243:205
- **Schriften**: Segoe UI,8.5 (13), Segoe UI,8.5,Bold (12), Segoe UI,8 (9), Segoe UI,9 (6), Segoe UI,8,Bold (6), Segoe UI,15,Bold (2), Segoe UI,9,Bold (2), Tahoma,8 (2), Segoe UI,7.5 (2), Segoe UI,10,Bold (1), Tahoma,12,Bold (1), Arial,8 (1)
- **PowerFactory-Kompatibilität**: kein GroupHeaderBand; Feldnamen ohne Ziffern; leere Listen selbstschließend; jedes Diagramm liest seine eigene Tabelle direkt; 1 C#-Ausdruck/Ausdrücke (PowerFactory kompiliert); eingebettetes Logo 27 kB

**Diagramme**

| Diagramm | Fläche | Reihen | Datenquelle | Argument | Werte |
|---|---|---|---|---|---|
| G03_2_OutageGanttChart | StiStackedBarArea | StiStackedBarSeries, StiStackedBarSeries | ScriptedOutageWindows | ScriptedOutageWindows.gantt_label | ScriptedOutageWindows.start_hours, ScriptedOutageWindows.duration_hours |

**Bänder**

| Band | Art | Datenquelle | Filter | Sortierung | CanBreak | PrintOnAllPages |
|---|---|---|---|---|---|---|
| G03_1_quality_TitleBand (3 Texte) | DataBand | ScriptedReportMeta | ScriptedPageHeader.included_chapters.Contains(",outages,") | – | Standard | – |
| G03_2_OutageGantt_Band (1 Texte) | DataBand | ScriptedReportMeta | !ScriptedReportMeta.empty_tables.Contains(",ScriptedOutageWindows,"); ScriptedPageHeader.included_chapters.Contains(",outages,") | – | Standard | – |
| G03_3_Quality_HeaderBand (6 Texte) | HeaderBand | – | – | – | Standard | Standard |
| G03_4_Quality_DataBand (6 Texte) | DataBand | ScriptedOutageWindows | ScriptedPageHeader.included_chapters.Contains(",outages,") | – | True | – |
| G03_5_OverloadCountsNone_Band (1 Texte) | DataBand | ScriptedReportMeta | ScriptedReportMeta.empty_tables.Contains(",ScriptedOutageWindows,"); ScriptedPageHeader.included_chapters.Contains(",outages,") | – | Standard | – |
| G03_6_quality_TitleBand (3 Texte) | DataBand | ScriptedReportMeta | ScriptedPageHeader.included_chapters.Contains(",scenario,") | – | Standard | – |
| G03_7_CaseSummary_HeaderBand (11 Texte) | HeaderBand | – | – | – | Standard | Standard |
| G03_8_CaseSummary_DataBand (11 Texte) | DataBand | ScriptedCaseSummary | ScriptedPageHeader.included_chapters.Contains(",scenario,") | – | True | – |
| G03_9_CaseSummaryNone_Band (1 Texte) | DataBand | ScriptedReportMeta | ScriptedReportMeta.empty_tables.Contains(",ScriptedCaseSummary,"); ScriptedPageHeader.included_chapters.Contains(",scenario,") | – | Standard | – |

## Gridlens · 04_Assessment.pg

- **Titel / Zweck**: Thermal Assessment – Lines and transformers (QDS, n-0): how many lie over their limit, how far and how long (intensity), and the lowest thermal margin, per planning case against REF.
- **Seite**: 29.7 × 21 cm, Landscape · Ränder (links, oben, rechts, unten): 1.5,1.2,1.5,1.2
- **Kopfzeile**: NETWORK STATE AND PLANNED OUTAGE ANALYSIS \| Study: {ScriptedPageHeader.study_name}  \|  Model: {ScriptedPageHeader.model_name}  \|  Run: {ScriptedPageHeader.run_id}
- **Fußzeile**: PRE-ASSESSMENT \| NOT FOR OPERATIONAL USE  ·  {ScriptedPageHeader.template_version} · contract {ScriptedPageHeader.data_contract_version} · publisher {ScriptedPageHeader.publisher_version} \| Page {PageNumber} of {TotalPageCount}
- **Lesezeichen**: Thermal Assessment, Voltage Assessment
- **Verweise**: keine
- **Abhängig von**: ScriptedCriterionTotals, ScriptedDistThermalExcessA, ScriptedDistThermalExcessB, ScriptedDistThermalExcessC, ScriptedDistThermalExcessCumA, ScriptedDistThermalExcessCumB, ScriptedDistThermalExcessCumC, ScriptedDistThermalExcessCumD, ScriptedDistThermalExcessD, ScriptedDistThermalFullA, ScriptedDistThermalFullB, ScriptedDistThermalFullC, ScriptedDistThermalFullCumA, ScriptedDistThermalFullCumB, ScriptedDistThermalFullCumC, ScriptedDistThermalFullCumD, ScriptedDistThermalFullD, ScriptedDistVoltageFullA, ScriptedDistVoltageFullB, ScriptedDistVoltageFullC, ScriptedDistVoltageFullD, ScriptedDistVoltageHighA, ScriptedDistVoltageHighB, ScriptedDistVoltageHighC, ScriptedDistVoltageHighCumA, ScriptedDistVoltageHighCumB, ScriptedDistVoltageHighCumC, ScriptedDistVoltageHighCumD, ScriptedDistVoltageHighD, ScriptedDistVoltageLowA, ScriptedDistVoltageLowB, ScriptedDistVoltageLowC, ScriptedDistVoltageLowCumA, ScriptedDistVoltageLowCumB, ScriptedDistVoltageLowCumC, ScriptedDistVoltageLowCumD, ScriptedDistVoltageLowD, ScriptedDistributionTotals, ScriptedElementRanking, ScriptedListCounts, ScriptedPageHeader, ScriptedReportMeta, ScriptedThermalTotals
- **Verwendete Felder**: ScriptedCriterionTotals: case_name, criterion_group, elements_text, intensity_text, margin_text, newly_negative, violation; ScriptedDistThermalExcessA: class_label, value_a, value_b, value_c, value_d, value_e, value_f, value_ref; ScriptedDistThermalExcessB: class_label, value_a, value_b, value_c, value_d, value_e, value_f, value_ref; ScriptedDistThermalExcessC: class_label, value_a, value_b, value_c, value_d, value_e, value_f, value_ref; ScriptedDistThermalExcessCumA: class_label, value_a, value_b, value_c, value_d, value_e, value_f, value_ref; ScriptedDistThermalExcessCumB: class_label, value_a, value_b, value_c, value_d, value_e, value_f, value_ref; ScriptedDistThermalExcessCumC: class_label, value_a, value_b, value_c, value_d, value_e, value_f, value_ref; ScriptedDistThermalExcessCumD: class_label, value_a, value_b, value_c, value_d, value_e, value_f, value_ref; ScriptedDistThermalExcessD: class_label, value_a, value_b, value_c, value_d, value_e, value_f, value_ref; ScriptedDistThermalFullA: class_label, value_a, value_b, value_c, value_d, value_e, value_f, value_ref; ScriptedDistThermalFullB: class_label, value_a, value_b, value_c, value_d, value_e, value_f, value_ref; ScriptedDistThermalFullC: class_label, value_a, value_b, value_c, value_d, value_e, value_f, value_ref; ScriptedDistThermalFullCumA: class_label, value_a, value_b, value_c, value_d, value_e, value_f, value_ref; ScriptedDistThermalFullCumB: class_label, value_a, value_b, value_c, value_d, value_e, value_f, value_ref; ScriptedDistThermalFullCumC: class_label, value_a, value_b, value_c, value_d, value_e, value_f, value_ref; ScriptedDistThermalFullCumD: class_label, value_a, value_b, value_c, value_d, value_e, value_f, value_ref; ScriptedDistThermalFullD: class_label, value_a, value_b, value_c, value_d, value_e, value_f, value_ref; ScriptedDistVoltageFullA: class_label, value_a, value_b, value_c, value_d, value_e, value_f, value_ref; ScriptedDistVoltageFullB: class_label, value_a, value_b, value_c, value_d, value_e, value_f, value_ref; ScriptedDistVoltageFullC: class_label, value_a, value_b, value_c, value_d, value_e, value_f, value_ref; ScriptedDistVoltageFullD: class_label, value_a, value_b, value_c, value_d, value_e, value_f, value_ref; ScriptedDistVoltageHighA: class_label, value_a, value_b, value_c, value_d, value_e, value_f, value_ref; ScriptedDistVoltageHighB: class_label, value_a, value_b, value_c, value_d, value_e, value_f, value_ref; ScriptedDistVoltageHighC: class_label, value_a, value_b, value_c, value_d, value_e, value_f, value_ref; ScriptedDistVoltageHighCumA: class_label, value_a, value_b, value_c, value_d, value_e, value_f, value_ref; ScriptedDistVoltageHighCumB: class_label, value_a, value_b, value_c, value_d, value_e, value_f, value_ref; ScriptedDistVoltageHighCumC: class_label, value_a, value_b, value_c, value_d, value_e, value_f, value_ref; ScriptedDistVoltageHighCumD: class_label, value_a, value_b, value_c, value_d, value_e, value_f, value_ref; ScriptedDistVoltageHighD: class_label, value_a, value_b, value_c, value_d, value_e, value_f, value_ref; ScriptedDistVoltageLowA: class_label, value_a, value_b, value_c, value_d, value_e, value_f, value_ref; ScriptedDistVoltageLowB: class_label, value_a, value_b, value_c, value_d, value_e, value_f, value_ref; ScriptedDistVoltageLowC: class_label, value_a, value_b, value_c, value_d, value_e, value_f, value_ref; ScriptedDistVoltageLowCumA: class_label, value_a, value_b, value_c, value_d, value_e, value_f, value_ref; ScriptedDistVoltageLowCumB: class_label, value_a, value_b, value_c, value_d, value_e, value_f, value_ref; ScriptedDistVoltageLowCumC: class_label, value_a, value_b, value_c, value_d, value_e, value_f, value_ref; ScriptedDistVoltageLowCumD: class_label, value_a, value_b, value_c, value_d, value_e, value_f, value_ref; ScriptedDistVoltageLowD: class_label, value_a, value_b, value_c, value_d, value_e, value_f, value_ref; ScriptedDistributionTotals: beyond_text, case_name, check_text, criterion_group, elements, missing_text, valued_text, violation; ScriptedElementRanking: cases_text, criterion_group, element_name, hours_text, intensity_text, location_text, peak_text, rank, ref_text, shown, status, worst_case; ScriptedListCounts: list_id, text; ScriptedPageHeader: data_contract_version, included_chapters, model_name, publisher_version, report_options, run_id, study_name, template_version; ScriptedReportMeta: empty_tables; ScriptedThermalTotals: case_name, intensity_case, intensity_ref
- **Ausdrücke**: {PageNumber} {TotalPageCount}
- **Bedingte Formatierung**: 22 Bedingung(en), Farben 122:86:0, 145:13:48, 255:232:237, 255:243:205
- **Schriften**: Segoe UI,8 (655), Segoe UI,9,Bold (138), Tahoma,8 (138), Segoe UI,10,Bold (69), Tahoma,12,Bold (69), Arial,8 (69), Segoe UI,8,Bold (38), Arial,10 (37), Segoe UI,9 (8), Segoe UI,11,Bold (4), Segoe UI,15,Bold (2), Segoe UI,8.5 (2), Segoe UI,8.5,Italic (2), Segoe UI,7.5 (2), Segoe UI,8.5,Bold (1)
- **PowerFactory-Kompatibilität**: kein GroupHeaderBand; Feldnamen ohne Ziffern; leere Listen selbstschließend; jedes Diagramm liest seine eigene Tabelle direkt; eingebettetes Logo 27 kB

**Diagramme**

| Diagramm | Fläche | Reihen | Datenquelle | Argument | Werte |
|---|---|---|---|---|---|
| G04_2_OverloadCountsColumns | StiClusteredColumnArea | StiClusteredColumnSeries, StiClusteredColumnSeries | ScriptedThermalTotals | ScriptedThermalTotals.case_name | ScriptedThermalTotals.intensity_ref, ScriptedThermalTotals.intensity_case |
| G04_8_OverloadCountsColumns | StiClusteredColumnArea | StiClusteredColumnSeries, StiClusteredColumnSeries, StiClusteredColumnSeries, StiClusteredColumnSeries, StiClusteredColumnSeries, StiClusteredColumnSeries, StiClusteredColumnSeries | ScriptedDistThermalFullA | ScriptedDistThermalFullA.class_label | ScriptedDistThermalFullA.value_ref, ScriptedDistThermalFullA.value_a, ScriptedDistThermalFullA.value_b, ScriptedDistThermalFullA.value_c, ScriptedDistThermalFullA.value_d, ScriptedDistThermalFullA.value_e, ScriptedDistThermalFullA.value_f |
| G04_8_LineChartLines | StiLineArea | StiLineSeries, StiLineSeries, StiLineSeries, StiLineSeries, StiLineSeries, StiLineSeries, StiLineSeries | ScriptedDistThermalFullCumA | ScriptedDistThermalFullCumA.class_label | ScriptedDistThermalFullCumA.value_ref, ScriptedDistThermalFullCumA.value_a, ScriptedDistThermalFullCumA.value_b, ScriptedDistThermalFullCumA.value_c, ScriptedDistThermalFullCumA.value_d, ScriptedDistThermalFullCumA.value_e, ScriptedDistThermalFullCumA.value_f |
| G04_9_OverloadCountsColumns | StiClusteredColumnArea | StiClusteredColumnSeries, StiClusteredColumnSeries, StiClusteredColumnSeries, StiClusteredColumnSeries, StiClusteredColumnSeries, StiClusteredColumnSeries, StiClusteredColumnSeries | ScriptedDistThermalFullA | ScriptedDistThermalFullA.class_label | ScriptedDistThermalFullA.value_ref, ScriptedDistThermalFullA.value_a, ScriptedDistThermalFullA.value_b, ScriptedDistThermalFullA.value_c, ScriptedDistThermalFullA.value_d, ScriptedDistThermalFullA.value_e, ScriptedDistThermalFullA.value_f |
| G04_10_LineChartLines | StiLineArea | StiLineSeries, StiLineSeries, StiLineSeries, StiLineSeries, StiLineSeries, StiLineSeries, StiLineSeries | ScriptedDistThermalFullCumA | ScriptedDistThermalFullCumA.class_label | ScriptedDistThermalFullCumA.value_ref, ScriptedDistThermalFullCumA.value_a, ScriptedDistThermalFullCumA.value_b, ScriptedDistThermalFullCumA.value_c, ScriptedDistThermalFullCumA.value_d, ScriptedDistThermalFullCumA.value_e, ScriptedDistThermalFullCumA.value_f |
| G04_11_OverloadCountsColumns | StiClusteredColumnArea | StiClusteredColumnSeries, StiClusteredColumnSeries, StiClusteredColumnSeries, StiClusteredColumnSeries, StiClusteredColumnSeries, StiClusteredColumnSeries, StiClusteredColumnSeries | ScriptedDistThermalFullB | ScriptedDistThermalFullB.class_label | ScriptedDistThermalFullB.value_ref, ScriptedDistThermalFullB.value_a, ScriptedDistThermalFullB.value_b, ScriptedDistThermalFullB.value_c, ScriptedDistThermalFullB.value_d, ScriptedDistThermalFullB.value_e, ScriptedDistThermalFullB.value_f |
| G04_11_LineChartLines | StiLineArea | StiLineSeries, StiLineSeries, StiLineSeries, StiLineSeries, StiLineSeries, StiLineSeries, StiLineSeries | ScriptedDistThermalFullCumB | ScriptedDistThermalFullCumB.class_label | ScriptedDistThermalFullCumB.value_ref, ScriptedDistThermalFullCumB.value_a, ScriptedDistThermalFullCumB.value_b, ScriptedDistThermalFullCumB.value_c, ScriptedDistThermalFullCumB.value_d, ScriptedDistThermalFullCumB.value_e, ScriptedDistThermalFullCumB.value_f |
| G04_12_OverloadCountsColumns | StiClusteredColumnArea | StiClusteredColumnSeries, StiClusteredColumnSeries, StiClusteredColumnSeries, StiClusteredColumnSeries, StiClusteredColumnSeries, StiClusteredColumnSeries, StiClusteredColumnSeries | ScriptedDistThermalFullB | ScriptedDistThermalFullB.class_label | ScriptedDistThermalFullB.value_ref, ScriptedDistThermalFullB.value_a, ScriptedDistThermalFullB.value_b, ScriptedDistThermalFullB.value_c, ScriptedDistThermalFullB.value_d, ScriptedDistThermalFullB.value_e, ScriptedDistThermalFullB.value_f |
| G04_13_LineChartLines | StiLineArea | StiLineSeries, StiLineSeries, StiLineSeries, StiLineSeries, StiLineSeries, StiLineSeries, StiLineSeries | ScriptedDistThermalFullCumB | ScriptedDistThermalFullCumB.class_label | ScriptedDistThermalFullCumB.value_ref, ScriptedDistThermalFullCumB.value_a, ScriptedDistThermalFullCumB.value_b, ScriptedDistThermalFullCumB.value_c, ScriptedDistThermalFullCumB.value_d, ScriptedDistThermalFullCumB.value_e, ScriptedDistThermalFullCumB.value_f |
| G04_14_OverloadCountsColumns | StiClusteredColumnArea | StiClusteredColumnSeries, StiClusteredColumnSeries, StiClusteredColumnSeries, StiClusteredColumnSeries, StiClusteredColumnSeries, StiClusteredColumnSeries, StiClusteredColumnSeries | ScriptedDistThermalFullC | ScriptedDistThermalFullC.class_label | ScriptedDistThermalFullC.value_ref, ScriptedDistThermalFullC.value_a, ScriptedDistThermalFullC.value_b, ScriptedDistThermalFullC.value_c, ScriptedDistThermalFullC.value_d, ScriptedDistThermalFullC.value_e, ScriptedDistThermalFullC.value_f |
| G04_14_LineChartLines | StiLineArea | StiLineSeries, StiLineSeries, StiLineSeries, StiLineSeries, StiLineSeries, StiLineSeries, StiLineSeries | ScriptedDistThermalFullCumC | ScriptedDistThermalFullCumC.class_label | ScriptedDistThermalFullCumC.value_ref, ScriptedDistThermalFullCumC.value_a, ScriptedDistThermalFullCumC.value_b, ScriptedDistThermalFullCumC.value_c, ScriptedDistThermalFullCumC.value_d, ScriptedDistThermalFullCumC.value_e, ScriptedDistThermalFullCumC.value_f |
| G04_15_OverloadCountsColumns | StiClusteredColumnArea | StiClusteredColumnSeries, StiClusteredColumnSeries, StiClusteredColumnSeries, StiClusteredColumnSeries, StiClusteredColumnSeries, StiClusteredColumnSeries, StiClusteredColumnSeries | ScriptedDistThermalFullC | ScriptedDistThermalFullC.class_label | ScriptedDistThermalFullC.value_ref, ScriptedDistThermalFullC.value_a, ScriptedDistThermalFullC.value_b, ScriptedDistThermalFullC.value_c, ScriptedDistThermalFullC.value_d, ScriptedDistThermalFullC.value_e, ScriptedDistThermalFullC.value_f |
| G04_16_LineChartLines | StiLineArea | StiLineSeries, StiLineSeries, StiLineSeries, StiLineSeries, StiLineSeries, StiLineSeries, StiLineSeries | ScriptedDistThermalFullCumC | ScriptedDistThermalFullCumC.class_label | ScriptedDistThermalFullCumC.value_ref, ScriptedDistThermalFullCumC.value_a, ScriptedDistThermalFullCumC.value_b, ScriptedDistThermalFullCumC.value_c, ScriptedDistThermalFullCumC.value_d, ScriptedDistThermalFullCumC.value_e, ScriptedDistThermalFullCumC.value_f |
| G04_17_OverloadCountsColumns | StiClusteredColumnArea | StiClusteredColumnSeries, StiClusteredColumnSeries, StiClusteredColumnSeries, StiClusteredColumnSeries, StiClusteredColumnSeries, StiClusteredColumnSeries, StiClusteredColumnSeries | ScriptedDistThermalFullD | ScriptedDistThermalFullD.class_label | ScriptedDistThermalFullD.value_ref, ScriptedDistThermalFullD.value_a, ScriptedDistThermalFullD.value_b, ScriptedDistThermalFullD.value_c, ScriptedDistThermalFullD.value_d, ScriptedDistThermalFullD.value_e, ScriptedDistThermalFullD.value_f |
| G04_17_LineChartLines | StiLineArea | StiLineSeries, StiLineSeries, StiLineSeries, StiLineSeries, StiLineSeries, StiLineSeries, StiLineSeries | ScriptedDistThermalFullCumD | ScriptedDistThermalFullCumD.class_label | ScriptedDistThermalFullCumD.value_ref, ScriptedDistThermalFullCumD.value_a, ScriptedDistThermalFullCumD.value_b, ScriptedDistThermalFullCumD.value_c, ScriptedDistThermalFullCumD.value_d, ScriptedDistThermalFullCumD.value_e, ScriptedDistThermalFullCumD.value_f |
| G04_18_OverloadCountsColumns | StiClusteredColumnArea | StiClusteredColumnSeries, StiClusteredColumnSeries, StiClusteredColumnSeries, StiClusteredColumnSeries, StiClusteredColumnSeries, StiClusteredColumnSeries, StiClusteredColumnSeries | ScriptedDistThermalFullD | ScriptedDistThermalFullD.class_label | ScriptedDistThermalFullD.value_ref, ScriptedDistThermalFullD.value_a, ScriptedDistThermalFullD.value_b, ScriptedDistThermalFullD.value_c, ScriptedDistThermalFullD.value_d, ScriptedDistThermalFullD.value_e, ScriptedDistThermalFullD.value_f |
| G04_19_LineChartLines | StiLineArea | StiLineSeries, StiLineSeries, StiLineSeries, StiLineSeries, StiLineSeries, StiLineSeries, StiLineSeries | ScriptedDistThermalFullCumD | ScriptedDistThermalFullCumD.class_label | ScriptedDistThermalFullCumD.value_ref, ScriptedDistThermalFullCumD.value_a, ScriptedDistThermalFullCumD.value_b, ScriptedDistThermalFullCumD.value_c, ScriptedDistThermalFullCumD.value_d, ScriptedDistThermalFullCumD.value_e, ScriptedDistThermalFullCumD.value_f |
| G04_20_OverloadCountsColumns | StiClusteredColumnArea | StiClusteredColumnSeries, StiClusteredColumnSeries, StiClusteredColumnSeries, StiClusteredColumnSeries, StiClusteredColumnSeries, StiClusteredColumnSeries, StiClusteredColumnSeries | ScriptedDistThermalExcessA | ScriptedDistThermalExcessA.class_label | ScriptedDistThermalExcessA.value_ref, ScriptedDistThermalExcessA.value_a, ScriptedDistThermalExcessA.value_b, ScriptedDistThermalExcessA.value_c, ScriptedDistThermalExcessA.value_d, ScriptedDistThermalExcessA.value_e, ScriptedDistThermalExcessA.value_f |
| G04_20_LineChartLines | StiLineArea | StiLineSeries, StiLineSeries, StiLineSeries, StiLineSeries, StiLineSeries, StiLineSeries, StiLineSeries | ScriptedDistThermalExcessCumA | ScriptedDistThermalExcessCumA.class_label | ScriptedDistThermalExcessCumA.value_ref, ScriptedDistThermalExcessCumA.value_a, ScriptedDistThermalExcessCumA.value_b, ScriptedDistThermalExcessCumA.value_c, ScriptedDistThermalExcessCumA.value_d, ScriptedDistThermalExcessCumA.value_e, ScriptedDistThermalExcessCumA.value_f |
| G04_21_OverloadCountsColumns | StiClusteredColumnArea | StiClusteredColumnSeries, StiClusteredColumnSeries, StiClusteredColumnSeries, StiClusteredColumnSeries, StiClusteredColumnSeries, StiClusteredColumnSeries, StiClusteredColumnSeries | ScriptedDistThermalExcessA | ScriptedDistThermalExcessA.class_label | ScriptedDistThermalExcessA.value_ref, ScriptedDistThermalExcessA.value_a, ScriptedDistThermalExcessA.value_b, ScriptedDistThermalExcessA.value_c, ScriptedDistThermalExcessA.value_d, ScriptedDistThermalExcessA.value_e, ScriptedDistThermalExcessA.value_f |
| G04_22_LineChartLines | StiLineArea | StiLineSeries, StiLineSeries, StiLineSeries, StiLineSeries, StiLineSeries, StiLineSeries, StiLineSeries | ScriptedDistThermalExcessCumA | ScriptedDistThermalExcessCumA.class_label | ScriptedDistThermalExcessCumA.value_ref, ScriptedDistThermalExcessCumA.value_a, ScriptedDistThermalExcessCumA.value_b, ScriptedDistThermalExcessCumA.value_c, ScriptedDistThermalExcessCumA.value_d, ScriptedDistThermalExcessCumA.value_e, ScriptedDistThermalExcessCumA.value_f |
| G04_23_OverloadCountsColumns | StiClusteredColumnArea | StiClusteredColumnSeries, StiClusteredColumnSeries, StiClusteredColumnSeries, StiClusteredColumnSeries, StiClusteredColumnSeries, StiClusteredColumnSeries, StiClusteredColumnSeries | ScriptedDistThermalExcessB | ScriptedDistThermalExcessB.class_label | ScriptedDistThermalExcessB.value_ref, ScriptedDistThermalExcessB.value_a, ScriptedDistThermalExcessB.value_b, ScriptedDistThermalExcessB.value_c, ScriptedDistThermalExcessB.value_d, ScriptedDistThermalExcessB.value_e, ScriptedDistThermalExcessB.value_f |
| G04_23_LineChartLines | StiLineArea | StiLineSeries, StiLineSeries, StiLineSeries, StiLineSeries, StiLineSeries, StiLineSeries, StiLineSeries | ScriptedDistThermalExcessCumB | ScriptedDistThermalExcessCumB.class_label | ScriptedDistThermalExcessCumB.value_ref, ScriptedDistThermalExcessCumB.value_a, ScriptedDistThermalExcessCumB.value_b, ScriptedDistThermalExcessCumB.value_c, ScriptedDistThermalExcessCumB.value_d, ScriptedDistThermalExcessCumB.value_e, ScriptedDistThermalExcessCumB.value_f |
| G04_24_OverloadCountsColumns | StiClusteredColumnArea | StiClusteredColumnSeries, StiClusteredColumnSeries, StiClusteredColumnSeries, StiClusteredColumnSeries, StiClusteredColumnSeries, StiClusteredColumnSeries, StiClusteredColumnSeries | ScriptedDistThermalExcessB | ScriptedDistThermalExcessB.class_label | ScriptedDistThermalExcessB.value_ref, ScriptedDistThermalExcessB.value_a, ScriptedDistThermalExcessB.value_b, ScriptedDistThermalExcessB.value_c, ScriptedDistThermalExcessB.value_d, ScriptedDistThermalExcessB.value_e, ScriptedDistThermalExcessB.value_f |
| G04_25_LineChartLines | StiLineArea | StiLineSeries, StiLineSeries, StiLineSeries, StiLineSeries, StiLineSeries, StiLineSeries, StiLineSeries | ScriptedDistThermalExcessCumB | ScriptedDistThermalExcessCumB.class_label | ScriptedDistThermalExcessCumB.value_ref, ScriptedDistThermalExcessCumB.value_a, ScriptedDistThermalExcessCumB.value_b, ScriptedDistThermalExcessCumB.value_c, ScriptedDistThermalExcessCumB.value_d, ScriptedDistThermalExcessCumB.value_e, ScriptedDistThermalExcessCumB.value_f |
| G04_26_OverloadCountsColumns | StiClusteredColumnArea | StiClusteredColumnSeries, StiClusteredColumnSeries, StiClusteredColumnSeries, StiClusteredColumnSeries, StiClusteredColumnSeries, StiClusteredColumnSeries, StiClusteredColumnSeries | ScriptedDistThermalExcessC | ScriptedDistThermalExcessC.class_label | ScriptedDistThermalExcessC.value_ref, ScriptedDistThermalExcessC.value_a, ScriptedDistThermalExcessC.value_b, ScriptedDistThermalExcessC.value_c, ScriptedDistThermalExcessC.value_d, ScriptedDistThermalExcessC.value_e, ScriptedDistThermalExcessC.value_f |
| G04_26_LineChartLines | StiLineArea | StiLineSeries, StiLineSeries, StiLineSeries, StiLineSeries, StiLineSeries, StiLineSeries, StiLineSeries | ScriptedDistThermalExcessCumC | ScriptedDistThermalExcessCumC.class_label | ScriptedDistThermalExcessCumC.value_ref, ScriptedDistThermalExcessCumC.value_a, ScriptedDistThermalExcessCumC.value_b, ScriptedDistThermalExcessCumC.value_c, ScriptedDistThermalExcessCumC.value_d, ScriptedDistThermalExcessCumC.value_e, ScriptedDistThermalExcessCumC.value_f |
| G04_27_OverloadCountsColumns | StiClusteredColumnArea | StiClusteredColumnSeries, StiClusteredColumnSeries, StiClusteredColumnSeries, StiClusteredColumnSeries, StiClusteredColumnSeries, StiClusteredColumnSeries, StiClusteredColumnSeries | ScriptedDistThermalExcessC | ScriptedDistThermalExcessC.class_label | ScriptedDistThermalExcessC.value_ref, ScriptedDistThermalExcessC.value_a, ScriptedDistThermalExcessC.value_b, ScriptedDistThermalExcessC.value_c, ScriptedDistThermalExcessC.value_d, ScriptedDistThermalExcessC.value_e, ScriptedDistThermalExcessC.value_f |
| G04_28_LineChartLines | StiLineArea | StiLineSeries, StiLineSeries, StiLineSeries, StiLineSeries, StiLineSeries, StiLineSeries, StiLineSeries | ScriptedDistThermalExcessCumC | ScriptedDistThermalExcessCumC.class_label | ScriptedDistThermalExcessCumC.value_ref, ScriptedDistThermalExcessCumC.value_a, ScriptedDistThermalExcessCumC.value_b, ScriptedDistThermalExcessCumC.value_c, ScriptedDistThermalExcessCumC.value_d, ScriptedDistThermalExcessCumC.value_e, ScriptedDistThermalExcessCumC.value_f |
| G04_29_OverloadCountsColumns | StiClusteredColumnArea | StiClusteredColumnSeries, StiClusteredColumnSeries, StiClusteredColumnSeries, StiClusteredColumnSeries, StiClusteredColumnSeries, StiClusteredColumnSeries, StiClusteredColumnSeries | ScriptedDistThermalExcessD | ScriptedDistThermalExcessD.class_label | ScriptedDistThermalExcessD.value_ref, ScriptedDistThermalExcessD.value_a, ScriptedDistThermalExcessD.value_b, ScriptedDistThermalExcessD.value_c, ScriptedDistThermalExcessD.value_d, ScriptedDistThermalExcessD.value_e, ScriptedDistThermalExcessD.value_f |
| G04_29_LineChartLines | StiLineArea | StiLineSeries, StiLineSeries, StiLineSeries, StiLineSeries, StiLineSeries, StiLineSeries, StiLineSeries | ScriptedDistThermalExcessCumD | ScriptedDistThermalExcessCumD.class_label | ScriptedDistThermalExcessCumD.value_ref, ScriptedDistThermalExcessCumD.value_a, ScriptedDistThermalExcessCumD.value_b, ScriptedDistThermalExcessCumD.value_c, ScriptedDistThermalExcessCumD.value_d, ScriptedDistThermalExcessCumD.value_e, ScriptedDistThermalExcessCumD.value_f |
| G04_30_OverloadCountsColumns | StiClusteredColumnArea | StiClusteredColumnSeries, StiClusteredColumnSeries, StiClusteredColumnSeries, StiClusteredColumnSeries, StiClusteredColumnSeries, StiClusteredColumnSeries, StiClusteredColumnSeries | ScriptedDistThermalExcessD | ScriptedDistThermalExcessD.class_label | ScriptedDistThermalExcessD.value_ref, ScriptedDistThermalExcessD.value_a, ScriptedDistThermalExcessD.value_b, ScriptedDistThermalExcessD.value_c, ScriptedDistThermalExcessD.value_d, ScriptedDistThermalExcessD.value_e, ScriptedDistThermalExcessD.value_f |
| G04_31_LineChartLines | StiLineArea | StiLineSeries, StiLineSeries, StiLineSeries, StiLineSeries, StiLineSeries, StiLineSeries, StiLineSeries | ScriptedDistThermalExcessCumD | ScriptedDistThermalExcessCumD.class_label | ScriptedDistThermalExcessCumD.value_ref, ScriptedDistThermalExcessCumD.value_a, ScriptedDistThermalExcessCumD.value_b, ScriptedDistThermalExcessCumD.value_c, ScriptedDistThermalExcessCumD.value_d, ScriptedDistThermalExcessCumD.value_e, ScriptedDistThermalExcessCumD.value_f |
| G04_44_OverloadCountsColumns | StiClusteredColumnArea | StiClusteredColumnSeries, StiClusteredColumnSeries, StiClusteredColumnSeries, StiClusteredColumnSeries, StiClusteredColumnSeries, StiClusteredColumnSeries, StiClusteredColumnSeries | ScriptedDistVoltageFullA | ScriptedDistVoltageFullA.class_label | ScriptedDistVoltageFullA.value_ref, ScriptedDistVoltageFullA.value_a, ScriptedDistVoltageFullA.value_b, ScriptedDistVoltageFullA.value_c, ScriptedDistVoltageFullA.value_d, ScriptedDistVoltageFullA.value_e, ScriptedDistVoltageFullA.value_f |
| G04_45_OverloadCountsColumns | StiClusteredColumnArea | StiClusteredColumnSeries, StiClusteredColumnSeries, StiClusteredColumnSeries, StiClusteredColumnSeries, StiClusteredColumnSeries, StiClusteredColumnSeries, StiClusteredColumnSeries | ScriptedDistVoltageFullB | ScriptedDistVoltageFullB.class_label | ScriptedDistVoltageFullB.value_ref, ScriptedDistVoltageFullB.value_a, ScriptedDistVoltageFullB.value_b, ScriptedDistVoltageFullB.value_c, ScriptedDistVoltageFullB.value_d, ScriptedDistVoltageFullB.value_e, ScriptedDistVoltageFullB.value_f |
| G04_46_OverloadCountsColumns | StiClusteredColumnArea | StiClusteredColumnSeries, StiClusteredColumnSeries, StiClusteredColumnSeries, StiClusteredColumnSeries, StiClusteredColumnSeries, StiClusteredColumnSeries, StiClusteredColumnSeries | ScriptedDistVoltageFullC | ScriptedDistVoltageFullC.class_label | ScriptedDistVoltageFullC.value_ref, ScriptedDistVoltageFullC.value_a, ScriptedDistVoltageFullC.value_b, ScriptedDistVoltageFullC.value_c, ScriptedDistVoltageFullC.value_d, ScriptedDistVoltageFullC.value_e, ScriptedDistVoltageFullC.value_f |
| G04_47_OverloadCountsColumns | StiClusteredColumnArea | StiClusteredColumnSeries, StiClusteredColumnSeries, StiClusteredColumnSeries, StiClusteredColumnSeries, StiClusteredColumnSeries, StiClusteredColumnSeries, StiClusteredColumnSeries | ScriptedDistVoltageFullD | ScriptedDistVoltageFullD.class_label | ScriptedDistVoltageFullD.value_ref, ScriptedDistVoltageFullD.value_a, ScriptedDistVoltageFullD.value_b, ScriptedDistVoltageFullD.value_c, ScriptedDistVoltageFullD.value_d, ScriptedDistVoltageFullD.value_e, ScriptedDistVoltageFullD.value_f |
| G04_48_OverloadCountsColumns | StiClusteredColumnArea | StiClusteredColumnSeries, StiClusteredColumnSeries, StiClusteredColumnSeries, StiClusteredColumnSeries, StiClusteredColumnSeries, StiClusteredColumnSeries, StiClusteredColumnSeries | ScriptedDistVoltageLowA | ScriptedDistVoltageLowA.class_label | ScriptedDistVoltageLowA.value_ref, ScriptedDistVoltageLowA.value_a, ScriptedDistVoltageLowA.value_b, ScriptedDistVoltageLowA.value_c, ScriptedDistVoltageLowA.value_d, ScriptedDistVoltageLowA.value_e, ScriptedDistVoltageLowA.value_f |
| G04_48_LineChartLines | StiLineArea | StiLineSeries, StiLineSeries, StiLineSeries, StiLineSeries, StiLineSeries, StiLineSeries, StiLineSeries | ScriptedDistVoltageLowCumA | ScriptedDistVoltageLowCumA.class_label | ScriptedDistVoltageLowCumA.value_ref, ScriptedDistVoltageLowCumA.value_a, ScriptedDistVoltageLowCumA.value_b, ScriptedDistVoltageLowCumA.value_c, ScriptedDistVoltageLowCumA.value_d, ScriptedDistVoltageLowCumA.value_e, ScriptedDistVoltageLowCumA.value_f |
| G04_49_OverloadCountsColumns | StiClusteredColumnArea | StiClusteredColumnSeries, StiClusteredColumnSeries, StiClusteredColumnSeries, StiClusteredColumnSeries, StiClusteredColumnSeries, StiClusteredColumnSeries, StiClusteredColumnSeries | ScriptedDistVoltageLowA | ScriptedDistVoltageLowA.class_label | ScriptedDistVoltageLowA.value_ref, ScriptedDistVoltageLowA.value_a, ScriptedDistVoltageLowA.value_b, ScriptedDistVoltageLowA.value_c, ScriptedDistVoltageLowA.value_d, ScriptedDistVoltageLowA.value_e, ScriptedDistVoltageLowA.value_f |
| G04_50_LineChartLines | StiLineArea | StiLineSeries, StiLineSeries, StiLineSeries, StiLineSeries, StiLineSeries, StiLineSeries, StiLineSeries | ScriptedDistVoltageLowCumA | ScriptedDistVoltageLowCumA.class_label | ScriptedDistVoltageLowCumA.value_ref, ScriptedDistVoltageLowCumA.value_a, ScriptedDistVoltageLowCumA.value_b, ScriptedDistVoltageLowCumA.value_c, ScriptedDistVoltageLowCumA.value_d, ScriptedDistVoltageLowCumA.value_e, ScriptedDistVoltageLowCumA.value_f |
| G04_51_OverloadCountsColumns | StiClusteredColumnArea | StiClusteredColumnSeries, StiClusteredColumnSeries, StiClusteredColumnSeries, StiClusteredColumnSeries, StiClusteredColumnSeries, StiClusteredColumnSeries, StiClusteredColumnSeries | ScriptedDistVoltageLowB | ScriptedDistVoltageLowB.class_label | ScriptedDistVoltageLowB.value_ref, ScriptedDistVoltageLowB.value_a, ScriptedDistVoltageLowB.value_b, ScriptedDistVoltageLowB.value_c, ScriptedDistVoltageLowB.value_d, ScriptedDistVoltageLowB.value_e, ScriptedDistVoltageLowB.value_f |
| G04_51_LineChartLines | StiLineArea | StiLineSeries, StiLineSeries, StiLineSeries, StiLineSeries, StiLineSeries, StiLineSeries, StiLineSeries | ScriptedDistVoltageLowCumB | ScriptedDistVoltageLowCumB.class_label | ScriptedDistVoltageLowCumB.value_ref, ScriptedDistVoltageLowCumB.value_a, ScriptedDistVoltageLowCumB.value_b, ScriptedDistVoltageLowCumB.value_c, ScriptedDistVoltageLowCumB.value_d, ScriptedDistVoltageLowCumB.value_e, ScriptedDistVoltageLowCumB.value_f |
| G04_52_OverloadCountsColumns | StiClusteredColumnArea | StiClusteredColumnSeries, StiClusteredColumnSeries, StiClusteredColumnSeries, StiClusteredColumnSeries, StiClusteredColumnSeries, StiClusteredColumnSeries, StiClusteredColumnSeries | ScriptedDistVoltageLowB | ScriptedDistVoltageLowB.class_label | ScriptedDistVoltageLowB.value_ref, ScriptedDistVoltageLowB.value_a, ScriptedDistVoltageLowB.value_b, ScriptedDistVoltageLowB.value_c, ScriptedDistVoltageLowB.value_d, ScriptedDistVoltageLowB.value_e, ScriptedDistVoltageLowB.value_f |
| G04_53_LineChartLines | StiLineArea | StiLineSeries, StiLineSeries, StiLineSeries, StiLineSeries, StiLineSeries, StiLineSeries, StiLineSeries | ScriptedDistVoltageLowCumB | ScriptedDistVoltageLowCumB.class_label | ScriptedDistVoltageLowCumB.value_ref, ScriptedDistVoltageLowCumB.value_a, ScriptedDistVoltageLowCumB.value_b, ScriptedDistVoltageLowCumB.value_c, ScriptedDistVoltageLowCumB.value_d, ScriptedDistVoltageLowCumB.value_e, ScriptedDistVoltageLowCumB.value_f |
| G04_54_OverloadCountsColumns | StiClusteredColumnArea | StiClusteredColumnSeries, StiClusteredColumnSeries, StiClusteredColumnSeries, StiClusteredColumnSeries, StiClusteredColumnSeries, StiClusteredColumnSeries, StiClusteredColumnSeries | ScriptedDistVoltageLowC | ScriptedDistVoltageLowC.class_label | ScriptedDistVoltageLowC.value_ref, ScriptedDistVoltageLowC.value_a, ScriptedDistVoltageLowC.value_b, ScriptedDistVoltageLowC.value_c, ScriptedDistVoltageLowC.value_d, ScriptedDistVoltageLowC.value_e, ScriptedDistVoltageLowC.value_f |
| G04_54_LineChartLines | StiLineArea | StiLineSeries, StiLineSeries, StiLineSeries, StiLineSeries, StiLineSeries, StiLineSeries, StiLineSeries | ScriptedDistVoltageLowCumC | ScriptedDistVoltageLowCumC.class_label | ScriptedDistVoltageLowCumC.value_ref, ScriptedDistVoltageLowCumC.value_a, ScriptedDistVoltageLowCumC.value_b, ScriptedDistVoltageLowCumC.value_c, ScriptedDistVoltageLowCumC.value_d, ScriptedDistVoltageLowCumC.value_e, ScriptedDistVoltageLowCumC.value_f |
| G04_55_OverloadCountsColumns | StiClusteredColumnArea | StiClusteredColumnSeries, StiClusteredColumnSeries, StiClusteredColumnSeries, StiClusteredColumnSeries, StiClusteredColumnSeries, StiClusteredColumnSeries, StiClusteredColumnSeries | ScriptedDistVoltageLowC | ScriptedDistVoltageLowC.class_label | ScriptedDistVoltageLowC.value_ref, ScriptedDistVoltageLowC.value_a, ScriptedDistVoltageLowC.value_b, ScriptedDistVoltageLowC.value_c, ScriptedDistVoltageLowC.value_d, ScriptedDistVoltageLowC.value_e, ScriptedDistVoltageLowC.value_f |
| G04_56_LineChartLines | StiLineArea | StiLineSeries, StiLineSeries, StiLineSeries, StiLineSeries, StiLineSeries, StiLineSeries, StiLineSeries | ScriptedDistVoltageLowCumC | ScriptedDistVoltageLowCumC.class_label | ScriptedDistVoltageLowCumC.value_ref, ScriptedDistVoltageLowCumC.value_a, ScriptedDistVoltageLowCumC.value_b, ScriptedDistVoltageLowCumC.value_c, ScriptedDistVoltageLowCumC.value_d, ScriptedDistVoltageLowCumC.value_e, ScriptedDistVoltageLowCumC.value_f |
| G04_57_OverloadCountsColumns | StiClusteredColumnArea | StiClusteredColumnSeries, StiClusteredColumnSeries, StiClusteredColumnSeries, StiClusteredColumnSeries, StiClusteredColumnSeries, StiClusteredColumnSeries, StiClusteredColumnSeries | ScriptedDistVoltageLowD | ScriptedDistVoltageLowD.class_label | ScriptedDistVoltageLowD.value_ref, ScriptedDistVoltageLowD.value_a, ScriptedDistVoltageLowD.value_b, ScriptedDistVoltageLowD.value_c, ScriptedDistVoltageLowD.value_d, ScriptedDistVoltageLowD.value_e, ScriptedDistVoltageLowD.value_f |
| G04_57_LineChartLines | StiLineArea | StiLineSeries, StiLineSeries, StiLineSeries, StiLineSeries, StiLineSeries, StiLineSeries, StiLineSeries | ScriptedDistVoltageLowCumD | ScriptedDistVoltageLowCumD.class_label | ScriptedDistVoltageLowCumD.value_ref, ScriptedDistVoltageLowCumD.value_a, ScriptedDistVoltageLowCumD.value_b, ScriptedDistVoltageLowCumD.value_c, ScriptedDistVoltageLowCumD.value_d, ScriptedDistVoltageLowCumD.value_e, ScriptedDistVoltageLowCumD.value_f |
| G04_58_OverloadCountsColumns | StiClusteredColumnArea | StiClusteredColumnSeries, StiClusteredColumnSeries, StiClusteredColumnSeries, StiClusteredColumnSeries, StiClusteredColumnSeries, StiClusteredColumnSeries, StiClusteredColumnSeries | ScriptedDistVoltageLowD | ScriptedDistVoltageLowD.class_label | ScriptedDistVoltageLowD.value_ref, ScriptedDistVoltageLowD.value_a, ScriptedDistVoltageLowD.value_b, ScriptedDistVoltageLowD.value_c, ScriptedDistVoltageLowD.value_d, ScriptedDistVoltageLowD.value_e, ScriptedDistVoltageLowD.value_f |
| G04_59_LineChartLines | StiLineArea | StiLineSeries, StiLineSeries, StiLineSeries, StiLineSeries, StiLineSeries, StiLineSeries, StiLineSeries | ScriptedDistVoltageLowCumD | ScriptedDistVoltageLowCumD.class_label | ScriptedDistVoltageLowCumD.value_ref, ScriptedDistVoltageLowCumD.value_a, ScriptedDistVoltageLowCumD.value_b, ScriptedDistVoltageLowCumD.value_c, ScriptedDistVoltageLowCumD.value_d, ScriptedDistVoltageLowCumD.value_e, ScriptedDistVoltageLowCumD.value_f |
| G04_60_OverloadCountsColumns | StiClusteredColumnArea | StiClusteredColumnSeries, StiClusteredColumnSeries, StiClusteredColumnSeries, StiClusteredColumnSeries, StiClusteredColumnSeries, StiClusteredColumnSeries, StiClusteredColumnSeries | ScriptedDistVoltageHighA | ScriptedDistVoltageHighA.class_label | ScriptedDistVoltageHighA.value_ref, ScriptedDistVoltageHighA.value_a, ScriptedDistVoltageHighA.value_b, ScriptedDistVoltageHighA.value_c, ScriptedDistVoltageHighA.value_d, ScriptedDistVoltageHighA.value_e, ScriptedDistVoltageHighA.value_f |
| G04_60_LineChartLines | StiLineArea | StiLineSeries, StiLineSeries, StiLineSeries, StiLineSeries, StiLineSeries, StiLineSeries, StiLineSeries | ScriptedDistVoltageHighCumA | ScriptedDistVoltageHighCumA.class_label | ScriptedDistVoltageHighCumA.value_ref, ScriptedDistVoltageHighCumA.value_a, ScriptedDistVoltageHighCumA.value_b, ScriptedDistVoltageHighCumA.value_c, ScriptedDistVoltageHighCumA.value_d, ScriptedDistVoltageHighCumA.value_e, ScriptedDistVoltageHighCumA.value_f |
| G04_61_OverloadCountsColumns | StiClusteredColumnArea | StiClusteredColumnSeries, StiClusteredColumnSeries, StiClusteredColumnSeries, StiClusteredColumnSeries, StiClusteredColumnSeries, StiClusteredColumnSeries, StiClusteredColumnSeries | ScriptedDistVoltageHighA | ScriptedDistVoltageHighA.class_label | ScriptedDistVoltageHighA.value_ref, ScriptedDistVoltageHighA.value_a, ScriptedDistVoltageHighA.value_b, ScriptedDistVoltageHighA.value_c, ScriptedDistVoltageHighA.value_d, ScriptedDistVoltageHighA.value_e, ScriptedDistVoltageHighA.value_f |
| G04_62_LineChartLines | StiLineArea | StiLineSeries, StiLineSeries, StiLineSeries, StiLineSeries, StiLineSeries, StiLineSeries, StiLineSeries | ScriptedDistVoltageHighCumA | ScriptedDistVoltageHighCumA.class_label | ScriptedDistVoltageHighCumA.value_ref, ScriptedDistVoltageHighCumA.value_a, ScriptedDistVoltageHighCumA.value_b, ScriptedDistVoltageHighCumA.value_c, ScriptedDistVoltageHighCumA.value_d, ScriptedDistVoltageHighCumA.value_e, ScriptedDistVoltageHighCumA.value_f |
| G04_63_OverloadCountsColumns | StiClusteredColumnArea | StiClusteredColumnSeries, StiClusteredColumnSeries, StiClusteredColumnSeries, StiClusteredColumnSeries, StiClusteredColumnSeries, StiClusteredColumnSeries, StiClusteredColumnSeries | ScriptedDistVoltageHighB | ScriptedDistVoltageHighB.class_label | ScriptedDistVoltageHighB.value_ref, ScriptedDistVoltageHighB.value_a, ScriptedDistVoltageHighB.value_b, ScriptedDistVoltageHighB.value_c, ScriptedDistVoltageHighB.value_d, ScriptedDistVoltageHighB.value_e, ScriptedDistVoltageHighB.value_f |
| G04_63_LineChartLines | StiLineArea | StiLineSeries, StiLineSeries, StiLineSeries, StiLineSeries, StiLineSeries, StiLineSeries, StiLineSeries | ScriptedDistVoltageHighCumB | ScriptedDistVoltageHighCumB.class_label | ScriptedDistVoltageHighCumB.value_ref, ScriptedDistVoltageHighCumB.value_a, ScriptedDistVoltageHighCumB.value_b, ScriptedDistVoltageHighCumB.value_c, ScriptedDistVoltageHighCumB.value_d, ScriptedDistVoltageHighCumB.value_e, ScriptedDistVoltageHighCumB.value_f |
| G04_64_OverloadCountsColumns | StiClusteredColumnArea | StiClusteredColumnSeries, StiClusteredColumnSeries, StiClusteredColumnSeries, StiClusteredColumnSeries, StiClusteredColumnSeries, StiClusteredColumnSeries, StiClusteredColumnSeries | ScriptedDistVoltageHighB | ScriptedDistVoltageHighB.class_label | ScriptedDistVoltageHighB.value_ref, ScriptedDistVoltageHighB.value_a, ScriptedDistVoltageHighB.value_b, ScriptedDistVoltageHighB.value_c, ScriptedDistVoltageHighB.value_d, ScriptedDistVoltageHighB.value_e, ScriptedDistVoltageHighB.value_f |
| G04_65_LineChartLines | StiLineArea | StiLineSeries, StiLineSeries, StiLineSeries, StiLineSeries, StiLineSeries, StiLineSeries, StiLineSeries | ScriptedDistVoltageHighCumB | ScriptedDistVoltageHighCumB.class_label | ScriptedDistVoltageHighCumB.value_ref, ScriptedDistVoltageHighCumB.value_a, ScriptedDistVoltageHighCumB.value_b, ScriptedDistVoltageHighCumB.value_c, ScriptedDistVoltageHighCumB.value_d, ScriptedDistVoltageHighCumB.value_e, ScriptedDistVoltageHighCumB.value_f |
| G04_66_OverloadCountsColumns | StiClusteredColumnArea | StiClusteredColumnSeries, StiClusteredColumnSeries, StiClusteredColumnSeries, StiClusteredColumnSeries, StiClusteredColumnSeries, StiClusteredColumnSeries, StiClusteredColumnSeries | ScriptedDistVoltageHighC | ScriptedDistVoltageHighC.class_label | ScriptedDistVoltageHighC.value_ref, ScriptedDistVoltageHighC.value_a, ScriptedDistVoltageHighC.value_b, ScriptedDistVoltageHighC.value_c, ScriptedDistVoltageHighC.value_d, ScriptedDistVoltageHighC.value_e, ScriptedDistVoltageHighC.value_f |
| G04_66_LineChartLines | StiLineArea | StiLineSeries, StiLineSeries, StiLineSeries, StiLineSeries, StiLineSeries, StiLineSeries, StiLineSeries | ScriptedDistVoltageHighCumC | ScriptedDistVoltageHighCumC.class_label | ScriptedDistVoltageHighCumC.value_ref, ScriptedDistVoltageHighCumC.value_a, ScriptedDistVoltageHighCumC.value_b, ScriptedDistVoltageHighCumC.value_c, ScriptedDistVoltageHighCumC.value_d, ScriptedDistVoltageHighCumC.value_e, ScriptedDistVoltageHighCumC.value_f |
| G04_67_OverloadCountsColumns | StiClusteredColumnArea | StiClusteredColumnSeries, StiClusteredColumnSeries, StiClusteredColumnSeries, StiClusteredColumnSeries, StiClusteredColumnSeries, StiClusteredColumnSeries, StiClusteredColumnSeries | ScriptedDistVoltageHighC | ScriptedDistVoltageHighC.class_label | ScriptedDistVoltageHighC.value_ref, ScriptedDistVoltageHighC.value_a, ScriptedDistVoltageHighC.value_b, ScriptedDistVoltageHighC.value_c, ScriptedDistVoltageHighC.value_d, ScriptedDistVoltageHighC.value_e, ScriptedDistVoltageHighC.value_f |
| G04_68_LineChartLines | StiLineArea | StiLineSeries, StiLineSeries, StiLineSeries, StiLineSeries, StiLineSeries, StiLineSeries, StiLineSeries | ScriptedDistVoltageHighCumC | ScriptedDistVoltageHighCumC.class_label | ScriptedDistVoltageHighCumC.value_ref, ScriptedDistVoltageHighCumC.value_a, ScriptedDistVoltageHighCumC.value_b, ScriptedDistVoltageHighCumC.value_c, ScriptedDistVoltageHighCumC.value_d, ScriptedDistVoltageHighCumC.value_e, ScriptedDistVoltageHighCumC.value_f |
| G04_69_OverloadCountsColumns | StiClusteredColumnArea | StiClusteredColumnSeries, StiClusteredColumnSeries, StiClusteredColumnSeries, StiClusteredColumnSeries, StiClusteredColumnSeries, StiClusteredColumnSeries, StiClusteredColumnSeries | ScriptedDistVoltageHighD | ScriptedDistVoltageHighD.class_label | ScriptedDistVoltageHighD.value_ref, ScriptedDistVoltageHighD.value_a, ScriptedDistVoltageHighD.value_b, ScriptedDistVoltageHighD.value_c, ScriptedDistVoltageHighD.value_d, ScriptedDistVoltageHighD.value_e, ScriptedDistVoltageHighD.value_f |
| G04_69_LineChartLines | StiLineArea | StiLineSeries, StiLineSeries, StiLineSeries, StiLineSeries, StiLineSeries, StiLineSeries, StiLineSeries | ScriptedDistVoltageHighCumD | ScriptedDistVoltageHighCumD.class_label | ScriptedDistVoltageHighCumD.value_ref, ScriptedDistVoltageHighCumD.value_a, ScriptedDistVoltageHighCumD.value_b, ScriptedDistVoltageHighCumD.value_c, ScriptedDistVoltageHighCumD.value_d, ScriptedDistVoltageHighCumD.value_e, ScriptedDistVoltageHighCumD.value_f |
| G04_70_OverloadCountsColumns | StiClusteredColumnArea | StiClusteredColumnSeries, StiClusteredColumnSeries, StiClusteredColumnSeries, StiClusteredColumnSeries, StiClusteredColumnSeries, StiClusteredColumnSeries, StiClusteredColumnSeries | ScriptedDistVoltageHighD | ScriptedDistVoltageHighD.class_label | ScriptedDistVoltageHighD.value_ref, ScriptedDistVoltageHighD.value_a, ScriptedDistVoltageHighD.value_b, ScriptedDistVoltageHighD.value_c, ScriptedDistVoltageHighD.value_d, ScriptedDistVoltageHighD.value_e, ScriptedDistVoltageHighD.value_f |
| G04_71_LineChartLines | StiLineArea | StiLineSeries, StiLineSeries, StiLineSeries, StiLineSeries, StiLineSeries, StiLineSeries, StiLineSeries | ScriptedDistVoltageHighCumD | ScriptedDistVoltageHighCumD.class_label | ScriptedDistVoltageHighCumD.value_ref, ScriptedDistVoltageHighCumD.value_a, ScriptedDistVoltageHighCumD.value_b, ScriptedDistVoltageHighCumD.value_c, ScriptedDistVoltageHighCumD.value_d, ScriptedDistVoltageHighCumD.value_e, ScriptedDistVoltageHighCumD.value_f |

**Bänder**

| Band | Art | Datenquelle | Filter | Sortierung | CanBreak | PrintOnAllPages |
|---|---|---|---|---|---|---|
| G04_1_quality_TitleBand (3 Texte) | DataBand | ScriptedReportMeta | ScriptedPageHeader.included_chapters.Contains(",thermal,") | – | Standard | – |
| G04_2_OverloadCountsChart_Band (1 Texte) | DataBand | ScriptedReportMeta | !ScriptedReportMeta.empty_tables.Contains(",ScriptedCriterionTotals,"); ScriptedPageHeader.included_chapters.Contains(",thermal,") | – | Standard | – |
| G04_3_OverloadCountsNone_Band (1 Texte) | DataBand | ScriptedReportMeta | ScriptedReportMeta.empty_tables.Contains(",ScriptedCriterionTotals,"); ScriptedPageHeader.included_chapters.Contains(",thermal,") | – | Standard | – |
| G04_4_Quality_HeaderBand (5 Texte) | HeaderBand | – | – | – | Standard | Standard |
| G04_5_Quality_DataBand (5 Texte) | DataBand | ScriptedCriterionTotals | ScriptedCriterionTotals.criterion_group == "thermal"; ScriptedPageHeader.included_chapters.Contains(",thermal,") | – | True | – |
| G04_6_Quality_SubheadingBand (1 Texte) | HeaderBand | – | – | – | Standard | False |
| G04_7_MethodLevels_Band (1 Texte) | DataBand | ScriptedReportMeta | ScriptedPageHeader.report_options.Contains("_a,"); ScriptedPageHeader.included_chapters.Contains(",thermal,") | – | Standard | – |
| G04_8_OverloadCountsChart_Band (2 Texte) | DataBand | ScriptedReportMeta | ScriptedPageHeader.report_options.Contains(",thermal_full_pair_a,"); ScriptedPageHeader.included_chapters.Contains(",thermal,") | – | Standard | – |
| G04_9_OverloadCountsChart_Band (1 Texte) | DataBand | ScriptedReportMeta | ScriptedPageHeader.report_options.Contains(",thermal_full_alone_a,"); ScriptedPageHeader.included_chapters.Contains(",thermal,") | – | Standard | – |
| G04_10_LineChart_Band (1 Texte) | DataBand | ScriptedReportMeta | ScriptedPageHeader.report_options.Contains(",thermal_full_cum_alone_a,"); ScriptedPageHeader.included_chapters.Contains(",thermal,") | – | Standard | – |
| G04_11_OverloadCountsChart_Band (2 Texte) | DataBand | ScriptedReportMeta | ScriptedPageHeader.report_options.Contains(",thermal_full_pair_b,"); ScriptedPageHeader.included_chapters.Contains(",thermal,") | – | Standard | – |
| G04_12_OverloadCountsChart_Band (1 Texte) | DataBand | ScriptedReportMeta | ScriptedPageHeader.report_options.Contains(",thermal_full_alone_b,"); ScriptedPageHeader.included_chapters.Contains(",thermal,") | – | Standard | – |
| G04_13_LineChart_Band (1 Texte) | DataBand | ScriptedReportMeta | ScriptedPageHeader.report_options.Contains(",thermal_full_cum_alone_b,"); ScriptedPageHeader.included_chapters.Contains(",thermal,") | – | Standard | – |
| G04_14_OverloadCountsChart_Band (2 Texte) | DataBand | ScriptedReportMeta | ScriptedPageHeader.report_options.Contains(",thermal_full_pair_c,"); ScriptedPageHeader.included_chapters.Contains(",thermal,") | – | Standard | – |
| G04_15_OverloadCountsChart_Band (1 Texte) | DataBand | ScriptedReportMeta | ScriptedPageHeader.report_options.Contains(",thermal_full_alone_c,"); ScriptedPageHeader.included_chapters.Contains(",thermal,") | – | Standard | – |
| G04_16_LineChart_Band (1 Texte) | DataBand | ScriptedReportMeta | ScriptedPageHeader.report_options.Contains(",thermal_full_cum_alone_c,"); ScriptedPageHeader.included_chapters.Contains(",thermal,") | – | Standard | – |
| G04_17_OverloadCountsChart_Band (2 Texte) | DataBand | ScriptedReportMeta | ScriptedPageHeader.report_options.Contains(",thermal_full_pair_d,"); ScriptedPageHeader.included_chapters.Contains(",thermal,") | – | Standard | – |
| G04_18_OverloadCountsChart_Band (1 Texte) | DataBand | ScriptedReportMeta | ScriptedPageHeader.report_options.Contains(",thermal_full_alone_d,"); ScriptedPageHeader.included_chapters.Contains(",thermal,") | – | Standard | – |
| G04_19_LineChart_Band (1 Texte) | DataBand | ScriptedReportMeta | ScriptedPageHeader.report_options.Contains(",thermal_full_cum_alone_d,"); ScriptedPageHeader.included_chapters.Contains(",thermal,") | – | Standard | – |
| G04_20_OverloadCountsChart_Band (2 Texte) | DataBand | ScriptedReportMeta | ScriptedPageHeader.report_options.Contains(",thermal_excess_pair_a,"); ScriptedPageHeader.included_chapters.Contains(",thermal,") | – | Standard | – |
| G04_21_OverloadCountsChart_Band (1 Texte) | DataBand | ScriptedReportMeta | ScriptedPageHeader.report_options.Contains(",thermal_excess_alone_a,"); ScriptedPageHeader.included_chapters.Contains(",thermal,") | – | Standard | – |
| G04_22_LineChart_Band (1 Texte) | DataBand | ScriptedReportMeta | ScriptedPageHeader.report_options.Contains(",thermal_excess_cum_alone_a,"); ScriptedPageHeader.included_chapters.Contains(",thermal,") | – | Standard | – |
| G04_23_OverloadCountsChart_Band (2 Texte) | DataBand | ScriptedReportMeta | ScriptedPageHeader.report_options.Contains(",thermal_excess_pair_b,"); ScriptedPageHeader.included_chapters.Contains(",thermal,") | – | Standard | – |
| G04_24_OverloadCountsChart_Band (1 Texte) | DataBand | ScriptedReportMeta | ScriptedPageHeader.report_options.Contains(",thermal_excess_alone_b,"); ScriptedPageHeader.included_chapters.Contains(",thermal,") | – | Standard | – |
| G04_25_LineChart_Band (1 Texte) | DataBand | ScriptedReportMeta | ScriptedPageHeader.report_options.Contains(",thermal_excess_cum_alone_b,"); ScriptedPageHeader.included_chapters.Contains(",thermal,") | – | Standard | – |
| G04_26_OverloadCountsChart_Band (2 Texte) | DataBand | ScriptedReportMeta | ScriptedPageHeader.report_options.Contains(",thermal_excess_pair_c,"); ScriptedPageHeader.included_chapters.Contains(",thermal,") | – | Standard | – |
| G04_27_OverloadCountsChart_Band (1 Texte) | DataBand | ScriptedReportMeta | ScriptedPageHeader.report_options.Contains(",thermal_excess_alone_c,"); ScriptedPageHeader.included_chapters.Contains(",thermal,") | – | Standard | – |
| G04_28_LineChart_Band (1 Texte) | DataBand | ScriptedReportMeta | ScriptedPageHeader.report_options.Contains(",thermal_excess_cum_alone_c,"); ScriptedPageHeader.included_chapters.Contains(",thermal,") | – | Standard | – |
| G04_29_OverloadCountsChart_Band (2 Texte) | DataBand | ScriptedReportMeta | ScriptedPageHeader.report_options.Contains(",thermal_excess_pair_d,"); ScriptedPageHeader.included_chapters.Contains(",thermal,") | – | Standard | – |
| G04_30_OverloadCountsChart_Band (1 Texte) | DataBand | ScriptedReportMeta | ScriptedPageHeader.report_options.Contains(",thermal_excess_alone_d,"); ScriptedPageHeader.included_chapters.Contains(",thermal,") | – | Standard | – |
| G04_31_LineChart_Band (1 Texte) | DataBand | ScriptedReportMeta | ScriptedPageHeader.report_options.Contains(",thermal_excess_cum_alone_d,"); ScriptedPageHeader.included_chapters.Contains(",thermal,") | – | Standard | – |
| G04_32_Quality_HeaderBand (6 Texte) | HeaderBand | – | – | – | Standard | Standard |
| G04_33_Quality_DataBand (6 Texte) | DataBand | ScriptedDistributionTotals | ScriptedDistributionTotals.criterion_group == "thermal"; ScriptedPageHeader.included_chapters.Contains(",thermal,") | – | True | – |
| G04_34_Quality_SubheadingBand (1 Texte) | HeaderBand | – | – | – | Standard | False |
| G04_35_MethodLevels_Band (1 Texte) | DataBand | ScriptedListCounts | ScriptedListCounts.list_id == "thermal"; ScriptedPageHeader.included_chapters.Contains(",thermal,") | – | Standard | – |
| G04_36_Quality_HeaderBand (8 Texte) | HeaderBand | – | – | – | Standard | Standard |
| G04_37_Quality_DataBand (8 Texte) | DataBand | ScriptedElementRanking | ScriptedElementRanking.criterion_group == "thermal"; ScriptedElementRanking.shown == 1; ScriptedPageHeader.included_chapters.Contains(",thermal,") | – | True | – |
| G04_38_quality_TitleBand (3 Texte) | DataBand | ScriptedReportMeta | ScriptedPageHeader.included_chapters.Contains(",voltage,") | – | Standard | – |
| G04_39_Quality_HeaderBand (5 Texte) | HeaderBand | – | – | – | Standard | Standard |
| G04_40_Quality_DataBand (5 Texte) | DataBand | ScriptedCriterionTotals | ScriptedCriterionTotals.criterion_group == "voltage"; ScriptedPageHeader.included_chapters.Contains(",voltage,") | – | True | – |
| G04_41_OverloadCountsNone_Band (1 Texte) | DataBand | ScriptedReportMeta | ScriptedReportMeta.empty_tables.Contains(",ScriptedCriterionTotals,"); ScriptedPageHeader.included_chapters.Contains(",voltage,") | – | Standard | – |
| G04_42_Quality_SubheadingBand (1 Texte) | HeaderBand | – | – | – | Standard | False |
| G04_43_MethodLevels_Band (1 Texte) | DataBand | ScriptedReportMeta | ScriptedPageHeader.report_options.Contains("_a,"); ScriptedPageHeader.included_chapters.Contains(",voltage,") | – | Standard | – |
| G04_44_OverloadCountsChart_Band (1 Texte) | DataBand | ScriptedReportMeta | ScriptedPageHeader.report_options.Contains(",voltage_full_alone_a,"); ScriptedPageHeader.included_chapters.Contains(",voltage,") | – | Standard | – |
| G04_45_OverloadCountsChart_Band (1 Texte) | DataBand | ScriptedReportMeta | ScriptedPageHeader.report_options.Contains(",voltage_full_alone_b,"); ScriptedPageHeader.included_chapters.Contains(",voltage,") | – | Standard | – |
| G04_46_OverloadCountsChart_Band (1 Texte) | DataBand | ScriptedReportMeta | ScriptedPageHeader.report_options.Contains(",voltage_full_alone_c,"); ScriptedPageHeader.included_chapters.Contains(",voltage,") | – | Standard | – |
| G04_47_OverloadCountsChart_Band (1 Texte) | DataBand | ScriptedReportMeta | ScriptedPageHeader.report_options.Contains(",voltage_full_alone_d,"); ScriptedPageHeader.included_chapters.Contains(",voltage,") | – | Standard | – |
| G04_48_OverloadCountsChart_Band (2 Texte) | DataBand | ScriptedReportMeta | ScriptedPageHeader.report_options.Contains(",voltage_low_pair_a,"); ScriptedPageHeader.included_chapters.Contains(",voltage,") | – | Standard | – |
| G04_49_OverloadCountsChart_Band (1 Texte) | DataBand | ScriptedReportMeta | ScriptedPageHeader.report_options.Contains(",voltage_low_alone_a,"); ScriptedPageHeader.included_chapters.Contains(",voltage,") | – | Standard | – |
| G04_50_LineChart_Band (1 Texte) | DataBand | ScriptedReportMeta | ScriptedPageHeader.report_options.Contains(",voltage_low_cum_alone_a,"); ScriptedPageHeader.included_chapters.Contains(",voltage,") | – | Standard | – |
| G04_51_OverloadCountsChart_Band (2 Texte) | DataBand | ScriptedReportMeta | ScriptedPageHeader.report_options.Contains(",voltage_low_pair_b,"); ScriptedPageHeader.included_chapters.Contains(",voltage,") | – | Standard | – |
| G04_52_OverloadCountsChart_Band (1 Texte) | DataBand | ScriptedReportMeta | ScriptedPageHeader.report_options.Contains(",voltage_low_alone_b,"); ScriptedPageHeader.included_chapters.Contains(",voltage,") | – | Standard | – |
| G04_53_LineChart_Band (1 Texte) | DataBand | ScriptedReportMeta | ScriptedPageHeader.report_options.Contains(",voltage_low_cum_alone_b,"); ScriptedPageHeader.included_chapters.Contains(",voltage,") | – | Standard | – |
| G04_54_OverloadCountsChart_Band (2 Texte) | DataBand | ScriptedReportMeta | ScriptedPageHeader.report_options.Contains(",voltage_low_pair_c,"); ScriptedPageHeader.included_chapters.Contains(",voltage,") | – | Standard | – |
| G04_55_OverloadCountsChart_Band (1 Texte) | DataBand | ScriptedReportMeta | ScriptedPageHeader.report_options.Contains(",voltage_low_alone_c,"); ScriptedPageHeader.included_chapters.Contains(",voltage,") | – | Standard | – |
| G04_56_LineChart_Band (1 Texte) | DataBand | ScriptedReportMeta | ScriptedPageHeader.report_options.Contains(",voltage_low_cum_alone_c,"); ScriptedPageHeader.included_chapters.Contains(",voltage,") | – | Standard | – |
| G04_57_OverloadCountsChart_Band (2 Texte) | DataBand | ScriptedReportMeta | ScriptedPageHeader.report_options.Contains(",voltage_low_pair_d,"); ScriptedPageHeader.included_chapters.Contains(",voltage,") | – | Standard | – |
| G04_58_OverloadCountsChart_Band (1 Texte) | DataBand | ScriptedReportMeta | ScriptedPageHeader.report_options.Contains(",voltage_low_alone_d,"); ScriptedPageHeader.included_chapters.Contains(",voltage,") | – | Standard | – |
| G04_59_LineChart_Band (1 Texte) | DataBand | ScriptedReportMeta | ScriptedPageHeader.report_options.Contains(",voltage_low_cum_alone_d,"); ScriptedPageHeader.included_chapters.Contains(",voltage,") | – | Standard | – |
| G04_60_OverloadCountsChart_Band (2 Texte) | DataBand | ScriptedReportMeta | ScriptedPageHeader.report_options.Contains(",voltage_high_pair_a,"); ScriptedPageHeader.included_chapters.Contains(",voltage,") | – | Standard | – |
| G04_61_OverloadCountsChart_Band (1 Texte) | DataBand | ScriptedReportMeta | ScriptedPageHeader.report_options.Contains(",voltage_high_alone_a,"); ScriptedPageHeader.included_chapters.Contains(",voltage,") | – | Standard | – |
| G04_62_LineChart_Band (1 Texte) | DataBand | ScriptedReportMeta | ScriptedPageHeader.report_options.Contains(",voltage_high_cum_alone_a,"); ScriptedPageHeader.included_chapters.Contains(",voltage,") | – | Standard | – |
| G04_63_OverloadCountsChart_Band (2 Texte) | DataBand | ScriptedReportMeta | ScriptedPageHeader.report_options.Contains(",voltage_high_pair_b,"); ScriptedPageHeader.included_chapters.Contains(",voltage,") | – | Standard | – |
| G04_64_OverloadCountsChart_Band (1 Texte) | DataBand | ScriptedReportMeta | ScriptedPageHeader.report_options.Contains(",voltage_high_alone_b,"); ScriptedPageHeader.included_chapters.Contains(",voltage,") | – | Standard | – |
| G04_65_LineChart_Band (1 Texte) | DataBand | ScriptedReportMeta | ScriptedPageHeader.report_options.Contains(",voltage_high_cum_alone_b,"); ScriptedPageHeader.included_chapters.Contains(",voltage,") | – | Standard | – |
| G04_66_OverloadCountsChart_Band (2 Texte) | DataBand | ScriptedReportMeta | ScriptedPageHeader.report_options.Contains(",voltage_high_pair_c,"); ScriptedPageHeader.included_chapters.Contains(",voltage,") | – | Standard | – |
| G04_67_OverloadCountsChart_Band (1 Texte) | DataBand | ScriptedReportMeta | ScriptedPageHeader.report_options.Contains(",voltage_high_alone_c,"); ScriptedPageHeader.included_chapters.Contains(",voltage,") | – | Standard | – |
| G04_68_LineChart_Band (1 Texte) | DataBand | ScriptedReportMeta | ScriptedPageHeader.report_options.Contains(",voltage_high_cum_alone_c,"); ScriptedPageHeader.included_chapters.Contains(",voltage,") | – | Standard | – |
| G04_69_OverloadCountsChart_Band (2 Texte) | DataBand | ScriptedReportMeta | ScriptedPageHeader.report_options.Contains(",voltage_high_pair_d,"); ScriptedPageHeader.included_chapters.Contains(",voltage,") | – | Standard | – |
| G04_70_OverloadCountsChart_Band (1 Texte) | DataBand | ScriptedReportMeta | ScriptedPageHeader.report_options.Contains(",voltage_high_alone_d,"); ScriptedPageHeader.included_chapters.Contains(",voltage,") | – | Standard | – |
| G04_71_LineChart_Band (1 Texte) | DataBand | ScriptedReportMeta | ScriptedPageHeader.report_options.Contains(",voltage_high_cum_alone_d,"); ScriptedPageHeader.included_chapters.Contains(",voltage,") | – | Standard | – |
| G04_72_Quality_HeaderBand (6 Texte) | HeaderBand | – | – | – | Standard | Standard |
| G04_73_Quality_DataBand (6 Texte) | DataBand | ScriptedDistributionTotals | ScriptedDistributionTotals.criterion_group == "voltage"; ScriptedPageHeader.included_chapters.Contains(",voltage,") | – | True | – |
| G04_74_Quality_SubheadingBand (1 Texte) | HeaderBand | – | – | – | Standard | False |
| G04_75_MethodLevels_Band (1 Texte) | DataBand | ScriptedListCounts | ScriptedListCounts.list_id == "voltage"; ScriptedPageHeader.included_chapters.Contains(",voltage,") | – | Standard | – |
| G04_76_Quality_HeaderBand (8 Texte) | HeaderBand | – | – | – | Standard | Standard |
| G04_77_Quality_DataBand (8 Texte) | DataBand | ScriptedElementRanking | ScriptedElementRanking.criterion_group == "voltage"; ScriptedElementRanking.shown == 1; ScriptedPageHeader.included_chapters.Contains(",voltage,") | – | True | – |

## Gridlens · 05_Contingency.pg

- **Titel / Zweck**: Contingency Assessment – Contingency analysis of the reference network (n-1) and of each planning network ((n-1)') at the study times in the outage windows.
- **Seite**: 29.7 × 21 cm, Landscape · Ränder (links, oben, rechts, unten): 1.5,1.2,1.5,1.2
- **Kopfzeile**: NETWORK STATE AND PLANNED OUTAGE ANALYSIS \| Study: {ScriptedPageHeader.study_name}  \|  Model: {ScriptedPageHeader.model_name}  \|  Run: {ScriptedPageHeader.run_id}
- **Fußzeile**: PRE-ASSESSMENT \| NOT FOR OPERATIONAL USE  ·  {ScriptedPageHeader.template_version} · contract {ScriptedPageHeader.data_contract_version} · publisher {ScriptedPageHeader.publisher_version} \| Page {PageNumber} of {TotalPageCount}
- **Lesezeichen**: Contingency Assessment, Time Criticality
- **Verweise**: keine
- **Abhängig von**: ScriptedCaseStatistics, ScriptedContingencyElements, ScriptedContingencyRanking, ScriptedEpisodeRanking, ScriptedListCounts, ScriptedNminusExceedance, ScriptedPageHeader, ScriptedReportMeta, ScriptedTimeCriticality
- **Verwendete Felder**: ScriptedCaseStatistics: assessment, case_name, completeness_text, critical_lines, critical_nodes, critical_transformers, level, new_elements, violation, worsened_elements; ScriptedContingencyElements: cases_text, criterion, element_name, element_type, findings_text, rank, reference_text, shown, status, violation, worst_text; ScriptedContingencyRanking: contingency_name, finding_count, rank; ScriptedEpisodeRanking: case_name, change_text, criterion, duration_text, element_name, element_type, peak_text, period_text, rank, shown, status, violation; ScriptedListCounts: list_id, text; ScriptedNminusExceedance: any_text, case_name, criterion, first_text, fourth_text, largest_text, level, note, second_text, violation; ScriptedPageHeader: data_contract_version, included_chapters, model_name, publisher_version, run_id, study_name, template_version; ScriptedReportMeta: empty_tables; ScriptedTimeCriticality: time_label, value_a, value_ref
- **Ausdrücke**: {PageNumber} {TotalPageCount}
- **Bedingte Formatierung**: 8 Bedingung(en), Farben 122:86:0, 145:13:48, 255:232:237, 255:243:205
- **Schriften**: Segoe UI,8 (41), Segoe UI,8,Bold (36), Segoe UI,9 (7), Segoe UI,11,Bold (4), Segoe UI,8.5,Italic (3), Segoe UI,15,Bold (2), Segoe UI,9,Bold (2), Tahoma,8 (2), Segoe UI,7.5 (2), Segoe UI,8.5,Bold (1), Segoe UI,8.5 (1), Segoe UI,10,Bold (1), Tahoma,12,Bold (1), Arial,8 (1)
- **PowerFactory-Kompatibilität**: kein GroupHeaderBand; Feldnamen ohne Ziffern; leere Listen selbstschließend; jedes Diagramm liest seine eigene Tabelle direkt; eingebettetes Logo 27 kB

**Diagramme**

| Diagramm | Fläche | Reihen | Datenquelle | Argument | Werte |
|---|---|---|---|---|---|
| G05_18_TimeCourseChart | StiLineArea | StiLineSeries, StiLineSeries | ScriptedTimeCriticality | ScriptedTimeCriticality.time_label | ScriptedTimeCriticality.value_ref, ScriptedTimeCriticality.value_a |

**Bänder**

| Band | Art | Datenquelle | Filter | Sortierung | CanBreak | PrintOnAllPages |
|---|---|---|---|---|---|---|
| G05_1_quality_TitleBand (3 Texte) | DataBand | ScriptedReportMeta | ScriptedPageHeader.included_chapters.Contains(",contingency,") | – | Standard | – |
| G05_2_Quality_HeaderBand (9 Texte) | HeaderBand | – | – | – | Standard | Standard |
| G05_3_Quality_DataBand (9 Texte) | DataBand | ScriptedCaseStatistics | ScriptedCaseStatistics.level != "n-0"; ScriptedPageHeader.included_chapters.Contains(",contingency,") | – | True | – |
| G05_4_OverloadCountsNone_Band (1 Texte) | DataBand | ScriptedReportMeta | ScriptedReportMeta.empty_tables.Contains(",ScriptedCaseStatistics,"); ScriptedPageHeader.included_chapters.Contains(",contingency,") | – | Standard | – |
| G05_5_Quality_SubheadingBand (1 Texte) | HeaderBand | – | – | – | Standard | False |
| G05_6_MethodLevels_Band (1 Texte) | DataBand | ScriptedListCounts | ScriptedListCounts.list_id == "contingencies"; ScriptedPageHeader.included_chapters.Contains(",contingency,") | – | Standard | – |
| G05_7_Quality_HeaderBand (3 Texte) | HeaderBand | – | – | – | Standard | Standard |
| G05_8_Quality_DataBand (3 Texte) | DataBand | ScriptedContingencyRanking | ScriptedPageHeader.included_chapters.Contains(",contingency,") | – | True | – |
| G05_9_Quality_SubheadingBand (1 Texte) | HeaderBand | – | – | – | Standard | False |
| G05_10_MethodLevels_Band (1 Texte) | DataBand | ScriptedListCounts | ScriptedListCounts.list_id == "n1_elements"; ScriptedPageHeader.included_chapters.Contains(",contingency,") | – | Standard | – |
| G05_11_Quality_HeaderBand (7 Texte) | HeaderBand | – | – | – | Standard | Standard |
| G05_12_Quality_DataBand (7 Texte) | DataBand | ScriptedContingencyElements | ScriptedContingencyElements.shown == 1; ScriptedPageHeader.included_chapters.Contains(",contingency,") | – | True | – |
| G05_13_Quality_SubheadingBand (1 Texte) | HeaderBand | – | – | – | Standard | False |
| G05_14_MethodLevels_Band (1 Texte) | DataBand | ScriptedReportMeta | !ScriptedReportMeta.empty_tables.Contains(",ScriptedNminusExceedance,"); ScriptedPageHeader.included_chapters.Contains(",contingency,") | – | Standard | – |
| G05_15_Quality_HeaderBand (9 Texte) | HeaderBand | – | – | – | Standard | Standard |
| G05_16_Quality_DataBand (9 Texte) | DataBand | ScriptedNminusExceedance | ScriptedPageHeader.included_chapters.Contains(",contingency,") | – | True | – |
| G05_17_quality_TitleBand (3 Texte) | DataBand | ScriptedReportMeta | ScriptedPageHeader.included_chapters.Contains(",time,") | – | Standard | – |
| G05_18_TimeCourse_Band (1 Texte) | DataBand | ScriptedReportMeta | !ScriptedReportMeta.empty_tables.Contains(",ScriptedTimeCriticality,"); ScriptedPageHeader.included_chapters.Contains(",time,") | – | Standard | – |
| G05_19_Quality_SubheadingBand (1 Texte) | HeaderBand | – | – | – | Standard | False |
| G05_20_MethodLevels_Band (1 Texte) | DataBand | ScriptedListCounts | ScriptedListCounts.list_id == "episodes"; ScriptedPageHeader.included_chapters.Contains(",time,") | – | Standard | – |
| G05_21_Quality_HeaderBand (8 Texte) | HeaderBand | – | – | – | Standard | Standard |
| G05_22_Quality_DataBand (8 Texte) | DataBand | ScriptedEpisodeRanking | ScriptedEpisodeRanking.shown == 1; ScriptedPageHeader.included_chapters.Contains(",time,") | – | True | – |

## Gridlens · 06_Quality.pg

- **Titel / Zweck**: Outage Effectiveness – Did each planned outage take effect in its window, and does it last beyond it? Checked from the loading of its components (indirect, no switching state read).
- **Seite**: 29.7 × 21 cm, Landscape · Ränder (links, oben, rechts, unten): 1.5,1.2,1.5,1.2
- **Kopfzeile**: NETWORK STATE AND PLANNED OUTAGE ANALYSIS \| Study: {ScriptedPageHeader.study_name}  \|  Model: {ScriptedPageHeader.model_name}  \|  Run: {ScriptedPageHeader.run_id}
- **Fußzeile**: PRE-ASSESSMENT \| NOT FOR OPERATIONAL USE  ·  {ScriptedPageHeader.template_version} · contract {ScriptedPageHeader.data_contract_version} · publisher {ScriptedPageHeader.publisher_version} \| Page {PageNumber} of {TotalPageCount}
- **Lesezeichen**: Outage Effectiveness, Calculation Quality
- **Verweise**: keine
- **Abhängig von**: ScriptedCoverage, ScriptedListCounts, ScriptedModelQuality, ScriptedOutageEffects, ScriptedPageHeader, ScriptedReportMeta
- **Verwendete Felder**: ScriptedCoverage: case_name, contingencies_applicable, contingencies_defined, coverage_text, failed_cells, level, not_applicable_cells, not_comparable_cells, not_evaluated_cells, times_calculated, times_requested, violation; ScriptedListCounts: list_id, text; ScriptedModelQuality: affected_element, check_name, message, status; ScriptedOutageEffects: after_text, case_name, evidence, outage_name, status, violation, window_text; ScriptedPageHeader: data_contract_version, included_chapters, model_name, publisher_version, run_id, study_name, template_version; ScriptedReportMeta: empty_tables
- **Ausdrücke**: {PageNumber} {TotalPageCount}
- **Bedingte Formatierung**: 26 Bedingung(en), Farben 122:86:0, 145:13:48, 255:232:237, 255:243:205
- **Schriften**: Segoe UI,8.5 (13), Segoe UI,8.5,Bold (12), Segoe UI,8 (11), Segoe UI,8,Bold (10), Segoe UI,9 (6), Segoe UI,15,Bold (2), Segoe UI,7.5 (2), Segoe UI,11,Bold (1), Segoe UI,8.5,Italic (1)
- **PowerFactory-Kompatibilität**: kein GroupHeaderBand; Feldnamen ohne Ziffern; leere Listen selbstschließend; eingebettetes Logo 27 kB

**Bänder**

| Band | Art | Datenquelle | Filter | Sortierung | CanBreak | PrintOnAllPages |
|---|---|---|---|---|---|---|
| G06_1_quality_TitleBand (3 Texte) | DataBand | ScriptedReportMeta | ScriptedPageHeader.included_chapters.Contains(",effectiveness,") | – | Standard | – |
| G06_2_Quality_HeaderBand (6 Texte) | HeaderBand | – | – | – | Standard | Standard |
| G06_3_Quality_DataBand (6 Texte) | DataBand | ScriptedOutageEffects | ScriptedPageHeader.included_chapters.Contains(",effectiveness,") | – | True | – |
| G06_4_OverloadCountsNone_Band (1 Texte) | DataBand | ScriptedReportMeta | ScriptedReportMeta.empty_tables.Contains(",ScriptedOutageEffects,"); ScriptedPageHeader.included_chapters.Contains(",effectiveness,") | – | Standard | – |
| G06_5_quality_TitleBand (3 Texte) | DataBand | ScriptedReportMeta | ScriptedPageHeader.included_chapters.Contains(",quality,") | – | Standard | – |
| G06_6_Coverage_HeaderBand (11 Texte) | HeaderBand | – | – | – | Standard | Standard |
| G06_7_Coverage_DataBand (11 Texte) | DataBand | ScriptedCoverage | ScriptedPageHeader.included_chapters.Contains(",quality,") | – | True | – |
| G06_8_CoverageNone_Band (1 Texte) | DataBand | ScriptedReportMeta | ScriptedReportMeta.empty_tables.Contains(",ScriptedCoverage,"); ScriptedPageHeader.included_chapters.Contains(",quality,") | – | Standard | – |
| G06_9_Quality_SubheadingBand (1 Texte) | HeaderBand | – | – | – | Standard | False |
| G06_10_MethodLevels_Band (1 Texte) | DataBand | ScriptedListCounts | ScriptedListCounts.list_id == "checks"; ScriptedPageHeader.included_chapters.Contains(",quality,") | – | Standard | – |
| G06_11_Quality_HeaderBand (4 Texte) | HeaderBand | – | – | – | Standard | Standard |
| G06_12_Quality_DataBand (4 Texte) | DataBand | ScriptedModelQuality | ScriptedModelQuality.status != "PASS"; ScriptedPageHeader.included_chapters.Contains(",quality,") | – | True | – |

## Gridlens · 07_Method.pg

- **Titel / Zweck**: Methodology and Evidence – How the figures are formed, where every figure comes from and what the run cost.
- **Seite**: 29.7 × 21 cm, Landscape · Ränder (links, oben, rechts, unten): 1.5,1.2,1.5,1.2
- **Kopfzeile**: NETWORK STATE AND PLANNED OUTAGE ANALYSIS \| Study: {ScriptedPageHeader.study_name}  \|  Model: {ScriptedPageHeader.model_name}  \|  Run: {ScriptedPageHeader.run_id}
- **Fußzeile**: PRE-ASSESSMENT \| NOT FOR OPERATIONAL USE  ·  {ScriptedPageHeader.template_version} · contract {ScriptedPageHeader.data_contract_version} · publisher {ScriptedPageHeader.publisher_version} \| Page {PageNumber} of {TotalPageCount}
- **Lesezeichen**: Methodology and Evidence
- **Verweise**: keine
- **Abhängig von**: ScriptedAssessmentSettings, ScriptedListCounts, ScriptedPageHeader, ScriptedPerformance, ScriptedReportMeta, ScriptedResultProvenance
- **Verwendete Felder**: ScriptedAssessmentSettings: label, origin, section, status, unit, value_text; ScriptedListCounts: list_id, text; ScriptedPageHeader: data_contract_version, included_chapters, log_run_id, model_name, publisher_version, report_profile, run_id, study_name, template_version; ScriptedPerformance: item, note, section, value_text; ScriptedResultProvenance: case_name, content_text, level, object_name, object_path, status
- **Ausdrücke**: {PageNumber} {TotalPageCount}
- **Bedingte Formatierung**: 0 Bedingung(en), Farben keine
- **Schriften**: Segoe UI,8 (11), Segoe UI,9 (11), Segoe UI,8,Bold (10), Segoe UI,8.5,Bold (7), Segoe UI,8.5 (5), Segoe UI,11,Bold (3), Segoe UI,7.5 (3), Segoe UI,15,Bold (1), Segoe UI,8.5,Italic (1)
- **PowerFactory-Kompatibilität**: kein GroupHeaderBand; Feldnamen ohne Ziffern; leere Listen selbstschließend; eingebettetes Logo 27 kB

**Bänder**

| Band | Art | Datenquelle | Filter | Sortierung | CanBreak | PrintOnAllPages |
|---|---|---|---|---|---|---|
| G07_1_quality_TitleBand (3 Texte) | DataBand | ScriptedReportMeta | ScriptedPageHeader.included_chapters.Contains(",method,") | – | Standard | – |
| G07_2_MethodLevels_Band (1 Texte) | DataBand | ScriptedReportMeta | ScriptedPageHeader.included_chapters.Contains(",method,") | – | Standard | – |
| G07_3_MethodLevels_Band (1 Texte) | DataBand | ScriptedReportMeta | ScriptedPageHeader.included_chapters.Contains(",method,") | – | Standard | – |
| G07_4_MethodLevels_Band (1 Texte) | DataBand | ScriptedReportMeta | ScriptedPageHeader.included_chapters.Contains(",method,") | – | Standard | – |
| G07_5_MethodLevels_Band (1 Texte) | DataBand | ScriptedReportMeta | ScriptedPageHeader.included_chapters.Contains(",method,") | – | Standard | – |
| G07_6_MethodLevels_Band (1 Texte) | DataBand | ScriptedReportMeta | ScriptedPageHeader.included_chapters.Contains(",method,") | – | Standard | – |
| G07_7_MethodLevels_Band (1 Texte) | DataBand | ScriptedReportMeta | ScriptedPageHeader.included_chapters.Contains(",method,") | – | Standard | – |
| G07_8_Quality_SubheadingBand (1 Texte) | HeaderBand | – | – | – | Standard | False |
| G07_9_Provenance_HeaderBand (6 Texte) | HeaderBand | – | – | – | Standard | Standard |
| G07_10_Provenance_DataBand (6 Texte) | DataBand | ScriptedResultProvenance | ScriptedPageHeader.included_chapters.Contains(",method,") | – | True | – |
| G07_11_MethodLevels_Band (1 Texte) | DataBand | ScriptedReportMeta | ScriptedPageHeader.included_chapters.Contains(",method,") | – | Standard | – |
| G07_12_Quality_SubheadingBand (1 Texte) | HeaderBand | – | – | – | Standard | False |
| G07_13_MethodLevels_Band (1 Texte) | DataBand | ScriptedListCounts | ScriptedListCounts.list_id == "settings"; ScriptedPageHeader.included_chapters.Contains(",method,") | – | Standard | – |
| G07_14_Quality_HeaderBand (6 Texte) | HeaderBand | – | – | – | Standard | Standard |
| G07_15_Quality_DataBand (6 Texte) | DataBand | ScriptedAssessmentSettings | ScriptedAssessmentSettings.origin != "default"; ScriptedPageHeader.included_chapters.Contains(",method,") | – | True | – |
| G07_16_Quality_SubheadingBand (1 Texte) | HeaderBand | – | – | – | Standard | False |
| G07_17_Quality_HeaderBand (4 Texte) | HeaderBand | – | – | – | Standard | Standard |
| G07_18_Quality_DataBand (4 Texte) | DataBand | ScriptedPerformance | ScriptedPageHeader.included_chapters.Contains(",method,") | – | True | – |

## Gridlens · 08_Grids.pg

- **Titel / Zweck**: Grid Assessment – The planning cases per grid: the technical verdict counts the findings of the elements of the grid; missing results and other gaps of the run stay in every grid. The verdict of the run is the one of the assessed equipment. Technical findings only, no operational release. A state without a violation but with missing results (time steps, load flows, n-1 cells) reads INCOMPLETE, never WITHIN LIMITS.
- **Seite**: 29.7 × 21 cm, Landscape · Ränder (links, oben, rechts, unten): 1.5,1.2,1.5,1.2
- **Kopfzeile**: NETWORK STATE AND PLANNED OUTAGE ANALYSIS \| Study: {ScriptedPageHeader.study_name}  \|  Model: {ScriptedPageHeader.model_name}  \|  Run: {ScriptedPageHeader.run_id}
- **Fußzeile**: PRE-ASSESSMENT \| NOT FOR OPERATIONAL USE  ·  {ScriptedPageHeader.template_version} · contract {ScriptedPageHeader.data_contract_version} · publisher {ScriptedPageHeader.publisher_version} \| Page {PageNumber} of {TotalPageCount}
- **Lesezeichen**: Grid Assessment
- **Verweise**: keine
- **Abhängig von**: ScriptedGridMatrix, ScriptedGridSummary, ScriptedPageHeader, ScriptedReportMeta
- **Verwendete Felder**: ScriptedGridMatrix: block, case_a_name, case_a_text, case_b_name, case_b_text, case_c_name, case_c_text, case_d_name, case_d_text, case_e_name, case_e_text, case_f_name, case_f_text, col_count, element_name, ref_text, violation; ScriptedGridSummary: case_name, contingency_text, grid_name, quality_text, reasons, thermal_text, verdict, violation, voltage_text; ScriptedPageHeader: data_contract_version, model_name, publisher_version, report_options, run_id, study_name, template_version; ScriptedReportMeta: empty_tables
- **Ausdrücke**: {PageNumber} {TotalPageCount}
- **Bedingte Formatierung**: 50 Bedingung(en), Farben 122:86:0, 145:13:48, 255:232:237, 255:243:205
- **Schriften**: Segoe UI,8 (140), Segoe UI,8,Bold (139), Segoe UI,9 (5), Segoe UI,11,Bold (2), Segoe UI,7.5 (2), Segoe UI,8.5,Bold (1), Segoe UI,15,Bold (1), Segoe UI,8.5 (1)
- **PowerFactory-Kompatibilität**: kein GroupHeaderBand; Feldnamen ohne Ziffern; leere Listen selbstschließend; eingebettetes Logo 27 kB

**Bänder**

| Band | Art | Datenquelle | Filter | Sortierung | CanBreak | PrintOnAllPages |
|---|---|---|---|---|---|---|
| G08_1_quality_TitleBand (3 Texte) | DataBand | ScriptedReportMeta | – | – | Standard | – |
| G08_2_Quality_SubheadingBand (1 Texte) | HeaderBand | – | – | – | Standard | False |
| G08_3_MethodLevels_Band (1 Texte) | DataBand | ScriptedReportMeta | ScriptedPageHeader.report_options.Contains(",grid_overview,") | – | Standard | – |
| G08_4_Quality_HeaderBand (3 Texte) | HeaderBand | – | – | – | Standard | Standard |
| G08_5_Quality_DataBand (3 Texte) | DataBand | ScriptedGridMatrix | ScriptedGridMatrix.col_count == 1; ScriptedGridMatrix.block == 1; ScriptedPageHeader.report_options.Contains(",grid_overview,") | – | True | – |
| G08_6_Quality_HeaderBand (4 Texte) | HeaderBand | – | – | – | Standard | Standard |
| G08_7_Quality_DataBand (4 Texte) | DataBand | ScriptedGridMatrix | ScriptedGridMatrix.col_count == 2; ScriptedGridMatrix.block == 1; ScriptedPageHeader.report_options.Contains(",grid_overview,") | – | True | – |
| G08_8_Quality_HeaderBand (5 Texte) | HeaderBand | – | – | – | Standard | Standard |
| G08_9_Quality_DataBand (5 Texte) | DataBand | ScriptedGridMatrix | ScriptedGridMatrix.col_count == 3; ScriptedGridMatrix.block == 1; ScriptedPageHeader.report_options.Contains(",grid_overview,") | – | True | – |
| G08_10_Quality_HeaderBand (6 Texte) | HeaderBand | – | – | – | Standard | Standard |
| G08_11_Quality_DataBand (6 Texte) | DataBand | ScriptedGridMatrix | ScriptedGridMatrix.col_count == 4; ScriptedGridMatrix.block == 1; ScriptedPageHeader.report_options.Contains(",grid_overview,") | – | True | – |
| G08_12_Quality_HeaderBand (7 Texte) | HeaderBand | – | – | – | Standard | Standard |
| G08_13_Quality_DataBand (7 Texte) | DataBand | ScriptedGridMatrix | ScriptedGridMatrix.col_count == 5; ScriptedGridMatrix.block == 1; ScriptedPageHeader.report_options.Contains(",grid_overview,") | – | True | – |
| G08_14_Quality_HeaderBand (8 Texte) | HeaderBand | – | – | – | Standard | Standard |
| G08_15_Quality_DataBand (8 Texte) | DataBand | ScriptedGridMatrix | ScriptedGridMatrix.col_count == 6; ScriptedGridMatrix.block == 1; ScriptedPageHeader.report_options.Contains(",grid_overview,") | – | True | – |
| G08_16_Quality_HeaderBand (3 Texte) | HeaderBand | – | – | – | Standard | Standard |
| G08_17_Quality_DataBand (3 Texte) | DataBand | ScriptedGridMatrix | ScriptedGridMatrix.col_count == 1; ScriptedGridMatrix.block == 2; ScriptedPageHeader.report_options.Contains(",grid_overview,") | – | True | – |
| G08_18_Quality_HeaderBand (4 Texte) | HeaderBand | – | – | – | Standard | Standard |
| G08_19_Quality_DataBand (4 Texte) | DataBand | ScriptedGridMatrix | ScriptedGridMatrix.col_count == 2; ScriptedGridMatrix.block == 2; ScriptedPageHeader.report_options.Contains(",grid_overview,") | – | True | – |
| G08_20_Quality_HeaderBand (5 Texte) | HeaderBand | – | – | – | Standard | Standard |
| G08_21_Quality_DataBand (5 Texte) | DataBand | ScriptedGridMatrix | ScriptedGridMatrix.col_count == 3; ScriptedGridMatrix.block == 2; ScriptedPageHeader.report_options.Contains(",grid_overview,") | – | True | – |
| G08_22_Quality_HeaderBand (6 Texte) | HeaderBand | – | – | – | Standard | Standard |
| G08_23_Quality_DataBand (6 Texte) | DataBand | ScriptedGridMatrix | ScriptedGridMatrix.col_count == 4; ScriptedGridMatrix.block == 2; ScriptedPageHeader.report_options.Contains(",grid_overview,") | – | True | – |
| G08_24_Quality_HeaderBand (7 Texte) | HeaderBand | – | – | – | Standard | Standard |
| G08_25_Quality_DataBand (7 Texte) | DataBand | ScriptedGridMatrix | ScriptedGridMatrix.col_count == 5; ScriptedGridMatrix.block == 2; ScriptedPageHeader.report_options.Contains(",grid_overview,") | – | True | – |
| G08_26_Quality_HeaderBand (8 Texte) | HeaderBand | – | – | – | Standard | Standard |
| G08_27_Quality_DataBand (8 Texte) | DataBand | ScriptedGridMatrix | ScriptedGridMatrix.col_count == 6; ScriptedGridMatrix.block == 2; ScriptedPageHeader.report_options.Contains(",grid_overview,") | – | True | – |
| G08_28_Quality_HeaderBand (3 Texte) | HeaderBand | – | – | – | Standard | Standard |
| G08_29_Quality_DataBand (3 Texte) | DataBand | ScriptedGridMatrix | ScriptedGridMatrix.col_count == 1; ScriptedGridMatrix.block == 3; ScriptedPageHeader.report_options.Contains(",grid_overview,") | – | True | – |
| G08_30_Quality_HeaderBand (4 Texte) | HeaderBand | – | – | – | Standard | Standard |
| G08_31_Quality_DataBand (4 Texte) | DataBand | ScriptedGridMatrix | ScriptedGridMatrix.col_count == 2; ScriptedGridMatrix.block == 3; ScriptedPageHeader.report_options.Contains(",grid_overview,") | – | True | – |
| G08_32_Quality_HeaderBand (5 Texte) | HeaderBand | – | – | – | Standard | Standard |
| G08_33_Quality_DataBand (5 Texte) | DataBand | ScriptedGridMatrix | ScriptedGridMatrix.col_count == 3; ScriptedGridMatrix.block == 3; ScriptedPageHeader.report_options.Contains(",grid_overview,") | – | True | – |
| G08_34_Quality_HeaderBand (6 Texte) | HeaderBand | – | – | – | Standard | Standard |
| G08_35_Quality_DataBand (6 Texte) | DataBand | ScriptedGridMatrix | ScriptedGridMatrix.col_count == 4; ScriptedGridMatrix.block == 3; ScriptedPageHeader.report_options.Contains(",grid_overview,") | – | True | – |
| G08_36_Quality_HeaderBand (7 Texte) | HeaderBand | – | – | – | Standard | Standard |
| G08_37_Quality_DataBand (7 Texte) | DataBand | ScriptedGridMatrix | ScriptedGridMatrix.col_count == 5; ScriptedGridMatrix.block == 3; ScriptedPageHeader.report_options.Contains(",grid_overview,") | – | True | – |
| G08_38_Quality_HeaderBand (8 Texte) | HeaderBand | – | – | – | Standard | Standard |
| G08_39_Quality_DataBand (8 Texte) | DataBand | ScriptedGridMatrix | ScriptedGridMatrix.col_count == 6; ScriptedGridMatrix.block == 3; ScriptedPageHeader.report_options.Contains(",grid_overview,") | – | True | – |
| G08_40_Quality_HeaderBand (3 Texte) | HeaderBand | – | – | – | Standard | Standard |
| G08_41_Quality_DataBand (3 Texte) | DataBand | ScriptedGridMatrix | ScriptedGridMatrix.col_count == 1; ScriptedGridMatrix.block == 4; ScriptedPageHeader.report_options.Contains(",grid_overview,") | – | True | – |
| G08_42_Quality_HeaderBand (4 Texte) | HeaderBand | – | – | – | Standard | Standard |
| G08_43_Quality_DataBand (4 Texte) | DataBand | ScriptedGridMatrix | ScriptedGridMatrix.col_count == 2; ScriptedGridMatrix.block == 4; ScriptedPageHeader.report_options.Contains(",grid_overview,") | – | True | – |
| G08_44_Quality_HeaderBand (5 Texte) | HeaderBand | – | – | – | Standard | Standard |
| G08_45_Quality_DataBand (5 Texte) | DataBand | ScriptedGridMatrix | ScriptedGridMatrix.col_count == 3; ScriptedGridMatrix.block == 4; ScriptedPageHeader.report_options.Contains(",grid_overview,") | – | True | – |
| G08_46_Quality_HeaderBand (6 Texte) | HeaderBand | – | – | – | Standard | Standard |
| G08_47_Quality_DataBand (6 Texte) | DataBand | ScriptedGridMatrix | ScriptedGridMatrix.col_count == 4; ScriptedGridMatrix.block == 4; ScriptedPageHeader.report_options.Contains(",grid_overview,") | – | True | – |
| G08_48_Quality_HeaderBand (7 Texte) | HeaderBand | – | – | – | Standard | Standard |
| G08_49_Quality_DataBand (7 Texte) | DataBand | ScriptedGridMatrix | ScriptedGridMatrix.col_count == 5; ScriptedGridMatrix.block == 4; ScriptedPageHeader.report_options.Contains(",grid_overview,") | – | True | – |
| G08_50_Quality_HeaderBand (8 Texte) | HeaderBand | – | – | – | Standard | Standard |
| G08_51_Quality_DataBand (8 Texte) | DataBand | ScriptedGridMatrix | ScriptedGridMatrix.col_count == 6; ScriptedGridMatrix.block == 4; ScriptedPageHeader.report_options.Contains(",grid_overview,") | – | True | – |
| G08_52_Quality_SubheadingBand (1 Texte) | HeaderBand | – | – | – | Standard | False |
| G08_53_Quality_HeaderBand (7 Texte) | HeaderBand | – | – | – | Standard | Standard |
| G08_54_Quality_DataBand (7 Texte) | DataBand | ScriptedGridSummary | ScriptedPageHeader.report_options.Contains(",grid_single,") | – | True | – |
| G08_55_OverloadCountsNone_Band (1 Texte) | DataBand | ScriptedReportMeta | ScriptedReportMeta.empty_tables.Contains(",ScriptedGridMatrix,") | – | Standard | – |

## Gridlens · 20_Registerelements.pg

- **Titel / Zweck**: Technical Registers – Complete lists behind the rankings and totals of the decision report; printed only in the detailed profile.
- **Seite**: 29.7 × 21 cm, Landscape · Ränder (links, oben, rechts, unten): 1.5,1.2,1.5,1.2
- **Kopfzeile**: NETWORK STATE AND PLANNED OUTAGE ANALYSIS \| Study: {ScriptedPageHeader.study_name}  \|  Model: {ScriptedPageHeader.model_name}  \|  Run: {ScriptedPageHeader.run_id}
- **Fußzeile**: PRE-ASSESSMENT \| NOT FOR OPERATIONAL USE  ·  {ScriptedPageHeader.template_version} · contract {ScriptedPageHeader.data_contract_version} · publisher {ScriptedPageHeader.publisher_version} \| Page {PageNumber} of {TotalPageCount}
- **Lesezeichen**: Technical Registers, Lines and transformers over their limit in REF or a case (complete), Nodes outside their voltage band in REF or a case (complete), Intensity per planning case and element (complete), Margins of the elements close to or beyond their limit, per planning case, n-0 and (n-1)' (complete)
- **Verweise**: keine
- **Abhängig von**: ScriptedElementRanking, ScriptedIntensity, ScriptedMargins, ScriptedPageHeader, ScriptedReportMeta
- **Verwendete Felder**: ScriptedElementRanking: cases_text, criterion_group, element_name, hours_text, intensity_text, location_text, peak_text, rank, ref_text, status, worst_case; ScriptedIntensity: bound_text, case_name, case_text, criterion, delta_text, element_name, hours_text, location_text, ref_text, violation; ScriptedMargins: case_name, case_text, change_text, criterion, element_name, element_type, level, location_text, ref_text, status, time_text, violation; ScriptedPageHeader: data_contract_version, model_name, publisher_version, run_id, study_name, template_version; ScriptedReportMeta: empty_tables
- **Ausdrücke**: {PageNumber} {TotalPageCount}
- **Bedingte Formatierung**: 18 Bedingung(en), Farben 122:86:0, 145:13:48, 255:232:237, 255:243:205
- **Schriften**: Segoe UI,8 (36), Segoe UI,8,Bold (35), Segoe UI,9 (4), Segoe UI,11,Bold (4), Segoe UI,8.5 (2), Segoe UI,7.5 (2), Segoe UI,8.5,Bold (1), Segoe UI,15,Bold (1)
- **PowerFactory-Kompatibilität**: kein GroupHeaderBand; Feldnamen ohne Ziffern; leere Listen selbstschließend; eingebettetes Logo 27 kB

**Bänder**

| Band | Art | Datenquelle | Filter | Sortierung | CanBreak | PrintOnAllPages |
|---|---|---|---|---|---|---|
| G20_1_quality_TitleBand (3 Texte) | DataBand | ScriptedReportMeta | – | – | Standard | – |
| G20_2_Quality_SubheadingBand (1 Texte) | HeaderBand | – | – | – | Standard | False |
| G20_3_Quality_HeaderBand (8 Texte) | HeaderBand | – | – | – | Standard | Standard |
| G20_4_Quality_DataBand (8 Texte) | DataBand | ScriptedElementRanking | ScriptedElementRanking.criterion_group == "thermal" | – | True | – |
| G20_5_Quality_SubheadingBand (1 Texte) | HeaderBand | – | – | – | Standard | False |
| G20_6_Quality_HeaderBand (8 Texte) | HeaderBand | – | – | – | Standard | Standard |
| G20_7_Quality_DataBand (8 Texte) | DataBand | ScriptedElementRanking | ScriptedElementRanking.criterion_group == "voltage" | – | True | – |
| G20_8_Quality_SubheadingBand (1 Texte) | HeaderBand | – | – | – | Standard | False |
| G20_9_Quality_HeaderBand (8 Texte) | HeaderBand | – | – | – | Standard | Standard |
| G20_10_Quality_DataBand (8 Texte) | DataBand | ScriptedIntensity | – | – | True | – |
| G20_11_OverloadCountsNone_Band (1 Texte) | DataBand | ScriptedReportMeta | ScriptedReportMeta.empty_tables.Contains(",ScriptedIntensity,") | – | Standard | – |
| G20_12_Quality_SubheadingBand (1 Texte) | HeaderBand | – | – | – | Standard | False |
| G20_13_Quality_HeaderBand (11 Texte) | HeaderBand | – | – | – | Standard | Standard |
| G20_14_Quality_DataBand (11 Texte) | DataBand | ScriptedMargins | – | – | True | – |
| G20_15_OverloadCountsNone_Band (1 Texte) | DataBand | ScriptedReportMeta | ScriptedReportMeta.empty_tables.Contains(",ScriptedMargins,") | – | Standard | – |

## Gridlens · 21_Registercontingencies.pg

- **Titel / Zweck**: Elements with n-1 findings over all planning cases (complete)
- **Seite**: 29.7 × 21 cm, Landscape · Ränder (links, oben, rechts, unten): 1.5,1.2,1.5,1.2
- **Kopfzeile**: NETWORK STATE AND PLANNED OUTAGE ANALYSIS \| Study: {ScriptedPageHeader.study_name}  \|  Model: {ScriptedPageHeader.model_name}  \|  Run: {ScriptedPageHeader.run_id}
- **Fußzeile**: PRE-ASSESSMENT \| NOT FOR OPERATIONAL USE  ·  {ScriptedPageHeader.template_version} · contract {ScriptedPageHeader.data_contract_version} · publisher {ScriptedPageHeader.publisher_version} \| Page {PageNumber} of {TotalPageCount}
- **Lesezeichen**: Elements with n-1 findings over all planning cases (complete), Critical elements per planning case, Every contingency with findings, per planning case, Single n-1 findings, n-1 violation episodes
- **Verweise**: keine
- **Abhängig von**: ScriptedContingencyElements, ScriptedContingencyEpisodes, ScriptedContingencyEventRegister, ScriptedContingencyRegister, ScriptedCriticalLines, ScriptedCriticalNodes, ScriptedCriticalTransformers, ScriptedPageHeader, ScriptedReportMeta
- **Verwendete Felder**: ScriptedContingencyElements: cases_text, criterion, element_name, element_type, findings_text, rank, reference_text, status, violation, worst_text; ScriptedContingencyEpisodes: case_name, contingency_name, criterion, element_name, first_text, last_text, peak_text, peak_time, points, status, violation; ScriptedContingencyEventRegister: case_name, change_text, contingency_name, criterion, element_name, limit_text, reference_text, scenario_text, status, time_label, violation, violation_text; ScriptedContingencyRegister: affected_elements, case_name, contingency_name, critical_times, equipment_name, examined_times, failed_times, missing_times, new_events, not_applicable_times, violation, worsened_events, worst_text; ScriptedCriticalLines: block, case_a_name, case_a_text, case_b_name, case_b_text, case_c_name, case_c_text, case_d_name, case_d_text, case_e_name, case_e_text, case_f_name, case_f_text, col_count, element_name, ref_text, violation; ScriptedCriticalNodes: block, case_a_name, case_a_text, case_b_name, case_b_text, case_c_name, case_c_text, case_d_name, case_d_text, case_e_name, case_e_text, case_f_name, case_f_text, col_count, element_name, ref_text, violation; ScriptedCriticalTransformers: block, case_a_name, case_a_text, case_b_name, case_b_text, case_c_name, case_c_text, case_d_name, case_d_text, case_e_name, case_e_text, case_f_name, case_f_text, col_count, element_name, ref_text, violation; ScriptedPageHeader: data_contract_version, model_name, publisher_version, run_id, study_name, template_version; ScriptedReportMeta: contingency_text, critical_note, empty_tables, events_note
- **Ausdrücke**: {PageNumber} {TotalPageCount}
- **Bedingte Formatierung**: 422 Bedingung(en), Farben 122:86:0, 145:13:48, 255:232:237, 255:243:205
- **Schriften**: Segoe UI,8.5 (219), Segoe UI,8.5,Bold (211), Segoe UI,8 (8), Segoe UI,8,Bold (7), Segoe UI,11,Bold (5), Segoe UI,9 (2), Segoe UI,7.5 (2)
- **PowerFactory-Kompatibilität**: kein GroupHeaderBand; Feldnamen ohne Ziffern; leere Listen selbstschließend; eingebettetes Logo 27 kB

**Bänder**

| Band | Art | Datenquelle | Filter | Sortierung | CanBreak | PrintOnAllPages |
|---|---|---|---|---|---|---|
| G21_1_Quality_SubheadingBand (1 Texte) | HeaderBand | – | – | – | Standard | False |
| G21_2_Quality_HeaderBand (7 Texte) | HeaderBand | – | – | – | Standard | Standard |
| G21_3_Quality_DataBand (7 Texte) | DataBand | ScriptedContingencyElements | – | – | True | – |
| G21_4_OverloadCountsNone_Band (1 Texte) | DataBand | ScriptedReportMeta | ScriptedReportMeta.empty_tables.Contains(",ScriptedContingencyElements,") | – | Standard | – |
| G21_5_Quality_SubheadingBand (1 Texte) | HeaderBand | – | – | – | Standard | False |
| G21_6_CriticalNote_Band (1 Texte) | DataBand | ScriptedReportMeta | – | – | Standard | – |
| G21_7_CriticalLines6B1_HeaderBand (8 Texte) | HeaderBand | – | – | – | Standard | Standard |
| G21_8_CriticalLines6B1_DataBand (8 Texte) | DataBand | ScriptedCriticalLines | ScriptedCriticalLines.col_count == 6; ScriptedCriticalLines.block == 1 | – | True | – |
| G21_9_CriticalLines6B2_HeaderBand (8 Texte) | HeaderBand | – | – | – | Standard | Standard |
| G21_10_CriticalLines6B2_DataBand (8 Texte) | DataBand | ScriptedCriticalLines | ScriptedCriticalLines.col_count == 6; ScriptedCriticalLines.block == 2 | – | True | – |
| G21_11_CriticalLines6B3_HeaderBand (8 Texte) | HeaderBand | – | – | – | Standard | Standard |
| G21_12_CriticalLines6B3_DataBand (8 Texte) | DataBand | ScriptedCriticalLines | ScriptedCriticalLines.col_count == 6; ScriptedCriticalLines.block == 3 | – | True | – |
| G21_13_CriticalLines6B4_HeaderBand (8 Texte) | HeaderBand | – | – | – | Standard | Standard |
| G21_14_CriticalLines6B4_DataBand (8 Texte) | DataBand | ScriptedCriticalLines | ScriptedCriticalLines.col_count == 6; ScriptedCriticalLines.block == 4 | – | True | – |
| G21_15_CriticalLines5_HeaderBand (7 Texte) | HeaderBand | – | – | – | Standard | Standard |
| G21_16_CriticalLines5_DataBand (7 Texte) | DataBand | ScriptedCriticalLines | ScriptedCriticalLines.col_count == 5 | – | True | – |
| G21_17_CriticalLines4_HeaderBand (6 Texte) | HeaderBand | – | – | – | Standard | Standard |
| G21_18_CriticalLines4_DataBand (6 Texte) | DataBand | ScriptedCriticalLines | ScriptedCriticalLines.col_count == 4 | – | True | – |
| G21_19_CriticalLines3_HeaderBand (5 Texte) | HeaderBand | – | – | – | Standard | Standard |
| G21_20_CriticalLines3_DataBand (5 Texte) | DataBand | ScriptedCriticalLines | ScriptedCriticalLines.col_count == 3 | – | True | – |
| G21_21_CriticalLines2_HeaderBand (4 Texte) | HeaderBand | – | – | – | Standard | Standard |
| G21_22_CriticalLines2_DataBand (4 Texte) | DataBand | ScriptedCriticalLines | ScriptedCriticalLines.col_count == 2 | – | True | – |
| G21_23_CriticalLines1_HeaderBand (3 Texte) | HeaderBand | – | – | – | Standard | Standard |
| G21_24_CriticalLines1_DataBand (3 Texte) | DataBand | ScriptedCriticalLines | ScriptedCriticalLines.col_count == 1 | – | True | – |
| G21_25_CriticalLines0_HeaderBand (2 Texte) | HeaderBand | – | – | – | Standard | Standard |
| G21_26_CriticalLines0_DataBand (2 Texte) | DataBand | ScriptedCriticalLines | ScriptedCriticalLines.col_count == 0 | – | True | – |
| G21_27_CriticalLinesNone_Band (1 Texte) | DataBand | ScriptedReportMeta | ScriptedReportMeta.empty_tables.Contains(",ScriptedCriticalLines,") | – | Standard | – |
| G21_28_CriticalTransformers6B1_HeaderBand (8 Texte) | HeaderBand | – | – | – | Standard | Standard |
| G21_29_CriticalTransformers6B1_DataBand (8 Texte) | DataBand | ScriptedCriticalTransformers | ScriptedCriticalTransformers.col_count == 6; ScriptedCriticalTransformers.block == 1 | – | True | – |
| G21_30_CriticalTransformers6B2_HeaderBand (8 Texte) | HeaderBand | – | – | – | Standard | Standard |
| G21_31_CriticalTransformers6B2_DataBand (8 Texte) | DataBand | ScriptedCriticalTransformers | ScriptedCriticalTransformers.col_count == 6; ScriptedCriticalTransformers.block == 2 | – | True | – |
| G21_32_CriticalTransformers6B3_HeaderBand (8 Texte) | HeaderBand | – | – | – | Standard | Standard |
| G21_33_CriticalTransformers6B3_DataBand (8 Texte) | DataBand | ScriptedCriticalTransformers | ScriptedCriticalTransformers.col_count == 6; ScriptedCriticalTransformers.block == 3 | – | True | – |
| G21_34_CriticalTransformers6B4_HeaderBand (8 Texte) | HeaderBand | – | – | – | Standard | Standard |
| G21_35_CriticalTransformers6B4_DataBand (8 Texte) | DataBand | ScriptedCriticalTransformers | ScriptedCriticalTransformers.col_count == 6; ScriptedCriticalTransformers.block == 4 | – | True | – |
| G21_36_CriticalTransformers5_HeaderBand (7 Texte) | HeaderBand | – | – | – | Standard | Standard |
| G21_37_CriticalTransformers5_DataBand (7 Texte) | DataBand | ScriptedCriticalTransformers | ScriptedCriticalTransformers.col_count == 5 | – | True | – |
| G21_38_CriticalTransformers4_HeaderBand (6 Texte) | HeaderBand | – | – | – | Standard | Standard |
| G21_39_CriticalTransformers4_DataBand (6 Texte) | DataBand | ScriptedCriticalTransformers | ScriptedCriticalTransformers.col_count == 4 | – | True | – |
| G21_40_CriticalTransformers3_HeaderBand (5 Texte) | HeaderBand | – | – | – | Standard | Standard |
| G21_41_CriticalTransformers3_DataBand (5 Texte) | DataBand | ScriptedCriticalTransformers | ScriptedCriticalTransformers.col_count == 3 | – | True | – |
| G21_42_CriticalTransformers2_HeaderBand (4 Texte) | HeaderBand | – | – | – | Standard | Standard |
| G21_43_CriticalTransformers2_DataBand (4 Texte) | DataBand | ScriptedCriticalTransformers | ScriptedCriticalTransformers.col_count == 2 | – | True | – |
| G21_44_CriticalTransformers1_HeaderBand (3 Texte) | HeaderBand | – | – | – | Standard | Standard |
| G21_45_CriticalTransformers1_DataBand (3 Texte) | DataBand | ScriptedCriticalTransformers | ScriptedCriticalTransformers.col_count == 1 | – | True | – |
| G21_46_CriticalTransformers0_HeaderBand (2 Texte) | HeaderBand | – | – | – | Standard | Standard |
| G21_47_CriticalTransformers0_DataBand (2 Texte) | DataBand | ScriptedCriticalTransformers | ScriptedCriticalTransformers.col_count == 0 | – | True | – |
| G21_48_CriticalTransformersNone_Band (1 Texte) | DataBand | ScriptedReportMeta | ScriptedReportMeta.empty_tables.Contains(",ScriptedCriticalTransformers,") | – | Standard | – |
| G21_49_CriticalNodes6B1_HeaderBand (8 Texte) | HeaderBand | – | – | – | Standard | Standard |
| G21_50_CriticalNodes6B1_DataBand (8 Texte) | DataBand | ScriptedCriticalNodes | ScriptedCriticalNodes.col_count == 6; ScriptedCriticalNodes.block == 1 | – | True | – |
| G21_51_CriticalNodes6B2_HeaderBand (8 Texte) | HeaderBand | – | – | – | Standard | Standard |
| G21_52_CriticalNodes6B2_DataBand (8 Texte) | DataBand | ScriptedCriticalNodes | ScriptedCriticalNodes.col_count == 6; ScriptedCriticalNodes.block == 2 | – | True | – |
| G21_53_CriticalNodes6B3_HeaderBand (8 Texte) | HeaderBand | – | – | – | Standard | Standard |
| G21_54_CriticalNodes6B3_DataBand (8 Texte) | DataBand | ScriptedCriticalNodes | ScriptedCriticalNodes.col_count == 6; ScriptedCriticalNodes.block == 3 | – | True | – |
| G21_55_CriticalNodes6B4_HeaderBand (8 Texte) | HeaderBand | – | – | – | Standard | Standard |
| G21_56_CriticalNodes6B4_DataBand (8 Texte) | DataBand | ScriptedCriticalNodes | ScriptedCriticalNodes.col_count == 6; ScriptedCriticalNodes.block == 4 | – | True | – |
| G21_57_CriticalNodes5_HeaderBand (7 Texte) | HeaderBand | – | – | – | Standard | Standard |
| G21_58_CriticalNodes5_DataBand (7 Texte) | DataBand | ScriptedCriticalNodes | ScriptedCriticalNodes.col_count == 5 | – | True | – |
| G21_59_CriticalNodes4_HeaderBand (6 Texte) | HeaderBand | – | – | – | Standard | Standard |
| G21_60_CriticalNodes4_DataBand (6 Texte) | DataBand | ScriptedCriticalNodes | ScriptedCriticalNodes.col_count == 4 | – | True | – |
| G21_61_CriticalNodes3_HeaderBand (5 Texte) | HeaderBand | – | – | – | Standard | Standard |
| G21_62_CriticalNodes3_DataBand (5 Texte) | DataBand | ScriptedCriticalNodes | ScriptedCriticalNodes.col_count == 3 | – | True | – |
| G21_63_CriticalNodes2_HeaderBand (4 Texte) | HeaderBand | – | – | – | Standard | Standard |
| G21_64_CriticalNodes2_DataBand (4 Texte) | DataBand | ScriptedCriticalNodes | ScriptedCriticalNodes.col_count == 2 | – | True | – |
| G21_65_CriticalNodes1_HeaderBand (3 Texte) | HeaderBand | – | – | – | Standard | Standard |
| G21_66_CriticalNodes1_DataBand (3 Texte) | DataBand | ScriptedCriticalNodes | ScriptedCriticalNodes.col_count == 1 | – | True | – |
| G21_67_CriticalNodes0_HeaderBand (2 Texte) | HeaderBand | – | – | – | Standard | Standard |
| G21_68_CriticalNodes0_DataBand (2 Texte) | DataBand | ScriptedCriticalNodes | ScriptedCriticalNodes.col_count == 0 | – | True | – |
| G21_69_CriticalNodesNone_Band (1 Texte) | DataBand | ScriptedReportMeta | ScriptedReportMeta.empty_tables.Contains(",ScriptedCriticalNodes,") | – | Standard | – |
| G21_70_Quality_SubheadingBand (1 Texte) | HeaderBand | – | – | – | Standard | False |
| G21_71_Register_HeaderBand (12 Texte) | HeaderBand | – | – | – | Standard | Standard |
| G21_72_Register_DataBand (12 Texte) | DataBand | ScriptedContingencyRegister | – | – | True | – |
| G21_73_RegisterNone2_Band (1 Texte) | DataBand | ScriptedReportMeta | ScriptedReportMeta.empty_tables.Contains(",ScriptedContingencyRegister,") | – | Standard | – |
| G21_74_Quality_SubheadingBand (1 Texte) | HeaderBand | – | – | – | Standard | False |
| G21_75_DetailEventsNote_Band (1 Texte) | DataBand | ScriptedReportMeta | – | – | Standard | – |
| G21_76_Events_HeaderBand (11 Texte) | HeaderBand | – | – | – | Standard | Standard |
| G21_77_Events_DataBand (11 Texte) | DataBand | ScriptedContingencyEventRegister | – | – | True | – |
| G21_78_DetailEventsNone_Band (1 Texte) | DataBand | ScriptedReportMeta | ScriptedReportMeta.empty_tables.Contains(",ScriptedContingencyEvents,") | – | Standard | – |
| G21_79_Quality_SubheadingBand (1 Texte) | HeaderBand | – | – | – | Standard | False |
| G21_80_Episodes_HeaderBand (10 Texte) | HeaderBand | – | – | – | Standard | Standard |
| G21_81_Episodes_DataBand (10 Texte) | DataBand | ScriptedContingencyEpisodes | – | – | True | – |
| G21_82_EpisodesNone_Band (1 Texte) | DataBand | ScriptedReportMeta | ScriptedReportMeta.empty_tables.Contains(",ScriptedContingencyEpisodes,") | – | Standard | – |

## Gridlens · 22_Registertime.pg

- **Titel / Zweck**: n-0 violation episodes of REF and the planning cases (complete)
- **Seite**: 29.7 × 21 cm, Landscape · Ränder (links, oben, rechts, unten): 1.5,1.2,1.5,1.2
- **Kopfzeile**: NETWORK STATE AND PLANNED OUTAGE ANALYSIS \| Study: {ScriptedPageHeader.study_name}  \|  Model: {ScriptedPageHeader.model_name}  \|  Run: {ScriptedPageHeader.run_id}
- **Fußzeile**: PRE-ASSESSMENT \| NOT FOR OPERATIONAL USE  ·  {ScriptedPageHeader.template_version} · contract {ScriptedPageHeader.data_contract_version} · publisher {ScriptedPageHeader.publisher_version} \| Page {PageNumber} of {TotalPageCount}
- **Lesezeichen**: n-0 violation episodes of REF and the planning cases (complete), Critical elements and contingencies per study time and planning case
- **Verweise**: keine
- **Abhängig von**: ScriptedEpisodeRanking, ScriptedPageHeader, ScriptedReportMeta, ScriptedTimeMatrix
- **Verwendete Felder**: ScriptedEpisodeRanking: case_name, change_text, criterion, duration_text, element_name, element_type, peak_text, period_text, rank, status, violation; ScriptedPageHeader: data_contract_version, model_name, publisher_version, run_id, study_name, template_version; ScriptedReportMeta: empty_tables; ScriptedTimeMatrix: block, case_a_name, case_a_text, case_b_name, case_b_text, case_c_name, case_c_text, case_d_name, case_d_text, case_e_name, case_e_text, case_f_name, case_f_text, col_count, element_name, ref_text, violation
- **Ausdrücke**: {PageNumber} {TotalPageCount}
- **Bedingte Formatierung**: 120 Bedingung(en), Farben 122:86:0, 145:13:48, 255:232:237, 255:243:205
- **Schriften**: Segoe UI,8.5 (61), Segoe UI,8.5,Bold (60), Segoe UI,8 (9), Segoe UI,8,Bold (8), Segoe UI,9 (2), Segoe UI,11,Bold (2), Segoe UI,7.5 (2)
- **PowerFactory-Kompatibilität**: kein GroupHeaderBand; Feldnamen ohne Ziffern; leere Listen selbstschließend; eingebettetes Logo 27 kB

**Bänder**

| Band | Art | Datenquelle | Filter | Sortierung | CanBreak | PrintOnAllPages |
|---|---|---|---|---|---|---|
| G22_1_Quality_SubheadingBand (1 Texte) | HeaderBand | – | – | – | Standard | False |
| G22_2_Quality_HeaderBand (8 Texte) | HeaderBand | – | – | – | Standard | Standard |
| G22_3_Quality_DataBand (8 Texte) | DataBand | ScriptedEpisodeRanking | – | – | True | – |
| G22_4_OverloadCountsNone_Band (1 Texte) | DataBand | ScriptedReportMeta | ScriptedReportMeta.empty_tables.Contains(",ScriptedEpisodeRanking,") | – | Standard | – |
| G22_5_Quality_SubheadingBand (1 Texte) | HeaderBand | – | – | – | Standard | False |
| G22_6_TimeMatrix6B1_HeaderBand (8 Texte) | HeaderBand | – | – | – | Standard | Standard |
| G22_7_TimeMatrix6B1_DataBand (8 Texte) | DataBand | ScriptedTimeMatrix | ScriptedTimeMatrix.col_count == 6; ScriptedTimeMatrix.block == 1 | – | True | – |
| G22_8_TimeMatrix6B2_HeaderBand (8 Texte) | HeaderBand | – | – | – | Standard | Standard |
| G22_9_TimeMatrix6B2_DataBand (8 Texte) | DataBand | ScriptedTimeMatrix | ScriptedTimeMatrix.col_count == 6; ScriptedTimeMatrix.block == 2 | – | True | – |
| G22_10_TimeMatrix6B3_HeaderBand (8 Texte) | HeaderBand | – | – | – | Standard | Standard |
| G22_11_TimeMatrix6B3_DataBand (8 Texte) | DataBand | ScriptedTimeMatrix | ScriptedTimeMatrix.col_count == 6; ScriptedTimeMatrix.block == 3 | – | True | – |
| G22_12_TimeMatrix6B4_HeaderBand (8 Texte) | HeaderBand | – | – | – | Standard | Standard |
| G22_13_TimeMatrix6B4_DataBand (8 Texte) | DataBand | ScriptedTimeMatrix | ScriptedTimeMatrix.col_count == 6; ScriptedTimeMatrix.block == 4 | – | True | – |
| G22_14_TimeMatrix5_HeaderBand (7 Texte) | HeaderBand | – | – | – | Standard | Standard |
| G22_15_TimeMatrix5_DataBand (7 Texte) | DataBand | ScriptedTimeMatrix | ScriptedTimeMatrix.col_count == 5 | – | True | – |
| G22_16_TimeMatrix4_HeaderBand (6 Texte) | HeaderBand | – | – | – | Standard | Standard |
| G22_17_TimeMatrix4_DataBand (6 Texte) | DataBand | ScriptedTimeMatrix | ScriptedTimeMatrix.col_count == 4 | – | True | – |
| G22_18_TimeMatrix3_HeaderBand (5 Texte) | HeaderBand | – | – | – | Standard | Standard |
| G22_19_TimeMatrix3_DataBand (5 Texte) | DataBand | ScriptedTimeMatrix | ScriptedTimeMatrix.col_count == 3 | – | True | – |
| G22_20_TimeMatrix2_HeaderBand (4 Texte) | HeaderBand | – | – | – | Standard | Standard |
| G22_21_TimeMatrix2_DataBand (4 Texte) | DataBand | ScriptedTimeMatrix | ScriptedTimeMatrix.col_count == 2 | – | True | – |
| G22_22_TimeMatrix1_HeaderBand (3 Texte) | HeaderBand | – | – | – | Standard | Standard |
| G22_23_TimeMatrix1_DataBand (3 Texte) | DataBand | ScriptedTimeMatrix | ScriptedTimeMatrix.col_count == 1 | – | True | – |
| G22_24_TimeMatrix0_HeaderBand (2 Texte) | HeaderBand | – | – | – | Standard | Standard |
| G22_25_TimeMatrix0_DataBand (2 Texte) | DataBand | ScriptedTimeMatrix | ScriptedTimeMatrix.col_count == 0 | – | True | – |
| G22_26_TimeNone_Band (1 Texte) | DataBand | ScriptedReportMeta | ScriptedReportMeta.empty_tables.Contains(",ScriptedTimeMatrix,") | – | Standard | – |

## Gridlens · 23_Registerrecords.pg

- **Titel / Zweck**: Planning cases and their definition
- **Seite**: 29.7 × 21 cm, Landscape · Ränder (links, oben, rechts, unten): 1.5,1.2,1.5,1.2
- **Kopfzeile**: NETWORK STATE AND PLANNED OUTAGE ANALYSIS \| Study: {ScriptedPageHeader.study_name}  \|  Model: {ScriptedPageHeader.model_name}  \|  Run: {ScriptedPageHeader.run_id}
- **Fußzeile**: PRE-ASSESSMENT \| NOT FOR OPERATIONAL USE  ·  {ScriptedPageHeader.template_version} · contract {ScriptedPageHeader.data_contract_version} · publisher {ScriptedPageHeader.publisher_version} \| Page {PageNumber} of {TotalPageCount}
- **Lesezeichen**: Planning cases and their definition, Monitored and critical elements per grid, voltage level and class, Every model and run check, Quality findings of the n-1 evaluation, Every setting of the run, Calculation runs
- **Verweise**: keine
- **Abhängig von**: ScriptedAssessmentSettings, ScriptedCalculationRuns, ScriptedCases, ScriptedModelQuality, ScriptedPageHeader, ScriptedQualityRegister, ScriptedReportMeta, ScriptedScope
- **Verwendete Felder**: ScriptedAssessmentSettings: label, origin, section, status, unit, value_text; ScriptedCalculationRuns: case_name, elapsed_text, note, result_object, result_path, run_id, run_kind, status, time_steps; ScriptedCases: case_name, coverage_text, outage_names, provenance_text, reference_text, states_text; ScriptedModelQuality: affected_element, check_name, message, status; ScriptedPageHeader: data_contract_version, model_name, publisher_version, run_id, study_name, template_version; ScriptedQualityRegister: case_name, cause, cells, contingency_name, level, status, time_text, violation; ScriptedReportMeta: case_source_text, empty_tables, reference_text; ScriptedScope: case_name, critical, element_class, grid_name, incomplete, level, monitored, voltage_level
- **Ausdrücke**: {PageNumber} {TotalPageCount}
- **Bedingte Formatierung**: 16 Bedingung(en), Farben 122:86:0, 145:13:48, 255:232:237, 255:243:205
- **Schriften**: Segoe UI,8.5 (44), Segoe UI,8.5,Bold (41), Segoe UI,11,Bold (6), Segoe UI,9 (2), Segoe UI,7.5 (2), Segoe UI,8 (1)
- **PowerFactory-Kompatibilität**: kein GroupHeaderBand; Feldnamen ohne Ziffern; leere Listen selbstschließend; eingebettetes Logo 27 kB

**Bänder**

| Band | Art | Datenquelle | Filter | Sortierung | CanBreak | PrintOnAllPages |
|---|---|---|---|---|---|---|
| G23_1_Quality_SubheadingBand (1 Texte) | HeaderBand | – | – | – | Standard | False |
| G23_2_CaseDef_HeaderBand (6 Texte) | HeaderBand | – | – | – | Standard | Standard |
| G23_3_CaseDef_DataBand (6 Texte) | DataBand | ScriptedCases | – | – | True | – |
| G23_4_CaseSource_Band (1 Texte) | DataBand | ScriptedReportMeta | – | – | Standard | – |
| G23_5_Quality_SubheadingBand (1 Texte) | HeaderBand | – | – | – | Standard | False |
| G23_6_Scope_HeaderBand (8 Texte) | HeaderBand | – | – | – | Standard | Standard |
| G23_7_Scope_DataBand (8 Texte) | DataBand | ScriptedScope | – | – | True | – |
| G23_8_ScopeNone_Band (1 Texte) | DataBand | ScriptedReportMeta | ScriptedReportMeta.empty_tables.Contains(",ScriptedScope,") | – | Standard | – |
| G23_9_Quality_SubheadingBand (1 Texte) | HeaderBand | – | – | – | Standard | False |
| G23_10_Quality_HeaderBand (4 Texte) | HeaderBand | – | – | – | Standard | Standard |
| G23_11_Quality_DataBand (4 Texte) | DataBand | ScriptedModelQuality | – | – | True | – |
| G23_12_Quality_SubheadingBand (1 Texte) | HeaderBand | – | – | – | Standard | False |
| G23_13_QualityRegister_HeaderBand (7 Texte) | HeaderBand | – | – | – | Standard | Standard |
| G23_14_QualityRegister_DataBand (7 Texte) | DataBand | ScriptedQualityRegister | – | – | True | – |
| G23_15_QualityRegisterNone_Band (1 Texte) | DataBand | ScriptedReportMeta | ScriptedReportMeta.empty_tables.Contains(",ScriptedQualityRegister,") | – | Standard | – |
| G23_16_Quality_SubheadingBand (1 Texte) | HeaderBand | – | – | – | Standard | False |
| G23_17_Settings_HeaderBand (6 Texte) | HeaderBand | – | – | – | Standard | Standard |
| G23_18_Settings_DataBand (6 Texte) | DataBand | ScriptedAssessmentSettings | – | – | True | – |
| G23_19_Quality_SubheadingBand (1 Texte) | HeaderBand | – | – | – | Standard | False |
| G23_20_Evidence_HeaderBand (9 Texte) | HeaderBand | – | – | – | Standard | Standard |
| G23_21_Evidence_DataBand (9 Texte) | DataBand | ScriptedCalculationRuns | – | – | True | – |
| G23_22_EvidenceNone_Band (1 Texte) | DataBand | ScriptedReportMeta | ScriptedReportMeta.empty_tables.Contains(",ScriptedCalculationRuns,") | – | Standard | – |

## Gridlens · 24_Registermethod.pg

- **Titel / Zweck**: Method details
- **Seite**: 29.7 × 21 cm, Landscape · Ränder (links, oben, rechts, unten): 1.5,1.2,1.5,1.2
- **Kopfzeile**: NETWORK STATE AND PLANNED OUTAGE ANALYSIS \| Study: {ScriptedPageHeader.study_name}  \|  Model: {ScriptedPageHeader.model_name}  \|  Run: {ScriptedPageHeader.run_id}
- **Fußzeile**: PRE-ASSESSMENT \| NOT FOR OPERATIONAL USE  ·  {ScriptedPageHeader.template_version} · contract {ScriptedPageHeader.data_contract_version} · publisher {ScriptedPageHeader.publisher_version} \| Page {PageNumber} of {TotalPageCount}
- **Lesezeichen**: Method details
- **Verweise**: keine
- **Abhängig von**: ScriptedPageHeader, ScriptedReportMeta
- **Verwendete Felder**: ScriptedPageHeader: data_contract_version, model_name, publisher_version, run_id, study_name, template_version
- **Ausdrücke**: {PageNumber} {TotalPageCount}
- **Bedingte Formatierung**: 0 Bedingung(en), Farben keine
- **Schriften**: Segoe UI,9 (19), Segoe UI,7.5 (2), Segoe UI,8.5,Bold (1), Segoe UI,8 (1), Segoe UI,11,Bold (1)
- **PowerFactory-Kompatibilität**: kein GroupHeaderBand; Feldnamen ohne Ziffern; leere Listen selbstschließend; eingebettetes Logo 27 kB

**Bänder**

| Band | Art | Datenquelle | Filter | Sortierung | CanBreak | PrintOnAllPages |
|---|---|---|---|---|---|---|
| G24_1_Quality_SubheadingBand (1 Texte) | HeaderBand | – | – | – | Standard | False |
| G24_2_MethodLevels_Band (1 Texte) | DataBand | ScriptedReportMeta | – | – | Standard | – |
| G24_3_MethodComparison_Band (1 Texte) | DataBand | ScriptedReportMeta | – | – | Standard | – |
| G24_4_MethodEpisodes_Band (1 Texte) | DataBand | ScriptedReportMeta | – | – | Standard | – |
| G24_5_MethodMatrices_Band (1 Texte) | DataBand | ScriptedReportMeta | – | – | Standard | – |
| G24_6_MethodColours_Band (1 Texte) | DataBand | ScriptedReportMeta | – | – | Standard | – |
| G24_7_MethodLimits_Band (1 Texte) | DataBand | ScriptedReportMeta | – | – | Standard | – |
| G24_8_MethodLevels_Band (1 Texte) | DataBand | ScriptedReportMeta | – | – | Standard | – |
| G24_9_MethodComparison_Band (1 Texte) | DataBand | ScriptedReportMeta | – | – | Standard | – |
| G24_10_MethodQuality_Band (1 Texte) | DataBand | ScriptedReportMeta | – | – | Standard | – |
| G24_11_MethodCounting_Band (1 Texte) | DataBand | ScriptedReportMeta | – | – | Standard | – |
| G24_12_MethodExtremes_Band (1 Texte) | DataBand | ScriptedReportMeta | – | – | Standard | – |
| G24_13_MethodColours_Band (1 Texte) | DataBand | ScriptedReportMeta | – | – | Standard | – |
| G24_14_MethodLimits_Band (1 Texte) | DataBand | ScriptedReportMeta | – | – | Standard | – |
| G24_15_MethodLevels_Band (1 Texte) | DataBand | ScriptedReportMeta | – | – | Standard | – |
| G24_16_MethodLevels_Band (1 Texte) | DataBand | ScriptedReportMeta | – | – | Standard | – |
| G24_17_MethodLevels_Band (1 Texte) | DataBand | ScriptedReportMeta | – | – | Standard | – |
| G24_18_MethodLevels_Band (1 Texte) | DataBand | ScriptedReportMeta | – | – | Standard | – |

## Compat · 00_Cover.pg

- **Titel / Zweck**: Compatibility Test Report – T1 mandatory page, T8 data from the IntReport database, T10 contract version.
- **Seite**: 29.7 × 21 cm, Landscape · Ränder (links, oben, rechts, unten): 1.5,1.2,1.5,1.2
- **Kopfzeile**: COMPATIBILITY TEST REPORT · SYNTHETIC TEST DATA \| Run: {ScriptedCompatHeader.run_id}  \|  Contract {ScriptedCompatHeader.contract_version}  \|  {ScriptedCompatHeader.publisher_version}
- **Fußzeile**: SYNTHETIC TEST DATA \| NOT A NETWORK ASSESSMENT \| Page {PageNumber} of {TotalPageCount}
- **Lesezeichen**: Compatibility Test Report
- **Verweise**: keine
- **Abhängig von**: ScriptedCompatHeader, ScriptedCompatMeta
- **Verwendete Felder**: ScriptedCompatHeader: contract_version, publisher_version, run_id; ScriptedCompatMeta: contract_version, data_marker, generated, publisher_version, run_id
- **Ausdrücke**: {PageNumber} {TotalPageCount}
- **Bedingte Formatierung**: 0 Bedingung(en), Farben keine
- **Schriften**: Segoe UI,9 (5), Segoe UI,7.5 (2), Segoe UI,8.5,Bold (1), Segoe UI,8 (1), Segoe UI,20,Bold (1)
- **PowerFactory-Kompatibilität**: kein GroupHeaderBand; Feldnamen ohne Ziffern; leere Listen selbstschließend; eingebettetes Logo 27 kB

**Bänder**

| Band | Art | Datenquelle | Filter | Sortierung | CanBreak | PrintOnAllPages |
|---|---|---|---|---|---|---|
| Cover2_quality_TitleBand (3 Texte) | DataBand | ScriptedCompatMeta | – | – | Standard | – |
| Cover3_MethodLevels_Band (1 Texte) | DataBand | ScriptedCompatMeta | – | – | Standard | – |

## Compat · 01_Contents.pg

- **Titel / Zweck**: Contents – T3 contents from the chapter table, T4 page numbers; links open the chapter.
- **Seite**: 29.7 × 21 cm, Landscape · Ränder (links, oben, rechts, unten): 1.5,1.2,1.5,1.2
- **Kopfzeile**: COMPATIBILITY TEST REPORT · SYNTHETIC TEST DATA \| Run: {ScriptedCompatHeader.run_id}  \|  Contract {ScriptedCompatHeader.contract_version}  \|  {ScriptedCompatHeader.publisher_version}
- **Fußzeile**: SYNTHETIC TEST DATA \| NOT A NETWORK ASSESSMENT \| Page {PageNumber} of {TotalPageCount}
- **Lesezeichen**: Contents
- **Verweise**: #{ScriptedCompatChapters.title}
- **Abhängig von**: ScriptedCompatChapters, ScriptedCompatHeader, ScriptedCompatMeta
- **Verwendete Felder**: ScriptedCompatChapters: anchor, included, mandatory, title; ScriptedCompatHeader: contract_version, publisher_version, run_id
- **Ausdrücke**: {GetAnchorPageNumber(ScriptedCompatChapters.anchor)} {PageNumber} {ScriptedCompatChapters.mandatory == "1" ? "mandatory" : "optional, included by the script"} {TotalPageCount}
- **Bedingte Formatierung**: 0 Bedingung(en), Farben keine
- **Schriften**: Segoe UI,8.5,Bold (5), Segoe UI,9 (5), Segoe UI,8.5 (4), Segoe UI,7.5 (2), Segoe UI,8 (1), Segoe UI,20,Bold (1)
- **PowerFactory-Kompatibilität**: kein GroupHeaderBand; Feldnamen ohne Ziffern; leere Listen selbstschließend; 2 C#-Ausdruck/Ausdrücke (PowerFactory kompiliert); eingebettetes Logo 27 kB

**Bänder**

| Band | Art | Datenquelle | Filter | Sortierung | CanBreak | PrintOnAllPages |
|---|---|---|---|---|---|---|
| Contents2_quality_TitleBand (3 Texte) | DataBand | ScriptedCompatMeta | – | – | Standard | – |
| Contents3_Quality_HeaderBand (4 Texte) | HeaderBand | – | – | – | Standard | Standard |
| Contents4_Quality_DataBand (4 Texte) | DataBand | ScriptedCompatChapters | ScriptedCompatChapters.included == "1" | – | True | – |
| Contents5_MethodLevels_Band (1 Texte) | DataBand | ScriptedCompatMeta | – | – | Standard | – |

## Compat · 02_Mandatory.pg

- **Titel / Zweck**: Mandatory Chapter – T1: printed whatever the profile; T4 continuous page numbers in the footer.
- **Seite**: 29.7 × 21 cm, Landscape · Ränder (links, oben, rechts, unten): 1.5,1.2,1.5,1.2
- **Kopfzeile**: COMPATIBILITY TEST REPORT · SYNTHETIC TEST DATA \| Run: {ScriptedCompatHeader.run_id}  \|  Contract {ScriptedCompatHeader.contract_version}  \|  {ScriptedCompatHeader.publisher_version}
- **Fußzeile**: SYNTHETIC TEST DATA \| NOT A NETWORK ASSESSMENT \| Page {PageNumber} of {TotalPageCount}
- **Lesezeichen**: Mandatory Chapter
- **Verweise**: keine
- **Abhängig von**: ScriptedCompatHeader, ScriptedCompatMeta
- **Verwendete Felder**: ScriptedCompatHeader: contract_version, included_chapters, publisher_version, run_id
- **Ausdrücke**: {PageNumber} {TotalPageCount}
- **Bedingte Formatierung**: 0 Bedingung(en), Farben keine
- **Schriften**: Segoe UI,9 (7), Segoe UI,7.5 (2), Segoe UI,8.5,Bold (1), Segoe UI,8 (1), Segoe UI,20,Bold (1)
- **PowerFactory-Kompatibilität**: kein GroupHeaderBand; Feldnamen ohne Ziffern; leere Listen selbstschließend; eingebettetes Logo 27 kB

**Bänder**

| Band | Art | Datenquelle | Filter | Sortierung | CanBreak | PrintOnAllPages |
|---|---|---|---|---|---|---|
| Mandatory2_quality_TitleBand (3 Texte) | DataBand | ScriptedCompatMeta | – | – | Standard | – |
| Mandatory3_MethodLevels_Band (1 Texte) | DataBand | ScriptedCompatMeta | – | – | Standard | – |
| Mandatory4_MethodLevels_Band (1 Texte) | DataBand | ScriptedCompatMeta | ScriptedCompatHeader.included_chapters.Contains(",compat-optional,") | – | Standard | – |
| Mandatory5_MethodLevels_Band (1 Texte) | DataBand | ScriptedCompatMeta | !ScriptedCompatHeader.included_chapters.Contains(",compat-optional,") | – | Standard | – |

## Compat · 03_Optional.pg

- **Titel / Zweck**: Optional Chapter – T2: printed only with SHOW_OPTIONAL = True; otherwise left out without an empty sheet.
- **Seite**: 29.7 × 21 cm, Landscape · Ränder (links, oben, rechts, unten): 1.5,1.2,1.5,1.2
- **Kopfzeile**: COMPATIBILITY TEST REPORT · SYNTHETIC TEST DATA \| Run: {ScriptedCompatHeader.run_id}  \|  Contract {ScriptedCompatHeader.contract_version}  \|  {ScriptedCompatHeader.publisher_version}
- **Fußzeile**: SYNTHETIC TEST DATA \| NOT A NETWORK ASSESSMENT \| Page {PageNumber} of {TotalPageCount}
- **Lesezeichen**: Optional Chapter
- **Verweise**: keine
- **Abhängig von**: ScriptedCompatHeader, ScriptedCompatMeta
- **Verwendete Felder**: ScriptedCompatHeader: contract_version, publisher_version, run_id
- **Ausdrücke**: {PageNumber} {TotalPageCount}
- **Bedingte Formatierung**: 0 Bedingung(en), Farben keine
- **Schriften**: Segoe UI,9 (5), Segoe UI,7.5 (2), Segoe UI,8.5,Bold (1), Segoe UI,8 (1), Segoe UI,20,Bold (1)
- **PowerFactory-Kompatibilität**: kein GroupHeaderBand; Feldnamen ohne Ziffern; leere Listen selbstschließend; eingebettetes Logo 27 kB

**Bänder**

| Band | Art | Datenquelle | Filter | Sortierung | CanBreak | PrintOnAllPages |
|---|---|---|---|---|---|---|
| Optional2_quality_TitleBand (3 Texte) | DataBand | ScriptedCompatMeta | – | – | Standard | – |
| Optional3_MethodLevels_Band (1 Texte) | DataBand | ScriptedCompatMeta | – | – | Standard | – |

## Compat · 04_Register.pg

- **Titel / Zweck**: Multi-sheet Register – T5: {ScriptedCompatMeta.register_rows} rows over several sheets, the header on every sheet.
- **Seite**: 29.7 × 21 cm, Landscape · Ränder (links, oben, rechts, unten): 1.5,1.2,1.5,1.2
- **Kopfzeile**: COMPATIBILITY TEST REPORT · SYNTHETIC TEST DATA \| Run: {ScriptedCompatHeader.run_id}  \|  Contract {ScriptedCompatHeader.contract_version}  \|  {ScriptedCompatHeader.publisher_version}
- **Fußzeile**: SYNTHETIC TEST DATA \| NOT A NETWORK ASSESSMENT \| Page {PageNumber} of {TotalPageCount}
- **Lesezeichen**: Multi-sheet Register
- **Verweise**: keine
- **Abhängig von**: ScriptedCompatHeader, ScriptedCompatMeta, ScriptedCompatRegister
- **Verwendete Felder**: ScriptedCompatHeader: contract_version, publisher_version, run_id; ScriptedCompatMeta: register_rows; ScriptedCompatRegister: element_name, loading, row_order, status
- **Ausdrücke**: {PageNumber} {TotalPageCount}
- **Bedingte Formatierung**: 3 Bedingung(en), Farben 0:97:48, 145:13:48, 226:240:230, 235:235:235, 255:232:237, 90:90:90
- **Schriften**: Segoe UI,8.5,Bold (5), Segoe UI,9 (4), Segoe UI,8.5 (4), Segoe UI,7.5 (2), Segoe UI,8 (1), Segoe UI,20,Bold (1)
- **PowerFactory-Kompatibilität**: kein GroupHeaderBand; Feldnamen ohne Ziffern; leere Listen selbstschließend; eingebettetes Logo 27 kB

**Bänder**

| Band | Art | Datenquelle | Filter | Sortierung | CanBreak | PrintOnAllPages |
|---|---|---|---|---|---|---|
| Register2_quality_TitleBand (3 Texte) | DataBand | ScriptedCompatMeta | – | – | Standard | – |
| Register3_Quality_HeaderBand (4 Texte) | HeaderBand | – | – | – | Standard | Standard |
| Register4_Quality_DataBand (4 Texte) | DataBand | ScriptedCompatRegister | – | – | True | – |

## Compat · 05_Empty.pg

- **Titel / Zweck**: Empty Register – T6: a register without rows prints no table header, only the note.
- **Seite**: 29.7 × 21 cm, Landscape · Ränder (links, oben, rechts, unten): 1.5,1.2,1.5,1.2
- **Kopfzeile**: COMPATIBILITY TEST REPORT · SYNTHETIC TEST DATA \| Run: {ScriptedCompatHeader.run_id}  \|  Contract {ScriptedCompatHeader.contract_version}  \|  {ScriptedCompatHeader.publisher_version}
- **Fußzeile**: SYNTHETIC TEST DATA \| NOT A NETWORK ASSESSMENT \| Page {PageNumber} of {TotalPageCount}
- **Lesezeichen**: Empty Register
- **Verweise**: keine
- **Abhängig von**: ScriptedCompatEmpty, ScriptedCompatHeader, ScriptedCompatMeta
- **Verwendete Felder**: ScriptedCompatEmpty: element_name, row_order, status; ScriptedCompatHeader: contract_version, publisher_version, run_id; ScriptedCompatMeta: empty_tables
- **Ausdrücke**: {PageNumber} {TotalPageCount}
- **Bedingte Formatierung**: 0 Bedingung(en), Farben keine
- **Schriften**: Segoe UI,8.5,Bold (5), Segoe UI,8.5 (5), Segoe UI,9 (4), Segoe UI,7.5 (2), Segoe UI,8 (1), Segoe UI,20,Bold (1)
- **PowerFactory-Kompatibilität**: kein GroupHeaderBand; Feldnamen ohne Ziffern; leere Listen selbstschließend; eingebettetes Logo 27 kB

**Bänder**

| Band | Art | Datenquelle | Filter | Sortierung | CanBreak | PrintOnAllPages |
|---|---|---|---|---|---|---|
| Empty2_quality_TitleBand (3 Texte) | DataBand | ScriptedCompatMeta | – | – | Standard | – |
| Empty3_Quality_HeaderBand (4 Texte) | HeaderBand | – | – | – | Standard | Standard |
| Empty4_Quality_DataBand (4 Texte) | DataBand | ScriptedCompatEmpty | – | – | True | – |
| Empty5_OverloadCountsNone_Band (1 Texte) | DataBand | ScriptedCompatMeta | ScriptedCompatMeta.empty_tables.Contains(",ScriptedCompatEmpty,") | – | Standard | – |

## Compat · 06_Chart.pg

- **Titel / Zweck**: Chart – T7: a clustered column chart that reads its own table directly.
- **Seite**: 29.7 × 21 cm, Landscape · Ränder (links, oben, rechts, unten): 1.5,1.2,1.5,1.2
- **Kopfzeile**: COMPATIBILITY TEST REPORT · SYNTHETIC TEST DATA \| Run: {ScriptedCompatHeader.run_id}  \|  Contract {ScriptedCompatHeader.contract_version}  \|  {ScriptedCompatHeader.publisher_version}
- **Fußzeile**: SYNTHETIC TEST DATA \| NOT A NETWORK ASSESSMENT \| Page {PageNumber} of {TotalPageCount}
- **Lesezeichen**: Chart
- **Verweise**: keine
- **Abhängig von**: ScriptedCompatChart, ScriptedCompatHeader, ScriptedCompatMeta
- **Verwendete Felder**: ScriptedCompatChart: category, limit_value, reference_value, scenario_value; ScriptedCompatHeader: contract_version, publisher_version, run_id; ScriptedCompatMeta: empty_tables
- **Ausdrücke**: {PageNumber} {TotalPageCount}
- **Bedingte Formatierung**: 0 Bedingung(en), Farben keine
- **Schriften**: Segoe UI,8 (6), Segoe UI,9 (4), Segoe UI,9,Bold (2), Tahoma,8 (2), Segoe UI,7.5 (2), Segoe UI,8.5,Bold (1), Segoe UI,20,Bold (1), Segoe UI,10,Bold (1), Tahoma,12,Bold (1), Arial,8 (1), Arial,10 (1), Segoe UI,8.5 (1)
- **PowerFactory-Kompatibilität**: kein GroupHeaderBand; Feldnamen ohne Ziffern; leere Listen selbstschließend; jedes Diagramm liest seine eigene Tabelle direkt; eingebettetes Logo 27 kB

**Diagramme**

| Diagramm | Fläche | Reihen | Datenquelle | Argument | Werte |
|---|---|---|---|---|---|
| Chart3_OverloadCountsColumns | StiClusteredColumnArea | StiClusteredColumnSeries, StiClusteredColumnSeries, StiClusteredColumnSeries | ScriptedCompatChart | ScriptedCompatChart.category | ScriptedCompatChart.reference_value, ScriptedCompatChart.scenario_value, ScriptedCompatChart.limit_value |

**Bänder**

| Band | Art | Datenquelle | Filter | Sortierung | CanBreak | PrintOnAllPages |
|---|---|---|---|---|---|---|
| Chart2_quality_TitleBand (3 Texte) | DataBand | ScriptedCompatMeta | – | – | Standard | – |
| Chart3_OverloadCountsChart_Band (1 Texte) | DataBand | ScriptedCompatMeta | !ScriptedCompatMeta.empty_tables.Contains(",ScriptedCompatChart,") | – | Standard | – |
| Chart4_OverloadCountsNone_Band (1 Texte) | DataBand | ScriptedCompatMeta | ScriptedCompatMeta.empty_tables.Contains(",ScriptedCompatChart,") | – | Standard | – |

## Compat · 07_Checklist.pg

- **Titel / Zweck**: Checklist – Fill in for both runs (SHOW_OPTIONAL True and False) and send the PDFs.
- **Seite**: 29.7 × 21 cm, Landscape · Ränder (links, oben, rechts, unten): 1.5,1.2,1.5,1.2
- **Kopfzeile**: COMPATIBILITY TEST REPORT · SYNTHETIC TEST DATA \| Run: {ScriptedCompatHeader.run_id}  \|  Contract {ScriptedCompatHeader.contract_version}  \|  {ScriptedCompatHeader.publisher_version}
- **Fußzeile**: SYNTHETIC TEST DATA \| NOT A NETWORK ASSESSMENT \| Page {PageNumber} of {TotalPageCount}
- **Lesezeichen**: Checklist
- **Verweise**: keine
- **Abhängig von**: ScriptedCompatHeader, ScriptedCompatMeta
- **Verwendete Felder**: ScriptedCompatHeader: contract_version, publisher_version, run_id
- **Ausdrücke**: {PageNumber} {TotalPageCount}
- **Bedingte Formatierung**: 0 Bedingung(en), Farben keine
- **Schriften**: Segoe UI,9 (9), Segoe UI,7.5 (2), Segoe UI,8.5,Bold (1), Segoe UI,8 (1), Segoe UI,20,Bold (1)
- **PowerFactory-Kompatibilität**: kein GroupHeaderBand; Feldnamen ohne Ziffern; leere Listen selbstschließend; eingebettetes Logo 27 kB

**Bänder**

| Band | Art | Datenquelle | Filter | Sortierung | CanBreak | PrintOnAllPages |
|---|---|---|---|---|---|---|
| Checklist2_quality_TitleBand (3 Texte) | DataBand | ScriptedCompatMeta | – | – | Standard | – |
| Checklist3_MethodLevels_Band (1 Texte) | DataBand | ScriptedCompatMeta | – | – | Standard | – |
| Checklist4_MethodLevels_Band (1 Texte) | DataBand | ScriptedCompatMeta | – | – | Standard | – |
| Checklist5_MethodLevels_Band (1 Texte) | DataBand | ScriptedCompatMeta | – | – | Standard | – |
| Checklist6_MethodLevels_Band (1 Texte) | DataBand | ScriptedCompatMeta | – | – | Standard | – |
| Checklist7_MethodLevels_Band (1 Texte) | DataBand | ScriptedCompatMeta | – | – | Standard | – |

## Redundanzen zwischen den Berichten

### Datenquellen je Bericht

| Datenquelle | Gridlens | Compat |
|---|---|---|
| ScriptedAssessmentSettings | ja | – |
| ScriptedCalculationRuns | ja | – |
| ScriptedCaseStatistics | ja | – |
| ScriptedCaseSummary | ja | – |
| ScriptedCases | ja | – |
| ScriptedChapters | ja | – |
| ScriptedCompatChapters | – | ja |
| ScriptedCompatChart | – | ja |
| ScriptedCompatEmpty | – | ja |
| ScriptedCompatHeader | – | ja |
| ScriptedCompatMeta | – | ja |
| ScriptedCompatRegister | – | ja |
| ScriptedContingencyElements | ja | – |
| ScriptedContingencyEpisodes | ja | – |
| ScriptedContingencyEventRegister | ja | – |
| ScriptedContingencyEvents | – | – |
| ScriptedContingencyRanking | ja | – |
| ScriptedContingencyRegister | ja | – |
| ScriptedCoverage | ja | – |
| ScriptedCriterionTotals | ja | – |
| ScriptedCriticalLines | ja | – |
| ScriptedCriticalNodes | ja | – |
| ScriptedCriticalTransformers | ja | – |
| ScriptedDistThermalExcessA | ja | – |
| ScriptedDistThermalExcessB | ja | – |
| ScriptedDistThermalExcessC | ja | – |
| ScriptedDistThermalExcessCumA | ja | – |
| ScriptedDistThermalExcessCumB | ja | – |
| ScriptedDistThermalExcessCumC | ja | – |
| ScriptedDistThermalExcessCumD | ja | – |
| ScriptedDistThermalExcessD | ja | – |
| ScriptedDistThermalFullA | ja | – |
| ScriptedDistThermalFullB | ja | – |
| ScriptedDistThermalFullC | ja | – |
| ScriptedDistThermalFullCumA | ja | – |
| ScriptedDistThermalFullCumB | ja | – |
| ScriptedDistThermalFullCumC | ja | – |
| ScriptedDistThermalFullCumD | ja | – |
| ScriptedDistThermalFullD | ja | – |
| ScriptedDistVoltageFullA | ja | – |
| ScriptedDistVoltageFullB | ja | – |
| ScriptedDistVoltageFullC | ja | – |
| ScriptedDistVoltageFullD | ja | – |
| ScriptedDistVoltageHighA | ja | – |
| ScriptedDistVoltageHighB | ja | – |
| ScriptedDistVoltageHighC | ja | – |
| ScriptedDistVoltageHighCumA | ja | – |
| ScriptedDistVoltageHighCumB | ja | – |
| ScriptedDistVoltageHighCumC | ja | – |
| ScriptedDistVoltageHighCumD | ja | – |
| ScriptedDistVoltageHighD | ja | – |
| ScriptedDistVoltageLowA | ja | – |
| ScriptedDistVoltageLowB | ja | – |
| ScriptedDistVoltageLowC | ja | – |
| ScriptedDistVoltageLowCumA | ja | – |
| ScriptedDistVoltageLowCumB | ja | – |
| ScriptedDistVoltageLowCumC | ja | – |
| ScriptedDistVoltageLowCumD | ja | – |
| ScriptedDistVoltageLowD | ja | – |
| ScriptedDistribution | – | – |
| ScriptedDistributionTotals | ja | – |
| ScriptedElementRanking | ja | – |
| ScriptedEpisodeRanking | ja | – |
| ScriptedFindingClasses | ja | – |
| ScriptedGridMatrix | ja | – |
| ScriptedGridSummary | ja | – |
| ScriptedIntensity | ja | – |
| ScriptedKpis | ja | – |
| ScriptedListCounts | ja | – |
| ScriptedMargins | ja | – |
| ScriptedModelQuality | ja | – |
| ScriptedNminusExceedance | ja | – |
| ScriptedOutageEffects | ja | – |
| ScriptedOutageWindows | ja | – |
| ScriptedPageHeader | ja | – |
| ScriptedPerformance | ja | – |
| ScriptedQualityRegister | ja | – |
| ScriptedReportMeta | ja | – |
| ScriptedResultProvenance | ja | – |
| ScriptedScope | ja | – |
| ScriptedScopeTotals | ja | – |
| ScriptedStateMatrix | ja | – |
| ScriptedThermalTotals | ja | – |
| ScriptedTimeCriticality | ja | – |
| ScriptedTimeMatrix | ja | – |

### Felder, die in mehr als einem Bericht gedruckt werden

| Feld | Berichte |
|---|---|

### Kapiteltitel in mehr als einem Bericht

| Titel | Berichte und Seiten |
|---|---|

### Datenquellen, die keine Seite des Berichts verwendet

| Bericht | Unbenutzte Datenquellen |
|---|---|
| Gridlens | ScriptedContingencyEvents, ScriptedDistribution |
| Compat | – |

### Datenquellen, die kein Bericht verwendet (veröffentlicht, nie gedruckt)

ScriptedContingencyEvents, ScriptedDistribution
