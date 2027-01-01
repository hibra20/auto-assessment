# Bugfixes

Bekannte Fehler, ungeprüfte Korrekturen und Reste. Neue Befunde kommen hier dazu, mit Datum. Erledigtes wird gelöscht.

Stand 25.12.2026, Package 9.1.2. Geprüft wird am IEEE39. Das Archiv `main_qt.py` (8.15.0) behält die in 9.0.0 behobenen Fehler.

## Beobachtungen am IEEE39 (24.12., Lauf mit 8.10.2)

- REF und alle drei Fälle rechnen in der QDS durch (je 7 s). Spannungen waren abgewählt.
- Alle Netzvariationen beginnen 1970, ihre Stufen sind also immer wirksam (siehe B7).
- Der Zeitraum in ComStatsim hat `calcPeriod` 2, den das Skript nicht liest; es setzt ihn für den Lauf selbst.
- n-1: Der Ausfall G 01 konvergiert zu keinem Zeitpunkt; 8 Generatortrafos erst in der Wiederholung.
- Nach der QDS standen zwei Schalter anders als vorher (Warnung im Log, das Skript ändert keine Schalter).

## Offene Fehler

- [ ] **B36** Start hängt nach „Found 4 planned outage object(s).“, CPU bei 26 %, kein Fenster. Vermutete Ursache: Das
      Skript durchsuchte für Variationen und Ausbaustufen zweimal rekursiv das ganze Projekt, für Netze die ganzen
      Netzdaten. Geändert, in PowerFactory ungeprüft: Es sucht nur noch in den Ordnern und nennt jeden Schritt vorher im
      Log („Reading ...“). Hängt es weiter, zeigt die letzte Zeile die Stelle.
      `main_qt.py` hing laut Meldung ebenso und ist ab 8.15.1 gleich geändert. (30.12.)
- [ ] **B38** Die parallele QDS nutzte nur 2 statt 7 Prozesse. Vermutete Ursache: Package size in `ComStatsim` zu groß für den
      Zeitraum. Geändert, in PowerFactory ungeprüft: Das Skript senkt für den Lauf Package size (Zeitschritte/Prozesse) und
      Minimum points in time (unter die Zeitschritte), wenn sie zu groß sind, und stellt sie zurück; die Prozesszahl wählt
      PowerFactory. Die Attribute sucht es über ihre Beschriftung. Zu prüfen: Nach „Parallel computation: PowerFactory
      reports ...“ steht für beide „set to ... (it was ...)“ oder „stays at ...“, nicht „Not found“. (30.12.)
- [ ] **B44** Fünf Korrekturen an n-0/(n-0)′ und n-1/(n-1)′, nur mit Ersatzobjekten getestet, in PowerFactory ungeprüft. Zu prüfen:
      1. Fall mit zwei zeitversetzten Freischaltungen: Das zuerst abgeschaltete Betriebsmittel wird während der zweiten
      bewertet, am Schritt seines Fensterendes entsteht kein Befund (siehe B1).
      2. Flow estimate mit Grid-Filter: Der gewählte Zeitpunkt nennt ein Betriebsmittel aus dem Filter.
      3. Full AC: `iopt_Linear` lässt sich auf 0 setzen.
      4. DC screening mit überlastetem Grundfall: Aussage „INCOMPLETE“; wie viele Läufe durch das Senken der Grenze
      dazukommen.
      5. „Not assessed“ nennt nicht konvergierte Ausfälle als solche. (01.01.2027)
- [ ] **B45** Dashboard: Seit Datenbanklayout 28 meldete der Fallmanager bei jeder vorhandenen Datenbank „ModuleNotFoundError:
      No module named 'app'“; der Export selbst war nicht betroffen. Behoben im Repo `grid-analysis-dashboard`
      (`powerfactory/export_results.py`), mit Test in einem Python ohne `backend` im Suchpfad. In PowerFactory zu prüfen:
      Schritt 3, unter „Database“ eine vorhandene Datei wählen; darunter steht die Zahl ihrer Studien. (01.01.2027)
