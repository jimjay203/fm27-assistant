"""Kaderplaner V2: aktuelle Lage, Befunde, Entwicklung der Talente und Kaderplan über mehrere Saisons.

Setzt auf vorhandene Logik auf und rechnet keine eigenen Scores:
  Rollen-Score, Key-Attribute   scripts/planer.py
  Ability-Index                 scripts/sellkeep.py (gewichtetes Mittel der sichtbaren Attribute)
  Elf, Gegentore, Spielplan     scripts/spielstand.py (Mitschnitte und F3-Aufnahmen)
Schwellen: config/lage.yaml (eigene Annahmen). Befunde sind Vorschläge mit Gegenargument, keine Entscheidungen.
"""

from __future__ import annotations

import datetime as dt
import re
import sys
from collections import Counter, defaultdict
from dataclasses import dataclass, field, replace
from pathlib import Path

import pandas as pd
import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))
import benchmark
import common
import entwicklung
import planer
import sellkeep
import spielstand
import vermerke

GRUPPEN = {"TW": "Torwart", "IV": "Innenverteidigung", "AV": "Außenverteidigung", "FV": "Flügelverteidigung",
           "DM": "Defensives Mittelfeld", "ZM": "Zentrales Mittelfeld", "OM": "Offensives Mittelfeld",
           "AS": "Außenbahn", "FL": "Außenbahn", "ST": "Sturm"}  # fmt: skip


AUSSEN = ("AV", "FV", "AS", "FL")


def de(v: float | None, n: int = 2, vz: bool = False) -> str:
    if v is None or pd.isna(v):
        return "–"
    return (f"{v:+.{n}f}" if vz else f"{v:.{n}f}").replace(".", ",").replace("-", "−")


def bilanz(s: dict) -> str:
    t, v = int(s["tore"] or 0), int(s["vorlagen"] or 0)
    return f"{t} Tor{'' if t == 1 else 'e'}, {v} Vorlage{'' if v == 1 else 'n'} in {s['minuten']:.0f} Minuten"


def tag_de(d: str | None) -> str:
    return f"{d[8:10]}.{d[5:7]}.{d[:4]}" if d else "–"


# ---------------------------------------------------------------------- Positionen und Elf


def seite(slot: dict) -> str:
    return "R" if slot["x"] > 55 else "L" if slot["x"] < 45 else "C"


def passt_position(slot: dict, position: str | None) -> bool:
    """Kann ein Spieler mit dieser FM-Position ("D (RC), WB (R)") den Slot spielen?"""
    teile = benchmark.parse_positions(position)  # deutsche und englische Kürzel
    s = seite(slot)

    def hat(kuerzel: str, wo: str = "") -> bool:
        return any(k == kuerzel and (not wo or wo in w) for k, w in teile)

    p = slot["position"]
    if p == "TW":
        return hat("GK")
    if p == "IV":
        return hat("D", "C")
    if p in ("AV", "FV"):
        return hat("WB", s) or hat("D", s)
    if p == "DM":
        return hat("DM")
    if p == "ZM":
        return hat("M", "C")
    if p == "OM":
        return hat("AM", "C")
    if p == "ST":
        return hat("ST")
    return hat("AM", s) or hat("M", s)


def slots_zuordnen(elf: dict[str, list], slots: dict[str, dict]) -> dict[str, str]:
    """{Slot: uid} mit dem kleinsten Gesamtabstand zwischen mittlerer Position (mit und ohne Ball) und Formation.
    Beide Seiten werden je Achse auf Mittel 0 / Streuung 1 gebracht, weil Teams unterschiedlich hoch stehen."""
    if len(elf) != len(slots):
        return {}
    uids, namen = list(elf), list(slots)

    def norm(werte: list[float]) -> list[float]:
        m = sum(werte) / len(werte)
        s = (sum((w - m) ** 2 for w in werte) / len(werte)) ** 0.5 or 1.0
        return [(w - m) / s for w in werte]

    px = norm([(elf[u][0] + elf[u][2]) / 2 for u in uids])
    py = norm([(elf[u][1] + elf[u][3]) / 2 for u in uids])
    sx = norm([slots[n]["x"] for n in namen])
    sy = norm([-slots[n]["y"] for n in namen])
    beste: dict[int, tuple[float, tuple]] = {0: (0.0, ())}
    for i in range(len(namen)):  # Zuordnung über Teilmengen der Spieler (11 -> 2048 Zustände)
        neu: dict[int, tuple[float, tuple]] = {}
        for maske, (kosten, wahl) in beste.items():
            for j in range(len(uids)):
                if maske >> j & 1:
                    continue
                k = kosten + (px[j] - sx[i]) ** 2 + (py[j] - sy[i]) ** 2
                m = maske | 1 << j
                if m not in neu or k < neu[m][0]:
                    neu[m] = (k, (*wahl, j))
        beste = neu
    wahl = next(iter(beste.values()))[1]
    return {n: uids[j] for n, j in zip(namen, wahl)}


# ---------------------------------------------------------------------- Datengrundlage


@dataclass
class Daten:
    cfg: dict
    formation: str
    slots: dict[str, dict]
    spieler: dict[str, dict]
    spiele: dict[str, dict]  # Mitschnitte der Saison
    plan: dict[str, dict]  # Spielplan
    starts: dict[str, Counter] = field(default_factory=dict)
    heute: str = ""
    saisonwerte: str | None = None  # Datum des Kader-Snapshots mit Minuten, Noten, Toren


