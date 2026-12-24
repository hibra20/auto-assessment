# n-1: Befunde und Vorgehen

Stand 23.12.2026. Gemessen mit `powerfactory_tests/probe_n1_and_topology.py` in PowerFactory 2026 an einem kleinen
Netz: 25 Leitungen, 25 Zweiwicklungstransformatoren, 413 Knoten.

## Befunde

### n-1 in PowerFactory

- Kontingenzen anlegen, Einzelrechnung und Time Sweep funktionieren per Skript.
- Kein Schritt braucht einen Dialog.
- `numpy` und `scipy` ließen sich zuerst nicht importieren, in den späteren Läufen schon.

| `iopt_Linear` | PowerFactory rechnet | Zeit bei 3 Kontingenzen |
|---|---|---|
| 0 | AC-Lastfluss | 0,06 s |
| 1 | DC | 0,03 s |
| 2 | AC linearisiert | 0,06 s |
| 3 | DC-Screening, AC für kritische Fälle | 0,05 s (kein kritischer Fall) |

- `copt_Linear` ist nicht schreibbar.
- `iEnableParal` greift erst ab 100 Kontingenzen (`minCntcyAC`), darunter rechnet PowerFactory nacheinander.
- `iEnableParalTS`: paralleler Time Sweep über 3 Zeitpunkte 14,4 s statt 0,33 s. Der Start der Prozesse lohnt erst bei
  langen Zeiträumen.
- Bei 3 Kontingenzen sagen die Zeiten der Methoden nichts über den Nutzen aus.

### Modell

- Alle 17 Planned Outages stehen auf „Ignored“ (`outserv = 1`).
- Die Variation `test` löscht sechs Leitungen, ist im Studienfall aber offenbar nicht aktiv. Die aktive Stufe `test2`
  ist leer.

### Topologiefingerprint

- PowerFactory bietet keinen fertigen an.
- Der Eigenbau aus `GetConnectedElements(1, 1, 1)` läuft (413 Knoten, 0,03 s) und liefert bei jedem Aufruf denselben
  Wert.
- **Nicht belegt ist, dass er Änderungen erkennt:** Er war an allen 14 Zeitpunkten gleich. Keiner davon hatte eine
  nachweislich wirksame Topologieänderung. Die Studienzeit allein wendet Planned Outages nicht an.
- Offen: ein Test, der ein Element kurz außer Betrieb nimmt und den Wert vorher und nachher vergleicht. Er schreibt ins
  Netzmodell (bei aktiver Ausbaustufe in diese Stufe).

## Vorgehen

### Ziel

Klären, ob sich Screening gegenüber voller AC-Rechnung über ein Jahr lohnt, ohne Verletzungen zu übersehen.

### Varianten

| Kürzel | Verfahren |
|---|---|
| REF | volle AC-Rechnung, jede Kontingenz, jede Stunde (Maßstab) |
| P-DC | PowerFactory: DC-Screening, AC für kritische Fälle |
| P-ACL | PowerFactory: linearisiertes AC-Screening (`screeningMeth = 1`, Wert noch nicht bestätigt) |
| E | eigenes Screening: n-0 aus der QDS, LODF aus eigenem DC-Modell, AC nur für auffällige Stunden und Kontingenzen |

### Ablauf

1. `powerfactory_tests/benchmark_n1.py` als `ComPython` ausführen. Es rechnet 1 Tag, 1 Woche und 1 Jahr.
2. Je Variante werden festgehalten: Laufzeit, Zahl der AC-Fälle, gefundene, übersehene und zusätzliche Verletzungen.
   Für E zusätzlich die Abweichung der geschätzten Auslastung von der AC-Rechnung.
3. Eine Variante, deren Hochrechnung über 3 Stunden liegt, wird für die nächste Stufe ausgelassen.
4. Entscheidung: die schnellste Variante ohne übersehene Verletzung. Bei Gleichstand die native.
5. Danach Einbau in `main_qt.py`. Das Skript setzt alles selbst und stellt es wieder her.

### Grenzen des Benchmarks

- Nur thermische Auslastung; keine Spannung.
- Kontingenzen: Leitungen und Zweiwicklungstransformatoren, keine Erzeuger und Lasten.
- Eine Topologie über den ganzen Zeitraum, keine Planned Outages.
- E nutzt ein DC-Modell aus Typdaten (Reaktanz, Bemessungswerte). Stufensteller und Dreiwicklungstransformatoren sind
  nicht abgebildet.
- Die Grenze ist 100 %, oder 80 %, wenn die Referenz bei 100 % keine Verletzung findet.
- Das kleine Netz zeigt, ob die Verfahren richtig rechnen. Ob sich Screening bei etwa 30.000 Betriebsmitteln lohnt,
  muss dort gemessen werden.

## Offen

Steht in [todos/aktuell.md](../todos/aktuell.md).
