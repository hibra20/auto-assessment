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

## 2. Offene Punkte und 3. Weiterentwicklung

Stehen in [todos/offen-aus-8.9.md](todos/offen-aus-8.9.md).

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