def _w(v):
    return None if v is None or (not isinstance(v, (str, list, dict)) and pd.isna(v)) else v


def voller_name(name: str, live: str | None) -> str:
    """Nur gekürzte Namen ("E. Akinsanmiro") durch den Live-Namen ersetzen, und nur bei gleichem Nachnamen
    (Absicherung: bis 24.12.2026 lieferte ein lange laufender Reader teils fremde Nachnamen)."""
    if live and re.match(r"^\w\. ", name) and live[0] == name[0] and live.split()[-1] == name.split()[-1]:
        return live
    return name


def _namen(conn, save: str, uids: list[str]) -> dict[str, str]:
    frage = ",".join("?" * len(uids))
    return dict(conn.execute(
        "SELECT i.player_uid, i.text FROM player_info i JOIN snapshots s ON s.id = i.snapshot_id "
        f"WHERE s.save=? AND i.field='name_live' AND i.player_uid IN ({frage}) ORDER BY i.snapshot_id", (save, *uids)))  # fmt: skip


def _xgp_verlauf(conn, save: str, uid: str) -> list[dict]:
    """Verhinderte Tore (xGP) je Saison: jeweils der letzte Stand, auch bei früheren Vereinen."""
    je = {}
    for tag, xgp, mins in conn.execute(
        "SELECT s.ingame_date, x.value, p.minutes FROM snapshots s JOIN players p ON p.snapshot_id=s.id "
        "JOIN player_stats x ON x.snapshot_id=s.id AND x.player_uid=p.player_uid AND x.stat='xgp' "
        "WHERE s.save=? AND p.player_uid=? ORDER BY s.ingame_date, s.id", (save, uid)):  # fmt: skip
        if mins:
            beginn = spielstand.saisonbeginn(tag)
            je[beginn] = {"saison": f"{beginn[:4]}/{int(beginn[2:4]) + 1:02d}", "xgp": xgp, "minuten": mins}
    return [je[k] for k in sorted(je)]


def _werte(plan_slots: dict, ctx, uids: list[str], slots: dict) -> tuple[dict, dict]:
    score, key = defaultdict(dict), defaultdict(dict)
    for sn, s in plan_slots.items():
        for z in s["eigene"]:
            score[z["uid"]][sn] = {"score": z["paar_gew"], "minuten": z.get("minuten_text")}
        for u, k in planer.key_kennzahlen(ctx, s["mit"], s["ohne"], uids).items():
            if k["attribute"] and k.get("key_n"):
                n = int(k["key_n"])
                key[u][sn] = {"n": n, "ok": n - int(k["key_fehlt"] or 0), "fehlt": [
                    {"attribut": a["attribut"], "wert": a["mitte"]} for a in k["ausfaelle"] if a["art"] == "fehlt"]}
    return score, key


def formation_name(ctx) -> str:
    alle = ctx.formationen.get("formationen") or {}
    wunsch = (common.load_taktik(ctx.save) or {}).get("formation") if ctx.save else None
    return wunsch if wunsch in alle else ctx.formationen["standard"]


def daten(ctx, conn, config_dir=None) -> Daten:
    cfg = common.load_yaml("lage.yaml", config_dir)
    name = formation_name(ctx)
    meta = planer.formationen_meta(ctx)[name]["slots"]
    slots = {n: {"position": s["position"], "x": s["x"], "y": s["y"], "mit": s["mit"], "ohne": s["ohne"]}
             for n, s in meta.items()}  # fmt: skip
    eigene = entwicklung._eigene(ctx)
    uids = [str(u) for u in eigene["uid"]]
    f = planer.Filter(min_minuten_eigene=90, top_eigene=99, top_kandidaten=1)
    # nur eigene Spieler bewerten: Die Anker des Vergleichspools stehen schon im Kontext
    p = planer.plan(replace(ctx, df=ctx.df[ctx.df["own"].fillna(False).astype(bool)]), name, {}, f, "score")
    score, key = _werte(p["slots"], ctx, uids, slots)
    voll = _namen(conn, ctx.save, uids)
    kader = conn.execute(
        "SELECT id, ingame_date FROM snapshots WHERE save=? AND view_type='kader' ORDER BY ingame_date DESC, id DESC",
        (ctx.save,)).fetchone()  # fmt: skip
    stat = defaultdict(dict)
    if kader:
        for u, k, v in conn.execute("SELECT player_uid, stat, value FROM player_stats WHERE snapshot_id=?", (kader[0],)):
            stat[u][k] = v
        mins = dict(conn.execute("SELECT player_uid, minutes FROM players WHERE snapshot_id=?", (kader[0],)))
    spieler = {}
    for _, r in eigene.iterrows():
        u = str(r["uid"])
        s = stat.get(u, {})
        spieler[u] = {
            "uid": u, "name": voller_name(r["name"], voll.get(u)), "position": _w(r.get("position")), "alter": _w(r.get("age")),
            "eigen": _w(r.get("eigen")), "verein": _w(r.get("club")), "vertrag": _w(r.get("contract_end")),
            "leihe_bis": _w(r.get("loan_end")), "wert": _w(r.get("value")), "gehalt": _w(r.get("wage")),
            "minuten": _w(mins.get(u)) if kader else None, "note": _w(s.get("wertung_avg")),
            "tore": _w(s.get("tore")), "vorlagen": _w(s.get("assists")), "xg": _w(s.get("xg")), "xa": _w(s.get("xa")),
            "xgp": _w(s.get("xgp")), "gegentore": _w(s.get("gegentore_n")),
            "score": score.get(u, {}), "key": key.get(u, {}),
        }  # fmt: skip
    spiele = spielstand.lesen(conn, ctx.save, "spiel")
    plan = spielstand.lesen(conn, ctx.save, "spielplan")
    heute = max([str(ctx.stand.get("datum") or "")[:10], *spiele, *spielstand.lesen(conn, ctx.save, "tabelle")])
    saison = spielstand.saisonbeginn(heute) if heute else ""
    spiele = {d: s for d, s in spiele.items() if d >= saison}
    d = Daten(cfg, name, slots, spieler, spiele, {k: v for k, v in plan.items() if k >= saison}, heute=heute,
              saisonwerte=kader[1] if kader else None)
    d.starts = {sn: Counter() for sn in slots}
    for s in pflicht(d).values():
        for sn, u in slots_zuordnen(s["elf"], slots).items():
            d.starts[sn][u] += 1
    return d


