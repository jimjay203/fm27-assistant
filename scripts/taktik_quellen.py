"""Datenquellen der Taktiktafel: F3-Exporte (Taktikeditor, Spielansicht, Gegnerbericht) und Mitschnitte.

F3-Exporte enthalten Texte mit Pixelposition und Elementnamen; zugeordnet wird über die Elementnamen. Mitschnitte
liefern gemessene Positionen (Durchschnittsformen und Szenen rund um Ballgewinn/-verlust).
"""

from __future__ import annotations

import json
import re
import sqlite3
import threading
from functools import lru_cache
from pathlib import Path

import namen
import spieldaten
import spielimport
import spielkennzahlen as kz
from spieldaten import JE_SEKUNDE

BILDSCHIRM_ORDNER = spieldaten.LOG_ORDNER / "bildschirm"
FORMATION = re.compile(r"^[2-6](-\d){2,4}")


def _sauber(text: str) -> str:
    return re.sub(r"<[^>]+>", "", text).replace("\xa0", " ").strip()


def _texte(pfad: Path) -> list[dict]:
    d = json.loads(Path(pfad).read_text(encoding="utf-8-sig"))
    return [{**t, "text": _sauber(t["text"]), "pfad": t.get("pfad", [])} for t in d.get("texte", [])]


# ---------------------------------------------------------------------- F3: Taktikeditor


def _raster_code(x: float, y: float, formation: str) -> str:
    """Positionscode aus der Lage des Rollenknopfs im Editor (Bildschirmraster bei 3840x2160)."""
    spalte = 0 if x < 100 else 1 if x < 200 else 2 if x < 260 else 3 if x < 360 else 4
    if y > 820:
        return "GK"
    if y > 690:
        return ("DL", "DCL", "DC", "DCR", "DR")[spalte]
    if y > 575:
        return ("WBL", "DML", "DMC", "DMR", "WBR")[spalte]
    hohe_fluegel = formation.startswith(("4-2-3-1", "4-3-3", "3-4-3", "4-2-4", "5-2-3"))
    if spalte in (0, 4) and y > 375 and hohe_fluegel:
        return ("AML", "", "", "", "AMR")[spalte]
    if y > 465:
        return ("ML", "MCL", "MC", "MCR", "MR")[spalte]
    if y > 375:
        return ("AML", "AMCL", "AMC", "AMCR", "AMR")[spalte]
    return ("STL", "STL", "ST", "STR", "STR")[spalte]


def _editor(texte: list[dict]) -> dict | None:
    """Taktikeditor: je Position die Rolle mit (IP) und ohne (OOP) Ball und der Spieler darunter."""
    knoepfe = {
        ph: [t for t in texte if f"{ph}RoleButtonRemapper" in t["pfad"]] for ph in ("IP", "OOP")
    }
    basis = knoepfe["IP"] or knoepfe["OOP"]
    if len(basis) < 11:
        return None
    formation = next(
        (t["text"] for t in texte if "tactics-picker" in t["pfad"] and FORMATION.match(t["text"])), ""
    )
    codes = {
        t["text"]: t["pfad"][-2] for t in texte
        if len(t["pfad"]) >= 3 and t["pfad"][-3] == "FMTacticsPanel"
    }  # fmt: skip
    namen = [t for t in texte if t["pfad"] and t["pfad"][-1] == "PlayerNameText"]
    spieler = []
    for k in basis[:11]:
        name = next(
            (n["text"] for n in namen if abs(n["x"] - k["x"]) < 45 and 0 < n["y"] - k["y"] < 45), None
        )  # fmt: skip
        andere = next(
            (o["text"] for o in knoepfe["OOP"] if abs(o["y"] - k["y"]) < 10 and 0 < o["x"] - k["x"] < 60), None
        ) if knoepfe["IP"] else k["text"]  # fmt: skip
        code = codes.get(name) or _raster_code(k["x"], k["y"], formation)
        spieler.append({
            "code": code, "name": name, "rolle_mit": k["text"] if knoepfe["IP"] else None, "rolle_ohne": andere,
        })  # fmt: skip
    nur = None if knoepfe["IP"] and knoepfe["OOP"] else "mit" if knoepfe["IP"] else "ohne"
    return {"art": "taktik", "titel": formation or "Taktik", "nur": nur, "spieler": spieler}


