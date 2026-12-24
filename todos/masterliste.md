# GridLens – Konsolidierte TODO-Masterliste

**Stand:** 27. November 2026  
**Geltungsbereich:** GridLensAssessment (PowerFactory/PDF) und Grid Analysis (Dashboard)  
**Dokumentstatus:** Entwicklungsplanung und Anforderungsinventar mit Umsetzungsstand vom 28.11.2026 (Abschnitt 0.0); [x] heißt lokal umgesetzt und getestet, nicht nativ abgenommen.

## 0. Zweck, Status und Projektgrenzen

Dieses Dokument konsolidiert die bisher besprochenen 45 PDF-Aufträge, 42 Dashboard-Aufträge, die ergänzenden methodischen Vorschläge, 12 PDF-Erweiterungen, 39 Dashboard-Erweiterungen, sieben bestätigten Designentscheidungen, 16 Performance-, 20 Redispatch- und 12 Netzkarte-Anforderungen. Überlappungen sind bewusst zusammengeführt; die IDs der bisherigen Sammlungen bleiben als Referenzen erhalten. Die Zahl der Positionen ist daher nicht mit der Zahl tatsächlich noch offener Implementierungsarbeiten gleichzusetzen.

- **P0:** fachliche Korrektheit, Datenintegrität oder verbindliche Kernfunktion; vor Freigabe erforderlich.
- **P1:** funktionale Erweiterung oder wesentliche Bedienbarkeit/Performance.
- **P2:** weiterführende Optimierung, erst nach Messung bzw. Entscheidung.
- **B:** ausdrücklich bestätigte Anforderung oder aus einem bestätigten Auftrag übernommene Anforderung.
- **E:** ergänzender Entwurf/Vorschlag aus der Diskussion; Priorität und Detailregeln noch abzustimmen.
- **V:** vorhandene oder teilweise vorhandene Funktion laut bisheriger Repository-Sichtung; verifizieren, bei Bedarf vervollständigen. Keine Erledigt-Markierung.

Checkboxen sind seit 28.11.2026 nach lokalem Nachweis gesetzt (siehe 0.0); native Akzeptanznachweise stehen weiterhin aus. Die Zusammenstellung ist keine erneute vollständige Quellcodeprüfung. Letzte im Gespräch betrachtete Stände: `GridLensAssessment` Commit `245ccf2d8138e13e08f42c14d644580bd80b659e`, `grid-analysis` Commit `8bb6cf8f4ccaa98b5eb4724bd4ba69887975ad4a`. Vor Entwicklungsbeginn aktuellen Stand lesen, Änderungen seitdem erfassen und Aufgabenstatus abgleichen. Keine pauschale Neuimplementierung vorhandener Funktionen.

### 0.0 Umsetzungsstand (28. November 2026)

Markierung je Eintrag: **[x]** umgesetzt bzw. vorhanden und lokal mit Tests belegt; **[ ]** teilweise oder offen. Der Text
„Stand 28.11.2026 – erledigt / teilweise / offen“ nennt Beleg bzw. Rest. Eine native Abnahme in PowerFactory und Stimulsoft
ist für keinen Eintrag erfolgt; wo sie gefordert ist, bleibt sie offen, auch bei [x].

| Bereich | erledigt | teilweise | offen |
|---|---:|---:|---:|
| Gemeinsame Methodik (M-…) | 10 | 12 | 1 |
| GridLensAssessment (PDF-…) | 43 | 12 | 2 |
| Grid Analysis (A, D, B, P, I, DASH, RD, MAP) | 25 | 48 | 40 |

Dashboard-Aufbau seit 28.11.: Szenariokatalog zuerst, dann Overview (Zustandsmatrix, Urteil je Grid), Freischaltungsanalyse (Kennzahlen), Auslastungsanalyse (Urteil je Szenario mit allen Aussagen, Verteilungen, Änderung gegen REF, betroffene Elemente), danach Szenariovergleich; Lastprofil und „Scenario assessment“ entfernt (einzelne Zeitreihen über Custom Charts).

Stand der Repositories: GridLensAssessment Publisher 8.9.0, Vorlage MASTER_GRIDLENS 9.2.0, Datenvertrag 7.7 (Tests
Tk und Qt grün); Grid Analysis (Repository jetzt `grid-analysis-dashboard`) Backend 288 Tests, Frontend 118 Tests grün; Zustandsmatrix, Grid-Matrix, Verteilung und Zeitfilter im Browser auf den IEEE-39-Beispieldaten geprüft. Nicht committet.

### 0.1 Zwei eigenständige Produkte

| GridLensAssessment | Grid Analysis |
|---|---|
| PowerFactory-native Berechnung und kompakter PDF-Bericht | Interaktives lokales Dashboard für gespeicherte Berechnungsergebnisse |
| `main.py` (Tkinter) und `main_qt.py` (Qt) jeweils vollständig und eigenständig | Bestehende Python-/FastAPI-/React-Architektur, SQLite und Parquet/DuckDB |
| Stimulsoft / IntReport / `.dct` / `.pg` | Standardauswertungen, frei konfigurierbare Charts, SVG-Netzkarte und Redispatch |
| Auswahl des Berichtsumfangs im Fallmanager | Dynamische Änderung des Bewertungsumfangs während der Analyse |
| Keine Dashboard-Integration erforderlich | Kein Stimulsoft-Bericht als technische Abhängigkeit |

Die Projekte dürfen dieselbe fachliche Methodik verwenden, aber keine gemeinsame Laufzeitbibliothek, kein gemeinsames Release und keine gegenseitige Laufzeitabhängigkeit erzwingen. In GridLensAssessment bleiben beide Hauptdateien vollständig, direkt editierbar und standalone. Interne Funktionen und Klassen sind zulässig; keine Zerlegung in externe Runtime-Module. Änderungen nur nach Auftrag; keine automatischen Commits oder Pushes.

## 1. Bestätigte Designentscheidungen

| ID | Entscheidung | Konkrete Umsetzung |
|---|---|---|
| DES-01 | Histogramm-Klassenbreite konfigurierbar | PDF im Fallmanager, Dashboard dynamisch; konsistente Klassen je Vergleich. |
| DES-02 | Beide Auslastungsansichten | Gesamte Verteilung und isolierter Verletzungsbereich. |
| DES-03 | Kumulative Kurven konfigurierbar | Schwellenbereich und sinnvolle Darstellung einstellbar. |
| DES-04 | Grid-Auswertung im PDF in beiden Varianten | Gemeinsame Übersicht und einzelne Grid-Zusammenfassungen wählbar, nur bei GUI-Auswahl. |
| DES-05 | Dashboard-Zeitfilter aktualisiert die gesamte Bewertung | KPIs, Urteile, Matrizen, Standardplots, Listen und Redispatch folgen dem aktiven Zeitraum. |
| DES-06 | Individuelle Plots frei verschiebbar und skalierbar | Position, Größe, Filter und Plot-Konfiguration speichern und wiederherstellen. |
| DES-07 | Histogramm und kumulative Kurve in beiden Varianten | Nebeneinander oder einzeln darstellbar. |

Zusätzlich bestätigt: dynamische Mehrfachauswahl der Grids im Dashboard ohne erneute PowerFactory-Simulation; fachliche Gesamtbewertung nur für ausgewählte Grids; vollständige bisherige Gesamtübersicht bleibt erhalten; kompakter PDF als Hauptprodukt; optionale Grid-Berichte nur bei Auswahl; kumulative Kurven und Histogramme in beiden Produkten; Redispatch-Gesamtauswertung im Dashboard. Die folgenden methodischen Details (insbesondere Zulässigkeitsregeln für vorbestehende Verletzungen, externe Kontingenzen, spezifische Leistungsziele und optionale Erweiterungen) sind zu bestätigen, sofern nicht bereits durch den bestehenden Auftrag verbindlich festgelegt.

## 2. Gemeinsame fachliche Methodik (unabhängig implementieren)

### 2.1 Netzzustände, Vergleich und Bewertung

Die vier Zustände bilden den Kern der Freischaltungsbewertung:

```mermaid
flowchart TD
  A["n-0: REF"] -->|"Freischaltungseffekt"| B["n-0′: Planung"]
  A -->|"Kontingenzeffekt REF"| C["n-1: REF + Kontingenz"]
  B -->|"Kontingenzeffekt Planung"| D["(n-1)′: Planung + Kontingenz"]
  C -->|"Freischaltungseffekt unter Kontingenz"| D
```

Alle vier Zustände absolut bewerten; horizontale und vertikale Vergleiche getrennt behandeln. Hintergrundfreischaltungen konstant halten. Vergleichsidentität umfasst Modellrevision, Betriebsmittel, Zeitpunkt, Kontingenz (bei n-1), Messgröße, ggf. Phase und Grenzwert. Nicht vergleichbare Fälle ausdrücklich kennzeichnen.

- [ ] **M-C01 · P0/B – Absolute Bewertung.** Belastung, Spannung und weitere freigegebene Kriterien unabhängig vom Referenzzustand beurteilen. Zustände: unkritisch, kritisch/Reserve eingeschränkt, verletzt, nicht bewertbar bzw. nicht anwendbar. Ein fehlender Referenzwert macht eine bekannte absolute Verletzung nicht unsichtbar. **Stand 28.11.2026 – teilweise:** PDF erledigt (Zustandsmatrix je Zustand absolut, INCOMPLETE statt WITHIN LIMITS, Tests `test_assessment_method.py`, `test_data_quality.py`). Dashboard: absolute Einstufung und „cause unknown“ im Frontend (`outageAssessment.ts`), keine Backend-Engine.
- [x] **M-C02 · P0/B – Relative Bewertung.** Zeitgleiche Verbesserung, Verschlechterung, unverändert oder gemischt bestimmen; absolute und relative Aussage getrennt ausgeben. Ein verbesserter Wert von 125 auf 105 % bleibt absolut verletzt. Keine Gleichsetzung einer Differenz unabhängiger Maxima mit zeitgleicher Verschärfung. **Stand 28.11.2026 – erledigt:** PDF erledigt. Dashboard: Belastung und Spannung zeitgleich (`delta`/`delta_up`, `delta_down`), „aggravated“ nur bei zeitgleicher Verschärfung; absolute Aussage getrennt (Tests Backend/Frontend).
- [ ] **M-C03 · P0/B – Befundklassifikation.** `OK`, `NEW`, `WORSENED`, `PRE_EXISTING`, `IMPROVED`, `RESOLVED`, `FAILED`, `NOT_EVALUATED`, `NOT_APPLICABLE`, `NOT_COMPARABLE` semantisch eindeutig definieren. Numerische Toleranz, technische Schwelle und fachlich akzeptierte Verschlechterung separat versionieren. Fehlende Referenz bedeutet unbekannte relative Ursache, nicht automatisch NEW. Mehrere unterschiedliche zeitliche Befunde desselben Betriebsmittels nicht durch ein Einzelmaximum verdecken. **Stand 28.11.2026 – teilweise:** PDF erledigt (n-0: NEW/WORSENED/PRE-EXISTING/IMPROVED/RESOLVED/EXCEEDED, n-1 vollständiger Statuskatalog, Klassifikationsregeln 1.0). Dashboard: nur caused/aggravated/preexisting/unknown.
- [ ] **M-C04 · P0/E – Technisches Urteil.** Vorgeschlagen: neue bzw. unzulässig verschärfte Verletzungen führen zu negativem Urteil; verbleibende vorbestehende oder verbesserte Verletzungen ggf. bedingt, nur bei vollständiger Evidenz und nach bestätigter Regel; Datenlücken ohne ausreichenden Negativnachweis führen zu nicht abschließend bewertbar. Kein Ausgleich von Verletzungen durch Verbesserungen oder Einsparungen. Kein positives Urteil allein aus fehlenden Befunden. Gesamturteil ist technische Bewertung, keine betriebliche Freigabe. Absolute Verstöße und relative Änderungen auch bei Referenz-only Studien getrennt kennzeichnen. Exakte Regelmatrix fachlich bestätigen. **Stand 28.11.2026 – teilweise:** PDF umgesetzt (Urteilsregeln 1.0, `technical_verdict`), fachliche Bestätigung der Regelmatrix offen (DEV.md O13). Dashboard: Urteil im Frontend, keine versionierte Regelmatrix.
- [x] **M-C05 · P0/B – Zeitgleiche Differenzen.** `Δ(t)=x_plan(t)−x_REF(t)` auf identischem Raster ermitteln; positive und negative Extrema, Zeitpunkt, Ausgangs- und Zielwert speichern. Regression: REF `[55,105,60,75,60]`, Planung `[60,95,110,85,65]` → Differenz unabhängiger Maxima +5 PP, zeitgleich max. +50 PP und min. −10 PP. Beide Aussagen korrekt benennen. **Stand 28.11.2026 – erledigt:** PDF erledigt. Dashboard: Belastung (`coincident_changes`) und Spannung zeitgleich; Regression REF [55,105,60,75,60] / Planung [60,95,110,85,65] → Maxima +5 pp, zeitgleich +50/−10 pp (`test_across_scenarios.py`).
- [ ] **M-C06 · P0/B – Reserve.** Thermische Reserve gegen den gültigen Grenzwert und Spannungsabstände zu unterem/oberem Band getrennt bestimmen. Reserveverlust auch ohne Grenzwertverletzung sichtbar machen; Regeln für Warnschwellen versionieren. **Stand 28.11.2026 – teilweise:** PDF erledigt (thermische Reserve und Spannungsabstände getrennt, seit 8.9 zeitgleiche Reserveänderung, n-1-Reserven je Element; `test_margins_and_bounds.py`). Dashboard: keine Reservekennzahl (A010).
- [ ] **M-C07 · P0/B – Intensität.** Thermisch `I = Σ max(0,L(t)−L_limit(t))·Δt` in PP·h; untere und obere Spannungsintensität separat in p.u.·h. Nur über gültige Zeitintervalle integrieren, Datenlücken ausweisen. Keine Interpretation als Energie, Schaden oder thermisches Alterungsmodell. Summen nur bei kompatiblen Kriterien und ohne doppelte Betriebsmittelzuordnung vergleichen. **Stand 28.11.2026 – teilweise:** PDF erledigt. Dashboard: PP·h je Leitung und Szenario in den Fenstern und über die Periode (`loading_intensity`); Spannungsintensität in p.u.·h und n-1-Intensität offen.
- [ ] **M-C08 · P0/B – Episoden.** Zusammenhängende Verletzungsintervalle mit Beginn, Ende, Dauer, Extremwert, Intensität und Qualität erfassen. Fehlende Zeitpunkte unterbrechen eine gesichert zusammenhängende Episode; keine Interpolation über Lücken. Spitzen und Dauer getrennt berichten. **Stand 28.11.2026 – teilweise:** PDF erledigt (Episoden, Lücke beendet Episode). Dashboard offen.
- [ ] **M-C09 · P0/B – Freischaltungseffektivität und Spillover.** Nachweis der tatsächlich wirksamen Schaltung, Restverletzungen und Effekte außerhalb der Freischaltungsfenster getrennt beurteilen. Nullbelastung allein ist kein sicherer Nachweis einer Abschaltung; fehlende Werte nicht als geöffnet interpretieren. Zeitgleich passende Referenz und belastbare Konvergenz verwenden. **Stand 28.11.2026 – teilweise:** PDF umgesetzt (indirekte Wirkungsprüfung aus Komponentenauslastung, NOT CHECKABLE ohne Wert, Spill-over-Zeilen); kein Schaltzustand gelesen. Dashboard offen.
- [ ] **M-C10 · P0/B – Qualität und erwartetes Zeitraster.** Erwartete Zeiten aus Studienkonfiguration und Fenstern unabhängig von beobachteten Daten bestimmen. Fehlende Anfangs-/Endpunkte, einzelne fehlende Messzellen, unregelmäßige Raster und Nichtkonvergenz berücksichtigen. Gültige Null, fehlend, abgeschaltet nachgewiesen, nicht anwendbar und nicht konvergiert getrennt speichern. Zeitintervalle auf Untersuchungsfenster begrenzen. Beispiel: erwartete 5 Stunden, 2 fehlend → Abdeckung 60 %, 1 beobachtete Stunde bei 110 % → bekannte Intensität 10 PP·h, nicht 30 PP·h. **Stand 28.11.2026 – teilweise:** PDF erledigt (erwartet/vorhanden/konvergiert getrennt, Lücken ohne Dauer; seit 8.9 Randschritte aus dem QDS-Zeitraum, letzter Periodenschritt und Neuauswertung ausgenommen). Dashboard: Konvergenz und fehlende Werte je Lauf (`ResultQuality`), kein erwartetes Raster aus der Studie.
- [ ] **M-C11 · P0/B – n-1 und Sparse-Daten.** Nur identische Kontingenz-, Zeit- und Betriebsmittelidentität vergleichen. Nicht aufgezeichnete Zellen nur bei belegter Aufzeichnungsschwelle als beschränkt interpretieren; keine erfundene Null oder exakte Differenz. Studienzeitgewicht aus tatsächlichem Raster und Freischaltungsfenstern, nicht Abstand disjunkter Studienzeitpunkte. Mehrere Kontingenzen pro Zeitpunkt nicht als tatsächliche Betriebsdauer addieren. Worst-over-contingencies je Betriebsmittel und Zeitpunkt oder separate Kontingenzstunden klar benennen. Keine Eintrittswahrscheinlichkeit ohne entsprechendes Modell. **Stand 28.11.2026 – teilweise:** PDF erledigt (Aufzeichnungsgrenzen, Worst-over-contingencies, Studienzeitgewicht aus dem Raster). Native Unterscheidung Nichtkonvergenz/fehlende Zeile offen (DEV.md O2). Dashboard: n-1-Paare, keine Sparse-Bewertung.