def pflicht(d: Daten) -> dict[str, dict]:
    """Mitschnitte ohne Testspiele (laut Spielplan; ohne Spielplan zählen alle)."""
    return {t: s for t, s in d.spiele.items() if (d.plan.get(t) or {}).get("wettbewerb") != "Testspiel"}


def stammelf(d: Daten) -> dict[str, str]:
    """Je Slot der meist gespielte Starter; jeder Spieler nur einmal (häufigste Paarung zuerst)."""
    paare = sorted(((n, sn, u) for sn, c in d.starts.items() for u, n in c.items()), key=lambda x: (-x[0], x[1]))
    elf, weg = {}, set()
    for _, sn, u in paare:
        if sn not in elf and u not in weg and u in d.spieler:
            elf[sn] = u
            weg.add(u)
    return elf


def eignung(sp: dict, slot: str) -> float | None:
    k = sp["key"].get(slot)
    return k["ok"] / k["n"] if k else None


# ---------------------------------------------------------------------- Lage


def eigener_verein(ctx) -> str | None:
    """Aus dem Kontext; live steht er nicht im Stand, dann der häufigste Verein der eigenen Spieler."""
    if ctx.stand.get("verein"):
        return ctx.stand["verein"]
    if "eigen" not in ctx.df:
        return None
    clubs = ctx.df.loc[ctx.df["eigen"] == "kader", "club"].dropna()
    return str(clubs.mode().iloc[0]) if len(clubs) else None


def liga(d: Daten, conn, save: str, verein: str | None) -> dict:
    name = Counter(s["wettbewerb"] for s in d.plan.values() if s["wettbewerb"] != "Testspiel").most_common(1)
    out = {"name": name[0][0] if name else None, "spiele": 0}
    erg = [s["tore"] for s in d.plan.values() if s["wettbewerb"] == out["name"] and s["tore"]]
    if erg:
        g, u = sum(a > b for a, b in erg), sum(a == b for a, b in erg)
        out.update(spiele=len(erg), siege=g, remis=u, niederlagen=len(erg) - g - u, punkte=3 * g + u,
                   tore=sum(a for a, _ in erg), gegentore=sum(b for _, b in erg))  # fmt: skip
    tabellen = spielstand.lesen(conn, save, "tabelle")
    if tabellen:
        tag, zeilen = max(tabellen.items())
        wir = next((z for z in zeilen if z["team"] == verein), None)
        if wir:
            rang = lambda k, ab: 1 + sum((z[k] > wir[k]) if ab else (z[k] < wir[k]) for z in zeilen)
            out.update(stand=tag, platz=wir["pos"], teams=len(zeilen), xg=wir["xg_for"], xga=wir["xg_against"],
                       xpunkte=wir["xpts"], xg_rang=rang("xg_for", True), xga_rang=rang("xg_against", False))  # fmt: skip
    return out


def naechste(d: Daten, n: int = 5) -> list[dict]:
    kommend = [(t, s) for t, s in sorted(d.plan.items()) if t >= d.heute and t not in d.spiele and not s["tore"] and s["wettbewerb"] != "Testspiel"]
    return [{"datum": t, **s} for t, s in kommend[:n]]


def pruefdatum(d: Daten) -> tuple[str, str]:
    n = d.cfg["befunde"]["pruefen_nach_spielen"]
    k = naechste(d, n)
    if len(k) < n:
        return f"nach {n} Pflichtspielen", f"{n} Pflichtspiele"
    return k[-1]["datum"], ", ".join(s["gegner"] for s in k)


def _matrix(d: Daten, slot: str, uids: list[str]) -> list[dict]:
    out = []
    for u in uids:
        sp = d.spieler[u]
        e, s = eignung(sp, slot), sp["score"].get(slot)
        if e is not None and s:
            out.append({"uid": u, "name": sp["name"], "eignung": round(e, 3), "score": s["score"],
                        "key": sp["key"][slot], "minuten": s["minuten"]})  # fmt: skip
    return out


def _spielerzeilen(d: Daten, slot: str, uids: list[str]) -> list[dict]:
    felder = ("uid", "name", "alter", "minuten", "note", "tore", "vorlagen", "xg", "xa", "xgp", "gegentore", "eigen")
    return [{**{k: d.spieler[u][k] for k in felder}, "starts": d.starts[slot][u],
             "score": (d.spieler[u]["score"].get(slot) or {}).get("score"), "key": d.spieler[u]["key"].get(slot)}
            for u in uids]  # fmt: skip


