# Seiten von MASTER_GRIDLENS

Erzeugt von `ui/build_master_gridlens.py` aus seinem Seitenplan; nicht von Hand bearbeiten. Englisch: [../REPORT_PAGES.md](../REPORT_PAGES.md). Konzept und Gestaltungsstandard: [BERICHTSKONZEPT.md](BERICHTSKONZEPT.md).

## Seiten

| Datei | Kapitel | Profil | Herkunft | Quelle (7.3) | Datenquellen | Native Prüfung |
|---|---|---|---|---|---|---|
| 00_Cover.pg | Cover | Pflicht | verändert | Tabellen 00_Cover.pg | ScriptedPageHeader, ScriptedReportMeta | offen |
| 01_Contents.pg | Contents | Pflicht | neu | - | ScriptedChapters, ScriptedPageHeader, ScriptedReportMeta | offen |
| 02_Summary.pg | Executive Summary | Pflicht | verändert | Haupt 02_Overall.pg | ScriptedCaseStatistics, ScriptedKpis, ScriptedPageHeader, ScriptedReportMeta, ScriptedStateMatrix | offen |
| 03_Matrix.pg | Network State Matrix | Pflicht | neu | - | ScriptedPageHeader, ScriptedReportMeta, ScriptedStateComparison, ScriptedStateMatrix | offen |
| 04_Scope.pg | Scope and Coverage | Pflicht | übernommen | Detail 02_Scope.pg | ScriptedCoverage, ScriptedPageHeader, ScriptedReportMeta, ScriptedScope | offen |
| 05_Outages.pg | Planned Outages | standard | zusammengeführt | Tabellen 04_Outages.pg, Detail 03_Register.pg | ScriptedOutageWindows, ScriptedPageHeader, ScriptedReportMeta | offen |
| 06_States.pg | Network States | standard | zusammengeführt | Haupt 04_Cases.pg, Haupt 05_Casedef.pg | ScriptedCases, ScriptedOutageWindows, ScriptedPageHeader, ScriptedReportMeta | offen |
| 07_Reference.pg | Reference Assessment | standard | zusammengeführt | Haupt 06_Reference.pg, Detail 04_Basefindings.pg | ScriptedPageHeader, ScriptedPieLines, ScriptedPieTransformers, ScriptedReferenceFindings, ScriptedReportMeta | offen |
| 08_Scenario.pg | Scenario Assessment | standard | übernommen | Tabellen 02_Casesummary.pg | ScriptedCaseSummary, ScriptedPageHeader, ScriptedReportMeta | offen |
| 09_Relative.pg | Relative Impact | standard | übernommen | Detail 09_Classification.pg | ScriptedClassificationMatrix, ScriptedPageHeader, ScriptedReportMeta | offen |
| 10_Comparison.pg | Scenario Comparison | compact | zusammengeführt | Haupt 07_Comparison.pg, Haupt 08_Metrics.pg, Tabellen 03_Histograms.pg | ScriptedCaseComparison, ScriptedCaseCounts, ScriptedCaseMetrics, ScriptedCaseStatistics, ScriptedCaseStatusCounts, ScriptedLineLoadingBars, ScriptedPageHeader, ScriptedReportMeta, ScriptedTimeShare | offen |
| 11_Lines.pg | Line Loading | standard | übernommen | Tabellen 05_Lines.pg | ScriptedAppendixLine, ScriptedPageHeader, ScriptedReportMeta | offen |
| 12_Transformers.pg | Transformer Loading | standard | übernommen | Tabellen 06_Transformers.pg | ScriptedAppendixTransformer, ScriptedPageHeader, ScriptedReportMeta | offen |
| 13_Voltages.pg | Voltage Assessment | standard | übernommen | Tabellen 07_Voltages.pg | ScriptedAppendixVoltage, ScriptedPageHeader, ScriptedReportMeta | offen |
| 14_Contingency.pg | Contingency Assessment | standard | übernommen | Haupt 10_Contingency.pg | ScriptedContingencyEvents, ScriptedContingencyRanking, ScriptedPageHeader, ScriptedReportMeta | offen |
| 15_Intensity.pg | Overload Intensity | standard | neu | - | ScriptedIntensity, ScriptedIntensityTotals, ScriptedPageHeader, ScriptedReportMeta | offen |
| 16_Voltageintensity.pg | Voltage Violation Intensity | standard | neu | - | ScriptedIntensity, ScriptedIntensityTotals, ScriptedPageHeader, ScriptedReportMeta | offen |
| 17_Margins.pg | Network Margins | standard | neu | - | ScriptedMarginTotals, ScriptedMargins, ScriptedPageHeader, ScriptedReportMeta | offen |
| 18_Episodes.pg | Violation Episodes | standard | übernommen | Tabellen 08_Episodes.pg | ScriptedEpisodes, ScriptedPageHeader, ScriptedReportMeta | offen |
| 19_Time.pg | Time Criticality | standard | übernommen | Haupt 11_Time.pg | ScriptedPageHeader, ScriptedReportMeta, ScriptedTimeCriticality, ScriptedTimeMatrix | offen |
| 20_Effectiveness.pg | Outage Effectiveness | standard | neu | - | ScriptedOutageEffects, ScriptedPageHeader, ScriptedReportMeta | offen |
| 21_Quality.pg | Calculation Quality | Pflicht | zusammengeführt | Haupt 03_Quality.pg, Detail 13_Qualityregister.pg | ScriptedCoverage, ScriptedModelQuality, ScriptedPageHeader, ScriptedQualityRegister, ScriptedReportMeta | offen |
| 22_Performance.pg | Performance | standard | neu | - | ScriptedPageHeader, ScriptedPerformance, ScriptedReportMeta | offen |
| 23_Method.pg | Methodology | Pflicht | zusammengeführt | Tabellen 11_Method.pg, Detail 15_Method.pg | ScriptedPageHeader, ScriptedReportMeta | offen |
| 24_Evidence.pg | Calculation Evidence | Pflicht | zusammengeführt | Detail 14_Provenance.pg, Tabellen 10_Evidence.pg | ScriptedAssessmentSettings, ScriptedCalculationRuns, ScriptedPageHeader, ScriptedReportMeta, ScriptedResultProvenance | offen |
| 25_Appendixcritical.pg | Technical Appendix | full | übernommen | Haupt 09_Critical.pg | ScriptedCriticalLines, ScriptedCriticalNodes, ScriptedCriticalTransformers, ScriptedPageHeader, ScriptedReportMeta | offen |
| 26_Appendixlines.pg | Technical Appendix | full | übernommen | Detail 05_Lines.pg | ScriptedDetailLines, ScriptedPageHeader, ScriptedReportMeta | offen |
| 27_Appendixtransformers.pg | Technical Appendix | full | übernommen | Detail 06_Transformers.pg | ScriptedDetailTransformers, ScriptedPageHeader, ScriptedReportMeta | offen |
| 28_Appendixvoltagelow.pg | Technical Appendix | full | übernommen | Detail 07_Voltagelow.pg | ScriptedDetailVoltageLow, ScriptedPageHeader, ScriptedReportMeta | offen |
| 29_Appendixvoltagehigh.pg | Technical Appendix | full | übernommen | Detail 08_Voltagehigh.pg | ScriptedDetailVoltageHigh, ScriptedPageHeader, ScriptedReportMeta | offen |
| 30_Appendixcontingencies.pg | Technical Appendix | full | übernommen | Detail 10_Contingencies.pg | ScriptedContingencyRegister, ScriptedPageHeader, ScriptedReportMeta | offen |
| 31_Appendixepisodes.pg | Technical Appendix | full | übernommen | Detail 12_Episodes.pg | ScriptedContingencyEpisodes, ScriptedPageHeader, ScriptedReportMeta | offen |
| 32_Appendixevents.pg | Technical Appendix | full | übernommen | Detail 11_Events.pg | ScriptedContingencyEventRegister, ScriptedPageHeader, ScriptedReportMeta | offen |
| 33_Appendixcases.pg | Technical Appendix | full | übernommen | Detail 16_Appendix.pg | ScriptedPageHeader, ScriptedReportMeta, ScriptedTopLinesByCase | offen |

