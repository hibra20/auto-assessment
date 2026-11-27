# Outage Assessment – wie jede Berichtstabelle berechnet und erstellt wird

Outage Assessment veröffentlicht **36 Tabellen** nach Datenvertrag 7.6. Die Berichtsvorlage
`MASTER_GRIDLENS` (Pages in `designer-pages/MASTER_GRIDLENS/`, ein `.dct`-Dictionary und je Seite eine `.pg`-Datei)
liest alle 36. Ein Lauf schreibt die Zeilen einer Tabelle nur, wenn ein gedrucktes Kapitel sie liest (Abschnitt 4);
jede andere Tabelle wird ohne Zeilen angelegt, damit die Vorlage sie immer findet. Dieses Dokument beschreibt Tabelle
für Tabelle, woher jede Zeile kommt, wie jedes Feld berechnet wird und welches
Kapitel es zeigt. Englische Fassung: [../REPORT_TABLES.md](../REPORT_TABLES.md).

Funktionsnamen in `code` stehen in `outage-assessment/main.py`.

---

`TABLE_INFO` in `main.py` enthält die Vertragsversion, die SQL-Sortierung und den Zweck jeder Tabelle.
Der Dictionary-Generator `ui/build_master_gridlens.py` verwendet `DESIGNER_SOURCES` für zusätzliche Abfragen
auf veröffentlichten Tabellen. Felder aus `REQUIRED_FIELDS` haben immer einen Wert. Andere Felder dürfen
`NULL` sein.

| Datenquelle im Designer | SQL-Tabelle | Abfrage |
|---|---|---|
| `ScriptedContingencyEventRegister` | `ScriptedContingencyEvents` | Sortiert nach `case_order`, dann nach `row_order` |
| `ScriptedThermalTotals` | `ScriptedCriterionTotals` | Filtert `criterion_group = 'thermal'` und sortiert nach `case_order` |

Datenvertrag 7.5 ergänzt `ScriptedScopeTotals`, `ScriptedFindingClasses`, `ScriptedCriterionTotals`,
`ScriptedElementRanking`, `ScriptedContingencyElements`, `ScriptedEpisodeRanking` und `ScriptedListCounts`.
Das Deckblatt liest `ScriptedScopeTotals` nach `row_order`. `_scope_totals` erstellt die Tabelle aus
`ScriptedScope`, der Aufschlüsselung nach Fall, Netz, Spannungsebene und Betriebsmittelklasse.
Der frühere Zustandsvergleich `ScriptedStateComparison` ist jetzt Teil von `ScriptedStateMatrix`.
`ScriptedCriterionTotals` enthält die Summen aus den früheren Tabellen `ScriptedIntensityTotals` und
`ScriptedMarginTotals`.

Datenvertrag 7.6 entfernt die 19 Tabellen, die nur die entfallenen 7.3-Vorlagen (`MASTER_OUTAGE_ASSESSMENT`,
`_DETAIL`, `_TABLES`) gelesen haben: `ScriptedAppendixLine`, `ScriptedAppendixTransformer`, `ScriptedAppendixVoltage`, `ScriptedCaseComparison`, `ScriptedCaseCounts`, `ScriptedCaseMetrics`, `ScriptedCaseStatusCounts`, `ScriptedClassificationMatrix`, `ScriptedDetailLines`, `ScriptedDetailTransformers`, `ScriptedDetailVoltageHigh`, `ScriptedDetailVoltageLow`, `ScriptedEpisodes`, `ScriptedPieLines`, `ScriptedPieTransformers`, `ScriptedReferenceFindings`, `ScriptedTimeShare`, `ScriptedTopLinesByCase`, `ScriptedLineLoadingBars`.
Ihre Kennzahlen stehen in `ScriptedCaseSummary`, `ScriptedElementRanking`, `ScriptedEpisodeRanking`,
`ScriptedCriterionTotals` und `ScriptedFindingClasses`.

## 1. Von den Ergebnissen zum Bericht

```mermaid
flowchart LR
    A["Phase 2:<br/>ein Ergebnis je Lauf<br/>(REF und jeder Fall)"] --> B["build_cases_payload:<br/>36 Zeilenlisten"]
    B --> C["validate_payload:<br/>Felder, Typen, Pflichtwerte"]
    C --> D{"unter einem<br/>IntReport?"}
    D -- ja --> E["publish_report:<br/>Reset, CreateTable,<br/>CreateField, SetValue"]
    D -- nein --> F["eigenständiger Lauf:<br/>Tabellen gebaut, nicht veröffentlicht"]
    E --> G["Stimulsoft liest Scripted…"]
```

