# Kopplung mit dem Dashboard Grid Analysis

Stand 30.12.2026. Umgesetzt, in PowerFactory ungeprüft.

- „Export to dashboard“ in Schritt 3 speichert nach der Rechnung alle n-0- und n-1-Ergebnisse in der Datenbank des
  Repos `grid-analysis-dashboard` auf demselben Rechner. Den Ordner nennt `DASHBOARD_FOLDER` in `config.py`; ohne Angabe
  wird er neben diesem Repo gesucht.
- Das Dashboard rechnet mit einer unveränderten Kopie dieses Packages. **Nach jeder Änderung am Package dort
  `python3 scripts/sync_calculation.py` ausführen**, sonst rechnet es mit dem alten Stand.
- Zugangsdaten braucht es keine: Die Datenbank ist eine lokale Datei.

## Offen

- [ ] Ein Lauf in PowerFactory mit Haken: Kommen alle Ergebnisse an, und wie viel länger dauert die QDS mit P, Q und I?
- [ ] Bewertungsregeln angleichen: Dashboard und Package weichen in fünf Punkten ab. Tabelle in `powerfactory/TODO.md` dort.
- [ ] Speicher beim Einlesen von n-1: Spalten, die ganz innerhalb der Aufzeichnungsgrenzen liegen, legt das Dashboard nur
      einmal ab. Beim synthetischen Test sank der Spitzenwert zusammen mit dem sofortigen Freigeben von 1,2 auf 0,7 GB.
      Lohnt sich das auch hier in `n1/results.py`?