def _optionen(d: Daten, slot: str, gesetzt: str) -> list[str]:
    """Alternativen für einen Slot: verfügbare Spieler mit Starts dort oder genug Key-Attributen, die besten zuerst."""
    nah = d.cfg["eignung"]["nah"]
    r = [u for u, sp in d.spieler.items()
         if u != gesetzt and sp["eigen"] != "leihe_aus"
         and (d.starts[slot][u] or (passt_position(d.slots[slot], sp["position"]) and (eignung(sp, slot) or 0) >= nah))
         and (d.slots[slot]["position"] == "TW" or sp["minuten"])]  # fmt: skip
    wert = lambda u: (d.starts[slot][u], (d.spieler[u]["score"].get(slot) or {}).get("score") or 0)
    return sorted(r, key=wert, reverse=True)


def befund_torwart(d: Daten, li: dict, elf: dict, conn, save: str) -> dict | None:
    b = d.cfg["befunde"]
    slot = next((n for n, s in d.slots.items() if s["position"] == "TW"), None)
    if not slot or slot not in elf or "xga" not in li or "gegentore" not in li:
        return None
    mehr = li["gegentore"] - li["xga"]
    if mehr < b["gegentore_ueber_xga"]:
        return None
    tw = d.spieler[elf[slot]]
    verdacht = tw["xgp"] is not None and tw["xgp"] <= b["torwart_xgp"]
    uids = [elf[slot], *_optionen(d, slot, elf[slot])[:3]]
    zeilen = _spielerzeilen(d, slot, uids)
    for z in zeilen:
        z["xgp_verlauf"] = _xgp_verlauf(conn, save, z["uid"])
    passt = (eignung(tw, slot) or 0) >= d.cfg["eignung"]["passt"]
    arten = Counter(g["art"] for s in pflicht(d).values() for g in s["gegentore"])
    alle = sum(arten.values())
    datum, gegner = pruefdatum(d)
    optionen = [{"titel": f"{tw['name']} weiter spielen lassen und messen", "status": "vorschlag" if passt else "möglich",
                 "dafuer": "Die Attribute passen zur Rolle, die Stichprobe ist klein." if passt else "Die Stichprobe ist klein.",
                 "dagegen": "Hält die Phase an, kostet sie weitere Punkte."}]  # fmt: skip
    if arten["Konter"] >= b["konter_min"]:
        optionen.append({"titel": "Absicherung gegen Konter verstärken", "status": "kombinieren",
                         "dafuer": f"{arten['Konter']} von {alle} Gegentoren in Pflichtspielen fielen nach Kontern.",
                         "dagegen": "Kann im Angriff etwas kosten."})  # fmt: skip
    for z in zeilen[1:]:
        letzte = z["xgp_verlauf"][-1] if z["xgp_verlauf"] else None
        fehlt = ", ".join(a["attribut"] for a in (z["key"] or {}).get("fehlt", [])[:4])
        optionen.append({
            "titel": f"Wechsel zu {z['name']}", "status": "danach",
            "dafuer": f"xGP {de(letzte['xgp'], vz=True)} in {letzte['minuten']:.0f} Min. ({letzte['saison']})" if letzte else "",
            "dagegen": "; ".join(x for x in (f"{z['minuten'] or 0:.0f} Min. in dieser Saison",
                                             f"unter der Schwelle: {fehlt}" if fehlt else "") if x),
        })  # fmt: skip
    optionen.append({"titel": "Neuer Torwart", "status": "zuletzt", "dafuer": "",
                     "dagegen": "Erst wenn die eigenen Möglichkeiten geprüft sind; Budget und Fenster beachten."})  # fmt: skip
    return {
        "id": "gegentore", "art": "schlecht", "hebel": "Torwart" if verdacht else "Defensive", "slot": slot, "gewicht": mehr,
        "titel": "Mehr Gegentore, als die Chancen hergeben",
        "text": f"{li['gegentore']} Gegentore bei {de(li['xga'])} xGA in {li['spiele']} Ligaspielen."
                + (f" {tw['name']}: {de(abs(tw['xgp']))} Tore schlechter als erwartet in {tw['minuten']:.0f} Minuten." if verdacht else ""),
        "ursache": (f"Verdacht: {tw['name']} in schwacher Phase, nicht falscher Torwart. Die Attribute passen zur Rolle, die Leistung nicht."
                    if passt else f"Verdacht: {tw['name']} passt nicht gut genug zur Rolle.") if verdacht
                   else "Der Torwart fällt nicht auf. Eher Pech oder die Qualität der zugelassenen Chancen.",
        "spieler": zeilen, "matrix": _matrix(d, slot, uids), "gegentore": _gegentore(d), "optionen": optionen,
        "gegen": ["xGA der Liga und xGP des Torwarts sind verschieden berechnet: zwei Hinweise, nicht zu addieren.",
                  "Der Rollen-Score ist bei Torhütern unsicher, Herauslaufen wird nicht erfasst.",
                  "xGP je Spiel fehlt. Ein einzelnes schlechtes Spiel kann den Wert verzerren."],
        "log": {"bereich": "Taktik", "entscheidung": f"{tw['name']} bleibt im Tor, Absicherung gegen Konter wird geprüft.",
                "kriterium": f"xGP über {gegner} mindestens −1,0; Ausgangswert {de(tw['xgp'], vz=True)} in {tw['minuten']:.0f} Min.",
                "pruefen": datum},
    }  # fmt: skip