- [ ] **B46** Mit Ersatzobjekten bzw. lokaler Engine geprüft, in PowerFactory ungeprüft. Zu prüfen:
      1. PDF-Kopfzeile: `.dct` und die Seiten 01 bis 12 neu laden (oder die `.mrt` aus `ui/pack_report.py`). Studie, Netz und
      Lauf stehen auf jeder Seite.
      2. Lauf nur mit n-1, Full AC, mit einer Ausbaustufe im Zeitraum: Ein noch nicht vorhandenes Betriebsmittel steht
      nicht mehr als NOT_EVALUATED da.
      3. Lange Auswertung: Alle 30 s erscheint „Still comparing ...“ im Ausgabefenster.
      4. Lehnt PowerFactory ein Betriebsmittel als Kontingenz ab, nimmt der nächste Lauf dieselbe Ausfallanalyse wieder.
      5. Speicherwarnung vor n-1: Der Ansatz von 80 Byte je Wert stammt aus einem nachgebauten Lauf; an einem großen Fall
      nachmessen. (01.01.2027)
- [ ] **B40** Case-Manager öffnet langsamer als früher. Ursache in PowerFactory nicht gemessen; das Fenster selbst braucht unter
      1 s. Geändert: Variationen und Stufen in einem Durchgang statt zwei, Netze nicht mehr in den Ordnern der Variationen und
      Diagramme gesucht, n-1-Ausfälle erst auf „Count now“ gezählt. Zu prüfen: Logzeile „Read ... planned outage(s) in ...“
      nennt die Sekunden je Schritt. (30.12.)
- [ ] **B41** HTML-Bericht: Grid „Xy“ zeigte auch „Xys“, und nicht jede Tabelle ließ sich nach Grid filtern. Geändert, im
      Beispielbericht geprüft; an einem echten Bericht ansehen, ob „(no grid known)“ selten bleibt. (30.12.)
- [ ] **B43** Fester Ordner `C:\LocalData\Outage-Assessments` in Startskript, Berichtsordner und `compare_versions.py`
  ersetzt: angegebener Ordner, sonst die vorhandene Installation, sonst `Outage-Assessments` im Benutzerordner. Zu prüfen auf
  dem PowerFactory-Rechner: Start aus dem vorhandenen `source`-Ordner aktualisiert dort und legt nichts Neues an; der
  HTML-Bericht landet weiter daneben. (30.12.)
- [ ] **B42** Export in das Dashboard, in PowerFactory ungeprüft. Behoben dabei: Warnungen aus dem Export fehlten bei normaler
  Log-Stufe. Zu prüfen: Haken setzen, rechnen, am Ende steht im Log der Pfad der Datenbank; ein Fehler dort ist nur eine
  Warnung. (30.12.)

- [ ] **B39** Case-Manager zeigte Variationen ohne ihre Ordner: Nur `IntPrjfolder` zählte. Geändert: jede Ordnerart
      unter dem Variationsordner. In PowerFactory ansehen. (30.12.)
- [ ] **B37** Seit 30.12. läuft alles in PowerFactory (`EXTERNAL_PROCESSES = False`, auch `main_qt.py` 8.15.2), dort ungeprüft: einen Lauf mit n-1
      und HTML-Bericht rechnen, Laufzeit mit `True` vergleichen. (30.12.)
- [ ] **B35** n-1 ohne Ergebnis galt als gelungen: PowerFactory meldet „The contingency analysis failed for the following
      study time“, liefert aber keinen Fehlercode; mit DC screening und paralleler Rechnung fehlten alle Werte, ohne sie
      zweimal beim (n-1)' von C2 und C3. Korrigiert, in PowerFactory ungeprüft: Das Package liest die Fehler aus dem
      Ausgabefenster und sucht Zeitpunkte ohne Ergebnis, wiederholt ein DC screening mit höherer Grenze oder in Full AC
      und beendet den Lauf mit INCOMPLETE, wenn etwas fehlt. Zu prüfen: ob `GetOutputWindow().GetContent()` in
      PowerFactory 2026 die Fehler liefert (dann steht der Text der Meldung in der Warnung) und welcher Grund bei C2 und
      C3 dahintersteckt. (28.12.)
