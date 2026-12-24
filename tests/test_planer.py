"""Kaderplaner: Formationen-Konsistenz, Rollenoptionen, Slot-Bewertung, Aufstellung, DB-Adapter."""

import importlib.util
from pathlib import Path
from types import SimpleNamespace

import benchmark as b
import common
import ligen
import numpy as np
import pandas as pd
import planer
import pytest
import rollen
from conftest import mini_rk

RK = common.load_yaml("rollen_kpis.yaml")
FORM = common.load_yaml("formationen.yaml")
SLOTS = common.load_taktik("werder")["slots"]
POS = common.load_yaml("rollen_positionen.yaml")["positionen"]
FIX = Path(__file__).parent / "fixtures" / "echt"


# ------------------------------------------------------------------ Konfiguration


def test_formationen_sind_vollstaendig_und_passen_zu_den_positionen():
    assert FORM["standard"] in FORM["formationen"]
    for name, f in FORM["formationen"].items():
        slots = f["slots"]
        assert len(slots) == 11, name
        assert sum(s["position"] == "TW" for s in slots.values()) == 1, name
        for sn, s in slots.items():
            assert s["position"] in POS, (name, sn)
            opt = planer.slot_optionen(RK, POS, s)
            assert opt["mit"] and opt["ohne"], (name, sn)
            assert 0 <= s["x"] <= 100 and 0 <= s["y"] <= 100


def test_rollen_je_position_existieren_und_passen_zur_phase():
    for pos, e in POS.items():
        assert e.get("quelle"), pos
        for phase in ("mit", "ohne"):
            assert len(e[phase]) == len(set(e[phase])), (pos, phase)
            for n in e[phase]:
                r = RK["rollen"].get(rollen.aufloesen(n, RK))
                assert r, (pos, n)
                assert r["phase"] in (phase, "std"), (pos, phase, n)


def test_zm_hat_die_rollen_aus_fm27():
    # Screenshot FM27, M (Z), mit Ball (Jimmy, 2026-11-22)
    zm = POS["ZM"]["mit"]
    for n in ("Offensiver Mittelfeldspieler", "Vorgeschobener Spielmacher", "Weiter Achter",
              "Halbraumspieler", "Spielmacher"):  # fmt: skip
        assert n in zm


def test_vorbelegung_standard_kommt_aus_taktik_slots():
    ctx = SimpleNamespace(rk=RK, formationen=FORM, slots_taktik=SLOTS, positionen=POS)
    meta = planer.formationen_meta(ctx)
    slots = meta[FORM["standard"]]["slots"]
    assert set(slots) == set(SLOTS)
    for sn, s in SLOTS.items():
        assert (slots[sn]["mit"], slots[sn]["ohne"]) == (s["mit"], s["ohne"]), sn
    # andere Formationen: erste Standardrolle (phase std) der Position
    assert meta["4-3-3"]["slots"]["ST"]["mit"] == "Mittelstürmer"
    assert meta["4-3-3"]["slots"]["ZM r"]["mit"] == "Zentraler Mittelfeldspieler"


def test_bedingte_rollen_stehen_in_den_listen():
    regeln = {"seite", "dreierkette_seite", "mehrere_dm"}
    for pos, e in POS.items():
        for phase, b in (e.get("bedingt") or {}).items():
            for n, regel in b.items():
                assert n in e[phase], (pos, phase, n)
                assert regel in regeln, (pos, phase, n, regel)


def _meta_optionen():
    ctx = SimpleNamespace(rk=RK, formationen=FORM, slots_taktik=SLOTS, positionen=POS)
    meta = planer.formationen_meta(ctx)
    return lambda form, slot, phase: meta[form]["slots"][slot]["optionen"][phase]


