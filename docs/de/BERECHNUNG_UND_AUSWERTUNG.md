# Outage Assessment – Berechnung und Auswertung, und wie Outage Assessment Zeit spart

Wie Outage Assessment rechnet und auswertet, welche Stunden jeder Schritt abdeckt,
wo die Filter wirken und jede Maßnahme, die Rechen- oder Auswertezeit spart.
Englische Fassung:
[`docs/CALCULATION_AND_EVALUATION.md`](../CALCULATION_AND_EVALUATION.md);
beide werden gemeinsam gepflegt. Wie Outage Assessment mit PowerFactory arbeitet,
beschreibt [`POWERFACTORY.md`](POWERFACTORY.md).

---

## 1. Zwei Phasen: erst alles rechnen, dann auswerten

```mermaid
flowchart LR
    subgraph P1["Phase 1 · Rechnung (PowerFactory)"]
        R["REF: QDS<br/>erste bis letzte FS"] --> C["jeder Fall: QDS<br/>derselbe Zeitraum"]
        C --> N["n-1 und (n-1)':<br/>nur die Stunden in<br/>den FS-Fenstern"]
    end
    subgraph K["erhalten im Study Case"]
        E1["OA_&lt;stamp&gt;_REF"]
        E2["OA_&lt;stamp&gt;_&lt;Fall&gt;"]
        E3["OA_&lt;stamp&gt;_&lt;Fall&gt;_N1 / _N1P"]
    end
    subgraph P2["Phase 2 · Auswertung (Python)"]
        V["lesen, mit REF vergleichen,<br/>einstufen, Bericht bauen"]
    end
    R --> E1
    C --> E2
    N --> E3
    E1 & E2 & E3 --> V
    K -. "später neu auswerten,<br/>ohne Rechnung" .-> V
```

1. **Phase 1** führt alle Rechnungen aus und behält jedes Ergebnis als eigenes
   Objekt im Study Case. Dazwischen wird nichts gelesen.
2. **Zurücksetzen**: jeder geschriebene Wert wird zurückgesetzt und geprüft.
3. **Phase 2** liest die erhaltenen Objekte und wertet sie aus.

Weil die Ergebnisse erhalten bleiben, kann Phase 2 jederzeit **ohne Phase 1**
erneut laufen: *Results* im Fall-Manager listet die erhaltenen Läufe auf. **Der
Ingenieur allein entscheidet**, ob neu gerechnet oder ein erhaltener Lauf neu
ausgewertet wird; Outage Assessment wechselt nie von selbst.

---

## 2. Welche Stunden gerechnet und ausgewertet werden

Beispiel: stündliche QDS, *QDS period* = *first to last planned outage*
(Standard). Fall C1 enthält zwei Außerbetriebnahmen, FS1 in KW 10 und FS2 in
KW 40; der ComStatsim selbst steht auf einem Jahr.

```mermaid
gantt
    title Gerechnete und ausgewertete Stunden für Fall C1 (Beispiel)
    dateFormat YYYY-MM-DD
    axisFormat %b
    section Außerbetriebnahmen
    Fenster FS1                          :crit, fs1, 2026-03-02, 5d
    Fenster FS2                          :crit, fs2, 2026-09-28, 5d
    section QDS (Phase 1)
    REF, jede Stunde der FS-Spanne       :ref, 2026-03-02, 2026-10-03
    C1, jede Stunde der FS-Spanne        :c1, 2026-03-02, 2026-10-03
    section n-1 und (n-1)' (Phase 1)
    Sweep n-1 und (n-1)', ein Zeitraum   :n1, 2026-03-02, 2026-10-03
    section Auswertung (Phase 2)
    n-0 in den Fenstern                  :active, e1, 2026-03-02, 5d
    n-0 in den Fenstern                  :active, e2, 2026-09-28, 5d
    n-1 in den Fenstern                  :active, e3, 2026-03-02, 5d
    n-1 in den Fenstern                  :active, e4, 2026-09-28, 5d
```