- [ ] **B34** n-1-Lesen über ganze Spalten: Am IEEE39 mit Full AC (144 Zeitpunkte, 874 800 Vergleiche) gleiche Zahlen wie
      8.15.0 ganz in PowerFactory, bis auf FAILED (B1). Lesen 61 statt 93 s. Zusammenfügen (18 statt 11 s) und Beschreiben
      (4,8 statt 0,1 s) waren langsamer, weil ein nicht konvergierter Ausfall die Spalten wieder in Einzelwerte
      auflöste; korrigiert, in PowerFactory ungeprüft. 1,8 Mio. Zellen ohne Wert werden weiter einzeln mit
      `GetValue` abgefragt. (28.12.)
- [ ] **B33** HTML-Bericht: `html_report/launch.py` schreibt die Übergabedatei mit `json.dump` in PowerFactory, das
      nutzt den reinen Python-Encoder. Im Benchmark brauchte dieser Weg für 135 MB 83 s, der Aufbau direkt in
      PowerFactory 5,1 s; wie viel davon das Schreiben ist, ist ungemessen. Seit 30.12. schreibt es mit `json.dumps`;
      in PowerFactory nachmessen. (27.12.)
- [ ] **B31** Cancel im Fallmanager: PowerFactory erzeugt den Bericht trotzdem, obwohl das Skript mit `SystemExit(1)`
      endet (gemeldet 27.12.). Mit `powerfactory_tests/probe_report_cancel.py` messen, welches Ende die Erzeugung
      stoppt; danach den Abbruch so bauen. Dokumentiert ist es nirgends Öffentliches. (27.12.)
- [ ] **H5** Abdeckung, in PowerFactory ungeprüft: Einen Fall mit DC screening und einen mit Flow estimate rechnen.
      „Not applicable“ muss der Summe der Freischaltstunden je Betriebsmittel entsprechen (plus abgetrennte), im
      Register und in „Coverage“ gleich. „Balance of the n-1 reference“ muss je Zeile aufgehen. (26.12.)
- [ ] **H6** Kennzahlen und Netzzustandsmatrix, in PowerFactory ungeprüft: Die Zahlen der Matrix müssen zu den
      Befundlisten des Falls passen. (26.12.)
- [ ] **H9** Engpass je Freischaltzustand und Referenzqualität (9.3.8), in PowerFactory ungeprüft: Für einen Zustand
      Betriebsmittel, Ausfall, Zeitpunkt und Wert in PowerFactory nachrechnen. Die n-1-Referenzzeile darf keine Lücke
      nennen, die nur ein Planungsfall hat. (26.12.)
- [ ] **H10** Das ausgefallene Betriebsmittel selbst zählt nach seinem eigenen Ausfall als „innerhalb der
      Aufzeichnungsgrenzen“ (OK), die Matrix nennt es „not applicable“. Prüfen, ob die Kontingenzanalyse dafür eine
      Zelle schreibt, dann eine Zählweise festlegen. (26.12.)
- [ ] **H11** Eine fehlende Ergebniszeile ohne bekannten Grund heißt weiter FAILED (Ursache: „contingency without a
      result row“). Der HTML-Bericht sagt das jetzt dazu; ob der Status umbenannt werden soll, ist offen. (26.12.)
- [ ] **H7** Zahlen der Flow-estimate-Schätzung im Ablaufbild, in PowerFactory ungeprüft: Im selben Lauf den gewählten
      Studienzeitpunkt öffnen. P nach Ausfall muss P_k + LODF × P_j sein, die Zeilen nach geschätzter Auslastung
      absteigend, und „Found in AC“ zu den Befunden passen. `worked_estimate` lief lokal nicht, weil numpy fehlt. (26.12.)
- [ ] **H8** DC time series (9.3.7), in PowerFactory ungeprüft: Einen kleinen Fall rechnen. Es darf kein n-1-Lastfluss
      starten, ComStatsim muss danach wie vorher eingestellt sein, und die Bibliothek muss numpy finden. Die Werte eines
      Betriebsmittels mit einem Full-AC-Lauf desselben Falls vergleichen und die Laufzeit für eine Woche und ein Jahr
      messen. Das Rechenmodul ist lokal mit numpy an drei parallelen Leitungen geprüft. (26.12.)
