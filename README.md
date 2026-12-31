# Outage Assessment

Python-Skript für DIgSILENT PowerFactory 2026. Im Fallmanager werden Planungsfälle aus Planned Outages
zusammengestellt; das Skript rechnet je Fall eine quasi-dynamische Simulation (QDS) und auf Wunsch die
Contingency Analysis (n-1), vergleicht jeden Fall zum selben Zeitschritt mit einer Referenz und übergibt die
Auswertung als Tabellen an einen PowerFactory-Bericht.

Das Ergebnis ist eine technische Vorprüfung, keine Freigabe einer Außerbetriebnahme und kein Nachweis für
n-1-Sicherheit, Versorgungssicherheit, Schutzkoordination oder sichere elektrische Trennung.

## Stand

| Was | Wo |
|---|---|
| Startskript für PowerFactory | [outage-assessment/start_outage_assessment.py](outage-assessment/start_outage_assessment.py) |
| Programm (Package 9.1.2, Datenvertrag 7.5) | [outage-assessment/outage_assessment/](outage-assessment/outage_assessment) |
| Archiv: letzter Stand als ein Skript (8.15.4), wird nicht weiterentwickelt; rechnet ganz in PowerFactory, solange darin `EXTERNAL_PROCESSES = False` steht | [outage-assessment/main_qt.py](outage-assessment/main_qt.py) |
| Bericht, nur Tabellen | [designer-pages/MASTER_OUTAGE_ASSESSMENT_TABLES](designer-pages/MASTER_OUTAGE_ASSESSMENT_TABLES), Quelle: [designer-pages/EXPORT/ex.pg](designer-pages/EXPORT/ex.pg) |
| Tests | [tests/](tests) |
| Proben für PowerFactory | [powerfactory_tests/](powerfactory_tests) |
| Fenster-Vorschau und lokaler Stimulsoft-Renderer | [ui/](ui) |

## Dokumentation

- [docs/tool-dokumentation.html](docs/tool-dokumentation.html): was das Programm tut, Schritt für Schritt, mit Prozesslandkarte.
- [docs/callflow.html](docs/callflow.html): Aufrufablauf mit allen Funktionen, Ein- und Ausgaben.
- [docs/best-practices.html](docs/best-practices.html): gemessene Laufzeiten und Empfehlungen.
- [CHANGELOG.md](CHANGELOG.md): Änderungen je Version. [todos/](todos/README.md): offene Punkte.

Die übrigen Dokumente unter [docs/de/](docs/de) sind teils älter (Publisher 8.9), außer
[FALLMANAGER.md](docs/de/FALLMANAGER.md) und [UI_DESIGN.md](docs/de/UI_DESIGN.md). Formeln und PowerFactory-Grundlagen gelten
weitgehend, Versionsangaben und einzelne Regeln nicht.

## In PowerFactory einrichten

1. Projekt und Studienfall aktivieren; `ComStatsim` mit Zeitraum, Zeitschritt und Ergebnisvariablen für
   Auslastungen und Spannungen konfigurieren.
