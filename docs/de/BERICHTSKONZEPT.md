# MASTER_GRIDLENS – die Berichtsvorlage

MASTER_GRIDLENS (`designer-pages/MASTER_GRIDLENS/`) ist die eine Berichtsvorlage von Outage Assessment; sie hat
Haupt-, Detail- und Tabellenbericht der Vorlagenversion 7.3 abgelöst, die entfallen sind. Das Berichtsprofil
entscheidet, ob die technischen Register gedruckt werden, die Kapitelauswahl, welche Kapitel des
Entscheidungsberichts gedruckt werden. Berechnung und Bewertung sind bei jeder Wahl gleich.

Woher jede Seite kommt: [BERICHTSSEITEN.md](BERICHTSSEITEN.md); die Felder
jeder Seite: [Seiteninventar](DESIGNER_INVENTAR.md). Englische Fassung:
[../REPORT_CONCEPT.md](../REPORT_CONCEPT.md).

## 1. Aufbau und Pflege

| Teil | Wo |
|---|---|
| Pages (`.pg`) und Dictionary (`.dct`) | `designer-pages/MASTER_GRIDLENS/` |
| Kapitel, Profile, Kapitelauswahl, Tabellen je Kapitel | `REPORT_CHAPTERS`, `MANDATORY_CHAPTERS`, `REPORT_PROFILE_CHOICES`, `CHAPTER_TABLES` in `main.py`/`main_qt.py` |
| Datenvertrag 7.7 | `TABLES`, `TABLE_INFO`, `DESIGNER_SOURCES` in `main.py` |
| Seiten bauen | `ui/build_master_gridlens.py` (Seitenplan, Bausteine, Bandbibliothek, Kapitelfilter) |
| Bausteine und Bandbibliothek | `designer/components/` (Rahmen, Titel, Tabellen, Diagramme), `designer/bands/` (aus den 7.3-Berichten übernommene Bänder) |
| Prüfungen gegen den Datenvertrag | `tests/test_master_gridlens.py`, `tests/test_master_tables.py`, `tests/test_report_contract.py` |
| Lokales Rendern (Stimulsoft 2025.3.5, Kompiliermodus) | `python3 ui/build_master_gridlens.py --render DIR [--profile detailed] [--payload large] [--chapters matrix,thermal]` |

Der Rahmen jeder Seite und jedes neue Kapitel entstehen aus den Bausteinen in `designer/components/`; die aus den
entfallenen 7.3-Berichten übernommenen Bänder liegen in der Bandbibliothek `designer/bands/<Bericht>/<frühere
Seite>.xml`, je früherer Seite eine Datei mit nur den Bändern, die MASTER_GRIDLENS verwendet. Eine Layoutänderung
geschieht im Baustein, in der Bandbibliothek oder im Generator; `--check` nennt abweichende Dateien. Eine im
Designer geänderte und gespeicherte Seite wird nicht überschrieben: Der Generator nennt sie und hält an;
`--adopt <Seite>` übernimmt sie als führende Quelle nach `designer/pages/`.

Einrichten im Designer: zuerst `MASTER_GRIDLENS.dct`, dann jede `.pg` in
Dateireihenfolge (*Open Page*), Berichtskultur en-US, Berichtseigenschaft
**NumberOfPass = DoublePass** (Seitenzahlen im Inhaltsverzeichnis).

## 2. Kapitel, Profile und Kapitelauswahl

