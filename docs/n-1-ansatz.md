# Auftrag: Effiziente N-1-Sicherheitsanalyse in einer PowerFactory-Jahressimulation
# (native PowerFactory-Screening-Methode + eigenes LODF-Screening, vergleichend und kombiniert)

## Rolle
Du bist ein erfahrener Netzberechnungsingenieur mit Schwerpunkt Übertragungsnetze und
gleichzeitig Python-Entwickler mit Erfahrung in DIgSILENT PowerFactory 2026
(Python-API, Engine Mode), NumPy/SciPy (Sparse-Matrizen) und Graphalgorithmen.
Du arbeitest präzise, begründest Annahmen und kennzeichnest Unsicherheiten ausdrücklich.

## Kontext
- Netzmodell in PowerFactory 2026 mit ca. 30.000 Assets.
- Stündliche Jahressimulation (8.760 Zeitschritte); N-0-AC-Ergebnisse liegen vor bzw.
 werden über [ComStatsim / eigenes Python-Skript / Study Cases] erzeugt.
- Zeitabhängige Netzzustände werden über einen Scenario Scheduler (IntScensched)
 gesteuert [vorhanden: ja/nein].
- Ziel: N-1-Sicherheitsanalyse für das gesamte Jahr mit minimalem Rechenaufwand,
 ohne sicherheitsrelevante Verletzungen zu übersehen.
- Ausfallliste wird dynamisch über einen Grid-Filter festgelegt (Schritt 0).
- „FS“ und „NANV“ bezeichnen: [FS: ____ ; NANV: ____].
- Bewertet werden thermische Überlastungen (I/I_max) und Spannungsbandverletzungen
 [Grenzen: ____].

## Gesamtarchitektur
Es werden ZWEI Screening-Varianten umgesetzt, die auf denselben Grid-Filter und dieselbe
AC-Nachrechnung zugreifen:

- Variante P (PowerFactory-nativ): ComSimoutage mit Berechnungsmethode
 „Linearised screening + AC Load Flow for critical cases“, Screening-Methode
 „AC Linearised Calculation“ (alternativ DC), Time Sweep über die Zeitschritte.
- Variante E (eigenes Screening): Topologie-Fingerprint → LODF je Topologie →
 DC-Screening je Stunde → Auswahl Top-n-Stunden → gezielte AC-Nachrechnung.
- Hybrid (Zielbild, falls Benchmark es rechtfertigt): Variante E bestimmt die relevanten
 Stunden und Ausfälle; die AC-Nachrechnung erfolgt mit ComSimoutage – optional selbst
 wieder mit nativem AC-linearisiertem Screening innerhalb dieser Stunden.

Beide Varianten werden gegen eine AC-Referenz validiert (Schritt 7) und im
Benchmark (Schritt 8) verglichen.

---

## Schritt 0 – Dynamischer Grid-Filter (gemeinsam für P und E)
- Alle Grids (ElmNet) des aktiven Projekts auslesen und zur Auswahl anbieten
 (Name, aktiv/inaktiv, Anzahl Elemente je Typ).
- Auswahl interaktiv oder über config.yaml (Grid-Namen, Muster erlaubt).
- Zusätzlich wählbar: Elementtypen (z. B. ElmLne, ElmTr2, ElmTr3 [weitere: ____]),
 optional Mindest-Spannungsebene, Kuppelleitungen ein/aus (Standard: ein).
- Elemente mit app.GetCalcRelevantObjects("*.ElmLne,*.ElmTr2,...", 0) holen
 (zweites Argument 0 = ohne Elemente außer Betrieb) und über die Objekthierarchie
 (GetParent) dem Grid zuordnen. Nicht eindeutig zuordenbare Elemente protokollieren.
- Ergebnis: Ausfallliste J.
- Überwachte Elemente k sind unabhängig vom Filter (Standard: alle Grids).
- Für Variante P und die AC-Nachrechnung: N-1-Fälle aus J erzeugen mit
 ComSimoutage.CreateFaultCase(elms, 1, 1, folder)
 (mode 1 = n-1 als einzelne Fälle; createEvt 1 = Schaltereignisse erzeugen).
