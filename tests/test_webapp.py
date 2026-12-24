"""Web-API des Kaderplaners mit synthetischem Kontext (kein DB- oder FMMT-Zugriff)."""

import common
import ligen
import planer
import pytest
import webapp
from conftest import MINI_FORMATIONEN, mini_df, mini_key_ctx, mini_rk
from fastapi.testclient import TestClient


@pytest.fixture
def client():
    def laden(e):
        if e["quelle"] == "live":
            common.die("FMMT-27 unter http://127.0.0.1:8627 nicht erreichbar")
        return planer.kontext_bauen(
            mini_df(), mini_rk(), ligen.Ligen.laden(), {"min_minuten": 900}, MINI_FORMATIONEN,
            anker_min_n=e["anker_min_n"],
        )  # fmt: skip

    app = webapp.create_app(laden, {"quelle": "db", "pool_min_stufe": "Gut", "anker_min_n": 100})
    return TestClient(app)


def test_meta(client):
    m = client.get("/api/meta").json()
    assert m["standard"] == "2er"
    slot = m["formationen"]["2er"]["slots"]["ST r"]
    assert slot["optionen"]["mit"] == ["Mit", "Neuer Name"]
    assert slot["mit"] == "Mit" and slot["ohne"] == "Ohne"
    assert "aus" in m["gewichtungen"] and "Gut" in m["stufen"]
    assert m["einstellungen"]["quelle"] == "db"


def test_plan(client):
    r = client.post("/api/plan", json={"formation": "2er", "filter": {"max_alter": 25}})
    assert r.status_code == 200
    p = r.json()
    assert set(p["slots"]) == {"ST r", "ST l"}
    assert sorted(p["elf"].values()) == ["A", "B"]
    assert all(z["age"] <= 25 for s in p["slots"].values() for z in s["verbesserungen"])


def test_plan_fehler_wird_400(client):
    r = client.post("/api/plan", json={"formation": "2er", "slots": {"ST r": {"mit": "Ohne"}}})
    assert r.status_code == 400
    assert "passt nicht" in r.json()["detail"]


def test_reload_live_nicht_erreichbar_behaelt_kontext(client):
    r = client.post("/api/reload", json={"quelle": "live"})
    assert r.status_code == 503
    assert "nicht erreichbar" in r.json()["detail"]
    assert client.get("/api/meta").json()["einstellungen"]["quelle"] == "db"
    ok = client.post("/api/reload", json={"quelle": "db", "anker_min_n": 50})
    assert ok.status_code == 200 and ok.json()["einstellungen"]["anker_min_n"] == 50


def test_reload_ohne_angaben_behaelt_einstellungen(client):
    client.post("/api/reload", json={"anker_min_n": 50})
    r = client.post("/api/reload", json={})
    assert r.status_code == 200
    assert r.json()["einstellungen"]["anker_min_n"] == 50


def test_startseite(client):
    r = client.get("/")
    assert r.status_code == 200 and "Kaderplaner" in r.text
    assert client.get("/static/app.js").status_code == 200


def test_spielerprofil_endpoint(client):
    p = client.post("/api/plan", json={"formation": "2er"}).json()
    s = p["slots"]["ST r"]
    uid = s["verbesserungen"][0]["uid"]
    params = {"mit": s["mit"], "ohne": s["ohne"], "vergleich": s["gesetzt"]}
    r = client.get(f"/api/spieler/{uid}", params=params)
    assert r.status_code == 200
    j = r.json()
    assert j["spieler"]["uid"] == uid and j["vergleich"]["uid"] == s["gesetzt"]
    assert {"rollen", "statistiken", "attribute", "pool"} <= set(j)
    nf = client.get("/api/spieler/xyz", params={"mit": "Mit", "ohne": "Ohne"})
    assert nf.status_code == 404