| Schritt | Stunden | Warum |
|---|---|---|
| QDS, REF und jeder Fall | **jede Stunde von der ersten bis einen Schritt nach der letzten FS der gerechneten Fälle** | Outage Assessment setzt diesen Zeitraum für den Lauf (`calcPeriod` 4); PowerFactory wendet jede FS in ihrem eigenen Fenster während einer QDS an und kann keine Stunden überspringen. Bei *as set in ComStatsim*: jede Stunde des eingestellten Zeitraums |
| n-1 und (n-1)' | **nur die QDS-Schritte von der ersten bis zur letzten Fensterstunde des Falls** | `calcPeriod = 4` mit `startTime`/`endTime`; jeder Schritt außerhalb der Fenster würde nur REF wiederholen |
| Auswertung n-0 | die Fensterstunden, dazu jede Stunde außerhalb, in der sich Fall und REF unterscheiden (Spill-over) | außerhalb der Fenster sollten Fall und REF gleich sein |
| Auswertung n-1 | nur die Fensterstunden | die Schritte zwischen auseinanderliegenden Fenstern werden gerechnet, aber nicht bewertet |

**Bekannte Grenze:** Weit auseinanderliegende Fenster (wie FS1 und FS2 oben)
machen den n-1-Zeitraum lang: jede Stunde dazwischen wird gerechnet. Ein
Zeitraum über *n-1 study times, at most* (Settings) wird mit Meldung
abgelehnt. Den Fall aufzuteilen oder ein Sweep je Fenster vermeidet das.

---

## 3. Maßnahmen, die Zeit sparen

| Maßnahme | Was sie spart | Wo | Status |
|---|---|---|---|
| **Erhaltenen Lauf neu auswerten** | die ganze Phase 1: keine QDS, kein n-1 | *Results* im Fall-Manager, `kept_runs` | genutzt |
| **QDS-Zeitraum aus den FS** | jeden QDS-Schritt vor der ersten und nach der letzten FS der Fälle (ein Schritt danach bleibt) (im Beispiel oben: Januar, Februar, Oktober bis Dezember) | `outage_span`, `set_qds_span` | genutzt, noch nicht in PowerFactory gelaufen |
| **Gleiche Fälle einmal rechnen** | eine QDS und ein n-1 je verschiedener Menge aus FS und Fenstern; die übrigen sind `REUSED` | `plan_fingerprint` | genutzt |
| **Gemeinsame n-1-Referenz** | der n-1-Sweep wird je Menge von Zeitpunkten einmal gerechnet und von jedem Fall mit denselben Stunden geteilt | `references` in `calculate_n1_case` | genutzt |
| **n-1 nur in den Fenstern** | statt jeder Stunde des Zeitraums nur die Fensterstunden (erster Lauf: 2 von 8784) | `n1_study_times`, `sweep_period` | geprüft 24.10.2026 |
| **Eine Spalte je Aufruf** | `GetColumnValues` liest eine ganze Spalte statt eines Aufrufs je Wert | `read_column` | genutzt |
| **Berichtsfilter vor dem Lesen** | Reihen von Netzen außerhalb des Berichtsfilters werden gar nicht gelesen | `collect_series` | genutzt |
| **Vergleich nur wo nötig** | die Fensterstunden und die Stunden, in denen Fall und REF abweichen, nicht jede Stunde | `compare_case` | genutzt |
| **Stopp nach dem ersten Lauf** | zeichnet das erste erhaltene Ergebnis keine Auslastung oder Spannung auf, startet kein weiterer Lauf | `check_recording` | geprüft 24.10.2026 |
| **Plotpunkte** | Zeitplots nutzen höchstens *Plot points* Punkte je Reihe | Setting `max_plot_points` | genutzt |
| **n-1-Filter** | nur Fehlerfälle in den n-1-Netzen, die ein gewähltes Betriebsmittel ausschalten, werden gerechnet | `excluded_contingencies` | genutzt |