- [ ] **B30** Variationen ignorieren, in PowerFactory ungeprüft: Mit abgewählter Variation einen Lauf mit n-1 und Flow
      estimate rechnen. Das Log nennt sie „ignored in the topology“, für ihr Datum wird kein Studienzeitpunkt
      eingestellt, und die Variation bleibt aktiv. Liegt ein Betriebsmittel erst durch sie im Netz, hat es keinen
      eigenen Ausfall. (25.12.)
- [ ] **B27** Grenzwerte nach einem Ausfall: PowerFactorys Post-Fault-Spannungsgrenzen werden nicht gelesen, n-1/(n-1)′
      nutzen das Band von n-0. Bei der Auslastung ist ungeprüft, ob die 100 % sich auf das Post-Fault-Rating beziehen.
      Beides steht so im HTML-Bericht. Klären, ob eigene Werte gebraucht werden. (25.12.)
- [ ] **B26** Einrichtung durch das Startskript, in PowerFactory und unter Windows ungeprüft: Azure-Adresse in
      `REPOSITORY_URL` eintragen, auf einem Rechner ohne `OutageAssessment\source` starten. Einmal mit Flow estimate,
      während die venv noch installiert. (25.12.)
- [ ] **B20** 9.0.0, Rückstellung in PowerFactory ungeprüft. Zuerst: Liefert `Delete()` bei Erfolg 0 oder None? Sonst endet
      jeder Lauf mit „could not fully restore“. Dann: kommt der Break-Knopf als `KeyboardInterrupt` an, und bindet
      PowerFactory bei leerem `ComStatsim.results` selbst ein Objekt? (25.12.)
- [ ] **B21** 9.0.0, Bewertung in PowerFactory ungeprüft: Liefern abgetrennte Leitungen dort keinen Wert (dann werden mehr
      Fälle gelb)? Rechnet eine Kontingenz genau zum Fensterende? Beginnt der zweite Fall beim DC screening mit seiner
      eigenen Grenze? (25.12.)
- [ ] **B22** Laufzeit 9.0.0 messen: Vergleich neben dem Lesen (IEEE39 vorher rund 12 s Wartezeit), Tabellenprüfung (vorher
      39 s). Danach entscheiden, ob auch „gelesene Ergebnisse zusammenfügen“ (32 s) in den zweiten Prozess soll. (25.12.)
- [ ] **B23** Später zu entscheiden (am 25.12. offen gelassen): Eine Leitung, an deren einem Ende durch die
      Freischaltungen nur noch Verbraucher hängen, gilt als vom Netz abgetrennt (`_dead_end`). So lassen: Ihr Ausfall wird
      in (n-1)′ nicht gerechnet, der Bericht nennt ihn „nicht anwendbar“. Dass die Verbraucher dabei ihre Versorgung
      verlieren, steht dann nirgends. Ändern: Der Ausfall wird gerechnet wie jeder andere; mehr Lastflüsse, mögliche neue
      Befunde und Knoten ohne Spannung. Bis zur Entscheidung bleibt es, wie es ist. (25.12.)
- [ ] **B25** 9.1.0, in PowerFactory und unter Windows ungeprüft: Studienname eintragen, rechnen. Die Ergebnisobjekte
      heißen `OA_<Lauf>_<Studie>_<Fall>`, die Beschreibung nennt den vollen Namen, „Re-evaluate the kept run“ findet
      sie. HTML ohne Ordner: Datei auf dem Desktop (auch wenn OneDrive ihn verschoben hat); mit Ordner: dort. (25.12.)
- [ ] **B18** HTML-Bericht (Schritt 3, *Interactive HTML report*), unter Windows und in PowerFactory ungeprüft. Einmal mit
      beiden Haken rechnen: Das Log nennt die HTML-Datei, `report_env` entsteht neben dem Package, der Browser öffnet die
      Datei, es erscheint kein Konsolenfenster, PowerFactory wartet nicht. Danach PowerFactory während des Schreibens
      schließen: Der Bericht muss trotzdem fertig werden. Fehlt er, die `.log`-Datei daneben ansehen. (25.12.)
