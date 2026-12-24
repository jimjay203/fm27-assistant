"""Gegnerbereinigte Formationsanalyse (Konzept MustermannFM, Video – für FM27 ungeprüft).

Je Spiel: Was lässt der Gegner sonst zu / erzeugt er sonst? Eigenes Spiel wird aus seinen Saisonsummen
herausgerechnet:
  E_for     = (xGA_Gegner − xG_eigen)        / (N_Gegner − 1)
  E_against = (xGF_Gegner − xG_Gegner_Spiel) / (N_Gegner − 1)
  Δfor = xG_eigen − E_for;  Δagainst = E_against − xG_Gegner_Spiel;  Δnet = Δfor + Δagainst
Gruppiert nach Formation (tactic_slot, sonst Zeiträume aus saves/<save>/formation_zeitraeume.yaml).

Gegnerdaten (Teamtabelle der Liga: Spiele, xG, xG gegen) kommen aus einer CSV:
  uv run python scripts/formation.py --save palermo --import tabelle.csv --datum 2027-02-13
  Spalten: Team;Spiele;xG;xG gegen   (Komma oder Punkt als Dezimaltrenner)
Oder direkt aus dem F3-Export der Ansicht "xG-Tabelle" (SpielLogger, BepInEx\\SpielLogger\\bildschirm\\*.json):
  uv run python scripts/formation.py --save palermo --import-f3 DATEI.json --datum 2027-02-17
  Die xG-Tabelle hat keine Spalte "Spiele": sie wird mit Spiele = 0 (unbekannt) gespeichert; die Bereinigung läuft erst,
  wenn die Spiele je Team vorliegen (CSV mit Spalte Spiele, --import, oder F3 auf der Ligatabelle).
Auswertung:
  uv run python scripts/formation.py --save palermo [--seit 2026-10-01] [--min-spiele 5]
"""

from __future__ import annotations

import argparse
import csv
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import common
import team as team_mod

MIN_SPIELE = 5


def _zahl(x) -> float:
    return float(str(x).strip().replace("%", "").replace(",", "."))


def importiere(conn, save: str, datei: Path, datum: str) -> int:
    with open(datei, encoding="utf-8-sig", newline="") as f:
        txt = f.read()
    delim = ";" if txt.count(";") >= txt.count(",") else ","
    rows = list(csv.DictReader(txt.splitlines(), delimiter=delim))
    need = {"Team", "Spiele", "xG", "xG gegen"}
    if not rows or not need <= set(rows[0]):
        common.die(f"CSV braucht die Spalten {sorted(need)}, gefunden: {list(rows[0]) if rows else 'keine'}")
    conn.execute("DELETE FROM liga_team_saison WHERE save=? AND datum=?", (save, datum))
    conn.executemany(
        "INSERT INTO liga_team_saison VALUES(?,?,?,?,?,?)",
        [(save, datum, r["Team"].strip(), int(_zahl(r["Spiele"])), _zahl(r["xG"]), _zahl(r["xG gegen"]))
         for r in rows],
    )
    conn.commit()
    return len(rows)


def _tag_frei(t: str) -> str:
    import re

    return re.sub(r"<[^>]+>", "", t).strip()