def test_rollen_je_slot_wie_im_spiel():
    # FM27-Slot-Tabelle (fm-tactics-lab fm27_role_contexts): Kontextregeln
    opt = _meta_optionen()
    hv = "Halbraumverteidiger"
    assert hv not in opt("4-4-2", "IV r", "mit") and hv not in opt("4-4-2", "IV r", "ohne")
    assert hv in opt("3-5-2", "IV r", "mit") and "Stoppender Halbraumverteidiger" in opt("3-5-2", "IV l", "ohne")
    assert hv not in opt("3-5-2", "IV z", "mit")
    assert "Pressender Sechser" not in opt("4-3-3", "DM", "ohne")
    assert "Box-to-Box-Spieler" not in opt("4-3-3", "DM", "mit")
    assert "Pressender Sechser" in opt("4-2-3-1", "DM Svanberg", "ohne")
    assert "Box-to-Box-Spieler" in opt("4-2-3-1", "DM Svanberg", "mit")
    assert "Inverser Außenstürmer" not in opt("4-4-2", "RM", "mit")
    assert "Äußerer Mittelfeldspieler" not in opt("4-3-3", "AS r", "mit")
    assert "Ausweichender Umschaltstürmer" not in opt("4-3-3", "ST", "ohne")
    assert "Ausweichender Umschaltstürmer" in opt("4-4-2", "ST r", "ohne")
    assert "Weiter Achter" in opt("4-3-3", "ZM r", "mit")
    assert "Weiter Achter" not in opt("5-3-2", "ZM z", "mit")


def test_slot_kontext_mitte_und_seite():
    slots = {
        "a": {"position": "IV", "x": 26}, "b": {"position": "IV", "x": 50}, "c": {"position": "IV", "x": 74},
        "d": {"position": "DM", "x": 50}, "e": {"position": "ST", "x": 40}, "f": {"position": "ST", "x": 60},
    }  # fmt: skip
    k = planer.slot_kontext(slots)
    assert k["a"] == k["c"] == {"seite", "dreierkette_seite"}
    assert k["b"] == set() and k["d"] == set()
    assert k["e"] == k["f"] == {"seite", "dreierkette_seite"}


def test_unbekannte_position_wird_gemeldet():
    with pytest.raises(SystemExit, match="fehlt in config/rollen_positionen.yaml"):
        planer.slot_optionen(RK, POS, {"position": "XY"})


def test_rollenoptionen_nach_phase_und_mit_aliasnamen():
    opt = planer.rollen_optionen(mini_rk(), ["st"])
    assert opt == {"mit": ["Mit", "Neuer Name"], "ohne": ["Ohne"]}
    iv = planer.rollen_optionen(RK, ["iv"])
    assert "Spielaufbauender Innenverteidiger" in iv["mit"]
    assert "Spielaufbauender Innenverteidiger" not in iv["ohne"]
    assert "Innenverteidiger" in iv["mit"] and "Innenverteidiger" in iv["ohne"]  # std: beide Phasen


# ------------------------------------------------------------------ Bewertung


def test_plan_setzt_niemanden_doppelt_und_zeigt_nur_echte_verbesserungen(mini_ctx):
    p = planer.plan(mini_ctx, "2er", {}, planer.Filter())
    elf = p["elf"]
    assert sorted(elf.values()) == ["A", "B"]  # C hat zu wenige Minuten; A und B je einmal
    for s in p["slots"].values():
        basis = s["basis"]
        assert basis is not None
        assert s["verbesserungen"], "es gibt bessere Kandidaten"
        assert all(z["paar_gew"] > basis and z["delta"] > 0 for z in s["verbesserungen"])
        deltas = [z["delta"] for z in s["verbesserungen"]]
        assert deltas == sorted(deltas, reverse=True)
        assert len(s["verbesserungen"]) <= planer.Filter().top_kandidaten
        assert {o["uid"] for o in s["ohne_wertung"]} == {"C"}
        assert "Min." in s["ohne_wertung"][0]["grund"]
    # Slot mit B (schwächer) hat mehr Verbesserungen als der Slot mit A
    nach_uid = {elf[sn]: s["n_verbesserungen"] for sn, s in p["slots"].items()}
    assert nach_uid["B"] > nach_uid["A"]


def test_filter_alter_und_marktwert_greifen(mini_ctx):
    f = planer.Filter(max_alter=25, max_wert_mio=30, top_kandidaten=1000)
    p = planer.plan(mini_ctx, "2er", {}, f)
    zeilen = [z for s in p["slots"].values() for z in s["verbesserungen"]]
    assert zeilen
    assert all(z["age"] <= 25 and z["value"] <= 30e6 for z in zeilen)