- [ ] **B19** `main_qt.py` (Archiv): `case_order` zählt je Tabelle verschieden, wenn ein Fall nicht gerechnet wird oder keine
      Verletzung hat. Im Package behoben, das Archiv bleibt so. Das PDF druckt die Nummer nicht. (25.12.)
- [ ] **B8** REF bricht in `qds.Execute()` ab („method call failed“, 8.8.1); Warnung davor: `ComStatsim.results` war
      leer. Am IEEE39 mit 8.10.2 nicht aufgetreten. Wo er auftrat: `probe_qds_execute.py` ausführen. (24.12.)
- [x] **B13** (26.12. überholt: Flow estimate rechnet je Topologie nur die schlimmste Stunde mit allen Ausfällen, siehe F1–F4. `benchmark_n1_variants.py`, 25.12.: Ursache ist, dass in jeder Stunde schon in n-0 ein Betriebsmittel
      ab 90 % belastet ist; dann ist jeder Ausfall ausgewählt. Variante F (nur bei Anstieg) rechnet 61 % und übersieht
      einen Fall (100,6 %). Variante C (je Ausfall die schlimmsten Stunden) rechnet 1 % in AC, übersieht keinen, 2,6 s
      statt 10 s je Woche, liefert aber nur die Höchstwerte und nicht alle Stunden. Zu entscheiden.) Flow estimate wählt am IEEE39 alles aus (Lauf mit 8.11.2: C1 3450, C2 4200, C3 36000 Paare, jeweils
      100 %). Kosten: 25 s Vorauswahl, dazu werden die Sweeps in 24er-Stücke geteilt (104 Ausfallanalysen). Vorschlag:
      Wird alles ausgewählt, ohne Stückelung voll AC rechnen. Laufzeit 10:20 min. (24.12.)
- [ ] **B14** (`benchmark_n1.py`, 26.12.: P-DC endete mit „Execute returned 1“, weil der Benchmark `maxLoadAbs`
      anders als das Tool nicht angehoben hat. Behoben und am 26.12. am IEEE39 bestätigt:
      auf 103 % angehoben, Woche alle 4872 Verletzungen gefunden, 6048 von 7896 Fällen in AC, aber 13,3 s statt
      10,4 s voll AC. P-ACL (`screeningMeth = 1`) wählt alle 7896 Fälle
      und braucht 9,8 s statt 9,9 s voll AC: kein Gewinn, keine Verletzung übersehen.) (`probe_screening_results.py`, 25.12.: DC screening scheitert, solange der DC-Grundfall `maxLoadAbs`
      erreicht, hier 101,9 %; mit 120 rechnet es 35 von 46 Ausfällen in AC, und in der ausgegebenen Stunde hat keiner
      der 11 übrigen in Full AC 100 % oder mehr. Offen: ein Lauf über den ganzen Zeitraum.) 8.12.0, in PowerFactory ungeprüft: „DC screening“ ist jetzt das Screening von PowerFactory
      (`iopt_Linear = 3`). Prüfen am IEEE39: Warnungen im Log, `maxLoadAbs` wird auf 103 % angehoben, danach dieselben
      Zahlen NEW und WORSENED wie bei Full AC (eine Abweichung ist ein übersehener Fall), Laufzeit. Grenze: Eine
      Verletzung unter der angehobenen Grenze, die sich um weniger als `stepLoad` = 5 ändert, wird nicht gerechnet.
      (24.12.)
- [ ] **B15** 8.13.0, in PowerFactory ungeprüft: „n-1 only where (n-1)' is critical“ (Vorgabe aus). Am IEEE39
      einmal mit und einmal ohne Haken rechnen (Full AC): NEW, WORSENED, PRE_EXISTING und IMPROVED müssen gleich
      sein, kein FAILED; Laufzeit vergleichen. n-1 läuft weiter in Stücken zu `N1_SCREEN_CHUNK` = 24 Zeitschritten
      (fester Wert im Code, nicht gemessen): Sind je Stück viele Ausfälle kritisch, spart der Haken wenig. (24.12.)
