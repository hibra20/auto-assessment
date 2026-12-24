# Aktuell: n-1 zum Laufen bringen, dann PDF, dann Umbau und Optimierung

Stand 23.12.2026, `main_qt.py` 8.3.15 (nicht committet). Dieses Repo ist führend: Wie gerechnet wird, wird hier
entschieden. Das Repo `grid-analysis-dashboard` zieht die Rechnung nach (`powerfactory/TODO.md` dort).

## Nächster Schritt n-1 (Stand 24.12.2026)

Vorgehen „Stunden-Rangfolge“: `docs/n-1-rangfolge-vorgehen.html` (nicht umgesetzt).

- [x] Testskript `powerfactory_tests/benchmark_n1_variants.py`.
- [ ] Testskript in PowerFactory ausführen und Ausgabe sichern.
- [ ] Entscheidung: Variante, Zahl der Versuche, Überlastdauer nötig?
- [ ] Einbau, volle AC-Rechnung bleibt zum Vergleich.

## Vorgaben

- Der Anwender bedient nur die GUI. Alles, was eine Rechnung braucht (Methode, Parallelrechnung, Ergebnisvariablen,
  Zeitraum), setzt das Skript selbst und stellt es danach wieder her.
- Keine Obergrenzen für Berechnungen. Einzige Grenze: höchstens 5 Fälle im Case-Manager.
- Rechenzeit hat hohe Priorität, der Fokus liegt auf den Zeiten mit Freischaltungen. Spannung im n-1 hat vorerst keine
  Priorität.
- Fehlende Werte sind nie 0. Nichts kürzen.
- Commits und Uploads macht nur Hadi.

## Reihenfolge

| Stufe | Inhalt | Beginnt, wenn |
|---|---|---|
| 1 | n-1 läuft in PowerFactory durch und stimmt | jetzt |
| 2 | n-1-Ergebnisse im PDF | Stufe 1 erledigt |
| 3 | Getrennte modulare Version, Messvergleich | Stufe 1 erledigt (früherer Beginn: offene Frage, siehe unten) |
| 4 | Optimierungen in der modularen Version | Stufe 3 steht |
| 5 | Methodenwahl REF / P / E | n-1-Grundfunktionen laufen (Stufen 1 und 2) |

Offene Entscheidung: Mit dem Aufteilen warten, bis der n-1-Lauf mit 8.3.12 durch ist? Empfehlung: warten, sonst sind
Fehlerkorrekturen an zwei Stellen nötig.

---

## Stufe 1: n-1 läuft und stimmt

### 1.1 Lauf mit 8.3.12 (Hadi)

- [ ] Zuerst mit einem kurzen Fenster: nur `NE_04_Site NE_Trf_G7` (3 h). Die Fälle mit `NE_L1`/`NE_L2` (je rund 610 h)
      sind 247 000 Lastflüsse.
- [ ] `outage-assessment/main_qt.py` in PowerFactory ausführen, derselbe Fall wie am 23.12. (`NE_04_Site NE_Trf_G7`,
      3 h, und `NE_L2`, 611 h).
- [ ] Ausgabe ab „STEP 4/7“ bis zum Ende der n-1-Auswertung sichern. Die Zeilen zu den Berichtstabellen werden nicht
      gebraucht.

Erwartet:

- Jede Zeile beginnt mit `[OA 8.3.13]`; je Sweep eine Zeile vor und nach dem Lauf.
- Zwei Fensterblöcke (3 und 611 Zeitschritte), Ergebnisobjekte `…_N1`, `…_N1_2`, `…_N1P`, `…_N1P_2`.
- Kein Abbruch wegen „unreadable or duplicate contingency row“ und keine 2000er-Grenze.

Grobe Schätzung der Rechenzeit: 4 Minuten für beide Sweeps (nicht gemessen).

### 1.1a Eigene Termine und Zeitschritt (8.3.15, in PowerFactory ungeprüft)

- [ ] Fall mit eigenem Start/Ende rechnen: Im Log muss „Own dates of … as the temporary planned outage 'OA_OWN_…'“
      stehen und die Prüfung „Outage … APPLIED“ melden. Danach liegt kein `OA_OWN_`-Objekt mehr im Ausfallordner und
      die ursprüngliche Freischaltung ist unverändert.
- [ ] Prüfen, ob PowerFactory `AddCopy` eines `IntPlannedout` mit denselben Betriebsmitteln zulässt (sonst meldet der
      Fall einen Fehler).
