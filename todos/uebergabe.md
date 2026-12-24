# Übergabe: Stand 24.12.2026, `main_qt.py` 8.15.0

## Stand

- 8.14.0 ist committet (c1a8cda), 8.15.0 noch nicht. Hadi hat am 24.12. ein Jahr gerechnet; Version, Einstellungen und
  Log liegen noch nicht vor.
- Lokal: 899 Tests bestanden, 4 übersprungen, ruff sauber (`.venv/bin/python -m pytest -q`, `.venv/bin/python -m ruff check .`).
- Neu in 8.15.0: (n-1)′ ist ohne n-1 wählbar. Dann rechnet nur (n-1)′, verglichen wird nichts: Verletzungen heißen
  EXCEEDED, die n-1-Seite „n-1 not calculated“, Kennung der Ebene „(n-1)' only“. Siehe B17.
- Neu in 8.14.0: Haken „Parallel computation of the n-1 time sweep“ (`n1_parallel_sweep`, Vorgabe aus). Am IEEE39
  langsamer (168 h: 14,9 s statt 5,1 s), siehe B16.
- Neu in 8.13.0: Haken „n-1 only where (n-1)' is critical“ (`n1_only_critical`, Vorgabe aus), siehe B15.
- Neu in 8.12.0: „DC screening“ ist das Screening von PowerFactory (`iopt_Linear = 3`, `maxLoadAbs`, `maxLoad`,
  `stepLoad`). Was nur bei n-1 oder nur bei (n-1)′ kritisch ist, wird auf der anderen Seite in AC nachgerechnet
  (Ergebnisobjekte `…_N1A`, `…_N1PA`). Die eigene DC-Vorauswahl ist entfernt.
- Befund aus `probe_screening_results.py` am IEEE39 (24.12.): Ausgesiebte Ausfälle haben keine Ergebniszeile. Das
  Screening bricht ab, wenn der DC-Grundfall (101,9 %) `maxLoadAbs` erreicht; das Skript hebt die Grenze dann an.
- Flow estimate am IEEE39 mit 8.11.2: 10:20 min, wählt alles aus (B13). DC screening mit 8.11.2: 12:35 min.

## Als Nächstes

0. Log des Jahreslaufs auswerten (Laufzeit, Speicher, ob der parallele Sweep dabei lohnt).
1. 8.12.0 am IEEE39 ohne Spannungen mit „DC screening“ und einmal mit „Full AC“ laufen lassen. NEW und WORSENED
   müssen gleich sein. Beide Läufe in `docs/best-practices.html` eintragen (Liste `RUNS`). Siehe B14.
2. Danach B13 (Flow estimate ohne Stückelung, wenn alles ausgewählt ist).
3. Größter verbleibender Posten: n-1-Ergebnisse lesen (3:31). Offen: Werte innerhalb der Aufzeichnungsgrenzen
   schneller lesen, Zähler beim Zusammenfügen, Fortschrittsmeldungen (B10).
4. Möglich: `loadmax = 0`, damit ganze Spalten am Stück gelesen werden. Vorher messen.

Offene Fehler und ungeprüfte Korrekturen: [bugfixes.md](bugfixes.md). `aktuell.md` beschreibt noch den Stand 8.3.15.