def _gegentore(d: Daten) -> dict:
    sp = pflicht(d)
    alle = [{"datum": t, "gegner": s["gegner"], **g} for t, s in sorted(sp.items(), reverse=True) for g in s["gegentore"]]
    schuesse = Counter()
    for s in sp.values():
        schuesse.update(s["gegenschuesse"])
    return {"spiele": len(sp), "tore": alle, "arten": dict(Counter(g["art"] for g in alle)), "schuesse": dict(schuesse)}


def befund_konter(d: Daten) -> dict | None:
    b, g = d.cfg["befunde"], _gegentore(d)
    n, k = len(g["tore"]), g["arten"].get("Konter", 0)
    if not n or k < b["konter_min"] or k / n < b["konter_anteil"]:
        return None
    datum, gegner = pruefdatum(d)
    schuesse = g["schuesse"].get("Konter", 0)
    return {
        "id": "konter", "art": "schlecht", "hebel": "Taktik", "slot": None, "gewicht": k / 3,
        "titel": "Zu anfällig nach Ballverlusten",
        "text": f"{k} von {n} Gegentoren in {g['spiele']} Pflichtspielen fielen nach Kontern, aus nur {schuesse} Konterabschlüssen.",
        "ursache": "Bei Ballverlust stehen zu wenige Spieler hinter dem Ball, oder die Abschlüsse danach sind zu gut.",
        "gegentore": g, "spieler": [], "matrix": [],
        "optionen": [
            {"titel": "Szenen der Kontertore ansehen", "status": "vorschlag", "dafuer": "Zeigt, wo der Ball verloren geht und wer fehlt.",
             "dagegen": "Kostet Zeit vor dem nächsten Spiel."},
            {"titel": "Restverteidigung verstärken: ein defensiver Mittelfeldspieler bleibt tiefer", "status": "danach",
             "dafuer": "Ein Spieler mehr hinter dem Ball.", "dagegen": "Ein Anspieler weniger im Aufbau."},
            {"titel": "Gegenpressing nach Ballverlust anpassen", "status": "danach", "dafuer": "Unterbindet den ersten Pass.",
             "dagegen": "Wer überspielt wird, fehlt hinten."}],
        "gegen": ["Die Einteilung in Konter, Ballbesitz und Standard ist eine eigene Ableitung aus den Mitschnitten.",
                  f"{n} Gegentore sind wenig. Zwei Tore mehr oder weniger ändern das Bild."],
        "log": {"bereich": "Taktik", "entscheidung": "Absicherung nach Ballverlust angepasst.",
                "kriterium": f"Höchstens 1 Gegentor nach Konter in {gegner}; Ausgangswert {k} in {g['spiele']} Spielen.",
                "pruefen": datum},
    }  # fmt: skip


def befunde_wechsel(d: Daten, elf: dict) -> list[dict]:
    b, out = d.cfg["befunde"], []
    datum, gegner = pruefdatum(d)
    for slot, u in elf.items():
        a = d.spieler[u]
        if d.slots[slot]["position"] == "TW" or a["note"] is None:
            continue
        alt = [x for x in _optionen(d, slot, u) if x not in elf.values() and d.starts[slot][x] >= 2
               and (d.spieler[x]["minuten"] or 0) >= b["wechsel_minuten"]
               and (d.spieler[x]["note"] or 0) - a["note"] >= b["wechsel_note"]]  # fmt: skip
        if not alt:
            continue
        x = max(alt, key=lambda i: d.spieler[i]["note"])
        neu = d.spieler[x]
        uids = [u, x, *[i for i in _optionen(d, slot, u) if i != x][:3]]
        out.append({
            "id": "wechsel-" + slot.lower().replace(" ", "-"), "art": "schlecht", "hebel": "Spielerwechsel", "slot": slot,
            "gewicht": neu["note"] - a["note"] + 1,
            "titel": f"{slot}: {neu['name']} liefert mehr als {a['name']}",
            "text": f"{a['name']}: {bilanz(a)}, Ø {de(a['note'])}. {neu['name']}: {bilanz(neu)}, Ø {de(neu['note'])}.",
            "ursache": f"{neu['name']} ist auf {slot} die bessere Wahl, solange die Form hält.",
            "spieler": _spielerzeilen(d, slot, uids), "matrix": _matrix(d, slot, uids), "gegentore": None,
            "optionen": [
                {"titel": f"{neu['name']} als erste Wahl auf {slot}", "status": "vorschlag",
                 "dafuer": f"Ø {de(neu['note'])} gegen {de(a['note'])}, {d.starts[slot][x]} Starts auf der Position.",
                 "dagegen": f"Erst {neu['minuten']:.0f} Minuten."},
                {"titel": "Weiter abwechseln", "status": "danach", "dafuer": "Beide bleiben im Rhythmus.",
                 "dagegen": "Der Vergleich wird nie eindeutig."}],
            "gegen": ["Die Note hängt stark an Toren. Eine Trefferserie hält selten die ganze Saison.",
                      "Gegner und Spielstand waren bei beiden nicht gleich."],
            "log": {"bereich": "Taktik", "entscheidung": f"{neu['name']} statt {a['name']} auf {slot}.",
                    "kriterium": f"Ø Note von {neu['name']} über {gegner} mindestens {de(a['note'] + 0.2, 1)}.", "pruefen": datum},
        })  # fmt: skip
    return out


