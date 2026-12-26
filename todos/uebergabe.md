# Übergabe: Stand 25.12.2026, Package 9.1.2

## Stand

- Entwickelt wird nur noch im Package `outage-assessment/outage_assessment`; `main_qt.py` (8.15.0) ist Archiv.
- Umbau in Module, 36 Fehler, Fenster in vier Schritten und HTML-Bericht sind fertig, geprüft nur mit Attrappen unter macOS.
  Noch nichts davon lief in PowerFactory.
- Prüfen: `.venv/bin/python -m pytest -q`, `.venv/bin/python -m ruff check .`. Laufen zwei Testläufe gleichzeitig, bricht der
  Wächter (60 s je Test) den großen Speichertest ab; dann `--gui-timeout=600`.
- Was sich geändert hat: [CHANGELOG.md](../CHANGELOG.md), Abschnitte 9.1.0 und 9.0.0.

## Als Nächstes

0. Dasselbe Projekt mit `main_qt.py` und mit dem Package rechnen, gleiche Einstellungen. Statuszahlen vergleichen,
   Ergebnisobjekte mit `powerfactory_tests/compare_result_objects.py`. Danach B20, B21, B18, B25, B22 in
   [bugfixes.md](bugfixes.md). Einmal zweimal hintereinander starten, ohne PowerFactory zu schließen.
- Offen aus 8.15.0: Log des Jahreslaufs auswerten (Laufzeit, Speicher, ob der parallele Sweep dabei lohnt).
1. 8.12.0 am IEEE39 ohne Spannungen mit „DC screening“ und einmal mit „Full AC“ laufen lassen. NEW und WORSENED
   müssen gleich sein. Beide Läufe in `docs/best-practices.html` eintragen (Liste `RUNS`). Siehe B14.
2. Flow estimate rechnet seit 26.12. (noch ohne neue Versionsnummer) je Topologie nur die schlimmste Stunde: F1–F4 in
   [bugfixes.md](bugfixes.md) in PowerFactory prüfen.
- Seit 26.12. zeigt der HTML-Bericht zusätzlich Kennzahlen je Freischaltzustand, Zusammenfassung je Fall und
  Bewertungsgrundlage (alles nur HTML, nicht im PDF). H1–H4 in [bugfixes.md](bugfixes.md) prüfen; ohne
  Referenzwert heißt der Status seit 26.12. NOT COMPARABLE. Beispiel:
  `ui/build_html_example.py` schreibt `output/html-bericht/beispiel.html`.
- Seit 26.12. ist ein Ausfall mit einem unlesbaren Einzelwert „incomplete“ (Matrix „?“). In PowerFactory prüfen, wie
  viele trennende Ausfälle das trifft (bugfixes.md).
- Seit 26.12. hat der HTML-Bericht eine neue Reihenfolge mit den Reitern Assessment Overview bis Calculation Quality
  ([html-bericht-aufbau.md](../docs/html-bericht-aufbau.md)). Noch mit keinem echten Lauf angesehen.
- Seit 26.12. zählt die Abdeckung „nicht anwendbar“ unabhängig vom Screening, die n-1-Referenz hat eine eigene Bilanz und
  die QDS kann PARTLY CONVERGED sein. Nur synthetisch geprüft (H5 in [bugfixes.md](bugfixes.md)).
- Laufzeit der Auswertung ohne PowerFactory messen: `.venv/bin/python performance/report_benchmark.py --size medium
  --repeat 3`, mit `--package` gegen einen exportierten alten Stand.
3. Größter verbleibender Posten: n-1-Ergebnisse lesen (3:31). Offen: Werte innerhalb der Aufzeichnungsgrenzen
   schneller lesen, Zähler beim Zusammenfügen, Fortschrittsmeldungen (B10).
4. Möglich: `loadmax = 0`, damit ganze Spalten am Stück gelesen werden. Vorher messen.

Offene Fehler und ungeprüfte Korrekturen: [bugfixes.md](bugfixes.md). `aktuell.md` beschreibt noch den Stand 8.3.15.