| Nr. | Kapitel | Gedruckt | Seitendatei |
|---|---|---|---|
| 1 | Cover and Scope | immer | `00_Cover.pg` |
| 2 | Executive Summary | immer | `01_Summary.pg` |
| 3 | Network State Matrix | wenn gewählt | `02_Matrix.pg` |
| 4 | Planned Outages | wenn gewählt | `03_Cases.pg` |
| 5 | Scenario Comparison | wenn gewählt | `03_Cases.pg` |
| 6 | Thermal Assessment | wenn gewählt | `04_Assessment.pg` |
| 7 | Voltage Assessment | wenn gewählt | `04_Assessment.pg` |
| 8 | Contingency Assessment | wenn gewählt | `05_Contingency.pg` |
| 9 | Time Criticality | wenn gewählt | `05_Contingency.pg` |
| 10 | Outage Effectiveness | wenn gewählt | `06_Quality.pg` |
| 11 | Calculation Quality | wenn gewählt | `06_Quality.pg` |
| 12 | Methodology and Evidence | wenn gewählt | `07_Method.pg` |
| 13 | Grid Assessment | mit der Einstellung *Grid assessment in the report* | `08_Grids.pg` |
| 14 | Technical Registers | Profil detailed | `20_Registerelements.pg` |

- **Profil compact** (Standard): die gewählten Kapitel des Entscheidungsberichts, Ranglisten statt vollständiger
  Listen.
- **Profil detailed**: zusätzlich die technischen Register mit jeder Zeile jeder Liste.
- **Kapitelauswahl** (*Settings → Report and run → Chapters of the decision report*, Checkboxen im Qt- und im
  tkinter-Fallmanager, Schaltflächen *Every chapter* und *Summary only*): Jedes Kapitel außer Deckblatt und
  Zusammenfassung lässt sich abwählen. Die Zusammenfassung druckt immer das Urteil, jede Klasse negativer Befunde
  und jede Qualitätseinschränkung; steht eine Klasse in einem abgewählten Kapitel, sagt sie „(not printed)“. Ein
  abgewähltes Kapitel verbirgt also nie einen Befund.

Ein abgewähltes Kapitel kostet im Bericht nichts: Seine Seiten werden übersprungen, seine Bänder gefiltert, es hat
keinen Eintrag und keine Nummer im Inhaltsverzeichnis, und die Tabellen, die nur es liest, werden ohne Zeilen
geschrieben (`CHAPTER_TABLES`). Im Profil compact gilt das auch für die Registertabellen (einzelne n-1-Befunde,
kritische Betriebsmittel je Fall, Zeitmatrix …), die mit Abstand größten Tabellen. Ein anderes Profil oder eine
andere Kapitelauswahl braucht keine neue Rechnung: den erhaltenen Lauf neu auswerten (*Evaluate kept run*) und
veröffentlichen. Einstellungen, Qualitätsregister, `report_manifest.json` (gedruckte Kapitel, je Tabelle gebaute und
geschriebene Zeilen) und das Laufprotokoll nennen die Wahl.

- **Verteilungsdiagramme** (*Settings → Charts and grids*): Thermal und Voltage Assessment drucken je ein Histogramm
  und seine kumulative Dauerkurve für REF und die Fälle, Vollbereich und/oder Verletzungsbereich, nebeneinander oder
  untereinander. Jedes Diagrammband gibt es je Anordnung und Block von sechs Fällen einmal; sein Filter liest
  `ScriptedPageHeader.report_options` (`thermal_full_pair_a`, `voltage_low_cum_alone_b` …), das der Publisher aus den
  Einstellungen und der Zahl der Fälle füllt (`distribution_options`).
- **Grid Assessment**: nur mit der Einstellung gedruckt; `report_options` enthält dann `grid_overview` und/oder
  `grid_single`.

Funktionsweise: Jedes Datenband eines abwählbaren Kapitels hat den Filter
`ScriptedPageHeader.included_chapters.Contains(",<id>,")` (ein Kopfband druckt nur mit den Zeilen seines
Datenbands); eine Seitendatei, deren Kapitel sich alle abwählen lassen, hat das Seitenereignis
`((Stimulsoft.Report.Components.StiPage)sender).Skip = !(<dieselbe Prüfung für jedes ihrer Kapitel>)`.
Das Ereignis verwendet seinen Absender, weil Open Page importierte Seiten umbenennen kann. Das erste Band jedes Kapitels ruft
`AddAnchor("<id>")` auf; das Inhaltsverzeichnis liest `ScriptedChapters` (nur `included == "1"`), verlinkt auf das
Lesezeichen des Kapiteltitels und nennt die Seite mit `GetAnchorPageNumber(chapter_id)`.