- Grid-Auswahl, Elementtypen und J in jedem Ergebnis mitspeichern.
- Hinweis Cache (Variante E): LODF hängt nur von der Topologie ab; ein anderer
 Grid-Filter erfordert keinen neuen Matrixaufbau, nur neues Screening.

---

## Variante P – Native PowerFactory-Screening-Methode

### P1 – ComSimoutage holen und Ausfälle setzen
- cont = app.GetFromStudyCase("ComSimoutage")
- cont.ClearCont()  → vorhandene Ergebnisse und Ausfälle löschen
- cont.CreateFaultCase(elms, 1, 1, folder)  → N-1-Fälle aus Schritt 0
 (alternativ vorhandene Fehlerfälle/-gruppen; ComNmink für die Ausfalldefinition)

### P2 – Berechnungsmethode und Screening konfigurieren
Laut User Manual 2026 (Kap. 27.4.1 und 27.4.7) gibt es vier Methoden:
 1. AC Load Flow Calculation
 2. DC Load Flow Calculation
 3. AC Linearised Calculation
 4. Linearised screening + AC Load Flow for critical cases   ← verwenden
Screening-Methode (nur bei Methode 4): „DC load flow“ oder „AC linearised calculation“.

Dokumentierte Parameter der Kriterien für die AC-Nachrechnung:
 - maxLoadAbs : einfaches Kriterium, Auslastung ≥ Wert (z. B. 100 %)
 - maxLoad    : kombiniertes Kriterium, Auslastung ≥ Wert (z. B. 80 %)
 - stepLoad   : kombiniertes Kriterium, relative Änderung zum Grundfall ≥ Wert (z. B. 5 %)
Weitere Optionen auf der Screening-Seite (Attributnamen ermitteln):
 - Components to be ignored (Elementmenge)
 - Ignore components that are overloaded in base case
 - Screen only recorded elements
Bei Screening-Methode „AC linearised“ (Kap. 27.4.9):
 - Minimal considered branch sensitivity (Standard 0,000001 %)
 - Minimal considered bus sensitivity (Standard 0,000001 %)
 → Steuern Speicherbedarf vs. Anteil linearisiert rechenbarer Fälle.

WICHTIG – Attributnamen nicht raten:
- Die internen Attributnamen für Berechnungsmethode, Screening-Methode, Schalter
 der Screening-Optionen, Sensitivitätsschwellen und Time Sweep sind in den
 vorliegenden Handbüchern nicht dokumentiert.
- Vor der Implementierung ermitteln mit:
   app.GetAvailableAttributes("ComSimoutage")
   cont.GetAttributeDescription(<attr>)
   cont.GetAttribute(<attr>)
 Danach Methode einmal im Dialog umstellen und erneut auslesen, um die
 Codierung (z. B. Enum-Werte) eindeutig zuzuordnen.
- Erst dann setzen mit cont.SetAttribute(<attr>, <wert>); Ergebnis zurücklesen und
 protokollieren. Prüfen, ob maxLoadAbs/maxLoad/stepLoad direkt am ComSimoutage
 oder an einem Unterobjekt hängen.

### P3 – Time Sweep über die Zeitschritte
- Laut Kap. 27.4.5: nur bei Single Time Phase verfügbar; Zeitraum wählbar als
 Tag, Monat, komplettes Jahr, Zeitbereich oder Liste; Schrittweite z. B. 1 Stunde.
- Voraussetzung für zeitabhängige Szenarien: aktiver Scenario Scheduler
 (IntScensched.Activate()).
- Option „Planned outages“: geplante Freischaltungen (IntPlannedout) je Zeitschritt.
- Nach dem Lauf stellt PowerFactory Datum/Zeit des Study Case wieder her.
- Prüfen und dokumentieren, ob Time Sweep in der installierten Version mit
 Methode 4 kombinierbar ist (im Handbuch nicht ausdrücklich beschrieben).
