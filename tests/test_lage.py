"""Kaderplaner V2: Ableitungen (spielstand.py) und Auswertung (lage.py) mit synthetischen Daten."""

import json
import sqlite3
from collections import Counter

import common
import lage
import pytest
import spielstand
import webapp
from fastapi.testclient import TestClient

SLOTS = {
    "TW": {"position": "TW", "x": 50, "y": 92}, "IV l": {"position": "IV", "x": 35, "y": 75},
    "IV r": {"position": "IV", "x": 65, "y": 75}, "FVR": {"position": "FV", "x": 88, "y": 50},
    "ST": {"position": "ST", "x": 50, "y": 10},
}  # fmt: skip
CFG = common.load_yaml("lage.yaml")


def spieler(uid, position="ST (C)", **k):
    basis = {"uid": uid, "name": f"Name {uid}", "alter": 24, "position": position, "eigen": "kader", "verein": "Wir",
             "vertrag": "2035-06-30", "leihe_bis": None, "minuten": 500, "note": 6.8, "tore": 1, "vorlagen": 0,
             "xg": 1.0, "xa": 0.5, "xgp": None, "gegentore": None, "score": {}, "key": {}}  # fmt: skip
    return {**basis, **k}


def daten(sp, starts=None, spiele=None):
    return lage.Daten(cfg=CFG, formation="Test", slots=SLOTS, spieler={s["uid"]: s for s in sp}, spiele=spiele or {},
                      plan={}, starts={s: Counter((starts or {}).get(s, {})) for s in SLOTS}, heute="2028-10-22")  # fmt: skip


# ---------------------------------------------------------------------- lage.py


@pytest.mark.parametrize("slot, position, passt", [
    ("TW", "GK", True), ("IV l", "D (RC)", True), ("IV l", "D (R)", False), ("FVR", "D (R)", True),
    ("FVR", "WB (L)", False), ("ST", "AM (RL), ST (C)", True), ("IV r", "V (Z)", True), ("ST", None, False),
])  # fmt: skip
def test_passt_position(slot, position, passt):
    assert lage.passt_position(SLOTS[slot], position) is passt


def test_slots_zuordnen_unabhaengig_von_teamhoehe():
    # Formation nach y (0 = vorn); Mitschnitt nach Tiefe (hoch = vorn), dazu anderer Maßstab
    elf = {n: [s["x"] * 0.6, 100 - s["y"] * 0.5, s["x"] * 0.5, 80 - s["y"] * 0.5] for n, s in SLOTS.items()}
    assert lage.slots_zuordnen(elf, SLOTS) == {n: n for n in SLOTS}
    elf.pop("ST")
    assert lage.slots_zuordnen(elf, SLOTS) == {}


@pytest.mark.parametrize("delta, bis, urteil", [
    (0.30, "2028-10-01", "wächst"), (0.12, "2028-10-01", "knapp"), (0.05, "2028-10-01", "stagniert"),
    (0.00, "2028-07-20", "neu"),
])  # fmt: skip
def test_trend(delta, bis, urteil):
    v = [{"datum": "2028-07-01", "index": 10.0}, {"datum": bis, "index": 10.0 + delta}]
    assert lage.trend(v, CFG["entwicklung"])["urteil"] == urteil
    assert lage.trend(v[:1], CFG["entwicklung"])["urteil"] == "neu"


def test_namen_nur_aus_dem_eigenen_save():
    conn = sqlite3.connect(":memory:")
    conn.executescript("""CREATE TABLE snapshots(id, save); CREATE TABLE player_info(snapshot_id, player_uid, field, text);
        INSERT INTO snapshots VALUES(1, 'a'), (2, 'b');
        INSERT INTO player_info VALUES(1, '7', 'name_live', 'Florian Hellstern'), (2, '7', 'name_live', 'Florian Jasim');""")
    assert lage._namen(conn, "a", ["7"]) == {"7": "Florian Hellstern"}


def test_kader_auswahl_nennt_passende_slots():
    d = daten([spieler("a", "D (R), WB (R)"), spieler("b", "GK")], {"ST": {"a": 1}})
    assert {z["uid"]: z["slots"] for z in lage.kader_auswahl(d)} == {"a": ["FVR", "ST"], "b": ["TW"]}


def test_kaderplan_vertrag_und_leihen():
    sp = [
        spieler("bleibt"), spieler("endet", vertrag="2029-06-30"),
        spieler("gast", eigen="leihe_ein", leihe_bis="2029-07-01"),
        spieler("verliehen", eigen="leihe_aus", leihe_bis="2029-07-01"),
    ]  # fmt: skip
    d = daten(sp, {"ST": {s["uid"]: 1 for s in sp}})
    k = lage.kaderplan(None, None, d)
    assert k["saisons"] == ["2028/29", "2029/30", "2030/31"]
    st = next(g for g in k["gruppen"] if g["gruppe"] == "Sturm")
    uids = lambda i, art: {s["uid"] for s in st["saisons"][i][art]}
    assert uids(0, "da") == {"bleibt", "endet", "gast"}
    assert uids(1, "weg") == {"endet", "gast"} and uids(1, "neu") == {"verliehen"}
    assert uids(2, "da") == {"bleibt", "verliehen"} and st["fehlt"] == [0, 0, 0]
    assert next(g for g in k["gruppen"] if g["gruppe"] == "Torwart")["fehlt"] == [2, 2, 2]