def test_baustein_detail_und_aliasrolle(mini_ctx):
    p = planer.plan(
        mini_ctx, "2er", {"ST r": {"mit": "Neuer Name", "ohne": "Ohne"}}, planer.Filter()
    )
    s = p["slots"]["ST r"]
    assert s["gewertet_als"]["mit"] == "Mit"
    z = s["eigene"][0]
    assert set(z["bausteine"]["mit"]) == {"tore"} and set(z["bausteine"]["ohne"]) == {"fouls"}


def test_unpassende_rolle_und_formation_werden_abgelehnt(mini_ctx):
    with pytest.raises(SystemExit, match="passt nicht"):
        planer.plan(mini_ctx, "2er", {"ST r": {"mit": "Ohne"}}, planer.Filter())
    with pytest.raises(SystemExit, match="Formation"):
        planer.plan(mini_ctx, "9-9-9", {}, planer.Filter())
    with pytest.raises(SystemExit, match="Liga-Stufe"):
        planer.plan(mini_ctx, "2er", {}, planer.Filter(min_stufe="Weltklasse"))


def test_luecken_benennen_fehlende_statistik(mini_ctx):
    df = mini_ctx.df.drop(columns=["f"])
    ctx = planer.kontext_bauen(
        df, mini_ctx.rk, mini_ctx.lg, {"min_minuten": 900}, mini_ctx.formationen
    )
    assert ctx.luecken["st"]["statistiken"] == {"f": "fehlt in den Daten"}
    lu = planer.slot_luecken(ctx, "Mit", "Ohne")
    assert {"phase": "ohne", "rolle": "Ohne", "baustein": "fouls", "entfaellt": True,
            "statistiken": {"f": "fehlt in den Daten"}} in lu  # fmt: skip
    # ohne Baustein keine Wertung ohne Ball -> kein Paar-Score -> niemand bewertbar
    p = planer.plan(ctx, "2er", {}, planer.Filter())
    assert all(s["gesetzt"] is None for s in p["slots"].values())
    # leere Kandidatenmenge + Ligafilter: kein Absturz (Regression rollen.kandidaten_slot)
    p = planer.plan(ctx, "2er", {}, planer.Filter(min_stufe="Gut"))
    assert all(s["n_kandidaten"] == 0 for s in p["slots"].values())


def test_aufstellung_ueberspringt_verliehene():
    eigene = {
        "S1": pd.DataFrame({"uid": ["X", "Y"], "paar_gew": [90.0, 50.0], "eigen": ["leihe_aus", "kader"]}),
        "S2": pd.DataFrame({"uid": ["Y"], "paar_gew": [60.0], "eigen": ["kader"]}),
    }  # fmt: skip
    assert planer.aufstellung(eigene) == {"S1": None, "S2": "Y"}


def test_aufstellung_nach_einsaetzen_mit_seite_und_rueckfall_auf_score():
    meta = {
        "IV l": {"position": "IV", "x": 37, "y": 78}, "IV r": {"position": "IV", "x": 63, "y": 78},
        "LV": {"position": "AV", "x": 12, "y": 72}, "TW": {"position": "TW", "x": 50, "y": 92},
    }  # fmt: skip
    ivs = pd.DataFrame({"uid": ["A", "B", "C"], "paar_gew": [90.0, 50.0, 40.0], "eigen": ["kader"] * 3})
    eigene = {
        "IV l": ivs, "IV r": ivs,
        "LV": pd.DataFrame({"uid": ["A", "D"], "paar_gew": [95.0, 30.0], "eigen": ["kader"] * 2}),
        "TW": pd.DataFrame({"uid": ["T", "S"], "paar_gew": [60.0, 50.0], "eigen": ["kader"] * 2}),
    }  # fmt: skip
    links, rechts, ohne = (1 << 28) | (1 << 12), (1 << 29) | (1 << 12), 1 << 12  # V (Z) = Bit 12 (+Seite)
    info = {
        "B": pd.DataFrame({"position": ["V (Z)"] * 3, "position_bits": [rechts] * 3, "minuten": [90, 90, 90]}),
        "C": pd.DataFrame({"position": ["V (Z)"] * 3, "position_bits": [links, links, ohne], "minuten": [90, 90, 90]}),
        "D": pd.DataFrame({"position": ["V (L)"] * 3, "position_bits": [1 << 11] * 3, "minuten": [90, 90, 90]}),
        "S": pd.DataFrame({"position": ["TW"], "position_bits": [1 << 8], "minuten": [90]}),  # zu wenig
    }  # fmt: skip
    elf, grund = planer.aufstellung_einsaetze(eigene, meta, info)
    # B spielte rechts, C links; A (bester Score) ohne Einsätze -> nicht gesetzt, D statt A links hinten;
    # S hat nur 90 Min. im Tor -> TW nach Score (T)
    assert elf == {"IV l": "C", "IV r": "B", "LV": "D", "TW": "T"}
    assert grund["IV r"] == {"art": "einsaetze", "minuten": 270, "spiele": 3, "position": "V (Z)"}
    assert grund["TW"] == {"art": "score"}


