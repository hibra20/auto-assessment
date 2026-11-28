# Seiten von MASTER_GRIDLENS

Erzeugt von `ui/build_master_gridlens.py` aus seinem Seitenplan; nicht von Hand bearbeiten. Englisch: [../REPORT_PAGES.md](../REPORT_PAGES.md). Konzept und Gestaltungsstandard: [BERICHTSKONZEPT.md](BERICHTSKONZEPT.md).

## Seitendateien

| Datei | Kapitel | Profil | Bänder aus designer/bands | Datenquellen | Native Prüfung |
|---|---|---|---|---|---|
| 00_Cover.pg | Cover and Scope | jedes | tables/00_Cover | ScriptedChapters, ScriptedPageHeader, ScriptedReportMeta, ScriptedScopeTotals | offen |
| 01_Summary.pg | Executive Summary | jedes | main/02_Overall | ScriptedFindingClasses, ScriptedKpis, ScriptedPageHeader, ScriptedReportMeta | offen |
| 02_Matrix.pg | Network State Matrix | jedes | nur Bausteine | ScriptedPageHeader, ScriptedReportMeta, ScriptedStateMatrix | offen |
| 03_Cases.pg | Planned Outages, Scenario Comparison | jedes | main/04_Cases, tables/02_Casesummary | ScriptedCaseSummary, ScriptedOutageWindows, ScriptedPageHeader, ScriptedReportMeta | offen |
| 04_Assessment.pg | Thermal Assessment, Voltage Assessment | jedes | nur Bausteine | ScriptedCriterionTotals, ScriptedDistThermalExcessA, ScriptedDistThermalExcessB, ScriptedDistThermalExcessC, ScriptedDistThermalExcessCumA, ScriptedDistThermalExcessCumB, ScriptedDistThermalExcessCumC, ScriptedDistThermalExcessCumD, ScriptedDistThermalExcessD, ScriptedDistThermalFullA, ScriptedDistThermalFullB, ScriptedDistThermalFullC, ScriptedDistThermalFullCumA, ScriptedDistThermalFullCumB, ScriptedDistThermalFullCumC, ScriptedDistThermalFullCumD, ScriptedDistThermalFullD, ScriptedDistVoltageFullA, ScriptedDistVoltageFullB, ScriptedDistVoltageFullC, ScriptedDistVoltageFullD, ScriptedDistVoltageHighA, ScriptedDistVoltageHighB, ScriptedDistVoltageHighC, ScriptedDistVoltageHighCumA, ScriptedDistVoltageHighCumB, ScriptedDistVoltageHighCumC, ScriptedDistVoltageHighCumD, ScriptedDistVoltageHighD, ScriptedDistVoltageLowA, ScriptedDistVoltageLowB, ScriptedDistVoltageLowC, ScriptedDistVoltageLowCumA, ScriptedDistVoltageLowCumB, ScriptedDistVoltageLowCumC, ScriptedDistVoltageLowCumD, ScriptedDistVoltageLowD, ScriptedDistributionTotals, ScriptedElementRanking, ScriptedListCounts, ScriptedPageHeader, ScriptedReportMeta, ScriptedThermalTotals | offen |
| 05_Contingency.pg | Contingency Assessment, Time Criticality | jedes | main/11_Time | ScriptedCaseStatistics, ScriptedContingencyElements, ScriptedContingencyRanking, ScriptedEpisodeRanking, ScriptedListCounts, ScriptedNminusExceedance, ScriptedPageHeader, ScriptedReportMeta, ScriptedTimeCriticality | offen |
| 06_Quality.pg | Outage Effectiveness, Calculation Quality | jedes | main/03_Quality | ScriptedCoverage, ScriptedListCounts, ScriptedModelQuality, ScriptedOutageEffects, ScriptedPageHeader, ScriptedReportMeta | offen |
| 07_Method.pg | Methodology and Evidence | jedes | detail/14_Provenance | ScriptedAssessmentSettings, ScriptedListCounts, ScriptedPageHeader, ScriptedPerformance, ScriptedReportMeta, ScriptedResultProvenance | offen |
| 08_Grids.pg | Grid Assessment | nur detailed | nur Bausteine | ScriptedGridMatrix, ScriptedGridSummary, ScriptedPageHeader, ScriptedReportMeta | offen |
| 20_Registerelements.pg | Technical Registers | nur detailed | nur Bausteine | ScriptedElementRanking, ScriptedIntensity, ScriptedMargins, ScriptedPageHeader, ScriptedReportMeta | offen |
| 21_Registercontingencies.pg | - | nur detailed | detail/10_Contingencies, detail/11_Events, detail/12_Episodes, main/09_Critical | ScriptedContingencyElements, ScriptedContingencyEpisodes, ScriptedContingencyEventRegister, ScriptedContingencyRegister, ScriptedCriticalLines, ScriptedCriticalNodes, ScriptedCriticalTransformers, ScriptedPageHeader, ScriptedReportMeta | offen |
| 22_Registertime.pg | - | nur detailed | main/11_Time | ScriptedEpisodeRanking, ScriptedPageHeader, ScriptedReportMeta, ScriptedTimeMatrix | offen |
| 23_Registerrecords.pg | - | nur detailed | detail/02_Scope, detail/13_Qualityregister, detail/14_Provenance, main/03_Quality, main/05_Casedef, tables/10_Evidence | ScriptedAssessmentSettings, ScriptedCalculationRuns, ScriptedCases, ScriptedModelQuality, ScriptedPageHeader, ScriptedQualityRegister, ScriptedReportMeta, ScriptedScope | offen |
| 24_Registermethod.pg | - | nur detailed | detail/15_Method, tables/11_Method | ScriptedPageHeader, ScriptedReportMeta | offen |
