"""Frauen-Trennung: Liga-Ranking, Erkennung der Frauenligen und Filter je Save (config/ligen_frauen.yaml)."""

import common
import ligen
import pandas as pd
import pytest

FRAUEN = ligen.Ligen(common.load_yaml("ligen_frauen.yaml"))


@pytest.mark.parametrize(
    ("division", "stufe"),
    [
        ("Genero Adran Premier", "Durchschnittlich"),
        ("Adran Premier (Wales)", "Durchschnittlich"),
        ("Barclays Women's Super League", "Exzellent"),
        ("Google Pixel Frauen-Bundesliga", "Exzellent"),
        ("Segunda Federación FutFem Group 1", "Brauchbar"),
        ("Segunda Federación 1 (Spanien)", "Brauchbar"),
        ("Division 1 Södra", "Durchschnittlich"),
    ],
)
def test_stufen(division, stufe):
    assert FRAUEN.stufe(division) == stufe


@pytest.mark.parametrize(
    "division",
    ["Premier League", "Bundesliga", "Segunda Federación 3", "Division 1 Série 1", "Liga BBVA MX", "Chance liga"],
)
def test_maennerligen_nicht_erkannt(division):
    assert not FRAUEN.ist_frauenliga(division)


@pytest.mark.parametrize("division", ["National Women's Soccer League", "SOMPO WE League", "USL W League"])
def test_frauenliga_ohne_stufe(division):
    assert FRAUEN.ist_frauenliga(division) and FRAUEN.stufe(division) is None


def test_gewichte_vollstaendig():
    for schema in FRAUEN.schemata():
        assert set(FRAUEN.gewichte[schema]) == set(FRAUEN.stufen) - {"Keine Bewertung"}


def test_filter_je_save(monkeypatch, tmp_path):
    (tmp_path / "f").mkdir()
    (tmp_path / "f" / "save.yaml").write_text("geschlecht: frauen\n", encoding="utf-8")
    monkeypatch.setattr(common, "save_dir", lambda s: tmp_path / s)
    conn = common.connect(":memory:")
    conn.execute("INSERT INTO snapshots VALUES(1,'f','2028-03-19','s.csv','suche','x')")
    conn.execute("INSERT INTO players(snapshot_id, player_uid) VALUES(1,'vereinslos')")
    df = pd.DataFrame(
        {
            "uid": ["frau", "mann", "vereinslos", "eigen"],
            "league": ["Genero Adran Premier", "Sky Bet League One", None, None],
            "own": [False, False, False, True],
        }
    )
    assert list(ligen.nur_save_geschlecht(df, conn, "f")["uid"]) == ["frau", "vereinslos", "eigen"]
    assert len(ligen.nur_save_geschlecht(df, conn, "maenner-save")) == 4
