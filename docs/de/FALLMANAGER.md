# Outage Assessment Fallmanager – Bedienungsanleitung

Der Fallmanager ist das Fenster, das Outage Assessment öffnet, wenn das ComPython mit `CASE_SOURCE = 'gui'` läuft.
Er **konfiguriert** nur die Rechnung und zeigt keine Ergebnisse; die stehen im Bericht. PowerFactory wartet, solange das
Fenster offen ist. Vor **Start calculation** wird im Projekt nichts gerechnet oder geändert.

## Aufbau

```
+----------------------------------------------------------------------------------+
| Outage Assessment   Saved configuration, revision 4          [Save] [Load] [?]   |
+--------------------------+-------------------------------------------------------+
| 1 Cases                  |                                                       |
|   2 of 2 ready           |                                                       |
| 2 Calculation            |                                                       |
|   n-0/(n-0)' + n-1       |              Inhalt des gewählten Schritts            |
| 3 Evaluation and report  |                                                       |
|   all defaults           |                                                       |
| 4 Check and start        |                                                       |
|   no problems            |                                                       |
|                          |                                                       |
| + Advanced               |                                                       |
+--------------------------+-------------------------------------------------------+
| [Cancel]  Cases: 2 of 2 ready · no problems     [Back] [Next] [Start calculation]|
+----------------------------------------------------------------------------------+
```

Die Schritte lassen sich in jeder Reihenfolge öffnen. Die Zeile unter jedem Namen sagt, wie der Schritt steht: bereite
Fälle, gewählte Berechnungen, geänderte Einstellungen, Probleme. *Start calculation* geht von jedem Schritt aus.
Oben steht, ob die Konfiguration gespeichert ist. Ruht die Maus auf einem Element, erscheint, was es bewirkt; *?* öffnet
die geführte Tour.

## Schritt 1: Cases

**Study name** oben benennt mit Datum und Uhrzeit die HTML-Datei und die erhaltenen Ergebnisobjekte
(`OA_<stamp>_<Studie>_<Fall>`). PowerFactory erlaubt 40 Zeichen je Name; ein langer Studienname wird dort gekürzt und steht
vollständig in der Beschreibung des Objekts. Leer: Die HTML-Datei heißt wie das Projekt.

**Links die Planungsfälle**, höchstens fünf.

- *Run* angekreuzt: der Fall wird gerechnet und berichtet. Leer: er bleibt gespeichert, wird aber ausgelassen.
- *Status*: *ready*, *not calculated* (der Grund steht in Schritt 4) oder *excluded*.
- *New case*, *Copy* und unter *More*: *Rename*, *Delete*, *One case per planned outage*.
- Die IDs (`C1`, `C2`, …) werden erzeugt. Sie benennen die Ergebnisobjekte und bleiben beim Umbenennen.

**Rechts alle Planned Outages** des Projekts in einer Liste. Der Haken in *In case* gehört zum links gewählten Fall.

- *All*, *In this case* und *Fixed in every case* schränken die Liste ein.
- *Add to case* (Enter) und *Remove from case* (Entf) wirken auf alle markierten Zeilen.
- *Fix in every case* macht eine Außerbetriebnahme fest: Sie wirkt in der Referenz (dann Rfix) und in jedem Fall. Das geht
  nicht, solange sie einem Fall zugeordnet ist. Sind nur feste markiert, heißt der Knopf *No longer fixed* und löst sie.
- *Details and own dates* (oder Doppelklick) zeigt, was PowerFactory dazu hält. Gehört sie zum Fall, lassen sich dort
  eigene Termine eingeben. Für die Rechnung bekommt der Fall eine eigene Planned Outage mit diesen Terminen (`OA_OWN_…`);
  das Original bleibt unverändert. Eigene Termine sind in der Liste mit * markiert.
- Lastverlagerungen (`IntOutage`) stehen nicht in der Liste: Sie schalten keine Betriebsmittel.