- [ ] Einstellung „Simulation time step“ auf 15 (ganze Minuten, siehe `testcases.md`): Zahl der Zeitschritte im Log vervierfacht, ComStatsim danach wie
      vorher.

### 1.2 Ergebnis prüfen

- [ ] Ein Zeitpunkt liefert dasselbe Ergebnis, ob der Sweep am Blockanfang oder weit davor beginnt (Probe: zwei Sweeps
      mit verschiedenem Start, Werte eines gemeinsamen Zeitpunkts vergleichen).
- [ ] Stichprobe: einen Ausfall und Zeitpunkt von Hand in PowerFactory rechnen und mit dem Berichtswert vergleichen.
- [ ] Nicht konvergierte Fälle und fehlende Ergebniszeilen werden unterschieden.
- [ ] Gepaart wird je Kontingenz, Betriebsmittel, Zeitpunkt und Kriterium.
- [ ] Klären, ob (n-1)′ auch außerhalb der Freischaltfenster gerechnet werden soll (W3 in
      [offen-aus-8.9.md](offen-aus-8.9.md)).

### 1.3 Auffälligkeiten aus dem Lauf vom 23.12.

- [ ] Warnung „`NE_L2` stays in effect after its window“ prüfen. Vermutung: falsch. Die QDS endet bei 18:00, genau am
      Fensterende, obwohl sie einen Schritt danach enden soll; vermutlich rechnet PowerFactory den Zeitpunkt `endTime`
      nicht mit (beim Sweep und im Benchmark so beobachtet). Falls bestätigt: Periodenende der QDS um einen Schritt
      verlängern und Test ergänzen.
- [ ] Viele kurze Fenster (zum Beispiel täglich) ergeben viele Läufe und viele `_N1_<n>`-Objekte: Laufzeit messen und
      die Schwelle `N1_BRIDGED_STEPS` (heute 4, geschätzt) danach festlegen.
- [ ] Parallelrechnung der Contingency Analysis: `iEnableParal` greift erst ab `minCntcyAC` = 100 Kontingenzen.
      `iEnableParalTS` startet 3 Prozesse und brauchte für 3 Zeitpunkte 14,4 s statt 0,33 s. Für lange Sweeps messen.

### 1.4 Fehlschlagende Tests (20)

Stand: 731 bestehen, 20 schlagen fehl, 1 übersprungen. Die 20 schlugen schon vor den Änderungen vom 23.12. fehl (sie
prüfen Funktionen, die dem Stand `main_qt.py` 8.3.x fehlen).

- [ ] Je Test entscheiden: Funktion nachbauen oder Test entfernen. Nicht gesammelt löschen.
  - `tests/test_data_quality.py` (6): unvollständige Zustände und fehlende Referenzwerte.
  - `tests/test_outage_assessment_report.py` (5): tote Knoten, fehlende Lasten, Tabellenvertrag.
  - `tests/test_cases.py` (4): mehr als sechs Fälle, Referenzwerte, Elemente ohne Zeitreihe.
  - `tests/test_reporting_core.py` (4): n-1-Intensität und Summenkurve.
  - `tests/test_settings.py` (1): Studienname im Namen der Ergebnisobjekte.

---

## Stufe 2: n-1-Ergebnisse im PDF

Der Ingenieur soll je Fall sehen, was die Freischaltung an der n-1-Lage ändert.

- [x] Vorhandene n-1-Tabellen und Felder des Skripts erfassen.
- [x] Entwurf abstimmen, bevor Seiten gebaut werden:
  - Übersicht je Fall: neu, verschlechtert, verbessert, behoben.
  - Je verletztem Betriebsmittel: n-1 und (n-1)′ mit maßgebender Kontingenz, Zeitpunkt, Wert, Grenze, Änderung.
  - Fehlende und nicht bewertbare Ergebnisse sichtbar.
- [ ] Überwiegend Tabellen, keine Diagramme und Erklärsätze. Übersicht und Details zählen gleich; nichts kürzen.
- [ ] Seiten in `designer-pages/MASTER_OUTAGE_ASSESSMENT_TABLES` ergänzen, lokal mit `ui/stimulsoft_harness` rendern.
- [ ] PDF in PowerFactory erzeugen und die Dauer messen.

---

Stand 24.12.2026 (8.7.0, Vertrag 7.4): Seite `08_Contingency.pg` und n-1-Zeile in der Fallübersicht sind gebaut und lokal
kompiliert.

- [ ] In PowerFactory mit echtem n-1-Lauf prüfen: Zahlen, Layout, lange Tabellen über mehrere Seiten.
- [ ] Lokale Stimulsoft-Testlizenz ist abgelaufen: lokale PDFs zeigen nur "Your trial is over!".

