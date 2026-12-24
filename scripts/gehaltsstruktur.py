"""Gehaltsstruktur: Einsatzzeit-Versprechen vs. tatsächliche Rolle vs. Minuten vs. Gehalt (Kader-Export).

Aufruf:  uv run python scripts/gehaltsstruktur.py --save palermo [--csv <kader.csv>] [--budget 34582651]
                                                  [--fix <fixe_transfers.csv>]
Quelle: neuester `*_kader.csv` in saves/<save>/data/raw. Gehalt = Jahresgehalt laut Export; bei Leihen (Ausgeliehen/
Leihe Ein) ist der Lohnanteil des Vereins unbekannt (Export zeigt das Vertragsgehalt). Fixe Zugänge: Mitte der Spanne.
"""

from __future__ import annotations

import argparse
import importlib.util
import re
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
RANG = {  # Einsatzzeit-Stufen, hoch = wichtiger
    "Starspieler": 9, "Schlüsselspieler": 8, "Stammtorhüter": 8, "Stammspieler": 7, "Rotationsspieler": 6,
    "Ersatztorhüter": 5, "Joker": 5, "Ergänzungsspieler": 4, "Notnagel": 3, "Perspektivspieler": 3,
    "Talent vor Durchbruch": 3, "Nachwuchsspieler": 2, "Nicht benötigt": 1, "Verliehen": 0,
}


def parse_gehalt(s) -> float | None:
    """'1,15Mio. €/J.' -> 1150000; '750K €/J.' -> 750000; '220K € – 279K € /J.' -> Mitte; 'n.a.'/'-' -> None."""
    s = str(s).replace("\xa0", " ")
    zahlen = re.findall(r"([\d.,]+)\s*(Mio\.|K)", s)
    if not zahlen:
        return None
    werte = [float(z.replace(",", ".")) * (1e6 if e == "Mio." else 1e3) for z, e in zahlen]
    return sum(werte) / len(werte)


def lade(path: Path) -> pd.DataFrame:
    spec = importlib.util.spec_from_file_location("fm_import", ROOT / "scripts" / "import.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m.read_table(path)


def aufbereiten(d: pd.DataFrame) -> pd.DataFrame:
    out = pd.DataFrame({
        "name": d["Spieler"], "pos": d["Position"], "alter": pd.to_numeric(d["Alter"], errors="coerce"),
        "gehalt": d["Gehalt"].map(parse_gehalt),
        "ende": d["Endet"], "verspr": d["Einsatzzeiten"], "real": d["Tatsächliche Einsatzzeiten"],
        "zufr": d.get("Zufriedenheit Einsätze", ""), "verein": d.get("Verein", ""),
        "min": pd.to_numeric(d["Minuten"], errors="coerce").fillna(0),
        "note": d["Wertung"],
    })
    out["r_verspr"] = out["verspr"].map(RANG)
    out["r_real"] = out["real"].map(RANG)
    out["g_je90"] = (out["gehalt"] / out["min"].where(out["min"] > 0) * 90).round(0)
    # Gehaltsrang (1 = höchstes) gegen Rollenrang (1 = höchste reale Rolle, bei Gleichstand mehr Minuten)
    out["rang_gehalt"] = out["gehalt"].rank(ascending=False, method="min")
    out["rang_rolle"] = out.sort_values(["r_real", "min"], ascending=False).reset_index().reset_index() \
        .set_index("index")["level_0"].reindex(out.index) + 1
    out["abw"] = out["rang_rolle"] - out["rang_gehalt"]  # > 0: Gehalt höher als Rolle rechtfertigt
    return out


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--save", default="palermo")
    ap.add_argument("--csv", type=Path)
    ap.add_argument("--fix", type=Path, help="CSV der fixen Zugänge (Gehalt = Spanne)")
    ap.add_argument("--budget", type=float, default=34582651)
    ap.add_argument("--top", type=int, default=25)
    a = ap.parse_args(argv)
    raw = ROOT / "saves" / a.save / "data" / "raw"
    csv = a.csv or sorted(raw.glob("*_kader.csv"))[-1]
    t = aufbereiten(lade(csv))
    erwachsen = t[t["alter"] > 20]
    print(f"# Gehaltsstruktur ({csv.name})  Gehaltsbudget {a.budget:,.0f} €".replace(",", "."))
    sp = erwachsen[erwachsen["gehalt"] > 100_000].sort_values("abw", ascending=False)
    cols = ["name", "pos", "alter", "gehalt", "verspr", "real", "zufr", "min", "note", "g_je90", "ende", "verein", "abw"]
    print("\n## Gehalt > Rolle (abw = Rollenrang − Gehaltsrang; hoch = überbezahlt gegenüber realer Rolle)")
    print(sp[cols].head(a.top).to_string(index=False))
    print("\n## Versprechen ≠ Realität (Stufendifferenz)")
    diff = erwachsen.assign(d=erwachsen["r_real"] - erwachsen["r_verspr"])
    print(diff[diff["d"].abs() >= 1].sort_values("d")[["name", "verspr", "real", "zufr", "min", "gehalt", "ende", "d"]]
          .to_string(index=False))
    ablauf = t["ende"].astype(str).str.contains("30.6.2028")
    s_alle = t["gehalt"].sum()
    s_ab = t.loc[ablauf, "gehalt"].sum()
    fix = 0.0
    if a.fix:
        f = lade(a.fix)
        fix = f["Gehalt"].map(parse_gehalt).sum()
    print(f"\n## Budget\nSumme Export {s_alle:,.0f} · läuft 30.06.2028 aus {s_ab:,.0f} · bleibt {s_alle - s_ab:,.0f}"
          f" · fixe Zugänge (Spannenmitte) {fix:,.0f} · Spielraum {a.budget - (s_alle - s_ab) - fix:,.0f}".replace(",", "."))
    print("\nQuellen: Kader-Export, Spalten Einsatzzeiten/Tatsächliche Einsatzzeiten/Gehalt/Minuten · "
          "Fehlt: Lohnanteil bei Leihen, echte Gehälter der Zugänge")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