# ---------------------------------------------------------------------- F3: Spielansicht


def _spielansicht(texte: list[dict]) -> dict | None:
    """Formationskacheln beider Mannschaften (links Heim, rechts Gast), Rollen mit Ball."""
    namen = [
        t for t in texte
        if len(t["pfad"]) >= 3 and t["pfad"][-2:] == ["Player", "Name"] and "tactics-pitch-match-switch" in t["pfad"]
    ]  # fmt: skip
    if len(namen) < 14:
        return None
    mitte = (min(t["x"] for t in namen) + max(t["x"] for t in namen)) / 2
    rollen = [t for t in texte if t["pfad"] and t["pfad"][-1] == "PositionContainer"]
    titel = [t for t in texte if t["pfad"] and t["pfad"][-1] == "FormationViewPastMatch"
             or "formation-title-match-switch" in t["pfad"]]  # fmt: skip
    seiten: list[list[dict]] = [[], []]
    for n in namen:
        code = n["pfad"][-3]
        rolle = next(
            (r["text"] for r in rollen if code in r["pfad"] and abs(r["x"] - n["x"]) < 60 and 0 < n["y"] - r["y"] < 35),
            None,
        )
        seiten[int(n["x"] > mitte)].append({"code": code, "name": n["text"], "rolle_mit": rolle, "rolle_ohne": None})
    teams = []
    for i in (0, 1):
        kopf = next((t["text"] for t in titel if (t["x"] > mitte) == bool(i)), "")
        teams.append({"name": kopf.split(" Formation")[0] or ("Heim" if i == 0 else "Gast"), "spieler": seiten[i]})
    return {"art": "spiel", "titel": " – ".join(t["name"] for t in teams), "teams": teams}


# ---------------------------------------------------------------------- F3: Gegnerbericht


def _bericht(texte: list[dict]) -> dict | None:
    """Erwartete Formationen mit Anteil, getrennt nach mit und ohne Ball."""
    listen = {}
    for phase, merkmal in (("mit", "IP-ComponentElement"), ("ohne", "OOP-BindingRemapper")):
        zellen = [t for t in texte if merkmal in t["pfad"] and t["pfad"][-1] == "View"]
        liste = []
        for t in zellen:
            if not FORMATION.match(t["text"]):
                continue
            anteil = next(
                (z["text"] for z in zellen if abs(z["y"] - t["y"]) < 10 and z["text"].endswith("%")), None
            )  # fmt: skip
            liste.append({"formation": t["text"], "anteil": anteil})
        listen[phase] = sorted(
            liste, key=lambda e: -float((e["anteil"] or "0").rstrip(" %").replace(",", ".") or 0)
        )
    if not listen["mit"] and not listen["ohne"]:
        return None
    verein = next(
        (t["text"] for t in texte if "ViewedEntityTypeSwitch" in t["pfad"] and "ClubName" in t["pfad"]), None
    )  # fmt: skip
    return {"art": "bericht", "titel": "Gegnerbericht", "verein": verein, **listen}


@lru_cache(maxsize=512)
def _lesen(pfad: str, stand: float) -> tuple:
    texte = _texte(Path(pfad))
    treffer = [e for e in (_editor(texte), _spielansicht(texte), _bericht(texte)) if e]
    return tuple(treffer)


