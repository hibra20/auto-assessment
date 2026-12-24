- teste ob die einstellung der stepsize von der GUI aus geht .... 
- teste ob die modifizierung der outages auch von der GUI möglich ist 

---

Stand: `main_qt.py` 8.6.2. Im Log muss jede Zeile mit `[OA 8.6.2]` beginnen. Die Nachweiszeilen beginnen mit `TEST`
(im Ausgabefenster danach suchen).

Vorbereitung: Im Case-Manager einen Fall anlegen, nur mit `NE_04_Site NE_Trf_G7` (3 Stunden), damit der Lauf kurz ist.

## Test 1: Zeitschritt aus der GUI

1. Oben „Settings“, Abschnitt „Run“.
2. Bei „Simulation time step“ `1` eintragen (ganze Stunden, `0` = wie in ComStatsim), „Apply settings“.
3. „Start calculation“.

Erwartet im Log:

    TEST step size: GUI setting = 1 h; ComStatsim before = 4 h; written and read back = 1 h; restored after the run.

und weiter unten:

- „Size of the run: …“ mit etwa viermal so vielen Zeitschritten wie mit 4 h,
- bei „Result object 'OA_…'“: `step 1 h`,
- am Ende „Original PowerFactory state restored and verified“.

Danach in ComStatsim prüfen: Der Zeitschritt steht wieder auf 4 h.

Gegenprobe: `0` eintragen und starten. Erwartet: `TEST step size: GUI setting = As set in ComStatsim; … nothing to write.`

## Test 2: Freischaltung in der GUI ändern

1. Im Fall die Freischaltung markieren, „Details“ (oder Doppelklick).
2. Unter „Own dates in …“ Start und Ende ändern, Format `YYYY-MM-DD HH:MM`, „Apply own dates“.
3. In der Tabelle stehen die neuen Daten mit `*`.
4. „Start calculation“.

Erwartet im Log, vor der Rechnung des Falls:

    TEST outage dates: case C1: 'NE_04_Site NE_Trf_G7' is planned <alter Start - altes Ende>; own dates from the GUI <neu>.
    Temporary planned outage 'OA_OWN_NE_04_Site NE_Trf_G7' reads back <neu>, equipment …; the original is set to 'Ignored'.

nach der Rechnung:

    TEST outage dates: temporary planned outage of 'NE_04_Site NE_Trf_G7' deleted; the original reads <alter Start - altes Ende>, 'Ignored' = 0.

und in der Auswertung:

    Outage 'NE_04_Site NE_Trf_G7': APPLIED - without load in its window: …

Die `APPLIED`-Zeile ist der eigentliche Beweis, dass PowerFactory mit den neuen Daten gerechnet hat. Bei angekreuztem
n-1 erscheinen die `TEST outage dates`-Zeilen ein zweites Mal (für den Sweep).

Danach in PowerFactory prüfen: Die Freischaltung hat ihre alten Daten, und es gibt kein `OA_OWN_`-Objekt mehr.

## Stand der Prüfung

| Prüfung | Test 1 | Test 2 |
|---|---|---|
| Eingabe in der GUI bis zur Konfiguration (lokal, ohne PowerFactory) | bestanden | bestanden |
| Schreiben und Zurücksetzen mit nachgebildeten Objekten (Tests) | bestanden | bestanden |
| In PowerFactory | offen | offen |

Wenn etwas anders ist: alle `TEST`-Zeilen und die erste `ERROR`- oder `WARNING`-Zeile danach schicken.
