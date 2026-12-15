"""WAR / Replacement je Spieler (Konzept MustermannFM, Video – für FM27 ungeprüft; config/war.yaml).

Beitrag je 90 = gewichtete Bausteine (Feldspieler: np-xG + xA, Torhüter: xGP). Baseline = Perzentil (35.–40.) der
Positionsgruppe im Pool (Minuten ≥ min_minuten_pool). Δ90 = Spieler − Baseline; GAR = Δ90 · Min/90;
PAR = GAR · 0,27; WAR (Siege) = GAR / 11. Defensivbeitrag der Feldspieler fehlt (keine Formel im Video).

Aufruf:  uv run python scripts/war.py --save palermo [--nur-eigene] [--gruppe ST] [--spieler "Vorname Nachname"]
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import benchmark
import common
import ligen


def berechne(df: pd.DataFrame, cfg: dict, pool_ok: pd.Series | None = None) -> pd.DataFrame:
    """Je Spieler: gruppe, beitrag90, baseline, d90, gar, par, war. Gruppe = erste passende (TW, IV, AV, ZM, OM, ST)."""
    df = df.copy()
    mins = df["minutes"].astype(float)
    df["gruppe"] = None
    for g, spec in cfg["gruppen"].items():
        passt = df["position"].map(lambda p, r=spec["positionen"]: benchmark.position_ok(p, r))
        df.loc[passt & df["gruppe"].isna(), "gruppe"] = g
    df["beitrag90"] = np.nan
    for g, spec in cfg["gruppen"].items():
        m = df["gruppe"] == g
        teile = [df[s].astype(float) * w for s, w in spec["bausteine"].items() if s in df]
        if len(teile) == len(spec["bausteine"]):  # alle Bausteine nötig, keine stille Lücke
            df.loc[m, "beitrag90"] = (sum(teile) / mins.where(mins > 0) * 90)[m]
    pool = df[(mins >= cfg["min_minuten_pool"]) & df["beitrag90"].notna()]
    if pool_ok is not None:  # z. B. nur Ligen ab Mindest-Stufe: Replacement = was im Zielniveau frei verfügbar ist
        pool = pool[pool_ok.reindex(pool.index).fillna(False)]
    base = {}
    for g, grp in pool.groupby("gruppe"):
        if len(grp) >= cfg["min_gruppe"]:
            base[g] = float(np.percentile(grp["beitrag90"], cfg["baseline_perzentil"]))
    df["baseline"] = df["gruppe"].map(base)
    ok = (mins >= cfg["min_minuten_spieler"]) & df["baseline"].notna() & df["beitrag90"].notna()
    df["d90"] = (df["beitrag90"] - df["baseline"]).where(ok)
    df["gar"] = df["d90"] * mins / 90
    df["par"] = df["gar"] * cfg["punkte_je_tor"]
    df["war"] = df["gar"] / cfg["tore_je_sieg"]
    return df


def main(argv=None) -> None:
    common.setup_stdout()
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    common.add_common_args(ap)
    ap.add_argument("--nur-eigene", action="store_true")
    ap.add_argument("--gruppe", choices=["TW", "IV", "AV", "ZM", "OM", "ST"])
    ap.add_argument("--spieler", help="Namensteil")
    ap.add_argument("--top", type=int, default=25)
    ap.add_argument("--pool-min-stufe", default="Gut", help="Baseline-Pool: Ligen ab dieser Ansehen-Stufe")
    a = ap.parse_args(argv)
    save = common.resolve_save(a.save)
    conn = common.connect(a.db)
    df = benchmark.load_db(conn, save, eigene=True)
    if df.empty:
        common.die("Keine Spielerdaten in der DB (Export importieren).")
    cfg = common.load_yaml("war.yaml")
    lg = ligen.Ligen.laden(save=save)
    if a.pool_min_stufe not in lg.stufen:
        common.die(f"Unbekannte Stufe '{a.pool_min_stufe}'. Bekannt: {', '.join(lg.stufen)}")
    grenze = lg.stufe_index(a.pool_min_stufe)
    pool_ok = df["league"].map(lambda d: (lg.stufe(d) in lg.stufen) and lg.stufe_index(lg.stufe(d)) <= grenze)
    res = berechne(df, cfg, pool_ok)
    res = res[res["war"].notna()]
    if a.nur_eigene:
        res = res[res["own"]]
    if a.gruppe:
        res = res[res["gruppe"] == a.gruppe]
    if a.spieler:
        res = res[res["name"].str.contains(a.spieler, case=False, na=False)]
    if res.empty:
        common.die("Keine Treffer (Mindestminuten/Pool-Größe prüfen).")
    from tabulate import tabulate

    cols = ["name", "club", "gruppe", "minutes", "beitrag90", "baseline", "d90", "gar", "par", "war"]
    out = res.sort_values("gar", ascending=False).head(a.top)[cols]
    print(f"Daten vom {df.attrs.get('date')} · Baseline = {cfg['baseline_perzentil']}. Perzentil je Gruppe "
          f"(Pool: Ligen ab '{a.pool_min_stufe}', ≥ {cfg['min_minuten_pool']} Min.)")
    print(tabulate(out.round(2), headers="keys", tablefmt="github", showindex=False))
    print("\nBeitrag: Feldspieler np-xG + xA je 90 (ohne Defensive), Torhüter xGP je 90. Faktoren 0,27 / 11 aus dem "
          "Video, für FM27 ungeprüft. Gruppenübergreifend nicht vergleichen.")


if __name__ == "__main__":
    main()