2. Nur [`start_outage_assessment.py`](outage-assessment/start_outage_assessment.py) auf den PowerFactory-Rechner kopieren,
   als Skriptdatei des `ComPython` unter dem zugehörigen `IntReport` eintragen und ausführen. Alternativ den Inhalt direkt
   in dieses `ComPython` einfügen. Beim ersten Start holt das Skript den Code mit Git nach
   `<Installationsordner>\source`. Es legt unter `<Installationsordner>\runtime` eine venv für die
   Python-Version und Architektur von PowerFactory an, sobald ein gewähltes Verfahren NumPy oder SciPy braucht und sie im
   Python von PowerFactory fehlen. Der Fallmanager
   öffnet sich mit dem PyQt im Python von PowerFactory; fehlt es, installiert das Skript PyQt6 dort und wartet darauf. Folgeläufe verwenden die lokale Installation wieder und holen vorher den neuesten Stand. Ist der Server nicht
   erreichbar, startet der vorhandene. Geänderte Dateien in `source` überschreibt das Skript nicht.
   Der Installationsordner ist `Outage-Assessments` im Benutzerordner (`%USERPROFILE%`); ein anderer lässt sich oben im
   Startskript bei `INSTALL_FOLDER` eintragen. Eine vorhandene Installation wird
   weiterverwendet, wo sie liegt, wenn `ComPython` das Startskript aus ihrem Ordner `source` startet.
   Danach einmal als Skriptdatei des `ComPython`
   `<Installationsordner>\source\outage-assessment\start_outage_assessment.py` eintragen: Dann
   aktualisiert sich auch das Startskript, und im `ComPython` ist nichts mehr zu kopieren. Eine neue Fassung des
   Startskripts selbst wirkt ab dem Start nach dem, der sie geholt hat.
   Das Werkzeug rechnet vollständig in PowerFactory. Mit `EXTERNAL_PROCESSES = True` in
   [config.py](outage-assessment/outage_assessment/config.py) laufen n-1-Vergleich, HTML-Bericht und Einrichtung in eigenen
   Python-Prozessen daneben. Das ist bei großen n-1-Studien deutlich schneller, braucht aber mehr Arbeitsspeicher.
3. Im Fallmanager Planungsfälle, Referenz, Berechnungsarten und Netzfilter prüfen und starten.
4. Vorlage laden. Am schnellsten als eine Datei: `.venv/bin/python ui/pack_report.py` packt Dictionary und alle Seiten
   nach `output/report/MASTER_OUTAGE_ASSESSMENT_TABLES.mrt`; im Stimulsoft-Designer diese Datei öffnen. Das ersetzt die
   ganze Vorlage, Änderungen aus dem Designer also vorher in die `.pg`-Seiten übernehmen. Ohne die Datei: zuerst das
   `.dct`-Dictionary, dann die `.pg`-Seiten in Dateinamenreihenfolge laden. Skript und Vorlage immer zusammen
   aktualisieren.
5. Nach erfolgreicher Veröffentlichung den Bericht über `IntReport` erzeugen.

Für die Ersteinrichtung braucht der Rechner Git im `PATH`, Zugriff auf das Git-Repository und auf den konfigurierten
Paketindex sowie ein zur PowerFactory-Installation passendes Python ab 3.11 mit `venv` und `pip`. Standardmäßig verwendet
der Starter den Branch `main`. Vor dem ersten Start die Adresse des Azure-DevOps-Repositorys oben im Starter bei
`REPOSITORY_URL` eintragen; ein anderer Branch geht über `REPOSITORY_REF`. Git verwendet seine vorhandene Anmeldung. Falls der Starter das
passende `python.exe` am Standardpfad nicht findet, lässt sich der Pfad unter `PYTHON_EXECUTABLE` eintragen. Eine bereits
bereitgestellte Codekopie kann neben dem Starter liegen oder über `PACKAGE_FOLDER` gewählt werden.

Das Protokoll steht im Ausgabefenster von PowerFactory. Fallkonfigurationen liegen unter `~/OutageAssessment/cases`.
Der HTML-Bericht ist standardmäßig aktiviert und lässt sich im Fallmanager in Schritt 3 abschalten. Er liegt im dort
gewählten Ordner. Bei leerem Feld liegt er in `<Installationsordner>\<Studienname>`, bei einer eigenen Codekopie in
`~/Outage-Assessments/<Studienname>`. Ohne Studiennamen wird der Projektname verwendet.
Der HTML-Bericht und der n-1-Hilfsprozess verwenden die venv aus Schritt 2, sobald sie vollständig eingerichtet ist.
Der HTML-Bericht verwendet für die Zwischenzeit das Basis-Python. Die n-1-Methode *Flow estimate* wartet nach der
Fallauswahl bei Bedarf auf NumPy und SciPy. Das Setup-Protokoll liegt unter `<Installationsordner>\runtime`, das
HTML-Protokoll unter `~/OutageAssessment/reports`.
Berechnete `ElmRes`-Kopien bleiben im Studienfall (`OA_<Zeitstempel>_<Studie>_<Fall>`).

