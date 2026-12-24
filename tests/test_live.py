"""Live-Import (FMMT-27-HTTP-Antwort) mit synthetischer Antwort, kein laufendes FM nötig."""

import common
import live
import pytest

CFG = common.load_yaml("live_spalten.yaml") | {"gehalt": {"periode": "woche", "faktor": 1.0}, "wert": {"faktor": 1.0}}
DERIVED = common.load_yaml("spalten.yaml").get("abgeleitet")
N_ATTR = len(CFG["attribute"])


def row(uid, name, club_id=1, owner_id=None, **kw):
    r = {
        "UID": uid, "Name": name, "Club": "Werder Bremen", "Division": "Bundesliga",
        "Position": "ST (C)", "Age": 24, "Mins": 900, "Wage": 10_000,
        "Transfer Value": "£1.5M", "Expires": "30/06/2029", "Team": "Senior Team",
        "Club ID": club_id, "Loaned From": "", "Loaned From ID": owner_id,
        "Gls": 5, "Drb/90": 2.0, "Ps C/90": 20.0, "Pas %": 80.0, "Hdrs W/90": 3.0, "Hdr %": 60.0,
        "Attrs": [50] * N_ATTR, "Personality": "", "Pos Ratings": [20] * 15,
    }  # fmt: skip
    return r | kw


def resp(*players):
    return {"ok": True, "date": "2026-12-04", "my_clubs": [{"name": "Werder", "uid": 1}],
            "rows": list(players), "players": len(players)}  # fmt: skip


def test_convert_p90_to_counts_and_quotes():
    c = live.convert_row(row(1, "A"), CFG, {"1"}, DERIVED)
    assert c["stats"]["dribblings"] == pytest.approx(20.0)  # 2.0 pro 90 * 900 / 90
    assert c["stats"]["paesse_angekommen"] == pytest.approx(200.0)
    assert c["stats"]["paesse_versucht"] == pytest.approx(250.0)  # 200 / 0.8
    assert c["stats"]["kopfballduelle_gewonnen_pct"] == pytest.approx(60.0)
    assert c["stats"]["tore"] == 5


def test_convert_money_date_wage():
    c = live.convert_row(row(1, "A"), CFG, {"1"})
    assert c["core"]["value"] == 1_500_000
    assert c["core"]["contract_end"] == "2029-06-30"
    assert c["core"]["wage"] == 520_000  # 10.000 pro Woche * 52


def test_placeholder_value_is_none():
    c = live.convert_row(row(1, "A", **{"Transfer Value": None}), CFG, {"1"})
    assert c["core"]["value"] is None


def test_attrs_only_for_own_players_and_scaled():
    own = live.convert_row(row(1, "Eigen"), CFG, {"1"})
    assert own["own"] and set(own["attrs"].values()) == {10.0}  # 50 / 5
    assert len(own["attrs"]) == N_ATTR
    loaned_out = live.convert_row(row(2, "Verliehen", club_id=9, owner_id=1), CFG, {"1"})
    assert loaned_out["own"] and loaned_out["attrs"]
    foreign = live.convert_row(row(3, "Fremd", club_id=9), CFG, {"1"})
    assert not foreign["own"] and foreign["attrs"] is None
    assert set(foreign["spannen"].values()) == {(6, 10)} and own["spannen"] is None


def test_no_hidden_fields_leak():
    c = live.convert_row(row(1, "A", CA=150, PA=180, Personality="Fiery"), CFG, {"1"})
    assert set(c["core"]) == {
        "name", "club", "league", "position", "age", "minutes", "wage", "value", "contract_end",
        "birthdate", "loan_start", "loan_end",
    }  # fmt: skip
    assert set(c["info"]) <= {"quelle", "team", "ausgeliehen_von", "eigen"}
    gespeichert = set(c["stats"].values()) | set(c["attrs"].values())
    assert 150 not in gespeichert and 180 not in gespeichert


def test_zero_minutes_skips_p90_stats():
    c = live.convert_row(row(1, "A", Mins=0), CFG, {"1"})
    assert "dribblings" not in c["stats"]


def test_import_replaces_snapshot_and_stores_view():
    conn = common.connect(":memory:")
    r = resp(row(1, "Eigen"), row(3, "Fremd", club_id=9))
    quiet = lambda m: None
    live.import_live(conn, "test", r, CFG, quiet, DERIVED)
    res = live.import_live(conn, "test", r, CFG, quiet, DERIVED)  # erneut: kein Duplikat
    assert res["spieler"] == 2 and res["eigene"] == 1 and res["mit_attr"] == 1
    snaps = conn.execute("SELECT view_type, source_file FROM snapshots ORDER BY id").fetchall()
    assert [tuple(z) for z in snaps] == [("live", "live_pool_2026-12-04"), ("kader", "live_kader_2026-12-04")]
    assert conn.execute("SELECT COUNT(*) FROM player_attributes").fetchone()[0] == 2 * N_ATTR
    assert conn.execute("SELECT value FROM players WHERE player_uid='1'").fetchone()[0] == 1_500_000