### 2.2 Histogramme, Dauerlinien und kumulative Kurven

- [x] **M-01 · P0/B – Zeitgewichtetes Auslastungshistogramm.** Aus vollständigen gültigen Ergebnissen Dauer pro Auslastungsklasse berechnen. Bei mehreren Betriebsmitteln y-Achse Betriebsmittelstunden, bei einem Betriebsmittel Zeitstunden. Vollbereich und Verletzungsbereich, einheitliche Klassen, konfigurierbare Breite. Grenzinklusion (z. B. `(100,105]`) eindeutig dokumentieren; Überlaufklasse vorsehen. **Stand 28.11.2026 – erledigt:** PDF (`result_distribution`, `tests/test_distributions.py`) und Dashboard (`distribution.py`, `backend/tests/test_distribution.py`) seit 28.11.; Klassen (a, b], Unter-/Überlaufklasse, Summe = Dauer mit Wert.
- [x] **M-02 · P0/B – Kumulative Auslastungsüberschreitungsdauer.** Exakte Funktion `H(q)=Σ Δt·1[L(t)>q]` je gewähltem Umfang bestimmen. Keine Näherung aus Histogramm-Mittelpunkten. Schwellen wählbar, REF und Szenarien auf gemeinsamer Skala. Die Fläche oberhalb eines konstanten Grenzwerts entspricht der linearen Intensität in PP·h. Bei unterschiedlichen individuellen Grenzen für Intensität auf jeweilige Grenzwertüberschreitung normieren. **Stand 28.11.2026 – erledigt:** Beide Projekte seit 28.11.: exakte Dauer je Schwelle aus den Werten; Fläche unter der Überlastkurve = Intensität (Test 300 h × 110 % + 100 h × 120 % = 5.000 PP·h).
- [x] **M-03 · P1/E – Spannungshistogramm.** Spannungswerte bzw. Bandverletzungen getrennt nach Spannungsebene und gültigem Band auswerten. Unter- und Überspannungen nicht vermischen; p.u. und kV eindeutig kennzeichnen. **Stand 28.11.2026 – erledigt:** Beide Projekte seit 28.11.: Spannungsklassen in p.u., unter/über dem Band getrennt (Band je Knoten im Dashboard).
- [x] **M-04 · P1/E – Kumulative Spannungskurven.** Dauer unterhalb bzw. oberhalb einstellbarer Schwellen getrennt darstellen. Bei heterogenen Bändern zusätzliche Kurven über Bandabweichung vorsehen. **Stand 28.11.2026 – erledigt:** Beide Projekte seit 28.11.: Dauer unter/über dem Band um mehr als q, getrennt.
- [ ] **M-05 · P1/E – Histogramm zeitgleicher Auslastungsänderungen.** Vorzeichenbehaftete Differenzen in PP mit negativer Entlastungs- und positiver Verschärfungsseite; Nullbereich und Vergleichsabdeckung sichtbar machen. **Stand 28.11.2026 – teilweise:** Dashboard: Histogramm der zeitgleichen Änderung ΔL/ΔU mit Entlastungs- und Verschärfungsseite und Paarabdeckung (`/across-scenarios/change-distribution`); PDF offen.
- [ ] **M-06 · P1/E – Kumulative Verschärfungs-/Entlastungsdauer.** Dauer `Δ>q` sowie `Δ<−q` getrennt, auf zeitgleichen Paaren; keine Differenz zweier unabhängig sortierter Dauerlinien als zeitgleicher Effekt. **Stand 28.11.2026 – teilweise:** Dashboard: Dauer Δ>q und Δ<−q getrennt auf zeitgleichen Paaren; PDF offen.
- [ ] **M-07 · P1/E – Reserveverteilungen.** Thermische und elektrische Reserven sowie Dauer unterhalb einer Reservegrenze darstellen. Verschiedene Maßeinheiten nicht summieren. **Stand 28.11.2026 – offen:** Nur Überschreitungen klassiert; Reserveverteilungen offen.
- [x] **M-08 · P0/B – Vergleichbare Klassen.** Gemeinsame Klassen und Schwellen je Vergleich; definierte Maßeinheiten, Klassenränder, Gültigkeitsmaske und Nenner; keine versteckte automatische Skalierung, die Vergleiche irreführend macht. **Stand 28.11.2026 – erledigt:** Gemeinsame Klassen und Schwellen für REF und alle Fälle in beiden Projekten; Einheiten und Nenner (Element-Stunden mit/ohne Wert) ausgewiesen.
- [x] **M-09 · P0/B – Netzbezogene Bewertung.** Betriebsmittel anhand stabiler Grid-Zuordnung auswählen und alle fachlichen Ergebnisse auf dieser Menge neu aggregieren. Gesamturteil nur für den bezeichneten Umfang. Keine Reduktion des physikalisch berechneten Netzes. **Stand 28.11.2026 – erledigt:** PDF: Bewertungsumfang über `monitoring_grids`, Urteil je Grid (`technical_verdict(..., grid)`). Dashboard: Ausschluss von Grids/Spannungsebenen aus der ganzen Bewertung (`EvaluationScopeBar`, `xgrid`/`xkv`).
- [x] **M-10 · P0/E – Netzexterne Kontingenzen.** Vorgeschlagener Standard: alle untersuchten Kontingenzen berücksichtigen, deren Folgen im ausgewählten Grid auftreten; Ausfallort und überwachtes Grid getrennt führen. Ausschlüsse nur als expliziter Untersuchungsumfang, nicht durch unbeabsichtigtes Filtern. **Stand 28.11.2026 – erledigt:** PDF: n-1-Netz unabhängig vom Berichtsfilter (Kontingenzen nach Grid der Ausfälle, Befunde nach überwachtem Grid). Dashboard: n-1-Ansicht filtert nach überlastetem Zweig, der Ausfall darf außerhalb liegen.
- [ ] **M-11 · P0/B – Einheiten und Zählweisen.** Zeitstunden, Betriebsmittelstunden, Kraftwerksstunden, Kontingenzstunden, Anzahl Ereignisse, Anzahl eindeutiger Betriebsmittel und Betriebsmittel-Szenario-Paare getrennt benennen. Relative Häufigkeit auf expliziten Nenner beziehen. Nicht ausgewertete Zeit ist nicht automatisch unkritisch. **Stand 28.11.2026 – teilweise:** Element-Stunden, Zellen, Ereignisse und eindeutige Betriebsmittel sind in PDF und Verteilungen benannt; keine durchgängige Prüfung aller Kennzahlen beider Projekte.
- [x] **M-12 · P0/B – Vollständige Rohdaten als Basis.** Fachliche Kennzahlen, Histogramsummen, Ranking, Urteile und Qualität nie aus grafisch reduzierten Zeitreihen oder Top-N-Listen bestimmen. Visualisierungsreduktion darf keine Beweisdaten verändern. **Stand 28.11.2026 – erledigt:** PDF: keine Kürzung, Bewertung über alle Zeitschritte. Dashboard: Urteile aus vollständigen Zellen, Verteilungen aus allen gespeicherten Werten; Reduktion nur für Zeitreihendarstellung.

### 2.3 Fachliche Abnahmebeispiele

| Test | Erwartung | Stand 28.11.2026 |
|---|---|---|
| 110 % während 300 h, 120 % während 100 h | 3.000 + 2.000 = 5.000 PP·h; Histogramm enthält beide Dauern; kumulativ oberhalb 100 % = 400 h. | erfüllt in PDF (`test_distributions.py`) und Dashboard (`test_distribution.py`) |
| 125 → 105 % | verbessert, weiterhin absolut verletzt. | PDF erfüllt (Klassifikation IMPROVED, absolut verletzt); Dashboard: absolut verletzt, Klasse „preexisting“ |
| Fehlende REF, Planung 110 % | absolute Verletzung bekannt; relative Ursache unbekannt. | erfüllt in PDF (EXCEEDED, nicht NEW) und Dashboard („cause unknown“) |
| Zwei Grids, eine Verletzung außerhalb der Auswahl | nicht in gridbezogenem Urteil; globaler Qualitätsfehler bleibt sichtbar. | PDF erfüllt (`test_a_violation_outside_a_grid_is_not_in_its_verdict`, `test_a_gap_of_the_run_stays_visible_in_every_grid`); Dashboard per Scope-Ausschluss |
| Externer Ausfall erzeugt interne 125 % | interner Befund bleibt im standardmäßigen Kontingenzumfang erhalten. | erfüllt laut Regel (n-1-Netz unabhängig vom Berichtsfilter); kein eigener Test |
| Zwei disjunkte n-1-Fenster | keine zeitliche Gewichtung über den Zwischenraum. | PDF erfüllt (Studienzeitgewicht aus dem Raster, `row_steps`); Dashboard offen |
| Gleiche Anlage in mehreren Monaten | eindeutige Anlagenanzahl über Vereinigungsmenge, keine Addition von Monatszählungen. | PDF: eindeutige Elemente als Mengen gezählt; nicht gesondert geprüft |
| Leere Grid-Auswahl | nicht bewertet; kein grünes Gesamturteil, keine erfundenen Nullwerte. | PDF: Grid ohne Element → NOT EVALUATED (Test); Dashboard nicht geprüft |

---

# Teil A – GridLensAssessment (PDF)

Repository: <https://github.com/hibra20/GridLensAssessment>

Ziel: kompakter, nachvollziehbarer Entscheidungsbericht mit vollständiger fachlicher Berechnung und optionalen technischen Registern. Typischer Zielumfang 8–15 A4-Querformatseiten ohne umfangreiche Zusatzkapitel; abhängig von Zahl der Szenarien, Befunden und gewählten Grids. Keine harte Seitenbegrenzung, die kritische Inhalte abschneidet. Berichtsauswahl verändert Ausgabe, nicht Berechnungsumfang. Beibehaltung von Tkinter- und Qt-Fallmanager sowie genau einer Master-Berichtsstruktur.

## A1. Ursprüngliche 45 PDF-Aufträge (mit aktuellem Ergänzungsbedarf)

### A1.1 Bewertungsmethodik

- [x] **PDF-001 · P0/B – Absolute und relative Bewertung.** Vier Zustände und Vergleiche getrennt führen; M-C01 bis M-C05 umsetzen. Abnahme: absolute Verletzung bleibt bei unbekannter Referenz oder Verbesserung erkennbar. **Stand 28.11.2026 – erledigt:** 8.8.0, Tests `test_assessment_method.py`, `test_data_quality.py`.
- [ ] **PDF-002 · P0/B – Netzzustandsmatrix.** 2×2-Matrix mit vier Zuständen und vier Vergleichspfeilen; n-0, n-0′, n-1, (n-1)′ mit Befundzahlen, Evidenz und nicht bewertbaren Zuständen. Bei vielen Szenarien kompakt und eindeutig zuordnen. **Stand 28.11.2026 – teilweise:** Matrix mit vier Zuständen und Vergleichen vorhanden; kompakte Darstellung bei vielen Fällen offen (DEV.md O11: 20 Fälle → 23 Blätter).
- [ ] **PDF-003 · P0/B – Gesamtbewertung.** Technisches Urteil aus versionierten Einzelkriterien ableiten und Begründung ausgeben; M-C04 fachlich bestätigen. Alle negativen und nicht abschließend bewertbaren Befunde dürfen nicht durch Top-N-Auswahl verlorengehen. **Stand 28.11.2026 – teilweise:** Urteil mit Gründen vorhanden (Urteilsregeln 1.0); fachliche Bestätigung der Regeln offen (DEV.md O13).
- [x] **PDF-004 · P0/B – Thermische Intensität.** PP·h je Anlage, Szenario, Zustand und Grid. Fehlende Intervalle als unvollständig markieren; keine Summen scheinbarer Nullen. Verknüpfung zu Histogramm und kumulativer Kurve. **Stand 28.11.2026 – erledigt:** Je Anlage, Fall, Zustand; je Grid im Kapitel Grid Assessment; Untergrenze bei Lücken (8.9.0); Verknüpfung mit Histogramm/Kurve (Fläche = Intensität).
- [x] **PDF-005 · P0/B – Spannungsintensität.** Unter- und Überspannung getrennt in p.u.·h ausgeben; band- und zeitabhängige Grenzen berücksichtigen. **Stand 28.11.2026 – erledigt:** Unter-/Überspannung getrennt in p.u.·h.
- [x] **PDF-006 · P1/B – Kritische Episoden.** Beginn/Ende, Dauer, Extremwert, Intensität und Datenqualität. Im kompakten Bericht kritische Episoden zusammenfassen, keine unkontrollierten Rohregister. **Stand 28.11.2026 – erledigt:** Episoden-Ranking im kompakten Bericht, vollständig im Register.
- [x] **PDF-007 · P1/B – Thermische und elektrische Reserven.** Mindestreserve, Reserveschwund, Zeitpunkt und betroffene Betriebsmittel zeigen; Grenzwertprofile eindeutig angeben. **Stand 28.11.2026 – erledigt:** Seit 8.9.0 zeitgleiche Reserveänderung und n-1-Reserven je Element (`test_margins_and_bounds.py`).
- [x] **PDF-008 · P0/B – Zeitgleiche Verschärfung und Entlastung.** Extremwerte von Δ(t) getrennt von Δ der Extremwerte ausgeben; Beispiele aus Abschnitt 2 als Regression. **Stand 28.11.2026 – erledigt:** Zeitgleiches Δ und Differenz der Maxima getrennt (Fallzusammenfassung, Ranking).
- [x] **PDF-009 · P0/B – n-1-Intensität.** Worst-over-contingencies oder explizit andere Aggregation kennzeichnen; erwartetes Studienraster und Studienfenster verwenden. Keine fiktive Betriebsdauer aus disjunkten Zeitpunkten. **Stand 28.11.2026 – erledigt:** Worst-over-contingencies je Studienzeitpunkt; seit 8.9.0 zusätzlich n-1-Überschreitungsdauer (`ScriptedNminusExceedance`).
- [x] **PDF-010 · P0/B – Sparse-Ergebnisbewertung.** Aufzeichnungsgrenzen, Abdeckung und fehlende Zellen berücksichtigen; exakte Änderungen nur bei exakten Wertepaaren. Keine nicht belegten Werte erfinden. **Stand 28.11.2026 – erledigt:** Aufzeichnungsgrenzen, NOT_EVALUATED bei unbelegten Zellen, Untergrenzen benannt.
- [ ] **PDF-011 · P0/B – Freischaltungseffektivität.** Tatsächliche Wirksamkeit, nicht geprüfte Abschaltung und verbleibende Belastung getrennt bewerten; ungültige Zeitschritte nicht als Evidenz nutzen. **Stand 28.11.2026 – teilweise:** Indirekte Wirkungsprüfung (APPLIED/EFFECT SEEN/NO EFFECT/NOT CHECKABLE); kein Schaltzustand aus PowerFactory gelesen.
- [ ] **PDF-012 · P0/B – Persistenz/Spillover.** Auswirkungen nach und außerhalb der Freischaltungsfenster bewerten, sofern berechnet; Lücken oder fehlende n-1-Studienzeitpunkte explizit kennzeichnen. **Stand 28.11.2026 – teilweise:** Spill-over und Nachlauf aus n-0' bewertet; (n-1)' außerhalb der Fenster nicht gerechnet, nur als Bedingung (DEV.md W3).
- [ ] **PDF-013 · P0/B – Konvergenz und Datenqualität.** Erwartet/vorhanden/konvergiert/fehlend/nicht auswertbar je Zustand und Kriterium; auch einzelne fehlende Messzellen erfassen. Globalen Solverfehler nicht durch Grid-Filter ausblenden. **Stand 28.11.2026 – teilweise:** Erwartet/vorhanden/konvergiert je Zustand, fehlende Zellen gezählt; n-1: Nichtkonvergenz und fehlende Zeile nicht unterschieden (DEV.md O2, nativ).

### A1.2 Bericht, Datenvertrag und Layout