# ------------------------------------------------------------------ Datenbasis und DB-Adapter


def test_datenbasis_wie_bisher_im_reader():
    assert b.datenbasis("ST (Z)", 900, {"distanz_km": 100.0, "sprints_p90": 20}) == "voll"
    assert b.datenbasis("ST (Z)", 900, {"distanz_km": 50.0, "sprints_p90": 20}) == "reduziert"
    assert b.datenbasis("ST (Z)", 900, {"distanz_km": 100.0}) == "reduziert"
    assert b.datenbasis("ST (Z)", 0, {"distanz_km": 100.0, "sprints_p90": 1}) == "reduziert"
    assert b.datenbasis("ST (Z)", 900, {"distanz_km": np.nan, "sprints_p90": 1}) == "reduziert"
    assert b.datenbasis("TW", 900, {"par_pct": 70.0}) == "voll"
    assert b.datenbasis("TW", 900, {"par_pct": np.nan, "distanz_km": 100.0}) == "reduziert"


def test_ligen_trennen_gleichnamige_ligen_ueber_das_land():
    lg = ligen.Ligen.laden()
    de, at = lg.stufe("Bundesliga (Deutschland)"), lg.stufe("Bundesliga (Österreich)")
    assert de and at and lg.stufe_index(de) < lg.stufe_index(at)
    assert lg.stufe("Serie A (Italien)") is not None  # Exportname, kein Live-Alias nötig
    assert lg.stufe("Bundesliga") == de  # Live-Name über den Alias wie bisher
    df = pd.DataFrame(
        {"league": ["Bundesliga", "Bundesliga", None], "club_country": ["Österreich", None, "X"]}
    )
    out = ligen.mit_land(df)
    assert out[:2].tolist() == ["Bundesliga (Österreich)", "Bundesliga"] and pd.isna(out[2])


def test_benchmark_load_db_nutzt_liga_mit_land():
    fi, c = _fm_import(), common.connect(":memory:")
    for f in ("2026-10-11_kader.csv", "2026-10-11_suche_stuermer.csv", "2027-01-14_kader.csv"):
        fi.import_file(c, "test", FIX / f, common.load_yaml("spalten.yaml"), warn=lambda m: None)
    df = b.load_db(c, "test")
    # nur der neueste Kader-Snapshot: Füllkrug steht nur im alten Kader
    assert "Niclas Füllkrug" not in set(df["name"]) and "Karl Hein" in set(df["name"])
    assert df.attrs["snapshots"] == {"kader": "2027-01-14", "suche": "2026-10-11"}
    assert df.attrs["date"] == "2027-01-14"
    lg = ligen.Ligen.laden()
    wien = df[df["club"] == "Austria Wien"]
    assert wien["league"].iat[0] == "Bundesliga (Österreich)"
    assert lg.stufe(wien["league"].iat[0]) == lg.stufe("Bundesliga (Österreich)")
    assert df.loc[df["club"].isin(["Bahia", "Botafogo"]), "league"].map(lg.stufe).notna().all()
    assert set(df["datenbasis"]) <= {"voll", "reduziert"}  # nicht mehr "unbekannt"
    erwartet = [b.datenbasis(r.position, r.minutes, r._asdict()) for r in df.itertuples()]
    assert df["datenbasis"].tolist() == erwartet