1. **Phase 2** liefert je Lauf ein Ergebnis: REF und jeder Planungsfall, jedes
   mit seinen Reihen (je Betriebsmittel und Variable), deren Statistik und,
   für einen Fall, dem Vergleich mit REF zu denselben Zeitschritten, dem
   Urteil und der n-1-Statistik.
2. **`build_cases_payload`** macht aus den Ergebnissen und der Anfrage (Fälle,
   Außerbetriebnahmen, Einstellungen) 36 Zeilenlisten.
3. **`validate_payload`** prüft jede Zeile: nur deklarierte Felder (`TABLES`),
   der richtige Typ (Text, Ganzzahl, endliche Zahl), jedes Pflichtfeld
   (`REQUIRED_FIELDS`) gefüllt, genau eine Zeile in `ScriptedReportMeta`. Namen
   und Texte werden vollständig veröffentlicht, nie gekürzt.
4. **`publish_report`** (nur unter einem `IntReport`): genau ein `Reset()`,
   dann je Tabelle `CreateTable(name)` mit dem Namen **ohne** das Präfix
   `Scripted` (PowerFactory ergänzt es), `CreateField` je Feld und `SetValue`
   je gefüllter Zelle. Jede Zeile wird veröffentlicht: keine Tabelle, kein
   Register und keine Liste der n-1-Einzelbefunde wird gekürzt.

Der Publisher schreibt die im Datenvertrag deklarierten Felder. `UNPUBLISHED_FIELDS` führt die intern
verwendeten Werte auf. Ungenutzte Fall-Slots einer Matrixzeile bleiben leer.

---

## 2. Begriffe aller Tabellen

| Begriff | Bedeutung |
|---|---|
| **REF** | der Referenzlauf: R0 (keine Außerbetriebnahme) oder Rfix (nur die festen) |
| **Fall** | ein Planungsfall; *gerechnete* Fälle sind die, deren QDS konvergiert ist |
| **Reihe** | ein Betriebsmittel mit einer Variable über die Zeit: Leitungen und Transformatoren `c:loading`/`m:loading` in %, Knoten `m:u`/`m:u1` in p.u. |
| **Statistik** | je Reihe über den **ganzen** Zeitraum: Minimum, Maximum, Mittelwert und Zeitpunkt von Minimum und Maximum |
| **kritisch** | Auslastung echt über der Grenze (*Maximum loading for n-0*, Leitungen und Transformatoren getrennt), Spannung echt außerhalb des Bands |
| **zeitgleicher Datensatz** | ein Betriebsmittel eines Falls neben demselben in REF, verglichen zu denselben Zeitschritten in den Fenstern und überall, wo sie abweichen (`compare_case`); trägt Schrittstatus, zeitgleiches Delta und verursachte Stunden |
| **Schrittstatus** | `NEW`, `WORSENED`, `PRE-EXISTING`, `IMPROVED`, `RESOLVED`, `EXCEEDED`, `DE-ENERGISED`, `OUT OF SERVICE`, `OK`; ein Betriebsmittel erhält den schwersten |
| **Urteil** | je Fall eines der Urteile aus Abschnitt 2.1, einmal je Fall bestimmt und von jeder Tabelle genutzt |
| **violation** | 1 (rot): vom Fall verursacht (`OVERLOAD`, `VOLTAGE BAND`, beides); 2 (gelb): Aufmerksamkeit (`NO ADDITIONAL VIOLATION`, `DE-ENERGISED NODES`, `INCOMPLETE COVERAGE`); 0: nichts |
| **Berichtsfilter** | nur Betriebsmittel der gewählten Netze werden zu Reihen; jede Tabelle sieht nur sie |
| **Ebene** | `n-0` (QDS), `n-1` (Contingency Analysis der Referenz), `(n-1)'` (Contingency Analysis des Falls) |
| **Zelle** (n-1) | Studienzeitpunkt × Fehlerfall × überwachtes Element × Kriterium |

### 2.1 Urteil eines Falls (`assess_case`), in dieser Reihenfolge

1. eine verursachte Überlastung (`NEW`, `WORSENED` oder `EXCEEDED` einer
   Leitung oder eines Transformators) und eine verursachte
   Spannungsverletzung → `OVERLOAD + VOLTAGE BAND`;
