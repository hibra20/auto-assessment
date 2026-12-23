# Entwicklung: Stand, offene Punkte, Weiterentwicklung

> Dieses Dokument beschreibt den Stand 8.9 mit `main.py` und MASTER_GRIDLENS (Commit `fa55a89` und früher). Gearbeitet
> wird seit dem 14.12.2026 mit `main_qt.py` 8.3.x; die offenen Punkte und Ideen bleiben als Vorlage.

Arbeitsstand von Outage Assessment für die Entwicklung. Was sich je Version geändert hat, steht in
[CHANGELOG.md](CHANGELOG.md); wie das Werkzeug rechnet und bewertet, in [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md)
und [docs/CALCULATION_AND_EVALUATION.md](docs/CALCULATION_AND_EVALUATION.md); die native Abnahme in
[docs/RELEASE_CHECKLIST.md](docs/RELEASE_CHECKLIST.md).

Stand: Publisher 8.9.0, Vorlage MASTER_GRIDLENS 9.2.0, Datenvertrag 7.7 (41 Tabellen), Einstellungen 1.3,
Klassifikationsregeln 1.0, Urteilsregeln 1.0, Protokollschema 1.0. Nichts davon ist bisher in PowerFactory gelaufen.

## 1. Stand je Bereich

| Bereich | Stand |
|---|---|
| Architektur | `main.py` führend, `main_qt.py` per `ui/build_runtime.py` abgeleitet; beide eigenständig lauffähig. Seiten aus Bausteinen (`designer/components/`) und Bandbibliothek (`designer/bands/`) per `ui/build_master_gridlens.py`. |
| Vorlagen | Nur noch MASTER_GRIDLENS und der Kompatibilitätstest. Die 7.3-Vorlagen und die 19 Tabellen, die nur sie gelesen haben, sind entfernt. |
| Berichtsumfang | Profile compact/detailed; Kapitelauswahl in beiden Fallmanagern (Deckblatt und Zusammenfassung immer). Tabellen, die kein gedrucktes Kapitel liest, werden ohne Zeilen geschrieben. |
| Datenqualität | Fehlende Werte sind nie 0; Lücken im QDS-Raster tragen keine Dauer, Intensität oder Abdeckung und beenden Episoden; Konvergenz bei n-0 nur über `b:noconv`; Zustand INCOMPLETE statt eines positiven Urteils bei Lücken. |
| Bewertungsmethodik | Vier Zustände je Fall, horizontale Vergleiche zeitgleich, vertikale Vergleiche nur bei vergleichbaren Zeitpunkten, Betriebsmitteln und Grenzen; technisches Gesamturteil je Fall (NOT ADMISSIBLE, NOT CONCLUSIVE, CONDITIONALLY ADMISSIBLE, TECHNICALLY ADMISSIBLE) ohne Verrechnung; Intensitäten n-0 und n-1 in PP·h und p.u.·h, Unter- und Überspannung getrennt. |
| Verteilungen | Zeitgewichtete Histogramme und exakte kumulative Dauerkurven je Fall (n-0) für Auslastung, Überlast, Spannung, Unter- und Überspannung; n-1-Überschreitungsdauer der größten Verletzung je Studienzeitpunkt. Einstellungsseite *Charts and grids* in beiden Fallmanagern. Lokal gerendert (Stimulsoft 2025.3.5, Kompiliermodus), nicht in PowerFactory. |
| Grid-Auswertung | Optionales Kapitel Grid Assessment: Urteil je Grid und Fall (`technical_verdict` mit Grid), Übersicht und/oder Zusammenfassung je Grid, Auswahl der gedruckten Grids. Lücken des Laufs bleiben in jedem Grid sichtbar. |
| Logging | Run-ID, Text- und JSONL-Protokoll, Laufzeit je Phase, Speicher, Wiederherstellungsprotokoll, getrennte Status für Berechnung, Auswertung und Veröffentlichung; `report_manifest.json` nennt gedruckte Kapitel und gebaute bzw. geschriebene Zeilen je Tabelle. Keine PDF-Renderzeit, die nicht gemessen ist. |
| Tests | Tk und Qt je rund 880 Tests, Ruff, alle Builds mit `--check`, Release-Build. Fachliche Regressionstests: `tests/test_data_quality.py`, `tests/test_assessment_method.py`, n-1-Intensität in `tests/test_reporting_core.py`. |

## 2. Offene Punkte

Nach Dringlichkeit. „Nativ“ heißt: nur in PowerFactory zu klären.