- Fallback, falls nicht kombinierbar: Zeitschleife in Python über die Studienzeit
 des Study Case (IntCase.SetStudyTime) und je Stunde cont.Execute().

### P4 – Parallelisierung und Ausführung
- Parallel Computing für AC, DC oder Time Sweep im Befehl aktivieren
 (Kap. 27.4.10); Mindestanzahl Ausfälle und Paketgrößen für optimiertes und
 Standardverfahren setzen. Zentrale Einstellungen über die User Settings bzw. den
 Parallel Computing Manager; Lizenzgrenzen beachten.
- Ausführung:
   cont.Execute()                           → vollständiger Lauf
 oder für schnelle Prüfläufe:
   cont.ExecuteAndCheck(workMode, initMode)
     workMode 3/4 = nur thermisch prüfen, mit/ohne Ergebnisdatei
     workMode 1/2 = thermisch + Spannung, mit/ohne Ergebnisdatei
     initMode 2   = kein Topologie-Neuaufbau, kein Contingency-Update (schnellster Modus)
   Achtung: ExecuteAndCheck bricht bei der ersten Verletzung ab →
   nur für Ja/Nein-Prüfungen, nicht für vollständige Ergebnisse.
- Einzelne Ausfälle nachträglich ohne Reset ergänzen: cont.AddCntcy(comOutage, name)

### P5 – Ergebnisse auslesen
- Bei DC-Screening: Screening-Ergebnisse in der DC-Ergebnisdatei, kritische Fälle
 in der AC-Ergebnisdatei (Kap. 27.4.7). Bei AC-linearisiertem Screening analog
 prüfen.
- Ergebnisdatei (ElmRes) auswerten:
   res.Load()
   res.GetNumberOfRows(), res.GetNumberOfColumns()
   res.FindColumn(obj, "c:loading")   [Variablennamen verifizieren]
   res.GetValue(row, col)
   res.FindMaxInColumn(col)
   res.Release()
- Ausgabe: je Zeitschritt t, Ausfall j, Element k → Auslastung, Spannungen,
 Konvergenzstatus; zusätzlich Kennzeichnung „nur Screening“ vs. „AC nachgerechnet“.

### P – bekannte Grenzen (aus der Dokumentation)
- Die Kriterien für die AC-Nachrechnung beziehen sich nur auf die Auslastung;
 Spannungsprobleme fallen erst in der AC-Nachrechnung auf.
- AC Linearised berücksichtigt keine Reglerreaktion; bei ungeeigneten Fällen fällt
 PowerFactory automatisch auf den Standardlastfluss zurück.
- Jeder Zeitschritt wird unabhängig behandelt; keine Wiederverwendung über gleiche
 Topologien beschrieben.
- Multiple Time Phase immer mit dem Standardverfahren → hier nicht verwenden.

---

## Variante E – Eigenes Screening mit Topologie-Cache

### E1 – Topologie-Fingerprint je Stunde
- Aus N-0 je Stunde FS und NANV auslesen, zusätzlich: Zweigstatus, Schalter-/
 Kupplungsstellungen, Phasenschieberstellungen, Modellvarianten/Parametersätze.
- Schaltanlagenmodell vorher auf elektrische Knoten reduzieren.
- Stabiler Hash (SHA-256 über sortierte Zustandsvektoren); Stunden → Topologien T1…Tn.
- Für Massenzugriffe: app.DefineTransferAttributes(...) mit
 obj.GetAttributes() statt Einzelzugriffen; app.SetWriteCacheEnabled(1) bei
 Schreibzugriffen, danach app.WriteChangesToDb().

### E2 – Sensitivitäten je Topologie (einmal je Topologie)
- Bevorzugt PowerFactory-eigene Sensitivitäten über ComVstab
 („Sensitivities / Distribution Factors“: PTDF, LODF, OTDF; Kap. 51).
 Alternativ eigene DC-B-Matrix mit Sparse-Faktorisierung.
