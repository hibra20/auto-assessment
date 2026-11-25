"""Lesende PowerFactory-Bestandsaufnahme für Trafoanschlüsse als ComPython."""

import json
import math
import re
from collections import Counter
from dataclasses import dataclass
from pathlib import Path


GRENZKNOTEN_MUSTER = r"grenz|netzkuppel|boundary|tie[ _-]?point"  # Hinweis im Namen
GRENZKNOTEN_MERKMALE = ()  # Technische ElmTerm-Attributnamen für den Bericht

BERICHT_DATEI = ""  # Optional: vollständige lokale JSON-Datei, absoluter Pfad
FOKUS = ""  # Optional: Teil eines Namens/Pfads für die Beispiele im Ausgabefenster
BEISPIELE_JE_SPANNUNGSFOLGE = 3

WICKLUNGEN = {
    "ElmTr2": (("bushv", "utrn_h"), ("buslv", "utrn_l")),
    "ElmTr3": (("bushv", "utrn3_h"), ("busmv", "utrn3_m"), ("buslv", "utrn3_l")),
}
STATIONEN = ("ElmSubstat", "ElmTrfstat", "ElmSite")
ZWEIGE = ("ElmCoup", "ElmLne", "ElmZpu", "ElmBranch")
SCHALTER_ATTRIBUTE = ("aUsage", "typ_id", "idetail")


class Modellfehler(RuntimeError):
    pass


def attr(obj, name, *argumente):
    if obj is not None:
        try:
            return obj.GetAttribute(name, *argumente)
        except Exception:
            return None
    return None


def klasse(obj):
    return obj.GetClassName() if callable(getattr(obj, "GetClassName", None)) else ""


def pfad(obj):
    return obj.GetFullName() if klasse(obj) else ""


def name(obj):
    return attr(obj, "loc_name") or pfad(obj).rsplit("\\", 1)[-1]


def gleich(obj, anderes):
    return pfad(obj) == pfad(anderes)


def eindeutig(objekte):
    nach_pfad = {pfad(obj): obj for obj in objekte if klasse(obj)}
    return [nach_pfad[p] for p in sorted(nach_pfad, key=str.casefold)]


def inhalt(obj, muster="*", rekursiv=0):
    return eindeutig(obj.GetContents(muster, rekursiv) or []) if obj is not None else []


def relevant(app, *klassen):
    muster = ",".join("*." + k for k in klassen)
    return eindeutig(app.GetCalcRelevantObjects(muster, 1) or [])


def eltern(obj):
    while obj is not None:
        obj = obj.GetParent()
        if obj is not None:
            yield obj


def station(obj):
    substat = attr(obj, "cpSubstat")
    if klasse(substat) in STATIONEN:
        return substat
    return next((p for p in eltern(obj) if klasse(p) in STATIONEN), None)


def netz(obj):
    n = attr(obj, "cpGrid")
    if klasse(n) == "ElmNet":
        return n
    return next((p for p in eltern(obj) if klasse(p) == "ElmNet"), None)


def spannung(wert):
    if isinstance(wert, bool):
        return None
    try:
        kv = float(wert)
    except (TypeError, ValueError):
        return None
    return kv if math.isfinite(kv) and kv > 0 else None


def kv(term):
    return spannung(attr(term, "uknom", "k"))


def typdaten(typ, kind):
    leistung = ("strn",) if kind == "ElmTr2" else ("strn3_h", "strn3_m", "strn3_l")
    return {
        "pfad": pfad(typ),
        "nennspannungen_kv": [spannung(attr(typ, a, "k")) for _, a in WICKLUNGEN[kind]],
        "bemessungsleistungen_mva": [spannung(attr(typ, a, "M")) for a in leistung],
    }


def ist_110kv(wert):
    return wert is not None and math.isclose(wert, 110, rel_tol=0, abs_tol=0.001)


def ebene(wert):
    if wert is None:
        return "?"
    if wert <= 1:
        return "LV"
    return "MV" if wert < 60 else "HV"


