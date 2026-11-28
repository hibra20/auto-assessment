# Outage Assessment in PowerFactory einrichten

Für PowerFactory 2026. Englisch: [../INSTALLATION.md](../INSTALLATION.md). Ein Release-Paket
(`ui/build_release.py`) enthält jede hier genannte Datei; `release-manifest.json` nennt die Versionen und ob das
Release in PowerFactory geprüft ist.

## 1. Skript

1. Im Projekt ein `IntReport` anlegen (zum Beispiel „Outage Assessment“).
2. Darunter ein `ComPython` anlegen und das vollständige `main.py` einfügen. Für den Fallmanager in PyQt
   stattdessen `main_qt.py`; dann muss PyQt6 oder PyQt5 in der Python-Umgebung von PowerFactory installiert sein.
3. Sonst wird nichts installiert: Das Skript braucht nur die Python-Standardbibliothek und das PowerFactory-Modul.

## 2. Berichtsvorlage MASTER_GRIDLENS

1. Den Designer des `IntReport` öffnen.
2. Das Dictionary `designer-pages/MASTER_GRIDLENS/MASTER_GRIDLENS.dct` öffnen.
3. Jede `.pg` des Ordners mit *Open Page* in Dateireihenfolge öffnen (`00_Cover.pg` bis `24_Registermethod.pg`).
4. Berichtskultur en-US und die Berichtseigenschaft **NumberOfPass** auf **DoublePass** setzen (Seitenzahlen im
   Inhaltsverzeichnis).
5. Den Bericht speichern.

MASTER_GRIDLENS 9.2.2 benötigt Publisher 8.9.2 und Datenvertrag 7.7. Meldet SQL eine fehlende Tabelle wie
`ScriptedScopeTotals`, stehen die Versionen von Publisher und Datenvertrag in `report_manifest.json` des Laufs.
`main.py` oder `main_qt.py` im selben `IntReport` aktualisieren, das passende Dictionary und die Seiten laden
und das Skript erneut ausführen, um die Tabellen zu veröffentlichen. Das Skript übergibt `ScopeTotals` an
`CreateTable`. In SQL stellt PowerFactory die Tabelle als `ScriptedScopeTotals` bereit.

Die 7.3-Vorlagen `MASTER_OUTAGE_ASSESSMENT`, `_DETAIL` und `_TABLES` sind entfallen. Publisher 8.8.0
veröffentlicht die Tabellen, die nur sie gelesen haben, nicht mehr; ihre `IntReport`-Objekte entfernen oder mit
Publisher 8.7.0 weiterbetreiben.

## 3. Lauf

1. Den Studienfall mit konfigurierter `ComStatsim` aktivieren.
2. Das `ComPython` ausführen. Im Fallmanager die Planungsfälle und unter *Settings → Report and run* das
   Berichtsprofil und die Kapitel des Entscheidungsberichts wählen. Deckblatt und Zusammenfassung werden immer
   gedruckt; ein abgewähltes Kapitel wird nicht gedruckt und seine Tabellen werden ohne Zeilen geschrieben, damit
   Veröffentlichung und PDF schneller sind.
3. Meldet das Ausgabefenster „Report published successfully“, den Bericht über das `IntReport` erzeugen.
4. Die Protokolldateien des Laufs liegen unter `~/OutageAssessment/logs/<Run-ID>/`; das Nachweiskapitel des
   Berichts nennt die Run-ID.

### Vorschau im Designer und Berichtserzeugung

Die ausgelieferten Dictionaries enthalten keinen festen SQLite-Dateipfad. Der Publisher schreibt die
`Scripted...`-Tabellen über die API des aufnehmenden `IntReport`; die Berichtserzeugung ist für diesen
PowerFactory-Kontext vorgesehen. Nach dem Bearbeiten den Designer speichern und schließen und den Bericht
über dasselbe `IntReport` erzeugen, unter dem das `ComPython` die Tabellen veröffentlicht hat.

