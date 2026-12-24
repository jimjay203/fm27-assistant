"""Kaderplaner als lokale Web-App: Formation und Rollen wählen, beste eigene Spieler und Verbesserungen sehen.

Fachlogik: scripts/planer.py (Rollen-Score aus scripts/rollen.py). Oberfläche: web/. Der Server bindet nur an
127.0.0.1 und schreibt nichts in die DB außer der Schema-Migration von common.connect().

Spielerbilder: face_<uid>.png aus dem FM27-Faces-Ordner (--faces, sonst $FM27_FACES, sonst der Standardpfad unter
Dokumente). Fehlt ein Bild, zeigt die Oberfläche die Initialen.

FMMT-27-Reader: wird mitgestartet, wenn er nicht läuft (scripts/fmmt.py; --fmmt DIR, sonst $FM27_FMMT, sonst
~/Developer/fmmt-27-fork; --kein-fmmt schaltet das ab). Quelle "auto" (Standard): live, wenn FM27 läuft und lesbar ist,
sonst DB. Scheitert die Live-Ladung beim Start, läuft der Planer mit der DB weiter.

Aufruf:  uv run python scripts/webapp.py --save werder [--quelle auto|live|db] [--port 8700] [--kein-browser]
         [--faces DIR] [--fmmt DIR | --kein-fmmt]
"""

from __future__ import annotations

import argparse
import atexit
import http.client
import json
import os
import re
import socket
import sys
import threading
import urllib.request
import webbrowser
from collections.abc import Callable
from dataclasses import asdict, fields
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

sys.path.insert(0, str(Path(__file__).resolve().parent))
import common
import entwicklung
import fmmt
import gespraeche
import lage
import live
import planer
import schatten
import spiele
import spielerprofil
import spielstand
import taktik_quellen
import taktiktafel
import vermerke

WEB = common.ROOT / "web"
FACES_STANDARD = (
    Path.home() / "Documents" / "Sports Interactive" / "Football Manager 27" / "graphics" / "faces"
)
UID = re.compile(r"^\d{1,12}$")


def faces_ordner(arg: str | None = None) -> Path | None:
    """Faces-Ordner: Argument, sonst $FM27_FACES, sonst der FM27-Standardpfad; None, wenn er nicht existiert."""
    pfad = Path(arg or os.environ.get("FM27_FACES") or FACES_STANDARD)
    return pfad if pfad.is_dir() else None


class FilterIn(BaseModel):
    min_minuten: int = 900
    min_minuten_eigene: int = 400
    max_alter: int | None = None
    max_wert_mio: float | None = None
    min_stufe: str | None = None
    gewichtung: str | None = None
    nur_volle_daten: bool = False
    nur_suche: bool = False
    top_eigene: int = 8
    top_kandidaten: int = 15


class PlanIn(BaseModel):
    formation: str
    slots: dict[str, dict[str, str]] = {}
    filter: FilterIn = FilterIn()
    aufstellung: str = "einsaetze"  # "einsaetze" (wie bisher gespielt, Standard) oder "score"


class SucheIn(BaseModel):
    """Spielersuche: Rollenpaar plus Kriterien (siehe planer.Suche)."""

    mit: str
    ohne: str
    text: str = ""
    min_alter: int | None = None
    max_alter: int | None = None
    max_wert_mio: float | None = None
    min_stufe: str | None = None
    gewichtung: str | None = None
    min_minuten: int = 900
    nur_volle_daten: bool = False
    nur_suche: bool = False
    eigene: bool = True
    key_max_fehlt: int | None = Field(None, ge=0)
    seite: str | None = Field(None, pattern="^[RL]$")  # Außenpositionen: nur Spieler dieser Seite
    limit: int = Field(150, ge=1, le=1000)


class ReloadIn(BaseModel):
    """Nur gesetzte Felder ändern die Einstellungen, der Rest bleibt wie zuletzt geladen."""

    quelle: str | None = None
    pool_min_stufe: str | None = None
    anker_min_n: int | None = None


class GespraechIn(BaseModel):
    uid: str = Field(pattern=r"^\d+$")
    typ: str
    datum: str  # In-Game-Datum JJJJ-MM-TT
    name: str | None = None


