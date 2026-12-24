# Bugfixes

Bekannte Fehler, ungeprüfte Korrekturen und Reste. Neue Befunde kommen hier dazu, mit Datum. Erledigtes wird gelöscht.

Stand 24.12.2026, `main_qt.py` 8.11.0. Geprüft wird am IEEE39.

## Beobachtungen am IEEE39 (24.12., Lauf mit 8.10.2)

- REF und alle drei Fälle rechnen in der QDS durch (je 7 s). Spannungen waren abgewählt.
- Alle Netzvariationen beginnen 1970, ihre Stufen sind also immer wirksam (siehe B7).
- Der Zeitraum in ComStatsim hat `calcPeriod` 2, den das Skript nicht liest; es setzt ihn für den Lauf selbst.
- n-1: Der Ausfall G 01 konvergiert zu keinem Zeitpunkt; 8 Generatortrafos erst in der Wiederholung.
- Nach der QDS standen zwei Schalter anders als vorher (Warnung im Log, das Skript ändert keine Schalter).

## Offene Fehler

- [ ] **B8** REF bricht in `qds.Execute()` ab („method call failed“, 8.8.1); Warnung davor: `ComStatsim.results` war
      leer. Am IEEE39 mit 8.10.2 nicht aufgetreten. Wo er auftrat: `probe_qds_execute.py` ausführen. (24.12.)
- [ ] **B9** DC screening scheitert in allen drei Fällen („no result at …“), das Skript rechnet dann Full AC. Der erste
      DC-Lauf der temporären Ausfallanalyse liefert Werte, der zweite (nächster Zeitblock oder (n-1)′) nicht. Messen mit
      `probe_dc_screening.py`. (24.12.)
- [ ] **B10** Die n-1-Auswertung schweigt minutenlang (IEEE39, Fall mit 480 Zeitpunkten: je Schritt über 2 min), es
      sieht wie ein Hänger aus. Fortschritt je Zeitschritt melden. (24.12.)
- [ ] **B11** Laufzeit am IEEE39 17 min, davon QDS 27 s und Ausfallanalyse 1 min 21 s. Der Rest ist unser Skript: n-1 lesen
      3,5 min (5,3 Mio. Werte einzeln mit `GetValue`), zusammenfassen 2,3 min, (n-1)′ gegen n-1 vergleichen 3,8 min,
      Bericht übergeben 1,6 min. Python läuft dort viel langsamer als auf dem Entwicklungsrechner:
      Gemessen: 5,81 s in PowerFactory (Python 3.12.10) gegen 0,28 s hier, ohne Tracing, Profiler oder GC-Einfluss.
      Außerhalb von PowerFactory 0,24 s. In PowerFactory reines Rechnen 52 s; ein eigener Python-Prozess startet von dort
      aus und braucht für dieselbe Arbeit 0,25 s (samt Übergabe von 500 000 Werten 1,05 s), Matrix 200 × 200
      42,12 s gegen 0,28 s. Seit 8.11.0 rechnen Vergleichen und Zusammenfassen in einem eigenen Prozess (Prüfung: P18).
      Offen: n-1 lesen, Bericht übergeben, und vermutlich 480 Mal derselbe Netzzustand (keine Zeitprofile): jeden
      Zustand nur einmal rechnen wäre der größte Hebel (Entscheidung offen). (24.12.)
- [ ] **B7** Netzvariationen, Verdacht: n-1 legt die Ausfallliste einmal zum Studienzeitpunkt des Study Case an. Ein
      Betriebsmittel, das erst eine spätere Ausbaustufe in Betrieb nimmt, hätte dann keinen Ausfall. Auch: Der Bericht
      nennt die aktiven Variationen und Stufen nicht. In IEEE39 haben alle Stufen das Datum 1970 (immer wirksam), dort
      tritt der Fall so nicht auf: In einer Projektkopie eine Stufe mit neuem Betriebsmittel in den Berichtszeitraum
      datieren, dann `probe_network_variations.py` ausführen. (24.12.)