def test_befund_wechsel_braucht_minuten_und_abstand():
    a, b = spieler("a", note=6.5), spieler("b", note=7.1)
    starts = {"ST": {"a": 5, "b": 3}}
    assert [x["id"] for x in lage.befunde_wechsel(daten([a, b], starts), {"ST": "a"})] == ["wechsel-st"]
    b["minuten"] = 100
    assert lage.befunde_wechsel(daten([a, b], starts), {"ST": "a"}) == []


def test_naechste_zaehlt_heutiges_spiel_bis_es_mitgeschnitten_ist():
    d = daten([])
    d.plan = {d.heute: {"gegner": "Atalanta", "tore": None, "wettbewerb": "Serie A"}}
    assert [s["gegner"] for s in lage.naechste(d)] == ["Atalanta"]
    d.spiele = {d.heute: {}}
    assert lage.naechste(d) == []


LOG = "# Log\r\n\r\n| Datum | Bereich | Entscheidung | Kriterium | Prüfen | Ergebnis |\r\n|---|---|---|---|---|---|\r\n| 2028-09-01 | Taktik | alt | x | y | erledigt |\r\n\r\nNotiz\r\n"


@pytest.fixture
def log(tmp_path, monkeypatch):
    monkeypatch.setattr(common, "save_dir", lambda save: tmp_path)
    pfad = tmp_path / "log.md"
    pfad.write_bytes(LOG.encode())
    return pfad


def test_log_eintragen(log):
    e = {"bereich": "Taktik", "entscheidung": "A | B\nneu", "kriterium": "k", "pruefen": "2028-11-12"}
    lage.log_eintragen("x", "2028-10-22", e)
    roh = log.read_bytes().decode()
    assert "| 2028-10-22 | Taktik | A / B neu | k | 2028-11-12 | offen |\r\n\r\nNotiz\r\n" in roh
    assert [z["entscheidung"] for z in lage.entscheidungen("x")] == ["A / B neu"]
    for falsch in ({**e, "kriterium": " "}, None):
        with pytest.raises(SystemExit):
            lage.log_eintragen("x", "2028-10-22" if falsch else "heute", falsch or e)
    assert log.read_bytes().decode() == roh


# ---------------------------------------------------------------------- spielstand.py


def zeile(y, datum, gegner, ort, ergebnis):
    werte = {"zeit": "20:45", "gegner": gegner, "ort": ort, "ergebnis": ergebnis, "wettbewerb": "Serie A"}
    return [{"text": datum, "x": 100, "y": y}] + [
        {"text": t, "x": 100 + spielstand.SPALTEN[n], "y": y + 1} for n, t in werte.items()]


def test_lese_spielplan_aus_eigener_sicht():
    stoerer = {"text": "Overlay", "x": 330, "y": 50}  # gleiche Höhe, falsche Spalte
    p = spielstand.lese_spielplan([stoerer, *zeile(50, "So 22 Okt 2028", "Verona", "A", "1 - 3"),
                                   *zeile(80, "Do 26 Okt 2028", "Atalanta", "H", "")])  # fmt: skip
    assert p["2028-10-22"]["tore"] == [3, 1] and p["2028-10-22"]["gegner"] == "Verona"
    assert p["2028-10-26"]["tore"] is None


def test_passt_zum_save():
    plan = {f"2028-09-0{i}": {"gegner": f"Team {i}"} for i in range(1, 5)}
    logs = {d: s["gegner"] for d, s in plan.items()}
    assert spielstand.passt_zum_save(plan, logs)
    assert not spielstand.passt_zum_save(plan, dict.fromkeys(logs, "Andere"))
    assert not spielstand.passt_zum_save(plan, {})


def test_f3_spielplan_wird_spaeter_uebernommen(tmp_path, monkeypatch):
    """Ohne genug Mitschnitte zurückstellen statt verwerfen; andere Saves nie übernehmen."""
    conn = sqlite3.connect(":memory:")
    conn.execute("CREATE TABLE spiel_logs(save, datum, gegner)")
    (tmp_path / "2026-01-01.json").write_text('"FixturesTable"', encoding="utf-8")
    texte = [t for i in range(1, 5) for t in zeile(50 * i, f"So {i} Okt 2028", f"Team {i}", "H", "1 - 0")]
    monkeypatch.setattr(spielstand.taktik_quellen, "_texte", lambda p: texte)
    lauf = lambda save: spielstand.f3_uebernehmen(conn, save, "Wir", tmp_path)
    assert lauf("a") == {"spiele": 0, "tabellen": 0, "zurueckgestellt": 1}
    for i in range(1, 5):
        conn.execute("INSERT INTO spiel_logs VALUES('a', ?, ?), ('b', ?, 'Andere')", (f"2028-10-0{i}", f"Team {i}") + (f"2028-10-0{i}",))
    assert lauf("a")["spiele"] == 4 and lauf("a") == {"spiele": 0, "tabellen": 0, "zurueckgestellt": 0}
    assert lauf("b") == {"spiele": 0, "tabellen": 0, "zurueckgestellt": 0}