- [x] **PDF-014 · P0/B – Executive Summary.** Entscheidung, Hauptgründe, kritischste Szenarien, Extremwerte, Dauer, Intensität, Qualität und Untersuchungsumfang kompakt zeigen. **Stand 28.11.2026 – erledigt:** Executive Summary mit Urteil, Befundklassen, Qualität und Umfang.
- [x] **PDF-015 · P1/V – Detaildarstellung.** Bestehende detaillierte Ausgabe nur optional weiterführen; kein zusätzlicher Ausbau der umfangreichen Register ohne Auftrag. Vollständige Berechnung auch bei Compact. **Stand 28.11.2026 – erledigt:** Profil detailed optional; Berechnung bei compact vollständig.
- [x] **PDF-016 · P0/B – Vollständige Evidenz.** Gespeicherte Resultate, Befundmengen, Quellen und Prüfpfade nachvollziehbar halten. Top-N-Ausgabe immer mit angezeigt/gesamt und Verweis auf vollständige Evidenz. **Stand 28.11.2026 – erledigt:** `ScriptedListCounts` (angezeigt/gesamt), `report_manifest.json`, Ergebnisobjekte erhalten.
- [x] **PDF-017 · P0/B – Datenvertrag.** Schema, Datentypen, Einheiten, Schlüssel, Nullsemantik und Versionen zwischen Python-Publisher und Stimulsoft konsistent halten. Änderungen durch Schema-/Inventartests und native Darstellung prüfen. **Stand 28.11.2026 – erledigt:** Vertrag 7.7, `test_report_contract.py`, `test_master_gridlens.py`; native Darstellung siehe PDF-044.
- [ ] **PDF-028 · P1/B – Redundanz reduzieren.** Doppelungen zwischen Kapiteln entfernen; kompakte Tabellen und gemeinsame Diagramme verwenden. Kritische Aussagen nicht entfernen. **Stand 28.11.2026 – teilweise:** Entscheidungsbericht kompakt (8.7/8.8); Seitenzahl bei vielen Fällen zu hoch (DEV.md O11).
- [x] **PDF-029 · P0/B – Zentrale Master-Vorlage.** Eine IntReport-Struktur mit `.dct` und `.pg`; wiederverwendbare Designer-Bands als Generierungsquelle. Keine neue parallel gepflegte Berichtsfamilie. Legacy nur nach nachgewiesener Akzeptanz bzw. gesichertem Wiederherstellungspfad entfernen. **Stand 28.11.2026 – erledigt:** Nur MASTER_GRIDLENS (`.dct` + `.pg`, Bandbibliothek `designer/bands/`).
- [x] **PDF-030 · P1/B – Berichtsprofile.** Compact als Standard, Detailed nur ausdrücklich gewählt; Profile steuern ausschließlich Publikation/Umfang, nicht Bewertung. **Stand 28.11.2026 – erledigt:** compact Standard, detailed wählbar; Profile ändern nur die Publikation.
- [x] **PDF-031 · P1/B – Kapitelauswahl im Fallmanager.** Tkinter und Qt gleiche Optionen, Einstellungen versioniert speichern, Pflichtkapitel nicht unbeabsichtigt deaktivierbar. Optionales Grid Assessment und Diagrammvarianten integrieren. **Stand 28.11.2026 – erledigt:** Kapitelauswahl (8.8.0), seit 8.9.0 Diagrammvarianten und Grid Assessment in Tk und Qt, Einstellungen 1.3; GUI-Test `test_case_manager_dialog.py --run-gui`.
- [x] **PDF-032 · P1/B – Inhaltsverzeichnis/Seitenzahlen.** Kapitel dynamisch nummerieren und nur tatsächlich publizierte Abschnitte im Inhaltsverzeichnis aufführen; bei optionalen Grids prüfen. **Stand 28.11.2026 – erledigt:** Nur gedruckte Kapitel im Inhaltsverzeichnis, dynamisch nummeriert; Grid Assessment nur mit Einstellung.
- [ ] **PDF-033 · P0/B – Pflichtinformationen.** Untersuchungsumfang, Datenqualität und Methodik/Evidenz dürfen auch bei reduzierter Kapitelauswahl nicht aus der technischen Entscheidungsgrundlage verschwinden; genaue Pflichtdarstellung mit vorhandener Kapitellogik abgleichen. **Stand 28.11.2026 – teilweise:** Deckblatt und Zusammenfassung immer gedruckt, Qualitätseinschränkungen in der Zusammenfassung; die Kapitel Calculation Quality und Methodology lassen sich noch abwählen (Entscheidung offen).
- [ ] **PDF-034 · P1/B – Designstandard.** Einheitliche Typografie, Farblogik, Statussymbole, Tabellen- und Achsenbeschriftung; auch monochrom verständlich, Legenden nicht nur über Farben. **Stand 28.11.2026 – teilweise:** Gestaltungsstandard dokumentiert (REPORT_CONCEPT.md §4); Lesbarkeit der Verteilungsdiagramme mit sieben Serien in Schwarz-Weiß nicht geprüft.
- [ ] **PDF-044 · P0/B – Native Stimulsoft-Abnahme.** Master-Dictionary und Seiten in PowerFactory importieren; DoublePass, dynamische Seiten, Tabellen, Diagramme, leere Daten, bedingte Kapitel und große Läufe prüfen. Lokales Rendering allein ersetzt native Abnahme nicht. **Stand 28.11.2026 – offen:** Nur lokal mit Stimulsoft 2025.3.5 gerendert (Kompiliermodus); Import in PowerFactory offen (DEV.md O1, O14).

### A1.3 Performance und Laufzeitarchitektur

- [x] **PDF-018 · P0/B – Phasenmessung.** Berechnung, ElmRes-Auslesen, Bewertung, Datenpublikation und tatsächlich gemessene Renderdauer separat erfassen; native blockierende Aufrufe und Wartezeiten nicht verschleiern. **Stand 28.11.2026 – erledigt:** `performance.json`, `ScriptedPerformance`; PDF-Renderzeit bewusst nicht geschätzt (nicht Teil des Skripts).
- [ ] **PDF-019 · P1/B – n-1-Optimierung.** Gemeinsame Referenz, Vereinigungsmenge benötigter Studienzeiten und geeignete Wiederverwendung auf identischer Provenienz. Referenz nicht je Szenario erneut rechnen, wenn Identität bewiesen. Keine Einsparung durch Verlust notwendiger Kontingenzen. **Stand 28.11.2026 – teilweise:** Referenz wird nur bei identischen Studienzeitpunkten geteilt; gemeinsame Referenz über überlappende Fenster offen (DEV.md W1, nach Probe T7).
- [ ] **PDF-020 · P1/B – QDS-Optimierung.** Variablen und Zeitfenster nur soweit reduzieren, wie fachliche Gleichwertigkeit inklusive zeitabhängiger Vorgeschichte nachgewiesen ist. Identische Raster und vollständige Ergebnisqualität erhalten. **Stand 28.11.2026 – teilweise:** QDS-Zeitraum aus den Freischaltungen, Standardvariablen automatisch; weitere Reduktion nicht nachgewiesen.
- [ ] **PDF-021 · P1/B – Native Parallelisierung prüfen.** Nur unterstützte PowerFactory-Funktionen und Lizenz-/Ressourcenbedingungen verwenden; unabhängig isolierte Berechnungen benchmarken. Kein ungetesteter paralleler Zugriff auf gemeinsamen Modellzustand. **Stand 28.11.2026 – teilweise:** QDS-Parallelisierung (`iEnableParal`) je Lauf, Probe vorhanden; Contingency-Analyse nicht untersucht (DEV.md W4).
- [x] **PDF-022 · P1/B – Effiziente Publikation.** Nur benötigte Berichtstabellen und Zeilen über `SetValue` publizieren; fachliche Bewertung unverändert vollständig. Build-/Write-Zeilen, Zeiten und Fehler protokollieren. **Stand 28.11.2026 – erledigt:** Nur gedruckte Tabellen mit Zeilen (8.8.0), gebaute/geschriebene Zeilen im Manifest.
- [x] **PDF-023 · P0/B – Standalone-Architektur.** `main.py` und `main_qt.py` bleiben vollständige eigenständige Skripte. Gemeinsame Logik intern übersichtlich strukturieren. Keine externen Runtime-Module oder Verkettung als Voraussetzung für Ausführung. **Stand 28.11.2026 – erledigt:** `main.py` und `main_qt.py` vollständig eigenständig.
- [x] **PDF-041 · P0/B – Release-Paket innerhalb des PDF-Projekts.** Beide Varianten, Dictionary, Seiten, Versionen, Installations- und Wiederherstellungshinweise konsistent ausliefern; keine Kopplung an Dashboard-Release. **Stand 28.11.2026 – erledigt:** `ui/build_release.py`, Release-Manifest mit Versionen und Prüfsummen; ohne native Validierung als Entwicklungsrelease gekennzeichnet.
- [x] **PDF-042 · P0/B – Automatischer Gleichlauf.** Fachliche Logik der Tkinter-/Qt-Varianten und Versionen automatisiert vergleichen/synchronisieren; `main.py` als führende Fassung entsprechend bisherigem Ansatz, GUI-Differenzen ausdrücklich zulassen. Beide Dateien weiterhin standalone. **Stand 28.11.2026 – erledigt:** `ui/build_runtime.py --check`, `test_runtime_equivalence.py`.
- [x] **PDF-043 · P0/B – Designer-Konsistenz.** Generierung/Prüfung der `.pg`/`.dct`-Inventare, Tabellennamen, Datentypen und referenzierten Felder; keine stillen fehlenden Datenfelder. **Stand 28.11.2026 – erledigt:** `ui/inventory_designer_pages.py`, Vertrags- und Feldtests.

### A1.4 Tests, Logging, Fehlerdiagnose und Wiederherstellung

- [x] **PDF-024 · P0/B – Regressionstests.** Bestehende Tests erhalten; Methodik, Grenzen, Grid-Teilbewertungen, Zeitlücken, Kurven und Berichtskonfiguration testen. Beide GUI-Varianten ausführen, statische Checks und CI dokumentieren. **Stand 28.11.2026 – erledigt:** Rund 900 Tests je GUI-Variante, Ruff, Builds mit `--check`, `azure-pipelines.yml`.
- [ ] **PDF-025 · P0/B – Native PowerFactory-Validierung.** Reale kleine und große Studien, n-0/n-1, Ergebnisobjekte, Zustandssicherung und Abbruch testen; unterstützte Versionen nennen und Evidenz ablegen. Mock-/synthetische Tests nicht als native Abnahme ausgeben. **Stand 28.11.2026 – offen:** Keine native PowerFactory-Validierung durch Entwicklung (Abnahme im Einsatz).
- [x] **PDF-026 · P0/B – Zeitlücken korrigieren.** Erwartetes Raster aus QDS/Studienkonfiguration statt allein beobachteten Abständen ableiten; Randlücken, Einzelzeitpunkte und disjunkte Fenster behandeln. **Stand 28.11.2026 – erledigt:** 8.8.0 (Lücken im Raster) und 8.9.0 (Randschritte aus dem QDS-Zeitraum, `edge_steps`); Periodenende nativ offen (DEV.md O5).
- [x] **PDF-027 · P0/B – Wert versus Zustand.** Null, fehlend, offline, ungültig und nicht anwendbar trennen. Abschaltung nur bei nachweisbarem Zustand; unbekannte Referenzursache und nicht bewertbare Einzelzellen ausweisen. **Stand 28.11.2026 – erledigt:** Kein Wert ist nie 0, Abschaltung nur bei Nachweis, unbekannte REF-Ursache getrennt (8.8.0).
- [x] **PDF-035 · P0/B – Logging-Engine.** Eine Run-ID für alle Phasen; persistente strukturierte Ereignisse, eindeutige Fehlerstufen, auch bei Abbruch/Exception. Schreibfehler melden, keine Erfolgsvortäuschung. **Stand 28.11.2026 – erledigt:** Run-ID, JSONL-Ereignisse, Fehlerstufen, auch bei Abbruch.
- [x] **PDF-036 · P1/B – Textprotokoll.** Lesbarer `run.log` konsistent mit PowerFactory-Ausgabefenster; Zeitstempel, Schritte, Kontext, Laufzeiten und Fehler. **Stand 28.11.2026 – erledigt:** `run.log` mit Version in jeder Zeile.
- [x] **PDF-037 · P1/B – Strukturierte Logs.** JSON/JSONL für Konfiguration, Resultatinventar, Timing, Manifest, Wiederherstellung und Zusammenfassung. Schema versionieren; keine massenhaften per-Zelle-Logs. **Stand 28.11.2026 – erledigt:** Konfiguration, Manifest, Timing, Wiederherstellung, Zusammenfassung als JSON; Protokollschema 1.0.
- [x] **PDF-038 · P1/B – Performanceprotokoll.** Phasenzeit, Zähler, Peak-Speicher (Messgrenze benennen), native Calls, Cache-/Reuse-Effekt und Publish-Volumen. Keine behaupteten Heartbeats während ununterbrechbarer nativer Calls. **Stand 28.11.2026 – erledigt:** Phasenzeiten, Zähler, Spitzenspeicher mit Messgrenze.
- [x] **PDF-039 · P0/B – Wiederherstellung des Modellzustands.** Änderungen vor Berechnung sichern und auch bei Fehler/Abbruch zuverlässig rückgängig machen; Verifikation, `RESTORE_FAILED` bei nicht nachgewiesener Wiederherstellung. Kein Erfolgsstatus ohne Wiederherstellungsnachweis. **Stand 28.11.2026 – erledigt:** `StateGuard` mit Rücklese-Prüfung, `StateRestoreError`, Wiederherstellungsprotokoll.
- [x] **PDF-040 · P0/B – Fehlerdiagnose.** Berechnungs-, Daten-, Bewertungs-, Publikations- und Renderfehler getrennt erfassen. Betroffene Läufe und Zustände sichtbar machen; Logs auch für fehlgeschlagene Läufe behalten. **Stand 28.11.2026 – erledigt:** Getrennte Status für Berechnung, Auswertung, Publikation; Fehlerdiagnose im Log.
- [x] **PDF-045 · P0/B – Logging-Regression.** Fehler-/Abbruch-/Schreibfehlerpfade, Run-ID, Vollständigkeit und Wiederherstellung testen. Dokumentieren, welche Phasen nativ beobachtbar sind. **Stand 28.11.2026 – erledigt:** `test_run_log.py`, `test_production_hardening.py`, `test_log_levels.py`.

## A2. Neue PDF-Erweiterungen (PDF-E01 bis PDF-E12)

- [x] **PDF-E01 · P1/B – Thermisches Histogramm.** Im Kapitel Thermal Assessment integrieren, gesamter Auslastungsbereich und isolierter Verletzungsbereich. Konfigurierbare Klassenbreite; REF und Szenarien identische Klassen; getrennte n-0-/n-1-Aggregation. Abnahme: Balkensummen entsprechen gültiger gewichteter Dauer. **Stand 28.11.2026 – erledigt:** 8.9.0: Thermal Assessment, Voll- und Verletzungsbereich, Klassenbreite einstellbar, Balkensummen = Dauer mit Wert (Test). n-1 als Überschreitungstabelle, nicht als Histogramm. Native Abnahme offen.
- [x] **PDF-E02 · P1/B – Kumulative Auslastungskurve.** Direkt neben Histogramm oder einzeln wählbar. Exakte Dauer an Schwellen aus vollständigen Werten; Null-/Leerzustände und unbekannte Abdeckung sichtbar. Abnahme: ausgewählte Kurvenpunkte entsprechen Rohdatenabfrage, Intensität rechnerisch konsistent. **Stand 28.11.2026 – erledigt:** 8.9.0: neben dem Histogramm oder einzeln; Summentabelle mit/ohne Wert. Native Abnahme offen.
- [x] **PDF-E03 · P1/E – Spannungshistogramm.** In Voltage Assessment integrieren, bandbezogene Unter-/Überspannung getrennt; lesbare Vergleichsdiagramme für mehrere Szenarien. **Stand 28.11.2026 – erledigt:** 8.9.0: Voltage Assessment, Unter-/Überspannung getrennt.
- [x] **PDF-E04 · P1/E – Kumulative Spannungskurven.** Unter- und Überspannungsdauer an konfigurierbaren Schwellen; getrennt von thermischen Einheiten und n-1-Studienzeiten. **Stand 28.11.2026 – erledigt:** 8.9.0: Dauer unter/über dem Band, getrennt von thermischen Einheiten.
- [x] **PDF-E05 · P0/E – Grid-Auswahl für fachlichen Bewertungsumfang.** Separate Mehrfachauswahl im Fallmanager (standardmäßig alle gültigen Grids). Gesamturteil ausschließlich über ausgewählten Umfang, vollständige physikalische Berechnung beibehalten. Unterschied zwischen Bewertungsumfang und zusätzlicher Berichtsausgabe klar benennen. Diese separate Scope-Einstellung ist ein ergänzender Vorschlag; die optionale Grid-Ausgabe ist bestätigt. **Stand 28.11.2026 – erledigt:** Bewertungsumfang über *Network scope → Report filter* (`monitoring_grids`), Berechnung unverändert; Grid-Ausgabe getrennt (PDF-E07).
- [x] **PDF-E06 · P1/B – Optionales Grid Assessment.** Nur erzeugen, wenn im Fallmanager aktiviert. Gemeinsame Übersicht, einzelne Zusammenfassungen oder beide; keine leeren Seiten bei deaktivierter Option. **Stand 28.11.2026 – erledigt:** 8.9.0: Kapitel nur bei Auswahl; Übersicht, Einzelzusammenfassung oder beides.
- [x] **PDF-E07 · P1/B – Mehrfachauswahl zu druckender Grids.** Von fachlichem Scope getrennte Auswahl; nur Grids innerhalb des gültigen Bewertungsumfangs drucken. Einstellungen in beiden GUIs gleich behandeln; keine stillschweigende Erweiterung des Umfangs. **Stand 28.11.2026 – erledigt:** 8.9.0: `report_grids`, nur Grids des Bewertungsumfangs, Grid außerhalb wird als nicht bewertet genannt.
- [x] **PDF-E08 · P1/B – Grid-Szenario-Matrix.** Zeilen Grids, Spalten Szenarien; Status einschließlich nicht abschließend bewertbar, Zahl neuer/verschärfter Befunde, Maximalwert, relevante Intensität und Abdeckung. Einzelurteile aus Befunden ableiten, nicht aus gemittelten Maxima. **Stand 28.11.2026 – erledigt:** 8.9.0: `ScriptedGridMatrix` mit Urteil je Grid und Fall, Befundzahlen, n-1-Befunden.
- [x] **PDF-E09 · P1/B – Einzelübersicht je Grid.** Kompakte Seite/Abschnitt mit technischem Urteil, REF-/Szenarienvergleich, wesentlichen thermischen, Spannungs- und n-1-Befunden sowie Qualität. Gemeinsame Übersicht und Einzelseiten unabhängig wählbar. Ca. eine Seite je Grid ist Planungsziel, kein garantiertes Limit. **Stand 28.11.2026 – erledigt:** 8.9.0: `ScriptedGridSummary` je Grid und Fall (Urteil, thermisch, Spannung, n-1, Qualität) als Tabelle, keine eigene Seite je Grid.
- [x] **PDF-E10 · P1/B – GUI-Konfiguration.** Diagramme ein/aus, Histogramm-Klassenbreite und Bereich, kumulative Schwellen, nebeneinander/einzeln, Grid-Übersicht/Einzelbericht. Persistente Einstellungen, sinnvolle Defaults, Validierung der Zahlenwerte; keine GUI-Pflicht für unveränderten Standardbericht. **Stand 28.11.2026 – erledigt:** 8.9.0: Seite *Charts and grids* in Tk und Qt, validiert, gespeichert (Einstellungen 1.3).
- [x] **PDF-E11 · P0/B – Designer/Datenvertrag erweitern.** Nur notwendige Tabellen und Seiten in Master-Struktur ergänzen. Daten pro Szenario, Zustand, Grid, Klasse/Schwelle, Dauer, Einheit und Qualität; Versionen und Inventar aktualisieren. Nicht gedruckte Tabellen nicht unnötig publizieren. **Stand 28.11.2026 – erledigt:** Vertrag 7.7 (5 Tabellen, 36 Diagrammquellen), Inventar aktualisiert, nicht gedruckte Tabellen ohne Zeilen.
- [ ] **PDF-E12 · P0/B – Kompaktheit und Rendering.** Bestehende Thermal-/Voltage-Kapitel bevorzugt erweitern; keine neue redundante Kapitelserie. Rendering mit 1, 5 und vielen Szenarien, mehreren Grids, Leerfällen, extremen Werten und gewählten Varianten. Seitenbedarf und Lesbarkeit nachweisen. **Stand 28.11.2026 – teilweise:** Bestehende Kapitel erweitert; lokal mit 6 Fällen gerendert, 7+ Fälle nur per Test; Seitenbedarf mit vielen Fällen/Grids nicht gemessen.