## Vorschau und Tests

```sh
./show_gui.sh                        # Fallmanager mit fiktiven Daten, ohne PowerFactory
.venv/bin/python -m pytest -q        # Tests; native GUI-Tests nur mit --run-gui
.venv/bin/python -m ruff check .
.venv/bin/python ui/render_demo.py   # Seiten mit erfundenen Daten rendern (braucht gültige Stimulsoft-Lizenz für ein lesbares PDF)
.venv/bin/python ui/build_html_example.py  # Beispiel des HTML-Berichts mit erfundenem Netz nach output/html-bericht/
.venv/bin/python ui/build_callflow.py  # docs/callflow.html (Aufrufablauf, Ein- und Ausgaben) aus dem Code neu erzeugen
```

`pack_report.py` und `render_demo.py` brauchen .NET und das lokale `ui/stimulsoft_harness` (nicht in Git).

Unter Windows: `.\run_tests.ps1` (nutzt `..\.venv`). Die Testwerkzeuge stehen als Gruppe `dev` in
[pyproject.toml](pyproject.toml). Die CI ([azure-pipelines.yml](azure-pipelines.yml)) führt Ruff und die Tests ohne
Desktop aus.

## Hilfsskripte für PowerFactory

Diese Skripte gehören nicht zur Auslieferung. Jedes wird vollständig in ein
eigenes `ComPython` eingefügt; ihre Ausgabe nennt Projektdaten und ist nur
lokal zu verwenden (Ausnahme: `inspect_contingency_interface.py`).