class LogIn(BaseModel):
    """Entscheidung für saves/<save>/log.md (V2, Seite Befund)."""

    datum: str
    bereich: str = Field(max_length=60)
    entscheidung: str = Field(max_length=600)
    kriterium: str = Field(max_length=600)
    pruefen: str = Field(max_length=200)


class LeiheIn(BaseModel):
    uid: str = Field(pattern=r"^\d+$")
    option: str = Field(pattern="^(unbekannt|keine|option|pflicht)$")
    betrag_mio: float | None = Field(None, ge=0, le=1000)
    tendenz: str = Field("offen", pattern="^(offen|ziehen|nicht_ziehen)$")


class GescoutetIn(BaseModel):
    uid: str = Field(pattern=r"^\d+$")
    an: bool


class MerkenIn(BaseModel):
    uid: str = Field(pattern=r"^\d+$")
    an: bool = True
    slot: str = Field("", max_length=20)
    stufe: str | None = Field(None, pattern="^(wunsch|alternative|beobachten)$")  # None = wie bisher
    notiz: str | None = Field(None, max_length=300)


class PunktIn(BaseModel):
    x: float = Field(ge=0, le=100)
    y: float = Field(ge=0, le=100)


class SpielerIn(PunktIn):
    code: str | None = None
    name: str | None = None


class AnalyseIn(BaseModel):
    wir: list[SpielerIn] = Field(max_length=11)
    gegner: list[SpielerIn] = Field(max_length=11)
    ball_bei: str = Field("wir", pattern="^(wir|gegner)$")
    ball: PunktIn | None = None


def _fehler(e: SystemExit, status: int = 400) -> HTTPException:
    text = getattr(e, "meldung", None) or (e.code if isinstance(e.code, str) else None)
    return HTTPException(status_code=status, detail=text or "Fehler")


