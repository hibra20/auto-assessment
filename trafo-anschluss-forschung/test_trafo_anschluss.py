"""Prüft die lesende Bestandsaufnahme mit einem kleinen PowerFactory-Datenmodell."""

import fnmatch
import json
import runpy
import sys
from types import SimpleNamespace

import pytest

import trafo_anschluss as script


class Objekt:
    def __init__(self, klasse, name, parent=None, **attrs):
        self.klasse = klasse
        self.parent = parent
        self.attrs = {"loc_name": name, **attrs}
        self.children = []
        self.refs = []
        if parent is not None:
            parent.children.append(self)

    def GetClassName(self):
        return self.klasse

    def GetFullName(self):
        prefix = self.parent.GetFullName() + "\\" if self.parent else ""
        return prefix + self.attrs["loc_name"] + "." + self.klasse

    def GetParent(self):
        return self.parent

    def GetAttribute(self, key, einheit=None):
        return self.attrs[key]

    def GetContents(self, muster, rekursiv):
        gefunden = [o for o in self.children if fnmatch.fnmatch(o.GetFullName(), muster)]
        if rekursiv:
            for o in self.children:
                gefunden.extend(o.GetContents(muster, rekursiv))
        return gefunden

    def GetReferences(self, muster):
        return [o for o in self.refs if fnmatch.fnmatch(o.GetFullName(), muster)]

    def IsClosed(self):
        return int(self.attrs["on_off"] == 1)


class Anwendung:
    def __init__(self):
        self.projekt = Objekt("IntPrj", "Testprojekt")
        self.studie = Objekt("IntCase", "Normal", self.projekt)
        self.netzdaten = Objekt("IntPrjfolder", "Netzdaten", self.projekt)
        self.netz = Objekt("ElmNet", "Testnetz", self.netzdaten)
        self.typen = Objekt("IntPrjfolder", "Equipment", self.projekt)
        self.ausgabe = []

    def GetActiveProject(self):
        return self.projekt

    def GetActiveStudyCase(self):
        return self.studie

    def GetCalcRelevantObjects(self, muster, include_outserv):
        return [obj for pattern in muster.split(",") for obj in self.netzdaten.GetContents(pattern, 1)]

    def GetProjectFolder(self, name):
        return {"netdat": self.netzdaten, "equip": self.typen}[name]

    def PrintPlain(self, text):
        self.ausgabe.append(text)


def knoten(parent, name, kv, usage=0):
    return Objekt("ElmTerm", name, parent, uknom=kv, outserv=0, iUsage=usage, systype=0, phtech=0)


def verbinden(element, seite, terminal):
    feld = Objekt("StaCubic", element.attrs["loc_name"] + " " + seite, terminal, obj_id=element)
    element.attrs[seite] = feld
    return feld


@pytest.fixture
def modell():
    app = Anwendung()
    quelle = Objekt("ElmSubstat", "Quelle", app.netz)
    basis = knoten(quelle, "Sammelschiene", 110)
    umspannung = knoten(quelle, "Grenzknoten T01", 110, usage=2)
    bestehend_ms = knoten(quelle, "Quell-MS", 20)
    bestehend_ns = knoten(quelle, "Quell-NS", 0.4)
    freies_feld = Objekt("StaCubic", "Reserveschaltfeld", umspannung, obj_id=None)
    Objekt("StaSwitch", "Reserveschalter", freies_feld, on_off=0, aUsage="dct")
    kuppler = Objekt("ElmCoup", "Kuppel T01", quelle, aUsage="cbk", on_off=1)
    verbinden(kuppler, "bus1", basis)
    verbinden(kuppler, "bus2", umspannung)
    typ = Objekt("TypTr3", "3W Typ", app.typen, utrn3_h=115, utrn3_m=21, utrn3_l=0.4)
    trafo = Objekt("ElmTr3", "T01", quelle, typ_id=typ, outserv=0)
    feld = verbinden(trafo, "bushv", umspannung)
    schaltertyp = Objekt("TypSwitch", "110-kV-Schalter", app.typen)
    Objekt("StaSwitch", "Trafo-Schalter", feld, on_off=1, aUsage="cbk", typ_id=schaltertyp, idetail=1)
    verbinden(trafo, "busmv", bestehend_ms)
    verbinden(trafo, "buslv", bestehend_ns)
    grenzordner = Objekt("IntBoundary", "Netzgrenzen", app.netzdaten)
    feld.refs.append(Objekt("ElmBoundary", "Messgrenze", grenzordner))
    typ2 = Objekt("TypTr2", "MS-NS", app.typen)
    trafo2 = Objekt("ElmTr2", "T02", quelle, typ_id=typ2, outserv=0)
    verbinden(trafo2, "bushv", bestehend_ms)
    verbinden(trafo2, "buslv", bestehend_ns)
    return app, trafo, umspannung