2. nur eine verursachte Überlastung → `OVERLOAD`; nur eine verursachte
   Spannungsverletzung → `VOLTAGE BAND`;
3. ein vom Fall spannungslos geschalteter Knoten → `DE-ENERGISED NODES`;
4. die Außerbetriebnahmezeit ist nicht vollständig durch Ergebniszeilen
   abgedeckt (< 99,9 %) → `INCOMPLETE COVERAGE`;
5. eine Verletzung, die es schon in REF gibt (`PRE-EXISTING`, `IMPROVED`) →
   `NO ADDITIONAL VIOLATION`;
6. sonst → `NO LIMIT EXCEEDED`.

Ein Fall ohne Ergebniszeile in seinen Fenstern erhält `NO RESULT DATA IN
WINDOW`; ein Fall, der nicht gerechnet werden konnte, erhält `NOT EVALUATED`
oder `NOT SIMULATED` mit Grund. Fehlende oder unvollständige Ergebnisse führen
nie zu `NO LIMIT EXCEEDED`.

### 2.2 Matrixtabellen

Matrixtabellen stellen REF und mehrere Fälle nebeneinander. Jede Zeile
wiederholt die Blocknummer (`block`: Fälle 1–6, 7–12, …), die Zahl der
Fallspalten ihres Blocks (`col_count`), die Fallnamen (`case_a_name` …
`case_f_name`) und ihre Texte (`case_a_text` … `case_f_text`). Der Bericht hat
je Spaltenzahl ein Band-Paar, sodass ein Block nur seine eigenen Spalten zeigt.

### 2.3 Diagrammtabelle im Breitformat

`ScriptedTimeCriticality` zeichnet Reference und die Fälle mit festen Farben:
Slot `ref` ist Reference (grau), Slots `a`–`f` die Fälle (`series_ref_name`,
`series_a_name` …, `value_ref`, `value_a` …). Jedes Diagramm liest seine
eigene Tabelle und wird nie über eine Datenrelation gefiltert, weil die
PowerFactory-Berichtsengine Relationen auf Diagramme nicht anwendet.

---

## 3. Die Tabellen

### 3.1 `ScriptedReportMeta` – Titelseite, Kopf, Aussagen

**Kapitel:** Titelseite, Inhaltsverzeichnis, Kopf- und Fußzeile jeder Seite.
**Zeilen:** genau eine.

| Feld | Berechnung |
|---|---|
| `run_id` | Stempel der Ergebnisobjekte, die der Lauf behält oder neu auswertet (`OA_<Stempel>_…`); in jeder Kopfzeile |
| `study_name` | Name des aktiven Study Case |
| `model_name` | Name des Projekts |
| `model_version` | `PowerFactory 2026` |
| `simulation_start`, `simulation_end` | erste und letzte Zeitbeschriftung des ersten konvergierten Laufs |
| `simulation_time_step` | Abstand der ersten beiden Zeitschritte, z. B. `1 h` |
| `generation_date`, `generated_by` | Ortszeit des Laufs, Windows-Benutzer |
| `run_mode` | `REFERENCE + PLANNING CASES`, `PLANNING CASES ONLY`, `REFERENCE ONLY - NO PLANNING CASE TO CALCULATE` oder `NO CALCULATION - NO PLANNING CASE TO CALCULATE` |
| `template_name`, `template_version`, `data_contract_version` | Konstanten des Skripts |
| `result_name` | die erhaltenen Ergebnisobjekte des Laufs |
| `assessment_scope` | Zahl der Planungsfälle, Art der REF, Berichtsfilter |
| `assessment_status` | `PRE-ASSESSMENT - NOT AN OPERATIONAL RELEASE` |
| `case_source_text` | woher die Fälle kommen (Fallmanager, gespeicherte Konfiguration, je Außerbetriebnahme) |
| `reference_text` | R0 oder Rfix mit den festen Außerbetriebnahmen |
| `qds_mode_text` | die Zeitbasis: vollständiger ComStatsim-Zeitraum mit seinem Zeitschritt |
| `coverage_statement` | Aussage A (Wirkung der Außerbetriebnahmen) und Aussage B (absoluter Netzzustand, nur REF) |
| `contingency_text` | verwendete Contingency Analysis und Fehlerfälle im Umfang, oder warum n-1 nicht gerechnet wurde |
| `overall_text` | die Gesamtaussage des Laufs |
| `critical_note`, `events_note` | „x von y gezeigt“ der Listen kritischer Betriebsmittel und Befunde |
| `empty_tables` | die Tabellen ohne Zeilen; die Berichte zeigen dafür einen Hinweis |