## Stufe 3: Getrennte modulare Version

`main_qt.py` bleibt unverändert der Vergleichsstand (außer Fehlerkorrekturen). Die Optimierungen kommen nur in die
neue Version, damit ihre Wirkung messbar ist.

### 3.1 Aufteilen ohne Verhaltensänderung

- [ ] Neuer Ordner neben `outage-assessment/`, kein eigener Branch.
- [ ] Zuschnitt: Einstellungen · PowerFactory-Zugriff und Zustandswiederherstellung · QDS · Contingency Analysis ·
      Ergebnisse lesen · Bewertung n-0 · Bewertung n-1 · Berichtstabellen und Publikation · GUI · Laufzeitmessung.
      Die Zerlegung des Dashboards (`gridlens_parts/`) kann als Vorlage dienen.
- [ ] Ein Startskript für das ComPython-Objekt, das den Ordner in `sys.path` aufnimmt.
- [ ] Prüfen, ob PowerFactory beim erneuten Ausführen geänderte Module neu lädt; sonst Modul-Cache leeren.
- [ ] Die vorhandenen Tests laufen gegen beide Versionen.

Fertig, wenn beide Versionen bei gleichen Eingaben dieselben Berichtstabellen liefern.

### 3.2 Initialisierung in PowerFactory

- [ ] Skript, das alle nötigen Pakete in die Python-Umgebung von PowerFactory installiert.
- [ ] Bei Bedarf den Code aus einem Azure-DevOps-Clone zur Verwendung holen.

### 3.3 Messvergleich

- [ ] Vergleich der Berichtstabellen beider Versionen Zelle für Zelle.
- [ ] Laufzeiten nebeneinander: QDS, Sweeps, Ergebnisse lesen, Bewertung, Publikation, gesamt.
- [ ] Speicherspitze je Version.
- [ ] Rohergebnisse einmal aus PowerFactory exportieren, damit Lesen und Bewerten auch ohne PowerFactory messbar sind.
- [ ] Benchmarkfälle: 24 h, 168 h, 8760 h; verschiedene Netzgrößen, Fallzahlen und Ausfalllisten; dicht und dünn
      besetzte Ergebnisse; fehlende Werte; nicht konvergierte Lastflüsse; Überlast und Spannungsbandverletzung;
      überlappende Fenster.

---

## Stufe 4: Optimierungen (nur in der modularen Version)

Grundsatz: gleiche fachliche Ergebnisse, gleiche Zeitauflösung, gleiche Ausfall- und Elementlisten, gleiche Grenzwerte
und Berichtsinhalte. Jede Beschleunigung wird gemessen oder ausdrücklich als Schätzung bezeichnet. Alte Funktionen erst
entfernen, wenn Vergleichstests dieselben Ergebnisse belegen.

Messwerte als Ausgangspunkt (Lauf vom 23.12., 37 s, ohne n-1): QDS 17 s, Vergleich mit der Referenz 17 s, Ergebnisse
lesen 0,7 s, Freischaltungsprüfung 0,3 s, Publikation 0,2 s.

### 4.1 n-1 zeitschrittweise auswerten (höchste Priorität)

Heute lädt `load_n1` jeden Sweep vollständig in Dictionaries, Referenz und Szenario gleichzeitig. Schätzung für den
Testfall 2 bis 3 GB, für ein Jahr über 30 GB.

- [ ] Je Zeitpunkt: Referenz lesen, Szenario lesen, vergleichen, Statistik und Episoden fortschreiben, Rohdaten
      freigeben. `SweepReader` gibt es schon.
- [ ] Mehrere Fensterblöcke und wiederverwendete Referenzen berücksichtigen.
- [ ] Werte innerhalb der Aufzeichnungsgrenzen zählen statt je Zelle ein Dictionary-Eintrag, soweit ihre Bedeutung
      sicher ist.
- [ ] Bei sehr vielen Befunden einen blockweise geschriebenen lokalen Zwischenspeicher prüfen.
- [ ] Prüfung des freien Speichers auch für n-1 (heute nur für die QDS).

### 4.2 n-1 in einem Durchlauf

`evaluate_n1_case` ruft `level_statistics`, `compare_n1` und `compare_scenario` nacheinander auf denselben Daten auf.

- [ ] Ein Durchlauf für Referenz- und Szenariostatistik, Klassifizierung, Extremwerte, kritische Betriebsmittel,
      Ausfälle und Zeitpunkte, Verletzungsepisoden und Datenqualität.