def lese_xg_tabelle_f3(pfad: Path) -> list[dict]:
    """Zeilen {team, pos, xpts_platz, xg_for, xg_against, xpts} aus dem F3-Export der Ansicht "xG-Tabelle".
    Die Spalten hinter xG/xGA/xPTS sind Differenzen zu den echten Werten (xG − Tore usw.) und werden hier nicht gebraucht."""
    import json

    d = json.loads(Path(pfad).read_text(encoding="utf-8-sig"))
    # nur Elemente der Tabelle selbst: die Ansicht liegt über anderen Bildschirmen, deren Zahlen sich überlagern
    tx = [x for x in d.get("texte", []) if "xg-table" in x["pfad"]]
    if not tx:
        raise ValueError("Kein F3-Export der Ansicht 'xG-Tabelle' (Element xg-table fehlt).")
    teams = [x for x in tx if "ClubVisible" in x["pfad"] and x["y"] >= 180]
    zahl = lambda t: float(_tag_frei(t).replace(",", "."))  # noqa: E731
    out = []
    for t in sorted(teams, key=lambda x: x["y"]):
        werte = sorted((x for x in tx if x["x"] > 1000 and -8 <= x["y"] - t["y"] <= 2), key=lambda x: x["x"])
        if len(werte) != 6:
            raise ValueError(f"{_tag_frei(t['text'])}: erwartet 6 Zahlen (xG, Δ, xGA, Δ, XPTS, Δ), gefunden {len(werte)}.")
        v = [zahl(x["text"]) for x in werte]
        pos = next((x for x in tx if x["x"] < 100 and abs(x["y"] - t["y"]) <= 2), None)
        out.append({"team": _tag_frei(t["text"]), "pos": int(zahl(pos["text"])) if pos else None,
                    "xg_for": v[0], "xg_against": v[2], "xpts": v[4]})
    return out


def lese_tabelle_f3(pfad: Path) -> dict[str, int]:
    """{Team: Spiele} aus dem F3-Export der Ligatabelle (Spalten Pos, Team, Sp, S, U, N, Tor, Ggt, Diff, Pkt)."""
    import json

    d = json.loads(Path(pfad).read_text(encoding="utf-8-sig"))
    tx = [x for x in d.get("texte", []) if "table" in x["pfad"] and "has-no-groups" in x["pfad"]]
    kopf = {_tag_frei(x["text"]): x["x"] for x in tx if x["y"] < 180}
    if "Sp" not in kopf:
        raise ValueError("Kein F3-Export der Ligatabelle (Spalte 'Sp' fehlt).")
    teams = [x for x in d["texte"] if "ClubLink" in x["pfad"] and "table" in x["pfad"] and 180 <= x["y"] < 1000]
    out = {}
    for t in teams:
        sp = [x for x in tx if abs(x["x"] - kopf["Sp"]) <= 20 and abs(x["y"] - t["y"]) <= 4
              and _tag_frei(x["text"]).isdigit() and "ClubLink" not in x["pfad"]]
        if len(sp) != 1:
            raise ValueError(f"{_tag_frei(t['text'])}: Spiele nicht eindeutig ({len(sp)} Treffer).")
        out[_tag_frei(t["text"])] = int(_tag_frei(sp[0]["text"]))
    return out


def spiele_eintragen(conn, save: str, pfad: Path, datum: str | None = None) -> tuple[int, list[str]]:
    """Trägt die Spiele aus der Ligatabelle in liga_team_saison ein (neuester oder angegebener Stand).
    Rückgabe: (aktualisierte Teams, Teams der xG-Tabelle ohne Treffer)."""
    sp = lese_tabelle_f3(pfad)
    d = datum or conn.execute("SELECT MAX(datum) FROM liga_team_saison WHERE save=?", (save,)).fetchone()[0]
    if not d:
        raise ValueError("Keine xG-Tabelle gespeichert: zuerst --import-f3.")
    teams = [r[0] for r in conn.execute("SELECT team FROM liga_team_saison WHERE save=? AND datum=?", (save, d))]
    fehlt = [t for t in teams if t not in sp]
    for t in teams:
        if t in sp:
            conn.execute("UPDATE liga_team_saison SET spiele=? WHERE save=? AND datum=? AND team=?", (sp[t], save, d, t))
    conn.commit()
    return len(teams) - len(fehlt), fehlt


def importiere_f3(conn, save: str, pfad: Path, datum: str) -> int:
    """Speichert die xG-Tabelle; Spiele je Team bleiben, falls schon bekannt, sonst 0 (= unbekannt)."""
    zeilen = lese_xg_tabelle_f3(pfad)
    alt = {r[0]: r[1] for r in conn.execute(
        "SELECT team, spiele FROM liga_team_saison WHERE save=? AND datum=?", (save, datum))}
    conn.execute("DELETE FROM liga_team_saison WHERE save=? AND datum=?", (save, datum))
    conn.executemany(
        "INSERT INTO liga_team_saison VALUES(?,?,?,?,?,?)",
        [(save, datum, z["team"], alt.get(z["team"], 0), z["xg_for"], z["xg_against"]) for z in zeilen])
    conn.commit()
    return len(zeilen)


