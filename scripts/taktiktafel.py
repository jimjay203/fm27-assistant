"""Taktiktafel: Formen aus Vorlagen und Auswertung zweier Mannschaften auf dem Feld.

Alles hier ist eine GEOMETRISCHE Ableitung aus Positionen, nicht die FM-Engine. Tafelkoordinaten: x 0..100 (68 m,
links -> rechts), y 0..100 (105 m), y = 0 ist das Tor, auf das "wir" spielen. Vorlagen liegen aus Sicht der
jeweiligen Mannschaft vor; der Gegner wird in der Oberfläche gespiegelt.
"""

from __future__ import annotations

import itertools
import math

import common

BREITE_M, LAENGE_M = 68.0, 105.0
Y_ABWEHR, Y_STURM = 75.0, 16.0  # Bezugslinien der Codes in config/taktiktafel.yaml
BAHNEN = ((21.0, "Flügel links"), (37.0, "Halbraum links"), (63.0, "Zentrum"), (79.0, "Halbraum rechts"),
          (101.0, "Flügel rechts"))  # fmt: skip
DRITTEL = ("vorderes Drittel", "Mitteldrittel", "eigenes Drittel")  # aus unserer Sicht, von y = 0 an


def config(config_dir=None) -> dict:
    return common.load_yaml("taktiktafel.yaml", config_dir)


def form(cfg: dict, vorlage: str | list[str], rolle: str, zone: str) -> list[dict]:
    """Vorlage (Name oder Codeliste) als Spielerliste; rolle "mit"/"ohne" Ball, zone "aufbau"/"mitte"/"angriff"
    (aus Sicht der Elf am Ball)."""
    band = cfg["baender"][rolle][zone]
    spieler = []
    for code in cfg["vorlagen"][vorlage] if isinstance(vorlage, str) else vorlage:
        x, y = cfg["codes"][code]
        if code == "GK":
            y = band["tw"]
        else:
            anteil = (y - Y_ABWEHR) / (Y_STURM - Y_ABWEHR)
            y = band["hinten"] + anteil * (band["vorne"] - band["hinten"])
            x = 50 + (x - 50) * band["breite"]
        spieler.append({"code": code, "x": round(x, 1), "y": round(min(97, max(3, y)), 1)})
    return spieler


def aufstellung(cfg: dict, spieler: list[dict]) -> dict:
    """F3-Aufstellung ({code, name, rolle_mit, rolle_ohne}) als Formen je Phase und Ballzone."""
    bekannt = [p for p in spieler if p["code"] in cfg["codes"]]
    ergebnis = {}
    for rolle, zonen_ in cfg["baender"].items():
        ergebnis[rolle] = {}
        for zone in zonen_:
            lage = form(cfg, [p["code"] for p in bekannt], rolle, zone)
            ergebnis[rolle][zone] = [
                {**xy, "name": p["name"], "rolle": p.get(f"rolle_{rolle}")} for xy, p in zip(lage, bekannt, strict=True)
            ]
    return ergebnis


def formen(cfg: dict) -> dict:
    return {
        name: {r: {z: form(cfg, name, r, z) for z in cfg["baender"][r]} for r in cfg["baender"]}
        for name in cfg["vorlagen"]
    }


# ---------------------------------------------------------------------- Auswertung


def _m(a: dict, b: dict) -> float:
    return math.hypot((a["x"] - b["x"]) * BREITE_M / 100, (a["y"] - b["y"]) * LAENGE_M / 100)


def bahn(x: float) -> str:
    return next(name for grenze, name in BAHNEN if x < grenze)


def drittel(y: float) -> str:
    return DRITTEL[0 if y < 100 / 3 else 1 if y < 200 / 3 else 2]


def _feld(spieler: list[dict]) -> list[dict]:
    """Ohne Torwart (Code GK, sonst niemand)."""
    return [s for s in spieler if s.get("code") != "GK"]