def staerken(d: Daten, li: dict, elf: dict) -> list[dict]:
    b, out = d.cfg["befunde"], []
    if li.get("xg_rang") and li["xg_rang"] <= b["xg_rang_gut"]:
        rang = "höchster Wert" if li["xg_rang"] == 1 else f"{li['xg_rang']}.-höchster Wert"
        out.append({"titel": "Chancen erspielen", "text": f"{de(li['xg'])} xG in {li['spiele']} Spielen, {rang} der Liga.",
                    "hebel": "Taktik beibehalten", "uid": None})  # fmt: skip
    gut = sorted((u for u in elf.values() if (d.spieler[u]["note"] or 0) >= b["stark_note"]
                  and (d.spieler[u]["minuten"] or 0) >= 400), key=lambda u: -d.spieler[u]["note"])  # fmt: skip
    for u in gut[:3]:
        s = d.spieler[u]
        slot = next(sn for sn, x in elf.items() if x == u)
        k = s["key"].get(slot)
        out.append({"titel": f"{s['name']} auf {slot}", "uid": u, "hebel": "weiter spielen lassen",
                    "text": f"Ø {de(s['note'])}, {bilanz(s)}."
                            + (f" {k['ok']} von {k['n']} Key-Attributen der Rolle." if k else "")})  # fmt: skip
    return out


def vereinsfarbe(save: str) -> str | None:
    """`farbe: "#rrggbb"` aus saves/<save>/save.yaml für die Kopfzeile der Oberfläche."""
    pfad = common.save_dir(save) / "save.yaml"
    f = (yaml.safe_load(pfad.read_text(encoding="utf-8")) or {}).get("farbe") if pfad.exists() else None
    return f if isinstance(f, str) and re.fullmatch(r"#[0-9a-fA-F]{6}", f) else None


def entscheidungen(save: str) -> list[dict]:
    """Offene Zeilen aus saves/<save>/log.md (Ergebnis leer oder beginnt mit "offen")."""
    pfad = common.save_dir(save) / "log.md"
    out = []
    for z in pfad.read_text(encoding="utf-8").splitlines() if pfad.exists() else []:
        t = [x.strip() for x in z.strip().strip("|").split("|")]
        if z.startswith("| 20") and len(t) >= 6 and (not t[5] or t[5].lower().startswith("offen")):
            out.append(dict(zip(("datum", "bereich", "entscheidung", "kriterium", "pruefen"), t)))
    return out[::-1]


def log_eintragen(save: str, datum: str, eintrag: dict) -> dict:
    """Hängt eine Entscheidung an die Tabelle in log.md an."""
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", datum):
        common.die("Kein gültiges In-Game-Datum für den Log-Eintrag.")
    sauber = lambda t: re.sub(r"\s+", " ", str(t or "")).replace("|", "/").strip()
    teile = [sauber(eintrag.get(k)) for k in ("bereich", "entscheidung", "kriterium", "pruefen")]
    if not all(teile):
        common.die("Bereich, Entscheidung, Kriterium und Prüftermin müssen ausgefüllt sein.")
    pfad = common.save_dir(save) / "log.md"
    if not pfad.exists():
        common.die(f"{pfad} fehlt.")
    roh = pfad.read_bytes().decode("utf-8")
    nl = "\r\n" if "\r\n" in roh else "\n"
    zeilen = roh.rstrip().split(nl)
    letzte = max((i for i, z in enumerate(zeilen) if z.startswith("|")), default=None)
    if letzte is None:
        common.die("In log.md fehlt die Tabelle.")
    zeilen.insert(letzte + 1, f"| {datum} | {' | '.join(teile)} | offen |")
    pfad.write_bytes((nl.join(zeilen) + nl).encode("utf-8"))
    return {"zeile": zeilen[letzte + 1]}


def kader_auswahl(d: Daten) -> list[dict]:
    """Eigene Spieler für die Vergleichsauswahl, je mit den Slots, die ihre Position zulässt."""
    return [{"uid": u, "name": sp["name"], "position": sp["position"],
             "slots": [sn for sn, s in d.slots.items() if d.starts[sn][u] or passt_position(s, sp["position"])]}
            for u, sp in sorted(d.spieler.items(), key=lambda x: x[1]["name"] or "")]  # fmt: skip


def lage(ctx, conn, d: Daten | None = None) -> dict:
    d = d or daten(ctx, conn)
    verein = eigener_verein(ctx)
    li, elf = liga(d, conn, ctx.save, verein), stammelf(d)
    bef = [b for b in (befund_torwart(d, li, elf, conn, ctx.save), befund_konter(d), *befunde_wechsel(d, elf)) if b]
    bef.sort(key=lambda b: -b["gewicht"])
    feld = []
    for sn, s in d.slots.items():
        u = elf.get(sn)
        sp = d.spieler.get(u)
        feld.append({"slot": sn, **s, "seite": seite(s) if s["position"] in AUSSEN else None, "spieler": _spielerzeilen(d, sn, [u])[0] if sp else None,
                     "andere": [{"uid": x, "name": d.spieler[x]["name"], "starts": n} for x, n in d.starts[sn].most_common()
                                if x != u and x in d.spieler]})  # fmt: skip
    return {
        "verein": verein, "farbe": vereinsfarbe(ctx.save), "heute": d.heute, "formation": d.formation, "taktik": (common.load_taktik(ctx.save) or {}).get("quelle"),
        "liga": li, "naechste": naechste(d), "pflichtspiele": len(pflicht(d)), "feld": feld, "kader": kader_auswahl(d), "grenzen": d.cfg,
        "staerken": staerken(d, li, elf), "befunde": bef, "entscheidungen": entscheidungen(ctx.save), "schwelle": ctx.attr_schwelle,
        "stand": {"kader": ctx.stand.get("datum"), "saisonwerte": d.saisonwerte, "tabelle": li.get("stand"), "mitschnitte": max(d.spiele, default=None),
                  "spielplan": bool(d.plan), "quelle": ctx.stand.get("quelle")},
    }  # fmt: skip