def term_am_feld(feld):
    if klasse(feld) != "StaCubic":
        return None
    term = attr(feld, "cterm")
    if klasse(term) != "ElmTerm":
        term = feld.GetParent()
    return term if klasse(term) == "ElmTerm" else None


def seite(element, anschluss):
    feld = attr(element, anschluss)
    return feld, term_am_feld(feld)


def gegenstelle(zweig, term):
    if klasse(zweig) not in ZWEIGE:
        return None
    felder = [attr(zweig, a) for a in ("bus1", "bus2")]
    a, b = [term_am_feld(feld) for feld in felder]
    if a is None or b is None or gleich(a, b):
        return None
    if gleich(a, term):
        return b
    return a if gleich(b, term) else None


def terminalfelder(term):
    felder = inhalt(term, "*.StaCubic")
    lesen = getattr(term, "GetCalcRelevantCubicles", None)
    if callable(lesen):
        felder = eindeutig([*felder, *(lesen() or [])])
    return felder


def nachbarn(term, felder):
    for feld in felder:
        objekt = attr(feld, "obj_id")
        if klasse(objekt):
            yield feld, objekt, gegenstelle(objekt, term)


def schalterdaten(schalter):
    geschlossen = None
    lesen = getattr(schalter, "IsClosed", None)
    if callable(lesen):
        try:
            zustand = lesen()
            if zustand in (0, 1):
                geschlossen = bool(zustand)
        except Exception:
            pass
    return {
        "pfad": pfad(schalter), "schalterstellung": attr(schalter, "on_off"), "geschlossen": geschlossen,
        **{a: json_wert(attr(schalter, a)) for a in SCHALTER_ATTRIBUTE},
    }


def feldschalter(feld):
    return [schalterdaten(s) for s in inhalt(feld, "*.StaSwitch", 1)]


def grenzen(obj):
    if obj is None:
        return []
    try:
        return [pfad(o) for o in eindeutig(obj.GetReferences("*.ElmBoundary") or [])]
    except Exception:
        return None


def beschreibung_term(term):
    if term is None:
        return None
    return {
        "pfad": pfad(term), "kv": kv(term), "ebene": ebene(kv(term)),
        "station": pfad(station(term)), "netz": pfad(netz(term)),
        "nutzung": attr(term, "iUsage"), "ausser_betrieb": attr(term, "outserv"),
    }


def grenz_hinweis(term, muster):
    return term is not None and muster is not None and bool(muster.search(name(term)))


def feldbeschreibung(feld):
    try:
        objekt = feld.GetAttribute("obj_id")
    except Exception:
        objekt = None
        belegung = "unlesbar"
    else:
        belegung = "frei" if objekt is None else "belegt"
    return {
        "feld": pfad(feld), "belegung": belegung, "belegt_durch": pfad(objekt),
        "schalter": feldschalter(feld),
    }


def details_term(term, muster):
    daten = beschreibung_term(term)
    felder = terminalfelder(term)
    daten["namenshinweis_grenzknoten"] = grenz_hinweis(term, muster)
    daten["elm_boundary_referenzen"] = grenzen(term)
    daten["merkmale"] = {a: json_wert(attr(term, a)) for a in GRENZKNOTEN_MERKMALE}
    daten["felder"] = [feldbeschreibung(feld) for feld in felder]
    daten["nachbarn"] = [
        {
            "feld": pfad(feld), "betriebsmittel": pfad(obj), "klasse": klasse(obj),
            "gegenstelle": beschreibung_term(gegen), "schalterstellung": attr(obj, "on_off"),
            "ausser_betrieb": attr(obj, "outserv"),
            "feldobjekte": [pfad(o) for o in inhalt(feld)], "elm_boundary_referenzen": grenzen(feld),
        }
        for feld, obj, gegen in nachbarn(term, felder)
    ]
    return daten


def json_wert(wert):
    if klasse(wert):
        return pfad(wert)
    if isinstance(wert, (tuple, list)):
        return [json_wert(eintrag) for eintrag in wert]
    if isinstance(wert, float) and not math.isfinite(wert):
        return None
    return wert


@dataclass
class Bestand:
    projekt: object
    studienfall: object
    trafos: list
    terminals: list