def linien(spieler: list[dict], neu_ab_m: float) -> list[dict]:
    """Feldspieler nach Höhe in Linien gruppiert, von oben (y klein) nach unten."""
    gruppen: list[list[dict]] = []
    for s in sorted(_feld(spieler), key=lambda s: s["y"]):
        if gruppen and (s["y"] - gruppen[-1][-1]["y"]) * LAENGE_M / 100 < neu_ab_m:
            gruppen[-1].append(s)
        else:
            gruppen.append([s])
    return [{"y": round(sum(s["y"] for s in g) / len(g), 1), "spieler": len(g)} for g in gruppen]


def zonen(wir: list[dict], gegner: list[dict]) -> list[dict]:
    """Zählung der Feldspieler je Drittel und Bahn."""
    ergebnis = []
    for d, dname in enumerate(DRITTEL):
        x0 = 0.0
        for grenze, bname in BAHNEN:
            x1 = min(grenze, 100.0)

            def anzahl(liste, d=d, x0=x0, grenze=grenze):
                return sum(
                    1 for s in _feld(liste)
                    if x0 <= s["x"] < grenze and min(2, int(s["y"] * 3 // 100)) == d
                )  # fmt: skip

            ergebnis.append({
                "drittel": dname, "bahn": bname, "x": x0, "y": round(d * 100 / 3, 2), "w": x1 - x0,
                "h": round(100 / 3, 2), "wir": anzahl(wir), "gegner": anzahl(gegner),
            })  # fmt: skip
            x0 = grenze
    return ergebnis


def _summe(z: list[dict], seite: str, drittel_: str, bahnen: tuple[str, ...]) -> int:
    return sum(f[seite] for f in z if f["drittel"] == drittel_ and f["bahn"] in bahnen)


ZENTRAL = ("Halbraum links", "Zentrum", "Halbraum rechts")


def auswerten(cfg: dict, wir: list[dict], gegner: list[dict], ball_bei: str, ball: dict | None = None) -> dict:
    """wir/gegner: [{code?, x, y, name?}] in Tafelkoordinaten; ball_bei "wir" | "gegner"."""
    s = cfg["schwellen"]
    angreifer, verteidiger = (wir, gegner) if ball_bei == "wir" else (gegner, wir)
    frei = []
    for i, a in enumerate(angreifer):
        if a.get("code") == "GK" or not verteidiger:
            continue
        naechster = min(_m(a, v) for v in verteidiger)
        if naechster >= s["frei_ab_m"]:
            frei.append({"index": i, "abstand_m": round(naechster, 1), "bahn": bahn(a["x"]),
                         "drittel": drittel(a["y"])})  # fmt: skip

    block = _feld(verteidiger)
    reihen = linien(verteidiger, s["linie_neu_ab_m"])
    abstaende = [round((b["y"] - a["y"]) * LAENGE_M / 100, 1) for a, b in itertools.pairwise(reihen)]
    breite = {
        seite: round((max(p["x"] for p in f) - min(p["x"] for p in f)) * BREITE_M / 100, 1) if f else 0
        for seite, f in (("wir", _feld(wir)), ("gegner", _feld(gegner)))
    }
    z = zonen(wir, gegner)
    um_ball = None
    if ball:
        um_ball = {
            seite: sum(1 for p in liste if _m(p, ball) <= s["ball_radius_m"])
            for seite, liste in (("wir", wir), ("gegner", gegner))
        }
    return {
        "zonen": z, "frei": frei, "linien": reihen, "linien_abstaende_m": abstaende, "breite_m": breite,
        "block_laenge_m": round((max(p["y"] for p in block) - min(p["y"] for p in block)) * LAENGE_M / 100, 1)
        if block else 0,
        "um_ball": um_ball,
        "hinweise": hinweise(cfg, z, frei, angreifer, ball_bei, abstaende, breite),
    }  # fmt: skip


def hinweise(cfg, z, frei, angreifer, ball_bei, abstaende, breite) -> list[dict]:
    """Regelbasierte Beobachtungen (Zahlen) mit einer Idee; die Idee ist eine eigene Annahme."""
    ergebnis: list[dict] = []
    wir_am_ball = ball_bei == "wir"

    def neu(art, titel, text, idee):
        ergebnis.append({"art": art, "titel": titel, "text": text, "idee": idee})

    for d in DRITTEL:
        w, g = _summe(z, "wir", d, ZENTRAL), _summe(z, "gegner", d, ZENTRAL)
        if d == "Mitteldrittel" and w < g:
            neu("problem", "Unterzahl im Mittelfeldzentrum", f"Zentrum und Halbräume im {d}: {w} gegen {g}.",
                "Eine Spitze oder den Zehner tiefer holen oder einen Außenverteidiger einrücken lassen." if wir_am_ball
                else "Flügel enger stellen oder eine Spitze auf den gegnerischen Sechser ansetzen.")  # fmt: skip
        elif d == "Mitteldrittel" and w > g and wir_am_ball:
            neu("chance", "Überzahl im Mittelfeldzentrum", f"Zentrum und Halbräume im {d}: {w} gegen {g}.",
                "Aufbau durch die Mitte; der freie Mann sollte anspielbar stehen.")  # fmt: skip

    # letzte Linie: eigenes Drittel (wir verteidigen) bzw. gegnerisches Drittel (wir greifen an)
    alle = tuple(n for _, n in BAHNEN)
    d = DRITTEL[0] if wir_am_ball else DRITTEL[2]
    w, g = _summe(z, "wir", d, alle), _summe(z, "gegner", d, alle)
    if not wir_am_ball and g >= 1 and w <= g:
        neu("problem", "Keine Überzahl in der letzten Linie", f"Eigenes Drittel: {w} gegen {g} Angreifer.",
            "Einen Sechser vor der Kette absichern lassen oder die Außenverteidiger tiefer halten.")  # fmt: skip
    if wir_am_ball and w >= 1 and w >= g:
        neu("chance", "Gleich- oder Überzahl vorne", f"Gegnerisches Drittel: {w} gegen {g}.",
            "Schnell in die Tiefe spielen, solange die Kette nicht in Überzahl ist.")  # fmt: skip
    d = DRITTEL[2] if wir_am_ball else DRITTEL[0]
    w, g = _summe(z, "wir", d, alle), _summe(z, "gegner", d, alle)
    if wir_am_ball and g >= 2 and g >= w:
        neu("problem", "Aufbau unter Druck", f"Eigenes Drittel: {w} gegen {g} Pressende (ohne Torwart).",
            "Torwart einbinden, einen Sechser abkippen lassen oder das erste Pressing lang überspielen.")  # fmt: skip

    for seite, bahnen_ in (("links", ("Flügel links",)), ("rechts", ("Flügel rechts",))):
        freie = [f for f in frei if f["bahn"] in bahnen_]
        if not freie:
            continue
        namen = ", ".join(angreifer[f["index"]].get("name") or angreifer[f["index"]].get("code", "?") for f in freie)
        if wir_am_ball:
            neu("chance", f"Freier Flügel {seite}", f"{namen}: kein Gegner im Umkreis von "
                f"{cfg['schwellen']['frei_ab_m']} m.", f"Spiel nach {seite} verlagern.")  # fmt: skip
        else:
            neu("problem", f"Gegner frei auf dem Flügel {seite}", f"{namen}: niemand von uns im Umkreis von "
                f"{cfg['schwellen']['frei_ab_m']} m.", "Breiter verteidigen oder den Außenverteidiger früher "
                "rausschieben lassen.")  # fmt: skip

    luecke = max(abstaende, default=0)
    if luecke > cfg["schwellen"]["linien_abstand_m"]:
        wer = "Beim Gegner" if wir_am_ball else "Bei uns"
        neu("chance" if wir_am_ball else "problem", "Großer Abstand zwischen zwei Linien",
            f"{wer} liegen {luecke:.0f} m zwischen zwei Linien.",
            "Den Raum zwischen den Linien mit Zehner oder einrückendem Flügel besetzen." if wir_am_ball
            else "Linien enger: Defensivlinie höher oder Pressinglinie tiefer.")  # fmt: skip

    if wir_am_ball and breite["wir"] < breite["gegner"]:
        neu("problem", "Schmaler als der gegnerische Block",
            f"Unsere Breite {breite['wir']:.0f} m, Block des Gegners {breite['gegner']:.0f} m.",
            "Breiter spielen, damit der Block sich strecken muss.")  # fmt: skip
    return ergebnis