# ---------------------------------------------------------------------- Entwicklung


def beste_rolle(d: Daten, sp: dict) -> str | None:
    """Zielrolle: der Slot, auf dem die Position passt und die meisten Key-Attribute erfüllt sind."""
    kand = [sn for sn, s in d.slots.items() if sn in sp["key"] and passt_position(s, sp["position"])]
    return max(kand, key=lambda sn: (sum(c for u, c in d.starts[sn].items() if u == sp["uid"]), eignung(sp, sn)), default=None)


def trend(verlauf: list[dict], cfg: dict) -> dict:
    """Zuwachs des Ability-Index und Urteil nach der Stagnationsregel, auf den Zeitraum umgerechnet."""
    if len(verlauf) < 2:
        return {"urteil": "neu", "delta": None, "monate": 0, "grenze": None}
    a, e = verlauf[0], verlauf[-1]
    monate = (dt.date.fromisoformat(e["datum"]) - dt.date.fromisoformat(a["datum"])).days / 30.4
    grenze = cfg["stagnation_je_3_monate"] / 3 * monate
    delta = e["index"] - a["index"]
    urteil = ("neu" if monate < cfg["min_monate"] else "wächst" if delta >= grenze
              else "knapp" if delta >= 0.75 * grenze else "stagniert")  # fmt: skip
    return {"urteil": urteil, "delta": round(delta, 2), "monate": round(monate, 1), "grenze": round(grenze, 2)}


def talente(ctx, conn, d: Daten | None = None, config_dir=None) -> dict:
    d = d or daten(ctx, conn)
    cfg, nah, passt = d.cfg["entwicklung"], d.cfg["eignung"]["nah"], d.cfg["eignung"]["passt"]
    ab = common.load_yaml("rollen.yaml", config_dir)
    alle = entwicklung.attribut_verlauf(conn, ctx.save)
    von = entwicklung.standard_von(conn, ctx.save)
    elf = stammelf(d)
    out = []
    for u, sp in d.spieler.items():
        if sp["alter"] is None or sp["alter"] > cfg["max_alter"] or sp["eigen"] == "leihe_ein":
            continue
        verlauf, attr = [], {}
        for tag, g in alle[alle["uid"] == u].groupby("datum"):
            attr = dict(zip(g["attribute"], g["value"]))
            i = sellkeep.best_ability(sp["position"], attr, ab)
            if pd.notna(i):
                verlauf.append({"datum": tag, "index": round(float(i), 2)})
        t = trend([v for v in verlauf if not von or v["datum"] >= von], cfg)
        slot = beste_rolle(d, sp)
        e = eignung(sp, slot) if slot else None
        vor = d.spieler.get(elf.get(slot)) if slot else None
        if sp["eigen"] == "leihe_aus":
            rat = f"verliehen an {sp['verein']} bis {tag_de(sp['leihe_bis'])}"
        elif u in elf.values() or sum(c[u] for c in d.starts.values()) >= 3:
            rat = "spielt schon mit, weiter einsetzen"
        elif t["urteil"] == "neu":
            rat = "abwarten, Verlauf noch zu kurz"
        elif t["urteil"] == "stagniert":
            spielt = any(c[u] for c in d.starts.values())
            rat = ("Spielzeit oder Leihe prüfen" if spielt else "Leihe prüfen") if sp["alter"] >= cfg["leihe_ab_alter"] else "Training umstellen"
        elif t["urteil"] == "knapp":
            rat = "beim nächsten Stand neu prüfen"
        else:
            rat = "im Training lassen"
        out.append({
            **{k: sp[k] for k in ("uid", "name", "alter", "position", "eigen", "vertrag", "minuten")}, "slot": slot,
            "eignung": e, "key": sp["key"].get(slot) if slot else None, "verlauf": verlauf, "trend": t, "vorschlag": rat,
            "stufe": None if e is None else "bereit" if e >= passt else "nah dran" if e >= nah else "Entwicklung",
            "vor_ihm": {"uid": vor["uid"], "name": vor["name"], "alter": vor["alter"], "key": vor["key"].get(slot)}
            if vor and vor["uid"] != u else None,
        })  # fmt: skip
    out.sort(key=lambda z: (-(z["eignung"] or 0) if (z["eignung"] or 0) >= nah else 0, -(z["trend"]["delta"] or -9)))
    return {"von": von, "bis": d.heute, "regel": cfg, "spieler": out}


# ---------------------------------------------------------------------- Kaderplan


def gruppe_von(slot: str, s: dict) -> str:
    name = GRUPPEN.get(s["position"], s["position"])
    if s["position"] in AUSSEN:
        name += " rechts" if seite(s) == "R" else " links" if seite(s) == "L" else ""
    return name