| Skript | Zweck |
|---|---|
| [powerfactory_tests/probe_n1_and_topology.py](powerfactory_tests/probe_n1_and_topology.py) | prüft Schritt für Schritt, was n-1, die Rechenmethoden und der Topologiefingerprint in PowerFactory tun |
| [powerfactory_tests/benchmark_n1.py](powerfactory_tests/benchmark_n1.py) | vergleicht volle AC-Rechnung, natives und eigenes Screening für 1 Tag, 1 Woche und 1 Jahr ([Vorgehen](docs/n-1-befunde-und-vorgehen.md)) |
| Probe: erkennt der Topologiefingerprint eine Änderung? (nimmt kurz eine Leitung außer Betrieb) | [powerfactory_tests/probe_topology_fingerprint.py](powerfactory_tests/probe_topology_fingerprint.py) |
| [powerfactory_tests/preview_pyqt_dialog.py](powerfactory_tests/preview_pyqt_dialog.py) | prüft, ob ein PyQt-Fenster aus PowerFactory startet (eigener Prozess; `PYTHON_EXECUTABLE`, Protokolle unter `~/OutageAssessment/logs`) |
| [powerfactory_tests/inspect_planned_outages.py](powerfactory_tests/inspect_planned_outages.py) | zeigt, wie PowerFactory Planned Outages abbildet |
| [powerfactory_tests/inspect_network_scope.py](powerfactory_tests/inspect_network_scope.py) | zeigt, welche Elemente der Netzfilter bewertet und auslässt |
| [powerfactory_tests/inspect_result_data.py](powerfactory_tests/inspect_result_data.py) | liest ein `ElmRes` vollständig aus ([docs/RESULT_EXPLORER.md](docs/RESULT_EXPLORER.md)) |
| [powerfactory_tests/run_main_qt_inside.py](powerfactory_tests/run_main_qt_inside.py) | rechnet mit unverändertem `main_qt.py` ganz in PowerFactory, ohne eigenen Python-Prozess; Referenz, gegen die derselbe Fall mit dem Package verglichen wird |
| [powerfactory_tests/compare_versions.py](powerfactory_tests/compare_versions.py) | rechnet die gespeicherten Fälle abwechselnd mit `main_qt.py` und dem Package, bei gleichen Einstellungen, und meldet Unterschiede in Ergebnissen und Laufzeiten |
| [powerfactory_tests/compare_result_objects.py](powerfactory_tests/compare_result_objects.py) | vergleicht selbst gerechnete QDS-`ElmRes` (Referenz, Fälle mit Ausfällen) Wert für Wert mit den Kopien `OA_<stamp>_<Fall>`; Paare und Toleranzen oben im Skript; kurzer deutscher Bericht (Zeitraum, freigeschaltete und fehlende Betriebsmittel, größte Abweichungen) und vollständige CSV-Dateien unter `~/OutageAssessment/result_comparisons` |
| [powerfactory_tests/inspect_qds_topology.py](powerfactory_tests/inspect_qds_topology.py) | zeigt, ob PowerFactory Schalthandlungen der QDS ausgibt: Planned-Outage-Optionen, lesbares Ausgabefenster, Schalter-Zustandsvariablen; optional (`EXECUTE_QDS`) ein QDS-Lauf mit aufgezeichneten Schalterzuständen, danach alles zurückgesetzt |
| [powerfactory_tests/check_qds_recording.py](powerfactory_tests/check_qds_recording.py) | zeigt, wo die QDS ihre Variablen aufzeichnet |
| [powerfactory_tests/test_elmres_default_variables.py](powerfactory_tests/test_elmres_default_variables.py) | prüft `ElmRes.butdefault` auf einer temporären Konfigurationskopie, ohne Berechnung; protokolliert technische Attribute und Variablenauswahlen ohne Objektnamen oder Pfade |
| [powerfactory_tests/inspect_qds_period.py](powerfactory_tests/inspect_qds_period.py) | zeigt, welchen QDS-Zeitraum Outage Assessment liest und aus welchem `ComStatsim` |
| [powerfactory_tests/inspect_contingency_interface.py](powerfactory_tests/inspect_contingency_interface.py) | beschreibt die Contingency-Schnittstelle ohne Projektdaten |
| [powerfactory_tests/run_contingency_checks.py](powerfactory_tests/run_contingency_checks.py) | rechnet eine kleine Contingency Analysis auf einer Projektkopie; standardmäßig aus |
| [powerfactory_tests/benchmark_report_writes.py](powerfactory_tests/benchmark_report_writes.py) | misst, wie schnell ein `IntReport` Zellen schreibt |
| [powerfactory_tests/test_qds_parallel.py](powerfactory_tests/test_qds_parallel.py) | ermittelt QDS-Parallelparameter über den Attributkatalog; standardmäßig nur lesend, optional mit Konfigurationstest und QDS |

Für den `butdefault`-Test einen Studienfall mit vorhandener `ComStatsim` und
gebundenem `ElmRes` aktivieren und das Skript vollständig als separates
`ComPython` ausführen. `TEST_BUTTON=True` schreibt `butdefault=1` auf eine
temporäre Konfigurationskopie und entfernt sie danach; die ursprüngliche
Variablenauswahl und Ergebnisbindung werden auf Unverändertheit geprüft.
`DEFAULT_VARIABLES_ADDED` bestätigt alle vier benötigten klassenweiten Auswahlen,
`PARTIAL_SELECTION_CHANGE` nur eine Teilwirkung und `NO_SELECTION_CHANGE` keine
Wirkung auf `IntMon`/`vars`. Die tatsächliche Ergebnisaufzeichnung wird dabei nicht
getestet. `TEST_BUTTON=False` liest ausschließlich das vorhandene Ergebnisobjekt.