def erfassen(app):
    projekt = app.GetActiveProject()
    studienfall = app.GetActiveStudyCase()
    if projekt is None or studienfall is None:
        raise Modellfehler("Ein aktives Projekt und ein aktiver Studienfall sind erforderlich.")
    return Bestand(projekt, studienfall, relevant(app, *WICKLUNGEN), relevant(app, "ElmTerm"))


def anschlussstatus(trafo, feld, term, rueckverweis):
    if feld is None:
        return "kein_feld"
    if term is None:
        return "kein_terminal"
    if not klasse(rueckverweis):
        return "rueckverweis_fehlt_oder_unlesbar"
    return "beidseitig_referenziert" if gleich(trafo, rueckverweis) else "abweichender_rueckverweis"


def forschung(app, bestand):
    try:
        muster = re.compile(GRENZKNOTEN_MUSTER, re.IGNORECASE) if GRENZKNOTEN_MUSTER else None
    except re.error as fehler:
        raise Modellfehler(f"Ungültiges GRENZKNOTEN_MUSTER: {fehler}") from fehler

    ausgabe = app.PrintPlain
    zeilen = []
    terminals = {}
    for trafo in bestand.trafos:
        seiten = []
        kind = klasse(trafo)
        for anschluss, _ in WICKLUNGEN[kind]:
            feld, term = seite(trafo, anschluss)
            if term is not None:
                terminals[pfad(term)] = term
            rueckverweis = attr(feld, "obj_id")
            nennspannung = kv(term)
            seiten.append({
                "anschluss": anschluss, "feld": pfad(feld), "terminal": pfad(term),
                "kv": nennspannung, "ebene": ebene(nennspannung),
                "anschlussstatus": anschlussstatus(trafo, feld, term, rueckverweis),
                "feld_rueckverweis": pfad(rueckverweis),
                "namenshinweis_grenzknoten": grenz_hinweis(term, muster),
                "feldobjekte": [pfad(o) for o in inhalt(feld)],
                "schalter": feldschalter(feld),
                "elm_boundary_referenzen": grenzen(feld),
            })
        zeilen.append({
            "trafo": pfad(trafo), "klasse": kind,
            "ablage": pfad(trafo.GetParent()), "typ": typdaten(attr(trafo, "typ_id"), kind),
            "netz": pfad(netz(trafo)), "station": pfad(station(trafo)),
            "ausser_betrieb": attr(trafo, "outserv"), "anschluesse": seiten,
        })

    terminals_110 = [t for t in bestand.terminals if ist_110kv(kv(t))]
    terminals.update((pfad(t), t) for t in terminals_110)

    netzdaten = app.GetProjectFolder("netdat")
    native_grenzen = [pfad(o) for o in inhalt(netzdaten, "*.ElmBoundary", 1)]
    statistik = Counter()
    anschluesse = [a for t in zeilen for a in t["anschluesse"]]
    anschlussstatistik = {
        stufe: {
            "anschluesse": sum(a["ebene"] == stufe for a in anschluesse),
            "mit_sta_switch": sum(a["ebene"] == stufe and bool(a["schalter"]) for a in anschluesse),
        }
        for stufe in ("HV", "MV", "LV", "?")
    }
    anschluesse_110 = [a for a in anschluesse if ist_110kv(a["kv"])]
    statistik_110 = {
        "terminals_im_aktiven_modell": len(terminals_110),
        "trafoanschluesse": len(anschluesse_110),
        "trafoanschluesse_mit_sta_switch": sum(bool(a["schalter"]) for a in anschluesse_110),
        "terminals_mit_namenshinweis": sum(grenz_hinweis(t, muster) for t in terminals_110),
    }
    for zeile in zeilen:
        folge = tuple(a["kv"] for a in zeile["anschluesse"])
        statistik[folge] += 1
    ausgabe(f"Trafo-Bestandsaufnahme (lesend): {len(zeilen)} | aktive Netze inkl. außer Betrieb | {pfad(bestand.studienfall)}")
    for folge, anzahl in statistik.items():
        text = " / ".join(f"{v:g} kV ({ebene(v)})" if v is not None else "offen/unlesbar" for v in folge)
        ausgabe(f"  {anzahl:>4} × {text}")
    for stufe, daten in anschlussstatistik.items():
        if daten["anschluesse"]:
            ausgabe(f"  {stufe}: {daten['mit_sta_switch']}/{daten['anschluesse']} Anschlüsse mit StaSwitch")
    ausgabe(f"110 kV: {statistik_110['terminals_im_aktiven_modell']} Terminals, "
            f"{statistik_110['terminals_mit_namenshinweis']} mit Namenshinweis Grenzknoten, "
            f"{statistik_110['trafoanschluesse_mit_sta_switch']}/{statistik_110['trafoanschluesse']} "
            "Trafoanschlüsse mit StaSwitch")
    ausgabe(f"ElmBoundary im Ordner Netzdaten: {len(native_grenzen)}")
    gezeigt = Counter()
    for zeile in zeilen:
        folge = tuple(a["kv"] for a in zeile["anschluesse"])
        suchtext = " ".join([zeile["trafo"], zeile["station"]] + [
            p for a in zeile["anschluesse"]
            for p in (a["terminal"], a["feld"], *(s["pfad"] for s in a["schalter"]))
        ])
        if FOKUS.casefold() not in suchtext.casefold() or gezeigt[folge] >= BEISPIELE_JE_SPANNUNGSFOLGE:
            continue
        gezeigt[folge] += 1
        ausgabe(f"\n{zeile['trafo']} | Typ: {zeile['typ']['pfad'] or 'unbekannt'}")
        for a in zeile["anschluesse"]:
            ausgabe(f"  {a['anschluss']}: {a['feld'] or 'Feld fehlt'} | {a['anschlussstatus']}")
            term = terminals.get(a["terminal"])
            if term is not None:
                ausgabe(f"    {pfad(term)} | Station: {pfad(station(term)) or '–'} | Netz: {pfad(netz(term)) or '–'}")
                if a["namenshinweis_grenzknoten"]:
                    ausgabe("    Namenshinweis Grenzknoten am Trafoanschluss")
            if a["feldobjekte"]:
                ausgabe("    Feldobjekte: " + ", ".join(a["feldobjekte"]))
            for schalter in a["schalter"]:
                ausgabe(f"    StaSwitch: {schalter['pfad']} | aUsage={schalter['aUsage']} | "
                        f"Typ: {schalter['typ_id'] or '–'} | on_off={schalter['schalterstellung']} | "
                        f"geschlossen={schalter['geschlossen']}")
            if a["elm_boundary_referenzen"]:
                ausgabe("    ElmBoundary: " + ", ".join(a["elm_boundary_referenzen"]))
            if ist_110kv(a["kv"]):
                for _, obj, gegen in nachbarn(term, terminalfelder(term)):
                    if pfad(obj) == zeile["trafo"]:
                        continue
                    zusatz = " [Namenshinweis Grenzknoten]" if grenz_hinweis(gegen, muster) else ""
                    ausgabe(f"    {name(obj)}.{klasse(obj)} → {pfad(gegen) or '–'}{zusatz}")

    if BERICHT_DATEI:
        datei = Path(BERICHT_DATEI).expanduser()
        daten = {
            "projekt": pfad(bestand.projekt), "studienfall": pfad(bestand.studienfall),
            "anschluesse_nach_spannungsebene": anschlussstatistik,
            "statistik_110kv": statistik_110,
            "trafos": zeilen, "terminals": [details_term(t, muster) for t in eindeutig(terminals.values())],
            "elm_boundary_netdat": native_grenzen,
        }
        with datei.open("w", encoding="utf-8") as stream:
            json.dump(daten, stream, ensure_ascii=False, indent=2)
        ausgabe(f"Lokaler Forschungsbericht: {datei.resolve()}")



def run(app):
    forschung(app, erfassen(app))


if __name__ == "__main__":
    import powerfactory

    app = powerfactory.GetApplication()
    if app is None:
        raise Modellfehler("Dieses Skript als ComPython in PowerFactory ausführen.")
    run(app)
