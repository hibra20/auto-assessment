# Übergabe: Stand 24.12.2026, `main_qt.py` 8.12.0

## Stand

- 8.12.0 ist nicht committet und in PowerFactory noch nicht gelaufen.
- Lokal: 881 Tests bestanden, 4 übersprungen, ruff sauber (`.venv/bin/python -m pytest -q`, `.venv/bin/python -m ruff check .`).
- Neu in 8.12.0: „DC screening“ ist das Screening von PowerFactory (`iopt_Linear = 3`, `maxLoadAbs`, `maxLoad`,
  `stepLoad`). Was nur bei n-1 oder nur bei (n-1)′ kritisch ist, wird auf der anderen Seite in AC nachgerechnet
  (Ergebnisobjekte `…_N1A`, `…_N1PA`). Die eigene DC-Vorauswahl ist entfernt.
- Befund aus `probe_screening_results.py` am IEEE39 (24.12.): Ausgesiebte Ausfälle haben keine Ergebniszeile. Das
  Screening bricht ab, wenn der DC-Grundfall (101,9 %) `maxLoadAbs` erreicht; das Skript hebt die Grenze dann an.
- Flow estimate am IEEE39 mit 8.11.2: 10:20 min, wählt alles aus (B13). DC screening mit 8.11.2: 12:35 min.

## Als Nächstes

1. 8.12.0 am IEEE39 ohne Spannungen mit „DC screening“ und einmal mit „Full AC“ laufen lassen. NEW und WORSENED
   müssen gleich sein. Beide Läufe in `docs/best-practices.html` eintragen (Liste `RUNS`). Siehe B14.
2. Danach B13 (Flow estimate ohne Stückelung, wenn alles ausgewählt ist).
3. Größter verbleibender Posten: n-1-Ergebnisse lesen (3:31). Offen: Werte innerhalb der Aufzeichnungsgrenzen
   schneller lesen, Zähler beim Zusammenfügen, Fortschrittsmeldungen (B10).
4. Möglich: `loadmax = 0`, damit ganze Spalten am Stück gelesen werden. Vorher messen.

Offene Fehler und ungeprüfte Korrekturen: [bugfixes.md](bugfixes.md). `aktuell.md` beschreibt noch den Stand 8.3.15.
