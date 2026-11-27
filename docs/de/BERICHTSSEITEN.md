# Seiten von MASTER_GRIDLENS

Erzeugt von `ui/build_master_gridlens.py` aus seinem Seitenplan; nicht von Hand bearbeiten. Englisch: [../REPORT_PAGES.md](../REPORT_PAGES.md). Konzept und Gestaltungsstandard: [BERICHTSKONZEPT.md](BERICHTSKONZEPT.md).

## Seitendateien

| Datei | Kapitel | Profil | Bänder aus 7.3 | Datenquellen | Native Prüfung |
|---|---|---|---|---|---|
| 00_Cover.pg | Cover and Scope | jedes | Tabellen 00_Cover.pg | ScriptedChapters, ScriptedPageHeader, ScriptedReportMeta, ScriptedScopeTotals | offen |
| 01_Summary.pg | Executive Summary | jedes | Haupt 02_Overall.pg | ScriptedFindingClasses, ScriptedKpis, ScriptedPageHeader, ScriptedReportMeta | offen |
| 02_Matrix.pg | Network State Matrix | jedes | nur Bausteine | ScriptedPageHeader, ScriptedReportMeta, ScriptedStateMatrix | offen |
| 03_Cases.pg | Planned Outages, Scenario Comparison | jedes | Haupt 04_Cases.pg, Tabellen 02_Casesummary.pg | ScriptedCaseSummary, ScriptedOutageWindows, ScriptedPageHeader, ScriptedReportMeta | offen |
| 04_Assessment.pg | Thermal Assessment, Voltage Assessment | jedes | nur Bausteine | ScriptedCriterionTotals, ScriptedElementRanking, ScriptedListCounts, ScriptedPageHeader, ScriptedReportMeta, ScriptedThermalTotals | offen |
| 05_Contingency.pg | Contingency Assessment, Time Criticality | jedes | Haupt 11_Time.pg | ScriptedCaseStatistics, ScriptedContingencyElements, ScriptedContingencyRanking, ScriptedEpisodeRanking, ScriptedListCounts, ScriptedPageHeader, ScriptedReportMeta, ScriptedTimeCriticality | offen |
| 06_Quality.pg | Outage Effectiveness, Calculation Quality | jedes | Haupt 03_Quality.pg | ScriptedCoverage, ScriptedListCounts, ScriptedModelQuality, ScriptedOutageEffects, ScriptedPageHeader, ScriptedReportMeta | offen |
| 07_Method.pg | Methodology and Evidence | jedes | Detail 14_Provenance.pg | ScriptedAssessmentSettings, ScriptedListCounts, ScriptedPageHeader, ScriptedPerformance, ScriptedReportMeta, ScriptedResultProvenance | offen |
| 20_Registerelements.pg | Technical Registers | nur detailed | nur Bausteine | ScriptedElementRanking, ScriptedIntensity, ScriptedMargins, ScriptedPageHeader, ScriptedReportMeta | offen |
| 21_Registercontingencies.pg | - | nur detailed | Detail 10_Contingencies.pg, Detail 11_Events.pg, Detail 12_Episodes.pg, Haupt 09_Critical.pg | ScriptedContingencyElements, ScriptedContingencyEpisodes, ScriptedContingencyEventRegister, ScriptedContingencyRegister, ScriptedCriticalLines, ScriptedCriticalNodes, ScriptedCriticalTransformers, ScriptedPageHeader, ScriptedReportMeta | offen |
| 22_Registertime.pg | - | nur detailed | Haupt 11_Time.pg | ScriptedEpisodeRanking, ScriptedPageHeader, ScriptedReportMeta, ScriptedTimeMatrix | offen |
| 23_Registerrecords.pg | - | nur detailed | Detail 02_Scope.pg, Detail 13_Qualityregister.pg, Detail 14_Provenance.pg, Haupt 03_Quality.pg, Haupt 05_Casedef.pg, Tabellen 10_Evidence.pg | ScriptedAssessmentSettings, ScriptedCalculationRuns, ScriptedCases, ScriptedModelQuality, ScriptedPageHeader, ScriptedQualityRegister, ScriptedReportMeta, ScriptedScope | offen |
| 24_Registermethod.pg | - | nur detailed | Detail 15_Method.pg, Tabellen 11_Method.pg | ScriptedPageHeader, ScriptedReportMeta | offen |

## Verbleib jeder 7.3-Seite

