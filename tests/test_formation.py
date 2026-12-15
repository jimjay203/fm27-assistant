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