def test_lesen_schreiben_je_save():
    conn = sqlite3.connect(":memory:")
    spielstand.schreiben(conn, "a", "spiel", "2028-09-01", {"n": 1})
    spielstand.schreiben(conn, "a", "spiel", "2028-09-01", {"n": 2})
    assert spielstand.lesen(conn, "a", "spiel") == {"2028-09-01": {"n": 2}}
    assert spielstand.lesen(conn, "b", "spiel") == {}


@pytest.mark.parametrize("tag, beginn", [("2028-10-22", "2028-07-01"), ("2029-05-01", "2028-07-01")])
def test_saisonbeginn(tag, beginn):
    assert spielstand.saisonbeginn(tag) == beginn


# ---------------------------------------------------------------------- Routen


def test_v2_seiten_und_log(log):
    import ligen
    import planer
    from conftest import MINI_FORMATIONEN, mini_df, mini_rk

    def laden(e):
        ctx = planer.kontext_bauen(mini_df(), mini_rk(), ligen.Ligen.laden(), {"min_minuten": 900}, MINI_FORMATIONEN)
        ctx.db, ctx.save = True, "t"
        return ctx

    c = TestClient(webapp.create_app(laden, {"quelle": "db", "pool_min_stufe": "Gut", "anker_min_n": 100}))
    html = c.get("/v2").text
    for datei in ("app.js", "hilfe.js", "style.css"):
        assert f"/static/v2/{datei}" in html and c.get(f"/static/v2/{datei}").status_code == 200
    e = {"datum": "2028-10-22", "bereich": "Taktik", "entscheidung": "x", "kriterium": "y", "pruefen": "z"}
    assert c.post("/api/v2/log", json=e).status_code == 200
    r = c.post("/api/v2/log", json={**e, "entscheidung": " "})
    assert r.status_code == 400 and "ausgefüllt" in json.dumps(r.json(), ensure_ascii=False)


def test_v2_nach_stand_holen_neu_gerechnet(monkeypatch):
    """„Alles aktualisieren“: Der neue Kontext muss bei /api/v2/lage ankommen; live fehlt der Verein im Stand."""
    import ligen
    import planer
    from conftest import MINI_FORMATIONEN, mini_df, mini_rk

    stand = {"datum": "2028-10-20"}

    def laden(e):
        ctx = planer.kontext_bauen(mini_df(), mini_rk(), ligen.Ligen.laden(), {"min_minuten": 900}, MINI_FORMATIONEN)
        ctx.db, ctx.save, ctx.db_path = True, "t", ":memory:"
        ctx.stand["datum"] = stand["datum"]
        return ctx

    monkeypatch.setattr(lage, "daten", lambda ctx, conn: ctx)
    monkeypatch.setattr(lage, "lage", lambda ctx, conn, d: {"datum": ctx.stand["datum"], "verein": lage.eigener_verein(ctx)})
    monkeypatch.setattr(lage, "talente", lambda *a: {})
    monkeypatch.setattr(lage, "kaderplan", lambda *a: {})
    monkeypatch.setattr(lage, "entscheidungen", lambda save: [])
    holen = lambda: stand.update(datum="2028-10-26") or {}
    c = TestClient(webapp.create_app(laden, {"quelle": "db", "pool_min_stufe": "Gut", "anker_min_n": 100}, holen=holen))
    assert c.get("/api/v2/lage").json() | {"datum": "2028-10-20", "verein": "Wir"} == c.get("/api/v2/lage").json()
    assert c.post("/api/stand_holen", json={}).status_code == 200
    assert c.get("/api/v2/lage").json()["datum"] == "2028-10-26"


@pytest.mark.parametrize("position, rechts, links", [
    ("D (R), WB (R)", True, False), ("WB (L)", False, True), ("D (RL)", True, True), ("D (LC), WB (L)", False, True),
    ("V (R)", True, False), ("D (L), M (R)", False, True), ("DM", False, False),
])  # fmt: skip
def test_suche_seite(position, rechts, links):
    import planer

    regeln = [{"pos": "WB"}, {"pos": "D", "seiten": ["R", "L"]}]
    assert (planer.auf_seite(position, regeln, "R"), planer.auf_seite(position, regeln, "L")) == (rechts, links)


def test_suche_filtert_seite():
    import ligen
    import planer
    from conftest import MINI_FORMATIONEN, mini_df, mini_rk

    df = mini_df()
    df["position"] = ["ST (R)" if i % 2 else "ST (L)" for i in range(len(df))]
    ctx = planer.kontext_bauen(df, mini_rk(), ligen.Ligen.laden(), {"min_minuten": 900}, MINI_FORMATIONEN)
    alle = planer.suche(ctx, "Mit", "Ohne", planer.Suche())["n_treffer"]
    r = planer.suche(ctx, "Mit", "Ohne", planer.Suche(seite="R"))
    assert 0 < r["n_treffer"] < alle and all(z["position"] == "ST (R)" for z in r["treffer"])