- [ ] **B16** (25.12., PowerFactory 2026 SP3: parallel ist am IEEE39 langsamer, 168 h 14,7 s statt 5,1 s, Ausfälle
      parallel 55 s; Werte gleich bis auf 552 Zellen, die nicht als Zahl abweichen. Ausgeschaltet lassen.) 8.14.0, „Parallel computation of the n-1 time sweep“ (Vorgabe aus). Probe am IEEE39 (24.12., 7
      Prozesse): langsamer, 24 h 7,4 s statt 0,8 s, 168 h 14,9 s statt 5,1 s, Auslastungen gleich. In PowerFactory noch
      ungeprüft: ein Jahr, Lauf mit Freischaltungen ((n-1)′: kommen die vorübergehend gesetzten „Ignored“ und „Not
      analysed“ in den Prozessen an?), Spannungen und Konvergenzflags. Mit und ohne Haken rechnen, Zahlen müssen
      gleich sein. (24.12.)
- [ ] **B17** 8.15.0, in PowerFactory ungeprüft: (n-1)′ ohne n-1. Am IEEE39 einmal nur (n-1)′ und einmal n-1 mit
      (n-1)′ rechnen (gleiches Verfahren): Jede Verletzung mit Status NEW, WORSENED, PRE_EXISTING oder IMPROVED im
      zweiten Lauf muss im ersten als EXCEEDED mit demselben Wert stehen, kein FAILED für die vom Fall abgeschalteten
      Betriebsmittel. Dazu das PDF ansehen: Spalten „n-1“ zeigen „n-1 not calculated“ bzw. „-“. (24.12.)
- [ ] **B11** Laufzeit am IEEE39 mit 8.11.2 ohne Spannungen 12:35 min: n-1 lesen 3:31, DC screening 2:51,
      Ausfallanalyse 1:22, Bericht übergeben 0:58, Beschreibungstext 0:57, Tabellen prüfen 0:39, n-1 zusammenfügen
      0:32, Nichtkonvergenz suchen 0:31, QDS 0:27, Tabellen aufbauen 0:14, n-1-Filter 0:11. 8.11.3 kürzt Screening,
      Beschreibungstext und Filter; Lauf in PowerFactory messen. (24.12.)
- [ ] **B7** (am 25.12. bestätigt: die berechnungsrelevanten Betriebsmittel folgen dem Studienzeitpunkt, IEEE39 mit
      datierten Stufen 75 vor und 94 nach allen Stufen, Studienzeitpunkt zurückgestellt; offen sind QDS und n-1 im
      Lauf.) Netzvariationen: seit 9.3.0 werden Stufen im Berichtszeitraum berücksichtigt (Ausfallliste über alle
      Netzzustände, Flussschätzung je Zustand, Nennung im Bericht). **In PowerFactory ungeprüft.** IEEE39 hat alle Stufen
      auf 1970, dort ändert sich nichts. Prüfen: in einer Projektkopie eine Stufe mit neuer Leitung in den Zeitraum
      datieren, dann `probe_network_variations.py` und einen Lauf ausführen. Zu sehen sein muss: (1) Protokoll
      „Network variations: … network state(s)“ und ein Ausfall für die neue Leitung, (2) ihre Auslastung in der QDS erst
      ab dem Stufendatum, (3) in n-1 vor dem Datum kein Ergebnis für sie und keine Fehlermeldung, (4) danach steht der
      Studienzeitpunkt wieder wie vorher. (25.12.)
- [ ] **B29** (25.12.: Schalterstellungen sind je QDS-Schritt aufzeichenbar, `StaSwitch e:on_off`. Geschaltet hat im
      Zeitraum nichts, weil „Planned Outages“ in ComStatsim aus war; dass ein Schaltvorgang sichtbar wird, ist also
      noch nicht gezeigt.) Netzänderungen durch Characteristics, Skripte oder Events werden nicht erkannt (weder Topologie-Buchstabe
      noch Flussschätzung). Messen mit `powerfactory_tests/inspect_qds_topology.py`, ob sich Schalterstellungen je
      QDS-Schritt lesen lassen. (25.12.)
- [ ] **B1** PowerFactory schaltet am Ende einer Freischaltung erst einen Zeitschritt später zu. Geändert, in PowerFactory
      ungeprüft: In n-1 gilt der Ausfall dieses Betriebsmittels an diesem Schritt als NOT_APPLICABLE statt FAILED (am IEEE39
      zuletzt 81 Werte in Fall 1 und 162 in Fall 2). In n-0 steht dafür ein Hinweis statt der Warnung; der Schritt wird
      weiter mitbewertet. (01.01.2027)