**Unten die Zeitleiste.** *This case* zeigt, wann die Außerbetriebnahmen des Falls wirken und wo sie sich überlappen; lange
Pausen sind verkürzt gezeichnet. *Network states* zeigt, wann sich die geplante Topologie ändert; ein Klick auf einen Block
nennt, was dann abgeschaltet ist. Beides ist eine Planungsansicht ohne Lastfluss.

Kein Fall erbt von einem anderen. Für eine Variante den Fall kopieren und die Kopie ändern.

## Schritt 2: Calculation

- **What should be calculated?** *n-0/(n-0)'*, *n-1* und *(n-1)'* werden einzeln angekreuzt; mindestens eines bleibt
  gewählt. Ohne *n-0/(n-0)'* läuft keine QDS. *(n-1)'* ohne *n-1* wird gerechnet, aber mit nichts verglichen.
- **Contingency analysis** ist aktiv, sobald *n-1* oder *(n-1)'* angekreuzt ist: Verfahren (*How the methods work* erklärt
  sie), *n-1 only where (n-1)' is critical*, parallele Rechnung, Zeitschritt für Läufe ohne QDS und die Netze, aus denen
  Betriebsmittel ausfallen.
- **Time and results**: *Results* rechnet neu oder bewertet einen erhaltenen Lauf mit den aktuellen Einstellungen, ohne zu
  rechnen. Dazu der Zeitschritt (0 = wie im ComStatsim) und die Referenz. Der Zeitraum folgt den Außerbetriebnahmen der
  Fälle; er wird für den Lauf gesetzt und danach zurückgestellt.

## Schritt 3: Evaluation and report

- **Limits**: Auslastung, Auslastung nach einem Ausfall und Spannungsband. Sie entscheiden nur, ab wann ein Ergebnis als
  Verletzung gilt; Bemessungswerte und Netzmodell bleiben unverändert.
- **Equipment in the report**: jedes Netz oder ausgewählte Netze. Ohne Wirkung auf die Rechnung.
- **Output**: Die Ergebnistabellen werden immer für den PowerFactory-Bericht geschrieben; das PDF entsteht in PowerFactory
  als eigener Schritt. *Interactive HTML report* ist standardmäßig aktiviert und schreibt eine HTML-Datei für den Browser.
  Mit *Save in folder* lässt sich ein eigener Ordner wählen. Bei leerem Feld oder einem nicht nutzbaren Ordner gilt
  `<Studienname>` im Installationsordner des Startskripts, bei einer eigenen Codekopie `~/Outage-Assessments/<Studienname>`.
  Ohne Studiennamen wird der Projektname verwendet. Ist auch der Standardordner nicht nutzbar, landet der Bericht auf dem
  Desktop und das Log warnt. *Open when finished* öffnet den fertigen Bericht.
  *Export to dashboard* speichert die Ergebnisse zusätzlich in der Datenbank des Dashboards; unter *Database* wählt man eine
  vorhandene Datei oder nennt eine neue.
  Alles wird mit der Konfiguration gespeichert.

## Schritt 4: Check and start

Oben steht in Kurzform, was gerechnet wird; *Change* führt zum passenden Schritt, *Show details* zeigt den ganzen Plan je
Fall. Darunter stehen alle Probleme und Warnungen. *error*: Der Fall wird so nicht gerechnet. *warning*: Das sollte man
wissen. Ein Doppelklick zeigt den vollen Text.

## Advanced

Selten nötig: Toleranzen der Einstufung, Schwelle für spannungslose Knoten, Regeln zwischen Außerbetriebnahmen, Umfang des
Logs, dazu nur lesend die Zeitbasis des ComStatsim und Größen, die noch nicht einstellbar sind. *Restore all defaults*
setzt die Einstellungen aller Schritte zurück (fragt vorher).

Regeln gelten in jedem Fall: *must not overlap* (Fenster dürfen sich nicht überlappen), *second only after the first* (die
zweite beginnt erst nach dem Ende der ersten), *only together* (beide gehören zum Fall und überlappen sich). Ein Fall, der
eine Regel verletzt, wird nicht gerechnet, aber berichtet.

## Eingaben