### Umfang

Synthetische Testnetze, lokal mit der Stimulsoft-Engine 2025.3.5 gerendert (`--render`); das PDF in PowerFactory
ist noch nicht gemessen:

| Testnetz (`--payload`) | Fälle | Profil | Kapitel | Blätter | Geschriebene Zeilen | Lokaler Lauf |
|---|---|---|---|---|---|---|
| single | 1 | compact | alle | 11 | 329 | 6,6 s |
| single | 1 | detailed | alle | 229 | 9.626 | 7,8 s |
| standard | 6 | compact | alle | 14 | 408 | 9,1 s |
| standard | 6 | compact | Matrix, Thermik, Qualität | 7 | 113 | 9,1 s |
| standard | 6 | compact | nur Deckblatt und Zusammenfassung | 4 | 44 | 9,0 s |
| standard | 6 | detailed | alle | 1189 | 52.616 | 17,2 s |
| large | 20 | compact | alle | 23 | 616 | 18,8 s |
| large | 20 | compact | Matrix, Szenarien, Thermik, Spannung | 12 | 155 | 18,6 s |
| large | 20 | detailed | alle | 4023 | 180.513 | 43,4 s |

*Geschriebene Zeilen* sind die Zeilen, die ein Lauf in das IntReport schreibt (in PowerFactory ein `SetValue` je gefüllter Zelle); *lokaler Lauf* ist die ganze lokale Kette (fiktive Daten, .NET-Start, Kompilieren, Rendern, PDF) auf einem Entwicklungsrechner, nicht die Zeit in PowerFactory.

Fast alle Blätter des Profils detailed sind die vollständigen Register; sie werden nie gekürzt.

## 3. Seitentypen

| Typ | Zweck | Aufbau |
|---|---|---|
| Übersicht | Ergebnis auf einen Blick | wenige Kennzahlen, Matrix, kurze Tabellen; keine Register |
| Analyse | Befunde je Thema, vollständig für das Thema | Erläuterung, Summen je Fall, Diagramm wo es Vergleich zeigt, vollständige Tabelle |
| Nachweis | Herkunft, Qualität, Methode, Rohregister | Tabellen und Text, keine Diagramme |

## 4. Gestaltungsstandard

| Element | Regel |
|---|---|
| Format | A4 quer (29,7 × 21 cm), Ränder 1,5 / 1,2 / 1,5 / 1,2 cm, nutzbare Breite 26,7 cm |
| Kopfzeile | Logo, „NETWORK STATE AND PLANNED OUTAGE ANALYSIS“, rechts Study, Model, Run aus `ScriptedPageHeader`; nicht auf dem Deckblatt |
| Fußzeile | „PRE-ASSESSMENT \| NOT FOR OPERATIONAL USE“, Vorlage, Datenvertrag, Publisher-Version; rechts „Page n of m“ |
| Kapitelüberschrift | Akzentbalken, Titel Segoe UI 20 fett, Untertitel Segoe UI 9 grau; der Titel ist das PDF-Lesezeichen |
| Typografie | Segoe UI; Tabellen 8,5, Kopf 8,5 fett, Hinweise 7,5 |
| Tabellen | Kopf grau (120,120,120) mit weißer Schrift, Rahmen 0,5 pt grau, Spalten füllen 26,7 cm; Kopf auf jedem Blatt; eine Zeile bricht nicht |
| Statusfarben | Rot: Grenzwertverletzung, die der Fall verursacht oder verschärft, negative Reserve. Gelb: bestehende Verletzung oder zu beobachten. Grün: Grenzwert nachweislich eingehalten. Grau: nicht bewertet, nicht angefordert, nicht verfügbar. Jede Farbe steht mit ihrem Wort (VIOLATION, WITHIN LIMITS, NOT EVALUATED …) |
| Zahlen und Einheiten | Auslastung in %, Spannung in p.u. mit drei Stellen, Intensität in PP·h und p.u.·h, Dauer in h; Einheit in der Spaltenüberschrift oder am Wert |
| Fehlende Daten | „-“ für keinen Wert, „not comparable: …“ mit Grund, eigene Hinweiszeile für eine leere Tabelle; nie eine leere Zeile ohne Text |
| Diagramme | gruppierte Säulen für Vergleiche REF/Fall, feste Farben, eine Datenquelle je Diagramm ohne Relation, Legende immer sichtbar |
| Seitenumbrüche | ein Kapiteltitel beginnt ein neues Blatt, wenn Titel und erste Zeilen nicht mehr passen; ein Fall der Matrix bricht nicht |
| Warnhinweise | Methodentext und Untertitel nennen die Grenzen der Aussage; kein Text suggeriert eine betriebliche Freigabe |

