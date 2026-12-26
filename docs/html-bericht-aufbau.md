# Aufbau des HTML-Berichts

Stand 26.12.2026. Vorlage: `outage-assessment/outage_assessment/html_report/template.html`.

## Reiter und Leserichtung

Gesamtbewertung → Planungsfall → Freischaltzustand → Ausfall → Betriebsmittel → Referenzvergleich → Zeitverlauf.

Auf jeder Seite kommen zuerst die Bilder, dann die Tabellen. Diagramme sind offen; eines ohne Inhalt entfällt.

| Reiter | Inhalt |
|---|---|
| Assessment Overview | Deckblatt, Kennzahlen, Netzzustandsmatrix, Ergebnis über alle Fälle, Zeitachse aller Fälle, Befunde je Fall, Einschränkungen, Referenz kurz, Fallvergleich |
| Planning Cases | alles zu einem Fall |
| Reference Network | die Referenz für sich |
| (n-0)′ Analysis, (n-1)′ Analysis | alle Fälle: Diagramme, dann Ergebnis, Befunde und Methodik |
| Distributions | Histogramme, Referenz gegen Fall, Dauerlinie |
| Time of day | Lage je Tagesabschnitt, Wochentag, Monat und Stunde |
| Detailed Analysis | Equipment, Timeline of all cases, All tables |
| Calculation Quality | Berechnungsnachweis |

Was zu einem Planungsfall gehört, heißt (n-0)′ und (n-1)′, weil dort die Freischaltungen angewendet sind; n-0 und n-1
sind die Referenz. Gibt es nur n-1, heißt der Reiter „n-1 Analysis“.

„(n-1)′ Analysis“ beginnt mit „How n-1 and (n-1)' were calculated“: ein Ablaufbild mit einer Spalte für die Referenz und
je einer für jeden Planungsfall, je Topologie mit Studienzeitpunkten, Verfahren und den in AC gerechneten Zeitpunkten,
alles mit den Zahlen des Laufs. Über den Topologien
zeigt jede Spalte, woher sie kommen: Freigeschaltetes und Ausbaustufen über die Studienzeitpunkte, darunter das
Topologie-Band. Sind die Referenzblöcke aller Fälle gleich, steht die Referenz nur einmal da. Beim Flow
estimate öffnet jeder gewählte Zeitpunkt die Zahlen seiner Schätzung. „Every study time and why“ öffnet die Liste aller
Studienzeitpunkte.

Kennzahlen und Netzzustandsmatrix rechnet `core/key_figures.py` aus den Ergebnissen des Laufs. n-0 zählt dort nur die
Zeitschritte, an denen auch (n-0)′ bewertet wird. Die Zahl kann deshalb kleiner sein als im Reiter Reference Network.

In „(n-1)′ Analysis“ steht das Bild der Studienzeitpunkte direkt über der Kontingenzmatrix.
Fall und Topologie werden nur einmal gewählt, in der Matrix.

## Auswahl: Filter oder Herkunft

Die Leiste unter den Reitern hat drei Gruppen: „Filter“ (gilt für die ganze Seite), „Filters a part of this page“ (mit dem
Namen des Abschnitts) und „Came from, not filtered“. Was wo filtert, steht an einer Stelle: `applied()` in der Vorlage.
Ein Zeitpunkt filtert nie, er wird in den Zeitverläufen markiert.

## Was wohin gewandert ist

| Vorher | Jetzt |
|---|---|
| Overview: Overall assessment | Planning Cases, zugeklappt „All planning cases side by side“; kurz als Fallvergleich in der Übersicht |
| Overview: Engineering summary | Planning Cases, „Further investigation needed“ je Fall |
| Overview: Reference conditions | Reference Network |
| Overview: Critical findings | Planning Cases und (n-0)′/(n-1)′ Analysis, mit wählbarer Reihenfolge |
| Overview: Planned outages | Planning Cases je Fall; alle zusammen unter Detailed Analysis „Timeline of all cases“ |
| Overview: Outage states, Violation durations | Planning Cases je Fall; Dauern auch in (n-0)′ Analysis |
| Overview: Coverage, Convergence, Method and limits, What was calculated | Calculation Quality |
| Overview: zwei Diagramme | (n-0)′ Analysis und (n-1)′ Analysis; Befunde je Fall auch in der Übersicht |
| n-1: Screening, Study times (vorher zuoberst) | (n-1)′ Analysis, Ablaufbild „How n-1 and (n-1)' were calculated“; im Kopf Verfahren und AC-Abdeckung |
| Quality and settings | Calculation Quality |
| Equipment, All tables | Detailed Analysis |
| Time of day, Distributions | eigene Reiter wie vorher |

## Wiederverwendet und neu

Wiederverwendet sind die Tabelle, die Balkendiagramme, die Zeitverläufe, die Matrix und die
Zustands-, Dauer- und Abdeckungstabellen; die letzten drei nehmen jetzt einen Fall als Filter. Neu sind die
Fallvergleichs- und Kennzahlentabellen, die Befundliste, die Zeitachse eines Falls mit Zustandsauswahl und die Leiste
mit der Auswahl.

Zusammengeführt: die drei Sichten auf kritische Befunde sind eine Liste; die Einschränkungen auf der Übersicht und in
Calculation Quality sind dieselbe Liste.

Neu gerechnet wird in `make_report.py` nur zweierlei, aus den vollständigen Befundlisten: die Befunde je
Freischaltzustand (`state_findings`, nur Verweise auf die Liste der Einzelbefunde) und die kritischen Studienzeitpunkte (`critical_times`). Bewertet wird nichts
neu.

## Messung

Synthetische Daten (8760 h, 3 Fälle, 200 Ausfälle), derselbe Rechner, gleiche Daten (Fingerabdruck gleich).

| Messgröße | vor dem Umbau | mit offenen Diagrammen |
|---|---|---|
| Seite laden | 314 ms | 241 ms |
| Elemente beim Öffnen | 9214 | 7062 |
| Reiter öffnen | 57–174 ms | 20–176 ms (am längsten (n-0)′ Analysis) |
| HTML erzeugen | 1,71 s | 1,83 s |
| HTML-Größe | 12,6 MB | 12,7 MB |

Nachmessen: `performance/report_benchmark.py --size medium --repeat 3 --keep-html <Datei>`.

## Offen

- Ausfälle haben im Datenvertrag nur einen Namen; zwei gleich benannte Ausfälle eines Falls wären nicht zu trennen.
- Der Zeitpunkt aus der Auswahl wird im Zeitverlauf markiert, filtert aber keine Tabelle.
- PowerFactory: noch mit keinem echten Lauf geprüft.
