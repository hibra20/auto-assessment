# MASTER_GRIDLENS – zentrale modulare Berichtsvorlage

MASTER_GRIDLENS (`designer-pages/MASTER_GRIDLENS/`) fasst Haupt-, Detail- und
Tabellenbericht der Vorlagenversion 7.3 zu einem Bericht zusammen. Welche
Kapitel gedruckt werden, bestimmt das Berichtsprofil; Bewertung und
veröffentlichte Daten sind in jedem Profil gleich. Die drei 7.3-Vorlagen
bleiben unverändert nutzbar, bis MASTER_GRIDLENS in PowerFactory geprüft ist.

Welche Seite woher stammt, listet [BERICHTSSEITEN.md](BERICHTSSEITEN.md); die
Felder jeder Seite stehen im [Seiteninventar](DESIGNER_INVENTAR.md).

## 1. Aufbau und Pflege

| Teil | Ort |
|---|---|
| Seiten (`.pg`) und Dictionary (`.dct`) | `designer-pages/MASTER_GRIDLENS/` |
| Kapitel, Profile, Datenvertrag 7.4 | `REPORT_CHAPTERS`, `REPORT_PROFILE_CHOICES`, `TABLES` in `main.py`/`main_qt.py` |
| Erzeugung der Seiten | `ui/build_master_gridlens.py` (Seitenplan, neue Kapitel, Rahmen) |
| Prüfung gegen den Datenvertrag | `tests/test_master_gridlens.py`, `tests/test_master_tables.py`, `tests/test_mrt.py` |
| Lokales Rendern (Stimulsoft 2025.3.5, Kompiliermodus) | `python3 ui/build_master_gridlens.py --render DIR --profile standard` |

Neue Kapitel und der Rahmen jeder Seite (Kopf- und Fußzeile) entstehen aus den
Bausteinen in `designer/components/` (Seitenrahmen, Kopf- und Fußzeile,
Kapiteltitel, Zwischenüberschrift, Tabellenkopf, Tabellenzeile, Textblock,
Diagramm, Hinweis „keine Daten“); es sind die Bänder, die PowerFactory in den
7.3-Berichten bereits zeichnet. Übernommene und zusammengeführte Kapitel lesen
ihre Bänder noch aus den 7.3-Seiten. Eine Layoutänderung wird im Baustein oder
im Generator gemacht; `--check` meldet abweichende Dateien. Eine im Designer
geänderte und gespeicherte Seite überschreibt der Generator nicht: Er nennt sie
und bricht ab; `--adopt <Seite>` übernimmt sie als führende Quelle nach
`designer/pages/` (Architektur, Abschnitt 16).

Einrichtung im Designer: zuerst `MASTER_GRIDLENS.dct`, dann alle `.pg` in
Dateireihenfolge (*Open Page*), Berichtskultur en-US, Berichtseigenschaft
**NumberOfPass = DoublePass** (Seitenzahlen im Inhaltsverzeichnis).

## 2. Kapitel und Profile

| Nr. | Kapitel | Pflicht / ab Profil | Seitentyp |
|---|---|---|---|
| 1 | Cover | Pflicht | Übersicht |
| 2 | Contents | Pflicht | Übersicht |
| 3 | Executive Summary | Pflicht | Übersicht |
| 4 | Network State Matrix | Pflicht | Übersicht |
| 5 | Scope and Coverage | Pflicht | Nachweis |
| 6 | Planned Outages | standard | Analyse |
| 7 | Network States | standard | Analyse |
| 8 | Reference Assessment | standard | Analyse |
| 9 | Scenario Assessment | standard | Analyse |
| 10 | Relative Impact | standard | Analyse |
| 11 | Scenario Comparison | compact | Analyse |
| 12 | Line Loading | standard | Analyse |
| 13 | Transformer Loading | standard | Analyse |
| 14 | Voltage Assessment | standard | Analyse |
| 15 | Contingency Assessment | standard | Analyse |
| 16 | Overload Intensity | standard | Analyse |
| 17 | Voltage Violation Intensity | standard | Analyse |
| 18 | Network Margins | standard | Analyse |
| 19 | Violation Episodes | standard | Analyse |
| 20 | Time Criticality | standard | Analyse |
| 21 | Outage Effectiveness | standard | Analyse |
| 22 | Calculation Quality | Pflicht | Nachweis |
| 23 | Performance | standard | Nachweis |
| 24 | Methodology | Pflicht | Nachweis |
| 25 | Calculation Evidence | Pflicht | Nachweis |
| 26 | Technical Appendix | full | Nachweis |

- **compact**: Pflichtkapitel und Scenario Comparison.
- **standard** (Vorgabe): compact und alle Analysekapitel.
- **full**: standard und der technische Anhang mit den vollständigen
  n-1-Registern (jeder Ausfall, jede n-1-Episode, jeder Einzelbefund).
