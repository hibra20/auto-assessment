# Bugfixes

Bekannte Fehler, ungeprüfte Korrekturen und Reste. Neue Befunde kommen hier dazu, mit Datum. Erledigtes wird gelöscht.

Stand 24.12.2026, `main_qt.py` 8.6.2.

## Offene Fehler

- [ ] **B1** n-1: Ein Zeitschritt außerhalb des Freischaltfensters weicht von REF ab, obwohl beide dort dasselbe Netz
      haben sollten. Ursache unbekannt. (23.12.)
- [ ] **B2** Abdeckung der Freischaltzeit 98,8 % statt 100 %, weil Fensterbeginn und Zeitraster nicht zusammenfallen.
      (23.12.)
- [ ] **B3** Ohne n-0-Referenz erkennt n-1 ein Betriebsmittel, das zu einem Zeitpunkt nicht in Betrieb ist, nicht: Es
      erscheint als NOT_EVALUATED statt ohne Befund. (24.12.)
- [ ] **B5** Beim Setzen des QDS-Zeitraums meldet PowerFactory einmal „End date must not be before beginning of the
      time period“ (Vergleichsskript, Tageslauf). Zurücklesen und Ergebnisse stimmten. Welcher Schreibvorgang die
      Meldung auslöst und ob `main_qt.py` sie auch zeigt, ist offen. (24.12.)
## In PowerFactory noch nicht geprüft

- [ ] **P13** 8.10.2: Die n-1-Berichtstabellen heißen jetzt `ScriptedNminusSummary`, `ScriptedNminusElement` und
  `ScriptedNminusHours`, das Feld der Fallübersicht `nminus_text` (Namen mit Ziffern fehlten früher in der
  Berichtsdatenbank). `.dct` neu laden, Seiten 02, 08 und 09 neu importieren und prüfen, ob alle Werte erscheinen.
- [ ] **P12** 8.6.1: Vorgabe für n-1 ist jetzt „DC screening“ (vorher Full AC). In PowerFactory messen: Laufzeit, Auswahl
  und Vergleich mit Full AC. Scheitert das Screening, rechnet das Skript Full AC (bei großen Netzen sehr lang).
- [ ] **P11** 8.6.0: Geführte Tour im Case-Manager: Start beim ersten Öffnen, „?“-Knopf, Skip und Escape, Lage der
      Boxen am echten Bildschirm. Nur offscreen geprüft.
- [ ] **P10** 8.5.0: Nicht konvergierte Ausfälle werden mit `forceStd = 1`, `iopt_init = 0` wiederholt
      (`…_N1R`, `…_N1PR`). Nachweis: Testnetz und IEEE39 rechnen, Logzeile „calculated with other start values“,
      danach dieselben Ergebnisse neu auswerten.
- [ ] **B6** 8.5.0: Vier Ausfälle des Testnetzes (NE_Trf_G1, NE_Trf_G7, SE_Trf_G1, SW_Trf_G7) liefern mit diesen
      Einstellungen bis zu 37,2 Punkte andere Werte als der Lastfluss. Welche Lösung stimmt, ist offen. Auch mit den
      Standardeinstellungen weichen konvergierte Ausfälle um bis zu 5,2 Punkte ab. (24.12.)
- [ ] **P1** 8.3.22: Erkennung abgetrennter Kontingenzen (NOT_APPLICABLE), besonders bei Leitungen mit `ElmLneComp`.
- [ ] **P2** 8.3.23: Keine Warnungen mehr zu Freischaltungen, die in keinem Fall sind.
- [ ] **P3** 8.3.24: Die Kopie `OA_OWN_…` bleibt im Outage Management sichtbar, Status „Ignored“.
- [ ] **P4** 8.3.25: Der QDS-Zeitraum folgt immer den Freischaltungen und steht danach wieder wie vorher.
- [ ] **P5** 8.3.26: Nicht konvergierte Kontingenzen erscheinen als NOT_EVALUATED mit Anzahl und Namen.
- [ ] **P6** 8.4.0: „DC screening“ im Hauptskript. Im Vergleichsskript lieferte der DC-Lauf in beiden Study Cases
      Werte (24.12.); im Hauptskript noch nicht gelaufen. Ob nicht konvergierte DC-Zeilen ein Flag haben, ist offen.
- [ ] **P7** 8.4.0: „Flow estimate“ im Hauptskript: n-0-Lauf mit P/Q-Aufzeichnung je Fall, Zurückstellen der
      QDS-Einstellungen, DC-Modell am echten Netz.
- [ ] **P8** 8.4.1: n-0-Lauf für E. Schreibt PowerFactory in ein eigenes Ergebnisobjekt, werden die Messgrößen dort
      angelegt und der Lauf wiederholt. Vorher fiel „Flow estimate“ dann auf volle AC-Rechnung zurück. Nachweis: „Flow estimate“ in einem Study
      Case rechnen, in dem noch nie eine QDS lief.
- [ ] **P9** 24.12.: Vergleichsskript neu laufen lassen (Study Case 06 und IEEE39 erledigt, 02 offen; auf IEEE39
      griff die Wiederholung aus P8 und las 138 von 138 Spalten). Neu dazu Variante F. Geändert: n-0-Aufzeichnung wie P8,
      Werte aus nicht konvergierten Lastflüssen zählen nicht mehr, neue Variante D mit Zeitmessung.

## Reste und Aufräumen

- [ ] **R1** `PLAN_NOT_SIMULATED` und die Texte „simulated period“ stammen aus der entfernten Einstellung „QDS period“.
- [ ] **R2** `docs/n-1-p-ansatz.html` ist durch `docs/n-1-rangfolge-vorgehen.html` überholt.
- [ ] **R3** `powerfactory_tests/benchmark_n1.py` liest die n-0-Flüsse noch ohne die Wiederholung aus P8 und rechnet
      bei fehlenden Spalten mit Nullen weiter.

## Bekannte Grenzen (kein Fehler, aber im Blick behalten)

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

## Offen 24.12.2026: REF bricht in qds.Execute() ab ("method call failed", 8.8.1)

Warnung davor: ComStatsim.results war leer. Ursache unbekannt; `todos/probe_qds_execute.py` in PowerFactory
ausführen und das ganze Ausgabefenster auswerten.