Die Laufübersicht am Ende jedes Logs zeigt Zeit je Dienst und Anzahl der
Rechnungen; so lässt sich die Wirkung jeder Maßnahme an einem Lauf ablesen.

---

## 4. Rechnung im Detail

1. **REF**: R0 (`iopt_maint = 0`, keine FS) oder Rfix (`iopt_maint = 1`, nur
   die festen FS).
2. **Jeder Fall**: `iopt_maint = 1`; die FS des Falls und die festen haben
   `outserv = 0`, jede andere `outserv = 1`. Eine QDS über den Zeitraum des
   Laufs: standardmäßig von der ersten bis einen QDS-Schritt nach der letzten
   FS der gerechneten Fälle (REF genauso).
   Direkt danach kopiert Outage Assessment das Ergebnisobjekt, in das PowerFactory
   schrieb, als `OA_<stamp>_<Fall>`.
3. **n-1**: je Fall ein Sweep mit `isPlannedOutages = 0` (oder nur den festen
   FS) über den Zeitraum von der ersten bis zur letzten Fensterstunde.
4. **(n-1)'**: derselbe Zeitraum mit den FS des Falls.
5. Die n-1-Ergebnisse bleiben als `…_N1` und `…_N1P` erhalten; ihre
   Beschreibung nennt die n-1-Filter, mit denen sie gerechnet wurden.

## 5. Auswertung im Detail

1. Erhaltene QDS-Ergebnisse lesen; der Berichtsfilter entscheidet, welche
   Reihen gelesen werden.
2. Jeden Fall mit REF **zum selben Zeitschritt** vergleichen: die
   Fensterstunden und jede Stunde, in der sie abweichen; jeden Schritt
   einstufen (`NEW`, `WORSENED`, …).
3. Prüfen, ob jede FS wirkte (`APPLIED`, `NO EFFECT`, …) und ob sie nach ihrem
   Fenster weiter wirkt.
4. Erhaltene n-1-Ergebnisse lesen, die Fehlerfälle außerhalb der aktuellen
   n-1-Filter weglassen, (n-1)' gegen n-1 je Zeitpunkt und
   Fehlerfall einstufen.
5. Berichtstabellen bauen (und unter einem `IntReport` publizieren).

---

## 6. Wo die Filter wirken

| Filter (Settings → Network scope) | Rechnung | Auswertung | Neuauswertung eines erhaltenen Laufs |
|---|---|---|---|
| **Report filter: assessed equipment, grids** | keine Wirkung: PowerFactory rechnet das ganze Netz | nur Leitungen, Transformatoren und Knoten dieser Netze werden bewertet (n-0 und die in n-1 beobachteten Betriebsmittel) | wirkt vollständig |
| **n-1 filter: grids of the outaged equipment** | je ein Fehlerfall pro Leitung, Zweig, Transformator, Drossel, Kompensation, FACTS-Element, Erzeuger und Last in diesen Netzen wird angelegt; außerhalb keiner | – | grenzt ein: jetzt außerhalb liegende Fehlerfälle bleiben aus der Auswertung |
| *(kein Filter auf der QDS)* | die QDS rechnet immer das ganze Netz | | |

Bei einer Neuauswertung können die n-1-Filter nur **eingrenzen**: Ein
Fehlerfall, der bei der Rechnung „Not analysed“ war, hat kein Ergebnis, und
nur eine neue Rechnung fügt ihn hinzu. Das Log nennt die Filter, mit denen der
erhaltene Lauf gerechnet wurde, und die Fehlerfälle, die die aktuellen Filter
weglassen; die Vorschau des Fall-Managers sagt, was für die gewählten
*Results* gilt.

---

## 7. Neu auswerten in der Praxis

1. Fall-Manager öffnen.
2. *Results*: den erhaltenen Lauf (`OA_<stamp>_…`) wählen oder *Calculate now*.
3. Berichtsfilter, Grenzwerte oder Schwellen nach Bedarf ändern; die
   n-1-Filter ändern, um die Auswertung einzugrenzen.