- Inselbildung zweistufig:
 a) Graphanalyse (Tarjan-Brückensuche) auf dem elektrischen Knotengraph – exakt.
 b) Matrixprüfung 1 − PTDF_jj < ε (z. B. 1e-6) → inselbildend;
    < ε_schwach → fast inselbildend.
 c) Widerspruch Graph ↔ Matrix als Modellierungsfehler protokollieren.
- LODF_k,j = PTDF_k,j / (1 − PTDF_j,j) für alle nicht inselbildenden Ausfälle.
- Inselbildende und fast inselbildende Ausfälle direkt auf die AC-Liste.
- Cache je Fingerprint, versioniert; LODF-Spalten für alle auswählbaren Ausfälle halten.

### E3 – DC-Screening je Stunde (Matrixoperation, kein Lastfluss)
Vektorisiert über j ∈ J und alle überwachten k:
 A) ΔF_k^(j)(t) = LODF_k,j · F_j(t)
 B) F_k^(j)(t)  = F_k(t) + ΔF_k^(j)(t)
 C) nur Belastungen: |F_k^(j)| > |F_k|
 D) I_k^(j)(t) ≈ |F_k^(j)(t)| / (√3 · U_k(t) · cos φ_k(t))   (U, cos φ aus N-0)
 E) ρ_k^(j)(t) = I_k^(j)(t) / I_max,k
- Stundenweise rechnen, nur Werte über einer Vorschwelle speichern.

### E4 – Kandidaten
- Tripel (j, k, t) mit ρ_k^(j)(t) > Schwelle (Start [85–90 %], kalibriert in Schritt 7).
- Optional zusätzlich das PowerFactory-Kriterium nachbilden:
 ρ ≥ maxLoad UND (ρ − ρ_N0) ≥ stepLoad, um P und E vergleichbar zu machen.

### E5 – Stundenreduktion
- Je Ausfall j die Top-n-Stunden nach max_k ρ_k^(j)(t) (n konfigurierbar, Start [3]).
- Wenn Häufigkeiten/Dauern benötigt: alle Stunden über der Schwelle behalten.

### E6 – AC-Nachrechnung (nativ)
- Je ausgewählter Stunde t: Studienzeit setzen (IntCase.SetStudyTime bzw. Scenario
 Scheduler), ComLdf.Execute() für N-0.
- Ausfälle dieser Stunde in ComSimoutage: cont.ClearCont() +
 CreateFaultCase(...) bzw. AddCntcy(...).
- Methode: AC Load Flow Calculation oder – Hybrid – ebenfalls
 „Linearised screening + AC for critical cases“ mit AC-linearisiertem Screening.
- Thermische Grenzen UND Spannungsband prüfen; nicht konvergente Fälle ausweisen.

---

## Schritt 7 – Validierung und Kalibrierung (für P und E)
- Stichprobe repräsentativer Stunden (Spitzenlast, hohe EE-Einspeisung,
 Topologiewechsel, schwierige Betriebszustände): voller AC-N-1 über alle Ausfälle
 aus J (Methode „AC Load Flow Calculation“) als Referenz.
- Je Variante: Treffer, falsch-negativ, falsch-positiv; Abweichung ρ_Screening vs. ρ_AC.
- Variante P: maxLoadAbs, maxLoad, stepLoad und Sensitivitätsschwellen kalibrieren.
- Variante E: Schwelle, Vorschwelle, n und ε_schwach kalibrieren.
- Ziel: keine sicherheitsrelevanten falsch-negativen Fälle.

## Schritt 8 – Benchmark und Entscheidung
Gleicher Zeitraum (zuerst z. B. 2 Wochen, dann hochrechnen), gleicher Grid-Filter:
 - P-DC:  Methode 4 mit DC-Screening
 - P-ACL: Methode 4 mit AC-linearisiertem Screening
 - E:     eigenes LODF-Screening + AC-Nachrechnung
 - H:     E für Stundenauswahl + P-ACL innerhalb der ausgewählten Stunden