## A3. Spezifische Restprüfung vor PDF-Freigabe

Die folgenden Punkte stammen aus der früheren Quellcodebesprechung des genannten Commits; sie sind als Prüfhypothesen zu verstehen, nicht als erneute Verifikation des heutigen Codes. Sie konkretisieren PDF-003/009/010/011/012/013/026/027:

- Erwartetes Raster aus `qds_grid` bzw. Studienkonfiguration statt aus beobachteten `row_steps` ableiten; Abdeckung einzelner Elemente statt nur Zeilen mit irgendeinem Wert erfassen.
- Fehlende Zellen in Klassifikation und Vergleich nicht als deenergized oder OK interpretieren. EXCEEDED bei fehlender REF nicht automatisch als NEW zählen.
- Referenz-only und n-1-only Fälle sauber kennzeichnen; keine positive Planungsaussage bei fehlendem Planungsscope oder unvollständiger Referenz.
- Freischaltungseffektivität und Persistenz nur mit gültiger Konvergenz sowie nachgewiesener Schaltwirkung beurteilen. Fehlende erste Zeit nach Fensterende nicht als sofortige Rückkehr ausgeben.
- Intensität unbekannter/teilweise bekannter Reihen ausdrücklich als unbekannt bzw. bekannte Teilsumme behandeln; unbekannt nicht durch 0 maskieren.
- Vertikale Vergleiche auf per-Zeitpunkt tatsächlich vergleichbare Zellen begrenzen. Kontingenzscope und Vergleichsgrenzen dokumentieren.
- n-1-Studienzeitgewicht aus konfiguriertem Schritt und Fenstergrenzen, nie aus Abstand disjunkter angeforderter Zeiten.
- Native Kompatibilität, Release-Evidenz, tatsächliche Testresultate und Wiederherstellung alter Designer-Vorlagen prüfen. Lokaler Stimulsoft-Test ist kein PowerFactory-Nachweis.

**Stand 28.11.2026:** Erwartetes Raster aus dem QDS-Zeitraum (`edge_steps`, ohne letzten Periodenschritt und ohne
Neuauswertung), fehlende Zellen nie OK/abgeschaltet, EXCEEDED ohne REF nicht NEW, Intensität mit Untergrenze,
Studienzeitgewicht aus dem Raster: umgesetzt. Offen: Nichtkonvergenz vs. fehlende Zeile bei n-1 (DEV.md O2), (n-1)' außerhalb
der Fenster (W3), native Kompatibilität und Release-Evidenz.

## A4. Zielstruktur des Berichts

Logische Abschnitte (nicht notwendigerweise jeweils eigene Designer-Seiten oder physische Seiten): Cover and Scope, Executive Summary, Network State Matrix, Planned Outages, Scenario Comparison, Thermal Assessment (Histogramm + kumulativ), Voltage Assessment (Verteilungen + kumulativ), Contingency Assessment, Time Criticality, Outage Effectiveness, Calculation Quality, Methodology and Evidence. Optional: Grid Assessment und bestehende Technical Registers (Detailed). Platzierung innerhalb der bestehenden Master-Struktur nach Rendering bestimmen.

---

# Teil B – Grid Analysis (Dashboard)

Repository: <https://github.com/hibra20/grid-analysis>

Ziel: vollständige fachliche Jahresgesamtauswertung auf mindestens dem Informationsniveau des kompakten PDF-Berichts, zusätzlich dynamische Filterung, frei konfigurierbare Plots, Drill-down, Netzkarte und wirtschaftliche Redispatch-Auswertung. Keine Neuentwicklung des Frontends oder Austausch der vorhandenen Figma-SVG-Netzkarten ohne nachgewiesenen Bedarf.

## B1. Ursprüngliche 42 Dashboard-Aufträge

### B1.1 Analyse und Methodik (A001–A010)

- [x] **A001 · P0/B – Vier-Netzzustandsmatrix.** Vier Zustände und vier Pfeile anklickbar, mit gefilterten Befundlisten und Vergleichsansicht. Bei allen Szenarien Grid-/Szenario-Matrix, Einzelfall zeigt zugehörige vier Zustände. Siehe DASH-E03/E04. **Stand 28.11.2026 – erledigt:** Zustandsmatrix der gewählten Szenarios mit vier Zuständen und vier anklickbaren Vergleichen und Befundlisten (`StateMatrix.tsx`, `stateMatrix.ts`, `/scenarios/{id}/n1-states`); im Browser geprüft. Grid-Szenario-Matrix siehe DASH-E25.
- [ ] **A002 · P0/B – Absolute Bewertung.** Belastung, Spannung und weitere freigegebene Kriterien je Zustand und Zeit gegen zugehörige Grenzen bewerten; unabhängig von REF. **Stand 28.11.2026 – teilweise:** Absolute Einstufung im Frontend (`outageAssessment.ts`), nicht im Backend.
- [ ] **A003 · P0/B – Relative Bewertung.** Zeitgleiche Vergleiche, Befundklassen und gemischte Wirkungen gemäß M-C02/C03; Referenzidentität und Qualität berücksichtigen. **Stand 28.11.2026 – teilweise:** Belastung und Spannung zeitgleich, Befundklassen reduziert (caused/aggravated/preexisting/unknown; IMPROVED/RESOLVED nur in der Zustandsmatrix).
- [ ] **A004 · P0/B – Intensitäten.** Thermische PP·h, obere/untere p.u.·h, getrennte n-1-Kennzahlen und Grid-/Zeitaggregation. Vollständigkeit mitführen, keine bloße Anzahl Messpunkte. **Stand 28.11.2026 – teilweise:** Thermische PP·h je Leitung/Szenario (Fenster, Periode, REF) in der Detailtabelle; Spannungs- und n-1-Intensität offen.
- [x] **A005 · P0/B – Zeitgleiche Belastungsänderungen.** Max./min. Δ(t), Zeit und Wertepaare bestimmen, nicht Differenz unabhängiger Extrema. Früher gesichtete `across.py`-Differenz (Zeile 506 im betrachteten Stand) gezielt prüfen und bisherige Kennzahl korrekt umbenennen bzw. ersetzen. **Stand 28.11.2026 – erledigt:** 28.11.: `delta` = zeitgleiche Änderung größten Betrags, `delta_up`, `delta_time`, `delta_pairs`; alte Kennzahl als `maxima_delta`; „aggravated“ nur bei zeitgleicher Erhöhung; Zellenversion 2. Tests Backend und Frontend.
- [x] **A006 · P0/B – Zeitgleiche Spannungsänderungen.** ΔU(t), Extremwerte und Zeitpunkt, getrennt nach Bandrichtung; keine Differenz zeitlich unabhängiger Minima/Maxima als synchroner Effekt. **Stand 28.11.2026 – erledigt:** ΔU zeitgleich je Knoten (größter Abfall/Anstieg mit Zeit, `_voltage_change_fields`), Seite zum Band, Einstufung danach (Tests).
- [ ] **A007 · P0/B – n-1 gegen (n-1)′.** Identische Kontingenz, Betriebsmittel, Zeitpunkt und Kriterium paaren. Absolute Vor-/Nach-Ausfall-Zustände sowie horizontalen Freischaltungseffekt getrennt auswerten. Sparse-Grenzen und fehlende Paare explizit. **Stand 28.11.2026 – teilweise:** n-1 und (n-1)' je Zweig gepaart (schlimmste Kontingenz) in der Zustandsmatrix: neu/schlechter/besser/behoben; Paarung je Kontingenz und Zeitpunkt als Bewertung offen.
- [ ] **A008 · P0/B – Technisches Urteil.** Aus versionierter Backend-Bewertungsengine, mit Gründen, Scope und Qualität. Vier Urteilskategorien inklusive nicht abschließend bewertbar; keine Kompensation durch Verbesserungen oder Kosten. **Stand 28.11.2026 – teilweise:** Urteile mit Gründen im Frontend; keine versionierte Backend-Engine.
- [x] **A009 · P0/B – Datenqualität.** Erwartete, verfügbare, gültige und nicht auswertbare Zeiten/Zellen, native Konvergenz, Provenienz und Sparse-Abdeckung sichtbar machen. Unbekannte Konvergenz nicht positiv bewerten. **Stand 28.11.2026 – erledigt:** Ergebnisqualität: erwartete Zeitschritte aus dem Studienzeitraum, fehlende davor/innen/danach, Konvergenz (Solver-Flag oder abgeleitet), fehlende Einzelwerte; n-1-Abdeckung je Szenario (Studienzeiten, unlesbare Zellen, Aufzeichnungsgrenzen); fehlende Schritte verhindern ein positives Urteil (Tests, im Browser geprüft). Provenienz über Calculation context und Restore-Paket.
- [ ] **A010 · P1/B – Reserven.** Thermische und elektrische Mindestreserven, zeitlicher Reserveschwund, grenznahe Anlagen und Dauer; Drill-down auf kritische Zeitpunkte. **Stand 28.11.2026 – offen:** Keine Reservekennzahlen.

### B1.2 Datenmodell und Storage (D001–D008)

- [ ] **D001 · P0/B – Stabile Betriebsmittelidentität.** Native IDs/mRID/UUID bzw. verifizierte Mappings benutzen. Keine Zuordnung nur nach Namen; historische unklare Identitäten markieren. Asset- und Asset-Version trennen. **Stand 28.11.2026 – offen:** Nicht bearbeitet.
- [ ] **D002 · P0/B – Modellrevisionen.** Modellfingerprint, Revision, relevante Stammdaten, Topologie und Gültigkeit nachvollziehbar speichern. Ergebnisse inkompatibler Revisionen nicht automatisch paaren. **Stand 28.11.2026 – offen:** Nicht bearbeitet.
- [ ] **D003 · P0/B – Netzzustände als eigenständige Entität.** Hintergrundfreischaltungen, geplante Freischaltungen, Kontingenzkontext, Berechnung und physikalischen Zustand eindeutig verknüpfen. Ein Zustand kann in mehreren Szenarien verwendet werden. **Stand 28.11.2026 – offen:** Nicht bearbeitet.
- [ ] **D004 · P1/B – Datenmodell konsolidieren.** Bestehende `gl_*`, `pf_*` und `analysis_*` Strukturen inventarisieren, doppelte Speicherung und divergente Semantik reduzieren. Keine destruktive Migration vor Abhängigkeitsanalyse. **Stand 28.11.2026 – offen:** Nicht bearbeitet.
- [ ] **D005 · P1/B – n-1-Daten nach Parquet.** Sparse-Zellen mit Status, Aufzeichnungsgrenze und Provenienz unverändert erhalten. DuckDB-Abfragen und Archiv-Restore benchmarken; SQLite-Kompatibilität sicherstellen. Siehe PERF-06. **Stand 28.11.2026 – offen:** n-1-Daten weiter in SQLite (`gl_n1_*`).
- [ ] **D006 · P1/B – Relationale Szenario-Kennzahlen.** Filter- und aggregierbare Kennzahlen statt ausschließlich großer JSON-Zellen; `pf_scenario_cells` ggf. als Cache behalten, nicht als einzige Wahrheit. Granularität und Indizes anhand Abfrageprofil wählen. **Stand 28.11.2026 – offen:** Nicht bearbeitet.
- [ ] **D007 · P0/B – Referentielle Integrität.** Fremdschlüssel bzw. verifizierte Cross-Store-Beziehungen, eindeutige Run-/Dataset-IDs, Manifest, Checksummen und Konsistenzprüfung. Teilimporte und verwaiste Dateien erkennen. **Stand 28.11.2026 – teilweise:** Prüfsummen der Parquet-Dateien und Importvalidierung vorhanden; keine vollständige Konsistenzprüfung.
- [ ] **D008 · P0/B – Gemeinsame Ergebnisse nur einmal speichern.** Identische REF-/Kontingenz-Datasets referenzieren statt kopieren; Identität über Fingerprint und vollständige Berechnungseinstellungen nachweisen. Archiv muss alle Referenzen konsistent erhalten. **Stand 28.11.2026 – offen:** REF-Läufe je Szenario getrennt gespeichert; die Verteilung zeigt je eindeutigem REF-Lauf eine Serie.

### B1.3 Backend-Bewertungsengine (B001–B006)

- [x] **B001 · P0/B – Versionierte Kriterienprofile.** Grenzen, Warnbänder, Toleranzen, Einheiten, Bewertungsregeln und Gültigkeit versionieren; Ergebnisse und Exporte auf Profilversion zurückführen. **Stand 28.11.2026 – erledigt:** Versioniertes Kriterienprofil je Ergebnisdatenbank (`criteria.py`, `/criteria`): jede Änderung eine unveränderliche Version mit Name, Zeit und Regelversion, ältere aktivierbar, alle Browser nutzen die aktive Version, Anzeige „Limits · vN“ (Tests, im Browser geprüft). Exporte nennen die Version noch nicht.
- [ ] **B002 · P0/B – Zentrale Backend-Bewertung.** Python/DuckDB statt konkurrierender fachlicher Frontend-Entscheidungen; TypeScript rendert Ergebnisse und löst neue Auswertung aus. Bestehende Frontend-Regeln und Tests auf fachliche Gleichwertigkeit bzw. Korrektur prüfen. **Stand 28.11.2026 – offen:** Bewertung im Frontend.
- [ ] **B003 · P0/B – Bewertungsresultate speichern.** Befunde, technische Urteile, Gründe, Scope, Kriterienversion und Provenienz persistieren oder versionsgebunden materialisieren; wiederholbar und invalidierbar. **Stand 28.11.2026 – offen:** Nicht bearbeitet.
- [ ] **B004 · P0/B – Rohdaten, Kennzahlen, Urteile trennen.** Unveränderliche Ergebniswerte; abgeleitete Statistiken und regelabhängige Bewertungen separat. Filter-/Grenzwertänderung überschreibt keine Rohdaten. **Stand 28.11.2026 – teilweise:** Rohwerte unveränderlich (Parquet), Zellen als Cache; Urteile nicht persistiert.
- [ ] **B005 · P0/B – Grenzwertmodell.** Native und gewählte Bewertungsgrenzen, kV-/Anlagenspezifik, Zeitabhängigkeit und Toleranz konsistent verwenden. Keine parallelen unbeschrifteten PowerFactory-/Browser-Grenzen. **Stand 28.11.2026 – teilweise:** Gewählte Bewertungsgrenzen (Profil) und native PowerFactory-Grenzen sind im Limits-Dialog und in der Doku getrennt benannt; zeitabhängige und anlagenspezifische Grenzen im Dashboard offen.
- [ ] **B006 · P1/B – Grenzwertunabhängige Aggregate.** Min/Max, Summen, Verteilungen und geeignete Zeitblöcke so vorbereiten, dass neue Regeln keine physikalische Neuberechnung erfordern. Für nicht exakt rekonstruierbare Schwellen Rohdaten verwenden. **Stand 28.11.2026 – teilweise:** Beim Import vorbereitete Statistiken (`prepared.py`); Verteilungen bei neuer Schwelle aus Rohdaten.

### B1.4 PowerFactory-Bridge und Berechnungsperformance (P001–P012)