- [ ] **B1** Ein Zeitschritt nach dem Freischaltfenster weicht von REF ab. Am IEEE39 bei jeder Freischaltung genau
      der Schritt zur Endzeit: PowerFactory schaltet dort noch ab und erst einen Schritt später zu. Zu entscheiden:
      Fensterende als eingeschlossen werten oder nur die Warnung verständlicher formulieren. (24.12.)
- [ ] **B3** Ohne n-0-Referenz erkennt n-1 ein Betriebsmittel, das zu einem Zeitpunkt nicht in Betrieb ist, nicht: Es
      erscheint als NOT_EVALUATED statt ohne Befund. (24.12.)
- [ ] **B6** 8.5.0: Vier Ausfälle des Testnetzes (NE_Trf_G1, NE_Trf_G7, SE_Trf_G1, SW_Trf_G7) liefern mit diesen
      Einstellungen bis zu 37,2 Punkte andere Werte als der Lastfluss. Welche Lösung stimmt, ist offen. Auch mit den
      Standardeinstellungen weichen konvergierte Ausfälle um bis zu 5,2 Punkte ab. (24.12.)
- [ ] **B12** `performance/README.md` verweist auf `SECURITY.md`, die Datei gibt es nicht. (24.12.)

## Prüfen am IEEE39, 1. Grundlauf mit DC screening

Grundlauf mit 8.10.2 am 24.12. durchgelaufen, Bericht veröffentlicht (47 Tabellen). Offen sind die Punkte unten.

Ein Lauf mit n-0 und n-1 und Freischaltungen deckt diese Punkte zusammen ab.

- [ ] **P18** 8.11.0: n-1-Auswertung im eigenen Python-Prozess. Im Log keine Warnung „second Python process … delivered
  no result“, die Laufzeitübersicht zeigt „Hand the n-1/(n-1)' results to a second Python“, Vergleichen und
  Zusammenfassen dauern Sekunden statt Minuten, die Berichtswerte entsprechen denen von 8.10. (24.12.)
- [ ] **P4** 8.3.25: Der QDS-Zeitraum folgt immer den Freischaltungen und steht danach wieder wie vorher.
- [ ] **P13** 8.10.2: Die n-1-Berichtstabellen heißen jetzt `ScriptedNminusSummary`, `ScriptedNminusElement` und
  `ScriptedNminusHours`, das Feld der Fallübersicht `nminus_text` (Namen mit Ziffern fehlten früher in der
  Berichtsdatenbank). `.dct` neu laden, Seiten 02, 08 und 09 neu importieren und prüfen, ob alle Werte erscheinen.
- [ ] **P15** 8.10: Seite „n-1/(n-1)′ Study Times“: Stunden, Zahlen und Farben gegen das Lauflog prüfen, mit und ohne
  Vorauswahl.
- [ ] **P2** 8.3.23: Keine Warnungen mehr zu Freischaltungen, die in keinem Fall sind.
- [ ] **P3** 8.3.24: Die Kopie `OA_OWN_…` bleibt im Outage Management sichtbar, Status „Ignored“.
- [ ] **P5** 8.3.26: Nicht konvergierte Kontingenzen erscheinen als NOT_EVALUATED mit Anzahl und Namen.
- [ ] **P12** Laufzeit, Auswahl und Vergleich DC screening gegen Full AC. Erst nach B9. Full AC am IEEE39 (C3, 480
  Zeitpunkte): Rechnen 1,6 min (dazu 1,3 min gescheitertes Screening), Auswerten rund 10 min.
- [ ] **P6** „DC screening“ im Hauptskript: gelaufen und gescheitert (B9). Nach der Korrektur neu prüfen.

## Prüfen am IEEE39, 2. Weitere Läufe

- [ ] **P7** 8.4.0: „Flow estimate“ im Hauptskript: n-0-Lauf mit P/Q-Aufzeichnung je Fall, Zurückstellen der
      QDS-Einstellungen, DC-Modell am echten Netz.
- [ ] **P8** 8.4.1: n-0-Lauf für E. Schreibt PowerFactory in ein eigenes Ergebnisobjekt, werden die Messgrößen dort
      angelegt und der Lauf wiederholt. Vorher fiel „Flow estimate“ dann auf volle AC-Rechnung zurück. Nachweis: „Flow estimate“ in einem Study
      Case rechnen, in dem noch nie eine QDS lief.