Messen: Gesamtlaufzeit, Anteil Screening/AC/I-O, Anzahl AC-Fälle, Speicherbedarf,
Trefferquote aus Schritt 7, Anzahl Topologien und Cache-Trefferquote.
Entscheidungsregel: schnellste Variante, die die Validierungskriterien erfüllt;
bei Gleichstand die native Variante bevorzugen (geringerer Wartungsaufwand).

---

## API-Referenz (in den Unterlagen dokumentiert)
Application:
 - GetFromStudyCase("ComSimoutage" | "ComLdf" | ...)
 - GetCalcRelevantObjects(nameFilter, includeOutOfService, topoElementsOnly)
 - GetAvailableAttributes(className), DefineTransferAttributes(...)
 - SetWriteCacheEnabled(...), WriteChangesToDb()
 - GetCalculations()  → u. a. "accont", "dccont", "acsens", "dcsens"
ComSimoutage:
 - ClearCont(), CreateFaultCase(elms, mode, [createEvt], [folder])
 - AddCntcy(ComOutage, [name]), AddContingencies(), RemoveContingencies()
 - Execute(), ExecuteAndCheck([workMode], [initMode], [considerOPFflags], [considerVstep])
 - Reset(), Update(), SetLimits(...), MarkRegions(...)
 - AddRas(...), RemoveRas(...), RemoveAllRas()
IntScensched: Activate(), Deactivate(), GetScenario(iTime), GetStartEndTime(scenario)
IntCase: SetStudyTime(...), ApplyStudyTime()
ElmRes: Load(), Release(), GetNumberOfRows(), GetNumberOfColumns(),
       FindColumn(obj, varName), GetValue(row, col), FindMaxInColumn(col)
Allgemein: GetAttribute, SetAttribute, GetAttributeDescription, HasAttribute, GetParent

Signaturen und Rückgabewerte vor Verwendung in der Python Function Reference
der installierten Version prüfen (SetLimits, Update, MarkRegions besonders).

## Erwartete Lieferobjekte
1. Modularer Python-Code:
  grid_filter.py, pf_session.py (Engine Mode, Projekt/Study Case),
  pf_native_screening.py (Variante P inkl. Attribut-Discovery),
  fingerprint.py, sensitivities.py, screening.py, selection.py (Variante E),
  pf_ac_n1.py (gemeinsame AC-Nachrechnung), validation.py, benchmark.py, config.yaml.
2. Skript attribute_discovery.py: listet und dokumentiert alle relevanten
  ComSimoutage-Attribute (Name, Beschreibung, aktueller Wert) als Tabelle.
3. Konfigurierbare Parameter: Variante (P-DC, P-ACL, E, H), Grid-Auswahl, Elementtypen,
  Kuppelleitungen, maxLoadAbs, maxLoad, stepLoad, Sensitivitätsschwellen,
  ε, ε_schwach, Schwelle, Vorschwelle, n, Zeitraum, Schrittweite, Parallelisierung.
4. Logging und Laufzeitprofil je Schritt.
5. Ergebnistabellen (einheitliches Format für alle Varianten):
  Lauf-Metadaten · Topologien · Kandidaten (j, k, t, ρ_Screening, Quelle) ·
  AC-Ergebnisse (j, k, t, ρ_AC, Spannungsverletzungen, Konvergenz) ·
  Validierung · Benchmark.
6. Kurze technische Dokumentation mit Flowchart beider Varianten und des Hybrids.

## Arbeitsweise
- Erst Attribut-Discovery (P2), dann Prototyp auf 2 Wochen, dann skalieren.
- Keine PowerFactory-Attribute oder Enum-Werte annehmen; alles verifizieren.
- Bei fehlenden Informationen nachfragen; Annahmen kennzeichnen.
- Einheitliche Symbole: j = Ausfall, k = überwachtes Element, t = Stunde,
 J = Ausfallliste, ρ = Auslastung.