- [ ] **P001 · P0/B – Phasenmessung.** Native Berechnung, ElmRes-Auslesen, Konvertierung, Schreiben, Validierung, Auswertung und API getrennt messen; gemeinsame Run-ID. Native und synthetische Messwerte unterscheiden. **Stand 28.11.2026 – offen:** Nicht bearbeitet.
- [ ] **P002 · P0/B – Berechnungsidentität.** Schlüssel aus Modellrevision, Zustand, Kontingenzen, Raster/Fenstern, Variablen, Solver- und relevanten Einstellungen; nur bei erwiesener Identität wiederverwenden. **Stand 28.11.2026 – offen:** Nicht bearbeitet.
- [ ] **P003 · P1/B – Gemeinsame n-1-Referenz.** Vereinigung der benötigten Studienzeitpunkte kompatibler Szenarien, Referenz einmal rechnen und referenzieren. Disjunkte Fenster fachlich korrekt gewichten. **Stand 28.11.2026 – offen:** Nicht bearbeitet.
- [ ] **P004 · P1/B – Kontingenzfenster.** Berechnungsumfang auf bestätigte Studienfenster optimieren, ggf. Vor-/Nachlauf separat; fehlende außerhalb liegende Ergebnisse als nicht untersucht kennzeichnen. **Stand 28.11.2026 – offen:** Nicht bearbeitet.
- [ ] **P005 · P1/B – Native n-1-Parallelisierung.** Unterstützte PowerFactory-Funktionen, Lizenz und Ressourcen prüfen, vergleichen und nur bei nachgewiesener Gleichwertigkeit einsetzen. **Stand 28.11.2026 – offen:** Nicht bearbeitet.
- [ ] **P006 · P1/B – QDS-Parallelisierung.** Native Möglichkeiten und zeitabhängige Vorgeschichte prüfen; keine unzulässigen Thread-/Prozesszugriffe auf dieselbe PowerFactory-Sitzung. **Stand 28.11.2026 – offen:** Nicht bearbeitet.
- [ ] **P007 · P1/B – Berechnungszeitraum verkürzen.** Nur wenn Vorgeschichte, Regler, Speicher und Zustände gleichwertig bleiben. Keine blinde Beschränkung auf Freischaltungstage. **Stand 28.11.2026 – offen:** Nicht bearbeitet.
- [ ] **P008 · P1/B – Variablenauswahl.** Nur tatsächlich benötigte Messgrößen aufzeichnen, aber alle Pflichtkriterien, Qualitätsmerkmale und später zugesagten Auswertungen erhalten. Inventar und Auswirkungen dokumentieren. **Stand 28.11.2026 – offen:** Nicht bearbeitet.
- [ ] **P009 · P0/B – Früher Import und Wiederherstellung.** Native Ergebnisse sicher und inkrementell übernehmen, konsistente Laufveröffentlichung und verifizierte Wiederherstellung. Keine halbfertigen Läufe als vollständig anzeigen. **Stand 28.11.2026 – teilweise:** Fallweiser Import, Dashboard öffnet nach dem ersten Fall; Wiederherstellung nicht geprüft.
- [ ] **P010 · P2/B – Unabhängige Szenarioprozesse.** Isolierte Modellkopien/Sitzungen und Ressourcenbudget untersuchen. Erst nach Lizenz-/API-Prüfung, Ergebnisvergleich und Benchmark aktivieren. **Stand 28.11.2026 – offen:** Nicht bearbeitet.
- [ ] **P011 · P2/B – Optionales Screening.** Schnelle Näherungsverfahren nur als gekennzeichnete Vorprüfung; nie Ersatz für notwendige vollständige physikalische Berechnung oder negatives/positives Urteil ohne Nachweis. **Stand 28.11.2026 – offen:** Nicht bearbeitet.
- [ ] **P012 · P1/B – API-/Export-Overhead.** Native Call-Zahl, Datenblöcke, Kopien, Arrow/Parquet-Schreiben, JSON-Größe und Publikation messen; Engpass gezielt beheben. **Stand 28.11.2026 – offen:** Nicht bearbeitet.

### B1.5 Import, Validierung und Benchmarks (I001–I006)

- [ ] **I001 · P0/B – Persistente Importvalidierung.** Schema, Inventar, Identität, erwartete Zeiten/Zellen, Qualität, Checksummen und Commitstatus einmal zuverlässig prüfen und revisionsgebunden speichern. Beschädigte Daten nicht still laden. **Stand 28.11.2026 – teilweise:** Validierung beim Laden (`analysis/validation.py`); revisionsgebundene Speicherung nicht geprüft.
- [ ] **I002 · P1/B – n-1 Single Pass.** Rohzellen möglichst in einem Importdurchlauf lesen, schreiben und benötigte Statistiken bilden; keine wiederholten Vollscans ohne Nutzen. Resultatgleichheit prüfen. **Stand 28.11.2026 – offen:** Nicht bearbeitet.
- [ ] **I003 · P1/B – Unbenutzte Aggregate prüfen.** `gl_n1_hourly`, `pf_area_times`, `pf_area_flows` und weitere Kandidaten nur nach tatsächlicher Reader-/Export-/Archiv-Abhängigkeitsanalyse entfernen oder bedarfsgerecht erzeugen. **Stand 28.11.2026 – offen:** Nicht bearbeitet.
- [ ] **I004 · P1/B – DuckDB-Auswertung optimieren.** Projektion, Filter-Pushdown, geeignete Row Groups und Joins, Metadaten-Caches; `EXPLAIN ANALYZE` und reale Abfrageprofile dokumentieren. **Stand 28.11.2026 – teilweise:** Verteilung per GROUP BY statt bedingter Summen (6× schneller je Lauf); kein `EXPLAIN ANALYZE`-Profil.
- [ ] **I005 · P0/B – Reproduzierbare Benchmarks.** Kleine, breite und vollständige Jahresdaten, n-0/n-1, Redispatch und Karte; P50/P95, cold/warm, Speicher, IO, Import und Browser getrennt messen. **Stand 28.11.2026 – teilweise:** Benchmarks in `docs/PERFORMANCE.md` (Seiten, Redispatch, Verteilung 28.11.); kein P50/P95-Satz.
- [ ] **I006 · P0/B – Native Validierung.** Realer PowerFactory-Lauf, unterstützte Version (2026 als vorgeschlagener Teststand), native Resultatwerte und Restore; synthetische Tests allein genügen nicht. **Stand 28.11.2026 – offen:** Keine native Validierung durch Entwicklung.

### B1.6 Ergänzungen: Parquet-Direktimport und mehrere Datenbanken (I007–I009)

- [ ] **I007 · P1/B – Parquet-Dateien oder Verzeichnis direkt laden.** Einzelne `.parquet`-Dateien und Verzeichnisse mit mehreren Parquet-Dateien auch ohne bestehende SQLite-Datenbank und ohne Dashboard-Archivmanifest öffnen/importieren können. Schema, verfügbare Metadaten und Zuordnungen prüfen; notwendige Arbeitsdatenbank bei Bedarf automatisch anlegen. Fehlende Szenario-, Betriebsmittel-, Referenz- oder Zeitinformationen konkret anzeigen und erforderliche Zuordnungen ermöglichen, statt sie zu erfinden. **Stand 28.11.2026 – offen:** Bisher setzt der Parquet-Archivimport `manifest.json` und einen neuen SQLite-Zielpfad voraus; direkter Import einzelner Dateien oder eines Verzeichnisses ohne Archivmanifest fehlt.
- [ ] **I008 · P1/B – Mehrere Datenbanken gleichzeitig laden.** Mehrere Ergebnisdatenbanken in einer Dashboard-Sitzung öffnen, ihre Inhalte auswählen und gemeinsam auswerten bzw. vergleichen können. Herkunft je Analyse und Lauf sichtbar halten; gleichnamige Szenarien und kollidierende IDs eindeutig zuordnen. Gemeinsame fachliche Vergleiche nur bei kompatiblen Modellrevisionen, Referenzen, Zeitrastern und Einheiten zulassen. **Stand 28.11.2026 – offen:** Das Dashboard wählt derzeit eine aktive Ergebnisdatenbank.
- [ ] **I009 · P1/B – Datenbanken zu einer Ergebnisdatenbank zusammenführen.** Mehrere Ergebnisdatenbanken in eine neue gemeinsame Datenbank mergen können, einschließlich zugehöriger Parquet-Messwertdateien. Vorab Inhalte, Dubletten und Konflikte anzeigen; Identitäten und Referenzen konsistent übernehmen bzw. umschlüsseln, Herkunft erhalten und nur nachgewiesen identische Datensätze deduplizieren. Quellen erhalten, das Ergebnis vollständig validieren und atomar veröffentlichen; Fehler oder Abbruch dürfen keine scheinbar vollständige Zieldatenbank hinterlassen. Siehe D001/D002/D007/D008 und I001. **Stand 28.11.2026 – offen:** Zusammenführung noch nicht implementiert.

## B2. Frühere ergänzende Vorschläge – explizit nicht pauschal als bestätigt zählen

Soweit die nachfolgenden Positionen durch neuere bestätigte Anforderungen konkretisiert wurden, gilt die jeweilige neue Aufgabe. Ansonsten bleibt die Detailentscheidung offen.

| ID | Ergänzender Umfang | Bezug / Entscheidung | Stand 28.11.2026 |
|---|---|---|---|
| A011 | Episoden und Dauer zusammenhängender Verletzungen | M-C08; fachlich präzisieren, Dashboard-Drill-down | PDF erledigt; Dashboard offen |
| A012 | Freischaltungseffektivität | M-C09; native Schaltevidenz erforderlich | PDF indirekt; Dashboard offen |
| A013 | Spillover/Persistenz | M-C09; Fenster und nicht untersuchte Zeiten | PDF teilweise; Dashboard offen |
| A014 | Heatmaps | DASH-E21/E22; Jahres-/Monatsdarstellung | teilweise (Kosten-Heatmap) |
| A015 | Plot Explorer | DES-06, DASH-E27–E30 | teilweise |
| A016 | Evidenz- und Provenienzansicht | A009, B003, I001 | teilweise (Ergebnisqualität, Restore-Paket) |
| A017 | n-1-Intensität | M-C11, A004; Aggregationsdefinition bestätigen | PDF erledigt; Dashboard offen |
| D009 | Ziel-Datenmodell mit stabilen Entitäten | D001–D008; konkrete Tabellen erst nach Inventar | offen |
| D010 | Versionierte externe/native Mappings | D001; keine Namensheuristik ohne Evidenz | offen |
| D011 | Sichere Migration mit Rollback | D007; siehe B8 | offen |
| D012 | Archivkonsistenz und Wiederherstellung | D007/D008/I001 | teilweise (Archiv-Export/-Import vorhanden) |
| D013 | Kennzahlenkatalog | B001/B004/B005, siehe B8 | offen |
| B007 | Einheitlicher Befundkatalog | M-C03, B002 | offen |
| B008 | Sparse-Bewertung | M-C11, A007, D005 | offen |
| B009 | Interne Neuauswertung ohne PF | B002/B004, DASH-E10 | teilweise (Neuauswertung im Frontend) |
| P013 | Interne Strukturierung der Dashboard-Bridge | Nur wenn sinnvoll, nicht auf PDF-Runtime übertragen | offen |
| P014 | Selektive Übernahme fachlicher Verbesserungen aus PDF | Unabhängig implementieren, kein gemeinsamer Runtime-Zwang | teilweise (zeitgleiches Δ, Verteilungen unabhängig übernommen) |
| I007 | Zusätzliche Regressionen und Integrationstests | I005/I006, B9 | teilweise |

PDF-Export als eigenständiges Dashboard-Feature war nicht beauftragt; keine Stimulsoft-Abhängigkeit einführen. CSV/PNG und bestehende Exporte erhalten und fachlichen Scope ergänzen.

## B3. Dashboard-Gesamtansicht und dynamischer Scope (DASH-E01–E15)

### B3.1 Zielaufbau

Vier Arbeitsbereiche werden als Entwurf vorgeschlagen: **Overview** (vollständige Zusammenfassung), **Evaluation** (fachliche Vertiefung), **Charts** (individuelle Arbeitsfläche), **Network** (Netzkarte, Anlage, Zeitpunkt, Redispatch). Wirtschaftliche Gesamtauswertung als klar sichtbarer Bereich in Overview/Evaluation bzw. vorhandener Economy-Navigation. Konkrete Menüführung an bestehende `WorkspaceRail` anpassen, keine doppelte Navigationshierarchie ohne Nutzen.

Permanent sichtbarer Header: gewählte Analyse/Datenrevision, Grid-Multiselect, Spannungsebene, Szenarien, Zeitintervall, Kriterienprofil. Native REF für technische Bewertung von frei gewählter Vergleichsbasis für Explorationsplots trennen.

- [ ] **DASH-E01 · P0/B – Overall Assessment.** Vollständige zentrale Auswertung analog kompaktem PDF: Urteil und Gründe, vier Zustände, Szenarien, thermische/Spannungs-/n-1-Befunde, Freischaltungen, Qualität, kritische Zeiträume sowie Redispatch-Zusammenfassung. Vorhandene Assessment-Ansicht als Grundlage nutzen. **Stand 28.11.2026 – teilweise:** Assessment overview vorhanden; Zustände, n-1 und Redispatch nicht in einer Gesamtansicht.
- [ ] **DASH-E02 · P0/B – Jahresgesamtauswertung.** Standard: gesamter Untersuchungszeitraum, alle fünf bzw. beliebig viele Szenarien + zugehörige REF. Keine Pflicht, erst ein Betriebsmittel auszuwählen. Stundenraster nicht fest auf 8.760 kodieren; Schaltjahre, abweichende Raster und Zeitzonen korrekt. **Stand 28.11.2026 – teilweise:** Alle Szenarien der Analyse über den gesamten Zeitraum ohne Anlagenauswahl; Rasterannahmen nicht geprüft.
- [x] **DASH-E03 · P0/B – Interaktive Zustandsmatrix.** A001 umsetzen; je Zustand absolute Befunde, Abdeckung und technische Einordnung. n-0 und n-1 nicht als austauschbare Filter für ein angebliches Gesamturteil behandeln; Urteil über den tatsächlich bewerteten Umfang eindeutig. **Stand 28.11.2026 – erledigt:** Zustandsmatrix mit absoluten Befunden je Zustand, nicht berechnete Sweeps als solche gekennzeichnet; folgt Scope und Zeitraum.
- [x] **DASH-E04 · P0/B – Vier anklickbare Vergleiche.** Horizontaler Freischaltungs- und vertikaler Kontingenzeffekt jeweils mit eigener Vergleichslogik, Liste, Plot und Zeit-/Kontingenzbezug. Auswahl verändert Drill-down, nicht unbeabsichtigt globale Bewertung. **Stand 28.11.2026 – erledigt:** Vier Vergleiche anklickbar mit eigener Liste (horizontal Freischaltung, vertikal Kontingenz); ändert den globalen Umfang nicht.
- [ ] **DASH-E05 · P0/B – Kritische Befundlisten.** Direkt auf Overview, nicht ausschließlich in Detailansicht. Filter nach Status, Kriterium, Grid, Szenario, Zustand und Schwere; Top-N mit Gesamtzahl, vollständige Liste abrufbar. **Stand 28.11.2026 – teilweise:** Befundlisten in Assessment und Detailtabelle; Filter nach Zustand/Schwere teilweise.
- [ ] **DASH-E06 · P0/B – Szenarienvergleich.** Technisches Urteil, NEW/WORSENED/PRE_EXISTING/IMPROVED/RESOLVED, Extremwerte, Dauer, Intensität und Qualität je Fall. Unbekannte Urteile in KPI-Zählung ausdrücklich mitführen. **Stand 28.11.2026 – teilweise:** Szenarienvergleich vorhanden; Befundklassen reduziert.
- [ ] **DASH-E07 · P1/B – Verknüpfte Analyse.** Klick auf KPI/Plot-Bereich filtert Befundliste und ermöglicht Drill-down auf Anlage, Zeit und Kontingenz; globale Auswahl versus lokaler Drill-down klar sichtbar, rücksetzbar. **Stand 28.11.2026 – teilweise:** Auswahl aus Tabellen/Karte öffnet Details; kein durchgängiges Drill-down aus Plots.

### B3.2 Dynamischer Bewertungsumfang

- [ ] **DASH-E08 · P0/B – Globaler Grid-Filter.** Vorhandene `EvaluationScopeBar` erweitern, permanent verfügbar. Bewertungsumfang aus stabilen Grid-IDs; Netzname allein keine Identität. Auswahl explizit im Ergebnisheader anzeigen. **Stand 28.11.2026 – teilweise:** Globaler Grid-Filter (`EvaluationScopeBar`); Grid-Identität über den Netznamen im Pfad.
- [ ] **DASH-E09 · P0/B – Grid-Mehrfachauswahl.** Beliebige Kombinationen, Alle/Keine, Suche bei vielen Grids, Auswahlchips; keine leere Auswahl als automatisch alle interpretieren. **Stand 28.11.2026 – teilweise:** Mehrfachauswahl über Ausschlusslisten vorhanden; Verhalten bei leerer Auswahl nicht geprüft.
- [ ] **DASH-E10 · P0/B – Automatische Neuauswertung.** Auswahländerung startet ohne Anwenden-Button Backend-Auswertung gespeicherter Resultate. Keine PowerFactory-Neuberechnung oder Rohdatenänderung; kurze Entprellung zulässig, solange dynamische Bedienung erhalten bleibt. **Stand 28.11.2026 – teilweise:** Filter wirken ohne Anwenden-Knopf auf die gespeicherten Ergebnisse (laut ASSESSMENT.md); nicht neu verifiziert.
- [ ] **DASH-E11 · P0/B – Netzbezogenes Gesamturteil.** Alle Kennzahlen, Befunde, Rankings, Matrizen und Standardplots auf ausgewählte überwachte Grids beschränken. Globalen Modell-/Solverfehler weiterhin sichtbar halten. Netzexterne Kontingenzen gemäß bestätigter Scope-Regel behandeln. **Stand 28.11.2026 – teilweise:** Kennzahlen, Listen, Plots und Redispatch folgen dem Scope; „Network at a time“-Verlauf nicht (eigene TODO-Liste des Repos).
- [x] **DASH-E12 · P0/B – Spannungsebene, Szenario und Zeit.** Globale Filter kombinierbar; insbesondere DES-05: Zeitfilter gilt für gesamte fachliche und wirtschaftliche Bewertung, nicht nur Zeitreihen. Vergleiche auf passende Zeitfenster und REF beschränken. Datum/Zeit in Anzeige eindeutig, interne UTC-Zuordnung. **Stand 28.11.2026 – erledigt:** Zeitraum gilt für die ganze Bewertung: Zellen je Szenario werden im Zeitraum gebildet (Fenster geschnitten, Periode begrenzt), damit Urteile, Kennzahlen, Matrizen, Listen, Verteilung, n-1 und Redispatch; im Browser geprüft (78 d → 3 d, Urteile neu). Zeitraum als eigener Filter in der Kopfleiste neben Grids (Schnellauswahl der Freischaltfenster), Szenariokatalog-Knopf schaltet um, Zeitleiste bleibt unverändert, Wechsel ohne Mischen alter und neuer Werte. Grid/Spannung/Szenario kombinierbar.
- [ ] **DASH-E13 · P0/B – Bewertungsfilter versus Plotfilter.** Individuelle Plotfilter dürfen das globale Urteil nicht unbemerkt verändern. Standardmäßig Scope erben; abweichenden Plotumfang explizit markieren. Technische Native-REF nicht durch explorativen Szenariovergleich ersetzen. **Stand 28.11.2026 – teilweise:** Diagramme haben eigene Auswahl; Kennzeichnung abweichenden Umfangs nicht durchgängig.
- [ ] **DASH-E14 · P1/B – Scope persistieren/exportieren.** In Lesezeichen, Ansichten, Links und Exportmetadaten Grid-IDs, Zeitraum, Szenarien, Kriterienversion und Datenrevision sichern. Wiederherstellung bei veränderter Datenrevision validieren. **Stand 28.11.2026 – teilweise:** Grid, Spannungsebene und Zeitraum im Link und in Lesezeichen; keine Kriterien-/Datenrevision.
- [ ] **DASH-E15 · P0/B – Konsistente asynchrone Aktualisierung.** Requests abbrechen oder veraltete Antworten anhand Scope-/Revisionsschlüssel verwerfen. Keine Kombination alter KPIs mit neuen Plots; während Neuauswertung Lade-/Veraltet-Status kennzeichnen. Fehler und leere Auswahl unterscheiden. **Stand 28.11.2026 – teilweise:** AbortController in den Ladepfaden; neue Verteilungskarte verwirft veraltete Antworten; nicht systematisch geprüft.

