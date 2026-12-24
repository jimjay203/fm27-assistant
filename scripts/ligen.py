"""Liga-Zuordnung: Live-Name (Division im FMMT-Reader) -> Eintrag der Ansehen-Rangliste, Stufe und Gewicht.

Daten: config/ligen.yaml (`ranking` aus der Spiel-Ansicht, `alias` + `alias_regeln` für die Live-Namen,
`stufen_gewichte`). Ligen ohne Alias haben keine Stufe: `stufe()` und `gewicht()` liefern dann None.
"""

from __future__ import annotations

import math
import re
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import common

MIT_LAND = re.compile(r"^(.*) \(([^()]+)\)$")


def _minuten(x) -> float:
    try:
        v = float(x)
    except (TypeError, ValueError):
        return 0.0
    return 0.0 if math.isnan(v) else v


def mit_land(df):
    """Exporte: 'Liga (Land)' aus league + club_country, damit gleichnamige Ligen eindeutig aufgelöst werden.

    'Bundesliga' heißt die Liga in Deutschland und Österreich; erst das Land des Vereins trennt sie (wie der
    league_ranking-Join in per90.load_wide). Ohne Land bleibt der Name unverändert."""
    if "club_country" not in df or "league" not in df:
        return df.get("league")
    ok = df["league"].notna() & df["club_country"].notna()
    out = df["league"].copy()
    out[ok] = df.loc[ok, "league"].astype(str) + " (" + df.loc[ok, "club_country"].astype(str) + ")"
    return out


def datei(save: str | None) -> str:
    return "ligen_frauen.yaml" if common.geschlecht(save) == "frauen" else "ligen.yaml"


def nur_save_geschlecht(df, conn, save: str, uid: str = "uid", config_dir: Path | None = None):
    """Frauen-Saves: nur Spielerinnen behalten (der Live-Reader liefert beide Spielbetriebe und kein Geschlecht).

    Behalten wird, wer eigen ist, in einem Export des Saves steht (auch ohne Verein) oder in einer Frauenliga
    spielt. Vereinslose ohne Export lassen sich nicht zuordnen und fallen heraus. Männer-Saves: unverändert."""
    if common.geschlecht(save) != "frauen" or df.empty:
        return df
    bekannt = {
        str(r[0])
        for r in conn.execute(
            "SELECT p.player_uid FROM players p JOIN snapshots s ON s.id = p.snapshot_id "
            "WHERE s.save = ? AND s.view_type != 'live' "
            "UNION SELECT i.player_uid FROM player_info i JOIN snapshots s ON s.id = i.snapshot_id "
            "WHERE s.save = ? AND i.field = 'eigen'",
            (save, save),
        )
    }
    lg = Ligen.laden(config_dir, save)
    frau = {d: lg.ist_frauenliga(d) for d in df["league"].dropna().unique()}
    keep = df[uid].astype(str).isin(bekannt) | df["league"].map(lambda d: frau.get(d, False)).astype(bool)
    if "own" in df:
        keep |= df["own"].fillna(False).astype(bool)
    out = df[keep].reset_index(drop=True)
    out.attrs = dict(df.attrs)
    return out