def test_forschung_liest_topologie_und_beide_grenzarten(modell, monkeypatch, tmp_path):
    app, *_ = modell
    json_path = tmp_path / "modell.json"
    monkeypatch.setattr(script, "BERICHT_DATEI", str(json_path))
    vorher = app.projekt.GetContents("*", 1)
    script.run(app)
    daten = json.loads(json_path.read_text())
    trafo = next(t for t in daten["trafos"] if t["klasse"] == "ElmTr3")
    anschluss = trafo["anschluesse"][0]
    assert anschluss["kv"] == 110
    assert anschluss["terminal"].endswith("Grenzknoten T01.ElmTerm")
    assert anschluss["schalter"][0]["pfad"].endswith("T01 bushv.StaCubic\\Trafo-Schalter.StaSwitch")
    assert anschluss["schalter"][0]["schalterstellung"] == 1
    assert anschluss["schalter"][0]["geschlossen"] is True
    assert anschluss["schalter"][0]["idetail"] == 1
    assert anschluss["namenshinweis_grenzknoten"] is True
    assert anschluss["anschlussstatus"] == "beidseitig_referenziert"
    assert anschluss["elm_boundary_referenzen"][0].endswith("Messgrenze.ElmBoundary")
    assert [a["ebene"] for a in trafo["anschluesse"]] == ["HV", "MV", "LV"]
    assert daten["statistik_110kv"] == {
        "terminals_im_aktiven_modell": 2,
        "trafoanschluesse": 1,
        "trafoanschluesse_mit_sta_switch": 1,
        "terminals_mit_namenshinweis": 1,
    }
    assert daten["anschluesse_nach_spannungsebene"]["LV"] == {"anschluesse": 2, "mit_sta_switch": 0}
    grenze = next(t for t in daten["terminals"] if t["pfad"] == anschluss["terminal"])
    kuppel = next(n for n in grenze["nachbarn"] if n["klasse"] == "ElmCoup")
    assert kuppel["gegenstelle"]["pfad"].endswith("Sammelschiene.ElmTerm")
    reserve = next(f for f in grenze["felder"] if f["feld"].endswith("Reserveschaltfeld.StaCubic"))
    assert reserve["belegung"] == "frei"
    assert reserve["belegt_durch"] == ""
    assert reserve["schalter"][0]["geschlossen"] is False
    assert app.projekt.GetContents("*", 1) == vorher


def test_fehlendes_feld_und_abweichender_rueckverweis(modell, monkeypatch, tmp_path):
    app, trafo, grenze = modell
    trafo.attrs.pop("buslv")
    trafo.attrs["bushv"].attrs["obj_id"] = grenze
    json_path = tmp_path / "modell.json"
    monkeypatch.setattr(script, "BERICHT_DATEI", str(json_path))

    script.run(app)

    daten = json.loads(json_path.read_text())
    bericht = next(t for t in daten["trafos"] if t["trafo"] == trafo.GetFullName())
    assert [a["anschlussstatus"] for a in bericht["anschluesse"]] == [
        "abweichender_rueckverweis", "beidseitig_referenziert", "kein_feld",
    ]


def test_fokus_auf_schalternamen(modell, monkeypatch):
    app, *_ = modell
    monkeypatch.setattr(script, "FOKUS", "Trafo-Schalter")
    script.run(app)
    assert any(".ElmTr3 | Typ:" in zeile for zeile in app.ausgabe)
    assert all(".ElmTr2 | Typ:" not in zeile for zeile in app.ausgabe)


def test_compython_einstieg_funktioniert_mit_reiner_lese_api(modell, monkeypatch):
    app, *_ = modell
    monkeypatch.setitem(sys.modules, "powerfactory", SimpleNamespace(GetApplication=lambda: app))
    runpy.run_path(script.__file__, run_name="__main__")
    assert "Trafo-Bestandsaufnahme (lesend): 2" in app.ausgabe[0]