Für den Paralleltest einen Studienfall mit fertig konfigurierter QDS aktivieren
und `powerfactory_tests/test_qds_parallel.py` vollständig als separates
`ComPython` ausführen. Standardmäßig sind `INSPECT_ONLY=True` und
`EXECUTE_QDS=False` eingestellt: Es wird nichts geändert oder berechnet.
Die Probe fragt PowerFactory über `GetAvailableAttributesAsJson` beziehungsweise
`GetAvailableAttributes` nach den tatsächlichen Eingabeattributen. Sie zeigt
deren Namen und Beschreibungen; für Paralleloptionen einschließlich „Min Cases“
und „Block Size“ auch die aktuellen numerischen Werte. Der vom Anwender genannte
Schalter `iEnableParl` wird zusätzlich gezielt gelesen. Nicht verfügbare
Katalogmethoden, fehlende Objekte und nicht lesbare Werte werden getrennt
protokolliert. Auch wenn der Schalter nicht gefunden wird, läuft die Diagnose
weiter. Textwerte und Objektverweise aus dem Projekt werden nicht ausgegeben.

Erst nach Prüfung des Logs `PARALLEL_ATTRIBUTE` auf den bestätigten Namen setzen
und mit `INSPECT_ONLY=False` den Konfigurationstest aktivieren. Dieser prüft
`PARALLEL_VALUE=1` und `REQUESTED_WORKERS=2` per Rücklesen und stellt die
ursprünglichen Einstellungen wieder her. Mindestfallzahl und Blockgröße werden
zunächst nur gelesen; ihre Namen und geeigneten Sollwerte müssen aus dem echten
Log bestätigt werden. Nur mit zusätzlich `EXECUTE_QDS=True` läuft eine komplette
QDS über den bereits konfigurierten Zeitraum; dabei können vorhandene Ergebnisse
überschrieben werden. Geänderte Parameter, Prozessanzahl und Studienzeit werden
auch bei Fehlern zurückgesetzt und kontrolliert; Ergebnisse bleiben bestehen.
`REQUESTED_WORKERS=-1` fordert alle verfügbaren Kerne an; akzeptiert wird die
Anforderung nur bei übereinstimmendem Rücklesewert.

Die Probe sucht den vorhandenen `SetParalman` im Konfigurationsordner. Falls
dieser nicht eindeutig zugänglich ist, den vorhandenen Parallel Computing
Manager als externes Objekt `parallel_manager` am `ComPython` hinterlegen.
Im Diagnoselog stehen `METHOD`, `CATALOG`, `ATTRIBUTE` und `VALUE`, beim
Konfigurationstest zusätzlich `REQUEST`, `BEFORE`, `SET`, `VERIFIED`, `EXECUTE`
und `RESTORE`. Für die anschließende Anpassung von `main_qt.py` die
gesamte Ausgabe von `[QDS parallel probe] BEGIN` bis `END` einschließlich der
PowerFactory-Berechnungsmeldungen weitergeben. Ein Rückgabecode 0 und passende
Einstellungen belegen allein noch keine tatsächliche parallele Ausführung.

## Grenzen der Aussage

- Eigene Termine eines Falls gelten nur für den Lauf: Gerechnet wird mit einer vorübergehenden Kopie der geplanten
  Außerbetriebnahme, das Original bleibt unverändert.
- Bei (n-1)′ ist ein Betriebsmittel nur in seinem eigenen Fenster freigeschaltet, nicht im ganzen Fall.
- Ein Zeitschritt ohne Ergebnis zählt nie als eingehalten. Er steht als offen im Bericht, der Fall ist unvollständig.
- n-1-Ergebnisse werden vollständig eingelesen; Speicherbedarf und Laufzeit
  hängen vom Modell ab.
- Tabellenbegrenzungen werden im Bericht ausgewiesen; die Statistik wird vor
  der Begrenzung berechnet.
- Das Spannungsband 0,9–1,1 p.u. ist ein Vorschlag und für das Netz zu
  bestätigen.
