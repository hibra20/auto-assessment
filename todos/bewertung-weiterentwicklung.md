# Freischaltbewertung: Ist-Abgleich und Umsetzung (Stand 25.12.)

Ausgangsstand: Package 9.1.11. Fehlerart: **B** = Berechnung, **A** = Aggregation, **D** = Darstellung.
Gemeinsame Datengrundlage bleibt der Tabellenvertrag: PDF und HTML lesen dieselben Zeilen, die HTML bewertet
nichts selbst. Der Vertrag geht dafür von 7.5 auf 7.6 (`contract.py`, `.dct`, Seiten, `.mrt` gemeinsam).

## Befund

| Thema | Ist | Art | Maßnahme |
|---|---|---|---|
| Absoluter Zustand, Wirkung, Vollständigkeit | ein Feld `assessment` (PDF) bzw. `result` (HTML) deckt die anderen zu | A, D | neue Tabelle `ScriptedCaseOverview`: je Fall und Ebene drei getrennte Aussagen |
| Referenz n-1 | HTML meldet „NO VIOLATION FOUND“, weil nur Zeilen der Planungsfälle gezählt werden | **A (Fehler)** | Referenzzeilen aus den n-1-Statistiken; `make_report.assessment()` entfällt |
| Zeitgleicher Vergleich | n-0 kennt nur die größte Differenz und die Differenz der Maxima; HTML nennt Letztere „Largest change“ | D, A | Werte an den beiden Spitzen in `compare_element`, klare Namen |
| Betriebsmittel-Verknüpfung in der HTML | über Namen | D (Fehler bei Namensgleichheit) | laufende `element_id` |
| n-1 je Betriebsmittel | nur der ranghöchste Status, „worsened“ verschwindet hinter „new“ | A | alle Status, schlechteste neue/verschärfte Befunde, größte Verschlechterung |
| Gekürzte HTML-Listen | Verteilung, Rangfolgen und Sankey rechnen aus den gekürzten Zeilen | **A (Fehler)** | Aggregate vor der Kürzung; Tabellen und CSV als gekürzt kennzeichnen |
| Einzelbefunde | enthalten nur Ergebnisse jenseits der Grenze in (n-1)'; RESOLVED steht nur in den Zählern | – | so lassen und dazuschreiben |
| n-1-Abdeckung | ausgewertet / gefordert, nicht anwendbare zählen als fehlend | **B (Fehler)** | ausgewertet / (gefordert − nicht anwendbar) |
| Methode und Grenzwerte | Hinweise verstreut | D | Zeilen „Method and limits“ in der Qualitätstabelle (PDF und HTML) |
| Zustände der Freischaltungen | fehlen | A | `core/outage_states.py`, `ScriptedOutageStates` |
| Verletzungsdauer | nur verursachte Stunden | A | `ScriptedDurations` |
| Reserven | fehlen | A | `ScriptedReserves` |
| Kontingenzregister | ohne Kontingenzen ohne Befund, nicht im PDF | A, D | alle definierten mit Status; PDF-Seite |
| Differenzverlauf je Betriebsmittel | fehlt | D | nur HTML (im PDF stehen die Werte an den Spitzen) |
| Reihenfolge Overview | Laufdaten zuerst | D | Gesamtbewertung, Referenz, kritische Befunde, Zeitleiste, Zustände, Abdeckung, Laufdaten, Diagramme |
| Kontingenzmatrix | fehlt | D | nur HTML, aus den Aggregaten |

Bereits vorhanden und unverändert: Klassifikation (`core/classification.py`, fehlend ist nie null), Vergleich über
den vollen PowerFactory-Pfad, n-1 je Zeitpunkt, Kontingenz und Phase, Konvergenz nur über das Flag.

## Reihenfolge (jeweils Test zuerst)

- [x] 1 Drei Ebenen je Fall, Referenz vollständig (P0)
- [x] 2 Zeitgleiche Werte an den Spitzen (P0)
- [x] 3 n-1 je Betriebsmittel mit allen Status (P0)
- [x] 4 Aggregate vor der Kürzung (P0)
- [x] 5 Methode und Grenzwerte (P0)
- [x] 6 Abdeckung (P1)
- [x] 7 Zustände und Dauern (P1)
- [x] 8 Reserven (P1)
- [x] 9 Kontingenzregister (P1)
- [x] 10 HTML: Overview, Verknüpfungen, Differenzverlauf (P1); jede Tabelle hat einen i-Knopf, der auch die Berechnung erklärt
- [x] 11 PDF-Seiten, `.dct`, `.mrt`, Probelauf mit der Stimulsoft-Engine (Trial abgelaufen: nur Text und Zeilenlagen
      geprüft, das Aussehen noch nicht)
- [x] 11a Flow estimate nur in der HTML nachvollziehbar machen: welche Ausfälle wurden zu welchem Zeitpunkt gewählt
      und wegen welchem Betriebsmittel (Ablauf je Topologie mit Anzahlen, filterbare Tabelle)
- [x] 12 Kontingenzmatrix (P2): nur HTML, als Zahlentabelle mit höchstens 15 Ausfällen × 10 Betriebsmitteln
- [x] 12a wenn ein pc kein git hat, dann osllte das vom skript gemeldet werden weil sonst das repo nicht runtergeladen werden kann oder?
      Ja: beim ersten Start wurde es schon gemeldet, beim Update bisher nicht; jetzt in beiden Fällen.
- [x] 13 Regressionstests, Doku, CHANGELOG (9.2.0)

## In PowerFactory 2026 noch zu prüfen

- Lauf mit allen drei Fällen: stimmen die Zustände der Freischaltungen und die Dauern mit den Terminen überein?
- Betriebsmittel aus n-1-Befunden führen in der HTML zum selben Betriebsmittel wie n-0 (gleicher Pfad).
- Kontingenzregister: kommen „incomplete“, „not applicable“ und „not selected by screening“ wie erwartet?
- Flow estimate: erscheinen je Topologie die gewählten Ausfälle, und passen Anzahlen und Zeitpunkte zum Log?
- Nicht gelesen und deshalb nur als Einschränkung genannt: Post-Fault-Grenzwerte, Inselnetze, Remedial Actions.
- Startskript auf einem Rechner ohne Git.
- PDF in PowerFactory ansehen: neue Abschnitte auf Fallübersicht, Freischaltungen, Leitungen, Trafos, Knoten,
  n-1-Ausfälle und Modellqualität; Spaltenbreiten und Umbrüche.