Eine direkte Stimulsoft-Vorschau braucht eine gültige Verbindung zur Berichtsdatenbank. Bei
`Invalid ConnectionString format for part "#%#", no equal sign found` erhält der SQLite-Parser den Text `#%#`
anstelle einer gültigen Verbindung aus Schlüssel-/Wert-Paaren. Dieser Text ist kein Datenbankpfad. Er ist nicht
in den mitgelieferten Dictionaries hinterlegt; dort ist die Verbindungszeichenfolge leer.

Für eine separat konfigurierte Vorschau unter **Dictionary → Databases → SQLite** eine Verbindung zur
tatsächlichen Berichtsdatenbank mit den `Scripted...`-Tabellen verwenden. Ein syntaktisches Beispiel ist
`Data Source=<Pfad zur Berichtsdatenbank>;Version=3;`; der konkrete Dateipfad muss aus der ausführenden Umgebung
stammen. Einen solchen lokalen Pfad nicht in die gemeinsam genutzten Dictionary-Quellen übernehmen.

Die lokalen Kompilierungs-/Renderprüfungen ersetzen SQL-Datenquellen durch Testtabellen. Sie prüfen deshalb
die SQLite-Verbindung von PowerFactory nicht. Tritt die Meldung auch bei der Berichtserzeugung über `IntReport`
auf, muss dessen native Datenanbindung gesondert geprüft werden.

## 4. Kompatibilitätstest der Berichtsengine

Bevor MASTER_GRIDLENS produktiv genutzt wird, einmal den Kompatibilitätstest ausführen: ein zweites `IntReport`
anlegen, dessen Name „compatibility“ enthält, `designer-pages/OA_COMPATIBILITY_TEST` wie in Abschnitt 2 einrichten,
`powerfactory_tests/publish_compatibility_test.py` darunter legen und der Anleitung am Anfang des Skripts folgen.

## 5. Aktualisieren

Bei CS0103 für `PageMatrix`, `PageGrids` oder einen anderen Seitennamen die betroffenen Seiten durch die
Seiten von MASTER_GRIDLENS 9.2.1 ersetzen. Vorher eine Kopie des Berichts sichern; die neuen Seiten anstelle der
alten laden, nicht zusätzlich daneben. Die Ereignisse verwenden nun `((Stimulsoft.Report.Components.StiPage)sender)`
und hängen dadurch nicht mehr vom Namen ab, den der Designer beim Import vergibt. Auch die optionale Seite des
Kompatibilitätstests wurde korrigiert.

Bei CS0103 im **BeginRender-Ereignis der Report-Komponente** für `ChapterNumber`, `CapterNumber`, `SectionNumber`,
`SubsectionNumber` oder `SubsubsectionNumber` das Dictionary von Version 9.2.2 neu laden. Seitenimport und
Dictionary-Import sind getrennte Schritte: Ein BeginRender-Ereignis des bestehenden Berichts bleibt beim
Seitenimport erhalten. Die Dictionaries deklarieren diese Zähler jetzt als veränderbare Ganzzahlen mit Startwert
`0`; sie können deshalb im vorhandenen Ereignis initialisiert werden. `CapterNumber` und `ChapterNumber` sind
zwei getrennte Namen und werden beide unterstützt. Groß-/Kleinschreibung in C# beachten. Das Ereignis muss
für diese Korrektur nicht gelöscht werden.

Für eine direkte Korrektur im Designer dieselben Namen unter **Dictionary → Variables** als `int`/`Int32`,
Initialisierung durch Wert `0`, nicht schreibgeschützt und ohne Benutzereingabe anlegen. Eine Deklaration mit
`int` nur innerhalb von BeginRender wäre lokal auf dieses Ereignis begrenzt und ersetzt keine Report-Variable.
Die Kapitelnummern von MASTER_GRIDLENS kommen weiterhin aus `ScriptedChapters.number_text`; die zusätzlichen
Variablen sichern die Kompatibilität mit dem Nummerierungscode des aufnehmenden Berichts.

Das Skript im `ComPython` ersetzen. Nur die Seiten und das Dictionary neu importieren, die `CHANGELOG.md` als
geändert nennt; ein Release mit unveränderter Vorlagenversion braucht keinen neuen Import.
