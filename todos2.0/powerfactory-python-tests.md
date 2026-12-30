# Python-Tests für PowerFactory

Stand 25.12.2026. Vorbereitung: eine **Kopie** des Projekts verwenden, Study Case aktivieren. Jede Datei als eigenes
ComPython ausführen und das ganze Ausgabefenster zurückschicken (oder die Logdatei, falls das Skript eine nennt).
Hat das Netz noch keine Freischaltungen, legt `powerfactory_tests/create_ieee39_outages.py` Testfälle im IEEE39 an.

## 1. Zuerst: Network Variations

- [x] **`todos/probe_network_variations.py`** (25.12.): 75 Betriebsmittel vor, 94 nach den Stufen, Studienzeitpunkt
      zurückgestellt. (B7)
- [ ] **`powerfactory_tests/create_test_variations.py`**: legt drei zufällige Variationen mit Stufen in 2026 an
      (Leitungen außer Betrieb oder gelöscht), ohne sie zu aktivieren. `PROJECT_NAME` eintragen, am besten in einer
      Projektkopie. Erwartet: kein `FAILED`, „active variations: unchanged“. Danach selbst aktivieren, was getestet
      werden soll, und am Ende wieder deaktivieren und löschen.
- [ ] **Startskript, Lauf mit Variationen.** n-0 und n-1 mit Freischaltungen im Zeitraum der Stufen (am IEEE39
      Januar/Februar 2026). Erwartet: violette Balken im Zeitstrahl, Log „Network variations: …“, keine Fehler für
      Betriebsmittel, die es zu einem Zeitpunkt nicht gibt. (B7)
- [ ] **Case-Manager, Schritt 2, Network variations.** Ordner wie in PowerFactory; Balken beginnen am Datum der ersten
      Ausbaustufe; „All stages“ zeigt auch die späteren Stufen. „Open in a window“: Strg + Mausrad skaliert, Ziehen
      verschiebt. (B39)
- [ ] **Startskript, Lauf mit einer abgewählten Variation.** n-1 mit Flow estimate. Erwartet: Log „ignored in the
      topology“, die Variation bleibt in PowerFactory aktiv. (B30)

**Regel:** Skripte und Tool aktivieren oder deaktivieren nie eine Variation.

## 2. Screening und Laufzeit

- [x] **`powerfactory_tests/probe_screening_results.py`** (25.12.): DC screening scheitert, solange der Grundfall die
      Grenze erreicht; das Skript hebt sie dann selbst an. (B14)
- [x] (25.12.) **`powerfactory_tests/benchmark_n1_variants.py`**: Screening gegen Full AC, keine übersehenen Fälle. (B13, B14)
- [x] (25.12.) **`powerfactory_tests/probe_parallel_contingencies.py`**: nur wenn „Parallel computation“ genutzt wird. (B16)
- [x] (25.12.) **`powerfactory_tests/probe_convergence.py`**: Ausfälle, die nicht konvergieren. (B6)

## 3. Topologie

- [ ] (25.12. gelaufen, ohne Schaltvorgang: noch einmal mit „Planned Outages“ in ComStatsim an und einer Freischaltung
      im Zeitraum, danach `EXECUTE_QDS` wieder auf `False`) **`powerfactory_tests/inspect_qds_topology.py`**: zuerst mit `EXECUTE_QDS = False`, dann mit `True` und kurzem
      QDS-Zeitraum. Klärt, ob Schaltungen durch Characteristics, Skripte oder Events lesbar sind. (B29)

## 4. Start und Umgebung

- [ ] **`powerfactory_tests/probe_package_start.py`**: Anleitung steht in der Datei. Unter Windows. (B18, B26)

## Nur bei Bedarf

- `todos/probe_qds_execute.py`: nur wenn `qds.Execute()` mit „method call failed“ abbricht. (B8)
- `powerfactory_tests/compare_result_objects.py`: nur um eigene QDS-Ergebnisse mit den gespeicherten zu vergleichen.

Die übrigen Skripte in `powerfactory_tests/` haben ihre Frage schon beantwortet oder dienen der Entwicklung; sie
müssen jetzt nicht laufen. Alle offenen Punkte mit Erklärung: [todos/bugfixes.md](../todos/bugfixes.md).