4. *Start calculation*: mit einem erhaltenen Lauf rechnet PowerFactory nichts.

Der Bericht nennt, dass es eine Neuauswertung des erhaltenen Laufs ist; die
Ergebnisobjekte sind dieselben wie vorher.

---

## 8. Offene Frage: Auswertung in der Vorlage mit SQL

Stimulsoft liest die Berichtsdatenbank (SQLite) und könnte mit SQL in der
Vorlage vergleichen und auswerten. Dafür müssten die QDS-Zeitreihen in der
Berichtsdatenbank liegen: Python liest sie weiterhin aus PowerFactory
(Stimulsoft kann kein `ElmRes` lesen) und müsste dann jeden Wert mit
`IntReport.SetValue` schreiben, ein Aufruf je Zelle. Ein Jahr stündlich mit 450
Reihen, REF und fünf Fällen sind rund 24 Millionen Aufrufe; heute schreibt
Outage Assessment einige tausend Ergebniszellen.

Ob das tragbar ist, hängt davon ab, wie schnell `SetValue` in PowerFactory ist;
das ist nicht gemessen. `powerfactory_tests/benchmark_report_writes.py` misst es: Es läuft unter
einem **eigenen** IntReport, dessen Name „probe“ enthält (sein `Reset()` leert
diesen Bericht), schreibt Zahlen, Ganzzahlen und Texte in wachsenden Stufen und
eine schmale Langformat-Tabelle und gibt Zellen je Sekunde und Schätzungen für
die Fälle oben aus. Die Entscheidung folgt aus seinen Zahlen.

## 9. Kennzahlen der Vorlage MASTER_GRIDLENS (Vertrag 7.4)

Alle Kennzahlen entstehen aus den Werten, die die Auswertung ohnehin liest; es
gibt keine zusätzliche PowerFactory-Rechnung.

**Überlastungsintensität** einer Leitung oder eines Transformators:
`I_L = Σ max(0, L(t) − L_grenz) · Δt` in Prozentpunkten × Stunden (PP·h).
105 % eine Stunde lang gegen 100 % ergibt 5 PP·h, 120 % über 20 Stunden
400 PP·h. Eine Prioritätskennzahl, kein thermisches Modell.

**Spannungsverletzungsintensität** eines Knotens, getrennt:
`I_U,unten = Σ max(0, U_min − U(t)) · Δt` und
`I_U,oben = Σ max(0, U(t) − U_max) · Δt` in p.u. × Stunden. Unter- und
Überspannung werden nie addiert.

`Δt` ist dieselbe Schrittdauer wie bei der Überschreitungsdauer (`row_steps`).
Der Nennschritt einer Ergebnisachse ist ihr häufigster Abstand (wenn mindestens
die Hälfte der Abstände ihn hat; eine QDS hat ein festes Raster). Eine Zeile
steht für die Zeit bis zur nächsten Zeile; ein Abstand von 1,5 Nennschritten
oder mehr bedeutet aber Zeitschritte ohne Ergebnis: Die Zeile vor einer solchen
Lücke steht nur für einen Nennschritt, die fehlende Zeit gehört zu keiner Zeile.
Ein Wert wird nie über eine Lücke getragen. Die letzte Zeile steht für einen
Nennschritt. Ein Schritt ohne Wert trägt nichts bei. Eine Lücke im Zeitraster und
ein Schritt ohne Wert beenden beide eine Episode.

