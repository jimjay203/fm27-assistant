"""Live-Import aus dem laufenden FM27 über FMMT-27 (lokaler HTTP-Reader) in db/fm27.sqlite.

Voraussetzung: FM27 läuft, FMMT-27 (github.com/fmoreoo/FMMT-27, GPL-3.0, eigenes Tool) ist
gestartet (`python server.py`, 127.0.0.1:8627). Es wird nur die HTTP-API abgefragt; kein GPL-Code
in diesem Repo, keine Exporte nötig. Snapshot-Typ `live` (Werte exakt aus dem Speicher).

Nicht gespeichert: CA/PA, Persönlichkeit, versteckte Attribute, Positionswerte. Attribute eigener
Spieler (Club ID bzw. Loaned From ID in my_clubs) exakt; fremde Spieler nur vergröbert als feste Stufen
(1-5, 6-10, …; `attribut_stufe_fremd`) - der exakte Wert wird weder gespeichert noch angezeigt.
Mapping + Pflicht-Kalibrierung (Gehalt/Attribut-Skala): config/live_spalten.yaml.

Ein Abruf schreibt zwei Snapshots und ersetzt damit Kader- und Suche-Export:
  kader  `live_kader_<Datum>`  eigene Spieler (inkl. Leihen)
  live   `live_pool_<Datum>`   fremde Profis aus Ranking-Ligen + früher exportierte Spieler; je Saison
                               bleibt nur der neueste Pool-Stand (Saisonende = Vorsaison-Basis)

Aufruf:  uv run python scripts/live.py --save werder [--scope competitive|league|all|cups|continental]
         "Stand holen": startet den Reader bei Bedarf selbst und beendet ihn danach wieder (--kein-fmmt: nicht);
         dasselbe macht der Knopf "Stand holen" im Kaderplaner.
Prüfen:  uv run python scripts/live.py --zeige "Name"      (zeigt Rohwerte, schreibt nichts)
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import sys
import urllib.error
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import common
import fmmt
import fmparse
import ligen
import namen
import per90
import vermerke

_spec = importlib.util.spec_from_file_location(
    "fm_import", Path(__file__).resolve().parent / "import.py"
)
fm_import = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(fm_import)

DEFAULT_URL = "http://127.0.0.1:8627"
PLACEHOLDER_VALUES = {0, 300_000_000}  # Reader macht daraus None; hier doppelt abgesichert


def api_get(base: str, path: str, timeout: float = 300) -> dict:
    try:
        with urllib.request.urlopen(base.rstrip("/") + path, timeout=timeout) as r:
            return json.loads(r.read().decode("utf-8"))
    except (urllib.error.URLError, TimeoutError, ConnectionError) as e:
        common.die(
            f"FMMT-27 unter {base} nicht erreichbar ({e}). Läuft FM27 und `python server.py`?"
        )


def own_club_uids(resp: dict) -> set[str]:
    return {str(c["uid"]) for c in resp.get("my_clubs") or [] if c.get("uid") is not None}


def is_own(row: dict, own: set[str]) -> bool:
    return str(row.get("Club ID")) in own or str(row.get("Loaned From ID")) in own


def _num(v) -> float | None:
    return None if v is None or isinstance(v, bool) else float(v)


STUFE_MIN = 3  # schmaler wäre praktisch der exakte Wert


def stufe(v: int, breite: int) -> tuple[int, int]:
    """Feste Stufe (lo, hi), in der v liegt: bei Breite 5 -> 1-5, 6-10, 11-15, 16-20. Nicht um v zentriert."""
    breite = max(STUFE_MIN, int(breite))
    lo = (v - 1) // breite * breite + 1
    return lo, min(lo + breite - 1, 20)


def attribute_sichtbar(row: dict, cfg: dict) -> dict[str, int]:
    """Im Spiel sichtbare Attribute einer FMMT-Zeile (1-20). Für fremde Spieler nur nutzen, wenn sie in
    vermerke.yaml als voll gescoutet markiert sind (vermerke.attribute_schreiben prüft das)."""
    names, roh = list((cfg.get("attribute") or {}).values()), row.get("Attrs")
    if not roh or len(roh) != len(names):
        return {}
    skala = cfg.get("attribut_skala", 5)
    return {n: max(1, round(v / skala)) for n, v in zip(names, roh)}


def attr_packen(c: dict, cfg: dict) -> bytes | None:
    """Attribute einer convert_row-Zeile kompakt: [Stufenbreite (0 = exakt), 47 Werte bzw. Stufen-Untergrenzen]."""
    if c["attrs"]:
        return bytes([0, *(int(v) for v in c["attrs"].values())])
    if c["spannen"]:
        breite = max(STUFE_MIN, int(cfg.get("attribut_stufe_fremd", 5)))
        return bytes([breite, *(lo for lo, _ in c["spannen"].values())])
    return None


def attr_entpacken(roh: bytes, attribute: list[str]) -> dict[str, tuple]:
    """-> {Attribut: (Wert, lo, hi)} wie rollen_attr.attribute_laden."""
    breite = roh[0]
    if not breite:
        return {n: (v, v, v) for n, v in zip(attribute, roh[1:])}
    return {n: (None, lo, min(lo + breite - 1, 20)) for n, lo in zip(attribute, roh[1:])}


def liga_land(lg, division, land) -> tuple:
    """Live-Division (mit Sponsor) -> (Liga, Land) wie in den Exporten und im Ranking; unbekannt: unverändert."""
    e = lg.aufloesen(division) if division else None
    if e is None:
        return division, land
    if land and land != e["land"] and (e["liga"], land) in lg.ranking:
        return e["liga"], land  # gleichnamige Liga im Land des Vereins
    return e["liga"], e["land"]


def convert_row(row: dict, cfg: dict, own: set[str], derived: dict | None = None) -> dict:
    """FMMT-Zeile -> {uid, core, stats, attrs (nur eigene, exakt), spannen (nur fremde, Stufen), info}.
    Rein, ohne DB-Zugriff."""
    mins = _num(row.get("Mins")) or 0.0
    stats: dict[str, float] = {}
    for col, spec in (cfg.get("stats") or {}).items():
        v = _num(row.get(col))
        if v is None:
            continue
        if spec["typ"] == "p90":
            if mins <= 0:
                continue
            v = v * mins / 90
        stats[spec["name"]] = v
    for q in cfg.get("quoten") or []:
        quote, got = _num(row.get(q["quote"])), stats.get(q["zaehler"])
        if quote and got is not None:
            stats[q["name"]] = got / (quote / 100)
    for name, (zaehler, nenner) in (derived or {}).items():  # wie import.py (spalten.yaml)
        if stats.get(nenner):
            stats[name] = stats.get(zaehler, 0.0) / stats[nenner] * 100

    if str(row.get(cfg["kern"]["position"]) or "").startswith("GK"):
        # Torhüter nutzen Feldspieler-Zähler mit: "Clr/90" steht dort nicht für geklärte Bälle (Export: 0)
        stats.pop("klaerungen", None)

    team = row.get("Team") or "unbekannt"
    senior = team in (cfg.get("nur_team") or [team])
    if not senior:
        stats = {}  # Jugend-/Reserve-Stats nicht mit Profis vergleichen (siehe nur_team)

    k = cfg["kern"]
    period = (cfg.get("gehalt") or {}).get("periode")
    wage_raw = _num(row.get(k["wage"]))
    wage = (
        fmparse.to_annual(wage_raw * cfg["gehalt"].get("faktor", 1.0), period)
        if wage_raw is not None and period
        else None
    )
    value = None
    value_raw = row.get(k["value"])
    if value_raw is not None:
        value = fmparse.parse_money(value_raw, ".")
        if value is not None:
            value *= (cfg.get("wert") or {}).get("faktor", 1.0)

    mine = is_own(row, own)
    attrs = spannen = None
    werte = attribute_sichtbar(row, cfg)
    if werte:
        if mine:
            attrs = werte
        else:
            breite = cfg.get("attribut_stufe_fremd", 5)
            spannen = {n: stufe(v, breite) for n, v in werte.items()}

    info = {"quelle": "speicher"}
    club_own = str(row.get("Club ID")) in own
    owner_own = str(row.get("Loaned From ID")) in own
    if club_own and (row.get("Loaned From ID") is None or owner_own):
        info["eigen"] = "kader"
    elif club_own:
        info["eigen"] = "leihe_ein"  # bei uns, gehört einem anderen Verein
    elif owner_own:
        info["eigen"] = "leihe_aus"  # gehört uns, spielt anderswo
    info["team"] = team
    if row.get("Nation"):
        info["nation"] = row["Nation"]
    if row.get("Height"):
        info["groesse"] = f"{int(row['Height'])} cm"
    fuss = {"Right": "Rechts", "Left": "Links", "Either": "Beide"}.get(row.get("Preferred Foot"))
    if fuss:
        info["starker_fuss"] = fuss
    # Nur mit dem Fork von FMMT-27 (fm27-assistant-extensions) und nur für eigene Spieler vorhanden.
    # (Ebenfalls nur im Fork: Nation, Geburtsdatum, Starts/Einwechslungen, Leihbeginn/-ende.)
    if row.get("Squad Role"):
        info["rolle"] = row["Squad Role"]  # wie Export-Spalte "Einsatzzeiten"; bei Leihe ein fehlt sie
    if row.get("Morale") is not None:
        info["moral_wert"] = str(row["Morale"])  # 20-100, Fork-Offset Vertrag+0x5A; Bänder siehe fm27.py im Fork
    if row.get("Loaned From"):
        info["ausgeliehen_von"] = row["Loaned From"]
    return {
        "uid": str(row[k["uid"]]),
        "core": {
            "name": row.get(k["name"]),
            "club": row.get(k["club"]) or None,
            "league": row.get(k["league"]) or None,
            "position": row.get(k["position"]) or None,
            "age": None if row.get(k["age"]) is None else int(row[k["age"]]),
            "minutes": int(mins) if senior and row.get(k["minutes"]) is not None else None,
            "wage": wage,
            "value": value,
            "contract_end": fmparse.parse_date(row.get(k["contract_end"])),
            "birthdate": row.get("Birth Date"),
            "loan_start": row.get("Loan Start"),
            "loan_end": row.get("Loan End"),
        },
        "stats": stats,
        "attrs": attrs,
        "spannen": spannen,
        "info": info,
        "own": mine,
    }


def _ingame_date(resp: dict) -> str:
    d = fmparse.parse_date(resp.get("date"))
    if d is None:
        common.die(f"Kein lesbares In-Game-Datum in der Antwort: {resp.get('date')!r}")
    return d


def attribute_mitschreiben(conn, save: str, attrs: dict[str, dict], datum) -> int:
    """Attribute eigener Spieler als Verlaufspunkt speichern (Tabelle attribut_verlauf), ein Stand je In-Game-Tag:
    erneutes Laden am selben Tag überschreibt ihn. -> Anzahl Spieler."""
    tag = fmparse.parse_date(datum)
    if not tag or not attrs:
        return 0
    with conn:
        for uid, werte in attrs.items():
            conn.executemany(
                "INSERT OR REPLACE INTO attribut_verlauf VALUES(?,?,?,?,?)",
                [(save, str(uid), tag, a, float(v)) for a, v in werte.items() if v is not None],
            )
    return len(attrs)


def club_countries(conn, save: str) -> dict[str, str]:
    """Verein -> Land des Vereins aus früheren Exporten (live liefert kein Land)."""
    rows = conn.execute(
        "SELECT p.club, p.club_country FROM players p JOIN snapshots s ON s.id = p.snapshot_id "
        "WHERE s.save = ? AND p.club IS NOT NULL AND p.club_country IS NOT NULL "
        "ORDER BY s.ingame_date, s.id",
        (save,),
    ).fetchall()
    return dict(rows)  # späterer Snapshot überschreibt früheren


def bekannte_uids(conn, save: str) -> set[str]:
    """Spieler aus echten Exporten des Saves (nicht aus früheren Live-Abrufen): bleiben immer im Pool."""
    return {
        str(r[0])
        for r in conn.execute(
            "SELECT DISTINCT p.player_uid FROM players p JOIN snapshots s ON s.id = p.snapshot_id "
            "WHERE s.save = ? AND s.view_type IN ('kader', 'suche') AND s.source_file NOT LIKE 'live\\_%' ESCAPE '\\'",
            (save,),
        )
    }


def alte_pools_loeschen(conn, save: str, datum: str, grenze: str) -> int:
    """Frühere Pool-Stände derselben Saison: die Saisonbasis nutzt ohnehin nur den letzten (spart je ~200 MB).
    Kader-Stände, Exporte und ältere Live-Snapshots bleiben."""
    saison = per90.saison_von(datum, grenze)
    alt = [
        sid
        for sid, d in conn.execute(
            "SELECT id, ingame_date FROM snapshots WHERE save = ? AND view_type = 'live' "
            "AND source_file LIKE 'live\\_pool\\_%' ESCAPE '\\' AND ingame_date <= ?",
            (save, datum),
        )
        if per90.saison_von(d, grenze) == saison
    ]
    for sid in alt:
        fm_import._delete_snapshot(conn, sid)
    return len(alt)


def _spieler_schreiben(conn, sid: int, c: dict) -> None:
    uid, p = c["uid"], c["core"]
    conn.execute(
        "INSERT OR REPLACE INTO players(snapshot_id, player_uid, name, club, league, position, age, "
        "wage, value, contract_end, minutes, value_min, value_max, wage_min, wage_max, club_country, "
        "birthdate, loan_start, loan_end) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
        (
            sid, uid, p["name"], p["club"], p["league"], p["position"], p["age"],
            p["wage"], p["value"], p["contract_end"], p["minutes"],
            p["value"], p["value"], p["wage"], p["wage"], p["club_country"],
            p["birthdate"], p["loan_start"], p["loan_end"],
        ),
    )  # fmt: skip
    conn.executemany(
        "INSERT OR REPLACE INTO player_info VALUES(?,?,?,?)",
        [(sid, uid, feld, text) for feld, text in c["info"].items()],
    )
    conn.executemany(
        "INSERT OR REPLACE INTO player_stats VALUES(?,?,?,?)",
        [(sid, uid, name, v) for name, v in c["stats"].items()],
    )
    zeilen = [(sid, uid, a, v, 0, v, v) for a, v in (c["attrs"] or {}).items()]
    zeilen += [(sid, uid, a, None, 1, lo, hi) for a, (lo, hi) in (c["spannen"] or {}).items()]
    conn.executemany("INSERT OR REPLACE INTO player_attributes VALUES(?,?,?,?,?,?,?)", zeilen)


def letzter_verein(conn, save: str) -> str | None:
    """Häufigster Verein im neuesten Kader-Stand des Saves (Export oder Live)."""
    r = conn.execute(
        "SELECT club FROM players WHERE club IS NOT NULL AND snapshot_id = (SELECT id FROM snapshots "
        "WHERE save = ? AND view_type = 'kader' ORDER BY ingame_date DESC, id DESC LIMIT 1) "
        "GROUP BY club ORDER BY COUNT(*) DESC LIMIT 1",
        (save,),
    ).fetchone()
    return r[0] if r else None


def import_live(
    conn, save: str, resp: dict, cfg: dict, warn, derived: dict | None = None, config_dir=None,
    vereinswechsel: bool = False,
) -> dict:
    """Ein Abruf -> zwei Snapshots: eigene Spieler als `kader`, der gefilterte fremde Pool als `live`."""
    if not (cfg.get("gehalt") or {}).get("periode"):
        common.die(
            "config/live_spalten.yaml: gehalt.periode fehlt. Erst kalibrieren: "
            '`uv run python scripts/live.py --zeige "<Name>"` und gegen die In-Game-Ansicht prüfen.'
        )
    if (cfg["gehalt"]["periode"]) not in ("woche", "monat", "jahr"):
        common.die("gehalt.periode muss woche | monat | jahr sein.")
    date = _ingame_date(resp)
    own = own_club_uids(resp)
    if not own:
        warn("my_clubs leer – keine eigenen Spieler erkannt, es wird kein Kader-Stand gespeichert.")
    countries = club_countries(conn, save)
    export, alias = namen.export_namen(conn, save), namen.alias_laden(config_dir)
    lg = ligen.Ligen.laden(config_dir, save)
    gescoutet, scout = vermerke.gescoutet(save), {}
    bekannt = bekannte_uids(conn, save) | gescoutet
    kader, pool, abweichend = [], [], []
    seen: set[str] = set()
    for row in resp.get("rows") or []:
        c = convert_row(row, cfg, own, derived)
        uid = c["uid"]
        if uid in seen:
            continue
        seen.add(uid)
        p = c["core"]
        if uid in gescoutet and not c["own"]:
            scout[uid] = attribute_sichtbar(row, cfg)
        if not c["own"]:  # Pool: Profis aus Ranking-Ligen, sonst nur früher exportierte Spieler
            if uid not in bekannt and not (c["info"]["team"] == "Senior Team" and lg.aufloesen(p["league"])):
                continue
        anzeige = namen.anzeige_name(uid, p["name"], export, alias)
        if anzeige != p["name"]:
            c["info"]["name_live"] = p["name"]  # Live-Name (Speicher) weicht vom Exportnamen ab
            if c["own"]:
                abweichend.append(f"{p['name']} -> {anzeige}")
            p["name"] = anzeige
        if p["league"]:
            c["info"]["division_live"] = p["league"]
        p["league"], p["club_country"] = liga_land(lg, p["league"], countries.get(p["club"]))
        (kader if c["own"] else pool).append(c)
    if not seen:
        common.die("FM27 hat keine Spieler geliefert (Spielstand geladen?). Nichts gespeichert.")
    # Schutz gegen den falschen Spielstand: in FM27 kann ein anderer Save geladen sein als der gewählte
    alt = letzter_verein(conn, save)
    clubs = [c["core"]["club"] for c in kader if c["core"]["club"]]
    neu = max(set(clubs), key=clubs.count) if clubs else None
    if alt and neu and alt != neu and not vereinswechsel:
        common.die(
            f"In FM27 ist der Verein '{neu}' geladen, der letzte Kader von Save '{save}' ist '{alt}'. "
            "Nichts gespeichert. Falscher Save? (--save) Nach einem Vereinswechsel: scripts/live.py --vereinswechsel."
        )
    if not pool:
        warn("Keine fremden Spieler im Pool – der bisherige Pool-Stand bleibt unverändert.")
    with conn:
        sid_pool = None
        if pool:
            alte_pools_loeschen(conn, save, date, per90.saison_cfg(config_dir)["grenze"])
            sid_pool = fm_import._replace_snapshot(conn, save, f"live_pool_{date}", date, "live")
            for c in pool:
                _spieler_schreiben(conn, sid_pool, c)
        sid_kader = None
        if kader:  # nach dem Pool: bei gleichem Datum gewinnt die höhere Snapshot-ID
            sid_kader = fm_import._replace_snapshot(conn, save, f"live_kader_{date}", date, "kader")
            for c in kader:
                _spieler_schreiben(conn, sid_kader, c)
    verlauf = {c["uid"]: c["attrs"] for c in kader if c["attrs"]}
    attribute_mitschreiben(conn, save, verlauf, date)  # Verlauf wie beim Laden im Kaderplaner
    vermerke.attribute_schreiben(conn, save, scout, date)
    n_no_country = sum(1 for c in kader + pool if c["core"]["club"] and not c["core"]["club_country"])
    if n_no_country:
        warn(
            f"{n_no_country} Spieler ohne Land des Vereins (Liga nicht im Ranking und kein Export) "
            "-> kein Liga-Ranking, Perzentil-Gruppen nur nach Liga-Name."
        )
    if abweichend:
        warn("Live-Namen eigener Spieler durch Exportnamen ersetzt (gleiche uid): " + ", ".join(abweichend))
    return {
        "snapshot": sid_pool,
        "kader_snapshot": sid_kader,
        "date": date,
        "spieler": len(kader) + len(pool),
        "gelesen": len(seen),
        "eigene": len(kader),
        "pool": len(pool),
        "mit_attr": len(verlauf),
    }


def lesen(url: str, warn, scope: str = "competitive", nur_mit_minuten: bool = False) -> dict:
    """Alle Spieler vom laufenden Reader; bricht ab, wenn FM27 nicht lesbar ist."""
    status = api_get(url, "/api/status", timeout=15)
    if not status.get("ok"):
        common.die(f"FMMT-27: {status.get('error', 'kein FM27-Prozess gefunden')}")
    if not status.get("build_known"):
        warn(f"Spielbuild {status.get('build')} ist dem Reader nicht bekannt – Werte stichprobenartig prüfen.")
    resp = api_get(url, f"/api/players?scope={scope}" + ("" if nur_mit_minuten else "&all=1"))
    if not resp.get("ok"):
        common.die(f"FMMT-27: {resp.get('error', 'Fehler beim Lesen der Spieler')}")
    for w in resp.get("warnings") or []:
        warn(f"Reader: {w}")
    return resp


def stand_holen(conn, save: str, url: str, warn, config_dir=None) -> dict:
    """Lesen und speichern (Kader + Pool) in einem Schritt, für den Knopf im Kaderplaner."""
    cfg = common.load_yaml("live_spalten.yaml", config_dir)
    derived = common.load_yaml("spalten.yaml", config_dir).get("abgeleitet") or {}
    return import_live(conn, save, lesen(url, warn), cfg, warn, derived, config_dir)


def scout_lesen(conn, save: str, uid: str, url: str, config_dir=None) -> bool:
    """Sichtbare Attribute eines als voll gescoutet markierten Spielers jetzt lesen und speichern."""
    if str(uid) not in vermerke.gescoutet(save):
        common.die("Der Spieler ist nicht als voll gescoutet markiert.")
    resp = api_get(url, f"/api/players?scope=competitive&all=1&uids={uid}", timeout=120)
    if not resp.get("ok"):
        common.die(f"FMMT-27: {resp.get('error', 'Fehler beim Lesen')}")
    alt, clubs = letzter_verein(conn, save), {c.get("name") for c in resp.get("my_clubs") or []}
    if alt and alt not in clubs:
        common.die(f"In FM27 ist ein anderer Spielstand geladen als '{save}'.")
    cfg = common.load_yaml("live_spalten.yaml", config_dir)
    row = next((r for r in resp.get("rows") or [] if str(r.get("UID")) == str(uid)), None)
    werte = attribute_sichtbar(row, cfg) if row else {}
    return bool(vermerke.attribute_schreiben(conn, save, {str(uid): werte}, _ingame_date(resp)))


def namen_pruefen(conn, save: str, resp: dict, config_dir=None) -> list[dict]:
    """Eigene Spieler (live), deren Name vom Export abweicht oder die in keinem Export stehen."""
    own = own_club_uids(resp)
    export, alias = namen.export_namen(conn, save), namen.alias_laden(config_dir)
    out = []
    for r in resp.get("rows") or []:
        if not is_own(r, own):
            continue
        uid, live_name = str(r.get("UID")), r.get("Name")
        anzeige, _ = namen.anzeige_quelle(uid, live_name, export, alias)
        if uid not in export:
            out.append({"uid": uid, "live": live_name, "anzeige": anzeige, "befund": "kein Export mit dieser uid"})
        elif namen.name_norm(export[uid]) != namen.name_norm(live_name):
            out.append({"uid": uid, "live": live_name, "anzeige": anzeige, "befund": f"Export: {export[uid]}"})
    return sorted(out, key=lambda z: z["live"] or "")


def main(argv=None) -> None:
    common.setup_stdout()
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    common.add_common_args(ap)
    ap.add_argument("--url", default=DEFAULT_URL, help=f"FMMT-27 Server (Default: {DEFAULT_URL})")
    ap.add_argument(
        "--scope",
        default="competitive",
        choices=["competitive", "league", "all", "cups", "continental"],
    )
    ap.add_argument(
        "--nur-mit-minuten",
        action="store_true",
        help="Spieler ohne Einsatzminuten weglassen (Default: alle, mit Profilfeldern)",
    )
    ap.add_argument(
        "--zeige", metavar="NAME", help="Rohzeilen + Umrechnung zeigen, nichts speichern"
    )
    ap.add_argument(
        "--namen",
        action="store_true",
        help="eigene Spieler, deren Live-Name vom Exportnamen abweicht (oder ohne Export), auflisten; nichts speichern",
    )
    ap.add_argument("--fmmt", help=f"FMMT-27-Ordner (Default: $FM27_FMMT oder {fmmt.FMMT_STANDARD})")
    ap.add_argument("--kein-fmmt", action="store_true", help="FMMT-27-Reader nicht mitstarten")
    ap.add_argument("--vereinswechsel", action="store_true",
                    help="speichern, obwohl der geladene Verein nicht zum letzten Kader des Saves passt")
    a = ap.parse_args(argv)
    if not (a.zeige or a.namen) and (a.scope != "competitive" or a.nur_mit_minuten):
        common.die("Speichern geht nur vollständig: --scope/--nur-mit-minuten nur zusammen mit --zeige oder --namen.")

    cfg = common.load_yaml("live_spalten.yaml", a.config_dir)
    if not cfg:
        common.die("config/live_spalten.yaml fehlt.")
    warn = lambda m: print(f"  WARNUNG: {m}", file=sys.stderr)
    reader = None if a.kein_fmmt else fmmt.Reader(a.url, fmmt.ordner(a.fmmt))
    try:
        if reader:
            print(f"FMMT-27-Reader: {reader.sicherstellen(30)}", file=sys.stderr)
        print(f"Lese Spieler (scope={a.scope}) … dauert ~1 Minute", file=sys.stderr)
        resp = lesen(a.url, warn, a.scope, a.nur_mit_minuten)
    finally:
        if reader:
            reader.stoppen()  # nur einen selbst gestarteten

    if a.zeige:
        own = own_club_uids(resp)
        needle = a.zeige.casefold()
        hits = [r for r in resp["rows"] if needle in str(r.get("Name", "")).casefold()][:5]
        print(f"Datum {resp.get('date')}, my_clubs={resp.get('my_clubs')}, Treffer: {len(hits)}")
        for r in hits:
            weg = ("Pos Ratings", "Personality") + (() if is_own(r, own) else ("Attrs",))
            print(json.dumps({k: v for k, v in r.items() if k not in weg}, ensure_ascii=False))
            c = convert_row(
                r, cfg, own, common.load_yaml("spalten.yaml", a.config_dir).get("abgeleitet")
            )
            print(
                "  ->",
                json.dumps(
                    {k: c[k] for k in ("core", "stats", "attrs", "spannen", "own")},
                    ensure_ascii=False,
                    default=str,
                ),
            )
        return

    save = common.resolve_save(a.save)
    conn = common.connect(a.db)
    if a.namen:
        for z in namen_pruefen(conn, save, resp, a.config_dir):
            print("  ".join(f"{k}={v}" for k, v in z.items()))
        return
    derived = common.load_yaml("spalten.yaml", a.config_dir).get("abgeleitet") or {}
    res = import_live(conn, save, resp, cfg, warn, derived, a.config_dir, a.vereinswechsel)
    print(f"Save={save}  " + "  ".join(f"{k}={v}" for k, v in res.items()))


if __name__ == "__main__":
    main()
