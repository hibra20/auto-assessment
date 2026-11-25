# Trafoanschlüsse in PowerFactory untersuchen

[trafo_anschluss.py](trafo_anschluss.py) ist eine lesende Bestandsaufnahme für
DIgSILENT PowerFactory. Sie verwendet das aktive Projekt und den aktiven
Studienfall und braucht die Python-Standardbibliothek.

## Ausführen

1. Projekt und Studienfall in PowerFactory aktivieren.
2. Den Skriptinhalt in ein eigenes `ComPython` einfügen und ausführen.
3. Die Bestandsübersicht und die Beispielanschlüsse im Ausgabefenster lesen.

`FOKUS = "UW Nord"` beschränkt die angezeigten Beispiele auf einen Teil des
Anlagen-, Trafo-, Knoten-, Feld- oder Schalternamens. Die Übersicht zählt
weiterhin den vollständigen Bestand des aktiven Modells.

Für den vollständigen lokalen Bericht kann `BERICHT_DATEI` auf einen Pfad
wie `r"C:\Temp\trafo-bestand.json"` gesetzt werden. Der JSON-Bericht enthält
die Anlagen-, Netz- und Objektpfade des Modells. Mit
`GRENZKNOTEN_MERKMALE` lassen sich zusätzliche bekannte Terminalattribute
in den Bericht aufnehmen.

## Was die Probe erfasst

- **Trafoanschlüsse in HV, MV und LV.** Die Probe untersucht `ElmTr2` und
  `ElmTr3` einschließlich außer Betrieb befindlicher Trafos im aktiven
  Modell. Je Wicklung liest sie das Anschlussfeld, den Knoten, die Spannung
  und den Rückverweis des Feldes auf den Trafo. Dadurch fallen auch fehlende
  Felder und abweichende Rückverweise auf.
- **Feldschalter.** Je Anschluss nennt sie die vorhandenen `StaSwitch`-Objekte,
  deren Typ, Schalterart und Stellung. Sie liest auch `IsClosed()`, soweit
  die Methode verfügbar ist. Eine beidseitige Referenz beschreibt die
  gespeicherte Verbindung. Für die Schalterstellung gibt es eigene Felder.
- **110-kV-Grenzknoten.** Der JSON-Bericht zeigt alle 110-kV-Terminals im
  aktiven Modell mit ihren `StaCubic`-Feldern, Schaltern, belegten und freien
  Feldern und direkt benachbarten Betriebsmitteln. Bei unterstützten
  Zweigklassen mit zwei Anschlüssen zeigt er die Gegenstelle. Das änderbare
  `GRENZKNOTEN_MUSTER` markiert ergänzend Namenshinweise. Die Ausgabe zählt
  Anschlüsse mit `StaSwitch` und Namenshinweise getrennt, damit ein Schaltfeld
  allein keine Grenzknotenzuordnung vorgibt.

So ist die von dir beschriebene Struktur im Bericht nachvollziehbar.

```text
Grenzknoten (ElmTerm, 110 kV)
└── Anschlussfeld (StaCubic) ← Wicklungsanschluss des Trafos
    └── Feldschalter (StaSwitch)
```

Die Auswertung verwendet LV bis 1 kV, MV über 1 bis unter 60 kV und HV ab
60 kV. Die 110-kV-Gruppe verwendet 0,001 kV Toleranz. [DIgSILENT zu Geräten im Schaltfeld](https://www.digsilent.de/en/faq-reader-powerfactory/how-can-i-use-the-state-of-the-switches-in-my-network-for-logical-decisions-in-dsl.html)