- [ ] **B6** (`probe_convergence.py`, 25.12., IEEE39: allein `iopt_init = 0` lässt alle 46 Ausfälle konvergieren, mit
      denselben Werten wie der Lastfluss. Das Skript setzt es erst in der Wiederholung. Testnetz noch offen.) 8.5.0: Vier Ausfälle des Testnetzes (NE_Trf_G1, NE_Trf_G7, SE_Trf_G1, SW_Trf_G7) liefern mit diesen
      Einstellungen bis zu 37,2 Punkte andere Werte als der Lastfluss. Welche Lösung stimmt, ist offen. Auch mit den
      Standardeinstellungen weichen konvergierte Ausfälle um bis zu 5,2 Punkte ab. (24.12.)

## Prüfen am IEEE39, 1. Grundlauf mit DC screening

Grundlauf mit 8.10.2 am 24.12. durchgelaufen, Bericht veröffentlicht (47 Tabellen). Offen sind die Punkte unten.

Ein Lauf mit n-0 und n-1 und Freischaltungen deckt diese Punkte zusammen ab.

- [ ] **P4** 8.3.25: Der QDS-Zeitraum folgt immer den Freischaltungen und steht danach wieder wie vorher.
- [ ] **P13** 8.10.2: Die n-1-Berichtstabellen heißen jetzt `ScriptedNminusSummary`, `ScriptedNminusElement` und
  `ScriptedNminusHours`, das Feld der Fallübersicht `nminus_text` (Namen mit Ziffern fehlten früher in der
  Berichtsdatenbank). `.dct` neu laden, Seiten 02, 08 und 09 neu importieren und prüfen, ob alle Werte erscheinen.
- [ ] **P15** 8.10: Seite „n-1/(n-1)′ Study Times“: Stunden, Zahlen und Farben gegen das Lauflog prüfen, mit und ohne
  Vorauswahl.
- [ ] **P2** 8.3.23: Keine Warnungen mehr zu Freischaltungen, die in keinem Fall sind.
- [ ] **P3** 8.3.24: Die Kopie `OA_OWN_…` bleibt im Outage Management sichtbar, Status „Ignored“.
- [ ] **P5** 8.3.26: Nicht konvergierte Kontingenzen erscheinen als NOT_EVALUATED mit Anzahl und Namen.
- [ ] **P12** Laufzeit, Auswahl und Vergleich DC screening gegen Full AC (siehe B14). Full AC am IEEE39 (C3, 480
  Zeitpunkte): Rechnen 1,6 min (dazu 1,3 min gescheitertes Screening), Auswerten rund 10 min.
- [ ] **P6** „DC screening“ im Hauptskript: seit 8.12.0 das Screening von PowerFactory (B14).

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

## Flow estimate mit schlimmster Stunde je Topologie (26.12.), in PowerFactory ungeprüft

- [ ] **F1** Lauf mit Flow estimate: je Topologie ein kurzer Ausfalllauf über genau eine Stunde (`calcPeriod 4`, Ende =
      Beginn + Schritt). Nimmt PowerFactory das an, und stehen alle Ausfälle im Ergebnis?
- [ ] **F2** Ein Ausfall, der in der gewählten Stunde nicht konvergiert: Wird er an der nächstschlimmeren gerechnet, und
      liegen die Ergebnisse als `OA_…_N1_2`, `…_N1P_2` (Wiederholung `…R`) im Studienfall?
- [ ] **F3** „Re-evaluate“ eines solchen Laufs: gleiche Abdeckung wie beim Rechnen, keine Meldung über fehlende
      Zeitpunkte.
- [ ] **F4** Laufzeit gegen Full AC messen. Die Zahlen unter „Bekannte Grenzen“ gelten für die frühere Auswahl
      (Ausfälle nahe der Grenze je 24 Zeitschritte) und nicht für diese.

## Angaben im HTML-Bericht (26.12.), in PowerFactory ungeprüft