**Abnahme:** Grid A auswählen, Grid B abwählen, Zeitraum verkürzen und Szenario wechseln. Alle betroffenen Auswertungen einschließlich Redispatch reagieren automatisch auf denselben Scope; ein außerhalb liegender Befund wird nicht gezählt; keine erneute PowerFactory-Berechnung. Zurücksetzen stellt identische Gesamtwerte wieder her.

## B4. Standardplots und individuelle Arbeitsfläche (DASH-E16–E32)

- [x] **DASH-E16 · P0/B – Netzweites Auslastungshistogramm.** Vollbereich und Verletzungsbereich, zeitgewichtete Betriebsmittelstunden, relative Häufigkeit und optional eindeutige Betriebsmittel je Klasse; frei wählbare Klassenbreite; REF und Fälle auf gemeinsamen Grenzen. Vorhandene Zählhistogramme nicht unverändert als Dauer interpretieren. **Stand 28.11.2026 – erledigt:** 28.11.: serverseitig, Voll- und Verletzungsbereich, Element-Stunden, Klassenbreite frei, gemeinsame Klassen (`/across-scenarios/distribution`).
- [x] **DASH-E17 · P0/B – Kumulative Überschreitungskurve.** Exakte Funktion über Schwellen, dynamischer Grid-/Zeit-/Szenario-Scope, Legendenfilter und Schwellenwahl. Nebeneinander mit Histogramm oder einzeln (DES-07). Drill-down auf betroffene Anlagen und Zeiten. **Stand 28.11.2026 – erledigt:** Exakte Kurve, Scope-Filter, nebeneinander/einzeln, Legendenfilter; Klick auf einen Kurvenpunkt listet die Anlagen über der Schwelle (Drill-down, siehe DASH-E26).
- [x] **DASH-E18 · P1/E – Spannungshistogramm und kumulative Kurven.** Spannungsebene, Bandverletzungsrichtung und Einheiten; separate untere/obere Schwellen, Vergleich gleicher Bandkriterien. **Stand 28.11.2026 – erledigt:** 28.11.: Spannungshistogramm, Unter-/Überspannung getrennt je Band des Knotens.
- [ ] **DASH-E19 · P1/B – Dauerlinien.** Belastungs- und Spannungsdauerlinien aus vollständigen zeitgewichteten Resultaten; Einzelanlage versus Anlagenkollektiv kennzeichnen. Kumulative Kurve und sortierte Dauerlinie als verwandte, unterschiedlich orientierte Darstellungen nutzen. **Stand 28.11.2026 – teilweise:** Dauerlinie als Diagrammvorlage für gewählte Reihen; keine Kollektiv-Dauerlinie aus Rohdaten.
- [x] **DASH-E20 · P0/B – Zeitgleiche Delta-Verteilungen.** Histogramm und optional kumulative Kurve der paarweisen ΔL/ΔU, Vorzeichen und Toleranzen eindeutig, Abdeckung nur gültiger Paare. Verteilung unabhängiger Extrema separat. **Stand 28.11.2026 – erledigt:** Histogramm und kumulative Kurven der zeitgleichen ΔL bzw. ΔU je Szenario, nur gültige Paare, Abdeckung ausgewiesen (Test, im Browser geprüft).
- [ ] **DASH-E21 · P1/B – Jahres-/Monatsverlauf.** Zeitreihe gleichzeitiger kritischer Anlagen, Spitzen und Dauer/Intensität je Abschnitt; Maximalzahl gleichzeitig kritisch nicht durch Addition einzelner Anlagenmaxima erzeugen. **Stand 28.11.2026 – teilweise:** Kritische Elemente je Zeit („Network at a time“) vorhanden; Monats-/Jahresabschnitte offen.
- [ ] **DASH-E22 · P1/E – Kalender-Heatmap.** Monat/Woche/Tag und optional Stunde, gleiche Skala je Vergleich. Fehlend/unbekannt eigener Zustand. Klick führt zum Zeitfenster oder kritischen Zeitpunkt. **Stand 28.11.2026 – teilweise:** Szenario-/Stunden-Heatmap für Redispatch-Kosten; keine technische Kalender-Heatmap.
- [ ] **DASH-E23 · P1/B – Freischaltungs-Gantt.** Szenarien, geplante und konstante Hintergrundfreischaltungen, Zeitfenster, überlappende Maßnahmen und Studienfenster n-1; Verknüpfung zu Zeitnavigator. **Stand 28.11.2026 – teilweise:** Zeitleiste der Freischaltungen je Szenario vorhanden, „Use as time range“ verknüpft ein Fenster mit dem globalen Zeitraum; Hintergrundfreischaltungen und n-1-Studienfenster nicht dargestellt.
- [ ] **DASH-E24 · P1/B – Intensitäts-/Reserveranking.** Getrennt nach Kriterium, Anlage, Grid, Szenario und Zustand; kritische Befunde, Qualität und Zeitraum sichtbar. Keine dimensionsfremden Summen. **Stand 28.11.2026 – teilweise:** Rankings nach Belastung/Dauer vorhanden; Intensität/Reserve offen.
- [x] **DASH-E25 · P1/B – Grid-Szenario-Matrix.** Technische Urteile je Grid und Szenario, absolute/relative Befunde, Qualität. Gesamtscope separat; Klick setzt Grid oder öffnet Detail ohne stillschweigende Änderung des globalen Umfangs. **Stand 28.11.2026 – erledigt:** Urteil je Grid und Szenario mit verursachten/verschärften Befunden (`GridScenarioMatrix.tsx`, `gridMatrix.ts`, Tests); Laufqualität in jedem Grid; ändert den Scope nicht.
- [x] **DASH-E26 · P1/B – Drill-down aus Histogramm/Kurve.** Klasse oder Schwelle auswählen, passende Anlagen-/Zeitpaare serverseitig abrufen, Anzahl und Einheit zeigen. Vollständige Auswertung auch bei paginierten Listen. **Stand 28.11.2026 – erledigt:** Klick auf Klasse oder Kurvenpunkt bzw. „Elements above 100 %“: Anlagen mit ID, Grid, kV, Stunden und Maximum je REF/Szenario, serverseitig (`/distribution/elements`); Summe der Stunden = Balken bzw. Kurvenpunkt (Test), Suche, CSV, im Browser geprüft.
- [x] **DASH-E27 · P1/B – Plot-Bibliothek erhalten.** Bestehende Chart-Vorlagen (Zeitreihen, Histogramme, Dauerlinien, Boxplots, Korrelationen, Grenzwertplots, n-1 Before/After, Sankey usw.) weiterverwenden; neue Standardplots und Zeitgewichtung integrieren. **Stand 28.11.2026 – erledigt:** Diagrammbibliothek vorhanden (`chartTemplates.ts`), Verteilung als neue Standardansicht ergänzt.
- [ ] **DASH-E28 · P1/B – Persönliche Arbeitsfläche speichern.** Plots hinzufügen/entfernen, Drag-and-drop, frei skalieren und positionieren, Titel und Plotkonfiguration ändern, Layout benennen, speichern, wiederherstellen (DES-06). Responsive Verhalten und Tastaturbedienung berücksichtigen; zurücksetzbares Standardlayout. **Stand 28.11.2026 – teilweise:** Diagramme hinzufügen/entfernen und mit der Ansicht speichern vorhanden; frei verschieben/skalieren offen.
- [ ] **DASH-E29 · P1/B – Synchronisierte Zeitnavigation.** Gemeinsame Auswahl Jahr/Monat/Woche/Tag/Studienzeitpunkt für verbundene Zeitplots. Zoom/Brushing im Plot nur dann global anwenden, wenn als solche Aktion kenntlich gemacht; sonst lokaler Zoom. **Stand 28.11.2026 – teilweise:** Globaler Zeitraum vorhanden; synchronisierte Zeitnavigation offen.
- [ ] **DASH-E30 · P0/B – Scope-Vererbung.** Jeder neue Plot übernimmt globalen Scope standardmäßig; explizite Abweichung sichtbar und speicherbar. Rohdatenabfrage, Legende und Export verwenden denselben Umfang. **Stand 28.11.2026 – teilweise:** Neue Diagramme erben Grid/Spannung; abweichender Umfang nicht durchgängig markiert.
- [ ] **DASH-E31 · P1/B – Anlagen-/Zeit-/Kontingenz-Verknüpfung.** Auswahl aus Befund, Ranking oder Plot öffnet passende Zeitreihe und n-1-Kontext; eindeutige IDs statt Namensvergleich; fehlende Daten nicht interpolieren. **Stand 28.11.2026 – teilweise:** Asset-Ansicht mit n-1-Extremen; Verknüpfung aus allen Plots offen.
- [ ] **DASH-E32 · P1/B – Netzkarte verbinden.** Kritisches Betriebsmittel/Zeitraum direkt in bestehender SVG-Karte hervorheben, umgekehrt Kartenauswahl in Auswertung übernehmen; Filter und Analysekontext erhalten. **Stand 28.11.2026 – teilweise:** Netzkarte mit Auswahl vorhanden; Hervorhebung aus Befunden nicht durchgängig.

## B5. Performance – DASH-E33–E39 und PERF-01–PERF-16

### B5.1 Zielarchitektur

```mermaid
flowchart TD
  PF[PowerFactory / ElmRes] --> I[Inkrementeller, validierter Import]
  I --> R[Unveränderliche Rohdaten: Parquet]
  I --> S[SQLite: Metadaten, Identität, Manifest]
  R --> A[DuckDB: geeignete Tages-/Monats-/Jahresaggregate]
  S --> A
  A --> E[Python-Bewertungsengine]
  R -->|"Exakte Abfrage bei neuer Schwelle / Randintervall"| E
  E --> C[Versionsgebundener Cache]
  C --> API[FastAPI]
  API --> UI[React: Overview, Evaluation, Charts, Network, Redispatch]
```

Aggregate möglichst bei Import oder kontrolliert nach Import bilden; Mehrkosten beim Import messen. Keine Materialisierung sämtlicher Grid-/Zeit-/Grenzwertkombinationen. Rohdaten bleiben vollständige Evidenz. Aggregationen müssen sich exakt kombinieren lassen: Summen und geeignete Zähler additiv; Extrema via min/max; eindeutige Anlagen per Vereinigungsmenge; gleichzeitige Kritikalität aus zeitgleichen Daten; Episoden über Blockgrenzen korrekt zusammenführen. Für frei gewählte Klassengrenzen oder Grenzwerte ggf. exakter Rohdatenscan. Randintervalle nicht mit vollen Tagesaggregaten verwechseln.

### B5.2 Dashboard-Erweiterungen

- [x] **DASH-E33 · P0/B – Serverseitige Histogramme.** DuckDB gruppiert gültige Werte und Zeitgewichte; Browser erhält nur Klassen, Kennzahlen und Qualitätsmetadaten. Keine Milliardenwerte im Browser. **Stand 28.11.2026 – erledigt:** 28.11.: DuckDB/SQLite zählen auf dem Server, Browser erhält nur Klassen und Summen.
- [x] **DASH-E34 · P0/B – Exakte kumulative Stufenfunktion.** Schwellen und Dauern aus Rohdaten oder nachweislich exakt ausreichender Verteilung; für Bildschirmauflösung ggf. darstellungsseitig reduzieren, exakte Schwellenabfrage und Export erhalten. **Stand 28.11.2026 – erledigt:** 28.11.: exakte Stufenfunktion an jeder Schwelle aus den Rohdaten.
- [ ] **DASH-E35 · P1/B – Wiederverwendbare Aggregate.** Tag/Monat/Jahr, Grid, Anlage, Szenario, Zustand und Messgröße bedarfsgerecht; Grenzen/Version und Abdeckung mitführen. Nicht kombinierbare Kennzahlen explizit behandeln. **Stand 28.11.2026 – offen:** Keine Tages-/Monatsaggregate.
- [ ] **DASH-E36 · P1/B – Auswertungscache.** Kanonischer Schlüssel aus Datenbank-/Datasetrevision, Scope, native/gewählte REF, Kriterienversion, Kontingenzumfang, Zeit, Metrik und Aggregationsversion. Invalidieren bei Import, Migration, Kriterienänderung oder Revision. **Stand 28.11.2026 – teilweise:** TTL-Caches mit Datenbankrevision im Schlüssel; keine Kriterien-/Aggregationsversion.
- [ ] **DASH-E37 · P1/B – Bedarfsgerechte Details.** Serverseitige Suche/Paginierung, sichtbare Sektionen priorisieren; Einzelanlage, Kontingenz und Zeitpunkt erst auf Anfrage laden. Gesamturteil niemals auf sichtbare Zeilen beschränken. **Stand 28.11.2026 – teilweise:** Lazy Sections, serverseitige Suche großer Anlagenlisten; nicht für alle Details.
- [x] **DASH-E38 · P1/B – Peak-erhaltende Grafikreduktion.** Zeitreihen abhängig vom Zoomgrad mit Min/Max und realen Extremzeitpunkten; Lücken, Schaltwechsel, Grenzübertritte und kritische Episoden erhalten. Reduzierte Daten nie als Input fachlicher Kennzahlen. **Stand 28.11.2026 – erledigt:** Zeitreihen als Maximum je Intervall zum echten Zeitpunkt; Ranking in voller Auflösung (vorhanden).
- [ ] **DASH-E39 · P0/B – Jahresbenchmark.** REF + mindestens fünf Fälle, vollständiges Zeitraster, reale/realistische Variablen, n-1 und Redispatch. Bedienabläufe inkl. Grid-/Zeitfilter, Overview, Plotlayout, Karte, Import und Speicher messen. **Stand 28.11.2026 – teilweise:** Jahresbenchmark 21.11. (Seiten, Karte) und 28.11. (Verteilung); kein vollständiger Bedienablauf mit P95.

### B5.3 Konkrete weitere Optimierungen

| ID | Priorität/Status | Maßnahme und Abnahmekriterium | Stand 28.11.2026 |
|---|---|---|---|
| PERF-01 | P1/E | Materialisierte Jahres-, Monats- und Tagesaggregate. Abfrage gegen Rohdaten auf repräsentativen Zeitfenstern verifizieren; Import-Overhead messen. | offen |
| PERF-02 | P1/E | Grid-/Anlagenaggregation; stabile ID-Zuordnung, keine doppelte Zählung, korrekte Kombination mehrerer Grids. | offen |
| PERF-03 | P1/V | Versionsabhängigen Auswertungscache erweitern (DASH-E36). Cold/warm, Trefferquote und Invalidierung testen. | teilweise (TTL-Caches mit Revision) |
| PERF-04 | P1/V | Unabhängige Szenarioabfragen parallelisieren, bestehende Parallelisierung erhalten. Thread- und DuckDB-Ressourcen budgetieren; kein Oversubscription. | teilweise (Verteilung je Lauf parallel, 28.11.) |
| PERF-05 | P1/E | Gemeinsame REF einmal lesen/aggregieren, sofern gleiche Revision, Raster und Kriterien. Unterschiedliche native Referenzen nicht vermischen. | offen (REF je Szenario getrennt gespeichert) |
| PERF-06 | P1/B | n-1-Rohdatenmigration nach Parquet (D005). Vorher-/Nachher-Benchmark, identische Sparse-Semantik und Archiv-Restore. | offen |
| PERF-07 | P1/E | Sortierung, Projektion und Parquet Row Groups für Anlagenzeitreihe, Zeitsnapshot und Vollscan benchmarken. Kein Dateilayout ohne Messung festlegen. | offen |
| PERF-08 | P0/B | Serverseitige Histogramme (DASH-E33), exakte Dauer und fehlende Werte. | erledigt 28.11. (exakt, fehlende Werte ausgewiesen) |
| PERF-09 | P0/B | Serverseitige kumulative Kurven (DASH-E34), keine binbasierte Näherung für exakte Schwellen. | erledigt 28.11. |
| PERF-10 | P1/E | KPI-Anfragen bündeln, wiederholte Reads vermeiden; sichtbare Kerninformationen zuerst, keine riesige monolithische Antwort. | teilweise (Szenarien in Gruppen) |
| PERF-11 | P1/V | Lazy Loading vorhandener Sektionen und Chart-Chunks verbessern; keine Offscreen-Datenflut beim ersten Aufruf. | vorhanden (Lazy Sections) |
| PERF-12 | P1/V | Tabellenvirtualisierung erhalten, serverseitig sortieren/filtern; Totalzahl separat. | vorhanden (`useVirtualRows`) |
| PERF-13 | P1/E | Zoomabhängige Zeitreihenabfragen, Cache für Zeitblöcke, exakte Detailansicht und Extremwerte. | teilweise (Bucket-Maxima) |
| PERF-14 | P1/E | Browserprofiling: React-Re-Renders, ECharts, JSON-Decoding, SVG, Long Tasks, Heap und Framezeit; echte End-to-End-Zeiten. | offen |
| PERF-15 | P1/E | RAM-Budget für Backend/DuckDB/Browser und Caches; LRU/Byte-Limits, kontrolliertes Spilling, Messung unter Speicherlast. | teilweise (Byte-Grenzen einzelner Caches) |
| PERF-16 | P0/B | Request-Abbruch bzw. Verwerfen veralteter Ergebnisse (DASH-E15); doppelte In-flight-Anfragen zusammenfassen. | teilweise (AbortController, Verwerfen in der Verteilungskarte) |