def bildschirme(ordner: Path = BILDSCHIRM_ORDNER, je_art: int = 8, kader: set[str] | None = None) -> list[dict]:
    """Die neuesten verwertbaren F3-Exporte, je Art höchstens `je_art`, gleiche Inhalte nur einmal."""
    if not ordner.is_dir():
        return []
    ergebnis, anzahl, gesehen = [], {}, set()
    for f in sorted(ordner.glob("*.json"), reverse=True):
        try:
            eintraege = _lesen(str(f), f.stat().st_mtime)
        except (OSError, ValueError, KeyError):
            continue
        for e in fuer_save(list(eintraege), kader or set()):
            # Gegnerberichte: je Verein nur der neueste
            inhalt = e.get("verein") if e["art"] == "bericht" and e.get("verein") else e
            schluessel = json.dumps([e["art"], inhalt], sort_keys=True, ensure_ascii=False)
            if schluessel in gesehen or anzahl.get(e["art"], 0) >= je_art:
                continue
            gesehen.add(schluessel)
            anzahl[e["art"]] = anzahl.get(e["art"], 0) + 1
            z = f.stem  # JJJJMMTT_HHMMSS_mmm (Echtzeit)
            ergebnis.append({**e, "datei": f.name, "aufgenommen": f"{z[6:8]}.{z[4:6]}. {z[9:11]}:{z[11:13]}"})
    return ergebnis


# ---------------------------------------------------------------------- Zugehörigkeit zum Save


def kader_namen(conn: sqlite3.Connection, save: str) -> set[str]:
    """Normalisierte Namen aus dem neuesten Kader-Export; leer = kein Kader bekannt."""
    return {
        namen.name_norm(r[0])
        for r in conn.execute(
            "SELECT name FROM players WHERE snapshot_id=(SELECT id FROM snapshots WHERE save=? "
            "AND view_type='kader' ORDER BY ingame_date DESC, id DESC LIMIT 1)",
            (save,),
        )
        if r[0]
    }


def _eigene(spieler: list[dict], kader: set[str]) -> int:
    """Wie viele der Aufstellung (oft nur Nachnamen) stehen im Kader?"""
    gesucht = [namen.name_norm(p["name"]) for p in spieler if p.get("name")]
    return sum(any(k == n or k.endswith(" " + n) for k in kader) for n in gesucht)


def fuer_save(eintraege: list[dict], kader: set[str]) -> list[dict]:
    """F3-Exporte anderer Saves aussortieren (der Ordner gilt für das ganze Spiel). In der Spielansicht wird die
    eigene Mannschaft markiert. Gegnerberichte tragen keine Spieler und bleiben (mit Vereinsname)."""
    if not kader:
        return eintraege
    ergebnis = []
    for e in eintraege:
        if e["art"] == "taktik" and _eigene(e["spieler"], kader) < 7:
            continue
        if e["art"] == "spiel":
            treffer = [_eigene(t["spieler"], kader) for t in e["teams"]]
            if max(treffer) < 7:
                continue
            wir = treffer.index(max(treffer))
            e = {**e, "teams": [{**t, "wir": i == wir} for i, t in enumerate(e["teams"])]}
        ergebnis.append(e)
    return ergebnis


# ---------------------------------------------------------------------- Mitschnitte


def spiele(conn: sqlite3.Connection, save: str) -> list[dict]:
    conn.executescript(spielimport.SCHEMA)
    return [
        {"datum": d, "gegner": g}
        for d, g in conn.execute("SELECT datum, gegner FROM spiel_logs WHERE save=? ORDER BY datum DESC", (save,))
    ]


@lru_cache(maxsize=3)
def _spiel(pfad: str, stand: float, config_dir: str | None):
    return spieldaten.laden(Path(pfad), True, config_dir)


def spiel_laden(conn, save: str, datum: str, gegner: str, archiv: Path, config_dir=None):
    """-> (Spiel, eigenes Team). Nur importierte (also beendete) Spiele."""
    r = conn.execute(
        "SELECT datei, quelle FROM spiel_logs WHERE save=? AND datum=? AND gegner=?", (save, datum, gegner)
    ).fetchone()
    if not r:
        raise KeyError(f"Kein Mitschnitt {datum} gegen {gegner}.")
    pfad = next((p for p in (archiv / r[0], spieldaten.LOG_ORDNER / r[1]) if p.is_file()), None)
    if pfad is None:
        raise KeyError(f"Mitschnitt-Datei fehlt: {r[0]}")
    spiel = _spiel(str(pfad), pfad.stat().st_mtime, str(config_dir) if config_dir else None)
    return spiel, spieldaten.unser_team(spiel, conn, save)