def bereinigen(spiele: pd.DataFrame, tabelle: pd.DataFrame) -> pd.DataFrame:
    """Fügt E_for, E_against, d_for, d_against, d_net hinzu (NaN, wenn Gegner fehlt, N ≤ 1 oder xG fehlt)."""
    t = tabelle.set_index(tabelle["team"].str.casefold())
    out = spiele.copy()
    for c in ("e_for", "e_against", "d_for", "d_against", "d_net"):
        out[c] = float("nan")
    for i, r in out.iterrows():
        g = t.loc[str(r["opponent"]).casefold()] if str(r["opponent"]).casefold() in t.index else None
        if g is None or g["spiele"] <= 1 or pd.isna(r["xg_for"]) or pd.isna(r["xg_against"]):
            continue
        n = g["spiele"] - 1
        e_for = (g["xg_against"] - r["xg_for"]) / n
        e_ag = (g["xg_for"] - r["xg_against"]) / n
        out.loc[i, ["e_for", "e_against"]] = [e_for, e_ag]
        out.loc[i, "d_for"] = r["xg_for"] - e_for
        out.loc[i, "d_against"] = e_ag - r["xg_against"]
        out.loc[i, "d_net"] = out.loc[i, "d_for"] + out.loc[i, "d_against"]
    return out


def formation_zuordnen(df: pd.DataFrame, save: str) -> pd.DataFrame:
    """Spalte `formation`: tactic_slot, sonst Zeiträume (YAML: liste: [{ab: 2026-07-25, formation: 4-1-3-2}, …])."""
    df = df.copy()
    df["formation"] = df["tactic_slot"]
    pfad = common.save_dir(save) / "formation_zeitraeume.yaml"
    if pfad.exists():
        import yaml

        liste = sorted(yaml.safe_load(pfad.read_text(encoding="utf-8")).get("liste", []),
                       key=lambda e: str(e["ab"]))
        for i, r in df.iterrows():
            if pd.isna(r["formation"]):
                d = r["ingame_date"].strftime("%Y-%m-%d")
                f = [e["formation"] for e in liste if str(e["ab"]) <= d]
                if f:
                    df.loc[i, "formation"] = f[-1]
    df["formation"] = df["formation"].fillna("?")
    return df


def zusammenfassen(df: pd.DataFrame, min_spiele: int = MIN_SPIELE) -> pd.DataFrame:
    ok = df.dropna(subset=["d_net"])
    g = ok.groupby("formation")
    res = g[["d_for", "d_against", "d_net", "e_against"]].mean()
    res.insert(0, "spiele", g.size())
    res["heim"] = ok[ok["home_away"] == "H"].groupby("formation").size()
    res["heim"] = res["heim"].fillna(0).astype(int)
    res["hinweis"] = ["zu wenig Spiele" if n < min_spiele else "" for n in res["spiele"]]
    return res.sort_values("d_net", ascending=False)


def lade_tabelle(conn, save: str, datum: str | None = None) -> tuple[pd.DataFrame, str | None]:
    d = datum or (conn.execute("SELECT MAX(datum) FROM liga_team_saison WHERE save=?", (save,)).fetchone()[0])
    if not d:
        return pd.DataFrame(), None
    t = pd.read_sql_query(
        "SELECT team, spiele, xg_for, xg_against FROM liga_team_saison WHERE save=? AND datum=?",
        conn, params=[save, d])
    return t, d


