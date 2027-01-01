# Kopplung mit dem Dashboard Grid Analysis

Stand 30.12.2026. Umgesetzt, in PowerFactory ungeprüft.

- „Export to dashboard“ in Schritt 3 speichert nach der Rechnung alle n-0- und n-1-Ergebnisse in der Datenbank des
  Repos `grid-analysis-dashboard` auf demselben Rechner. Den Ordner wählt man dort unter „Folder of the dashboard“; ohne
  Angabe wird er neben diesem Repo gesucht.
- Unter „Database“ wählt man eine vorhandene Datei (der Lauf kommt als neue Studie dazu) oder nennt eine neue. Leer gilt die
  Datenbank, mit der das Dashboard eingerichtet ist.
- Das Dashboard rechnet mit einer unveränderten Kopie dieses Packages. **Nach jeder Änderung am Package dort
  `python3 scripts/sync_calculation.py` ausführen**, sonst rechnet es mit dem alten Stand.
- Zugangsdaten braucht es keine: Die Datenbank ist eine lokale Datei.

## Offen

- [ ] Ein Lauf in PowerFactory mit Haken: Kommen alle Ergebnisse an, auch in einer selbst gewählten Datei, und wie viel länger dauert die QDS mit P, Q und I?
- [x] Bewertungsregeln angleichen: Das Dashboard bewertet seit 31.12.2026 nach den Regeln des Packages. Was noch abweicht, steht in `powerfactory/TODO.md` dort.
- [x] Fälle mit mehreren Ausfällen: Das Dashboard bewertet ein abgeschaltetes Betriebsmittel seit 01.01.2027 wieder, solange nur
      andere Ausfälle des Falls laufen, wie das Package. Mit Zufallswerten gegen das Package geprüft.
- [ ] Einen solchen Fall in PowerFactory rechnen, exportieren und mit dem HTML-Bericht vergleichen.
- [ ] Speicher beim Einlesen von n-1: Spalten, die ganz innerhalb der Aufzeichnungsgrenzen liegen, legt das Dashboard nur
      einmal ab. Beim synthetischen Test sank der Spitzenwert zusammen mit dem sofortigen Freigeben von 1,2 auf 0,7 GB.
      Lohnt sich das auch hier in `n1/results.py`?