def _fm_import():
    spec = importlib.util.spec_from_file_location(
        "fm_import", common.ROOT / "scripts" / "import.py"
    )
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_daten_db_nimmt_letzten_kader_und_letzte_suche():
    fi, c = _fm_import(), common.connect(":memory:")
    cfg = common.load_yaml("spalten.yaml")
    for f in ("2026-10-11_kader.csv", "2026-10-11_suche_stuermer.csv", "2027-01-14_kader.csv"):
        fi.import_file(c, "test", FIX / f, cfg, warn=lambda m: None)
    df = planer.daten_db(c, "test")
    assert df.attrs["stand"]["verein"] == "Werder Bremen"
    assert df.attrs["stand"]["kader_datum"] == "2027-01-14"
    eigene = set(df.loc[df["own"], "name"])
    assert "Karl Hein" in eigene
    assert "Niclas Füllkrug" not in set(df["name"])  # nur im alten Kader-Snapshot
    assert df.loc[df["in_suche"], "name"].nunique() == 4
    assert not df.loc[df["in_suche"], "own"].any()
    assert (df["team"] == "Senior Team").all()
    assert set(df["datenbasis"]) <= {"voll", "reduziert"}
    assert "uid" in df


def test_suche_nach_text_alter_und_eigenen(mini_ctx):
    r = planer.suche(mini_ctx, "Neuer Name", "Ohne", planer.Suche(text="kandidat 1", min_alter=30))
    assert r["gewertet_als"] == {"mit": "Mit", "ohne": "Ohne"}
    namen = [z["name"] for z in r["treffer"]]
    assert namen and all(n.startswith("Kandidat 1") for n in namen)
    assert all(z["age"] >= 30 for z in r["treffer"])
    scores = [z["paar_gew"] for z in r["treffer"]]
    assert scores == sorted(scores, reverse=True)
    # Groß-/Kleinschreibung und Akzente egal; eigene Spieler mit Score, C ohne (zu wenig Minuten) mit Grund
    r = planer.suche(mini_ctx, "Mit", "Ohne", planer.Suche(text="éigen"))
    assert {z["uid"] for z in r["treffer"]} == {"A", "B"}
    assert [(o["uid"], o["grund"]) for o in r["ohne_score"]] == [("C", "100 Min. (< 900)")]
    r = planer.suche(mini_ctx, "Mit", "Ohne", planer.Suche(text="eigen", eigene=False))
    assert r["treffer"] == [] and len(r["ohne_score"]) == 3


def test_suche_limit_und_unbekannte_rolle(mini_ctx):
    r = planer.suche(mini_ctx, "Mit", "Ohne", planer.Suche(limit=5))
    assert len(r["treffer"]) == 5 and r["n_treffer"] > 5
    with pytest.raises(SystemExit):
        planer.suche(mini_ctx, "Gibt es nicht", "Ohne", planer.Suche())


# ------------------------------------------------------------------ Key-Attribute (nur ausgewiesen)


def test_key_kennzahlen_eigene_exakt_fremde_spanne_und_schwelle_des_zielvereins(key_ctx):
    assert (key_ctx.attr_stufe, key_ctx.attr_schwelle) == ("Exzellent", 12)
    assert key_ctx.stand["attr_schwelle"] == 12
    kz = planer.key_kennzahlen(key_ctx, "Mit", "Ohne", ["A", "k399", "k398", "B"])
    a = kz["A"]
    assert (a["key_mit"], a["key_ohne"], a["key_fehlt"], a["key_n"]) == (11.5, None, 1, 2)
    assert a["exakt"] and a["ausfaelle"] == [
        {"attribut": "Technik", "art": "fehlt", "anzeige": "9", "mitte": 9.0, "exakt": True, "phasen": ["mit"]}
    ]  # fmt: skip
    k = kz["k399"]
    assert (k["key_fehlt"], k["key_unsicher"], k["exakt"]) == (0, 1, False)
    assert k["ausfaelle"][0]["art"] == "unsicher" and k["ausfaelle"][0]["anzeige"] == "10-16"
    assert kz["k398"]["key_fehlt"] == 2
    assert kz["B"]["attribute"] is False and kz["B"]["key_fehlt"] is None
    d = planer.key_defs(key_ctx, "Mit", "Ohne")
    assert d["mit"]["eintrag"] == "Neuer Name|mit" and d["mit"]["key"] == ["Passen", "Technik"]
    assert d["ohne"]["key"] == [] and "keine Key-Attribute in der Quelle" in d["ohne"]["hinweis"]