def test_spielerbild_nur_ziffern_und_vorhandene_dateien(tmp_path):
    (tmp_path / "face_123.png").write_bytes(b"\x89PNG\r\n\x1a\n")
    (tmp_path.parent / "face_geheim.png").write_bytes(b"x")

    def laden(e):
        return planer.kontext_bauen(
            mini_df(), mini_rk(), ligen.Ligen.laden(), {"min_minuten": 900}, MINI_FORMATIONEN
        )

    c = TestClient(
        webapp.create_app(
            laden, {"quelle": "db", "pool_min_stufe": "Gut", "anker_min_n": 100}, tmp_path
        )
    )
    r = c.get("/api/face/123")
    assert r.status_code == 200 and r.headers["content-type"] == "image/png"
    assert c.get("/api/face/999").status_code == 404  # fehlt -> Initialen in der Oberfläche
    assert c.get("/api/face/..%2Fface_geheim").status_code == 404  # kein Pfad außerhalb
    assert c.get("/api/face/abc").status_code == 404


def test_ohne_faces_ordner_immer_404(client):
    assert client.get("/api/face/123").status_code == 404


def test_plan_liefert_punkte_und_label(client):
    p = client.post("/api/plan", json={"formation": "2er"}).json()
    s = p["slots"]["ST r"]
    k = s["punkte"]["kandidaten"]
    assert k and {"uid", "name", "value", "paar_gew"} <= set(k[0])
    assert [z["paar_gew"] for z in k] == sorted((z["paar_gew"] for z in k), reverse=True)
    assert {z["uid"] for z in s["punkte"]["eigene"]} == {"A", "B"}
    m = client.get("/api/meta").json()
    assert m["formationen"]["2er"]["slots"]["ST r"]["label"] == "ST r"  # ohne label: Schlüssel


def test_spiele_erfassen_endpoint():
    aufrufe = []

    def laden(e):
        return planer.kontext_bauen(
            mini_df(), mini_rk(), ligen.Ligen.laden(), {"min_minuten": 900}, MINI_FORMATIONEN
        )

    def erfassen(schnell):
        aufrufe.append(schnell)
        return {
            "listen": 3,
            "gespeichert": [],
            "offen": [],
            "modus": "quick" if schnell else "full",
            "sekunden": 1,
        }

    start = {"quelle": "db", "pool_min_stufe": "Gut", "anker_min_n": 100}
    c = TestClient(webapp.create_app(laden, start, None, erfassen))
    assert c.get("/api/meta").json()["erfassen_moeglich"] is True
    r = c.post("/api/spiele/erfassen?schnell=true")
    assert r.status_code == 200 and r.json()["modus"] == "quick" and aufrufe == [True]
    ohne = TestClient(webapp.create_app(laden, start))
    assert ohne.post("/api/spiele/erfassen").status_code == 400


def test_suche_endpoint(client):
    r = client.post("/api/suche", json={"mit": "Mit", "ohne": "Ohne", "text": "Eigen", "limit": 10})
    assert r.status_code == 200
    j = r.json()
    assert {z["uid"] for z in j["treffer"]} == {"A", "B"}
    assert j["ohne_score"][0]["uid"] == "C"
    assert client.post("/api/suche", json={"mit": "X", "ohne": "Ohne"}).status_code == 400
    assert client.post("/api/suche", json={"mit": "Mit", "ohne": "Ohne", "limit": 0}).status_code == 422


def test_key_attribute_in_plan_suche_und_profil():
    start = {"quelle": "db", "pool_min_stufe": "Gut", "anker_min_n": 100}
    c = TestClient(webapp.create_app(lambda e: mini_key_ctx(), start))
    s = c.post("/api/plan", json={"formation": "2er"}).json()["slots"]["ST r"]
    assert s["key"]["mit"]["key"] == ["Passen", "Technik"] and s["key"]["ohne"]["key"] == []
    a = next(z for z in s["eigene"] if z["uid"] == "A")
    assert a["key"]["key_fehlt"] == 1 and a["key"]["ausfaelle"][0]["attribut"] == "Technik"
    body = {"mit": "Mit", "ohne": "Ohne", "key_max_fehlt": 0, "limit": 1000}
    r = c.post("/api/suche", json=body).json()
    assert r["key"]["filter"]["ausgeblendet"] == 2 and "A" not in {z["uid"] for z in r["treffer"]}
    assert c.post("/api/suche", json={**body, "key_max_fehlt": -1}).status_code == 422
    q = {"mit": "Mit", "ohne": "Ohne", "vergleich": "A"}
    ka = c.get("/api/spieler/k399", params=q).json()["key_attribute"]
    assert ka["schwelle"] == 12 and ka["spieler"]["key_unsicher"] == 1
    assert ka["spieler"]["exakt"] is False and ka["vergleich"]["key_fehlt"] == 1