def main(argv=None) -> None:
    common.setup_stdout()
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    common.add_common_args(ap)
    ap.add_argument("--import", dest="imp", type=Path, help="Teamtabelle-CSV importieren")
    ap.add_argument("--import-f3", dest="imp_f3", type=Path, help="F3-Export der Ansicht 'xG-Tabelle' importieren")
    ap.add_argument("--spiele-f3", dest="sp_f3", type=Path, help="F3-Export der Ligatabelle: Spiele je Team eintragen")
    ap.add_argument("--datum", help="In-Game-Datum der Tabelle (zum Import; sonst neuester Stand)")
    ap.add_argument("--seit", help="nur Spiele ab diesem In-Game-Datum")
    ap.add_argument("--wettbewerb", help="nur dieser Wettbewerb (Standard: der häufigste, passend zur Liga-Tabelle)")
    ap.add_argument("--min-spiele", type=int, default=MIN_SPIELE)
    a = ap.parse_args(argv)
    save = common.resolve_save(a.save)
    conn = common.connect(a.db)
    if a.sp_f3:
        try:
            n, fehlt = spiele_eintragen(conn, save, a.sp_f3, a.datum)
        except ValueError as e:
            common.die(str(e))
        print(f"Spiele für {n} Teams eingetragen." + (f" Ohne Treffer: {', '.join(fehlt)}" if fehlt else ""))
        return
    if a.imp_f3:
        if not a.datum:
            common.die("--import-f3 braucht --datum (In-Game-Datum der Tabelle).")
        try:
            n = importiere_f3(conn, save, a.imp_f3, a.datum)
        except ValueError as e:
            common.die(str(e))
        print(f"{n} Teams gespeichert ({a.datum}); Spiele je Team fehlen noch." if conn.execute(
            "SELECT 1 FROM liga_team_saison WHERE save=? AND datum=? AND spiele=0", (save, a.datum)).fetchone()
            else f"{n} Teams gespeichert ({a.datum}).")
        return
    if a.imp:
        if not a.datum:
            common.die("--import braucht --datum (In-Game-Datum der Tabelle).")
        print(f"{importiere(conn, save, a.imp, a.datum)} Teams importiert ({a.datum}).")
        return
    tab, stand = lade_tabelle(conn, save, a.datum)
    if tab.empty:
        common.die("Keine Gegnerdaten: fehlt die Liga-Teamtabelle (Spiele, xG, xG gegen) – "
                   "als CSV exportieren und mit --import … --datum … laden.")
    if (tab["spiele"] <= 1).all():
        common.die(f"Gegnerdaten vom {stand} ohne Spiele je Team (xG-Tabelle hat die Spalte nicht): "
                   "CSV mit Spalte Spiele importieren oder die Ligatabelle (Spalte Sp.) per F3 laden.")
    df = team_mod.load_matches(conn, save)
    if a.seit:
        df = df[df["ingame_date"] >= pd.Timestamp(a.seit)]
    wb = a.wettbewerb or (df["competition"].mode().iloc[0] if df["competition"].notna().any() else None)
    if wb:  # Pokal/Testspiele haben andere Gegner- und Spielzahl-Basis als die Liga-Tabelle
        print(f"Wettbewerb: {wb} ({int((df['competition'] != wb).sum())} andere Spiele ausgenommen)")
        df = df[df["competition"] == wb]
    df = bereinigen(formation_zuordnen(df, save), tab)
    from tabulate import tabulate

    print(f"Gegnerdaten-Stand: {stand} · Spiele mit Bereinigung: {int(df['d_net'].notna().sum())} von {len(df)}")
    fehlt = df[df["d_net"].isna()]
    if len(fehlt):
        print("Nicht bereinigt (Gegner nicht in Tabelle / xG fehlt): "
              + ", ".join(f"{r.opponent} {r.ingame_date:%d.%m.}" for r in fehlt.itertuples()))
    print(tabulate(zusammenfassen(df, a.min_spiele).round(2), headers="keys", tablefmt="github"))
    print("\nΔ > 0 = besser als der Gegner sonst gegen andere Teams. Methode: Video-Konzept, für FM27 ungeprüft; "
          "Gegner-Saisonsummen enthalten ggf. spätere Spiele (Stand oben).")


if __name__ == "__main__":
    main()
