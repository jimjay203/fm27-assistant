"""Taktik- oder Personalproblem? (Konzept 3, MustermannFM, Video – für FM27 ungeprüft; config/diagnose.yaml)

Team (letzte N Spiele aus team_matches): xG/Schuss, Tore gegen xG, Gegentore gegen xG gegen.
Positionsgruppen (eigene Spieler, scripts/war.py: Beitrag je 90 gegen Replacement-Baseline):
  alle Spieler der Gruppe unter Baseline -> Taktik/Rolle; nur einzelne -> Personal.
Keine CA/PA. Pro Audit höchstens 1–2 Maßnahmen, Wirkung über ~5 Spiele prüfen (log.md).

Aufruf:  uv run python scripts/diagnose.py --save palermo
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import benchmark
import common
import ligen
import team as team_mod
import war


def team_befunde(df: pd.DataFrame, cfg: dict) -> list[tuple[str, str]]:
    """[(Befund, Diagnose)] aus den letzten `fenster` Spielen; leer + Hinweis, wenn zu wenig Spiele."""
    d = df.dropna(subset=["xg_for", "xg_against", "goals_for", "goals_against", "shots_for"]).tail(cfg["fenster"])
    if len(d) < cfg["min_spiele"]:
        return [(f"nur {len(d)} Spiele mit xG/Toren/Schüssen (< {cfg['min_spiele']})", "nicht belastbar")]
    out = []
    xps = d["xg_for"].sum() / d["shots_for"].sum()
    if xps < cfg["xg_pro_schuss_min"]:
        out.append((f"xG/Schuss {xps:.3f} (< {cfg['xg_pro_schuss_min']}), {d['shots_for'].sum():.0f} Schüsse",
                    "Chancenqualität: Teamanweisungen prüfen (Fernschüsse, Ball in den Strafraum tragen)"))
    if d["xg_for"].sum() > 0 and d["goals_for"].sum() / d["xg_for"].sum() < cfg["tore_unter_xg"]:
        out.append((f"Tore {d['goals_for'].sum():.0f} bei xG {d['xg_for'].sum():.1f}",
                    "Abschluss/Varianz: erst Stürmerwerte prüfen, nicht die Taktik"))
    if d["xg_against"].sum() > 0 and d["goals_against"].sum() / d["xg_against"].sum() > cfg["gegentore_ueber_xga"]:
        out.append((f"Gegentore {d['goals_against'].sum():.0f} bei xG gegen {d['xg_against'].sum():.1f}",
                    "Torwart-Form oder Varianz: xGP des Torwarts prüfen"))
    return out or [("keine Auffälligkeit gegen die Schwellen", "kein Eingriff nötig")]


def gruppen_befunde(res: pd.DataFrame, cfg: dict) -> pd.DataFrame:
    """Eigene Spieler je Gruppe: n, davon unter Baseline, Diagnose."""
    e = res[res["own"] & res["d90"].notna() & (res["minutes"] >= cfg["min_minuten_gruppe"])]
    rows = []
    for g, grp in e.groupby("gruppe"):
        n, unter = len(grp), int((grp["d90"] < 0).sum())
        if n >= 2 and unter == n:
            diag = "alle unter Baseline -> Taktik/Rolle prüfen"
        elif unter:
            diag = "einzelne unter Baseline -> Personal: " + ", ".join(grp.loc[grp["d90"] < 0, "name"])
        else:
            diag = "ok"
        rows.append({"gruppe": g, "spieler": n, "unter_baseline": unter, "diagnose": diag})
    return pd.DataFrame(rows)


def main(argv=None) -> None:
    common.setup_stdout()
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    common.add_common_args(ap)
    a = ap.parse_args(argv)
    save = common.resolve_save(a.save)
    conn = common.connect(a.db)
    cfg = common.load_yaml("diagnose.yaml")
    from tabulate import tabulate

    m = team_mod.load_matches(conn, save)
    print("## Team (letzte Spiele)\n")
    print(tabulate(team_befunde(m, cfg), headers=["Befund", "Diagnose"], tablefmt="github"))
    df = benchmark.load_db(conn, save, eigene=True)
    if not df.empty:
        lg = ligen.Ligen.laden(save=save)
        grenze = lg.stufe_index("Gut")
        pool_ok = df["league"].map(lambda d: lg.stufe(d) in lg.stufen and lg.stufe_index(lg.stufe(d)) <= grenze)
        res = war.berechne(df, common.load_yaml("war.yaml"), pool_ok)
        print(f"\n## Positionsgruppen (eigene Spieler, Daten vom {df.attrs.get('date')})\n")
        g = gruppen_befunde(res, cfg)
        print(tabulate(g, headers="keys", tablefmt="github", showindex=False) if len(g) else "keine Daten")
    print("\nNur offensiver Beitrag (np-xG + xA bzw. xGP) – Defensive fehlt. Schwellen aus Video, für FM27 ungeprüft.")


if __name__ == "__main__":
    main()