- **custom**: Pflichtkapitel und die eingeschalteten Kapitelgruppen. Gewählt
  werden acht Gruppen, nicht jedes Kapitel einzeln; eine Auswahl je Kapitel
  braucht eine eigene Bedienung im Fallmanager und ist noch offen.

Profil und Gruppen stehen im Fallmanager unter *Settings → Report and run*. Ein
anderes Profil braucht keine neue Rechnung: den erhaltenen Lauf neu auswerten
(*Evaluate kept run*) und veröffentlichen. Die Wahl steht im Nachweis
(Einstellungen, Qualitätsregister).

Technik: Jede Seite eines nicht verpflichtenden Kapitels hat ein Seitenereignis
`Page<Name>.Skip = !ScriptedPageHeader.included_chapters.Contains(",<id>,")`.
Die erste Seite jedes Kapitels meldet im Titelband `AddAnchor("<id>")`; das
Inhaltsverzeichnis liest `ScriptedChapters` (nur `included == "1"`), verlinkt
auf das Lesezeichen des Kapiteltitels und nennt die Seite mit
`GetAnchorPageNumber(chapter_id)`.

### Umfang auf einem großen Modell

Synthetisches Testnetz (5000 Knoten, 3400 Leitungen, 320 Ausfälle,
84 Studienzeitpunkte, 6 Fälle), lokal gerendert:

| Profil | Blätter |
|---|---|
| compact | 31 |
| standard | 70 |
| full | 1244 (wie Haupt- + Detail- + Tabellenbericht 7.3 zusammen) |

Fast der gesamte Umfang von *full* sind die vollständigen n-1-Register; sie
werden nie gekürzt und stehen deshalb im Anhang.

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
| Seitenumbrüche | jedes Kapitel beginnt auf einer eigenen Seite; ein Fall der Matrix bricht nicht |
| Warnhinweise | Methodentext und Untertitel nennen die Grenzen der Aussage; kein Text suggeriert eine betriebliche Freigabe |

Regeln aus PowerFactory-Läufen gelten weiter: keine GroupHeaderBands, keine
Ziffern in Feldnamen, leere Listen selbstschließend, keine Verbindungszeichenfolge
im Dictionary, kein Bauteil mit dem Namen einer Datenquelle.

Die Kopfzeile liest `ScriptedPageHeader`, eine einzeilige Tabelle, die kein Band
durchläuft. Liest sie `ScriptedReportMeta`, sind ihre Felder nach dem ersten
Band auf dieser Tabelle leer; in den 7.3-Berichten betrifft das die meisten
Blätter (lokal nachgewiesen).

## 5. Kapitel im Einzelnen