Regeln aus PowerFactory-Läufen gelten weiter: keine GroupHeaderBands, keine
Ziffern in Feldnamen, leere Listen selbstschließend, keine Verbindungszeichenfolge
im Dictionary, kein Bauteil mit dem Namen einer Datenquelle.

Die Kopfzeile liest `ScriptedPageHeader`, eine einzeilige Tabelle, die kein Band
durchläuft. Liest sie `ScriptedReportMeta`, sind ihre Felder nach dem ersten
Band auf dieser Tabelle leer; in den entfallenen 7.3-Berichten betraf das die meisten
Blätter (lokal nachgewiesen).

## 5. Kapitel und ihre Datenquellen

Die Tabellen, die jedes Kapitel liest (`CHAPTER_TABLES`; ein Test prüft die Zuordnung gegen die Pages).
`ScriptedReportMeta`, `ScriptedPageHeader` und `ScriptedChapters` liest jede Seite. Feld für Feld:
[BERICHTSTABELLEN.md](BERICHTSTABELLEN.md).

| Kapitel | Datenquellen |
|---|---|
| Cover and Scope | ScriptedScopeTotals |
| Executive Summary | ScriptedFindingClasses, ScriptedKpis |
| Network State Matrix | ScriptedStateMatrix |
| Planned Outages | ScriptedOutageWindows |
| Scenario Comparison | ScriptedCaseSummary |
| Thermal Assessment | ScriptedCriterionTotals, ScriptedDistribution, ScriptedDistributionTotals, ScriptedElementRanking, ScriptedListCounts |
| Voltage Assessment | ScriptedCriterionTotals, ScriptedDistribution, ScriptedDistributionTotals, ScriptedElementRanking, ScriptedListCounts |
| Contingency Assessment | ScriptedCaseStatistics, ScriptedContingencyElements, ScriptedContingencyRanking, ScriptedListCounts, ScriptedNminusExceedance |
| Time Criticality | ScriptedEpisodeRanking, ScriptedListCounts, ScriptedTimeCriticality |
| Outage Effectiveness | ScriptedOutageEffects |
| Calculation Quality | ScriptedCoverage, ScriptedListCounts, ScriptedModelQuality |
| Methodology and Evidence | ScriptedAssessmentSettings, ScriptedListCounts, ScriptedPerformance, ScriptedResultProvenance |
| Grid Assessment | ScriptedGridMatrix, ScriptedGridSummary |
| Technical Registers | ScriptedAssessmentSettings, ScriptedCalculationRuns, ScriptedCases, ScriptedContingencyElements, ScriptedContingencyEpisodes, ScriptedContingencyEvents, ScriptedContingencyRegister, ScriptedCriticalLines, ScriptedCriticalNodes, ScriptedCriticalTransformers, ScriptedElementRanking, ScriptedEpisodeRanking, ScriptedIntensity, ScriptedMargins, ScriptedModelQuality, ScriptedQualityRegister, ScriptedScope, ScriptedTimeMatrix |

Python bildet jede Zahl und jeden Text; die Seiten wählen nur Felder aus, filtern nach
veröffentlichten Schlüsseln und färben nach veröffentlichten Statuswörtern. Eine zweite Bewertung im
Designer gibt es nicht.

## 6. Performance-Seite

