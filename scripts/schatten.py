"""Schattenkader (Kaderplaner V2): gemerkte fremde Spieler je Platz der Formation und Vorschläge nach Statistik.

Gemerkt wird in saves/<save>/data/vermerke.yaml (vermerke.py). Rangfolge der Vorschläge: Rollen-Score (rollen.py), also
Per-90-Statistiken gegen den Vergleichspool mit Liga-Gewicht. Attribute filtern nicht, sie stehen nur dabei.
"""

from __future__ import annotations

from dataclasses import replace

import lage
import pandas as pd
import planer
import spielerprofil

FELDER = ("uid", "name", "club", "league", "position", "age", "value", "wage", "contract_end", "minuten_text", "paar_gew", "key")
STUFEN_RANG = {"wunsch": 0, "alternative": 1, "beobachten": 2}


def statistiken(ctx, slot: dict, uids: list[str], stamm: str | None, cfg: dict) -> dict[str, dict]:
    """{uid: {"staerken": [...], "schwaeche": ... | None}}: Rollen-Statistiken mit Perzentil, daneben der Stammspieler."""
    df = ctx.df.assign(uid=ctx.df["uid"].astype(str)).drop_duplicates("uid").set_index("uid", drop=False)
    da = [u for u in dict.fromkeys([*uids, *([stamm] if stamm else [])]) if u in df.index]
    if not da:
        return {}
    sub = df.loc[da].reset_index(drop=True)
    chart = spielerprofil.chart_daten(ctx, sub, spielerprofil.score_aufschluesselung(ctx, sub, {"mit": slot["mit"], "ohne": slot["ohne"]}))
    si = da.index(stamm) if stamm in da else None
    out = {}
    for i, u in enumerate(da):
        zeilen = sorted(
            ({"label": c["label"], "baustein": c["baustein"], "wert": c["wert"][i], "perzentil": c["perzentil"][i],
              "stamm_wert": c["wert"][si] if si is not None else None, "stamm_perzentil": c["perzentil"][si] if si is not None else None}
             for c in chart if c["perzentil"][i] is not None), key=lambda z: -z["perzentil"])  # fmt: skip
        out[u] = auswahl(zeilen, cfg)
    return out


def auswahl(zeilen: list[dict], cfg: dict) -> dict:
    """Die besten Statistiken, je Baustein höchstens eine, und die schwächste, wenn sie deutlich abfällt."""
    staerken, bausteine = [], set()
    for z in zeilen:
        if z["baustein"] not in bausteine and len(staerken) < cfg["statistiken"] and z["perzentil"] >= cfg["staerke_ab"]:
            staerken.append(z)
            bausteine.add(z["baustein"])
    letzte = zeilen[-1] if zeilen else None
    return {"staerken": staerken, "schwaeche": letzte if letzte and letzte["perzentil"] < cfg["schwaeche_unter"] else None}


def _suche(ctx, slot: dict, df: pd.DataFrame, **k) -> dict:
    # Die Anker des Vergleichspools stehen im Kontext; ein kleinerer df ändert die Scores nicht (wie lage.daten)
    return planer.suche(replace(ctx, df=df), slot["mit"], slot["ohne"], planer.Suche(**k))


def vorschlaege(ctx, slot: dict, stamm: str | None, gemerkt: set[str], cfg: dict, heute: str, *, max_alter=None,
                max_wert_mio=None, min_minuten=900, auslaufend=False) -> dict:  # fmt: skip
    """Beste fremde Spieler nach Rollen-Score, die laut Position genau diesen Platz spielen und nicht gemerkt sind."""
    df = ctx.df
    passt = {p: lage.passt_position(slot, p) for p in df["position"].dropna().unique()}
    ok = df["position"].map(lambda p: passt.get(p, False)).astype(bool) & ~df["uid"].astype(str).isin(gemerkt)
    if auslaufend:
        ende = f"{int(lage.spielstand.saisonbeginn(heute)[:4]) + 1}-07-01"
        ok &= df["contract_end"].map(lambda d: isinstance(d, str) and heute <= d <= ende).astype(bool)
    r = _suche(ctx, slot, df[ok], eigene=False, limit=cfg["vorschlaege"], min_minuten=min_minuten, max_alter=max_alter,
               max_wert_mio=max_wert_mio)  # fmt: skip
    st = statistiken(ctx, slot, [z["uid"] for z in r["treffer"]], stamm, cfg)
    return {"n_treffer": r["n_treffer"],
            "spieler": [{**{k: z.get(k) for k in FELDER}, **st.get(z["uid"], {})} for z in r["treffer"]]}  # fmt: skip


def gemerkte(ctx, slots: dict[str, dict], merkliste: dict[str, dict], staemme: dict[str, str | None], cfg: dict) -> dict:
    """Alle gemerkten Spieler je Platz, auch ohne Score (mit `hinweis`); Plätze außerhalb der Formation: `ohne_platz`."""
    df = ctx.df
    ids = df["uid"].astype(str)
    out: dict[str, list] = {sn: [] for sn in slots}
    ohne_platz = []
    for sn in {e.get("slot") for e in merkliste.values()}:
        hier = {u: e for u, e in merkliste.items() if e.get("slot") == sn}
        slot = slots.get(sn)
        teil = df[ids.isin(hier)]
        bewertet, st = {}, {}
        if slot and len(teil):
            bewertet = {z["uid"]: z for z in _suche(ctx, slot, teil, min_minuten=cfg["min_minuten_gemerkt"], limit=999)["treffer"]}
            st = statistiken(ctx, slot, list(bewertet), staemme.get(sn), cfg)
        zeilen = []
        for u, e in hier.items():
            roh = teil[teil["uid"].astype(str) == u]
            r = roh.iloc[0].to_dict() if len(roh) else {}
            z = {k: lage._w(r.get(k)) for k in FELDER} | {k: v for k, v in bewertet.get(u, {}).items() if k in FELDER}
            hinweis = None
            if not r:
                hinweis = "Nicht im aktuellen Stand"
            elif lage._w(r.get("eigen")):
                hinweis = "Gehört inzwischen zu euch"
            elif slot and u not in bewertet:
                hinweis = ("Position passt nicht zu diesem Platz" if not lage.passt_position(slot, z["position"])
                           else f"Kein Score: unter {cfg['min_minuten_gemerkt']} Minuten oder zu wenige Statistiken")  # fmt: skip
            zeilen.append({**z, **st.get(u, {"staerken": [], "schwaeche": None}), "uid": u, "name": z["name"] or e.get("name"),
                           "slot": sn, "stufe": e.get("stufe") or "beobachten", "notiz": e.get("notiz") or "",
                           "seit": e.get("datum"), "hinweis": hinweis})  # fmt: skip
        zeilen.sort(key=lambda z: (STUFEN_RANG.get(z["stufe"], 9), -(z["paar_gew"] or -1)))
        if slot:
            out[sn] = zeilen
        else:
            ohne_platz += zeilen
    return {"slots": out, "ohne_platz": ohne_platz}
