# n-1: Verfahren

Wie Outage Assessment die n-1- und (n-1)′-Rechnung auf wenige AC-Lastflüsse beschränkt. Das Verfahren wählt man im
Fallmanager (Einstellung `n1_method`). Messwerte und Beobachtungen aus PowerFactory stehen in
[n-1-befunde-und-vorgehen.md](n-1-befunde-und-vorgehen.md).

## Ausgangslage

Eine volle AC-Ausfallrechnung für jeden Ausfall und jede Stunde eines Jahres ist bei großen Netzen zu teuer. Die meisten
Kombinationen sind unkritisch. Deshalb wird zuerst vorausgewählt und nur das Auffällige in AC gerechnet.

Ausfälle entstehen für alle Betriebsmittel der gewählten n-1-Netze. Der Filter der bewerteten Netze ist davon unabhängig.

## Verfahren

| Name im Fenster | Vorauswahl | AC-Rechnung |
|---|---|---|
| DC screening (Vorgabe) | PowerFactory selbst, `ComSimoutage` mit linearisiertem Screening | die von PowerFactory als kritisch eingestuften Fälle |
| Flow estimate | eigene LODF-Schätzung aus den n-0-Flüssen der QDS; braucht NumPy und SciPy | je Topologie nur der schlimmste Studienzeitpunkt, dort alle Ausfälle |
| Full AC | keine | alle Ausfälle |

Die Vorauswahl richtet sich nur nach der Auslastung. Was nicht in AC gerechnet wird (bei DC screening einzelne Ausfälle,
beim Flow estimate ganze Studienzeitpunkte), hat kein Ergebnis, auch keine Spannungen. Wenn Spannungen oder die Dauer von
Überschreitungen zählen, ist Full AC zu verwenden.

### DC screening

PowerFactory rechnet für jeden Studienzeitpunkt ein Screening und danach die kritischen Fälle in AC. Ein Fall gilt als
kritisch ab 80 % des Auslastungsgrenzwerts, verbunden mit einer Änderung von 5 Prozentpunkten gegenüber dem Grundfall.
n-1 und (n-1)′ werden getrennt vorausgewählt. Was nur auf einer Seite ausgewählt wurde, wird auf der anderen nachgerechnet,
damit sich beide vergleichen lassen.

### Flow estimate

Aus einem DC-Modell des Netzes ohne die freigeschalteten Betriebsmittel entstehen die Ausfallverteilungsfaktoren (LODF).
Mit ihnen und den n-0-Flüssen wird für jeden Ausfall die Auslastung aller Zweige geschätzt:

    F_k(Ausfall j) = F_k + LODF_kj · F_j

Ausfälle, die das Netz auftrennen, Generatoren, Lasten und Dreiwicklungstransformatoren lassen sich so nicht schätzen.

Je Topologie (gleiche abgeschaltete Betriebsmittel und gleiche wirksame Ausbaustufen) wird genau **ein** Studienzeitpunkt
gewählt: der mit der höchsten geschätzten Auslastung relativ zum Grenzwert nach irgendeinem schätzbaren Ausfall. Dort
werden **alle** Ausfälle in AC gerechnet, auch die nicht schätzbaren, und zwar für n-1 und (n-1)′, damit beide Seiten
denselben Zeitpunkt vergleichen. Liegt ein gewählter Zeitpunkt auch in einer Topologie der anderen Seite, wird er dort
mitgerechnet. Konvergiert ein Ausfall auch nach der Wiederholung nicht, wird genau dieser Ausfall am nächstschlimmeren
Zeitpunkt der Topologie gerechnet, höchstens an drei Zeitpunkten. Hat eine Topologie an keinem Zeitpunkt n-0-Flüsse, werden
alle ihre Zeitpunkte gerechnet.

Alle anderen Studienzeitpunkte gelten als vom Screening ausgelassen: Sie sind weder „ok“ noch „fehlgeschlagen“. Der
HTML-Bericht zeigt je Topologie alle Zeitpunkte mit Rang, welche gewählt wurden und warum, und die dort gerechneten
Ausfälle.

### Nicht konvergierte Ausfälle

Ein Ausfall ohne Konvergenz wird einmal wiederholt, mit dem Standardverfahren und eigener Initialisierung statt Start aus
dem Grundfall. Konvergiert er auch dann nicht, hat er kein Ergebnis.

## Prüfen

Ein neues Netz einmal mit Full AC und einmal mit dem gewünschten Verfahren rechnen und die neuen und verschärften Befunde
vergleichen. Die Werkzeuge dazu liegen unter `powerfactory_tests/`, zum Beispiel `benchmark_n1.py`.
