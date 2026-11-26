# Entwicklungsstand der 45 Aufträge (PDF-001 bis PDF-045)

Stand: 26.11.2026, Publisher 8.4.0. Grundlage ist der Entwicklungsauftrag
„GridLensAssessment – Entwicklungsauftrag und technische Spezifikation“,
Version 1.0. Dieses Dokument ordnet jeden Auftrag dem aktuellen Code zu und
wird mit jedem Entwicklungsschritt fortgeschrieben.

**Status**

| Kennung | Bedeutung |
|---|---|
| umgesetzt | im Code umgesetzt und durch synthetische Tests geprüft |
| teilweise | ein Teil ist vorhanden, der Rest ist offen |
| verbesserungsbedürftig | vorhanden, aber fachlich oder technisch fehlerhaft oder unvollständig |
| offen | noch nicht umgesetzt |

Die Spalte **Nativ** nennt, was nur in PowerFactory 2026 oder im integrierten
Stimulsoft geprüft werden kann. Kein Auftrag ist bisher nativ abgenommen
(Regel: keine PowerFactory-Abnahmetests durch Claude; Hadi prüft `main.py` im
Einsatz und meldet Probleme).

## Versionsstand (geprüft gegen den Code)

| Komponente | im Auftrag | im Code | Fundstelle |
|---|---|---|---|
| Publisher | 8.3.1 | **8.4.0** (angehoben für das Logging) | `PUBLISHER_VERSION`, beide Skripte gleich (Test) |
| Template | 7.3.0 | 7.3.0 | `TEMPLATE_VERSION` |
| Datenvertrag | 7.3 | 7.3 (41 Tabellen, 499 Felder) | `DATA_CONTRACT_VERSION`, `TABLES` |
| Klassifikation | 1.0 | 1.0 | `CLASSIFICATION_VERSION` |
| Einstellungen | – | 1.0 | `SETTINGS_VERSION` |
| Logging-Schema | – | 1.0 (neu) | `LOG_SCHEMA_VERSION` |

Die Dictionaries von `MASTER_OUTAGE_ASSESSMENT` und
`MASTER_OUTAGE_ASSESSMENT_TABLES` sind byte-gleich; das von
`MASTER_OUTAGE_ASSESSMENT_DETAIL` weicht ab (Hinweis für PDF-028).

## Phase 1 – Logging und Ausgangsmessung (P0)

