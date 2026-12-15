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
    ap.add_argument("--datum", help="In-Game-Datum der Tabelle (zum Import; sonst neuester Stand)")
    ap.add_argument("--seit", help="nur Spiele ab diesem In-Game-Datum")
    ap.add_argument("--min-spiele", type=int, default=MIN_SPIELE)
    a = ap.parse_args(argv)
    save = common.resolve_save(a.save)
    conn = common.connect(a.db)
    if a.imp:
        if not a.datum:
            common.die("--import braucht --datum (In-Game-Datum der Tabelle).")
        print(f"{importiere(conn, save, a.imp, a.datum)} Teams importiert ({a.datum}).")
        return
    tab, stand = lade_tabelle(conn, save, a.datum)
    if tab.empty:
        common.die("Keine Gegnerdaten: fehlt die Liga-Teamtabelle (Spiele, xG, xG gegen) – "
                   "als CSV exportieren und mit --import … --datum … laden.")
    df = team_mod.load_matches(conn, save)
    if a.seit:
        df = df[df["ingame_date"] >= pd.Timestamp(a.seit)]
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