| Bericht | Seite | in MASTER_GRIDLENS |
|---|---|---|
| Detail | 00_Cover.pg | entfällt: ein Deckblatt für den einen Bericht (Deckblatt des Tabellenberichts) |
| Detail | 01_Contents.pg | entfällt: Inhaltsverzeichnis aus ScriptedChapters auf der Deckblattseite |
| Detail | 02_Scope.pg | Bänder in 23_Registerrecords.pg |
| Detail | 03_Register.pg | entfällt: die geplanten Ausfälle mit ihren Fenstern stehen unter Geplante Ausfälle |
| Detail | 04_Basefindings.pg | entfällt: das Referenznetz wird einmal in der Zustandsmatrix bewertet; seine Einzelbefunde stehen in den Ranglisten und Registern |
| Detail | 05_Lines.pg | entfällt: verdichtet in der n-1-Rangliste; je Fall im Register der kritischen Betriebsmittel |
| Detail | 06_Transformers.pg | entfällt: verdichtet in der n-1-Rangliste; je Fall im Register der kritischen Betriebsmittel |
| Detail | 07_Voltagelow.pg | entfällt: verdichtet in der n-1-Rangliste; je Fall im Register der kritischen Betriebsmittel |
| Detail | 08_Voltagehigh.pg | entfällt: verdichtet in der n-1-Rangliste; je Fall im Register der kritischen Betriebsmittel |
| Detail | 09_Classification.pg | entfällt: die Klassen je Betriebsmittel stehen in der n-1-Rangliste und im Register der kritischen Betriebsmittel |
| Detail | 10_Contingencies.pg | Bänder in 21_Registercontingencies.pg |
| Detail | 11_Events.pg | Bänder in 21_Registercontingencies.pg |
| Detail | 12_Episodes.pg | Bänder in 21_Registercontingencies.pg |
| Detail | 13_Qualityregister.pg | Bänder in 23_Registerrecords.pg |
| Detail | 14_Provenance.pg | Bänder in 07_Method.pg, 23_Registerrecords.pg |
| Detail | 15_Method.pg | Bänder in 24_Registermethod.pg |
| Detail | 16_Appendix.pg | entfällt: die am höchsten belasteten Leitungen je Fall stehen in der Rangliste und der Fallübersicht |
| Detail | 17_Appa.pg | entfällt: Leitungen über der Grenze: Rangliste und Intensitätsregister |
| Detail | 18_Appb.pg | entfällt: Transformatoren über der Grenze: Rangliste und Intensitätsregister |
| Detail | 19_Appc.pg | entfällt: Knoten außerhalb des Bandes: Rangliste und Intensitätsregister |
| Haupt | 00_Cover.pg | entfällt: ein Deckblatt für den einen Bericht (Deckblatt des Tabellenberichts) |
| Haupt | 01_Contents.pg | entfällt: Inhaltsverzeichnis aus ScriptedChapters auf der Deckblattseite |
| Haupt | 02_Overall.pg | Bänder in 01_Summary.pg |
| Haupt | 03_Quality.pg | Bänder in 06_Quality.pg, 23_Registerrecords.pg |
| Haupt | 04_Cases.pg | Bänder in 03_Cases.pg |
| Haupt | 05_Casedef.pg | Bänder in 23_Registerrecords.pg |
| Haupt | 06_Reference.pg | entfällt: das Referenznetz wird einmal in der Zustandsmatrix bewertet; seine Einzelbefunde stehen in den Ranglisten und Registern |
| Haupt | 07_Comparison.pg | entfällt: Fallübersicht (Szenariovergleich) und thermische und Spannungssummen enthalten dieselben Kennzahlen je Fall |
| Haupt | 08_Metrics.pg | entfällt: die Fallübersicht (Szenariovergleich) enthält dieselben Kennzahlen je Fall |
| Haupt | 09_Critical.pg | Bänder in 21_Registercontingencies.pg |
| Haupt | 10_Contingency.pg | ? |
| Haupt | 11_Time.pg | Bänder in 05_Contingency.pg, 22_Registertime.pg |
| Haupt | 12_Evidence.pg | entfällt: Ergebnisobjekte und Einstellungen stehen unter Methodik und Nachweis und in den Registern |
| Tabellen | 00_Cover.pg | Bänder in 00_Cover.pg |
| Tabellen | 01_Contents.pg | entfällt: Inhaltsverzeichnis aus ScriptedChapters auf der Deckblattseite |
| Tabellen | 02_Casesummary.pg | Bänder in 03_Cases.pg |
| Tabellen | 03_Histograms.pg | ? |
| Tabellen | 04_Outages.pg | entfällt: die geplanten Ausfälle mit ihren Fenstern stehen unter Geplante Ausfälle |
| Tabellen | 05_Lines.pg | entfällt: Leitungen über der Grenze: Rangliste und Intensitätsregister |
| Tabellen | 06_Transformers.pg | entfällt: Transformatoren über der Grenze: Rangliste und Intensitätsregister |
| Tabellen | 07_Voltages.pg | entfällt: Knoten außerhalb des Bandes: Rangliste und Intensitätsregister |
| Tabellen | 08_Episodes.pg | entfällt: die n-0-Episoden stehen in der Episodenrangliste und ihrem Register |
| Tabellen | 09_Quality.pg | entfällt: die Prüfungen stehen unter Berechnungsqualität und in den Registern |
| Tabellen | 10_Evidence.pg | Bänder in 23_Registerrecords.pg |
| Tabellen | 11_Method.pg | Bänder in 24_Registermethod.pg |