| Auftrag | Status | Ist-Zustand | Nächster Schritt, Abnahme | Nativ |
|---|---|---|---|---|
| PDF-035 Zentrale Logging-Engine | umgesetzt (8.4.0) | `RunLogger` bleibt die eine Ausgabe; vier Stufen, Schritt- und Fallblöcke, Uhrzeit, Laufzeit, Version je Zeile, Tabellen, Zusammenfassung wie bisher. Neu: jede Zeile geht zusätzlich in `run.log`, jede `write()`-Meldung als Ereignis in `events.jsonl` (auch ausgeblendete). Warnungen und Fehler weiter in jeder Stufe | Fallmanager-Meldungen laufen über dieselbe Engine (unverändert). Tests: `test_log_levels.py`, `test_run_log.py` | Ausgabe in PowerFactory-Fenster und Datei vergleichen |
| PDF-036 Persistentes Text-Log | umgesetzt (8.4.0) | `RunJournal`: Ordner `~/OutageAssessment/logs/<Run-ID>/`, Run-ID mit Zufallsanteil, `run.log` laufend in Blöcken; Projekt, Study Case, Einstellungen, Fälle in `configuration.json`; Warnungen, Abschluss, Laufzeit, erhaltene Ergebnisobjekte in `summary.json`, `performance.json`, `result_inventory.json`. Bleibt nach Fehler, Abbruch und Benutzerabbruch erhalten. Ein nicht schreibbarer Ordner erscheint einmal als WARNING und in *Run outcome* | – | Schreibrechte im Windows-Profil, Pfade mit Umlauten |
| PDF-037 JSON-Logging | umgesetzt (8.4.0) | `events.jsonl`, Schema `outage_assessment.run_log.event` 1.0: Run-ID, Ereignisnummer, Zeitstempel, Laufzeit, Wanduhr, Schritt, Fall, Berechnung, Severity, Ereignistyp, Meldung, Log-Stufe, sichtbar ja/nein; Diagnose beim Fehler. Keine Zelle einzeln protokolliert; 5000 Ereignisse < 3 s (Test) | Objektidentität und Parameter je Ereignis sind nur dort gefüllt, wo der Code sie heute schon übergibt; weitere Felder je Aufrufstelle ergänzen | – |
| PDF-038 Performance-Analyse | teilweise | Vorhanden: Zeit je Schritt, Fall und Phase, je Arbeit mit Teilen (Spaltenköpfe, `GetColumnValues`, Einzelzellen, Umwandlung, Prüfung), Zählwerte (QDS-Läufe, Zeitschritte, wiederverwendete Fälle, Werte, n-1-Läufe, Zeitpunkte, Lastflüsse, Berichtszeilen), Fallmanager-Wartezeit getrennt. Neu: `performance.json` mit Aufteilung PowerFactory / Einlesen / Bewertung / Tabellen / Publikation / Zurücksetzen / Logging, Zellen je Tabelle (`report_manifest.json`), Spitzenspeicher des Prozesses, Schutz gegen Doppelzählung verschachtelter Messungen. PDF-Renderzeit wird nicht geschätzt | Offen: eigene Messpunkte für Klassifikation, Aggregation, Episoden, Wirksamkeitskontrolle, Tabellenvalidierung und Wiederverwendung von n-1-Referenzen; Zählung vermiedener Rechnungen; API-Aufrufe außerhalb des Einlesens | Spitzenspeicher unter Windows (`K32GetProcessMemoryInfo`) |
| PDF-039 Wiederherstellungsprotokoll | umgesetzt (8.4.0) | `RestoreProtocol`: jeder `StateGuard`-Wert (QDS-Zeitraum, Parallelisierung, *Ignored*-Flags, n-1-Sweep), *Planned Outages*-Option, Studienzeit, temporäre Ergebnisvariablen (angelegt/entfernt), Ergebnisbindung (bewusst belassen). Je Eintrag Original, temporär, erwartet, zurückgelesen, Prüfergebnis; Tabelle in Schritt 5, `restore_protocol.json`. Fehlgeschlagene oder ungeprüfte Einträge: ERROR in jeder Stufe, Lauf endet `RESTORE_FAILED` | – | Rücklesen in PowerFactory, besonders `startTime`/`endTime` und `outserv` |
| PDF-040 Fehlerdiagnose | umgesetzt (8.4.0) | Fehlerbericht wie bisher plus Run-ID und Ordner, Phase, betroffene Berechnung, nicht zurückgesetzte Werte, letzte Ereignisse; Diagnose zusätzlich in `summary.json`. Ergebnis je Phase (Berechnung, Auswertung, Tabellenpublikation) und Gesamtergebnis `SUCCESS`, `SUCCESS_STANDALONE`, `PARTIAL`, `CANCELLED`, `ABORTED`, `FAILED`, `RESTORE_FAILED`. PDF-Rendering wird ausdrücklich als „nicht Teil des Skripts“ ausgewiesen | Handlungsempfehlungen bleiben die `hint`-Texte der Fehlerstellen | – |
| PDF-018 Laufzeitmessung | teilweise | Messinstrumente vorhanden (PDF-038) | Ausgangsbasis an einem echten Modell messen: `performance.json` je Lauf sammeln, gleiche Fälle, gleiche Einstellungen | ja, nur nativ |
| PDF-045 Logging-Regressionstests | umgesetzt (8.4.0) | `tests/test_run_log.py` (24 Tests): Dateien und Schema, Text-Log = Fenster, ausgeblendete Meldungen als Ereignis, sofortiges Schreiben von Warnungen, eindeutige Run-IDs, nicht schreibbarer Ordner, Fehler in Berechnung, Auswertung und Publikation, Benutzerabbruch, Abbruch, fehlgeschlagenes und ungeprüftes Zurücksetzen, Teil- und Standalone-Ergebnis, Manifest, Konfiguration ohne Benutzername, Performance, verschachtelte Messungen, Logging-Overhead | – | – |

## Phase 2 – Architektur und Release-Management