### 4.3 n-0-Vergleich

In PowerFactory 17 s (früherer Lauf: 53 s von 90 s), lokal mit gleich viel künstlichen Daten (100 Elemente,
2951 Zeitschritte) etwa 1 s. **Ursache unbekannt.**

- [ ] Zuerst messen: `compare_case` in PowerFactory mit `cProfile`, einmal mit künstlichen, einmal mit echten Daten.
      Daraus folgt, ob es an der Python-Umgebung oder an den Daten liegt.
- [ ] Danach je nach Befund: weniger Durchläufe je Zeitreihe (`compare_element`, `row_statistics`, `_spill_rows`,
      `reconcile_statuses`), Parameter einmal berechnen, keine Listenkopien.
- [ ] NumPy nur, wenn ein Vergleich auf denselben Daten den Nutzen zeigt.

### 4.4 Ergebniszellen mit Lücken lesen

`_n1_column` liest je Spalte in einem Zug und fragt zweifelhafte Zellen einzeln mit `GetValue` ab. Bei
Aufzeichnungsgrenzen sind das viele Zellen.

- [ ] Probe: `GetFirstValidObject` / `GetNextValidObject` gegen `GetColumnValues` + `GetValue` vergleichen (Zeit,
      Rückgabecodes, Vollständigkeit). Verfügbarkeit in PowerFactory 2026 ist noch nicht belegt.
- [ ] Erst danach den Leser umbauen. Unterscheidbar bleiben: berechnet, echter Nullwert, nicht aufgezeichnet, nicht
      lesbar, nicht anwendbar, Rechnung fehlgeschlagen.

### 4.5 Gemeinsame n-1-Referenz über überlappende Fenster

Heute wird die Referenz nur bei identischen Zeitpunkten wiederverwendet.

- [ ] Referenz einmal über die Vereinigung aller Zeitpunkte rechnen (W1 in `offen-aus-8.9.md`), Voraussetzung ist 1.2.
- [ ] Gleiche Bedingungen prüfen: Netz, Studienfall, feste Freischaltungen, Ausfallliste, Einstellungen,
      Aufzeichnungsgrenzen.
- [ ] Unnötige Kopien und doppeltes Lesen der Referenz vermeiden.

### 4.6 Publikation des Berichts (niedrig, bei dir 0,2 s)

- [ ] Bei großen Berichten messen. Nur belegte Schnittstellen für gesammeltes Schreiben nutzen, sonst die Schleife
      verschlanken. Datenvertrag bleibt.

### 4.7 Kleinere Punkte

- [ ] `_missing_times`: quadratische Suche durch linearen Abgleich ersetzen, Toleranz und Fehlermeldung bleiben
      (bei 8760 Zeitpunkten spürbar).
- [ ] `outage_effects`: keine Liste aller Elemente × Zeitschritte aufbauen, sondern abbrechen, sobald die Antwort
      feststeht.
- [ ] Objektnamen, -schlüssel, Klassen, Netze, Nennspannungen je Lauf zwischenspeichern.
- [ ] Aufwendige Diagnosetexte nur bei aktivem Log-Level berechnen.
- [ ] `ScenarioAggregate._record`: prüfen, ob Sammeln und einmal Sortieren den Heap ersetzen kann.
- [ ] `StateGuard.set`: nicht schreiben, wenn der Wert schon stimmt; Wiederherstellung bleibt geprüft.
- [ ] GUI: nur geänderte Teile neu aufbauen (Tabellen, Vorschau, Topologieleiste).

### 4.8 Laufzeitmessung erweitern

`RunStats` und die Zusammenfassung am Ende des Laufs gibt es.

- [ ] Zusätzlich: Zahl der `GetValue`- und `GetColumnValues`-Aufrufe, angeforderte und gerechnete n-1-Zeitpunkte,
      wiederverwendete Referenzen, Speicherspitze, geschriebene Berichtszellen.
- [ ] Gemessene Rechenzeit von abgeleiteten Fallzahlen getrennt ausweisen.

### 4.9 Später, nur bei nachgewiesenem Nutzen

- [ ] Bewertung in einem eigenen Prozess außerhalb von PowerFactory (NumPy, Polars, DuckDB, Parquet) gegen
      optimiertes Python in PowerFactory messen, einschließlich Export und Rückimport.

---

## Stufe 5: Methodenwahl REF / P / E

