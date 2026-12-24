"""Eigene Vermerke zu Spielern: Kaufoption und Tendenz bei Leihspielern, „voll gescoutet“ und Schattenkader bei Kandidaten.

Vermerke: saves/<save>/data/vermerke.yaml (von Hand änderbar). Attribute fremder Spieler sind sonst nur als Stufen bekannt
(live.convert_row). Nur für Spieler, die Jimmy im Spiel voll gescoutet und hier markiert hat, stehen die im Spiel
sichtbaren Werte in der DB-Tabelle `scout_attribute` und ersetzen beim Anzeigen die Stufen (`ueberlagern`). Ohne
Markierung wird nichts exakt gespeichert, beim Entfernen werden die Werte gelöscht. Versteckte Werte (CA/PA,
Persönlichkeit, Konstanz …) liefert schon der Reader nicht.
"""

from __future__ import annotations

import os
import sys
import threading
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))
import common

OPTIONEN = ("unbekannt", "keine", "option", "pflicht")
TENDENZEN = ("offen", "ziehen", "nicht_ziehen")
STUFEN = ("wunsch", "alternative", "beobachten")
ARTEN = ("gescoutet", "leihen", "schattenkader")  # laden() und _setzen() schreiben genau diese Abschnitte
KOPF = "# Vermerke zu Spielern (scripts/vermerke.py, Kaderplaner V2). Beträge in Mio €.\n"
SCHEMA = """CREATE TABLE IF NOT EXISTS scout_attribute(
  -- scripts/vermerke.py: sichtbare Attribute voll gescouteter Spieler (nur mit Markierung in vermerke.yaml)
  save TEXT NOT NULL, player_uid TEXT NOT NULL, datum TEXT NOT NULL, attribute TEXT NOT NULL, value REAL NOT NULL,
  PRIMARY KEY(save, player_uid, attribute))"""
_lock = threading.Lock()


def _datei(save: str) -> Path:
    return common.save_dir(save) / "data" / "vermerke.yaml"


def laden(save: str | None) -> dict:
    """{"gescoutet": {uid: {name, datum}}, "leihen": {uid: {name, option, betrag_mio, tendenz, datum}},
    "schattenkader": {uid: {name, slot, stufe, notiz, datum}}}"""
    f = _datei(save) if save else None
    d = (yaml.safe_load(f.read_text(encoding="utf-8")) or {}) if f and f.exists() else {}
    return {k: {str(u): v or {} for u, v in (d.get(k) or {}).items()} for k in ARTEN}


def _setzen(save: str, art: str, uid: str, eintrag: dict | None) -> None:
    with _lock:
        d = laden(save)
        if eintrag is None:
            d[art].pop(str(uid), None)
        else:
            d[art][str(uid)] = eintrag
        f = _datei(save)
        f.parent.mkdir(parents=True, exist_ok=True)
        neu = f.with_suffix(".tmp")
        neu.write_text(KOPF + yaml.safe_dump(d, allow_unicode=True, sort_keys=False), encoding="utf-8")
        os.replace(neu, f)


# ---------------------------------------------------------------------- Leihen


def leihe_setzen(save: str, uid: str, name: str, option: str, betrag_mio: float | None, tendenz: str, datum: str) -> dict:
    if option not in OPTIONEN or tendenz not in TENDENZEN:
        common.die(f"Option: {', '.join(OPTIONEN)}. Tendenz: {', '.join(TENDENZEN)}.")
    if option in ("unbekannt", "keine"):  # ohne Option gibt es nichts zu bezahlen oder zu ziehen
        betrag_mio, tendenz = None, "offen"
    e = {"name": name, "option": option, "betrag_mio": betrag_mio, "tendenz": tendenz, "datum": datum}
    _setzen(save, "leihen", uid, e)
    return e


def bleibt(vermerk: dict | None) -> bool:
    """Plant der Kader über das Leihende hinaus mit dem Spieler?"""
    v = vermerk or {}
    return v.get("option") == "pflicht" or (v.get("option") == "option" and v.get("tendenz") == "ziehen")


# ---------------------------------------------------------------------- Schattenkader


def merken(save: str, uid: str, name: str, slot: str, stufe: str, notiz: str, datum: str) -> dict:
    """Spieler für einen Platz merken oder ändern; das Datum des ersten Merkens bleibt."""
    if stufe not in STUFEN:
        common.die(f"Stufe: {', '.join(STUFEN)}.")
    alt = laden(save)["schattenkader"].get(str(uid)) or {}
    e = {"name": name, "slot": slot, "stufe": stufe, "notiz": notiz.strip(), "datum": alt.get("datum") or datum}
    _setzen(save, "schattenkader", uid, e)
    return e


def vergessen(save: str, uid: str) -> None:
    _setzen(save, "schattenkader", uid, None)


# ---------------------------------------------------------------------- voll gescoutet


def gescoutet(save: str | None) -> set[str]:
    return set(laden(save)["gescoutet"])


def scout_setzen(conn, save: str, uid: str, name: str, datum: str, an: bool) -> None:
    _setzen(save, "gescoutet", uid, {"name": name, "datum": datum} if an else None)
    if not an:
        conn.execute(SCHEMA)
        with conn:
            conn.execute("DELETE FROM scout_attribute WHERE save=? AND player_uid=?", (save, str(uid)))


def attribute_schreiben(conn, save: str, werte: dict[str, dict], datum: str) -> int:
    """Exakte Werte speichern, aber nur für markierte Spieler. -> Anzahl Spieler"""
    marken = gescoutet(save)
    werte = {str(u): a for u, a in werte.items() if str(u) in marken and a}
    if werte:
        conn.execute(SCHEMA)
        with conn:
            for u, a in werte.items():
                conn.execute("DELETE FROM scout_attribute WHERE save=? AND player_uid=?", (save, u))
                conn.executemany("INSERT INTO scout_attribute VALUES(?,?,?,?,?)",
                                 [(save, u, datum, k, float(v)) for k, v in a.items()])  # fmt: skip
    return len(werte)


def attribute_laden(conn, save: str | None, uids) -> dict[str, tuple[dict, str]]:
    """{uid: ({Attribut: Wert}, Datum)} der markierten Spieler."""
    ziel = sorted(gescoutet(save) & {str(u) for u in uids})
    if not ziel or not conn.execute("SELECT 1 FROM sqlite_master WHERE name='scout_attribute'").fetchone():
        return {}
    out: dict[str, tuple[dict, str]] = {}
    frage = ",".join("?" * len(ziel))
    for u, tag, a, v in conn.execute(
        f"SELECT player_uid, datum, attribute, value FROM scout_attribute WHERE save=? AND player_uid IN ({frage})", (save, *ziel)
    ):
        out.setdefault(u, ({}, tag))[0][a] = v
    return out


def ueberlagern(werte: dict | None, exakt: dict) -> dict:
    """{Attribut: (Wert, lo, hi)}: Stufen durch die gescouteten Werte ersetzen; vorhandene exakte Werte bleiben."""
    out = dict(werte or {})
    for a, v in exakt.items():
        if out.get(a, (None,))[0] is None:
            out[a] = (v, v, v)
    return out