**Fehlende Ergebnisse.** Ein Wert ohne Ergebnis ist kein Wert, niemals null: Er
belegt keinen ausgeschalteten Zweig (Wirksamkeitskontrolle, Nachlauf), trägt
keine Dauer und keine Intensität bei, und ein unbekannter REF-Wert belegt keine
Verschlechterung (eine Intensität oder Reserve dagegen heißt „not comparable“,
eine negative Reserve ist nicht „newly negative“). Die Abdeckungstabelle zählt
je QDS-Ergebnis die erwarteten Zeitschritte (sein Nennraster von der ersten bis
zur letzten Zeile), die vorhandenen und die mit konvergiertem Lastfluss. Ein
Zustand ohne Verletzung, aber mit fehlenden Zeitschritten, nicht konvergierten
Lastflüssen oder n-1-Zellen FAILED, NOT EVALUATED oder NOT COMPARABLE heißt
INCOMPLETE, das (n-1)'-Urteil „NOT CONCLUSIVE: INCOMPLETE RESULTS“; NEW- und
WORSENED-Befunde bleiben auch mit Lücken sicher.

**Reserven**: thermisch `Grenze − höchste Auslastung` (%-Punkte), Spannung
`niedrigste Spannung − U_min` und `U_max − höchste Spannung` (p.u.). Gelistet
werden Reserven ab der Warnschwelle der Auslastung oder näher als 0,02 p.u. am
Band, in REF oder im Fall; jede Fallzeile nennt, wie viele von wie vielen
bewerteten Elementen gelistet sind. Die Änderung ist die Differenz der beiden
Minima und liegt nicht zwingend im selben Zeitschritt. *Neu negativ*: im Fall
unter null, in REF nicht.

**Netzzustandsmatrix**: n-0 (Referenznetz mit festen
Hintergrund-Außerbetriebnahmen), n-0' (mit den Außerbetriebnahmen des Falls),
n-1 und (n-1)' (Contingency Analysis beider). Jeder Zustand wird für sich gegen
die Grenzwerte bewertet. Waagerecht steht, was die Außerbetriebnahme ändert
(n-0 → n-0' je Element, n-1 → (n-1)' je Befund). Senkrecht stehen n-0 und n-1
nur nebeneinander: n-1 betrachtet die Studienzeitpunkte in den Fenstern, n-0 den
ganzen Zeitraum, und mit PowerFactory-Bemessung gelten andere thermische
Grenzen. Eine Verbesserung ist kein sicherer Zustand; neue und verbesserte
Verletzungen eines Falls bleiben beide sichtbar. Wann eine Außerbetriebnahme
trotz bestehender n-1-Verletzungen zulässig ist, legt das Werkzeug nicht fest;
der Bericht gibt Befunde aus, keine Freigabe.

**Wirksamkeit einer Außerbetriebnahme**: aus der Auslastung ihrer Komponenten
im Fenster (APPLIED, EFFECT SEEN, NO EFFECT, NOT CHECKABLE) und dem Nachlauf
danach. Der Nachweis ist indirekt; ein Schaltzustand wird nicht gelesen.

## 10. Konvergenz, Vergleiche und technisches Gesamturteil

**Konvergenz** wird allein aus dem PowerFactory-Flag `b:noconv` der QDS gelesen, nie aus den Werten. Ein Schritt
mit Flag ungleich 0 ist nicht konvergiert; ein Schritt, dessen Flag keinen Wert hat, und jeder Schritt eines
Ergebnisses ohne Flag hat eine unbekannte Konvergenz. Beide werden nicht bewertet und machen das Ergebnis
unvollständig. Ein als konvergiert gemeldeter Schritt, an dem keine Leitung und kein Transformator einen Wert hat,
ist keine Nicht-Konvergenz: Seine Werte bleiben „kein Wert“, der Schritt zählt als „konvergiert ohne Zweigwert“
und das Ergebnis ist dort unvollständig. Protokoll, Qualitätsprüfungen und Abdeckungstabelle nennen die drei Arten
getrennt. (n-1): Ein Fehlerfall ohne Ergebniszeile ist FAILED; ein Konvergenz-Flag der Contingency Analysis wird
noch nicht gelesen.

