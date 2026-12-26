# LODF-Zeitreihe als reine DC-Variante für n-1 (Konzept, nicht gebaut)

Schaubild: [docs/lodf-zeitreihe-konzept.svg](../docs/lodf-zeitreihe-konzept.svg). Zahlen darin sind an einem erfundenen
Netz mit 4 Knoten gerechnet.

Idee: Die Zeitreihe liefert P und Q je Stunde. Je Topologie wird eine LODF-Matrix gerechnet und auf jede Stunde und jeden
Ausfall angewendet. Das Ergebnis ist die Schätzung selbst, ohne n-1-Lastfluss. Verglichen wird je Planungsfall Stunde für
Stunde gegen die Referenz. Das ist eine vierte Wahl neben DC screening, Flow estimate und Full AC.

## Vor dem Bauen zu entscheiden

- [ ] Lastgrad mit Q aus der Zeitreihe (wie beim Flow estimate, im Bild so) oder nur aus P?
- [ ] Sollen die schlechtesten Stunden zusätzlich in AC nachgerechnet werden? Dann ist es keine reine DC-Variante mehr.
- [ ] Welche Status und Texte bekommt ein geschätztes Ergebnis im Bericht? Es darf nicht wie ein AC-Befund aussehen.
- [ ] Ausfälle ohne Schätzung (Erzeuger, Lasten, Dreiwickler, mehrere Elemente, Netztrennung): als „nicht bewertet“
      ausweisen oder in AC rechnen?
- [ ] Datenmenge bei 8.760 Stunden: beim Rechnen je Zweig verdichten (höchster Wert, Stunden über Grenze, wann), nicht
      jede Stunde speichern.