| Nr. | Punkt | Art | Nächster Schritt |
|---|---|---|---|
| O1 | Keine Prüfung in PowerFactory: Kapitelauswahl (Bandfilter, Seiten-Skip mit ODER), INCOMPLETE und Gesamturteil im PDF, Veröffentlichung ohne Registerzeilen, Konvergenz per Flag | nativ | Abnahme nach `docs/RELEASE_CHECKLIST.md` Abschnitt 3, zuerst Kompatibilitätstest T12 |
| O2 | n-1 unterscheidet Nicht-Konvergenz und fehlende Ergebniszeile nicht: ein Fehlerfall ohne Zeile ist FAILED | nativ | Probe `run_contingency_checks.py` T8 ausführen; danach die genannte Statusvariable wie `b:noconv` bei n-0 lesen |
| O3 | Ob ein n-1-Ergebnis zum Zeitpunkt t vom Startpunkt des Sweeps abhängt (Zustandshistorie) | nativ | Probe T7; Voraussetzung für W1 und W2 |
| O4 | PDF-Erzeugungszeit in PowerFactory nicht gemessen (compact, detailed, Auswahl) | nativ | bei der Abnahme stoppen, in `docs/REPORT_CONCEPT.md` eintragen |
| O5 | Seit 8.9 zählen fehlende Randschritte aus dem QDS-Zeitraum des Laufs (`edge_steps`); offen: ob PowerFactory am Periodenende eine Zeile schreibt (der letzte Schritt zählt deshalb nicht), und erhaltene Läufe beim Neuauswerten (Zeitraum kann sich geändert haben) | nativ | Probe: Zeilen einer QDS mit bekanntem Zeitraum zählen; danach den letzten Schritt mitzählen |
| O8 | (n-1)' wird nur innerhalb der Freischaltfenster gerechnet; Spill-over und Nachlauf aus n-0' erscheinen als Bedingung im Urteil | fachlich, Laufzeit | siehe W3 |
| O9 | Vertikaler Vergleich der Auslastung nur mit globaler n-1-Grenze gleich den n-0-Grenzen; mit „use PowerFactory limits“ ist unklar, ob n-1 ein Post-Fault-Rating nutzt | nativ | Rating der n-1-Auslastung in PowerFactory klären (Probe), dann ggf. vergleichbar machen |
| O11 | Großes Testnetz (20 Fälle) ergibt compact 23 Blätter statt etwa 8 bis 15; Ursache ist ein Block je Fall in der Zustandsmatrix | Bericht | kompakte Matrixdarstellung ab vielen Fällen (z. B. Tabelle statt Kästen) prüfen; nichts kürzen |
| O14 | Verteilungsdiagramme und Grid-Kapitel nicht in PowerFactory geprüft (Diagramm-Quellen je Block, Legende mit leeren Serien bei weniger als sechs Fällen, Filter auf `report_options`) | nativ | Abnahme wie O1; Diagrammseite mit 1, 5 und 7 Fällen |
| O12 | Sichtprüfung eines INCOMPLETE-Feldes im PDF fehlt; die Demodaten enthalten überall Verletzungen | Bericht | Demoprofil ohne Verletzungen mit Lücken in `ui/render_demo.py` |
| O13 | Zu bestätigende Einordnung im Urteil: spannungslose Knoten und „Wirkung nicht prüfbar“ sind „bedingt zulässig“; n-1 außerhalb der Fenster ist eine Bedingung, kein „nicht abschließend“ | Entscheidung | fachlich bestätigen oder Regeln ändern (`VERDICT_RULES_VERSION` anheben) |

## 3. Weiterentwicklung

### W1 Gemeinsame n-1-Referenz (Laufzeit)

Heute rechnet jeder Fall seine n-1-Referenz über seinen eigenen Zeitraum; geteilt wird nur bei exakt gleichen
Studienzeitpunkten (`calculate_n1_case`, Cache `references`). Fälle mit überlappenden Fenstern rechnen dieselben
Referenzzeitpunkte mehrfach.

Entwurf: die Zeiträume (erster bis letzter Studienzeitpunkt) der Fälle zu Gruppen überlappender Zeiträume
zusammenfassen (keine Lücke überbrücken, damit nie mehr Schritte gerechnet werden als heute), je Gruppe eine
Referenz rechnen, jeder Fall liest seine Teilmenge (`window_times`). Nur zulässig, wenn T7 zeigt, dass das Ergebnis
nicht vom Sweep-Start abhängt; sonst wäre (n-1)' mit anderem Start nicht mehr zeitgleich mit der Referenz
vergleichbar. Einsparung: bei k Fällen mit gemeinsamem Fenster k−1 Referenzläufe.