| Auftrag | Status | Ist-Zustand | Nächster Schritt, Abnahme | Nativ |
|---|---|---|---|---|
| PDF-023 Codearchitektur | offen | `main.py` (tk) und `main_qt.py` (Qt) mit je ~14 000 Zeilen; außerhalb des Fallmanagers (`CaseManagerDialog` u. a.) byte-gleich. Änderungen werden heute mit einem Patch auf beide Dateien übertragen | Modulstruktur aus den tatsächlichen Abhängigkeiten ableiten (Kandidaten: Konfiguration, PowerFactory-Zugriff/Zustand, Berechnung, Ergebnisextraktion, Bewertung, Qualität, Logging, Datenvertrag, Publikation, Fallmanager tk/Qt). Erst nach dem Build-Prototyp (PDF-042) | – |
| PDF-041 Release-Pakete | offen | `dist/release/` enthält alte 8.0.1-Zips; `ui/build_release.py` existiert nicht mehr; `docs/RELEASE_CHECKLIST.md` vorhanden | Release-Manifest mit allen Versionen (`run_versions()` liefert sie bereits), Git-Commit, Prüfsummen, unterstützte PowerFactory-Version | Prüfung „Publisher ↔ installierter Bericht“ nur nativ |
| PDF-042 Skript-Build | offen | – | Prototyp: Module unter `src/` → zusammengefügte `main.py`/`main_qt.py`, deterministisch, ohne Laufzeitimporte; Test: Build-Ausgabe = eingecheckte Skripte | Ausführung als ComPython |
| PDF-043 Designer-Konsistenz | teilweise | `tests/test_mrt.py` prüft Datenvertrag gegen `.dct` und Seiten (Felder, Typen, Datenquellen u. a.) | Kapitel-IDs, Profile, Pflichtkapitel, Lesezeichen, absolute Pfade, ungenutzte Felder ergänzen, sobald PDF-029/030 Kapitel definieren | – |

## Phase 3 – Fachliche Korrektheit

| Auftrag | Status | Ist-Zustand | Nächster Schritt, Abnahme | Nativ |
|---|---|---|---|---|
| PDF-010 Sparse-Result-Klassifikation | teilweise | `classify_n1()`, `classify_criterion()`, `_proves_within()` ordnen nicht aufgezeichnete Werte über die Aufzeichnungsgrenzen ein; `ScenarioAggregate` zählt nicht aufgezeichnete Zellen pauschal über die überwachten Elemente | Zählung in `ScenarioAggregate` gegen die zehn Wertarten des Auftrags prüfen (fehlende Zeile/Spalte/Zeitpunkt getrennt); Test je Wertart | Sparse-Semantik von `ComSimoutage` |
| PDF-011 Freischaltungs-Wirksamkeit | verbesserungsbedürftig | `outage_effects()` wertet „ohne Last im Fenster“ als APPLIED; `_magnitude()` setzt einen fehlenden Wert als 0 an, ein fehlender Wert zählt also als „ohne Last“ | Nativen Schaltzustand prüfen (Probe `inspect_qds_topology.py` liegt vor), indirekte Hinweise getrennt ausweisen | ja |
| PDF-012 Spill-over und Nachlauf | teilweise | `compare_case()` mit `_spill_rows()`, `outage_persistence()` (Nachlauf ab Fensterende, ebenfalls über `_magnitude()`) | Wirkung vor Fensterbeginn, geplanter gegen beobachteten Zeitraum, Rückkehr zum Referenzzustand | ja |
| PDF-013 Konvergenz und Vollständigkeit | verbesserungsbedürftig | `_coverage()` setzt für REF die vorhandenen Zeitpunkte zugleich als erwartete an (`steps, steps`); `window_coverage()` misst Fensterabdeckung über `row_steps()` | Erwartete Zeitpunkte aus Zeitraum und Schrittweite der ComStatsim; fünf Zeitpunktklassen und sieben n-1-Klassen des Auftrags | ja |
| PDF-026 Zeitintervalle bei Datenlücken | verbesserungsbedürftig | `row_steps()` nimmt den Abstand zum nächsten vorhandenen Zeitpunkt; ein fehlender Zeitschritt verlängert den Schritt davor. Fehlende Werte in vorhandenen Zeilen werden in `compare_element()` und `hours_beyond_limit()` richtig übersprungen | Intervall aus erwartetem Raster, begrenzt auf einen Schritt; Lücken als eigene Klasse; Tests mit dem Beispiel des Auftrags (110 % um 01:00, 02:00–03:00 fehlend) | variable Schrittweite der QDS |
| PDF-027 Messwert und Betriebszustand | verbesserungsbedürftig | `_magnitude()`: fehlender Wert = 0,0; `_classify()` unterscheidet „nur in REF“ als DEENERGIZED | Wertqualität getrennt führen (gemessen 0, außer Betrieb, spannungslos, nicht aufgezeichnet, fehlend, ungültig, nicht konvergiert, unbekannt) | ja |

## Phase 4 – Bewertungsmethodik