Zusätzlicher technischer Ansatz (Vorschlag): Query-Scheduling mit Vordergrundpriorität für aktive Filter und Karte, begrenzter Hintergrundparallelität für Aggregate/Prefetch; keine Störung der laufenden Hauptabfrage. UI- und API-Ladefehler separat protokollieren.

### B5.4 Dokumentierte Ausgangswerte und vorgeschlagene Ziele

Laut `docs/PERFORMANCE.md` des betrachteten Dashboard-Commits (21.11.2026) wurde ein synthetischer Jahresdatensatz mit 30.000 Betriebsmitteln, REF + sechs Fällen, 8.760 Zeitpunkten, 2,75 Milliarden QDS-Werten und 24 Kontingenzen je beschriebenem Studienscope verwendet. Dokumentiert sind warm: Szenarioindex 2.676 → 12 ms, n-1-Paare 454 → 44 ms, Karten-Stundenabfrage 191 → 116 ms. Browser: Evaluation erste Ansicht ca. 1,4 s, wiederholt 0,9 s; Kartenstundenschritt ca. 151 ms. Messgrenzen unterscheiden sich (API versus Browser); keine von uns neu ausgeführten Benchmarks. Die bestehende Kostenmessung bezieht sich auf eine Teillieferung, nicht auf ein vollständig geliefertes Redispatch-Jahr.

| Aktion | Vorgeschlagenes Ziel | Messgrenze |
|---|---:|---|
| Erste Gesamtübersicht | ≤ 2 s | Browser bis gültige Kern-KPIs sichtbar |
| Grid-/Szenario-/Zeitfilter, warm | ≤ 200 ms | End-to-End für vorbereitete/Cache-Abfragen; zusätzlich API separat messen |
| Histogramm / kumulative Kurve aus vorbereiteten Daten | ≤ 200 ms | gültiger Plot sichtbar; freie Rohdatenschwellen separat |
| Redispatch-Übersicht, warm | ≤ 200 ms | vergleichbare Abdeckung und Scope berücksichtigt |
| Plot verschieben/skalieren | möglichst 60 FPS | Framezeit/Long Tasks messen |
| Ungepufferter Kartenwechsel | < 100 ms | End-to-End-Ziel, noch zu bestätigen |
| Gepufferter Kartenwechsel | < 50 ms | sichtbare Karte mit korrektem Zeitstempel |
| Wiedergabe | 4–8 Studienzeitpunkte/s | keine unmarkiert übersprungenen Daten |

Ziele sind keine nachgewiesenen Ergebnisse und keine pauschalen Garantien für jedes Datenvolumen. P50/P95, cold/warm, Hardware, Browser, Cache-Status, Payload, Datenumfang, Speicher und Fehlerquote dokumentieren. Neue Grenzwerte bzw. exakte Rohdatenanalysen können länger dauern; Fortschritt/Abbruch ermöglichen und Oberfläche bedienbar halten. Keine Genauigkeitsreduktion zur Erreichung eines Performanceziels.

## B6. Redispatch – wirtschaftliche Gesamtbewertung (RD-01–RD-20)

### B6.1 Bestehende Grundlage und unveränderliche Importsemantik

Laut `docs/REDISPATCH.md` und zuvor gesichtetem `redispatch.py` sind geliefert integrierte UTC-Stunden mit `scenario_id, element_id, start_utc, end_utc, energy_mwh, price_eur_per_mwh` bereits vorgesehen. Kosten = vorzeichenrichtiges Produkt gelieferter MWh und EUR/MWh; Decimal-Arithmetik beibehalten, nicht aus REF-/OUTAGE-Leistungsdifferenz schätzen. Lieferart requested/planned/delivered getrennt, neue Revision vollständig und unveränderlich, explizite Null gültig, fehlende Zeile unbekannt. REF mit `REF:<run-id>` bzw. gemeinsamer REF bei identischer Referenz. Delta nur für passende Kraftwerks-ID und UTC-Stunde mit gleichem Scope; bei unterschiedlichen Liefermengen Teilsumme/Teilabdeckung ausweisen.

Aktuell existieren Kostenvergleich, Kosten-Heatmap und Kraftwerkstabelle auf der Netzkarte; Grid-/Spannungsfilter sind im Kostenvergleich bereits vorgesehen. In der früheren Sichtung verwendete der Vergleich noch den gesamten Lieferzeitraum. Diese bestehende Funktion erweitern, nicht parallel neu bauen.

### B6.2 Zielkennzahlen und fachliche Trennung

- Bekannte Szenario-/REF-Nettokosten, vergleichbare Nettokosten und Δ in EUR separat; zusätzlich positive Kostenanteile und Gutschriften, falls aus Vorzeichen eindeutig ableitbar.
- Energieerhöhung `Σ max(E,0)`, Absenkung als Betrag `Σ max(-E,0)`, Nettomenge `Σ E` und Betragssumme `Σ |E|` separat. Keine doppelte Interpretation einer ausgeglichenen Erhöhung/Absenkung als Nettoenergiebedarf. Preis- und Energiesemantik der Lieferung prüfen; kein neues Settlement-Modell annehmen.
- Jahres-, Monats-, Tages- und Stundenaggregation nach definiertem Zeitraum; bei Teiljahr/Teillieferung keine Hochrechnung ohne ausdrücklichen Auftrag. Bei Zeitfenstern mit Teilstunden nur vollständig enthaltene Lieferintervalle bzw. explizite Regel, keine unbelegte proportionale Aufteilung.
- Vergleichbarkeit: passende/gelieferte/erwartete Kraftwerksstunden, sofern erwarteter Lieferumfang aus Vertrag bekannt; sonst nur nachgewiesene Liefer- und Paarabdeckung, nicht 100 % behaupten. Identische REF nur einmal speichern, aber pro Fall korrekt paaren.
- Grid-Kosten beziehen sich auf Kraftwerksstandort bzw. verifizierte Grid-Zuordnung, nicht automatisch auf Engpassverursacher. Netzexterne Maßnahmen können inneren Engpass entlasten. Gesamtnetzkosten und gefilterte Kraftwerkskosten klar getrennt.
- Technisches Urteil bleibt unabhängig von wirtschaftlicher Bewertung. Niedrige Kosten rechtfertigen keine technische Verletzung. Eine Lieferdatei beweist keine physikalische Entlastung; hierfür passende Post-Redispatch-Netzberechnung erforderlich.

### B6.3 Aufgaben

- [ ] **RD-01 · P0/B – Zentrale Redispatch-Gesamtauswertung.** Eigener Economy-/Redispatch-Arbeitsbereich und kompakte Kennzahlen in Overview. Alle Szenarien plus native REF, Kosten, Energie, Spitzen, teuerste Anlagen und Lieferqualität; keine Pflicht zur Auswahl einzelner Kraftwerke. **Stand 28.11.2026 – teilweise:** Kostenvergleich in Overview und Karte; teuerste Anlagen, Spitzen nicht in einer Gesamtauswertung.
- [ ] **RD-02 · P0/B – Jahreskostenvergleich.** Absolute bekannte Kosten je Fall und REF, identischer Zeitraum, Grid- und Lieferumfang; eindeutig kennzeichnen, wenn nur Teiljahresdaten vorliegen. Keine Addition alternativer Szenarien als tatsächliche Gesamtkosten. **Stand 28.11.2026 – teilweise:** Bekannte Kosten je Fall und REF; Teiljahr nicht ausdrücklich gekennzeichnet.
- [x] **RD-03 · P0/B – Mehrkosten/Einsparungen.** Δ der exakt gepaarten Kraftwerksstunden, positive Mehrkosten/negative Einsparungen, Paarabdeckung ausweisen; ohne passende REF kein erfundenes Δ. **Stand 28.11.2026 – erledigt:** Δ nur auf gepaarten Kraftwerksstunden, Paarabdeckung ausgewiesen (vorhanden, Tests `test_network_workspace.py`).
- [x] **RD-04 · P1/B – Energie nach Richtung.** Erhöhung, Absenkung, Betragssumme und Netto getrennt in MWh; gleiche Definition für REF/Planung und alle Zeiträume. Vorzeichen/Preisregeln der Lieferung beibehalten. **Stand 28.11.2026 – erledigt:** 28.11.: Erhöhung, Absenkung, netto, Betragssumme je Fall und REF (`Energy`, Test `test_redispatch_energy_is_split_by_direction...`).
- [x] **RD-05 · P1/B – Monats-/Tagesprofile.** Kosten und Energie je Zeitabschnitt, saisonale Spitzen, Zeitnavigator und gemeinsame Skala; fehlende Zeitabschnitte markieren. **Stand 28.11.2026 – erledigt:** Nettokosten und Energie je UTC-Monat oder -Tag je Szenario und REF (`/redispatch/profile`), gemeinsame Skala, Lücken bleiben leer; Scope- und Zeitfilter (Test).
- [x] **RD-06 · P1/B – Kumulierte Jahreskosten.** Zeitliche kumulative Summe je Szenario und REF; bei negativen Nettokosten darf Kurve fallen. Endwert entspricht ausgewiesener bekannter Teilsumme des identischen Umfangs. **Stand 28.11.2026 – erledigt:** Laufende Summe exakt (Decimal) je Szenario und REF, darf fallen, vor der ersten Lieferung unbekannt; Endwert = bekannte Teilsumme (Test).
- [ ] **RD-07 · P1/E – Kosten-/Energiehistogramme.** Stündliche Nettokosten des gewählten Aggregationsumfangs bzw. Kraftwerksstundenverteilung separat; negative Klassen und Null, konfigurierbare Grenzen, gleiche Klassen für Vergleich. Kostenhistogramm je Stunde nicht mit Anlage-Stunden vermischen. **Stand 28.11.2026 – offen:** Nicht umgesetzt.
- [ ] **RD-08 · P1/E – Kumulative Kostenüberschreitungsdauer.** Stunden oberhalb einer Nettokostenschwelle, exakte Verteilung; von kumulierter Jahressumme unterscheiden. Optional entsprechende Energieüberschreitungsdauer. **Stand 28.11.2026 – offen:** Nicht umgesetzt.
- [ ] **RD-09 · P1/B – Kraftwerksranking.** Kosten, Betragssumme der Energie, Auf-/Abwärtsrichtung, Preis und Δ zur REF; vollständige Liste verfügbar, Top-N und Abdeckung angeben. **Stand 28.11.2026 – teilweise:** Kraftwerkstabelle an der Karte; Ranking mit Δ zur REF offen.
- [x] **RD-10 · P0/B – Grid-bezogene Kosten.** Globalen Grid-/Spannungsfilter für Kraftwerke anwenden; ungefilterte Gesamtnetzkosten als klar beschrifteten Kontext optional anzeigen. Keine ungeprüfte Engpass-Kostenzuordnung. **Stand 28.11.2026 – erledigt:** Grid-/Spannungsfilter für Kraftwerke, Fall und REF gleich (vorhanden, Test).
- [x] **RD-11 · P0/B – Dynamischer Zeitfilter.** Gesamte Redispatch-Bewertung mit globalem Zeitfilter aktualisieren (DES-05). Backend-Abfragen auf gewählten Zeitabschnitt begrenzen, UTC-Lieferintervalle berücksichtigen. REF und Fall identisch filtern. **Stand 28.11.2026 – erledigt:** 28.11.: Zeitraum der Auswertung, nur vollständig enthaltene Lieferstunden, REF und Fall gleich (Test).
- [ ] **RD-12 · P1/E – Wirtschaftliche Heatmap.** Kosten/Volumen nach Monat, Tag und Stunde; gemeinsame Skala, negative Beträge und fehlende Werte unterscheidbar. Klick öffnet Stunde bzw. Zeitraum. **Stand 28.11.2026 – teilweise:** Kosten-Heatmap Szenario/Stunde vorhanden; Monat/Tag offen.
- [x] **RD-13 · P0/B – Technisch-wirtschaftlicher Vergleich.** Tabelle und optional Scatterplot mit technischem Urteil, NEW/WORSENED, relevanter Intensität, Kosten/Δ und Qualität. Keine aggregierte Punktzahl, die Kosten gegen technische Verstöße verrechnet. Bei fehlender Post-Redispatch-Berechnung deutlich vor/nach Redispatch unterscheiden. **Stand 28.11.2026 – erledigt:** Tabelle technisches Urteil, verursacht/verschärft, Intensität, bekannte Kosten, Δ zur REF und Paarabdeckung nebeneinander, ohne verrechnete Punktzahl; Hinweis auf Netzberechnung vor Redispatch.
- [ ] **RD-14 · P1/B – Kraftwerks-/Stunden-Drill-down.** Von Ranking, Kostenpeak oder Kurve zu Kraftwerk, Zeitpunkt, Lieferwerten, Preis, Quelle, REF-Paar und Netzdaten springen. **Stand 28.11.2026 – teilweise:** Stundentabelle der Karte; Sprung aus Ranking/Kurve offen.
- [ ] **RD-15 · P1/B – Netzkarte verknüpfen.** Kosten-/Energie-Layer, Vorzeichen und Magnitude, gemeinsame Zeit-/Szenarioauswahl, Kraftwerksinspektor. Vorhandene Kartenfunktionen wiederverwenden. **Stand 28.11.2026 – teilweise:** Kostenlayer der Karte vorhanden.
- [ ] **RD-16 · P0/B – Lieferqualität.** Quelle, Lieferart, Revision, Zeitbereich, Anzahl gelieferter/gepaarter/erwarteter Stunden soweit bekannt, fehlende REF, explizite Null und unbekannt transparent. Vergleich nicht als vollständig ausgeben, wenn nur Teilvergleich möglich. **Stand 28.11.2026 – teilweise:** Quelle, Lieferart, Revision und Stundenzahlen (gepaart/Fall/REF); erwartete Stunden offen.
- [ ] **RD-17 · P1/E – Redispatch-Aggregate.** Exakte Decimal-Summen je Kraftwerk/Tag/Monat/Revision, zusätzlich passende Paarstatistik. Für Vergleich nicht unabhängig aggregierte REF/Fall-Summen subtrahieren, wenn Abdeckung differiert; Matching vor Aggregation oder nachweislich gleichwertige Methode. **Stand 28.11.2026 – offen:** Nicht umgesetzt.
- [ ] **RD-18 · P1/E – Redispatch-Benchmark.** Realistische Kraftwerkszahl, vollständiges Jahr, mehrere Fälle und REF-Revisionen; Import, Kostenvergleich, Heatmap, Grid-/Zeitfilter und Browserprofiling. Vorhandene Teiljahresbenchmarks als Basis, nicht als Volljahresnachweis. **Stand 28.11.2026 – teilweise:** Teiljahres-Benchmark (21.11.).
- [ ] **RD-19 · P2/E – Verursachungsgerechte Kostenzuordnung.** Nur bei belastbarer Maßnahmen-/Engpasszuordnung und geeigneter physikalischer Evidenz. Fehlende externe IDs, Maßnahmenschlüssel oder Post-RD-Ergebnisse als Blocker ausweisen. Keine Heuristik als kausalen Nachweis. **Stand 28.11.2026 – offen:** Nicht umgesetzt (fachliche Voraussetzungen fehlen).
- [ ] **RD-20 · P2/E – Lieferrevisionen vergleichen.** Alte und neue unveränderliche Revisionen auswählbar, Unterschiede und Korrekturen nachvollziehbar, Lieferart und identische Paarbasis sichtbar. Keine automatische Vermischung von requested/planned/delivered. **Stand 28.11.2026 – offen:** Nicht umgesetzt.

### B6.4 Redispatch-Abnahmetests

| Fall | Erwartung |
|---|---|
| REF 1 MWh × 80 EUR/MWh; Fall 2,5 MWh × 80 | 80 EUR, 200 EUR, Δ +120 EUR auf gepaarter Stunde. |
| Negative Energie oder negativer Preis | Vorzeichenprodukt korrekt, Decimal-Summe exakt, keine Absolutwert-Abrechnung ohne Regel. |
| REF fehlt bei einer gelieferten Fallstunde | Bekannte Fallkosten vorhanden; Δ nur auf passenden Paaren, Teilvergleich gekennzeichnet. |
| Explizite Null versus fehlende Zeile | 0 gültig, fehlend unbekannt; unterschiedliche Qualität und Nenner. |
| Grid-/Zeitfilter geändert | Kosten, Volumen, Diagramme und Paarabdeckung gemeinsam neu berechnet. |
| Kosten niedriger, technische Verletzung bleibt | Technisches Urteil bleibt negativ oder bedingt gemäß Regel, keine wirtschaftliche Freigabe. |
| Neuere Lieferrevision | Alte Revision unverändert; Cache invalidiert; keine Doppelzählung der alten und neuen Lieferung. |