def test_import_writes_attribute_history_for_own_players_only():
    conn = common.connect(":memory:")
    r = resp(row(1, "Eigen"), row(3, "Fremd", club_id=9))
    live.import_live(conn, "test", r, CFG, lambda m: None, DERIVED)
    live.import_live(conn, "test", r, CFG, lambda m: None, DERIVED)  # gleicher Tag: ein Stand
    got = conn.execute(
        "SELECT player_uid, COUNT(*), COUNT(DISTINCT datum) FROM attribut_verlauf WHERE save='test' GROUP BY 1"
    ).fetchall()
    assert [tuple(z) for z in got] == [("1", N_ATTR, 1)]


def test_import_requires_calibrated_wage_period():
    conn = common.connect(":memory:")
    uncal = CFG | {"gehalt": {"periode": None, "faktor": 1.0}}
    with pytest.raises(SystemExit):
        live.import_live(conn, "test", resp(row(1, "A")), uncal, lambda m: None)


def test_club_country_filled_from_earlier_snapshot():
    conn = common.connect(":memory:")
    conn.execute("INSERT INTO snapshots VALUES(1,'test','2026-11-20','x.csv','kader','t')")
    conn.execute(
        "INSERT INTO players(snapshot_id, player_uid, club, club_country) "
        "VALUES(1,'99','Werder Bremen','Deutschland')"
    )
    live.import_live(conn, "test", resp(row(1, "A")), CFG, lambda m: None, DERIVED)
    got = conn.execute("SELECT club_country FROM players WHERE player_uid='1'").fetchone()[0]
    assert got == "Deutschland"


def test_non_senior_players_keep_profile_but_no_stats_or_minutes():
    reserve = live.convert_row(row(5, "Reserve", Team="Reserves"), CFG, {"1"})
    blank = live.convert_row(row(6, "Leer", Team=""), CFG, {"1"})
    for c in (reserve, blank):
        assert c["stats"] == {} and c["core"]["minutes"] is None
        assert c["core"]["value"] == 1_500_000 and c["core"]["contract_end"] == "2029-06-30"
    assert blank["info"]["team"] == "unbekannt" and reserve["info"]["team"] == "Reserves"
    senior = live.convert_row(row(7, "Profi"), CFG, {"1"})
    assert senior["stats"] and senior["core"]["minutes"] == 900


def test_fork_fields_squad_role_and_morale_stored_as_info():
    own = live.convert_row(row(1, "Eigen", **{"Squad Role": "Stammspieler", "Morale": 66}), CFG, {"1"})
    assert own["info"]["rolle"] == "Stammspieler" and own["info"]["moral_wert"] == "66"
    loan_in = live.convert_row(
        row(2, "Leihe", owner_id=9, **{"Squad Role": None, "Morale": None}), CFG, {"1"}
    )
    assert "rolle" not in loan_in["info"] and "moral_wert" not in loan_in["info"]
    plain = live.convert_row(row(3, "OhneFork"), CFG, {"1"})  # Original-FMMT liefert die Felder nicht
    assert "rolle" not in plain["info"] and "moral_wert" not in plain["info"]


@pytest.mark.parametrize("v,erwartet", [(1, (1, 5)), (5, (1, 5)), (6, (6, 10)), (15, (11, 15)), (16, (16, 20)), (20, (16, 20))])
def test_stufe_is_fixed_band_not_centred(v, erwartet):
    assert live.stufe(v, 5) == erwartet


def test_stufe_width_has_a_floor():
    assert live.stufe(14, 1) == (13, 15)  # Breite 1 wäre der exakte Wert


def test_foreign_exact_values_are_never_stored():
    conn = common.connect(":memory:")
    fremd = row(3, "Fremd", club_id=9, Attrs=[65] * N_ATTR)  # angezeigt 13
    live.import_live(conn, "test", resp(row(1, "Eigen"), fremd), CFG, lambda m: None, DERIVED)
    got = conn.execute(
        "SELECT DISTINCT value, masked, lo, hi FROM player_attributes WHERE player_uid='3'"
    ).fetchall()
    assert [tuple(z) for z in got] == [(None, 1, 11, 15)]
    assert conn.execute("SELECT COUNT(*) FROM attribut_verlauf WHERE player_uid='3'").fetchone()[0] == 0
    roh = live.attr_packen(live.convert_row(fremd, CFG, {"1"}), CFG)
    assert 13 not in roh and set(live.attr_entpacken(roh, list(CFG["attribute"].values())).values()) == {(None, 11, 15)}


