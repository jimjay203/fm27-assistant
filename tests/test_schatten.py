"""Schattenkader: Merken (vermerke.py), gemerkte Spieler und Vorschläge (schatten.py), API."""

import common
import lage
import ligen
import planer
import pytest
import schatten
import vermerke
import webapp
from conftest import MINI_FORMATIONEN, mini_df, mini_rk
from fastapi.testclient import TestClient

CFG = common.load_yaml("lage.yaml")["schattenkader"]


@pytest.fixture
def save(tmp_path, monkeypatch):
    monkeypatch.setattr(common, "save_dir", lambda s: tmp_path / s)
    return "s"


def test_vermerke_bleiben_nebeneinander(save):
    vermerke._setzen(save, "leihen", "1", {"name": "Leihe"})  # Datei ohne Abschnitt schattenkader entsteht nicht mehr
    vermerke.merken(save, "2", "Ziel", "ST", "wunsch", " schnell ", "2028-10-01")
    vermerke._setzen(save, "gescoutet", "3", {"name": "Scout"})
    d = vermerke.laden(save)
    assert set(d["leihen"]) == {"1"} and set(d["gescoutet"]) == {"3"} and d["schattenkader"]["2"]["notiz"] == "schnell"
    assert vermerke.merken(save, "2", "Ziel", "ST", "alternative", "", "2028-12-01")["datum"] == "2028-10-01"
    vermerke.vergessen(save, "2")
    d = vermerke.laden(save)
    assert not d["schattenkader"] and set(d["leihen"]) == {"1"} and set(d["gescoutet"]) == {"3"}


def test_alte_datei_ohne_abschnitt(save):
    f = vermerke._datei(save)
    f.parent.mkdir(parents=True)
    f.write_text("leihen:\n  '1': {name: A}\n", encoding="utf-8")
    assert vermerke.laden(save) == {"gescoutet": {}, "leihen": {"1": {"name": "A"}}, "schattenkader": {}}


def test_auswahl_je_baustein_eine():
    z = lambda b, p: {"baustein": b, "perzentil": p}
    r = schatten.auswahl([z("a", 99), z("a", 98), z("b", 80), z("c", 55), z("d", 10)], CFG)
    assert [x["perzentil"] for x in r["staerken"]] == [99, 80] and r["schwaeche"]["perzentil"] == 10
    assert schatten.auswahl([], CFG) == {"staerken": [], "schwaeche": None}


@pytest.fixture
def ctx():
    return planer.kontext_bauen(mini_df(), mini_rk(), ligen.Ligen.laden(), {"min_minuten": 900}, MINI_FORMATIONEN)


@pytest.fixture
def slot(ctx):
    _, form = next(iter(planer.formationen_meta(ctx).items()))
    return next(iter(form["slots"].items()))


def test_vorschlaege_ohne_gemerkte_und_eigene(ctx, slot, monkeypatch):
    monkeypatch.setattr(lage, "passt_position", lambda s, p: True)
    f = lambda gemerkt: schatten.vorschlaege(ctx, slot[1], None, gemerkt, CFG, "2028-10-01", min_minuten=0)["spieler"]
    alle = f(set())
    assert alle and [z["paar_gew"] for z in alle] == sorted((z["paar_gew"] for z in alle), reverse=True)
    eigene = set(ctx.df.loc[ctx.df["own"].astype(bool), "uid"].astype(str))
    assert not eigene & {z["uid"] for z in alle}
    assert alle[0]["uid"] not in {z["uid"] for z in f({alle[0]["uid"]})}
    monkeypatch.setattr(lage, "passt_position", lambda s, p: False)
    assert f(set()) == []


def test_gemerkte_verschwinden_nie(ctx, slot, monkeypatch):
    monkeypatch.setattr(lage, "passt_position", lambda s, p: True)
    fremd = schatten.vorschlaege(ctx, slot[1], None, set(), CFG, "2028-10-01", min_minuten=0)["spieler"][0]["uid"]
    eigen = str(ctx.df.loc[ctx.df["own"].astype(bool), "uid"].iloc[0])
    e = lambda sn, stufe="beobachten": {"name": "Gemerkt", "slot": sn, "stufe": stufe, "notiz": "", "datum": "2028-10-01"}
    r = schatten.gemerkte(ctx, {slot[0]: slot[1]}, {"999999": e(slot[0], "wunsch"), fremd: e(slot[0]), eigen: e(slot[0]), "5": e("weg")},
                          {}, CFG)  # fmt: skip
    z = {x["uid"]: x for x in r["slots"][slot[0]]}
    assert z["999999"]["hinweis"] == "Nicht im aktuellen Stand" and z["999999"]["name"] == "Gemerkt"
    assert z[fremd]["hinweis"] is None and z[fremd]["paar_gew"] is not None
    assert z[eigen]["hinweis"] == "Gehört inzwischen zu euch"
    assert r["slots"][slot[0]][0]["uid"] == "999999"  # Wunschspieler zuerst
    assert [x["uid"] for x in r["ohne_platz"]] == ["5"]


def test_api(save, monkeypatch):
    df = mini_df()
    df["uid"] = [str(1000 + i) for i in range(len(df))]  # die API nimmt nur Ziffern

    def laden(e):
        c = planer.kontext_bauen(df.copy(), mini_rk(), ligen.Ligen.laden(), {"min_minuten": 900}, MINI_FORMATIONEN)
        c.db, c.save, c.db_path = True, save, ":memory:"
        return c

    slots = {"ST": {"position": "ST", "x": 50, "y": 10}}
    monkeypatch.setattr(lage, "daten", lambda *a: lage.Daten(CFG, "T", slots, {}, {}, {}))
    monkeypatch.setattr(lage, "lage", lambda *a: {"feld": [{"slot": "ST", "spieler": None}]})
    monkeypatch.setattr(lage, "talente", lambda *a: {})
    c = TestClient(webapp.create_app(laden, {"quelle": "db", "pool_min_stufe": "Gut", "anker_min_n": 100}))
    fremd, eigen = (str(df.loc[df["own"].astype(bool) == x, "uid"].iloc[0]) for x in (False, True))
    p = lambda **k: c.post("/api/v2/schatten", json=k)
    assert p(uid=fremd, slot="ST").json()["stufe"] == "beobachten"
    assert p(uid=fremd, slot="ST", stufe="wunsch", notiz="x").status_code == 200
    assert p(uid=fremd, slot="ST").json() | {"stufe": "wunsch", "notiz": "x"} == p(uid=fremd, slot="ST").json()
    assert vermerke.gescoutet(save) == set()
    assert p(uid=fremd, slot="weg").status_code == 400 and p(uid=eigen, slot="ST").status_code == 400
    assert p(uid=fremd, an=False).status_code == 200 and not vermerke.laden(save)["schattenkader"]