Entschieden: Die Wahl zwischen P und E kommt in jedem Fall, aber erst wenn die n-1-Grundfunktionen laufen. REF
(jeder Ausfall in AC) bleibt Standard. Befunde: [docs/n-1-befunde-und-vorgehen.md](../docs/n-1-befunde-und-vorgehen.md).

- [ ] Auswahl als Einstellung, sichtbar im Case-Manager; das Skript setzt `iopt_Linear` usw. selbst.
- [ ] P (DC-Screening in PowerFactory): Ergebniszeilen gibt es nur für nachgerechnete Ausfälle. Die übrigen Zellen
      müssen als „unter der Schwelle“ aufgefüllt werden, sonst wird eine neue Verletzung in (n-1)′ übersehen, wenn der
      Ausfall in n-1 herausgefiltert war.
- [ ] P: klären, was in `p_rescnt` und was in `p_rescntDC` steht; mit `screeningMeth` = 1 vergleichen.
- [ ] P und E bewerten bei herausgefilterten Ausfällen nur die Auslastung, keine Spannung. Das muss im Bericht stehen.
- [ ] E: Erzeuger-, Last- und netztrennende Ausfälle weiter in AC rechnen (im Testnetz etwa 77 von 101), E spart dort
      wenig. Stichleitungen ließen sich zusätzlich schätzen.
- [ ] E: Netzmodell je Menge aktiver Freischaltungen; bei Schaltern oder Sammelschienen in der Freischaltung in AC.
- [ ] Jede Methode gegen REF auf übersehene Verletzungen prüfen, bevor sie angeboten wird.

`iopt_Linear` (per Probe, 23.12.): 0 = AC, 1 = DC, 2 = AC linearisiert, 3 = DC-Screening mit AC für kritische Fälle.
`copt_Linear` ist nicht schreibbar.

Benchmark bisher (50 Kontingenzen): 1 Tag REF 9 s, P 3 bis 7 s; 1 Woche REF 32,9 s, P 25,6 s; 1 Jahr REF 843 s,
P 980 s und 5 von 38 790 Werten fehlten. E hat noch keine Zahlen.

- [ ] `powerfactory_tests/benchmark_n1.py` erneut ausführen (E las zuletzt 0 bzw. 23 statt 168 Zeilen; die letzte
      Korrektur ist in PowerFactory ungeprüft). Protokoll liegt in `~/OutageAssessment/probes/`.

---

## Topologiefingerprint (nebenher)

- [x] Ein fertiger Fingerprint von PowerFactory ist nicht bekannt; Eigenbau aus `GetConnectedElements(1, 1, 1)`.
- [x] Er erkennt eine außer Betrieb genommene Leitung (Probe 23.12.: 8 von 413 Knoten anders, danach wie vorher).
- [x] Topologieleiste im Case-Manager: wann sich die Topologie durch Freischaltungen und Ausbaustufen ändert.
- [ ] In PowerFactory prüfen, ob die Leiste die Ausbaustufen liest (`tAcTime`, aktive Netzvariationen). Dafür eine
      aktive Variation mit wirksamer Änderung verwenden.
- [ ] Entscheiden, ob die GUI die geplanten Zustände mit dem Fingerprint prüfen soll (dafür müsste das Skript je
      Zustand Betriebsmittel kurz außer Betrieb nehmen, also ins Modell schreiben). Empfehlung: vorerst nicht.
- [ ] Festlegen, was eingeht (Schalterstellungen, wirksame Freischaltungen, Elemente im Dienst, Parameter, Grenzen)
      und Verfahrensversion mitspeichern.
- [ ] Klären, ob sich der Schaltzustand der QDS je Zeitschritt lesen lässt
      (`powerfactory_tests/inspect_qds_topology.py`).
- [ ] Ergebnisse mit verschiedenem oder unbekanntem Fingerprint nicht paaren oder wiederverwenden.

---

## Erledigt am 23.12.

- Repo aufgeräumt, TODOs in diesem Ordner gesammelt.
- `main_qt.py` 8.3.6 bis 8.3.10: leere Zellen (`1e+35`) nicht mehr als Wert; Grundfall- und Wiederholzeile
  übersprungen; nur fragliche Zellen einzeln gelesen; Topologieleiste und Erklärung zu P und E.
- 8.3.11: Grenzen für Studienzeitpunkte, Leitungen je Kontingenz und die Einstellung für die Fallzahl entfernt.
- 8.3.12: ein Sweep je Fensterblock (W2), nur lokal getestet.
- Benchmark für REF und P mit gültigen Zahlen; Probe zum Topologiefingerprint.
- Dokumentation: [docs/tool-dokumentation.html](../docs/tool-dokumentation.html).