def test_pool_keeps_ranked_seniors_and_exported_players():
    conn = common.connect(":memory:")
    conn.execute("INSERT INTO snapshots VALUES(1,'test','2026-11-20','x.csv','suche','t')")
    conn.execute("INSERT INTO players(snapshot_id, player_uid, name) VALUES(1,'4','Gesucht')")
    r = resp(
        row(1, "Eigen"),
        row(2, "Ranking", club_id=9, Division="Allsvenskan", Club="Hammarby IF"),
        row(3, "Amateur", club_id=9, Division="Kreisliga"),
        row(4, "Gesucht", club_id=9, Division="Kreisliga"),
        row(5, "Jugend", club_id=9, Team="U19"),
    )
    res = live.import_live(conn, "test", r, CFG, lambda m: None, DERIVED)
    assert res["pool"] == 2 and res["gelesen"] == 5
    got = dict(conn.execute("SELECT player_uid, league FROM players WHERE snapshot_id=?", (res["snapshot"],)))
    assert set(got) == {"2", "4"}
    z = conn.execute("SELECT league, club_country FROM players WHERE snapshot_id=? AND player_uid='2'",
                     (res["snapshot"],)).fetchone()  # fmt: skip
    assert tuple(z) == ("Allsvenskan", "Schweden")


def test_sponsor_name_is_stored_like_in_exports():
    conn = common.connect(":memory:")
    res = live.import_live(conn, "test", resp(row(1, "A", Division="Serie A Enilive")), CFG, lambda m: None)
    z = conn.execute("SELECT league, club_country FROM players WHERE snapshot_id=?", (res["kader_snapshot"],)).fetchone()
    assert tuple(z) == ("Serie A", "Italien")
    roh = conn.execute("SELECT text FROM player_info WHERE field='division_live'").fetchone()[0]
    assert roh == "Serie A Enilive"


def test_only_latest_pool_per_season_and_exports_stay():
    conn = common.connect(":memory:")
    conn.execute("INSERT INTO snapshots VALUES(1,'test','2026-12-04','2026-12-04_kader.csv','kader','t')")
    fremd = row(3, "Fremd", club_id=9)
    for datum in ("2026-05-20", "2026-09-01", "2026-12-04"):  # Vorsaison, dann zweimal laufende
        live.import_live(conn, "test", resp(row(1, "A"), fremd) | {"date": datum}, CFG, lambda m: None)
    dateien = [z[0] for z in conn.execute("SELECT source_file FROM snapshots ORDER BY ingame_date, id")]
    assert dateien == [
        "live_pool_2026-05-20", "live_kader_2026-05-20", "live_kader_2026-09-01",
        "2026-12-04_kader.csv", "live_pool_2026-12-04", "live_kader_2026-12-04",
    ]  # fmt: skip


def test_planner_context_takes_live_attributes_and_drops_the_column():
    import planer

    ctx_attrs = live.attr_entpacken(
        live.attr_packen(live.convert_row(row(3, "Fremd", club_id=9), CFG, {"1"}), CFG),
        list(CFG["attribute"].values()),
    )
    assert set(ctx_attrs.values()) == {(None, 6, 10)}
    ctx = planer.Kontext.__new__(planer.Kontext)
    ctx.attrs, ctx.attr_datum, ctx.db, ctx.stand = {}, {}, False, {"datum": "2026-12-04"}
    ctx.attr_namen = list(CFG["attribute"].values())
    ctx.attr_roh = {"3": live.attr_packen(live.convert_row(row(3, "Fremd", club_id=9), CFG, {"1"}), CFG)}
    assert planer.attribute_fuer(ctx, ["3"])["3"] == ctx_attrs


def test_wrong_loaded_save_is_rejected():
    conn = common.connect(":memory:")
    live.import_live(conn, "test", resp(row(1, "A")), CFG, lambda m: None)
    anders = resp(row(2, "B", Club="Palermo")) | {"date": "2027-01-01"}
    with pytest.raises(SystemExit):
        live.import_live(conn, "test", anders, CFG, lambda m: None)
    assert conn.execute("SELECT COUNT(*) FROM snapshots").fetchone()[0] == 1
    live.import_live(conn, "test", anders, CFG, lambda m: None, vereinswechsel=True)
    assert live.letzter_verein(conn, "test") == "Palermo"


def test_empty_answer_writes_and_deletes_nothing():
    conn = common.connect(":memory:")
    live.import_live(conn, "test", resp(row(1, "A"), row(3, "F", club_id=9)), CFG, lambda m: None)
    with pytest.raises(SystemExit):
        live.import_live(conn, "test", resp(), CFG, lambda m: None)
    live.import_live(conn, "test", resp(row(1, "A")) | {"date": "2026-12-20"}, CFG, lambda m: None)
    assert conn.execute("SELECT COUNT(*) FROM snapshots WHERE source_file LIKE 'live_pool%'").fetchone()[0] == 1
