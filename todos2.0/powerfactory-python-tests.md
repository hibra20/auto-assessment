# Python-Tests für PowerFactory

Stand 25.12.2026. Vorbereitung: eine **Kopie** des Projekts verwenden, Study Case aktivieren. Jede Datei als eigenes
ComPython ausführen und das ganze Ausgabefenster zurückschicken (oder die Logdatei, falls das Skript eine nennt).
Hat das Netz noch keine Freischaltungen, legt `powerfactory_tests/create_ieee39_outages.py` Testfälle im IEEE39 an.

## 1. Zuerst: Network Variations

- [ ] **`powerfactory_tests/probe_variation_filter.py`** (neu). Prüft, was der Filter der GUI braucht: Deaktivieren und
      wieder Aktivieren per Skript. Erwartet: `Deactivate` und `Activate` liefern 0, ohne die Variation sinkt die Zahl
      der Betriebsmittel, am Ende `RESULT: … the same as before`. Zweimal ausführen: einmal mit einer Variation, die die
      Recording Stage enthält (`NAME` setzen), einmal mit einer anderen. (B30)
- [ ] **`todos/probe_network_variations.py`**. Vorher eine Stufe mit neuer Leitung in den Berichtszeitraum datieren.
      Erwartet: die neue Leitung erscheint unter `only after the stages`, der Studienzeitpunkt wird zurückgestellt. (B7)
- [ ] **Startskript, Lauf mit Filter.** In Schritt 2 eine Variation abwählen und n-0 und n-1 rechnen. Erwartet: Log
      „Network variation '…' is left out of this run“, keine Ergebnisse für ihre Betriebsmittel, am Ende „Activated the
      set-aside network variations again“, die Variation ist wieder aktiv. Einmal mit Break abbrechen: Auch dann muss
      sie wieder aktiv sein. Mit einer Freischaltung auf ein Betriebsmittel der abgewählten Variation: Was meldet der
      Lauf? (B30)

## 2. Screening und Laufzeit

- [ ] **`powerfactory_tests/probe_screening_results.py`**: Was schreibt das DC screening? (B14)
- [ ] **`powerfactory_tests/benchmark_n1_variants.py`**: Screening gegen Full AC, keine übersehenen Fälle. (B13, B14)
- [ ] **`powerfactory_tests/probe_parallel_contingencies.py`**: nur wenn „Parallel computation“ genutzt wird. (B16)
- [ ] **`powerfactory_tests/probe_convergence.py`**: Ausfälle, die nicht konvergieren. (B6)

## 3. Topologie

- [ ] **`powerfactory_tests/inspect_qds_topology.py`**: zuerst mit `EXECUTE_QDS = False`, dann mit `True` und kurzem
      QDS-Zeitraum. Klärt, ob Schaltungen durch Characteristics, Skripte oder Events lesbar sind. (B29)

## 4. Start und Umgebung

- [ ] **`powerfactory_tests/probe_package_start.py`**: Anleitung steht in der Datei. Unter Windows. (B18, B26)

## Nur bei Bedarf

- `todos/probe_qds_execute.py`: nur wenn `qds.Execute()` mit „method call failed“ abbricht. (B8)
- `powerfactory_tests/compare_result_objects.py`: nur um eigene QDS-Ergebnisse mit den gespeicherten zu vergleichen.

Die übrigen Skripte in `powerfactory_tests/` haben ihre Frage schon beantwortet oder dienen der Entwicklung; sie
müssen jetzt nicht laufen. Alle offenen Punkte mit Erklärung: [todos/bugfixes.md](../todos/bugfixes.md).