| Auftrag | Status | Ist-Zustand | Nächster Schritt, Abnahme | Nativ |
|---|---|---|---|---|
| PDF-001 Absolute und relative Bewertung | teilweise | Aussage A/B (Architektur 7.7), n-0 gegen n-0' (QDS), n-1 gegen (n-1)' (`compare_n1()`); feste Hintergrund-Außerbetriebnahmen im Referenznetz | Eigenständige absolute Bewertung je Zustand; Vergleiche n-0 ↔ n-1 und n-0' ↔ (n-1)' mit Vergleichbarkeitsprüfung | – |
| PDF-003 Differenziertes Gesamturteil | teilweise | Klassen OK … NOT_COMPARABLE vorhanden; `assess_case()`/`judge_cases()` | Drei Bewertungsebenen trennen; MARGIN_REDUCED getrennt. **Offene fachliche Entscheidung:** Zulässigkeit trotz bestehender n-1-Verletzungen – keine Freigaberegel implementieren | – |
| PDF-004 Überlastungsintensität | offen | Überlastungsdauer (`hours_beyond_limit()`, `violation_hours`) vorhanden, keine PP·h | `I_L` je Element, Episode, Fall, REF, Differenz; nach PDF-026 | – |
| PDF-005 Spannungsintensität | offen | Spannungsband 0,9–1,1 p.u. | `I_U_low`, `I_U_high` getrennt in p.u.·h | – |
| PDF-006 Episodenanalyse | teilweise | `build_episodes()`: Beginn/Ende über Zeilen, Dauer, Extremwert mit Zeitpunkt und REF-Wert, Status; endet bei fehlender Zeile | Eindeutige ID, zeitgleiche Differenz, Intensität, Ergebnisqualität, Zählwerte; Lückenregel aus PDF-026 | – |
| PDF-007 Reserven | teilweise | `_reserve()` in der Klassifikation | Minimale Reserve mit Zeitpunkt, größte Verschlechterung/Verbesserung, neu kritische Betriebsmittel | – |
| PDF-008 Zeitgleiche Verschärfung/Entlastung | teilweise | `compare_element()`: `coincident_delta` = größte Zunahme (Spannung: Betrag), `maxima_difference` getrennt | Auch größte zeitgleiche Abnahme mit Wertepaaren; Spannung gegen das Band bewerten | – |
| PDF-009 n-1-Intensitäten | offen | n-1-Statistik je Ausfall/Element/Zeitpunkt (`level_statistics()`) | Kennzahlen definieren; Studienzeitpunkt ≠ Dauer eines realen Ausfalls | – |

## Phase 5 – Modulare Berichtsstruktur

| Auftrag | Status | Ist-Zustand | Nächster Schritt, Abnahme | Nativ |
|---|---|---|---|---|
| PDF-002 Netzzustandsmatrix | offen | – | Tabelle der vier Zustände im Datenvertrag, Seite im Designer | Darstellung |
| PDF-014 Zusammenfassung | teilweise | `02_Overall.pg`, `overall_text()` | Neuaufbau nach PDF-001/003 | Rendering |
| PDF-015 Detailauswertungen | teilweise | Seiten für Leitungen, Transformatoren, Spannungen, n-1, Episoden, Zeit, Qualität | nach PDF-004 bis PDF-012 | Rendering |
| PDF-016 Technischer Nachweis | teilweise | Detailbericht ohne Kürzung (Regel: keine Limits) | Pflichtfelder je Befund prüfen; Top-N mit „angezeigt / gesamt“ | – |
| PDF-017 Datenvertrag | teilweise | `TABLES`, `REQUIRED_FIELDS`, `validate_payload()`, Version 7.3 | Je Feld Typ, Einheit, Bedeutung, Null-Semantik, Herkunft, Definition | – |
| PDF-028 Redundanzen | offen | drei Berichte (Haupt, Detail, Tabellen), zwei byte-gleiche Dictionaries | Inventar gemeinsamer Seiten und Datenquellen | – |
| PDF-029 Zentrale Vorlage | offen | archivierte `MASTER_GRIDLENS_*.mrt` unter `templates/archive/` | nach PDF-044 (Machbarkeit) | ja |
| PDF-030 Berichtsprofile | offen | – | Kapitelliste je Profil im Datenvertrag | ja |
| PDF-031 Kapitelkonfiguration im Fallmanager | offen | Einstellungsbereich *Report and run* vorhanden | Profilauswahl, Speicherung, Neu-Publikation ohne Neuberechnung (über *Evaluate kept run*) | GUI |
| PDF-032 Inhaltsverzeichnis, Seiten | offen | – | Machbarkeit in der integrierten Stimulsoft-Version | ja |
| PDF-033 Pflichtkapitel | offen | Qualitäts- und Methodikseiten vorhanden | Pflicht unabhängig vom Profil | ja |
| PDF-034 Gestaltungsstandard | offen | bestehende Regeln in den Erinnerungen (Farben fest, keine Relationen in Diagrammen) | Standard dokumentieren | ja |
| PDF-044 Native Stimulsoft-Tests | offen | lokale Prüfung mit Stimulsoft 2025.3.5 (`ui/stimulsoft_harness`) | kleiner Testbericht in PowerFactory | ja, nur nativ |