Die Tabelle entsteht unmittelbar vor der Veröffentlichung. Sie enthält, was zu
diesem Zeitpunkt gemessen ist: Laufzeit ohne Fallmanager, QDS- und
n-1-Rechenzeit mit Anzahl, wiederverwendete Fälle, Zeitschritte,
Studienzeitpunkte, Ausfälle, Einlesen, Bewertung, Zurücksetzen,
Spitzenspeicher des Prozesses (wenn lesbar), Publisher-Version und Run-ID der
Protokolldateien.

Erst danach entstehen die Publikationszeit (steht in `performance.json` des
Laufs) und das PDF (Renderzeit nicht gemessen). Beide Zeilen sagen das; keine
Zahl ist geschätzt. Die vollständigen Protokolle bleiben lokale Dateien.

## 7. Kompatibilitätstest in PowerFactory

`designer-pages/OA_COMPATIBILITY_TEST/` ist ein kleiner Bericht mit
synthetischen Daten; `powerfactory_tests/publish_compatibility_test.py`
veröffentlicht sie in ein eigenes IntReport. Jede Seite prüft eine Konstruktion,
die MASTER_GRIDLENS braucht:

| Test | Konstruktion | lokal (Engine 2025.3.5) | PowerFactory |
|---|---|---|---|
| T1 | Pflichtseite immer gedruckt | ja | offen |
| T2 | optionale Seite per `Skip` (ODER über die Kapitelliste, wie MASTER_GRIDLENS), ohne Leerblatt | ja (20 → 19 Blätter) | offen |
| T3 | Inhaltsverzeichnis aus Kapiteltabelle, mit Links | ja | offen |
| T4 | Seitenzahlen im Inhalt, „Page n of m“ | ja, auch ohne DoublePass | offen |
| T5 | mehrseitige Tabelle, Kopf auf jedem Blatt, Statusfarben mit Wort | ja | offen |
| T6 | leeres Register ohne verwaiste Kopfzeile | ja | offen |
| T7 | Diagramm auf eigener Tabelle | ja | offen |
| T8 | Datenquellen aus der IntReport-Datenbank | nicht lokal prüfbar | offen |
| T9 | PDF-Lesezeichen je gedrucktem Kapitel | ja | offen |
| T10 | Vertragsversion sichtbar | ja | offen |
| T11 | Kopfzeile auf jedem Blatt gefüllt | ja | offen |
| T12 | Band mit Filter auf `included_chapters.Contains(",<id>,")` der einzeiligen Kopftabelle druckt nur mit seinem Kapitel | ja (beide Richtungen) | offen |

Ablauf: Anleitung im Kopf des Skripts; zwei Läufe (`SHOW_OPTIONAL` True und
False), die Checkliste auf der letzten Seite ausfüllen. Nicht verwendet wird
die Stimulsoft-Komponente *Table of Contents*: sie blieb lokal leer und ist
nicht bestätigt.

Rückfallweg, falls `Skip` in PowerFactory nicht wirkt: der Generator stellt je
Profil eine eigene Seitenfolge zusammen (dieselben Seiten, ohne die Kapitel des
Profils); Seiten, Datenvertrag und Python-Code bleiben eine Quelle.

## 8. Umstieg von den 7.3-Berichten

1. Kompatibilitätstest in PowerFactory (Abschnitt 7); Ergebnis festhalten.
2. MASTER_GRIDLENS unter einem IntReport einrichten, Dictionary und Pages 9.1.0 importieren, das Skript auf
   Publisher 8.8.0 aktualisieren und einen erhaltenen Lauf neu auswerten; je Profil ein PDF und eines mit
   Kapitelauswahl erzeugen.
3. Die IntReport-Objekte der 7.3-Berichte entfernen: Publisher 8.8.0 (Datenvertrag 7.6) veröffentlicht die
   19 Tabellen, die nur sie gelesen haben, nicht mehr.

Native Rendertests sind bis Schritt 2 **offen**; jede Blattzahl und jedes Layout
oben stammen aus dem lokalen Rendern.
