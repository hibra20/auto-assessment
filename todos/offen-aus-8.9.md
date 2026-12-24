# Offene Punkte und Ideen aus dem Stand 8.9

Aus [DEV.md](../DEV.md) hierher verschoben. Die Punkte beziehen sich auf `main.py` und MASTER_GRIDLENS; gearbeitet wird
seit dem 14.12.2026 mit `main_qt.py`. Vor dem Umsetzen prüfen, ob ein Punkt noch gilt.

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

### W2 Ein Sweep je Fensterblock (Laufzeit) — in main_qt 8.3.12 umgesetzt, Probe T7 offen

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