def test_plan_ergaenzt_key_ohne_rangfolge_oder_score_zu_aendern(key_ctx, mini_ctx):
    mit = planer.plan(key_ctx, "2er", {}, planer.Filter())
    ohne = planer.plan(mini_ctx, "2er", {}, planer.Filter())
    assert mit["elf"] == ohne["elf"]
    for sn, s in mit["slots"].items():
        for liste in ("eigene", "verbesserungen"):
            z_mit = [(z["uid"], z["paar_gew"]) for z in s[liste]]
            assert z_mit == [(z["uid"], z["paar_gew"]) for z in ohne["slots"][sn][liste]]
            assert all("key" in z for z in s[liste])
        assert s["key"]["schwelle"] == 12 and s["key"]["ohne"]["hinweis"]
    eig = {z["uid"]: z["key"] for z in mit["slots"]["ST r"]["eigene"]}
    assert eig["A"]["key_fehlt"] == 1 and eig["B"]["attribute"] is False


def test_suche_filter_max_fehlende_key_attribute(key_ctx):
    alle = planer.suche(key_ctx, "Mit", "Ohne", planer.Suche(limit=1000))
    assert alle["key"]["filter"] == {"max_fehlt": None, "ausgeblendet": 0, "ohne_attribute": None}
    uids = {z["uid"] for z in alle["treffer"]}
    assert {"A", "B", "k399", "k398"} <= uids
    r = planer.suche(key_ctx, "Mit", "Ohne", planer.Suche(limit=1000, key_max_fehlt=0))
    drin = {z["uid"] for z in r["treffer"]}
    assert "k399" in drin and "B" in drin  # 0 fehlt bzw. ohne Attribute: bleiben
    assert "A" not in drin and "k398" not in drin
    assert r["key"]["filter"]["ausgeblendet"] == 2 and r["n_treffer"] == len(uids) - 2
    scores = [z["paar_gew"] for z in r["treffer"]]
    assert scores == sorted(scores, reverse=True)
    # per Text gefunden, aber ausgeblendet: Grund nennt den Key-Filter
    r = planer.suche(key_ctx, "Mit", "Ohne", planer.Suche(text="eigen", key_max_fehlt=0))
    gruende = {o["uid"]: o["grund"] for o in r["ohne_score"]}
    assert gruende["A"] == "mehr als 0 Key-Attribute unter Schwelle 12"


def test_attribute_fuer_laedt_aus_der_db_und_merkt_sich_fehlende(key_ctx, tmp_path):
    db = tmp_path / "t.sqlite"
    conn = common.connect(db)
    conn.execute("INSERT INTO snapshots VALUES(1, 'w', '2027-05-31', 'f', 'suche', 'x')")
    conn.execute("INSERT INTO player_attributes VALUES(1, 'k5', 'Passen', NULL, 1, 11, 15)")
    conn.commit()
    conn.close()
    key_ctx.attrs.clear()
    key_ctx.db, key_ctx.db_path, key_ctx.save = True, str(db), "w"
    a = planer.attribute_fuer(key_ctx, ["k5", "k6"])
    assert a["k5"]["Passen"][1:] == (11, 15) and a["k6"] is None
    assert key_ctx.attr_datum["k5"] == "2027-05-31"
    assert "k6" in key_ctx.attrs  # Cache auch für Spieler ohne Attribute


def test_formation_des_saves_wird_standard_und_bekommt_die_slots():
    f = planer.formationen_des_saves(FORM, {"formation": "3-4-1-2"})
    assert f["standard"] == "3-4-1-2"
    assert [n for n, v in f["formationen"].items() if v.get("vorbelegung_aus")] == ["3-4-1-2"]
    assert planer.formationen_des_saves(FORM, {}) is FORM