- [ ] **H1** „Assessment basis“: Steht bei „PowerFactory version“ eine Version? Gelesen wird `powerfactory.__version__`;
      liefert das Modul keine, steht dort „not determined“.
- [ ] **H2** Ebenda: Netzinseln, nicht versorgte Last, Regelungen und Lastabwurf stehen auf „not determined“, weil das
      Skript die Einstellungen der Ausfallanalyse nicht liest. Ebenso die Art des Ratings.
- [ ] **H3** DC screening: Spalte „Selected by the DC screening“ im Ausfallregister gegen das Ausgabefenster prüfen
      (Anzahl gerechneter Ausfälle je Seite).
- [ ] **H4** Freischaltzustände eines echten Laufs: höchste Auslastungen, Spannungen und Betriebsmittel je Zustand
      stichprobenweise gegen die Ergebnisobjekte prüfen.

## Unlesbarer Einzelwert je Ausfall (26.12.), in PowerFactory ungeprüft

- [ ] Ausfälle, die Netzteile trennen: Wie viele stehen jetzt als „incomplete“ im Contingency register, und sind die
  „?“-Zellen der Matrix wirklich Betriebsmittel ohne Wert? Vorher galten sie als geprüft. Sind es fast alle
  trennenden Ausfälle, braucht „abgeschaltet durch den Ausfall selbst“ eine eigene Kennzeichnung.

## Bekannte Grenzen (kein Fehler, aber im Blick behalten)

- Die neuen Angaben (Freischaltzustände, Zähler je Dauer, Bewertungsgrundlage, Zusammenfassung) stehen nur im
  HTML-Bericht; das PDF bleibt unverändert, bis die Pages sie bekommen. (26.12.)
- Ein Betriebsmittel ohne Referenzwert heißt NOT COMPARABLE (entschieden am 26.12.). Es zählt nicht als neu und nicht
  in die Stunden mit verursachten Verletzungen, auch wenn erst die Freischaltung es einschaltet; der Fall steht dann
  auf INCOMPLETE COVERAGE und „LIMIT VIOLATED“, nicht auf OVERLOAD.
- DC screening wählt PowerFactory je Seite getrennt aus; eine gemeinsame Auswahl gibt es nicht. (26.12.)

- Abdeckung der Freischaltzeit unter 100 %, wenn ein Fenster zwischen zwei Zeitschritten beginnt: Der Schritt davor
  liegt noch ohne Freischaltung, die Zeit bis zum nächsten Schritt ist also wirklich nicht gerechnet. Kleinerer
  QDS-Zeitschritt hilft. (24.12.)
- IEEE39 (46 Ausfälle, Woche): Das frühere eigene DC screening (bis 8.11.3) und Flow estimate wählten jeden Fall aus. 8 Generatortrafos konvergieren in der Ausfallanalyse nie,
  wie im Testnetz (B6). (24.12.)
- DC screening und Flow estimate: ausgesiebte Ausfälle haben kein Ergebnis, ihre Spannungen werden nicht bewertet, und ein Ausfall, der
  in AC nicht konvergieren würde, aber harmlos aussieht, fällt nicht auf.
- Das frühere eigene DC screening (bis 8.11.3) und Flow estimate bringen auf dem Testnetz keinen Zeitgewinn: Weil je 24 Zeitschritte mit einer gemeinsamen Auswahl
  gerechnet werden, sind es 100 % der AC-Fälle (Woche: DC screening 60,4 s und Flow estimate 52,5 s gegen 47,5 s voll AC; zweiter Study
  Case 42,5 s und 33,8 s gegen 33,1 s). Auch je Stunde gewählt wären es noch rund 70 %. (24.12.)
- Study Case „02 Contingency Analysis“: PowerFactory schreibt auch für nicht konvergiert markierte Lastflüsse
  Auslastungen (bis 136 %). `main_qt.py` verwirft sie nach dem Flag. (24.12.)
- Testnetz: Ein Drittel der Ausfall-Lastflüsse konvergiert in der Ausfallanalyse nicht (Woche: 2862 von 8904),
  11 Ausfälle nie. Siehe B6.
- n-1-Ergebnisse werden Zelle für Zelle gelesen (langsam), siehe Stufe 4 in [aktuell.md](aktuell.md).
