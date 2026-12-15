import diagnose
import pandas as pd

CFG = {"min_spiele": 3, "fenster": 10, "xg_pro_schuss_min": 0.10, "tore_unter_xg": 0.8,
       "gegentore_ueber_xga": 1.25, "min_minuten_gruppe": 300}


def _spiele(n, **kw):
    base = {"xg_for": 1.0, "xg_against": 1.0, "goals_for": 1, "goals_against": 1, "shots_for": 20}
    return pd.DataFrame([{**base, **kw}] * n)


def test_zu_wenig_spiele_nicht_belastbar():
    assert diagnose.team_befunde(_spiele(2), CFG)[0][1] == "nicht belastbar"


def test_xg_pro_schuss_und_torwart():
    b = diagnose.team_befunde(_spiele(4, goals_against=3), CFG)
    texte = " ".join(x[1] for x in b)
    assert "Chancenqualität" in texte and "Torwart" in texte


def test_gruppe_alle_vs_einzelne():
    res = pd.DataFrame({"own": [True] * 4, "d90": [-0.1, -0.2, 0.1, -0.3], "minutes": [900] * 4,
                        "gruppe": ["ST", "ST", "OM", "OM"], "name": list("abcd")})
    g = diagnose.gruppen_befunde(res, CFG).set_index("gruppe")["diagnose"]
    assert g["ST"].startswith("alle unter") and "d" in g["OM"] and g["OM"].startswith("einzelne")
