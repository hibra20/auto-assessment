# DC time series (LODF-Zeitreihe als reine DC-Variante)

Gebaut in 9.3.7 als Methode „DC time series“: `n1/time_series.py`. Schaubild:
[docs/lodf-zeitreihe-konzept.svg](../docs/lodf-zeitreihe-konzept.svg), die Zahlen darin sind an einem erfundenen Netz
mit 4 Knoten gerechnet.

## Entschieden (26.12.2026)

- Lastgrad mit Q aus der Zeitreihe, wie beim Flow estimate.
- Kein Nachrechnen in AC.
- Ergebnisse heißen „estimated (DC)“ und zählen nicht als AC-Befund.
- Ausfälle ohne Schätzung werden als nicht bewertet ausgewiesen.
- Je Betriebsmittel wird beim Rechnen verdichtet (höchster Wert mit Zeitpunkt und Ausfall, Zeitpunkte über der Grenze).

## Offen

- [ ] In PowerFactory prüfen: H8 in [bugfixes.md](bugfixes.md).
- [ ] Sollen die Werte auch ins PDF? Dafür bräuchte es eine neue Berichtstabelle und Pages; heute steht dort nur, dass
      n-1 geschätzt wurde.
- [ ] „Neu bewerten“ eines früheren Laufs kennt die Schätzung nicht: Es wird nichts dafür aufbewahrt.
