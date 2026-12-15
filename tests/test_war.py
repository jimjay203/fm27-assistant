import pandas as pd
import pytest
import war


def _cfg():
    return {"baseline_perzentil": 50, "punkte_je_tor": 0.27, "tore_je_sieg": 11, "min_gruppe": 3,
            "min_minuten_pool": 450, "min_minuten_spieler": 90,
            "gruppen": {"ST": {"positionen": [{"pos": "ST"}], "bausteine": {"npxg": 1.0, "xa": 1.0}}}}


def test_gar_par_war():
    df = pd.DataFrame({"position": ["ST (C)"] * 4, "minutes": [900, 900, 900, 1800],
                       "npxg": [3.0, 4.5, 6.0, 18.0], "xa": [0.0, 0.0, 0.0, 0.0]})
    r = war.berechne(df, _cfg())
    # Beitrag je 90: 0,3 / 0,45 / 0,6 / 0,9 ; Median 0,525
    assert r["baseline"].iloc[0] == pytest.approx(0.525)
    assert r["gar"].iloc[3] == pytest.approx((0.9 - 0.525) * 20)
    assert r["par"].iloc[3] == pytest.approx(r["gar"].iloc[3] * 0.27)
    assert r["war"].iloc[3] == pytest.approx(r["gar"].iloc[3] / 11)


def test_kleine_gruppe_ohne_baseline():
    df = pd.DataFrame({"position": ["ST (C)"], "minutes": [900], "npxg": [3.0], "xa": [0.0]})
    assert war.berechne(df, _cfg())["war"].isna().all()