- [ ] **P10** Wiederholung mit `forceStd = 1`, `iopt_init = 0`: am IEEE39 gelaufen (24.12.). Offen: dieselben
  Ergebnisse neu auswerten und das Testnetz rechnen.
- [ ] **P16** „Voltage limits“ abgewählt: im Log keine Spannungen in n-0 (24.12.). Offen: im Bericht prüfen, auch n-1.
- [ ] **P17** 8.10: „n-1 allein“ (ohne n-0/(n-0)′): Lauf ohne QDS, Vergleich gegen REF ohne Freischaltungen,
  Fallübersicht zeigt „NOT SIMULATED“.
- [ ] **P14** 24.12.: Beide Vergleichsskripte stellen den Zeitraum jetzt in gültiger Reihenfolge zurück; prüfen, ob die
  Meldung „End date must not be before beginning of the time period“ ausbleibt. `benchmark_n1.py` wiederholt den
  n-0-Lauf im Ergebnisobjekt von PowerFactory und bricht bei fehlenden Spalten ab.
- [ ] **P11** 8.6.0: Geführte Tour im Case-Manager: Start beim ersten Öffnen, „?“-Knopf, Skip und Escape, Lage der
      Boxen am echten Bildschirm. Nur offscreen geprüft.

## Am IEEE39 nicht oder nur teilweise prüfbar

P1 braucht für den Teil `ElmLneComp` ein Netz mit solchen Leitungen, P9 den Study Case 02 des Testnetzes.

- [ ] **P1** 8.3.22: Erkennung abgetrennter Kontingenzen (NOT_APPLICABLE), besonders bei Leitungen mit `ElmLneComp`.
- [ ] **P9** 24.12.: Vergleichsskript neu laufen lassen (Study Case 06 und IEEE39 erledigt, 02 offen; auf IEEE39
      griff die Wiederholung aus P8 und las 138 von 138 Spalten). Neu dazu Variante F. Geändert: n-0-Aufzeichnung wie P8,
      Werte aus nicht konvergierten Lastflüssen zählen nicht mehr, neue Variante D mit Zeitmessung.

## Bekannte Grenzen (kein Fehler, aber im Blick behalten)

- Abdeckung der Freischaltzeit unter 100 %, wenn ein Fenster zwischen zwei Zeitschritten beginnt: Der Schritt davor
  liegt noch ohne Freischaltung, die Zeit bis zum nächsten Schritt ist also wirklich nicht gerechnet. Kleinerer
  QDS-Zeitschritt hilft. (24.12.)
- IEEE39 (46 Ausfälle, Woche): DC screening und Flow estimate wählen jeden Fall aus. 8 Generatortrafos konvergieren in der Ausfallanalyse nie,
  wie im Testnetz (B6). (24.12.)
- DC screening und Flow estimate: ausgesiebte Ausfälle haben kein Ergebnis, ihre Spannungen werden nicht bewertet, und ein Ausfall, der
  in AC nicht konvergieren würde, aber harmlos aussieht, fällt nicht auf.
- DC screening und Flow estimate bringen auf dem Testnetz keinen Zeitgewinn: Weil je 24 Zeitschritte mit einer gemeinsamen Auswahl
  gerechnet werden, sind es 100 % der AC-Fälle (Woche: DC screening 60,4 s und Flow estimate 52,5 s gegen 47,5 s voll AC; zweiter Study
  Case 42,5 s und 33,8 s gegen 33,1 s). Auch je Stunde gewählt wären es noch rund 70 %. (24.12.)
- Study Case „02 Contingency Analysis“: PowerFactory schreibt auch für nicht konvergiert markierte Lastflüsse
  Auslastungen (bis 136 %). `main_qt.py` verwirft sie nach dem Flag. (24.12.)
- Testnetz: Ein Drittel der Ausfall-Lastflüsse konvergiert in der Ausfallanalyse nicht (Woche: 2862 von 8904),
  11 Ausfälle nie. Siehe B6.
- n-1-Ergebnisse werden Zelle für Zelle gelesen (langsam), siehe Stufe 4 in [aktuell.md](aktuell.md).
