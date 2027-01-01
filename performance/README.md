# PowerFactory: Messen, Benchmarken, Hardware wählen

Vier Skripte und eine Richtliniendatei `policy.json`. Sie legt fest, wohin geschrieben und in welchen Projekten gerechnet
werden darf. Keines der Skripte ändert Netzdaten oder Berechnungseinstellungen.

| Datei | Wo | Zweck |
|---|---|---|
| `Monitor-PowerFactory.ps1` | PowerShell 5.1 / 7 | Messwerte, während du rechnest (Standard: alle 5 s) |
| `pf_benchmark.py` | PowerFactory (ComPython) | Umgebung dokumentieren; in freigegebenen Testprojekten wiederholt rechnen |
| `Invoke-HardwareBenchmark.ps1` | PowerShell 5.1 / 7 | Stresstest: CPU, Speicher, Sparse-Löser, optional Datenträger |
| `perf_report.py` | Python | Engpässe, Skalierung, Empfehlung als HTML/JSON/CSV |

PowerFactory-Messungen zählen. Die synthetischen Tests sind nur ein Indiz.

## Wo die Dateien liegen

In den Verzeichnissen aus `policy.json`, vorgegeben `%LOCALAPPDATA%\PFPerf`. Jede Messung bekommt einen neuen
Unterordner. `pf_benchmark.py` fragt nach dem Ordner; er muss in einem freigegebenen Verzeichnis liegen. Läuft der
Monitor, schreibt das Skript in dessen Messordner. Bei einem anderen Ordner Monitor und Stresstest mit
`-OutputFolder` starten.

## Ablauf

Blockiert Windows die PowerShell-Skripte, ist die IT zuständig. Die Schutzmechanismen nicht umgehen.

**1. Passiv messen (Standard).**

```
.\Monitor-PowerFactory.ps1 -Label ieee39 -IntervalSeconds 2
```

Sind mehrere PowerFactory offen, `-PowerFactoryPid <PID>` angeben. `pf_benchmark.py` einmal als ComPython
ausführen (`MODE = 'passive'`, rechnet nichts). Dann selbst in PowerFactory rechnen und im Monitorfenster `B` vor
und `E` nach der Rechnung drücken, am Ende `Q`.

**2. Wiederholt rechnen (nur Testprojekt).** Projekt kopieren. In `pf_benchmark.py` `MODE = 'benchmark'` setzen
und einmal ausführen: Die Ablehnung nennt die Zeile, die in `approved_test_projects` gehört. Nach der Freigabe
erneut ausführen. `qds`, `n1` und `sim` müssen zusätzlich in `allowed_calculations` stehen.

| Einstellung | Wirkung |
|---|---|
| `REPEATS = 5` | gemessene Wiederholungen |
| `WARMUP = False` | kein ungemessener erster Lauf (bei sehr langen Rechnungen) |
| `MAX_SECONDS = 3600` | Zeitbudget je Rechnung |
| `MIN_SECONDS = 10` | kurze Rechnungen so oft ausführen, dass die Zeit messbar ist |

**3. Stresstest** (nur ohne offenes PowerFactory, am besten außerhalb der Arbeitszeit):

```
.\Invoke-HardwareBenchmark.ps1 -Label vm8
```

**4. Report**

```
python perf_report.py <Messordner> [<Messordner> ...] --bench <bench_vm8_....json>
```

Beim IEEE39-Netz ist **keine** Hardwareempfehlung zu erwarten; sie braucht gültige Messungen ab 5.000 Knoten.

## Skalierung

Für eine Prognose braucht es mindestens **drei** Prozessorzahlen.

- *vCPU-Reihe (aussagekräftig):* Die IT ändert die Zuteilung (8, 16, 24). Je Stufe eine Messung mit eigenem
  `-Label`, dann alle Ordner zusammen auswerten.
- *Affinitätsreihe (Ersatz, muss freigegeben sein):* `"allow_affinity": true` und `AFFINITY = [2, 4, 8]`. Sie
  begrenzt nur Prozessoren innerhalb der VM und wird nie als vCPU-Messung geführt.

## Was in die Auswertung kommt

Nicht verglichen werden: fehlgeschlagene, abgebrochene und nicht konvergierte Läufe, nicht nachgewiesene
Affinität, abweichende Ergebnisse, anderes Netz, andere Einstellungen, andere PowerFactory-Version oder CPU. Der
Report nennt jeden ausgeschlossenen Lauf mit Grund. Weicht die Prüfsumme zwischen zwei Läufen ab, kann das auch an
Rundungsunterschieden liegen; der Lauf wird dann vorsichtshalber ausgeschlossen. Bei QDS und Ausfallanalyse zählt
das Konvergenzflag im Ergebnis; fehlt es, steht „Konvergenz nicht prüfbar“.

## Was PowerFactory parallel rechnet

Laut Release-Unterlagen rechnet PowerFactory 2026 Ausfallanalysen und EMT parallel. Auch die quasi-dynamische
Simulation hat eine Option „Parallel computation“ (`iEnableParal`); ihre Wirkung ist hier noch nicht gemessen. Für
Lastfluss und RMS habe ich keinen Beleg gefunden
([2026](https://www.digsilent.de/en/newsreader/digsilent-releases-powerfactory-2026.html),
[Vorschau 2027](https://faq.digsilent.de/en/newsreader/digsilent-releases-the-preview-version-of-powerfactory-2027.html)).
Ob es bei dir wirkt, zeigt die Messung.

## Messgrenzen

- Initialisierung ist nur bei RMS/EMT getrennt messbar (`ComInc` gegen `ComSim`).
- Die Monitorphase einer Rechnung enthält auch das Zurücksetzen zwischen kurzen Ausführungen.
- Ein Worker, der zwischen zwei Abfragen (500 ms) startet und endet, wird nicht gesehen.
- In einer VM sind Takt, Cache, NUMA und Speichertakt nicht verlässlich; Speicherbandbreite ist aus Windows nicht
  messbar.
- Der gemeinsame Löser des Stresstests ist nicht der PowerFactory-Löser.
- Die Prüfungen des Stresstests (alle 0,5 s) kosten selbst etwas CPU; dafür bleibt ein Prozessor frei.