def kaderplan(ctx, conn, d: Daten | None = None, leihen: dict | None = None) -> dict:
    """Je Positionsgruppe, wer in dieser und den nächsten Saisons laut Vertrag und Leihe da ist. Leihspieler bleiben über
    das Leihende hinaus, wenn eine Kaufpflicht besteht oder die Option gezogen werden soll (`leihen`, vermerke.py)."""
    d = d or daten(ctx, conn)
    cfg = d.cfg["kaderplan"]
    if leihen is None:
        leihen = vermerke.laden(getattr(ctx, "save", None))["leihen"]
    gruppen: dict[str, list[str]] = {}
    for sn, s in sorted(d.slots.items(), key=lambda x: -x[1]["y"]):
        gruppen.setdefault(gruppe_von(sn, s), []).append(sn)
    start = int(spielstand.saisonbeginn(d.heute)[:4])
    beginn = [f"{start + i}-07-02" for i in range(cfg["saisons"])]  # Leihen enden am 30.06. oder 01.07.

    def wert(sp: dict, slots: list[str]) -> tuple:
        starts = sum(d.starts[s][sp["uid"]] for s in slots)
        pos = [eignung(sp, s) or 0 for s in slots if passt_position(d.slots[s], sp["position"]) and s in sp["key"]]
        return starts, max(pos, default=0)

    zuteilung: dict[str, list[dict]] = {g: [] for g in gruppen}
    for sp in d.spieler.values():
        je = {g: wert(sp, sl) for g, sl in gruppen.items()}
        g = max(je, key=je.get)
        if je[g][0] or je[g][1] >= cfg["mindest_eignung"]:
            zuteilung[g].append({**sp, "starts": je[g][0], "eignung": je[g][1]})

    def da(sp: dict, i: int) -> bool:
        if sp["eigen"] == "leihe_aus" and (i == 0 or (sp["leihe_bis"] or "9") > beginn[i]):
            return False
        if sp["eigen"] == "leihe_ein" and vermerke.bleibt(leihen.get(sp["uid"])):
            return True  # Vertrag nach dem Kauf unbekannt
        ende = sp["leihe_bis"] if sp["eigen"] == "leihe_ein" else sp["vertrag"]
        return i == 0 or (ende or "9") > beginn[i]

    kurz = lambda sp: {k: sp[k] for k in ("uid", "name", "alter", "eigen", "starts", "vertrag", "leihe_bis")} | (
        {"vermerk": leihen.get(sp["uid"]), "bleibt": vermerke.bleibt(leihen.get(sp["uid"]))} if sp["eigen"] == "leihe_ein" else {})  # fmt: skip
    out = []
    for g, slots in gruppen.items():
        leute = sorted(zuteilung[g], key=lambda s: (-s["starts"], -s["eignung"]))
        saisons = []
        for i in range(cfg["saisons"]):
            jetzt = [s for s in leute if da(s, i)]
            vorher = [s for s in leute if da(s, i - 1)] if i else jetzt
            saisons.append({
                "da": [kurz(s) for s in jetzt if s in vorher], "neu": [kurz(s) for s in jetzt if s not in vorher],
                "weg": [kurz(s) for s in vorher if s not in jetzt], "anzahl": len(jetzt),
            })  # fmt: skip
        soll = len(slots) * cfg["spieler_je_platz"]
        fehlt = [max(0, soll - s["anzahl"]) for s in saisons]
        eigene = {s["uid"] for s in leute}
        hilfe = sorted(
            ((max(eignung(sp, s) or 0 for s in slots), sp) for sp in d.spieler.values()
             if sp["uid"] not in eigene and da(sp, cfg["saisons"] - 1)
             and any(passt_position(d.slots[s], sp["position"]) for s in slots)),
            key=lambda x: -x[0])[:3]  # fmt: skip
        out.append({"gruppe": g, "slots": slots, "soll": soll, "saisons": saisons, "fehlt": fehlt,
                    "hilfe": [{"uid": s["uid"], "name": s["name"], "alter": s["alter"], "eignung": round(e, 3)} for e, s in hilfe]
                    if any(fehlt) else []})  # fmt: skip
    fristen = defaultdict(list)
    for g in out:
        for s in g["saisons"][0]["da"]:
            ende = s["leihe_bis"] if s["eigen"] == "leihe_ein" else s["vertrag"]
            if ende and ende <= f"{start + 1}-07-01":
                fristen[ende].append({**s, "was": "Leihe endet" if s["eigen"] == "leihe_ein" else "Vertrag endet"})
        for s in g["saisons"][1]["neu"] if cfg["saisons"] > 1 else []:
            fristen[s["leihe_bis"]].append({**s, "was": "kommt von Leihe zurück"})
    gaeste = sorted((sp for sp in d.spieler.values() if sp["eigen"] == "leihe_ein"), key=lambda s: (s["leihe_bis"] or "9", s["name"]))
    gaeste = [kurz({"starts": sum(c[sp["uid"]] for c in d.starts.values()), **sp})
              | {k: sp.get(k) for k in ("position", "minuten", "note", "wert")} for sp in gaeste]  # fmt: skip
    kosten = [g["vermerk"].get("betrag_mio") for g in gaeste if g["bleibt"]]
    return {"leihen": gaeste, "kaufsumme_mio": sum(k for k in kosten if k), "kauf_ohne_betrag": sum(k is None for k in kosten),
            "saisons": [f"{start + i}/{(start + i + 1) % 100:02d}" for i in range(cfg["saisons"])], "gruppen": out,
            "je_platz": cfg["spieler_je_platz"], "fristen": [{"datum": k, "spieler": v} for k, v in sorted(fristen.items())]}  # fmt: skip
