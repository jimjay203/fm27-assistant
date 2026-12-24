"""Ableitungen für die Kaderplaner-V2: Spielplan und Ligatabelle aus F3-Aufnahmen, Elf und Gegentore aus Mitschnitten.

Gespeichert in der Tabelle `ableitungen` (save, art, schluessel, json); alles lässt sich jederzeit neu berechnen.
  spielplan  schluessel = Datum      {gegner, ort (H|A|N), wettbewerb, tore: [wir, gegner] | null}
  tabelle    schluessel = Datum      [{team, pos, xg_for, xg_against, xpts}]
  spiel      schluessel = Datum      {gegner, tore, elf: {uid: [quer mB, längs mB, quer oB, längs oB]}, gegentore, gegenschuesse}

F3-Aufnahmen tragen keinen Vereinsnamen: Ein Spielplan zählt nur, wenn mindestens 3 seiner Spiele zu bekannten
Mitschnitten des Saves passen (höchstens 10 % Abweichung); eine Tabelle nur, wenn der eigene Verein darin steht.

Aufruf:  uv run python scripts/spielstand.py --save palermo [--seit 2028-07-01] [--neu]
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import re
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import common
import formation
import gegenball
import namen
import spielanalyse as sa
import spieldaten
import spielkennzahlen as kz
import taktik_quellen

VERSION = 1  # erhöhen, wenn sich die Ableitung je Spiel ändert
MONATE = {m: i + 1 for i, m in enumerate(["Jan", "Feb", "Mär", "Apr", "Mai", "Jun", "Jul", "Aug", "Sep", "Okt", "Nov", "Dez"])}
TAG = re.compile(r"^(?:Mo|Di|Mi|Do|Fr|Sa|So) (\d+) (\w{3}) (\d{4})$")
DATUM = re.compile(r"^(\d{2})\.(\d{2})\.(\d{4})$")
ERGEBNIS = re.compile(r"^(?:\w+ )?(\d+) - (\d+)$")

SPALTEN = {"zeit": 121, "gegner": 207, "ort": 657, "ergebnis": 720, "wettbewerb": 800}  # Begegnungen, Abstand zum Datum

SCHEMA = """CREATE TABLE IF NOT EXISTS ableitungen(
  -- scripts/spielstand.py: aus Mitschnitten und F3-Aufnahmen abgeleitet, jederzeit neu berechenbar
  save TEXT NOT NULL, art TEXT NOT NULL, schluessel TEXT NOT NULL, json TEXT NOT NULL,
  PRIMARY KEY(save, art, schluessel))"""


def lesen(conn, save: str, art: str) -> dict[str, dict | list]:
    conn.execute(SCHEMA)
    return {k: json.loads(j) for k, j in conn.execute(
        "SELECT schluessel, json FROM ableitungen WHERE save=? AND art=? ORDER BY schluessel", (save, art))}


def schreiben(conn, save: str, art: str, schluessel: str, wert) -> None:
    conn.execute(SCHEMA)
    conn.execute("INSERT OR REPLACE INTO ableitungen VALUES(?,?,?,?)",
                 (save, art, schluessel, json.dumps(wert, ensure_ascii=False)))


# ---------------------------------------------------------------------- F3-Aufnahmen


def lese_spielplan(texte: list[dict]) -> dict[str, dict]:
    """{Datum: {gegner, ort, wettbewerb, tore}} aus der Ansicht Kalender > Begegnungen; leer, wenn es keine ist.
    Ergebnisse stehen dort als Heim - Auswärts; hier immer [wir, Gegner]."""
    zellen = [t for t in texte if t["text"]]  # viele Zellen tragen nur einen gekürzten Pfad
    out = {}
    for t in zellen:
        m = TAG.match(t["text"])
        if not m or m[2] not in MONATE:
            continue
        # feste Spalten relativ zum Datum: Reste anderer Ansichten liegen sonst auf derselben Höhe
        z = {name: next((c["text"] for c in zellen
                         if abs(c["y"] - t["y"]) <= 4 and abs(c["x"] - t["x"] - dx) <= 3), None)
             for name, dx in SPALTEN.items()}  # fmt: skip
        if not z["gegner"] or z["ort"] not in ("H", "A", "N"):
            continue
        tore = ERGEBNIS.match(z["ergebnis"] or "")
        paar = [int(tore[1]), int(tore[2])] if tore else None
        if paar and z["ort"] == "A":
            paar.reverse()
        tag = dt.date(int(m[3]), MONATE[m[2]], int(m[1])).isoformat()
        out[tag] = {"gegner": z["gegner"], "zeit": z["zeit"], "ort": z["ort"], "wettbewerb": z["wettbewerb"] or "",
                    "tore": paar}  # fmt: skip
    return out


def passt_zum_save(plan: dict[str, dict], logs: dict[str, str], minimum: int = 3) -> bool:
    gleich = [d for d in plan if d in logs]
    norm = namen.name_norm
    treffer = [d for d in gleich if norm(plan[d]["gegner"]) == norm(logs[d])]
    return len(treffer) >= minimum and len(treffer) >= 0.9 * len(gleich)  # z. B. "PSG" / "PSG 2"


def zu_wenig_vergleich(plan: dict[str, dict], logs: dict[str, str], minimum: int = 3) -> bool:
    """Noch nicht entscheidbar, ob der Spielplan zu diesem Save gehört (Saisonbeginn, neuer Verein)."""
    return sum(d in logs for d in plan) < minimum


def _ingame(texte: list[dict]) -> str | None:
    m = next((DATUM.match(t["text"]) for t in texte if DATUM.match(t["text"])), None)
    return f"{m[3]}-{m[2]}-{m[1]}" if m else None


def f3_uebernehmen(conn, save: str, verein: str | None, ordner: Path, neu: bool = False) -> dict:
    """Neue F3-Aufnahmen seit dem letzten Lauf auswerten. Was sich noch nicht zuordnen lässt, wird beim nächsten Lauf
    erneut geprüft (`offen`, höchstens 40 Dateien)."""
    logs = dict(conn.execute("SELECT datum, gegner FROM spiel_logs WHERE save=?", (save,)))
    merker = {} if neu else lesen(conn, save, "f3")
    letzte, alt = merker.get("letzte") or "", set(merker.get("offen") or [])
    res, offen = {"spiele": 0, "tabellen": 0, "zurueckgestellt": 0}, []
    dateien = sorted(p for p in ordner.glob("*.json") if p.name > letzte or p.name in alt) if ordner.is_dir() else []
    for p in dateien:
        try:
            roh = p.read_text(encoding="utf-8-sig")
            if "FixturesTable" not in roh and "xg-table" not in roh:
                continue
            texte = taktik_quellen._texte(p)
        except (OSError, ValueError):
            continue
        plan = lese_spielplan(texte)
        if plan and passt_zum_save(plan, logs):
            for d, s in plan.items():
                schreiben(conn, save, "spielplan", d, s)
            res["spiele"] += len(plan)
        elif plan and zu_wenig_vergleich(plan, logs):
            offen.append(p.name)
        if "xg-table" in roh and not verein:
            offen.append(p.name)
        elif "xg-table" in roh:
            try:
                zeilen = formation.lese_xg_tabelle_f3(p)
            except ValueError:
                continue
            tag = _ingame(texte)
            if tag and any(z["team"] == verein for z in zeilen):
                schreiben(conn, save, "tabelle", tag, zeilen)
                formation.importiere_f3(conn, save, p, tag)
                res["tabellen"] += 1
    if dateien:
        schreiben(conn, save, "f3", "letzte", max(letzte, dateien[-1].name))
        schreiben(conn, save, "f3", "offen", offen[-40:])
    res["zurueckgestellt"] = len(offen)
    conn.commit()
    return res


# ---------------------------------------------------------------------- Mitschnitte


def startelf(spiel, wir: int, schritt: int = 40) -> list[int]:
    """Die elf Spieler des ersten Bildes, in dem elf eigene Spieler auf dem Feld stehen."""
    team = {u for u, p in spiel.spieler.items() if p.team == wir and p.art == "Player"}
    for t in range(0, spiel.gesehen, schritt):
        auf_feld = team & set(spiel.positionen(t) or {})
        if len(auf_feld) >= 11:
            return sorted(auf_feld)[:11] if len(auf_feld) == 11 else []
    return []


def auswerten(spiel, wir: int) -> dict:
    pos = kz.mittlere_positionen(spiel, wir, mindest=60)
    elf = {}
    for u in startelf(spiel, wir):
        a, b = pos[True].get(u), pos[False].get(u)
        if a and b:
            elf[str(u)] = [round(float(v), 1) for v in (a[0], a[1], b[0], b[1])]
    tore = sa.tore(spiel)
    gegen = [gegenball.herkunft(spiel, wir, t) for t in tore if t.team != wir]
    schuesse = Counter(gegenball.ausloeser_art(t.ausloeser) for t, _ in kz.szenen(spiel) if t.team != wir)
    return {
        "version": VERSION, "tore": [sum(t.team == wir for t in tore), len(gegen)], "elf": elf,
        "gegentore": [{k: g[k] for k in ("minute", "schuetze", "art", "ausloeser", "seite")} for g in gegen],
        "gegenschuesse": dict(schuesse),
    }  # fmt: skip


def spiele_ableiten(conn, save: str, seit: str, ordner: Path, archiv: Path, neu: bool = False) -> dict:
    fertig = {} if neu else {d for d, s in lesen(conn, save, "spiel").items() if s.get("version") == VERSION}
    res = {"neu": 0, "fehlend": []}
    for datum, gegner, quelle, datei in conn.execute(
        "SELECT datum, gegner, quelle, datei FROM spiel_logs WHERE save=? AND datum>=? ORDER BY datum", (save, seit)
    ).fetchall():
        if datum in fertig:
            continue
        pfad = next((p for p in (archiv / datei, ordner / quelle) if p.exists()), None)
        if not pfad:
            res["fehlend"].append(f"{datum} {gegner}")
            continue
        spiel = spieldaten.laden(pfad, True)
        wir = spieldaten.unser_team(spiel, conn, save)
        schreiben(conn, save, "spiel", datum, {"gegner": gegner, **auswerten(spiel, wir)})
        res["neu"] += 1
    conn.commit()
    return res


def saisonbeginn(tag: str) -> str:
    jahr = int(tag[:4]) - (tag[5:] < "07-01")
    return f"{jahr}-07-01"


def aktualisieren(conn, save: str, verein: str | None, seit: str | None = None, neu: bool = False) -> dict:
    letzter = conn.execute("SELECT MAX(datum) FROM spiel_logs WHERE save=?", (save,)).fetchone()[0]
    res = {"f3": f3_uebernehmen(conn, save, verein, taktik_quellen.BILDSCHIRM_ORDNER, neu)}
    if letzter:
        archiv = common.save_dir(save) / "data" / "raw" / "spiellog"
        res["spiele"] = spiele_ableiten(
            conn, save, seit or saisonbeginn(letzter), spieldaten.LOG_ORDNER, archiv, neu)
    return res


def main(argv=None) -> None:
    common.setup_stdout()
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    common.add_common_args(ap)
    ap.add_argument("--verein", help="Eigener Verein (Default: häufigster Verein im letzten Kader-Snapshot)")
    ap.add_argument("--seit", help="Mitschnitte ab JJJJ-MM-TT (Default: laufende Saison)")
    ap.add_argument("--neu", action="store_true", help="alles neu berechnen")
    a = ap.parse_args(argv)
    save = common.resolve_save(a.save)
    conn = common.connect(a.db)
    verein = a.verein or (conn.execute(
        "SELECT club FROM players WHERE snapshot_id=(SELECT MAX(id) FROM snapshots WHERE save=? AND view_type='kader') "
        "GROUP BY club ORDER BY COUNT(*) DESC LIMIT 1", (save,)).fetchone() or [None])[0]
    res = aktualisieren(conn, save, verein, a.seit, a.neu)
    print(f"F3: {res['f3']['spiele']} Spielplan-Zeilen, {res['f3']['tabellen']} Tabellen")
    if "spiele" in res:
        print(f"Mitschnitte: {res['spiele']['neu']} neu ausgewertet, fehlend: {res['spiele']['fehlend'] or 'keine'}")


if __name__ == "__main__":
    main()