def test_gespraeche_ohne_db(client):
    assert client.get("/api/meta").json()["gespraeche_live"] is False
    r = client.get("/api/gespraeche")
    assert r.status_code == 400 and "Datenbank" in r.json()["detail"]
    body = {"uid": "../x", "typ": "lob_form", "datum": "2027-10-15"}
    r = client.post("/api/gespraeche/erledigt", json=body)
    assert r.status_code == 422


def test_entwicklung_endpoints(tmp_path):
    conn = common.connect(tmp_path / "t.sqlite")
    for sid, datum, wert in ((1, "2027-07-01", 10), (2, "2027-09-01", 12)):
        conn.execute("INSERT INTO snapshots VALUES(?,?,?,?,?,?)", (sid, "t", datum, f"{datum}_kader.csv", "kader", "x"))
        conn.execute("INSERT INTO players(snapshot_id, player_uid, name, minutes) VALUES(?,?,?,?)", (sid, "A", "Eigen A", 90 * sid))
        conn.execute("INSERT INTO player_attributes VALUES(?,?,?,?,?,?,?)", (sid, "A", "Passen", wert, 0, wert, wert))
    conn.commit()
    conn.close()

    def laden(e):
        ctx = mini_key_ctx()
        ctx.save, ctx.db_path, ctx.db = "t", tmp_path / "t.sqlite", True
        return ctx

    c = TestClient(webapp.create_app(laden, {"quelle": "db", "pool_min_stufe": "Gut", "anker_min_n": 100}))
    r = c.get("/api/entwicklung")
    assert r.status_code == 200
    a = next(z for z in r.json()["spieler"] if z["uid"] == "A")
    assert a["delta"] == 2 and [t["datum"] for t in r.json()["stichtage"]] == ["2027-07-01", "2027-09-01"]
    d = c.get("/api/entwicklung/A")
    assert d.status_code == 200 and d.json()["attribute"][0]["attribute"][0]["delta"] == 2
    assert c.get("/api/entwicklung/k1").status_code == 404  # kein eigener Spieler


def test_taktiktafel_endpoints(client):
    daten = client.get("/api/taktiktafel").json()
    form = daten["formen"]["4-4-2"]["mit"]["mitte"]
    assert len(form) == 11
    r = client.post("/api/taktiktafel/analyse", json={"wir": form, "gegner": form, "ball_bei": "wir"})
    assert r.status_code == 200 and len(r.json()["zonen"]) == 15
    zu_viele = {"wir": form + form, "gegner": [], "ball_bei": "wir"}
    assert client.post("/api/taktiktafel/analyse", json=zu_viele).status_code == 422


@pytest.fixture
def server():
    """Kleiner HTTP-Server, der auf jede Anfrage den gesetzten Text liefert. -> (Port, Antwort)"""
    import http.server
    import threading

    antwort = {"text": b"{}"}

    class H(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(200)
            self.end_headers()
            self.wfile.write(antwort["text"])

        def log_message(self, *a):
            pass

    s = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=s.serve_forever, daemon=True).start()
    yield s.server_address[1], antwort
    s.shutdown()
    s.server_close()


def test_zweiter_start_oeffnet_nur_die_seite(server, monkeypatch):
    port, antwort = server
    offen = []
    monkeypatch.setattr(webapp.webbrowser, "open", offen.append)
    antwort["text"] = b'{"formationen": {}}'
    assert webapp.schon_gestartet(port, True) and offen == [f"http://127.0.0.1:{port}/v2"]
    assert webapp.schon_gestartet(port, False) and len(offen) == 1


@pytest.mark.parametrize("text", [b"{}", b"<html>", b"[]"])
def test_fremdes_programm_am_port(server, text):
    port, antwort = server
    antwort["text"] = text
    with pytest.raises(SystemExit):
        webapp.schon_gestartet(port, True)


def test_port_frei():
    import socket

    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    assert webapp.schon_gestartet(port, True) is False