def create_app(
    laden: Callable[[dict], planer.Kontext], start: dict, faces: Path | None = None,
    erfassen: Callable[[bool], dict] | None = None, live_url: str | None = None,
    bildschirm_ordner: Path | None = None, holen: Callable[[], dict] | None = None,
    scouten: Callable[..., bool] | None = None,
) -> FastAPI:  # fmt: skip
    """`laden(einstellungen) -> Kontext`; `start` = Einstellungen der ersten Ladung (quelle, pool_min_stufe, ...).

    `faces`: Ordner mit face_<uid>.png (None = keine Bilder, die Oberfläche zeigt Initialen).
    `erfassen(schnell) -> Ergebnis`: Spiellisten aus FM27 lesen und speichern (scripts/spiele.py); None = aus.
    `live_url`: FMMT-27-Server für Kader und Moral live im Tab Gespräche (None = nur DB).
    `holen() -> Ergebnis`: Stand aus FM27 lesen und speichern (live.stand_holen); None = aus.
    `scouten(conn, save, uid) -> bool`: sichtbare Attribute eines markierten Kandidaten lesen (live.scout_lesen)."""
    app = FastAPI(title="FM27 Kaderplaner")
    state = {"ctx": laden(start), "einstellungen": dict(start)}
    lock = threading.Lock()

    @app.get("/api/meta")
    def meta():
        ctx = state["ctx"]
        return {
            "formationen": planer.formationen_meta(ctx),
            "standard": ctx.formationen.get("standard"),
            "stand": ctx.stand,
            "einstellungen": state["einstellungen"],
            "luecken": ctx.luecken,
            "stufen": ctx.lg.stufen,
            "gewichtungen": ["aus", *ctx.lg.schemata()],
            "filter_standard": asdict(planer.Filter()),
            "einsaetze": einsatz_stand(ctx),
            "erfassen_moeglich": erfassen is not None,
            "holen_moeglich": holen is not None,
            "gespraeche_live": live_url is not None,
        }

    def einsatz_stand(ctx) -> dict | None:
        if not ctx.db:
            return None
        conn = common.connect(ctx.db_path)
        try:
            return spiele.stand(conn, ctx.save)
        finally:
            conn.close()

    erfass_lock = threading.Lock()
    holen_lock = threading.Lock()

    @app.post("/api/stand_holen")
    def stand_holen():
        if holen is None:
            raise HTTPException(status_code=400, detail="Stand holen ist nicht eingerichtet.")
        if not holen_lock.acquire(blocking=False):
            raise HTTPException(status_code=409, detail="Der Stand wird bereits geholt.")
        try:
            res = holen()
            neu = {**state["einstellungen"], "quelle": "db"}
            with lock:
                ctx = laden(neu)
                state["ctx"], state["einstellungen"] = ctx, neu
        except SystemExit as e:
            raise _fehler(e, 503) from None
        finally:
            holen_lock.release()
        return {**res, "stand": ctx.stand}

    @app.post("/api/spiele/erfassen")
    def spiele_erfassen(schnell: bool = False):
        if erfassen is None:
            raise HTTPException(status_code=400, detail="Erfassen ist nicht eingerichtet.")
        if not erfass_lock.acquire(blocking=False):
            raise HTTPException(status_code=409, detail="Eine Erfassung läuft bereits.")
        try:
            res = erfassen(schnell)
        except SystemExit as e:
            raise _fehler(e, 503) from None
        finally:
            erfass_lock.release()
        return {**res, "stand": einsatz_stand(state["ctx"])}

    def _db_ctx():
        ctx = state["ctx"]
        if not ctx.db:
            raise HTTPException(status_code=400, detail="Keine Datenbank angebunden.")
        return ctx

    @app.get("/api/gespraeche")
    def gespraeche_liste(live: bool = False, heute: str | None = None):
        ctx = _db_ctx()
        if live and not live_url:
            raise HTTPException(status_code=400, detail="Live ist nicht eingerichtet.")
        if not heute and ctx.stand.get("quelle") == "live" and ctx.stand.get("datum"):
            heute = str(ctx.stand["datum"])[:10]  # In-Game-Datum der Live-Ladung
        conn = common.connect(ctx.db_path)
        try:
            return gespraeche.berechnen(conn, ctx.save, live_url if live else None, heute)
        except SystemExit as e:
            raise _fehler(e, 503 if live else 400) from None
        finally:
            conn.close()

    @app.post("/api/gespraeche/erledigt")
    def gespraeche_erledigt(body: GespraechIn):
        ctx = _db_ctx()
        try:
            return gespraeche.erledigt_speichern(
                ctx.save, body.uid, body.typ, body.datum, body.name
            )
        except SystemExit as e:
            raise _fehler(e) from None

    @app.post("/api/plan")
    def plan(body: PlanIn):
        f = planer.Filter(**{k.name: getattr(body.filter, k.name) for k in fields(planer.Filter)})
        try:
            return planer.plan(state["ctx"], body.formation, body.slots, f, body.aufstellung)
        except SystemExit as e:
            raise _fehler(e) from None

    @app.post("/api/suche")
    def suche(body: SucheIn):
        kriterien = planer.Suche(**body.model_dump(exclude={"mit", "ohne"}))
        try:
            return planer.suche(state["ctx"], body.mit, body.ohne, kriterien)
        except SystemExit as e:
            raise _fehler(e) from None

    @app.get("/api/spieler/{uid}")
    def spieler(
        uid: str, mit: str, ohne: str, vergleich: str | None = None, gewichtung: str | None = None
    ):
        try:
            return spielerprofil.profil(state["ctx"], uid, mit, ohne, vergleich, gewichtung or None)
        except SystemExit as e:
            raise _fehler(e, 404 if "nicht in den geladenen Daten" in str(e) else 400) from None

    @app.get("/api/entwicklung")
    def entwicklung_liste(von: str | None = None, bis: str | None = None):
        ctx = _db_ctx()
        conn = common.connect(ctx.db_path)
        try:
            return entwicklung.uebersicht(ctx, conn, von or None, bis or None)
        except SystemExit as e:
            raise _fehler(e) from None
        finally:
            conn.close()

    @app.get("/api/entwicklung/{uid}")
    def entwicklung_spieler(uid: str, von: str | None = None, bis: str | None = None):
        ctx = _db_ctx()
        conn = common.connect(ctx.db_path)
        try:
            return entwicklung.spieler(ctx, conn, uid, von or None, bis or None)
        except SystemExit as e:
            raise _fehler(e, 404) from None
        finally:
            conn.close()

    def _bildschirme(cfg: dict) -> list[dict]:
        ctx, kader = state["ctx"], set()
        if ctx.db:
            conn = common.connect(ctx.db_path)
            try:
                kader = taktik_quellen.kader_namen(conn, ctx.save)
            finally:
                conn.close()
        eintraege = taktik_quellen.bildschirme(bildschirm_ordner or taktik_quellen.BILDSCHIRM_ORDNER, kader=kader)
        for i, e in enumerate(eintraege):
            if e["art"] == "taktik":
                eintraege[i] = {**e, "formen": taktiktafel.aufstellung(cfg, e["spieler"])}
            elif e["art"] == "spiel":
                teams = [{**t, "formen": taktiktafel.aufstellung(cfg, t["spieler"])} for t in e["teams"]]
                eintraege[i] = {**e, "teams": teams}
        return eintraege

    @app.get("/api/taktiktafel")
    def taktik_daten():
        ctx = state["ctx"]
        try:
            cfg = taktiktafel.config()
        except SystemExit as e:
            raise _fehler(e) from None
        spielliste = []
        if ctx.db:
            conn = common.connect(ctx.db_path)
            try:
                spielliste = taktik_quellen.spiele(conn, ctx.save)
            finally:
                conn.close()
        return {
            "formen": taktiktafel.formen(cfg), "quellen": _bildschirme(cfg), "spiele": spielliste,
            "schwellen": cfg["schwellen"],
        }  # fmt: skip

    @app.post("/api/taktiktafel/analyse")
    def taktik_analyse(body: AnalyseIn):
        return taktiktafel.auswerten(
            taktiktafel.config(), [p.model_dump() for p in body.wir], [p.model_dump() for p in body.gegner],
            body.ball_bei, body.ball.model_dump() if body.ball else None,
        )  # fmt: skip

    def _mitschnitt(datum: str, gegner: str, aktion):
        ctx = _db_ctx()
        conn = common.connect(ctx.db_path)
        try:
            archiv = common.save_dir(ctx.save) / "data" / "raw" / "spiellog"
            spiel, wir = taktik_quellen.spiel_laden(conn, ctx.save, datum, gegner, archiv)
            return aktion(spiel, wir)
        except (KeyError, ValueError) as e:
            raise HTTPException(status_code=404, detail=str(e.args[0])) from None
        except SystemExit as e:
            raise _fehler(e) from None
        finally:
            conn.close()

    @app.get("/api/taktiktafel/spiel")
    def taktik_spiel(datum: str, gegner: str):
        return _mitschnitt(datum, gegner, lambda s, w: {
            "formen": taktik_quellen.formen(s, w), "szenen": taktik_quellen.szenenliste(s, w),
        })  # fmt: skip

    @app.get("/api/taktiktafel/szene")
    def taktik_szene(datum: str, gegner: str, ts: int):
        return _mitschnitt(datum, gegner, lambda s, w: taktik_quellen.szene(s, w, ts))

    # ------------------------------------------------------------------ V2 (web/v2, scripts/lage.py)

    v2_lock = threading.Lock()

    def _v2(teil: str) -> dict:
        """Lage, Entwicklung und Kaderplan hängen am selben Stand: einmal rechnen, bis neue Daten geladen werden."""
        ctx = _db_ctx()
        with v2_lock:
            if state.get("v2_ctx") is not ctx:
                conn = common.connect(ctx.db_path)
                try:
                    d = lage.daten(ctx, conn)
                    state["v2"] = {
                        "lage": lage.lage(ctx, conn, d), "entwicklung": lage.talente(ctx, conn, d),
                        "daten": d,
                    }  # fmt: skip
                    state["v2_ctx"] = ctx
                except SystemExit as e:
                    raise _fehler(e) from None
                finally:
                    conn.close()
            return state["v2"][teil]

    @app.get("/api/v2/lage")
    def v2_lage():
        return {**_v2("lage"), "entscheidungen": lage.entscheidungen(_db_ctx().save),
                "holen_moeglich": holen is not None}  # fmt: skip

    @app.get("/api/v2/entwicklung")
    def v2_entwicklung():
        return _v2("entwicklung")

    @app.get("/api/v2/kaderplan")
    def v2_kaderplan():
        return lage.kaderplan(_db_ctx(), None, _v2("daten"))  # frisch: Kaufoptionen sind änderbar

    def _spieler_zeile(ctx, uid: str) -> dict:
        z = ctx.df[ctx.df["uid"].astype(str) == uid]
        if z.empty:
            raise HTTPException(status_code=404, detail="Spieler nicht im geladenen Stand.")
        return z.iloc[0].to_dict()

    @app.get("/api/v2/vermerke")
    def v2_vermerke():
        return vermerke.laden(_db_ctx().save)

    @app.post("/api/v2/leihe")
    def v2_leihe(body: LeiheIn):
        ctx = _db_ctx()
        z = _spieler_zeile(ctx, body.uid)
        if z.get("eigen") != "leihe_ein":
            raise HTTPException(status_code=400, detail="Kaufoptionen gibt es nur für Spieler, die ihr ausgeliehen habt.")
        return vermerke.leihe_setzen(ctx.save, body.uid, z["name"], body.option, body.betrag_mio, body.tendenz,
                                     str(ctx.stand.get("datum") or "")[:10])  # fmt: skip

    @app.post("/api/v2/gescoutet")
    def v2_gescoutet(body: GescoutetIn):
        """Markierung setzen; mit laufendem FM27 gleich die sichtbaren Attribute lesen."""
        ctx = _db_ctx()
        z = _spieler_zeile(ctx, body.uid)
        if z.get("own") is True or z.get("eigen") in ("kader", "leihe_ein", "leihe_aus"):
            raise HTTPException(status_code=400, detail="Eigene Spieler haben immer genaue Attribute.")
        conn = common.connect(ctx.db_path)
        werte, hinweis = False, None
        try:
            vermerke.scout_setzen(conn, ctx.save, body.uid, z["name"], str(ctx.stand.get("datum") or "")[:10], body.an)
            if body.an:
                try:
                    werte = scouten(conn, ctx.save, body.uid) if scouten else False
                except SystemExit as e:
                    hinweis = _fehler(e).detail
        finally:
            conn.close()
        ctx.attrs.pop(body.uid, None)  # Attribut-Cache des Kontexts
        ctx.attr_datum.pop(body.uid, None)
        return {"gescoutet": body.an, "werte": werte, "hinweis": hinweis}

    def _staemme() -> dict:
        return {f["slot"]: (f["spieler"] or {}).get("uid") for f in _v2("lage")["feld"]}

    @app.get("/api/v2/schatten")
    def v2_schatten():
        ctx, d = _db_ctx(), _v2("daten")
        return schatten.gemerkte(ctx, d.slots, vermerke.laden(ctx.save)["schattenkader"], _staemme(), d.cfg["schattenkader"])

    @app.get("/api/v2/schatten/vorschlaege")
    def v2_schatten_vorschlaege(slot: str, max_alter: int | None = None, max_wert_mio: float | None = None,
                                min_minuten: int = 900, auslaufend: bool = False):  # fmt: skip
        ctx, d = _db_ctx(), _v2("daten")
        if slot not in d.slots:
            raise HTTPException(status_code=404, detail=f"Den Platz '{slot}' gibt es in der Formation nicht.")
        try:
            return schatten.vorschlaege(
                ctx, d.slots[slot], _staemme().get(slot), set(vermerke.laden(ctx.save)["schattenkader"]), d.cfg["schattenkader"],
                d.heute, max_alter=max_alter, max_wert_mio=max_wert_mio, min_minuten=min_minuten, auslaufend=auslaufend,
            )  # fmt: skip
        except SystemExit as e:
            raise _fehler(e) from None

    @app.post("/api/v2/schatten")
    def v2_merken(body: MerkenIn):
        ctx = _db_ctx()
        alt = vermerke.laden(ctx.save)["schattenkader"].get(body.uid)
        if not body.an:
            vermerke.vergessen(ctx.save, body.uid)
            return {"name": (alt or {}).get("name")}
        if body.slot not in _v2("daten").slots:
            raise HTTPException(status_code=400, detail=f"Den Platz '{body.slot}' gibt es in der Formation nicht.")
        if alt is None:  # Gemerkte dürfen im Stand fehlen, neue nicht
            z = _spieler_zeile(ctx, body.uid)
            if z.get("own") is True or z.get("eigen") in ("kader", "leihe_ein", "leihe_aus"):
                raise HTTPException(status_code=400, detail="Eigene Spieler stehen schon im Kaderplan.")
            alt = {"name": z["name"]}
        return vermerke.merken(ctx.save, body.uid, alt["name"], body.slot, body.stufe or alt.get("stufe") or "beobachten",
                               alt.get("notiz") or "" if body.notiz is None else body.notiz,
                               str(ctx.stand.get("datum") or "")[:10])  # fmt: skip

    @app.post("/api/v2/spielstand")
    def v2_spielstand():
        """Neue F3-Aufnahmen und importierte Mitschnitte auswerten."""
        ctx = _db_ctx()
        with v2_lock:
            conn = common.connect(ctx.db_path)
            try:
                res = spielstand.aktualisieren(conn, ctx.save, lage.eigener_verein(ctx))
            except SystemExit as e:
                raise _fehler(e) from None
            finally:
                conn.close()
            state["v2_ctx"] = None
        return res

    @app.post("/api/v2/log")
    def v2_log(body: LogIn):
        try:
            return lage.log_eintragen(_db_ctx().save, body.datum, body.model_dump(exclude={"datum"}))
        except SystemExit as e:
            raise _fehler(e) from None

    @app.get("/api/face/{uid}")
    def face(uid: str):
        # nur Ziffern: kein Pfad außerhalb des Faces-Ordners erreichbar
        datei = faces / f"face_{uid}.png" if faces and UID.match(uid) else None
        if not datei or not datei.is_file():
            raise HTTPException(status_code=404, detail="kein Bild")
        return FileResponse(
            datei, media_type="image/png", headers={"Cache-Control": "max-age=86400"}
        )

    @app.post("/api/reload")
    def reload(body: ReloadIn):
        neu = {**state["einstellungen"], **body.model_dump(exclude_none=True)}
        with lock:
            try:
                ctx = laden(neu)
            except SystemExit as e:  # z. B. FMMT nicht erreichbar: alter Kontext bleibt aktiv
                raise _fehler(e, 503) from None
            state["ctx"], state["einstellungen"] = ctx, neu
        return {"stand": ctx.stand, "einstellungen": neu}

    if WEB.exists():
        app.mount("/static", StaticFiles(directory=WEB), name="static")

        @app.get("/")
        def index():
            return FileResponse(WEB / "index.html")

        @app.get("/v2")
        def index_v2():
            return FileResponse(WEB / "v2" / "index.html")

    return app


