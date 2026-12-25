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
2. Danach B13 (Flow estimate ohne Stückelung, wenn alles ausgewählt ist).
3. Größter verbleibender Posten: n-1-Ergebnisse lesen (3:31). Offen: Werte innerhalb der Aufzeichnungsgrenzen
   schneller lesen, Zähler beim Zusammenfügen, Fortschrittsmeldungen (B10).
4. Möglich: `loadmax = 0`, damit ganze Spalten am Stück gelesen werden. Vorher messen.

Offene Fehler und ungeprüfte Korrekturen: [bugfixes.md](bugfixes.md). `aktuell.md` beschreibt noch den Stand 8.3.15.