### W2 Ein Sweep je Fensterblock (Laufzeit)

Ein Sweep rechnet jeden Schritt vom ersten bis zum letzten Studienzeitpunkt (`sweep_period`), bei weit
auseinanderliegenden Fenstern also auch die Zeit dazwischen, die nicht bewertet wird. Entwurf: die Studienzeitpunkte
eines Falls in zusammenhängende Blöcke teilen und je Block einen Sweep rechnen, wenn die übersprungenen Schritte die
Kosten eines zusätzlichen Laufs übersteigen (Kosten eines Laufs aus `performance.json` messen). Ebenfalls nur nach
T7.

### W3 n-1 außerhalb der Fenster

Wo n-0' Spill-over oder Nachlauf zeigt, die betroffenen QDS-Schritte zusätzlich als n-1-Studienzeitpunkte rechnen,
statt nur eine Bedingung zu nennen. Kostet Rechenzeit; mit W1/W2 zusammen planen.

### W4 Parallelisierung

`iEnableParal` wird für die QDS je Lauf eingeschaltet und wiederhergestellt; die Wirkung ist mit
`powerfactory_tests/test_qds_parallel.py` messbar. Für die Contingency-Analyse ist die Parallelisierung nicht
untersucht: Option der `ComSimoutage` per Probe lesen und messen.

### W5 Wiederverwendung erhaltener Ergebnisse

Erhaltene Ergebnisobjekte werden heute nur bei gleichem Fingerabdruck (Fall, Fenster, Hintergrund) neu ausgewertet.
Eine Wiederverwendung über Läufe hinweg braucht zusätzlich den Nachweis gleicher Netzdaten und QDS-Einstellungen
(Zeitraum, Schritt, Lastprofile); erst einen Fingerabdruck dieser Daten definieren.

## 4. Messungen

Python-Seite, lokal auf einem Entwicklungsrechner, synthetisches großes Netz (`ui/render_demo.py large`: 20 Fälle,
rund 105.000 Zeilen). Nicht die Rechenzeit in PowerFactory.

| Messung | vorher | nachher |
|---|---|---|
| Prüfung der Tabellen nach dem Bau | 0,83 s | 0,31 s |
| Veröffentlichung compact (Prüfung + Schreiben, Attrappe ohne PowerFactory-Kosten) | 0,84 s | 0,01 s |
| Veröffentlichung detailed | 2,15 s | 1,64 s |
| IntReport-Aufrufe compact / detailed (gleich vor und nach diesem Schritt) | 6.004 / 1.703.751 | 6.004 / 1.703.751 |
| n-1-Klassifikation, 3 Szenarien | 0,91 s | 0,85 s |
| n-1-Referenzstatistik | 0,04 s | 0,02 s |

Compact schreibt seit 8.8.0 keine Registerzeilen: auf demselben Netz 6.004 statt 1.703.751 IntReport-Aufrufe
(Tabellen und Felder anlegen, Zellen schreiben); in PowerFactory ist das je Aufruf ein API-Aufruf.

Seitenzahlen der Profile: [docs/REPORT_CONCEPT.md](docs/REPORT_CONCEPT.md), Abschnitt 2.

## 5. Arbeitsweise

- Ändern in `main.py`; danach `python3 ui/build_runtime.py`, `python3 ui/sync_case_manager_copy.py`, bei
  Seiten- oder Vertragsänderungen `python3 ui/build_master_gridlens.py`, `python3 ui/build_compatibility_report.py`,
  `python3 ui/inventory_designer_pages.py`.
- Prüfen: `python3 -m ruff check .`, `python3 -m pytest` (und mit `OUTAGE_ASSESSMENT_TEST_RUNTIME=qt`), jeder Build
  mit `--check`, lokal rendern mit `python3 ui/build_master_gridlens.py --render DIR [--profile] [--payload]
  [--chapters]`.
- Offene PowerFactory-Fragen zuerst mit einer Probe in `powerfactory_tests/` messen, dann bauen.
- Versionen nur im Abschnitt *Versions* von `main.py`; bei jeder Übergabe an PowerFactory `PUBLISHER_VERSION`
  anheben, bei geänderten Regeln `CLASSIFICATION_VERSION` bzw. `VERDICT_RULES_VERSION`.