| Kapitel | Inhalt | Datenquellen | Leer / viele Fälle / große Mengen |
|---|---|---|---|
| Executive Summary | Gesamtaussage, Kennzahlen, Urteil je Fall (n-0', (n-1)', Text) | ScriptedReportMeta, ScriptedKpis, ScriptedCaseStatistics, ScriptedStateMatrix | ein Urteil je Fall, Zeilen wachsen mit den Fällen |
| Network State Matrix | je Fall vier Felder (n-0, n-0', n-1, (n-1)') mit absoluter Bewertung, dazwischen die relativen Änderungen; darunter die vier Zustände als Tabelle | ScriptedStateMatrix, ScriptedStateComparison | ein Block je Fall, bricht nicht; ohne Fall nur der Hinweis |
| Scope and Coverage | Umfang, Abdeckung, Studienzeitpunkte | ScriptedScope, ScriptedCoverage | vollständig |
| Planned Outages | Fenster und Register der Außerbetriebnahmen | ScriptedOutageWindows | vollständig |
| Network States | Fälle, Netzzustände, Falldefinition | ScriptedCases, ScriptedOutageWindows | vollständig |
| Reference / Scenario / Relative | Befunde im Referenznetz, je Fall, Klassifikation | ScriptedReferenceFindings, ScriptedPieLines, ScriptedPieTransformers, ScriptedCaseSummary, ScriptedClassificationMatrix | Spaltenblöcke für viele Fälle |
| Line / Transformer / Voltage | jedes Element über seinem Grenzwert, nach Höchstwert | ScriptedAppendixLine/-Transformer/-Voltage | vollständig, keine Schwelle |
| Contingency Assessment | kritische Ausfälle und Befunde nach Rang | ScriptedContingencyRanking, ScriptedContingencyEvents | vollständige Register im Anhang |
| Overload Intensity | Summen je Fall (Diagramm, Tabelle) und jedes Element über dem Grenzwert | ScriptedIntensityTotals, ScriptedIntensity | vollständig |
| Voltage Violation Intensity | wie oben, unter und über dem Band getrennt | ScriptedIntensityTotals, ScriptedIntensity | vollständig |
| Network Margins | gelistete Reserven mit Anzahl von bewerteten Elementen, kleinste Reserve, neu negative | ScriptedMarginTotals, ScriptedMargins | Auswahlregel und Anzahl stehen in jeder Fallzeile |
| Violation Episodes | n-0-Episoden mit Beginn, Ende, Dauer, Extremwert | ScriptedEpisodes | n-1-Episoden im Anhang |
| Time Criticality | kritische Zeitpunkte | ScriptedTimeCriticality, ScriptedTimeMatrix | vollständig |
| Outage Effectiveness | Wirkung jeder Außerbetriebnahme im Fenster, Nachwirkung danach; Nachweis ausdrücklich indirekt | ScriptedOutageEffects | ohne Prüfung ein Hinweis |
| Calculation Quality | Modell- und Laufprüfungen, Qualitätsregister | ScriptedModelQuality, ScriptedQualityRegister, ScriptedCoverage | vollständig |
| Performance | Zeitmessung bis zum Tabellenaufbau | ScriptedPerformance | siehe Abschnitt 6 |
| Methodology | Bewertungsregeln, Kennzahlen, Grenzen der Aussage | ScriptedReportMeta (Text) | – |
| Calculation Evidence | Einstellungen, Ergebnisobjekte, Läufe, Protokollordner und Versionen | ScriptedAssessmentSettings, ScriptedResultProvenance, ScriptedCalculationRuns, ScriptedPageHeader | vollständig |
| Technical Appendix | Matrizen und vollständige n-1-Register | ScriptedCritical*, ScriptedDetail*, ScriptedContingencyRegister, ScriptedContingencyEpisodes, ScriptedContingencyEventRegister, ScriptedTopLinesByCase | nur im Profil full |

Python bildet jede Kennzahl und jeden Text; die Seiten wählen nur Felder aus,
filtern nach veröffentlichten Kennungen und färben nach veröffentlichten
Statuswörtern. Eine zweite Bewertung im Designer gibt es nicht.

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
| T2 | optionale Seite per `Skip`, ohne Leerblatt | ja (20 → 19 Blätter) | offen |
| T3 | Inhaltsverzeichnis aus Kapiteltabelle, mit Links | ja | offen |
| T4 | Seitenzahlen im Inhalt, „Page n of m“ | ja, auch ohne DoublePass | offen |
| T5 | mehrseitige Tabelle, Kopf auf jedem Blatt, Statusfarben mit Wort | ja | offen |
| T6 | leeres Register ohne verwaiste Kopfzeile | ja | offen |
| T7 | Diagramm auf eigener Tabelle | ja | offen |
| T8 | Datenquellen aus der IntReport-Datenbank | nicht lokal prüfbar | offen |
| T9 | PDF-Lesezeichen je gedrucktem Kapitel | ja | offen |
| T10 | Vertragsversion sichtbar | ja | offen |
| T11 | Kopfzeile auf jedem Blatt gefüllt | ja | offen |

Ablauf: Anleitung im Kopf des Skripts; zwei Läufe (`SHOW_OPTIONAL` True und
False), die Checkliste auf der letzten Seite ausfüllen. Nicht verwendet wird
die Stimulsoft-Komponente *Table of Contents*: sie blieb lokal leer und ist
nicht bestätigt.

Rückfallweg, falls `Skip` in PowerFactory nicht wirkt: der Generator stellt je
Profil eine eigene Seitenfolge zusammen (dieselben Seiten, ohne die Kapitel des
Profils); Seiten, Datenvertrag und Python-Code bleiben eine Quelle.

## 8. Migration

1. Kompatibilitätstest in PowerFactory (Abschnitt 7), Ergebnis festhalten.
2. MASTER_GRIDLENS unter einem eigenen IntReport einrichten und mit einem
   erhaltenen Lauf neu auswerten; je Profil ein PDF erzeugen.
3. Inhalt gegen die 7.3-Berichte desselben Laufs vergleichen (jede 7.3-Seite
   ist in [BERICHTSSEITEN.md](BERICHTSSEITEN.md) einem Kapitel zugeordnet).
4. Erst danach die 7.3-Ordner aus der Auslieferung nehmen. Bis dahin lesen die
   7.3-Vorlagen nur die Tabellen von Vertrag 7.3; sie passen damit zu 7.3- und
   7.4-Skripten.

Native Rendering-Tests sind bis Schritt 2 **offen**; alle Angaben zu Blattzahl
und Darstellung stammen aus dem lokalen Rendern.