## B7. Netzkarte und kontinuierliche Zeitnavigation (MAP-01–MAP-12)

Bestehende SVG-Architektur und Figma-Zuordnung bewahren. Im früher gelesenen Code werden Geometrie und sichtbarer Ausschnitt bereits wiederverwendet; Kartenwerte und Stundeninformationen werden getrennt angefragt. Vorhandenes Caching, AbortController, Layout-Token und `requestAnimationFrame` nicht neu erfinden, sondern weiterentwickeln. Geplante Animation dient der Darstellung gespeicherter Studienzeitpunkte, nicht der Simulation zwischen ihnen.

- [ ] **MAP-01 · P1/E – Adaptives Prefetching.** Benachbarte Zeitpunkte in Bewegungsrichtung laden, begrenztes Rückwärtsfenster. Aktive Abfrage hat Vorrang. Bei Sprung, Scope-, Analyse- oder Szenariowechsel veraltetes Prefetch abbrechen/verwerfen. **Stand 28.11.2026 – offen:** Kein Prefetch.
- [ ] **MAP-02 · P1/E – Zeitblock-API.** Mehrere aufeinanderfolgende native Studienzeitpunkte in einer DuckDB-Abfrage liefern; gemeinsame Layout-IDs und Status-/Qualitätsmaske. Beispiel 24 Stunden, Größe adaptiv nach Datenvolumen. Einzelabfrage als Fallback. Keine künstlich erzeugten fehlenden Stunden. **Stand 28.11.2026 – offen:** Nicht umgesetzt.
- [ ] **MAP-03 · P1/E – Begrenzter Zeitpuffer.** Browser-Cache nach Bytes/LRU, Schlüssel aus Datenrevision, Szenario, Zeit, Kartenlayout und benötigten Messgrößen. Wiederholtes Vor-/Zurückblättern ohne Server, solange passende Daten vorliegen. Heap und Eviction testen. **Stand 28.11.2026 – offen:** Nicht umgesetzt.
- [ ] **MAP-04 · P1/E – Karte/Details entkoppeln.** Farbwerte und kritische Zustände zuerst, Szenario-KPIs parallel, Kraftwerksleistungen/Redispatch bei sichtbarem Bedarf, Inspektor auf Auswahl. Veraltete Farben nie unmarkiert als neuer Zeitpunkt anzeigen. **Stand 28.11.2026 – teilweise:** Karte und Details getrennt angefragt (vorhanden).
- [ ] **MAP-05 · P1/E – Inkrementelle SVG-Farbaktualisierung.** Nur geänderte visuelle Zustände schreiben, sichtbare Elemente priorisieren, Änderungen pro Frame bündeln, bestehende Viewport-/Zoomlogik erhalten. Figma-Geometrie und Betriebsmittelmapping nicht pro Stunde neu aufbauen. **Stand 28.11.2026 – teilweise:** Geometrie wird wiederverwendet, `requestAnimationFrame` vorhanden; nur geänderte Zustände schreiben nicht geprüft.
- [ ] **MAP-06 · P1/E – Automatische Wiedergabe.** Play/Pause, Vor-/Rücklauf, native Zeitpunkte, Abbruch am Ende oder optionale Schleife. Lücken sichtbar; bei Pufferleerstand warten/markieren statt falsche Zeit und Werte kombinieren. **Stand 28.11.2026 – offen:** Keine Wiedergabe.
- [ ] **MAP-07 · P1/E – Wiedergabegeschwindigkeit.** Einstellbar in Studienzeitpunkten/s bzw. bei Stundenraster h/s; schnellere Schritte nur bei expliziter Einstellung und Kennzeichnung. Zeitintervall und aktueller Zeitpunkt immer sichtbar. **Stand 28.11.2026 – offen:** Keine Wiedergabe.
- [ ] **MAP-08 · P1/E – Kritische Sprungmarken.** Vorheriger/nächster kritischer Zeitpunkt, Freischaltungsbeginn/-ende, Extremwerte und Redispatch-Spitzen. Aus vollständigen Daten ableiten, nicht aus reduzierter Heatmap. **Stand 28.11.2026 – offen:** Nicht umgesetzt.
- [ ] **MAP-09 · P1/B – Gemeinsame Zeitnavigation.** Karte, Redispatch, Inspektor und gekoppelte Diagramme synchronisieren; lokale Betrachtungszeit von globalem Bewertungszeitraum unterscheiden. Scope beim Wechsel erhalten. **Stand 28.11.2026 – offen:** Nicht umgesetzt.
- [ ] **MAP-10 · P2/E – Canvas/WebGL-Overlay untersuchen.** Nur bei nachgewiesenem SVG-Renderengpass und gemessener Verbesserung. SVG als statische Geometrie, optionaler dynamischer Overlay; Mapping, Export und Interaktion erhalten. **Stand 28.11.2026 – offen:** Erst nach Messung.
- [ ] **MAP-11 · P2/E – Binäre Übertragung benchmarken.** Arrow/kompakte Typed Arrays oder andere geeignete Formate gegen komprimiertes JSON testen; Payload, Decoding, Nullmaske, Präzision und Browserkompatibilität. Kein unbemerkter Verlust fachlich relevanter Stellen. **Stand 28.11.2026 – offen:** Erst nach Messung.
- [ ] **MAP-12 · P1/E – Kontinuierlicher Kartenbenchmark.** Kalter Einstieg, schneller Zeitsprung, Pufferaufbau, 4–8 Zeitpunkte/s, wechselnde Szenarien, Zoom/Pan und Redispatch-Layer; P95 Framezeit, Cache-Treffer, Peak-Heap, falsche/veraltete Frames messen. **Stand 28.11.2026 – offen:** Nicht umgesetzt.

## B8. Querschnittliche Architektur-, Daten- und Logging-Aufgaben

Diese Positionen konkretisieren bereits enthaltene D-/B-/I-/P-Aufträge und sind keine zusätzlichen unabhängig gezählten Featurepakete.

### B8.1 Kennzahlenkatalog und Datenmodell

- Jede Kennzahl erhält ID, Definition, Einheit, Bezug (Asset/Grid/Fall/Zustand/Zeit/Kontingenz), Aggregationsregel, Gültigkeitsmaske, Nenner, Grenzen, Version, Quelle und Hinweise zur Kombinierbarkeit.
- Mögliche Entitäten (Entwurf, keine verbindliche Tabellennamen-Vorgabe): `model_revisions`, `assets`, `asset_versions`, `asset_connections`, `studies`, `scenarios`, `planned_outages`, `scenario_outages`, `network_states`, `calculations`, `contingencies`, `scenario_calculations`, `result_datasets`, `result_series`, `result_quality`, `metrics`, `asset_statistics`, `state_statistics`, `comparison_statistics`, `contingency_statistics`, `criteria_profiles`, `rules`, `evaluations`, `evaluation_findings`.
- Bestehende SQLite-/Parquet-Strukturen und Schnittstellen vor Schemaänderung inventarisieren. Schreib-/Lesepfade, Archiv und alte Datenbanken berücksichtigen. Keine Migration nur zur Namensbereinigung.
- Migration mit Backup, Version, Transaktion/Manifest, atomarer Veröffentlichung, Wiederanlauf nach Fehler und Rollback. SQLite-/Parquet-Konsistenz, Checksummen und Originalwerte prüfen. Historisch unbekannte Identitäten oder Qualität nicht nachträglich erfinden.

### B8.2 Logging und Observability (ergänzender Entwurf)

- Gemeinsame Run-/Import-ID über PowerFactory-Bridge, Speicher, Bewertung und API; keine erzwungene projektübergreifende Laufzeitbibliothek.
- Persistente, strukturierte Laufereignisse und lesbares Protokoll; Konfiguration, Dateninventar, Importmanifest, Restore/Validierung, Phasenzeiten und Fehler als getrennte Artefakte. Keine Protokollflut pro Ergebniszelle; personenbezogene oder geheime Daten vermeiden.
- Cache-Treffer, Queryzeit, IO, Antwortgröße, JSON-/Arrow-Decoding, Browser-Renderdauer, Peak-Speicher und Abbruchrate erfassen; native und synthetische Messgrenzen benennen.
- Frontend zeigt nachvollziehbar geladen, neu bewertet, teilweise, veraltet, Fehler, nicht verfügbar. Logs für fehlgeschlagene Läufe/Importe erhalten; keine Erfolgsanzeige vor validierter Veröffentlichung.

## B9. Dashboard-Abnahme und Regressionen

| Prüfgruppe | Mindestnachweis |
|---|---|
| Bewertungsmethodik | Alle Beispiele aus Abschnitt 2; identische Backend-Befunde in Overview, Evaluation, Chart und Export. |
| Dynamischer Scope | Alle Filterkombinationen, leere Auswahl, Rücksetzen, schnelle Wechsel und verspätete Antworten; keine alte/neue Datenmischung. |
| Histogramme und Kurven | Klassenrand, Überlauf, unregelmäßige Zeitgewichte, fehlende Zellen, mehrere Grids, frei gewählte Schwellen; gegen vollständige Rohdaten prüfen. |
| Zeitreihen | Peak-/Gap-Erhalt bei Downsampling, Detailwerte identisch, keine falsche Interpolation. |
| n-1 | Sparse-Aufzeichnung, verschiedene Kontingenzen, externe Ausfälle, disjunkte Studienfenster, fehlende Vergleichspaare. |
| Redispatch | Tests B6.4, Revisionen, UTC, Filter und exakte Kostenarithmetik; Teilabdeckung sichtbar. |
| Layout | Plot hinzufügen, löschen, verschieben, skalieren, speichern, wiederherstellen; Scope-Vererbung, responsive Darstellung. |
| Netzkarte | Mapping unverändert, korrekte Zeit-/Szenariofarben, Prefetch-Abbruch, Speicherlimit, Wiedergabe, fehlende Werte. |
| Datenmigration | Alte SQLite-Datenbanken, gemischte Stores, Parquet, Archivexport/-restore, Fehler/Abbruch, identische kanonische Werte und Referenzen. |
| Performance | Kleine/breite/vollständige Jahresdaten; cold/warm P50/P95, Import/IO/CPU/RAM/API/Browser; keine Regression der bestehenden Kernfunktionen. |
| Native PowerFactory | Tatsächliche Berechnung, ElmRes, Wiederherstellung und Vollständigkeit; unterstützte Versionen nennen. |

---

# Teil C – Reihenfolge, Freigaben und Nachverfolgung

## C1. Empfohlene Entwicklungsphasen je Projekt

| Phase | GridLensAssessment | Grid Analysis |
|---|---|---|
| 0 – Inventar | Aktuellen Stand, Tests, Designer, Logs und offene native Abnahme prüfen | Aktuellen Stand, Datenmodell, API, UI, vorhandene Benchmarks und RD prüfen |
| 1 – Korrektheit | PDF-003/009/010/011/012/013/026/027, erwartetes Raster, fehlende Werte, Evidenz | A002–A009, B001–B006, D001–D003, erwartetes Raster und zeitgleiche Differenzen |
| 2 – Daten- und Bewertungsvertrag | Versionierte Regeln und Datenvertrag, beide Standalone-Varianten konsistent | D004–D008, Importvalidierung, Migration, Scope-/Kriterienmodell |
| 3 – Kernauswertungen | Intensitäten, Reserven, Episoden, vier Zustände, Histogramme/kumulative Kurven | Backend-Aggregate und dynamische Scope-Engine, Histogramme/kumulative Kurven, Rankings |
| 4 – Präsentation | Master-Layout, GUI-Auswahl, optionale Grid-Auswertung, Compact erhalten | Overall Assessment, verknüpfte Auswertung, frei skalierbare Plot-Arbeitsfläche |
| 5 – Redispatch / optionale Erweiterungen | Grid-Berichtsvarianten und Stimulsoft-Layout feinabstimmen; kein Redispatch-Auftrag für PDF | RD-Gesamtauswertung, Zeit-/Grid-Filter, wirtschaftlich-technische Gegenüberstellung |
| 6 – Performance | REF-/n-1-/QDS-Wiederverwendung, native Parallelisierung nach Prüfung, Publikation | Aggregat-/Cache-Optimierung, Kartenzeitpuffer, Prefetch, SVG-Optimierung, Benchmarks |
| 7 – Abnahme | Regression, native PF-/Stimulsoft-Abnahme, Restore, vollständige Release-Evidenz | Regression, Native PF, Migration/Archiv, End-to-End-Performance, vollständige Dokumentation |

Reihenfolge ist vorgeschlagen. Vorhandene erledigte Arbeiten nicht erneut programmieren, sondern nach Nachweis abhaken. Performance messen, bevor Architektur geändert wird. Logging/Baseline von Phase 0 an erhalten, nicht erst am Ende ergänzen.

## C2. Offene fachliche/technische Festlegungen

| Thema | Noch festzulegen bzw. zu verifizieren |
|---|---|
| Zulässigkeitsregeln | Exakte Regelmatrix für vorbestehende/verbesserte Restverletzungen, Toleranzen, Referenz-only, unvollständige Daten und externe Kontingenzen. |
| Histogramm-Defaults | Klassenbreite und Bereich konfigurierbar bestätigt; konkrete Standardbreite, Klassengrenzen bei heterogenen Limits und relative Nenner festlegen. |
| n-1-Verteilung | Worst-over-contingencies je Asset/Zeit als vorgeschlagener Standard; separate Kontingenzstunden optional, keine reale Ausfalldauer behaupten. |
| PDF-Geltungsbereich | Optionale gemeinsame/individuelle Grid-Ausgabe bestätigt; separater Filter des technischen Haupturteils im PDF ist ergänzender Vorschlag. |
| PDF-Layouts | Position, tatsächlicher Seitenbedarf, Stimulsoft-Chartfähigkeit und native bedingte Darstellung testen. |
| Redispatch | Erwarteter Lieferumfang, externe Quelladapter, Lieferarten und ggf. settlement-spezifische Regeln; kausale Kostenzuordnung erst bei Evidenz. |
| Zeitgrenzen | Teilstunden, lokale Kalenderanzeige und UTC; genaue Regel für vollständig/teilweise überlappende Intervalle definieren, keine erfundene Dauer. |
| Performance | Zielwerte und Testhardware bestätigen; neue Feature-Performance, Cache-Grenzen, Parquet-Layout und n-1-Migration benchmarken. |
| Kartenanimation | Puffergröße, Wiedergabegeschwindigkeiten und eventuell binäre Übertragung/WebGL erst anhand Messungen wählen. |
| Dashboard-Schema | Konkrete Entitäten, Migration und Backend-Endpunkte aus aktuellem Inventar ableiten, kein pauschaler Rewrite. |

## C3. Nachweis pro Aufgabe

Für jeden erledigten Eintrag dokumentieren: ID, Status (offen/in Arbeit/implementiert/verifiziert/blockiert), betroffene Dateien, relevante Regel-/Schema-/Releaseversion, Tests und Resultate, native Evidenz sofern erforderlich, Performance-Vorher/Nachher falls relevant, Restgrenzen und nächste Schritte. Eine implementierte Funktion ohne native bzw. geforderte fachliche Abnahme als solche kennzeichnen.

## C4. Quellen- und Umfangshinweise

Dieses Dokument fasst die bisherige gemeinsame Anforderungsdiskussion zusammen. Die Quellcodehinweise sind aus den vorherigen Repository-Sichtungen übernommen; keine erneute Ausführung oder vollständige aktuelle Codeprüfung für dieses Dokument.

- Dashboard-Performance: <https://github.com/hibra20/grid-analysis/blob/8bb6cf8f4ccaa98b5eb4724bd4ba69887975ad4a/docs/PERFORMANCE.md>
- Redispatch-Import und Kostenvergleich: <https://github.com/hibra20/grid-analysis/blob/8bb6cf8f4ccaa98b5eb4724bd4ba69887975ad4a/docs/REDISPATCH.md>
- Storage: <https://github.com/hibra20/grid-analysis/blob/8bb6cf8f4ccaa98b5eb4724bd4ba69887975ad4a/docs/STORAGE.md>
- Dashboard-Bewertung: <https://github.com/hibra20/grid-analysis/blob/8bb6cf8f4ccaa98b5eb4724bd4ba69887975ad4a/docs/ASSESSMENT.md>

Die sieben bestätigten Designentscheidungen sind Akzeptanzanforderungen der betreffenden Aufgaben, keine sieben zusätzlichen unabhängigen Implementierungen. Gemeinsame Methodik ist pro Projekt separat umzusetzen; PERF-/MAP-/RD-Erweiterungen überschneiden sich teilweise mit den ursprünglichen Dashboard-Aufträgen. Prioritäten und vorgeschlagene Phasen sind Planungsentscheidungen, keine bestätigten Aufwandsschätzungen. Es wurden für diese Zusammenstellung keine Repository-Dateien geändert, keine Tests ausgeführt und keine native PowerFactory-/Stimulsoft-Abnahme durchgeführt.

**Leitprinzip:** Einmal physikalisch rechnen. Vollständige Ergebnisse sicher speichern. Netzzustände fachlich exakt vergleichen. Dynamisch und nachvollziehbar bewerten. Im PDF kompakt berichten; im Dashboard vollständig und interaktiv analysieren.