### 3.2 `ScriptedModelQuality` – Qualitätsprüfungen

**Calculation Quality, Technical Registers.**
**Zeilen:** eine je Prüfung, in dieser Reihenfolge (`_model_quality`):

| Prüfung (`check_id`) | Statusregel |
|---|---|
| `planned_outages` | PASS, wenn mindestens eine Außerbetriebnahme einem Fall zugeordnet ist; Meldung: gefunden, zugeordnet, nicht gerechnet |
| `cases` | PASS, wenn jeder Lauf konvergiert ist und Reihen hat |
| `case_<id>` | FAIL je Lauf, der nicht konvergiert ist |
| `case_configuration` | WARNING, wenn ein Fall nicht bereit ist |
| `request_warning_<n>`, `case_warning_<id>` | Warnungen aus der Fallkonfiguration |
| `coverage` | WARNING, wenn ein Fall weniger als 99,9 % seiner Außerbetriebnahmezeit abdeckt |
| `outside_window` | WARNING, wenn ein Fall außerhalb seiner Fenster von REF abweicht |
| `series_line`, `series_transformer`, `series_voltage` | bewertete und kritische Betriebsmittel je Art |
| `voltage_data` | INFO: ausgelassene DC-Knoten und Knoten ohne Spannung |
| `deenergized` | WARNING: von einem Fall spannungslos geschaltete Knoten |
| `time_variation` | WARNING, wenn jede Reihe konstant ist (Profile fehlen) |
| `reference_comparison` | PASS, wenn eine konvergierte REF vorliegt |
| `qds_mode` | INFO: vollständiger ComStatsim-Zeitraum |
| `security_scope` | WARNING: was der Bericht nicht belegt (n-1-Sicherheit, Schutz, …) |
| `limit_loading`, `limit_voltage` | INFO: die verwendeten Grenzen |
| `network_scope` | INFO: Berichtsfilter und Umfang der Fehlerfälle |
| `settings` | INFO, oder WARNING, wenn Einstellungen von den Outage Assessment-Standards abweichen |
| `outages_<case>` | hat jede Außerbetriebnahme gewirkt (`APPLIED`, `EFFECT SEEN`, `NO EFFECT`, `NOT CHECKABLE`) |
| `outages_after_<case>` | eine Außerbetriebnahme, die nach ihrem Fenster weiterwirkt |
| `n1_<case>` | (n-1)' gegen n-1: Zählungen je Status; FAIL, wenn der Fall `NEW` oder `WORSENED` verursacht, WARNING, wenn Ergebnisse fehlen |

`affected_element` nennt den betroffenen Fall oder das Betriebsmittel, sonst `-`.

### 3.3 `ScriptedCases` – gerechnete Fälle und Außerbetriebnahmen

**Technical Registers.** **Zeilen:** REF (`case_order` 0), dann jeder Planungsfall in
der Reihenfolge der Konfiguration, dann jede Außerbetriebnahme außerhalb des
simulierten Zeitraums (`case_id` `N/A`) (`_case_rows`).

| Feld | REF | Planungsfall |
|---|---|---|
| `case_id`, `case_name` | `REF`, `Reference` | ID und Name des Falls |
| `is_reference` | 1 | 0 |
| `simulation_status` | Status des Laufs | Status des Laufs, oder des Falls, wenn er nicht gerechnet wurde |
| `period_text` | erste bis letzte Zeitbeschriftung | vom frühesten Beginn bis zum spätesten Ende seiner Fenster |
| `priority` | 0 | höchste Priorität seiner Außerbetriebnahmen |
| `equipment_name` | `No planned outage` oder die festen | die geschalteten Betriebsmittel seiner Außerbetriebnahmen |
| `assessment` | `BASELINE` | das Urteil, oder `NOT SIMULATED` / `NOT EVALUATED` mit Grund |
| `assessment_detail` | maximale Leitungsauslastung und Spannungsbereich von REF | die Sätze hinter dem Urteil: maximale Auslastung mit Betriebsmittel, Zeit und REF-Wert, größter zeitgleicher Anstieg, Zahl der Überlastungen, Spannungsbereich, spannungslose Knoten, verursachte Stunden, Spill-over, Abdeckung |
| `violation` | 0 | 0, 1 oder 2 aus dem Urteil |
| `case_description`, `outage_names` | | Beschreibung und Außerbetriebnahmen des Falls |
| `states_text`, `windows_text` | | Netzzustände (aktive Menge zwischen Fenstergrenzen) und Fenster |
| `coverage_text` | `full period` | durch Ergebniszeilen abgedeckter Anteil der Außerbetriebnahmezeit |
| `provenance_text` | `CALCULATED` | `CALCULATED`, `REUSED (…)` oder `NOT CALCULATED` |

