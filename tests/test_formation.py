"""Gegnerbereinigte Formationsanalyse (scripts/formation.py)."""

import common
import formation
import pandas as pd
import pytest


def test_bereinigung_botosani_beispiel():
    sp = pd.DataFrame([{"opponent": "FC Botoșani", "xg_for": 2.40, "xg_against": 0.85, "home_away": "H",
                        "formation": "4-4-2"}])
    tab = pd.DataFrame([{"team": "FC Botoșani", "spiele": 21, "xg_for": 28.50, "xg_against": 23.84}])
    r = formation.bereinigen(sp, tab).iloc[0]
    assert r["e_for"] == pytest.approx(1.072)
    assert r["e_against"] == pytest.approx((28.50 - 0.85) / 20)
    assert r["d_for"] == pytest.approx(2.40 - 1.072)
    assert r["d_net"] == pytest.approx(r["d_for"] + r["d_against"])


def test_fehlender_gegner_und_n1_bleiben_nan():
    sp = pd.DataFrame([{"opponent": "A", "xg_for": 1, "xg_against": 1}, {"opponent": "B", "xg_for": 1, "xg_against": 1}])
    tab = pd.DataFrame([{"team": "B", "spiele": 1, "xg_for": 1.0, "xg_against": 1.0}])
    assert formation.bereinigen(sp, tab)["d_net"].isna().all()


def test_zusammenfassen_warnt_bei_wenig_spielen():
    df = pd.DataFrame({"formation": ["x"] * 2, "d_for": [1, 0.0], "d_against": [0, 0.0], "d_net": [1, 0.0],
                       "e_against": [1, 1.0], "home_away": ["H", "A"]})
    r = formation.zusammenfassen(df)
    assert r.loc["x", "spiele"] == 2 and r.loc["x", "hinweis"] == "zu wenig Spiele"


def test_import_roundtrip(tmp_path):
    csv = tmp_path / "t.csv"
    csv.write_text("Team;Spiele;xG;xG gegen\nA;10;12,5;9,0\n", encoding="utf-8")
    conn = common.connect(":memory:")
    assert formation.importiere(conn, "s", csv, "2027-01-01") == 1
    t, d = formation.lade_tabelle(conn, "s")
    assert d == "2027-01-01" and t.iloc[0]["xg_for"] == 12.5


def test_tier_minuten_je_stufe():
    import ligen

    lg = ligen.Ligen.laden()
    assert lg.min_minuten("Bundesliga (Deutschland)") == 2000
    assert lg.min_minuten("Bundesliga (Deutschland)", winter=True) == 1000
    assert lg.min_minuten("Unbekannte Liga XY") is None


def _f3(zeilen):
    pf = ["Frame", "RegularContentFrame", "xg-table", "table", "View", "XGTablePoints"]
    t = []
    for i, (team, w) in enumerate(zeilen):
        y = 187 + 24 * i
        t.append({"text": f'<link="0">{team}</link>', "x": 308, "y": y, "pfad": ["xg-table", "ClubVisible"]})
        t.append({"text": str(i + 1), "x": 40, "y": y, "pfad": ["xg-table", "View"]})
        for k, v in enumerate(w):
            t.append({"text": v, "x": 1216 + 60 * k + (k > 1) * 100, "y": y - 3, "pfad": pf})
        t.append({"text": "99,9", "x": 1300, "y": y - 3, "pfad": ["fremd"]})  # Überlagerung, kein xg-table
    return {"texte": t}


def test_f3_xg_tabelle(tmp_path):
    import json

    pf = tmp_path / "x.json"
    pf.write_text(json.dumps(_f3([("Palermo", ["32,27", "+0,27", "19,79", "+8,79", "42,90", "-7,10"]),
                                  ("Avellino", ["50,68", "-10,32", "33,55", "+0,55", "42,69", "-15,31"])])), encoding="utf-8")
    z = formation.lese_xg_tabelle_f3(pf)
    assert z[0]["team"] == "Palermo" and z[0]["xg_for"] == 32.27 and z[0]["xg_against"] == 19.79
    conn = common.connect(":memory:")
    assert formation.importiere_f3(conn, "s", pf, "2027-02-17") == 2
    t, _ = formation.lade_tabelle(conn, "s")
    assert (t["spiele"] == 0).all()


def test_f3_ligatabelle_spiele(tmp_path):
    import json

    pf = tmp_path / "t.json"
    kopf = {"text": "Sp", "x": 1390, "y": 164, "pfad": ["has-no-groups", "table", "ScrollView_Headers"]}
    team = {"text": '<link="0">Palermo</link>', "x": 157, "y": 212, "pfad": ["table", "View", "ClubLink"]}
    zahl = {"text": "25", "x": 1384, "y": 210, "pfad": ["has-no-groups", "table", "View"]}
    pf.write_text(json.dumps({"texte": [kopf, team, zahl]}), encoding="utf-8")
    assert formation.lese_tabelle_f3(pf) == {"Palermo": 25}