**Vier Zustände, vier Richtungen.** Jeder Zustand (n-0, n-0', n-1, (n-1)') wird für sich gegen die Grenzen
bewertet. Horizontal: n-0 -> n-0' und n-1 -> (n-1)' vergleichen denselben Zeitschritt, dasselbe Betriebsmittel,
dasselbe Kriterium (bei n-1 auch Fehlerfall und Phase); die zeitgleiche Änderung ist die Änderung, die Differenz
zweier Maxima zu anderen Zeiten steht getrennt. Vertikal: n-0 -> n-1 und n-0' -> (n-1)' (`vertical_comparison`)
zählen nur Studienzeitpunkte, die ein QDS-Zeitschritt mit verwendbarem Ergebnis sind, nur Betriebsmittel, die
beide Seiten aufzeichnen, und nur Kriterien mit gleichen Grenzen (`vertical_criteria`): Spannung, solange die
n-1-Spannungstoleranz 0 ist; Auslastung nur mit einer globalen n-1-Grenze gleich beiden n-0-Grenzen und Toleranz 0.
Mit „use PowerFactory limits“ bezieht sich n-1 auf ein Rating, dessen Post-Fault-Definition nicht verifiziert ist;
die Auslastung heißt dann „not comparable“. Gezählt werden einzelne Betriebsmittel, die nur mit Ausfall kritisch
sind, und solche, die schon ohne Ausfall kritisch sind.

**Technisches Gesamturteil je Fall** (`technical_verdict`, `VERDICT_RULES_VERSION` 1.0), in dieser Reihenfolge
und ohne Verrechnung eines Betriebsmittels mit einem anderen:

| Urteil | Wann |
|---|---|
| NOT ADMISSIBLE | ein NEW- oder WORSENED-Befund in n-0' oder (n-1)' (EXCEEDED ohne REF-Wert zählt als NEW); auch bei Lücken sicher |
| NOT CONCLUSIVE | unvollständige oder nicht vergleichbare Ergebnisse: n-0'-Abdeckung unter 100 % oder unbrauchbare Schritte in den Fenstern, n-1 unvollständig (Studienzeitpunkte, gescheiterte oder fehlende Läufe, Zellen FAILED, NOT EVALUATED, NOT COMPARABLE), eine angeforderte Rechnung ohne Ergebnis, keine REF; oder eine Außerbetriebnahme ohne Wirkung in den Ergebnissen |
| CONDITIONALLY ADMISSIBLE | Verletzungen, die PRE-EXISTING oder IMPROVED bleiben, Knoten, die der Fall spannungslos macht (die Versorgungsunterbrechung muss gewollt sein), eine Außerbetriebnahme, deren Wirkung nicht prüfbar ist |
| TECHNICALLY ADMISSIBLE | nichts davon in den bewerteten Zuständen (OK, RESOLVED) |

**n-1-Intensität** (`n1_intensity_text`), für n-1 und (n-1)' getrennt: je Betriebsmittel und Kriterium die größte
Verletzung über alle Fehlerfälle zu einem Studienzeitpunkt, mal der Dauer, für die der Studienzeitpunkt steht
(`row_steps` der angefragten Studienzeitpunkte), summiert; Auslastung in PP·h, Unter- und Überspannung getrennt in
p.u.·h. Eine Zelle ohne Wert trägt nichts bei, mit fehlenden Zellen heißt die Zahl deshalb Untergrenze; ein
einzelner Studienzeitpunkt hat keine Dauer.

**Außerhalb der Fenster.** (n-1)' wird zu den Studienzeitpunkten innerhalb der Freischaltfenster gerechnet. Zeigt
n-0', dass der Fall außerhalb davon von REF abweicht (Spill-over) oder eine Außerbetriebnahme nach ihrem Fenster
nachwirkt, ist die n-1-Sicherheit dieser Stunden nicht bewertet: Das technische Urteil nennt es als Bedingung.

Die Begründung nennt jeden negativen, offenen und bedingten Punkt, nicht nur den entscheidenden; der Umfang nennt
die bewerteten Zustände. Die Toleranzen sind die Einstellungen des Laufs. Kein Urteil ist eine betriebliche
Freigabe.