class Ligen:
    def __init__(self, cfg: dict):
        self.ranking = {
            (e["liga"], e["land"]): {**e, "rang": i}
            for i, e in enumerate(cfg.get("ranking") or [], 1)
        }
        self.stufen = list(
            dict.fromkeys(e["ansehen"] for e in cfg.get("ranking") or [])
        )  # beste zuerst
        self.alias = {
            str(k).casefold(): (v["liga"], v["land"]) for k, v in (cfg.get("alias") or {}).items()
        }
        self.regeln = [
            (re.compile(r["muster"], re.IGNORECASE), (r["liga"], r["land"]))
            for r in cfg.get("alias_regeln") or []
        ]
        self.gewichte = cfg.get("stufen_gewichte") or {}
        self.standard = cfg.get("gewichtung_standard", "standard")
        self.frauen_muster = [re.compile(m, re.IGNORECASE) for m in cfg.get("frauen_muster") or []]
        self._cache: dict[str, dict | None] = {}

    @classmethod
    def laden(cls, config_dir: Path | None = None, save: str | None = None) -> Ligen:
        """Ranking passend zum Save (common.geschlecht); ohne `save` das Männer-Ranking."""
        return cls(common.load_yaml(datei(save), config_dir))

    def ist_frauenliga(self, division) -> bool:
        """Nur mit config/ligen_frauen.yaml sinnvoll: Division im Frauen-Ranking oder per `frauen_muster` erkannt."""
        if not isinstance(division, str) or not division:
            return False
        return self.aufloesen(division) is not None or any(rx.search(division) for rx in self.frauen_muster)

    def aufloesen(self, division) -> dict | None:
        """Ranking-Eintrag (liga, land, ansehen, pos, rang) zur Live-Division oder zu 'Liga (Land)', sonst None."""
        if not isinstance(division, str) or not division:
            return None
        if division in self._cache:
            return self._cache[division]
        m = MIT_LAND.match(division)
        key = (m[1], m[2]) if m and (m[1], m[2]) in self.ranking else None
        if key is None:
            key = self._alias(division)
        if key is None and m:
            # Live-Name mit Land des Vereins, z. B. 'ADMIRAL Bundesliga (Österreich)': Alias des Namens ohne Land;
            # widerspricht das Land dem Alias, gilt dieselbe Liga im genannten Land (falls im Ranking), sonst keine.
            key = self._alias(m[1])
            if key and key[1] != m[2]:
                key = (key[0], m[2]) if (key[0], m[2]) in self.ranking else None
        entry = self.ranking.get(key) if key else None
        self._cache[division] = entry
        return entry

    def _alias(self, name: str) -> tuple[str, str] | None:
        key = self.alias.get(name.casefold())
        if key is None:
            key = next((k for rx, k in self.regeln if rx.search(name)), None)
        return key

    def stufe(self, division) -> str | None:
        e = self.aufloesen(division)
        return e["ansehen"] if e else None

    def gewicht(self, division, schema: str | None = None) -> float | None:
        """Faktor der Stufe im gewählten Schema (None = keine Stufe bekannt)."""
        st = self.stufe(division)
        if st is None:
            return None
        return (self.gewichte.get(schema or self.standard) or {}).get(st)

    def gewicht_saisons(self, league, schema=None, league_vs=None, min_neu=None, min_vs_w=None):
        """Liga-Gewicht je Saison (Saisonbasis, per90.kombinieren): Mittel der Gewichte der Liga der laufenden
        Saison und der Vorsaison, gewichtet mit den Minuten (Vorsaison x w). Ohne Vorsaison = gewicht()."""
        g = self.gewicht(league, schema)
        mv = _minuten(min_vs_w)
        if mv <= 0:
            return g
        teile = [(x, m) for x, m in ((g, _minuten(min_neu)), (self.gewicht(league_vs, schema), mv))
                 if x is not None and m > 0]  # fmt: skip
        if not teile:
            return g
        return sum(x * m for x, m in teile) / sum(m for _, m in teile)

    def gewicht_spalte(self, df, schema=None):
        """gewicht_saisons() je Zeile eines DataFrames (ohne Saisonspalten: gewicht() der Liga)."""
        if "min_vs_w" not in df or "league_vs" not in df:
            return df["league"].map(lambda d: self.gewicht(d, schema))
        werte = [
            self.gewicht_saisons(lg, schema, lv, mn, mv)
            for lg, lv, mn, mv in zip(df["league"], df["league_vs"], df["min_neu"], df["min_vs_w"], strict=True)
        ]  # fmt: skip
        return pd.Series([np.nan if x is None else x for x in werte], index=df.index, dtype=float)

    def min_minuten(self, division, winter: bool = False, cfg: dict | None = None) -> int | None:
        """Mindestminuten der Liga-Stufe (config/saison.yaml: tier_minuten); None = Stufe unbekannt."""
        st = self.stufe(division)
        tm = ((cfg or common.load_yaml("saison.yaml")).get("tier_minuten") or {}).get("stufen") or {}
        e = tm.get(st) if st else None
        return None if not e else int(e["winter" if winter else "saison"])

    def schemata(self) -> list[str]:
        return list(self.gewichte)

    def stufe_index(self, stufe: str) -> int:
        """0 = beste Stufe. Wirft ValueError bei unbekannter Stufe."""
        return self.stufen.index(stufe)