## Phase 6 – Berechnungsoptimierung

| Auftrag | Status | Ist-Zustand | Nächster Schritt, Abnahme | Nativ |
|---|---|---|---|---|
| PDF-019 n-1-Rechnungen | teilweise | Fälle mit gleichem Fingerabdruck teilen eine Rechnung; gleiche Zeitmengen teilen die n-1-Referenz (`references` in `calculate_n1_case()`); die geteilte Referenz wird je Fall erneut als `…_N1` kopiert | Vereinigungsmenge der Referenzzeitpunkte; unnötige Kopien vermeiden – nur mit Nachweis gleicher Bedingungen | Ergebnisgleichheit |
| PDF-020 QDS-Rechnungen | teilweise | Wiederverwendung gleicher Fälle; QDS-Zeitraum von der ersten bis nach der letzten Außerbetriebnahme (`set_qds_span()`) | Vor-/Nachlauf, getrennte Fenster – nur mit Gleichwertigkeitsnachweis | ja |
| PDF-021 Parallelisierung | teilweise | `enable_parallel_computation()` setzt `iEnableParal` je Lauf, zurückgesetzt und jetzt protokolliert; Probe `test_qds_parallel.py` | Laufzeit und Ergebnisgleichheit messen | ja, nur nativ |
| PDF-022 Berichtspublikation | teilweise | `publish_report()` mit Fortschrittsmeldung; Benchmark-Skript vorhanden; Zellen je Tabelle jetzt im Manifest | Benchmark in PowerFactory, Engpass bestimmen | ja |

## Phase 7 – Validierung und Abnahme

| Auftrag | Status | Ist-Zustand | Nächster Schritt, Abnahme | Nativ |
|---|---|---|---|---|
| PDF-024 Fachliche Regressionstests | teilweise | 842 Tests ohne Desktop je Laufzeit (tk und qt) plus 45 GUI-Tests, u. a. `test_classification.py`, `test_n1_core.py`, `test_reporting_core.py`, `synthetic_grid.py` | je Phase-3/4-Änderung synthetische Fälle mit berechenbaren Sollwerten | – |
| PDF-025 Native Validierung | offen | Proben unter `powerfactory_tests/` | Abnahmeplan schreiben; jede Prüfung als „synthetisch“ oder „nativ ausgeführt“ kennzeichnen | ja |

## Abschnitt 14 – Wiederverwendung erhaltener Ergebnisse

Vorhanden: Neuauswertung eines erhaltenen Laufs (`kept_runs()`, Fingerabdrücke
`plan_fingerprint()`/`reference_fingerprint()`), Wiederverwendung innerhalb
eines Laufs, Entscheidung durch den Ingenieur. Neu: `result_inventory.json`
je Lauf. Offen: Provenienz mit Modellstand, Solver-Version, Ergebnisvariablen
und Aufzeichnungsgrenzen je Ergebnisobjekt; Unterscheidung „erneute
Publikation“ und „geänderte Bewertungskriterien“.

## Offene fachliche Entscheidungen

1. Wann eine Freischaltung trotz bestehender n-1-Verletzungen als technisch
   zulässig gilt (PDF-003). Der Code gibt Befunde aus, keine Freigabe.
2. Intervallregel bei fehlenden Zeitschritten (PDF-026): Vorschlag – ein Wert
   steht höchstens für einen Schritt des erwarteten Rasters; der Rest ist
   „ohne Wert“ und zählt weder als Verletzung noch als sicher.
3. Behandlung von `_magnitude()` = 0 für fehlende Werte (PDF-027): Änderung
   wirkt auf APPLIED/NO EFFECT und auf den Nachlauf; vor der Umsetzung mit
   nativen Schaltzuständen abgleichen.

## Änderungen in 8.4.0

- Laufprotokolle je Run-ID (Architektur, Abschnitt 12.1).
- Rücksetzprotokoll für jeden geänderten Wert (Architektur, Abschnitt 4).
- Ergebnis je Phase und Gesamtergebnis; `RESTORE_FAILED` ist nie ein Erfolg.
- `_format_setting_value()` gibt ganze Zahlen exakt aus (vorher sechs
  Stellen: `20140501` → `2.01405e+07`, Epoch-Zeiten ebenso).
- Verschachtelte Zeitmessungen werden einmal gezählt.