### 3.5 `ScriptedKpis` – Kennzahlen

**Executive Summary.** **Zeilen:** eine (keine, wenn keine
Leitung bewertet wurde).

- `highest_text`: das höchste Leitungsmaximum aller Zeilen aus 3.4 mit seiner
  Leitung; `highest_violation` 1, wenn es die Leitungsgrenze überschreitet.
- `delta_text`: der größte zeitgleiche Anstieg aller Fälle über der
  Änderungstoleranz (*n-0 change tolerance, loading*), mit dem Fall; sonst
  `no increase`.

### 3.10 `ScriptedCalculationRuns` – Rechennachweis

**Technical Registers.** **Zeilen:** jeder Lauf (REF und jeder Fall), dann
jeder Planungsfall, der nicht gerechnet wurde (`_calculation_runs`).

| Feld | Berechnung |
|---|---|
| `run_kind` | `REFERENCE`, `CASE`, `… (reused)` oder `NOT RUN` |
| `reference_text` | bei REF R0/Rfix, bei einem Fall `REF` |
| `period_text`, `time_steps` | erste bis letzte Zeitbeschriftung, Zahl der Zeitschritte |
| `elapsed_text` | QDS-Zeit in s; `-` für einen wiederverwendeten Lauf, `0.0 s` für einen aus seinem Ergebnisobjekt neu ausgewerteten Lauf |
| `status`, `provenance_text` | Status des Laufs; `CALCULATED`, `REUSED` oder `NOT CALCULATED` |
| `result_object` | das erhaltene Ergebnisobjekt `OA_<Stempel>_<Fall>` |
| `note` | was angewendet wurde (`iopt_maint=1; active: …`) oder dass der Lauf neu ausgewertet wurde |

### 3.14–3.34 Statistik je Ebene, Betriebsmittel, Fehlerfall und Zeit

Gebaut von `_reporting_tables` aus der Statistik, die jeder ausgewertete Fall
trägt (`evaluate_n1_case`: `statistics` = `compare_scenario` von (n-1)' gegen
n-1, oder von n-1 mit sich selbst, wenn nur n-1 gerechnet wurde;
`reference_statistics` = `level_statistics` der n-1-Referenz), jeweils über
die Studienzeitpunkte in den Fenstern der Außerbetriebnahmen des Falls. Die
n-0-Zeilen kommen aus den QDS-Ergebnissen. Jede Zählung stammt aus der
vollständigen Statistik vor jeder Anzeigegrenze. Betriebsmittel zählen
einzeln.