def am_port(port: int) -> str | None:
    """Wer antwortet auf dem Port? "kaderplaner", "fremd" oder None = frei."""
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=1):
            pass
    except OSError:
        return None
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/meta", timeout=15) as r:
            d = json.loads(r.read())
        return "kaderplaner" if isinstance(d, dict) and "formationen" in d else "fremd"
    except (OSError, ValueError, http.client.HTTPException):
        return "fremd"


def schon_gestartet(port: int, browser: bool) -> bool:
    """True, wenn schon ein Kaderplaner läuft (dann nur die Seite öffnen); Abbruch, wenn der Port anders belegt ist."""
    wer = am_port(port)
    if wer == "fremd":
        common.die(f"Port {port} ist belegt, dort antwortet kein Kaderplaner. Anderen Port wählen: --port {port + 1}")
    if wer is None:
        return False
    url = f"http://127.0.0.1:{port}/v2"
    print(f"Der Kaderplaner läuft schon: {url}. Für einen Neustart zuerst das andere Fenster schließen.", flush=True)
    if browser:
        webbrowser.open(url)
    return True


def main(argv=None) -> None:
    common.setup_stdout()
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    common.add_common_args(ap)
    ap.add_argument(
        "--quelle", choices=["auto", "db", "live"], default="auto",
        help="auto (Default): live, wenn FM27 lesbar ist, sonst DB",
    )  # fmt: skip
    ap.add_argument(
        "--verein", help="Eigener Verein (Default: häufigster Verein im Kader-Snapshot)"
    )
    ap.add_argument("--url", default=live.DEFAULT_URL, help="FMMT-27-Server für --quelle live")
    ap.add_argument("--pool-min-stufe", default="Gut", help="Vergleichspool der Anker")
    ap.add_argument(
        "--anker-min-n", type=int, default=100, help="Mindestwerte je Statistik im Pool"
    )
    ap.add_argument("--port", type=int, default=8700)
    ap.add_argument("--kein-browser", action="store_true")
    ap.add_argument(
        "--faces", help=f"Ordner mit face_<uid>.png (Default: $FM27_FACES oder {FACES_STANDARD})"
    )
    ap.add_argument(
        "--fmmt", help=f"FMMT-27-Ordner (Default: $FM27_FMMT oder {fmmt.FMMT_STANDARD})"
    )
    ap.add_argument("--kein-fmmt", action="store_true", help="FMMT-27-Reader nicht mitstarten")
    a = ap.parse_args(argv)
    save = common.resolve_save(a.save)
    if schon_gestartet(a.port, not a.kein_browser):
        return
    print(f"Kaderplaner ({save}) startet. Das Laden dauert bis zu zwei Minuten, erst danach ist die Seite erreichbar.",
          flush=True)  # fmt: skip

    reader = None
    if not a.kein_fmmt:
        reader = fmmt.Reader(a.url, fmmt.ordner(a.fmmt))
        atexit.register(reader.stoppen)
        ergebnis = reader.sicherstellen()
        print(
            f"FMMT-27-Reader: {ergebnis}" + (" (FM27 lesbar)" if fmmt.spiel_bereit(a.url) else "")
        )

    def laden(e: dict) -> planer.Kontext:
        if e["quelle"] == "live" and reader:
            reader.sicherstellen()  # z. B. nach "Neu laden: live", falls der Reader inzwischen beendet wurde
        return planer.kontext_laden(
            save, e["quelle"], a.verein, a.url, a.db, a.config_dir,
            pool_min_stufe=e["pool_min_stufe"], anker_min_n=e["anker_min_n"],
        )  # fmt: skip

    def erfassen(schnell: bool) -> dict:
        if reader:
            reader.sicherstellen()
        antwort = spiele.abrufen(a.url, schnell)
        conn = common.connect(a.db)
        try:
            res = spiele.erfassen(conn, save, antwort["lists"])
        finally:
            conn.close()
        return {**res, "modus": antwort.get("mode"), "sekunden": antwort.get("seconds")}

    def holen() -> dict:
        if reader:
            reader.sicherstellen()
        hinweise: list[str] = []
        conn = common.connect(a.db)
        try:
            res = live.stand_holen(conn, save, a.url, hinweise.append, a.config_dir)
        finally:
            conn.close()
        return {**res, "hinweise": hinweise}

    def scouten(conn, save_: str, uid: str) -> bool:
        if reader:
            reader.sicherstellen()
        return live.scout_lesen(conn, save_, uid, a.url, a.config_dir)

    quelle = a.quelle
    if quelle == "auto":
        quelle = "live" if fmmt.spiel_bereit(a.url) else "db"
    start = {"quelle": quelle, "pool_min_stufe": a.pool_min_stufe, "anker_min_n": a.anker_min_n}
    faces = faces_ordner(a.faces)
    if faces is None:
        print("Hinweis: kein Faces-Ordner gefunden, Spielerbilder werden durch Initialen ersetzt.")
    try:
        app = create_app(laden, start, faces, erfassen, a.url, holen=holen, scouten=scouten)
    except SystemExit as e:
        if quelle != "live" or a.quelle == "live":
            raise
        print(f"Live-Daten nicht ladbar ({getattr(e, 'meldung', e)}), weiter mit der DB.")
        start["quelle"] = "db"
        app = create_app(laden, start, faces, erfassen, a.url, holen=holen, scouten=scouten)
    print(f"Quelle: {start['quelle']}")

    import uvicorn

    if schon_gestartet(a.port, not a.kein_browser):  # während des Ladens ein zweites Mal gestartet
        return
    url = f"http://127.0.0.1:{a.port}/"
    print(f"Bereit: {url}v2 (bisherige Version: {url}). Dieses Fenster offen lassen, Strg+C beendet.", flush=True)
    if not a.kein_browser:
        threading.Timer(1.0, webbrowser.open, args=(url + "v2",)).start()
    uvicorn.run(app, host="127.0.0.1", port=a.port, log_level="warning")


if __name__ == "__main__":
    main()
