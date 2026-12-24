"""Vermerke: Kaufoptionen und voll gescoutete Kandidaten (scripts/vermerke.py)."""

import sqlite3

import common
import lage
import live
import pytest
import rollen_attr
import vermerke
from test_lage import daten, spieler
from test_live import CFG, N_ATTR, row


@pytest.fixture
def save(tmp_path, monkeypatch):
    monkeypatch.setattr(common, "save_dir", lambda s: tmp_path / s)
    return "s"


@pytest.fixture
def conn():
    c = sqlite3.connect(":memory:")
    c.executescript("""CREATE TABLE snapshots(id, save, ingame_date);
        CREATE TABLE player_attributes(snapshot_id, player_uid, attribute, value, masked, lo, hi);
        CREATE TABLE players(snapshot_id, club);
        INSERT INTO snapshots VALUES(1, 's', '2028-10-01');
        INSERT INTO player_attributes VALUES(1, '7', 'Passen', NULL, 1, 11, 15), (1, '8', 'Passen', NULL, 1, 11, 15);""")
    return c


def test_exakt_nur_mit_markierung(save, conn):
    assert vermerke.attribute_schreiben(conn, save, {"7": {"Passen": 14}}, "2028-10-26") == 0
    assert rollen_attr.attribute_laden(conn, save, ["7"])[0]["7"]["Passen"] == (None, 11, 15)
    vermerke.scout_setzen(conn, save, "7", "A", "2028-10-26", True)
    assert vermerke.attribute_schreiben(conn, save, {"7": {"Passen": 14}, "8": {"Passen": 13}}, "2028-10-26") == 1
    werte, datum = rollen_attr.attribute_laden(conn, save, ["7", "8"])
    assert werte["7"]["Passen"] == (14, 14, 14) and datum["7"] == "2028-10-26"
    assert werte["8"]["Passen"][0] != werte["8"]["Passen"][0] or werte["8"]["Passen"][0] is None  # weiter Stufe
    assert rollen_attr.attribute_laden(conn, "anderer", ["7"])[0] == {}
    vermerke.scout_setzen(conn, save, "7", "A", "2028-10-26", False)
    assert conn.execute("SELECT COUNT(*) FROM scout_attribute").fetchone()[0] == 0
    assert vermerke.gescoutet(save) == set()


def test_eigene_exakte_werte_behalten_vorrang():
    w = {"Passen": (12, 12, 12), "Technik": (None, 11, 15)}
    assert vermerke.ueberlagern(w, {"Passen": 9, "Technik": 13}) == {"Passen": (12, 12, 12), "Technik": (13, 13, 13)}


def test_scout_lesen(save, conn, monkeypatch):
    antwort = {"ok": True, "date": "2028-10-26", "my_clubs": [{"name": "Wir", "uid": 1}],
               "rows": [row(7, "Fremd", club_id=9, Attrs=[65] * N_ATTR, CA=150)]}  # fmt: skip
    monkeypatch.setattr(live, "api_get", lambda *a, **k: antwort)
    monkeypatch.setattr(live, "letzter_verein", lambda c, s: "Wir")
    with pytest.raises(SystemExit):
        live.scout_lesen(conn, save, "7", "")  # ohne Markierung nie
    vermerke.scout_setzen(conn, save, "7", "Fremd", "2028-10-26", True)
    assert live.scout_lesen(conn, save, "7", "")
    werte = vermerke.attribute_laden(conn, save, ["7"])["7"][0]
    assert set(werte) == set(CFG["attribute"].values()) and set(werte.values()) == {13.0}
    monkeypatch.setattr(live, "letzter_verein", lambda c, s: "Andere")
    with pytest.raises(SystemExit):
        live.scout_lesen(conn, save, "7", "")  # falscher Spielstand


def test_leihe_setzen(save):
    e = vermerke.leihe_setzen(save, "5", "L", "keine", 4.0, "ziehen", "2028-10-26")
    assert e["betrag_mio"] is None and e["tendenz"] == "offen"
    vermerke.leihe_setzen(save, "5", "L", "option", 4.5, "ziehen", "2028-10-26")
    assert vermerke.laden(save)["leihen"]["5"]["betrag_mio"] == 4.5
    with pytest.raises(SystemExit):
        vermerke.leihe_setzen(save, "5", "L", "quatsch", None, "offen", "")


@pytest.mark.parametrize("option, tendenz, bleibt", [
    ("option", "ziehen", True), ("option", "offen", False), ("option", "nicht_ziehen", False), ("pflicht", "offen", True),
])  # fmt: skip
def test_kaderplan_mit_kaufoption(option, tendenz, bleibt):
    d = daten([spieler("9", eigen="leihe_ein", leihe_bis="2029-06-30")], {"ST": {"9": 3}})
    k = lage.kaderplan(None, None, d, {"9": {"option": option, "tendenz": tendenz, "betrag_mio": 4.5}})
    st = next(g for g in k["gruppen"] if g["gruppe"] == "Sturm")
    assert [s["anzahl"] for s in st["saisons"]] == ([1, 1, 1] if bleibt else [1, 0, 0])
    assert k["kaufsumme_mio"] == (4.5 if bleibt else 0) and k["leihen"][0]["starts"] == 3