## Verbleib jeder 7.3-Seite

| Bericht | Seite | in MASTER_GRIDLENS |
|---|---|---|
| Detail | 00_Cover.pg | entfällt: ein Deckblatt für den einen Bericht (00_Cover aus dem Tabellenbericht) |
| Detail | 01_Contents.pg | entfällt: ersetzt durch das Inhaltsverzeichnis aus ScriptedChapters (01_Contents) |
| Detail | 02_Scope.pg | 04_Scope.pg |
| Detail | 03_Register.pg | 05_Outages.pg |
| Detail | 04_Basefindings.pg | 07_Reference.pg |
| Detail | 05_Lines.pg | 26_Appendixlines.pg |
| Detail | 06_Transformers.pg | 27_Appendixtransformers.pg |
| Detail | 07_Voltagelow.pg | 28_Appendixvoltagelow.pg |
| Detail | 08_Voltagehigh.pg | 29_Appendixvoltagehigh.pg |
| Detail | 09_Classification.pg | 09_Relative.pg |
| Detail | 10_Contingencies.pg | 30_Appendixcontingencies.pg |
| Detail | 11_Events.pg | 32_Appendixevents.pg |
| Detail | 12_Episodes.pg | 31_Appendixepisodes.pg |
| Detail | 13_Qualityregister.pg | 21_Quality.pg |
| Detail | 14_Provenance.pg | 24_Evidence.pg |
| Detail | 15_Method.pg | 23_Method.pg |
| Detail | 16_Appendix.pg | 33_Appendixcases.pg |
| Detail | 17_Appa.pg | entfällt: jedes Feld druckt Tabellen 05_Lines (11_Lines) |
| Detail | 18_Appb.pg | entfällt: jedes Feld druckt Tabellen 06_Transformers (12_Transformers) |
| Detail | 19_Appc.pg | entfällt: jedes Feld druckt Tabellen 07_Voltages (13_Voltages) |
| Haupt | 00_Cover.pg | entfällt: ein Deckblatt für den einen Bericht (00_Cover aus dem Tabellenbericht) |
| Haupt | 01_Contents.pg | entfällt: ersetzt durch das Inhaltsverzeichnis aus ScriptedChapters (01_Contents) |
| Haupt | 02_Overall.pg | 02_Summary.pg |
| Haupt | 03_Quality.pg | 21_Quality.pg |
| Haupt | 04_Cases.pg | 06_States.pg |
| Haupt | 05_Casedef.pg | 06_States.pg |
| Haupt | 06_Reference.pg | 07_Reference.pg |
| Haupt | 07_Comparison.pg | 10_Comparison.pg |
| Haupt | 08_Metrics.pg | 10_Comparison.pg |
| Haupt | 09_Critical.pg | 25_Appendixcritical.pg |
| Haupt | 10_Contingency.pg | 14_Contingency.pg |
| Haupt | 11_Time.pg | 19_Time.pg |
| Haupt | 12_Evidence.pg | entfällt: jedes Feld druckt Detail 14_Provenance (24_Evidence) |
| Tabellen | 00_Cover.pg | 00_Cover.pg |
| Tabellen | 01_Contents.pg | entfällt: ersetzt durch das Inhaltsverzeichnis aus ScriptedChapters (01_Contents) |
| Tabellen | 02_Casesummary.pg | 08_Scenario.pg |
| Tabellen | 03_Histograms.pg | 10_Comparison.pg |
| Tabellen | 04_Outages.pg | 05_Outages.pg |
| Tabellen | 05_Lines.pg | 11_Lines.pg |
| Tabellen | 06_Transformers.pg | 12_Transformers.pg |
| Tabellen | 07_Voltages.pg | 13_Voltages.pg |
| Tabellen | 08_Episodes.pg | 18_Episodes.pg |
| Tabellen | 09_Quality.pg | entfällt: jedes Feld druckt Haupt 03_Quality (21_Quality) |
| Tabellen | 10_Evidence.pg | 24_Evidence.pg |
| Tabellen | 11_Method.pg | 23_Method.pg |