| # | Tabelle | Kapitel (MASTER_GRIDLENS) | Zeilen | Gebaut von | Regel |
|---|---|---|---|---|---|
| 3.14 | `ScriptedCaseStatistics` | Contingency Assessment | je Fall und Ebene (n-0, n-1, (n-1)') | `_case_statistics` | kritische Leitungen/Transformatoren/Knoten, einzelne NEW/WORSENED-Betriebsmittel, Befunde je Status, kritische Fehlerfälle und Studienzeitpunkte, Episoden, Vollständigkeit; `assessment` für (n-1)': NEW OR WORSENED FINDINGS, INCOMPLETE COVERAGE, NO ADDITIONAL VIOLATION oder NO LIMIT EXCEEDED |
| 3.16 | `ScriptedCoverage` | Calculation Quality | je Fall und Ebene | `_coverage` | drei Achsen: angefragte/gerechnete Studienzeitpunkte, definierte/anwendbare Fehlerfälle, geforderte/ausgewertete Zellen und die Zellen je Qualitätsstatus |
| 3.17 | `ScriptedScope` | Technical Registers | je Fall, Ebene, Netz, Spannungsebene, Klasse | `_scope` | überwachte, kritische und nicht vollständig auswertbare Betriebsmittel |
| 3.18 | `ScriptedOutageWindows` | Planned Outages | je Außerbetriebnahme jedes Falls | `_outage_windows` | PowerFactory-Pfad, Betriebsmittel, Beginn, Ende; Diagramm: `start_hours` (unsichtbarer Balken bis zum Beginn) und `duration_hours` (das Fenster), Stunden ab dem ersten Beginn |
| 3.20–3.22 | `ScriptedCriticalLines`, `…Transformers`, `…Nodes` | Technical Registers | bis zu 20 / 15 / 20 auffällige Betriebsmittel, kritischste zuerst | `_critical_elements` | n-1-Referenz-Extrem mit Grenze, absolutes (n-1)'-Extrem je Fall mit Zählern N/W/P/I/R/Q; „x von y gezeigt“ in `critical_note` |
| 3.28 | `ScriptedContingencyRegister` | Technical Registers | je Fall und Fehlerfall mit Befund oder Qualitätsstatus | `_contingency_register` | geprüfte, nicht anwendbare, gescheiterte und fehlende Studienzeitpunkte; betroffene Betriebsmittel, kritische Zeiten, schwerster Befund |
| 3.29 | `ScriptedContingencyRanking` | Contingency Assessment | Top 10 Fehlerfälle | `_contingency_register` | kritische Befunde über alle (n-1)'-Fälle |
| 3.30 | `ScriptedContingencyEvents` | Technical Registers | die priorisierte Auswahl je Fall (bis 500) | `_contingency_events` | vollständiger Vergleichsschlüssel, n-1- und (n-1)'-Wert, Grenze, Verletzung, zeitgleiche Änderung, Status; `events_note` nennt „x von y“ |
| 3.31 | `ScriptedContingencyEpisodes` | Technical Registers | jede kritische Episode | `_episodes` | erster und letzter geprüfter Studienzeitpunkt, Punkte, Spitze |
| 3.32 | `ScriptedQualityRegister` | Technical Registers | je Fall, Qualitätsstatus, Ursache und Fehlerfall | `_quality_register` | Bereich der Studienzeitpunkte und Zellen; als Ganzes nicht ausgewertete Fälle |
| 3.33 | `ScriptedTimeCriticality`, `ScriptedTimeMatrix` | Time Criticality | je Studienzeitpunkt | `_time_criticality` | mit n-1: einzelne kritische Betriebsmittel in n-1 und in (n-1)' über alle Fälle (zwei Reihen), je Fall E = kritische Betriebsmittel, C = kritische Fehlerfälle. Ohne n-1: Reference und alle Fälle je QDS-Zeitschritt (das Diagramm nimmt die größte Zahl seit dem vorigen Plotpunkt); die Tabelle nennt die Schritte, in denen ein Fall andere kritische Betriebsmittel hat als Reference |
| 3.34 | `ScriptedAssessmentSettings`, `ScriptedResultProvenance` | Methodology and Evidence, Technical Registers | je Einstellung; je Ergebnisobjekt | `_assessment_settings`, `_result_provenance` | Wert, Einheit, Herkunft, Status; Objektname und PowerFactory-Pfad, soweit bekannt |

**Keine Kürzungen.** Jede Tabelle enthält jede Zeile: die Register, die
Episoden und jedes kritische Betriebsmittel (`main_rank` markiert nur die obersten
Zeilen, die der Entscheidungsbericht druckt). Jeder Planungsfall behält seine Zeilen,
auch wenn seine QDS oder sein n-1 gescheitert ist; `ScriptedQualityRegister`
enthält auch NOT APPLICABLE je Fehlerfall.

### 3.35 `ScriptedCaseSummary` – Fallübersicht

Eine Zeile je Fall, Referenz zuerst (`case_order` 0), dann jeder Planungsfall in der Reihenfolge des
Fallmanagers, auch nicht gerechnete (`_case_summary`). Jede Aussage zu einem Fall steht nur hier: Urteil
(`assess_case`) und, wenn nicht bewertet, der Grund; höchste Auslastung mit Element, Location und Zeit; größter
zeitgleicher Anstieg gegenüber REF mit Element und Zeit (`-`, wenn er innerhalb der n-0-Änderungstoleranz liegt);
Differenz der Maxima; Leitungen, Trafos und Knoten über der Grenze als `new`, `exceeded` (kein REF-Wert),
`worsened`, `pre-existing`, `de-energised`; verursachte Verletzungsdauer; Spannungsband; Abdeckung der
Außerbetriebnahmezeit. Referenz: Urteil BASELINE, eigene Verletzungen als `exceeded`.

### 3.38 Tabellen für MASTER_GRIDLENS

`_master_tables` erstellt diese Tabellen aus den Bewertungsergebnissen. Sie enthalten formatierte Berichtstexte,
Sortierschlüssel und Zahlen für Diagramme und andere Auswertungen.

| Tabelle | Zeilen | Felder (Typ) und Bedeutung |
|---|---|---|
| `ScriptedPageHeader` | genau eine | `study_name`, `model_name`, `run_id` (Kopfzeile), `log_run_id` (Protokollordner), `publisher_version`, `template_version`, `data_contract_version` (Fußzeile), `report_profile`, `included_chapters` (Kapitel-IDs für die Seitenereignisse) |
| `ScriptedChapters` | je Kapitel eine, in Berichtsreihenfolge | `chapter_order`, `chapter_id`, `number_text` (Nummer unter den gedruckten Kapiteln), `title`, `profile_text`, `included` („1“/„0“) |
| `ScriptedStateMatrix` | je Planungsfall eine | `case_order`, `case_name`, Status und Text je Zustand in `ref_*`, `scenario_*`, `nminus_*` und `prime_*`. `outage_change_text` und `contingency_change_text` beschreiben die horizontalen Vergleiche (n-0 -> n-0' je Betriebsmittel, n-1 -> (n-1)' je Befund), `reference_vertical_text` und `scenario_vertical_text` die vertikalen (n-0 -> n-1, n-0' -> (n-1)', oder „not comparable: …“), `verdict_text` die relativen Urteile, `technical_verdict` das technische Gesamturteil (NOT ADMISSIBLE, NOT CONCLUSIVE, CONDITIONALLY ADMISSIBLE, TECHNICALLY ADMISSIBLE; `technical_verdict`, Regeln `VERDICT_RULES_VERSION`), `verdict_reasons` jeden negativen, offenen und bedingten Punkt, `assessed_states` die bewerteten Zustände. |
| `ScriptedIntensity` | je Fall jedes Element über seinem Grenzwert in REF oder im Fall | `criterion` (loading, voltage low, voltage high), `ref_text`, `case_text` (PP·h bzw. p.u.·h, „0“ ohne Verletzung, „-“ ohne Ergebnis), `delta_text` (Fall − REF), `hours_text` (Stunden über dem Grenzwert im Fall), `violation` (1 Fall höher als REF, 2 gleich oder kleiner, aber vorhanden) |
| `ScriptedMargins` | je Fall jede Reserve ab der Warnschwelle (Auslastung) oder näher als 0,02 p.u. am Band, in REF oder im Fall | `criterion` (thermal, voltage low, voltage high), `ref_text`, `case_text` (%-Punkte bzw. p.u., negativ = jenseits der Grenze), `change_text` (Differenz der Minima, nicht zum selben Zeitschritt), `time_text` (Zeit der kleinsten Reserve im Fall), `status` (NEGATIVE, REDUCED, LOW), `violation` |
| `ScriptedOutageEffects` | je Fall und Außerbetriebnahme | `window_text`, `status` (APPLIED, EFFECT SEEN, NO EFFECT, NOT CHECKABLE), `evidence` (ausdrücklich indirekt: Auslastung der Komponenten, kein Schaltzustand), `after_text` (Nachwirkung nach dem Fenster), `violation` |
| `ScriptedPerformance` | je Messgröße eine | `section`, `item`, `value_text`, `note` (gemessen, gezählt oder „not measured“; keine Schätzung) |
| `ScriptedScopeTotals` | je Bewertungsebene und Betriebsmittelklasse eine | `row_order`, `level`, `element_class`, `monitored` (größte Anzahl über die Läufe), `grids_text`, `critical_text` (REF und kritischster Fall, sofern vorhanden), `incomplete` (größte Anzahl über die Läufe) |
| `ScriptedFindingClasses` | je Befund- oder Qualitätsklasse eine | `class_order`, `area`, `finding_class`, `count_text`, `cases_text`, `read_in`, `violation` |
| `ScriptedCriterionTotals` | je berechnetem Fall und Kriteriengruppe eine | `group_order`, `case_order`, `criterion_group`, `case_name`, `elements_text`, `intensity_ref`, `intensity_case`, `intensity_text`, `margin_text`, `newly_negative`, `violation` |
| `ScriptedElementRanking` | je n-0-Betriebsmittel jenseits des Grenzwerts eine | `group_order`, `criterion_group`, `rank`, `shown`, `element_name`, `element_type`, `location_text`, `status`, `cases_text`, `worst_case`, `peak_text`, `hours_text`, `intensity_text`, `ref_text`, `violation` |
| `ScriptedContingencyElements` | je Betriebsmittel und Kriterium mit n-1-Befund eine | Rangliste mit betroffenen Fällen, stärkster Grenzverletzung und Referenzergebnis |
| `ScriptedEpisodeRanking` | je n-0-Episode eine | Rangliste mit Fall, Betriebsmittel, Kriterium, Zeitraum, Dauer, Spitze, Änderung und Status |
| `ScriptedListCounts` | je Liste mit Anzahlzeile eine | `list_id`, `shown`, `total`, `text` |

---

## 4. Kapitel und ihre Tabellen

Jedes Kapitel von `MASTER_GRIDLENS` liest die folgenden Tabellen (`CHAPTER_TABLES` in `main.py`; ein Test prüft die
Zuordnung gegen die Pages). `ScriptedReportMeta`, `ScriptedPageHeader` und `ScriptedChapters` liest jede Seite.
Deckblatt und Zusammenfassung werden immer gedruckt; jedes andere Kapitel des Entscheidungsberichts lässt sich im
Fallmanager abwählen (*Settings → Report and run → Chapters of the decision report*), die technischen Register
druckt nur das Profil detailed. Ein abgewähltes Kapitel hat keine Seite, kein Band und keinen Eintrag im
Inhaltsverzeichnis, und eine Tabelle, die kein gedrucktes Kapitel liest, wird ohne Zeilen geschrieben:
Veröffentlichung und PDF werden schneller, Berechnung und Bewertung bleiben gleich. `report_manifest.json` des
Laufs nennt die gedruckten Kapitel und je Tabelle die gebauten und die geschriebenen Zeilen.

| Kapitel | Gedruckt | Tabellen |
|---|---|---|
| Cover and Scope | immer | `ScriptedScopeTotals` |
| Executive Summary | immer | `ScriptedFindingClasses`, `ScriptedKpis` |
| Network State Matrix | wenn gewählt | `ScriptedStateMatrix` |
| Planned Outages | wenn gewählt | `ScriptedOutageWindows` |
| Scenario Comparison | wenn gewählt | `ScriptedCaseSummary` |
| Thermal Assessment | wenn gewählt | `ScriptedCriterionTotals`, `ScriptedElementRanking`, `ScriptedListCounts` |
| Voltage Assessment | wenn gewählt | `ScriptedCriterionTotals`, `ScriptedElementRanking`, `ScriptedListCounts` |
| Contingency Assessment | wenn gewählt | `ScriptedCaseStatistics`, `ScriptedContingencyElements`, `ScriptedContingencyRanking`, `ScriptedListCounts` |
| Time Criticality | wenn gewählt | `ScriptedEpisodeRanking`, `ScriptedListCounts`, `ScriptedTimeCriticality` |
| Outage Effectiveness | wenn gewählt | `ScriptedOutageEffects` |
| Calculation Quality | wenn gewählt | `ScriptedCoverage`, `ScriptedListCounts`, `ScriptedModelQuality` |
| Methodology and Evidence | wenn gewählt | `ScriptedAssessmentSettings`, `ScriptedListCounts`, `ScriptedPerformance`, `ScriptedResultProvenance` |
| Technical Registers | Profil detailed | `ScriptedAssessmentSettings`, `ScriptedCalculationRuns`, `ScriptedCases`, `ScriptedContingencyElements`, `ScriptedContingencyEpisodes`, `ScriptedContingencyEvents`, `ScriptedContingencyRegister`, `ScriptedCriticalLines`, `ScriptedCriticalNodes`, `ScriptedCriticalTransformers`, `ScriptedElementRanking`, `ScriptedEpisodeRanking`, `ScriptedIntensity`, `ScriptedMargins`, `ScriptedModelQuality`, `ScriptedQualityRegister`, `ScriptedScope`, `ScriptedTimeMatrix` |
## 5. Einen Bericht im Stimulsoft-Designer zusammensetzen

Zuerst das `.dct`-Dictionary öffnen, dann die `.pg`-Seiten
in Dateireihenfolge (`00_Cover.pg`, `01_Contents.pg`, …) mit *Open Page*. Die
Berichtskultur ist `en-US`; Zahlen haben ihr eigenes Format, das
Dezimaltrennzeichen hängt also nicht von den Windows-Einstellungen ab.
