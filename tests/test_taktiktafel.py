"""Taktiktafel: Vorlagen, Auswertung und Lesen der F3-Exporte (synthetische Exporte)."""

import json

import taktik_quellen
import taktiktafel

CFG = taktiktafel.config()


def test_alle_vorlagen_haben_elf_bekannte_codes_mit_torwart():
    for name, codes in CFG["vorlagen"].items():
        assert len(codes) == 11 and len(set(codes)) == 11, name
        assert codes[0] == "GK" and set(codes) <= set(CFG["codes"]), name


def test_form_staucht_die_elf_ohne_ball_und_haelt_das_feld():
    mit = taktiktafel.form(CFG, "4-4-2", "mit", "mitte")
    ohne = taktiktafel.form(CFG, "4-4-2", "ohne", "mitte")
    assert max(p["x"] for p in ohne) - min(p["x"] for p in ohne) < max(p["x"] for p in mit) - min(p["x"] for p in mit)
    assert all(0 <= p["x"] <= 100 and 0 <= p["y"] <= 100 for p in mit + ohne)


def test_auswertung_findet_unterzahl_im_zentrum_und_freien_fluegel():
    wir = [{"code": "GK", "x": 50, "y": 92}, {"x": 50, "y": 50}]
    gegner = [{"x": 45, "y": 45}, {"x": 55, "y": 55}, {"x": 8, "y": 50, "name": "Flügel"}]
    a = taktiktafel.auswerten(CFG, wir, gegner, "gegner")
    titel = [h["titel"] for h in a["hinweise"]]
    assert "Unterzahl im Mittelfeldzentrum" in titel and "Gegner frei auf dem Flügel links" in titel
    mitte = [z for z in a["zonen"] if z["drittel"] == "Mitteldrittel" and z["bahn"] == "Zentrum"]
    assert (mitte[0]["wir"], mitte[0]["gegner"]) == (1, 2)
    assert 2 in [f["index"] for f in a["frei"]]


def test_linien_gruppiert_nach_hoehe_ohne_torwart():
    spieler = [{"code": "GK", "x": 50, "y": 95}, {"x": 20, "y": 75}, {"x": 80, "y": 76}, {"x": 50, "y": 50}]
    assert [l["spieler"] for l in taktiktafel.linien(spieler, 6)] == [1, 2]


def _export(tmp_path, name, texte):
    (tmp_path / name).write_text(json.dumps({"texte": texte}), encoding="utf-8")


def _t(text, x, y, *pfad):
    return {"text": text, "x": x, "y": y, "pfad": list(pfad)}


def test_editor_export_liefert_positionen_und_beide_rollen(tmp_path):
    lagen = [(228, 846), (408, 750), (288, 750), (168, 750), (47, 750), (228, 648), (318, 523), (228, 516),
             (138, 523), (288, 304), (168, 304)]  # fmt: skip
    texte = [_t("4-1-3-2 Test", 100, 118, "tactics-picker", "text")]
    for i, (x, y) in enumerate(lagen):
        texte += [
            _t("IV", x, y, "IPRoleButtonRemapper", "RoleButton", "text"),
            _t("Pr8", x + 40, y, "OOPRoleButtonRemapper", "RoleButton", "text"),
            _t(f"S{i}", x + 5, y + 25, "PlayerName", "PlayerNameText"),
        ]
    _export(tmp_path, "20261129_134752_150.json", texte)
    [e] = taktik_quellen.bildschirme(tmp_path)
    assert e["art"] == "taktik" and e["titel"] == "4-1-3-2 Test"
    assert [s["code"] for s in e["spieler"]] == [
        "GK", "DR", "DCR", "DCL", "DL", "DMC", "MCR", "MC", "MCL", "STR", "STL"]  # fmt: skip
    assert e["spieler"][0]["rolle_mit"] == "IV" and e["spieler"][0]["rolle_ohne"] == "Pr8"
    assert taktiktafel.aufstellung(CFG, e["spieler"])["ohne"]["mitte"][0]["rolle"] == "Pr8"


def test_gegnerbericht_nach_anteil_sortiert(tmp_path):
    def zeile(name, anteil, x, y, merkmal):
        return [_t(name, x, y, merkmal, "View"), _t(anteil, x + 400, y, merkmal, "View")]

    texte = zeile("4-4-2 2DM", "10,0 %", 96, 673, "IP-ComponentElement")
    texte += zeile("4-3-3 DM Breit", "85,1 %", 96, 709, "IP-ComponentElement")
    texte += zeile("5-2-3 DM Breit", "63,3 %", 1097, 673, "OOP-BindingRemapper")
    _export(tmp_path, "20261129_091527_000.json", texte)
    [e] = taktik_quellen.bildschirme(tmp_path)
    assert [z["formation"] for z in e["mit"]] == ["4-3-3 DM Breit", "4-4-2 2DM"]
    assert e["ohne"] == [{"formation": "5-2-3 DM Breit", "anteil": "63,3 %"}]


def test_exporte_anderer_saves_werden_aussortiert_und_eigene_elf_markiert():
    def elf(praefix):
        return [{"name": f"{praefix}{i}"} for i in range(11)]

    kader = {f"anna eigen{i}" for i in range(11)}
    eintraege = [
        {"art": "taktik", "spieler": elf("Fremd")},
        {"art": "taktik", "spieler": elf("Eigen")},
        {"art": "spiel", "teams": [{"spieler": elf("Fremd")}, {"spieler": elf("Eigen")}]},
        {"art": "bericht"},
    ]
    ergebnis = taktik_quellen.fuer_save(eintraege, kader)
    assert [e["art"] for e in ergebnis] == ["taktik", "spiel", "bericht"]
    assert [t["wir"] for t in ergebnis[1]["teams"]] == [False, True]