Ein gültiger Wert gilt, sobald man das Feld verlässt; *changed* markiert, was vom Standard abweicht. Ein ungültiger Wert
wird rot und nennt den Grund, die Zeile links zeigt *invalid entry*. Speichern und Starten führen dann zu diesem Feld.
Werte, die nur gemeinsam passen (Minimum und Maximum), dürfen nacheinander geändert werden. Standardwerte und Bedeutung:
[ARCHITEKTUR.md, Abschnitt 9](ARCHITEKTUR.md#9-einstellungen).

Tabellen sortieren per Klick auf den Spaltenkopf; die Zeile darunter filtert. Beides ändert nur die Anzeige.

## Tastatur

Unter macOS wirkt Command wie Ctrl.

| Taste | Wo | Was |
|---|---|---|
| Entf / Rücktaste | Fallliste | gewählten Fall löschen (fragt vorher) |
| Entf / Rücktaste | Planned Outages | gewählte aus dem Fall entfernen |
| Entf / Rücktaste | Regeln | gewählte Regeln entfernen |
| Leertaste | Fallliste | *Run* des Falls umschalten |
| Leertaste | Planned Outages | ankreuzen oder abwählen |
| Enter | Planned Outages | alle markierten dem Fall zuordnen |
| F2 / Enter | Fallliste | Fall umbenennen |
| Ctrl+A | jede Tabelle | alle angezeigten Zeilen markieren |
| Ctrl+N | Fenster | neuer Fall |
| Ctrl+F | Fenster | Planned Outages durchsuchen |
| Ctrl+S / Ctrl+O | Fenster | Konfiguration speichern / laden |
| Ctrl+Enter | Fenster | Rechnung starten |
| Ctrl + / Ctrl − / Ctrl 0 | Fenster | für diese Sitzung zoomen |
| Escape | Fenster | direkte Bearbeitung oder Filter beenden, sonst abbrechen |

## Prüfungen bei *Start calculation*

1. Jede Einstellung ist gültig.
2. Die Konfiguration ist gültig (IDs, Pfade der Außerbetriebnahmen, Regeln, Termine).
3. Kann kein Fall gerechnet werden, fragt Outage Assessment, ob nur die Referenz gerechnet werden soll.
4. Fälle, die nicht gerechnet werden können, werden mit Grund gelistet. Nach Rückfrage laufen die übrigen, und die
   blockierten stehen im Bericht als NOT EVALUATED oder NOT SIMULATED.

*Cancel*, Escape und Schließen beenden den Lauf: nichts gerechnet, gespeichert oder veröffentlicht.

## Woher die Fälle kommen

| `CASE_SOURCE` | Verhalten |
|---|---|
| `'gui'` (Standard) | das Fenster, vorbelegt mit der gespeicherten Konfiguration. Kann es nicht öffnen (etwa ohne PyQt): Abbruch mit Meldung, nichts wird gerechnet. |
| `'saved'` | die gespeicherte Konfiguration, ohne Fenster |
| `'per_outage'` | je Planned Outage ein Fall, ohne Fenster, ohne Fallgrenze |

Konfigurationsdatei: `~/OutageAssessment/cases/<Projekt>_<Hash>.v2.json` (Ordner `CASE_CONFIG_DIR`). Sie enthält Fälle,
feste Außerbetriebnahmen, Regeln, gewählte Berechnungen, Log-Stufe, HTML-Bericht und die geänderten Einstellungen, mit Revision,
Benutzer und Zeit.

Ist die Datei beschädigt, öffnet das Fenster ohne Fälle und nennt Datei und Grund. Die Datei bleibt, wie sie ist, bis
gespeichert wird; vorher entsteht daneben die Kopie `….damaged-Datum-Uhrzeit`. Mit `'saved'` oder ohne Fenster endet der
Lauf mit einer Meldung, die den Schaden nennt, statt andere Fälle zu rechnen.

## Das Fenster ausprobieren, ohne zu rechnen

`.venv/bin/python ui/preview_case_manager_qt.py` öffnet dasselbe Fenster mit erfundenen Daten, ohne PowerFactory.