def _tafel(quer: float, laengs: float) -> tuple[float, float]:
    """Meter (aus Sicht der Mannschaft, die nach oben spielt) -> Tafelkoordinaten."""
    x = 50 + quer / 68 * 100
    y = 50 - laengs / 105 * 100
    return round(min(100, max(0, x)), 1), round(min(100, max(0, y)), 1)


def formen(spiel, wir: int) -> dict:
    """Durchschnittsformen beider Mannschaften mit/ohne Ball, je aus eigener Sicht (11 meist gemessene)."""
    ergebnis = {}
    with _RASTER_LOCK:
        try:
            _formen(spiel, wir, ergebnis)
        finally:  # sonst hält spielkennzahlen jeden angeklickten Mitschnitt im Speicher
            kz._SPIELE.pop(id(spiel), None)
            kz._raster_cache.cache_clear()
    return ergebnis


_RASTER_LOCK = threading.Lock()


def _formen(spiel, wir: int, ergebnis: dict) -> None:
    for seite, team in (("wir", wir), ("gegner", 1 - wir)):
        torwart = {s.uid for s in spiel.spieler.values() if s.team == team and s.index in spiel.torwart(team)}
        je = kz.mittlere_positionen(spiel, team, mindest=60)
        ergebnis[seite] = {}
        for mit, name in ((True, "mit"), (False, "ohne")):
            meiste = sorted(je[mit].items(), key=lambda kv: -kv[1][2])[:11]
            ergebnis[seite][name] = [
                {
                    "name": spiel.name(uid), "code": "GK" if uid in torwart else "",
                    "x": _tafel(q, laengs)[0], "y": _tafel(q, laengs)[1],
                }
                for uid, (q, laengs, _) in meiste
            ]  # fmt: skip


def _schuss_danach(spiel, e, team: int, schuesse: list) -> bool:
    return kz.schuss_binnen(spiel, e, team, schuesse, 15)


def szenenliste(spiel, wir: int) -> list[dict]:
    """Ballgewinne und -verluste mit Ort und Folge (Schuss binnen 15 s)."""
    gewinne, verluste = kz.wechsel_des_ballbesitzes(spiel, wir)
    schuesse = spielimport.schuesse(spiel)
    ergebnis = []
    for art, liste, wer in (("gewinn", gewinne, wir), ("verlust", verluste, 1 - wir)):
        for e, (_, laengs) in liste:
            ergebnis.append({
                "ts": e.ts, "art": art, "minute": spiel.minute(e.ts), "drittel": kz.drittel(laengs),
                "spieler": spiel.name(e.uids[0]), "schuss": _schuss_danach(spiel, e, wer, schuesse),
            })  # fmt: skip
    return sorted(ergebnis, key=lambda s: s["ts"])


def szene(spiel, wir: int, ts: int, davor_s: int = 2, danach_s: int = 8) -> dict:
    """Gemessene Bewegungen rund um den Zeitpunkt, 2 Bilder je Sekunde, alles aus unserer Sicht (wir nach oben)."""
    bilder = []
    richtung = spiel.richtung(wir, ts)
    torwart = {t: spiel.torwart(t) for t in (0, 1)}
    for t in range(max(0, ts - davor_s * JE_SEKUNDE), ts + danach_s * JE_SEKUNDE + 1, JE_SEKUNDE // 2):
        positionen = spiel.positionen(t)
        if not positionen:
            continue
        spieler = []
        for uid, p in positionen.items():
            s = spiel.spieler[uid]
            x, y = _tafel(p[0] * richtung, p[2] * richtung)
            spieler.append({
                "uid": uid, "name": s.name, "wir": s.team == wir, "code": "GK" if s.index in torwart[s.team] else "",
                "x": x, "y": y,
            })  # fmt: skip
        ball = spiel.ball_bei(t)
        xy = _tafel(ball[0] * richtung, ball[2] * richtung) if ball else None
        bilder.append({
            "s": round((t - ts) / JE_SEKUNDE, 2), "spieler": spieler, "ball": {"x": xy[0], "y": xy[1]} if xy else None,
        })  # fmt: skip
    soll = (davor_s + danach_s) * 2 + 1
    return {"bilder": bilder, "abdeckung": round(len(bilder) / soll, 2)}

