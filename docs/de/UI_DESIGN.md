# Outage Assessment – Aufbau des Fensters im Code

Das Fenster steht in `outage-assessment/outage_assessment/gui/` und nutzt PyQt6 oder PyQt5. Die Bedienung beschreibt
[FALLMANAGER.md](FALLMANAGER.md).

| Datei | Inhalt |
|---|---|
| `window.py` | öffnet das Fenster und gibt die Konfiguration zurück |
| `dialog.py` | Rahmen: Kopfzeile, Schritte, Fußzeile, Speichern, Laden, Starten |
| `page_cases.py` | Schritt 1: Fälle, Planned Outages, Zeitleiste, Detailfenster |
| `page_calculation.py` | Schritt 2: Berechnungen, Verfahren, Zeit und Ergebnisse |
| `page_report.py` | Schritt 3: Grenzen, Netze im Bericht, Ausgabe |
| `page_start.py` | Schritt 4: Übersicht, Probleme und Warnungen |
| `page_advanced.py` | Toleranzen, Regeln, Log, Anzeigen ohne Eingabe |
| `settings_form.py` | Eingabefelder der Einstellungen und Netzfilter für alle Seiten |
| `parts.py` | gemeinsame Bausteine: Karten, Knöpfe, Umschalter |
| `editor.py` | alle Bearbeitungsregeln ohne Fenster; dort liegt der Zustand |
| `widgets.py` | Tabelle mit Filterzeile, Zeitleiste, Netzzustände, geführte Tour |
| `texts.py` | Hilfetexte, Tasten, Tour |
| `theme.py` | Farben und Stylesheet |

## Regeln

- Die Seiten zeigen nur an und leiten Klicks weiter. Was erlaubt ist, entscheidet `editor.py`.
- Jede Einstellung hat genau eine Eingabe. `setting_row` legt sie an und merkt sich die Seite, damit ein ungültiger Wert
  beim Speichern oder Starten gezeigt werden kann.
- Jeder Slot läuft über `safe()`: Eine Ausnahme erscheint als Meldung und beendet PowerFactory nicht.
- Aufzählungen immer über `qt.enum(...)`, damit PyQt5 und PyQt6 funktionieren.
- Blau steht für Aktion und Auswahl, Gelb nur für Warnungen, Rot nur für Probleme.
- Der Zoom (75 bis 200 %) gilt nur für die Sitzung und wird nicht gespeichert.

## Prüfen

```sh
.venv/bin/python ui/preview_case_manager_qt.py
.venv/bin/python -m pytest -q tests/test_gui_builds.py tests/test_planner.py tests/test_settings.py
```

Die Tests bauen das echte Fenster ohne Bildschirm auf. Sie ersetzen keinen Lauf in PowerFactory unter Windows.
