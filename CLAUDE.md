# FM27-Assistenz

Aktiver Save: saves/palermo/ – lies dort immer zuerst kontext.md und taktik.md.

## Regeln
- Spiel ist Football Manager 27. Wissen aus älteren FM-Versionen nur mit Kennzeichnung
  „(aus FMxx, für FM27 ungeprüft)“. Inhalte in wissen/ haben Vorrang vor Vorwissen.
- Keine Aussagen über versteckte Attribute oder CA/PA, die nicht in den Daten stehen.
- Zahlen nur aus db/fm27.sqlite bzw. scripts/ – rechnen, nicht schätzen.
- Fehlen Daten für eine fundierte Aussage: benennen, welche Ansicht/welcher Export fehlt.
- Entscheidungen, die Jimmy trifft, in saves/<save>/log.md mit In-Game-Datum festhalten,
  inkl. Messkriterium und Prüftermin.
- saves/<save>/taktik.md ist die gemeinsame Referenz für Rollen. Nur der Agent `taktik`
  ändert sie, und nur nach Zustimmung.

## Quellen je Thema (Pflicht bei Taktik, Entwicklung, Verpflichtungen)
Immer zuerst: `uv run python scripts/stand.py` (Datenstand, Live ja/nein, veraltete Quellen, offene log.md-Prüfungen),
dazu kontext.md, taktik.md, log.md. Live (FMMT-27) bevorzugen; sonst DB-Stand mit Snapshot-Datum nennen.
Per-90-Basis = Vorsaison + laufende Saison (Saisongrenze 01.07., je Saison und Quelle der letzte Snapshot;
Vorsaison-Gewicht w = max(0, 1 − Min. neu/1200), config/saison.yaml); Minuten wie ausgegeben nennen
(„2940 (VS, w=0,93) + 90“). Attribute, Marktwert, Gehalt, Vertrag, Verein: immer neuester Stand.

| Thema | Skripte / Daten | Wissen |
|---|---|---|
| Taktik | `spielanalyse.py` (Tore, Szenen, Team, Spieler, Halbzeit aus dem Mitschnitt, mit Grafiken), `gegenball.py [--seit DATUM] [--gegner NAME] [--reihen 4-2-3-1]` (alle Mitschnitte: Form ohne Ball, Reihenabstände, Anspiele zwischen den Linien, Herkunft der Gegenschüsse/Gegentore, Gegnertyp), `spielimport.py` (Mitschnitt → DB, Spielbericht aus F3), `team.py` (Team-KPIs, Vorher/Nachher), `spiel_erfassen.py` (nur ohne Mitschnitt: Screenshot-Werte → YAML → DB), `spiele.py --zeige NAME` (Einsätze: Position, Rolle, Minuten, Note, xG), `rollen.py --alle` (Rollen-Score der Slots), `planer.py`/Web-App (beste Elf), `formation.py` (gegnerbereinigte xG-Differenz je Formation; braucht Liga-Teamtabelle als CSV, `--import`), `diagnose.py` (Taktik- oder Personalproblem; Schwellen aus Video) | wissen/rollen.md, rollen-kpis.md, FM-Arena-Links in wissen/README.md |
| Entwicklung | `entwicklung.py [--zeige NAME]` / Kaderplaner „Entwicklung“ (Attribut-Verlauf aus Kader-Exporten + Live-Ständen, Per-90 je Zeitraum, Saisonvergleich, Noten), `rollen.py --detail NAME`, `benchmark.py --profil … --detail NAME`, `sellkeep.py`, `war.py` (Tore/Punkte über Replacement, nur Offensivbeitrag bzw. xGP; Faktoren aus Video), `spiele.py --zeige NAME`, Snapshot-Vergleich (analyst), Attribute aus „Stand holen“ (eigene exakt) | rollen-kpis.md, attribut-gewichte.md |
| Verpflichtung | `rollen.py --slot … --max-alter`, `value.py --rolle … --sort fv [--nur-moneyball]` (Kosten, Value-Score, xG-Delta, Fair Value), `benchmark.py` (Gegenprobe), Liga-Stufe (config/ligen.yaml), Budget (kontext.md), Kaufoptionen + Tendenz der Leihspieler (`saves/<save>/data/vermerke.yaml`, eingetragen im Kaderplan) | benchmarks-fm24/26.md |

Videoannahmen (Schwellen/Faktoren in config/war.yaml, diagnose.yaml, saison.yaml `tier_minuten`, Konzepte in wissen/quellen/konzepte-video/) gelten als „(aus Video, für FM27 ungeprüft)“.

Rangfolge der Bewertungen: Rollen-Fit = `rollen.py` (FM27-Anker, Rollenpaar mit/ohne Ball wie in taktik.md);
`benchmark.py` = Gegenprobe gegen absolute Maßstäbe (aus FM24, für FM27 ungeprüft); `value.py` (Rollen aus
config/rollen.yaml) nur für Kosten, Value-Score, xG-Delta, Fair Value. Fremde Attribute sind nur Spannen (lo–hi): aus
„Stand holen“ feste Stufen 1–5 / 6–10 / 11–15 / 16–20, aus Exporten Scouting-Spannen. Nie exakte Fremdwerte ermitteln,
speichern oder nennen. Einzige Ausnahme (Jimmy, 24.12.2026): Spieler, die Jimmy als „voll gescoutet“ markiert hat
(`saves/<save>/data/vermerke.yaml`, `scripts/vermerke.py`); Markierung nur durch Jimmy, versteckte Werte nie. Bei Stufen heißt „unsicher“ wenig: Schwelle 12 macht jede 11–15 unsicher.
Jede Antwort zu diesen Themen endet mit einer Zeile „Quellen: … · Fehlt/veraltet: …“.

## Spiele (SpielLogger)
Jimmy muss weder Tore beschreiben noch Spielberichte abfotografieren. Das BepInEx-Plugin `mod/SpielLogger`
(nur lesend) schreibt jedes Spiel mit.

| Jimmy sagt | Vorher im Spiel | Ablauf |
|---|---|---|
| „Halbzeit“ | F2 | `spielanalyse.py halbzeit` – nur Gespieltes, kurz, direkte Einschätzung |
| „Spiel ist durch“ | F2, auf dem Ergebnisbildschirm F3 | `spielimport.py`, dann `spielanalyse.py tore` / `szenen` / `team`; Entscheidungen in log.md |
| andere Ansicht festhalten (Taktik, Gegner, Statistik) | F3 | JSON in `BepInEx\SpielLogger\bildschirm\` lesen (`spielbericht.py` für Ergebnisbildschirme) |

Mod-Übersicht im Spiel: **F1** (`mod/ModHub`) zeigt alle Mods mit Tasten und stellt SpielLogger-Stufe und Gespräch-Optionen ein.
Belegt: F2/F3/F7 SpielLogger, F4/F5 Gespräch, F8/F11 Dugout Quiet, F9 Ambient Commentary; frei: F6, F10, F12.

Keine Rückfragen zu Szenen: direkt die eigene Einschätzung mit Zahlen geben. Szenen als Animation (GIF) unter
`saves/<save>/data/analyse/` verlinken. Ereigniszählungen sind eigene Ableitungen; bei Abweichungen gilt der
Spielbericht. Ereignisliste im Spiel ist vorausberechnet: nie `--alles` während eines laufenden Spiels.
Unbekannte Ereignisnamen in `config/spiel_ereignisse.yaml` ergänzen.

## Agents
- taktik: Taktik-Sparring, Spielanalyse, Gegnervorbereitung
- entwicklung: Trainingsfokus, Rollen-Fit, Spielzeit, Leihen
- scouting: Bedarf, Kandidatenbewertung, Transferempfehlung
- analyst: alle Berechnungen (Import, Per-90, Value-Scores, Team-KPIs)

## Technik
- Python ausschließlich über uv (`uv run python scripts/import.py --save <save>`, `uv run pytest`).
- Datenquelle: „Stand holen“ = `uv run python scripts/live.py --save <save>` bzw. Knopf im Kaderplaner (FM27 läuft;
  den Reader startet und beendet das Skript selbst). Ersetzt Kader- und Suche-Export: eigene Spieler als Snapshot
  `kader` (`live_kader_…`), Profis aus Ranking-Ligen + früher exportierte als `live` (`live_pool_…`, je Saison nur
  der neueste; einmal kurz vor Saisonende holen = Vorsaison-Basis). Setup und Kalibrierung: Kopf von
  `scripts/live.py`, `config/live_spalten.yaml`. Exporte bleiben Fallback und sind nötig für: Verletzungen,
  Ablöseforderung, Zufriedenheitstexte, Filter „Interesse“, angezeigten Marktwert (live weicht bis etwa ±35 % ab).
  Versteckte Werte (CA/PA, Persönlichkeit) werden nicht abgerufen.
- Kaderplaner (Web-App): `uv run python scripts/webapp.py --save <save>` → http://127.0.0.1:8700; Jimmy startet ihn per
  Doppelklick (`Kaderplaner starten.bat`, Desktop-Verknüpfung), nicht als Hintergrundprozess von Claude, der endet mit der Sitzung. Startet den
  FMMT-27-Reader mit, wenn er nicht läuft (`scripts/fmmt.py`, Ordner `--fmmt`/`FM27_FMMT`, abschaltbar mit
  `--kein-fmmt`); Quelle `auto`: live, wenn FM27 lesbar ist, sonst DB.
  Formationen in `config/formationen.yaml`, Logik in `scripts/planer.py` (Rollen-Score aus `scripts/rollen.py`).
  Spielerbilder: `face_<uid>.png` aus dem FM27-Faces-Ordner (`--faces`, sonst `FM27_FACES`, sonst Standardpfad).
- Kaderplaner V2: gleicher Server, http://127.0.0.1:8700/v2 (`web/v2/`, ohne Build; V1 bleibt unter `/`). Ablauf Lage → Befund →
  Entscheidung (log.md), dazu Entwicklung, Kaderplan (3 Saisons), Markt, Schattenkader (gemerkte Spieler in `vermerke.yaml`,
  Vorschläge nach Rollen-Score, `scripts/schatten.py`), Daten, Hilfe. Logik `scripts/lage.py`, Schwellen
  `config/lage.yaml` (eigene Annahmen). Spielplan, xG-Tabelle (F3) und Startelf/Gegentore (importierte Mitschnitte) leitet
  `scripts/spielstand.py --save <save> [--neu]` in die DB-Tabelle `ableitungen` ab (Knopf „Alles aktualisieren“).
  Farben aus dem Spiel, hell/dunkel nach Betriebssystem, Vereinsfarbe `farbe` in `saves/<save>/save.yaml`.
  Neue Kennzahl oder Schwelle: auch `web/v2/hilfe.js` anpassen.
- Taktiktafel (Kaderplaner-Button, Taste t): eigene Form gegen Gegner, Spielszenen aus Mitschnitten. Vorlagen,
  Blockhöhen und Schwellen in `config/taktiktafel.yaml` (eigene Annahmen); Logik `scripts/taktiktafel.py`,
  Quellen (F3: Taktikeditor, Spielansicht, Gegnerbericht; Mitschnitte) `scripts/taktik_quellen.py`.
  Auswertung ist Geometrie, nicht die FM-Engine.
- Spielergespräche: `uv run python scripts/gespraeche.py --save <save> [--live]` bzw. Kaderplaner-Button „Gespräche“
  (Lob/Kritik-Vorschläge aus Noten und Moral, Schwellen in `config/gespraeche.yaml`, erledigte Gespräche in
  `saves/<save>/data/gespraeche.yaml` mit Abklingzeit).
- Save-Auswahl: `--save <name>`, sonst Umgebungsvariable `FM27_SAVE`, sonst „Aktiver Save“ oben, sonst `werder`.
- Frauen/Männer: `saves/<save>/save.yaml` (`geschlecht: frauen`) wählt `config/ligen_frauen.yaml`, DB-Tabelle
  `league_ranking_frauen`, Anker `config/anker_fm27_frauen.yaml` (neu: `benchmark.py --profil torwart --anker-berechnen`)
  und filtert den Spielerpool. Bei Stationswechsel prüfen. Benchmarks (FM24/26) sind Männer-Maßstäbe.
- Such-Export > 10.000 Spieler (Exporter-Limit): in Teile splitten (`YYYY-MM-DD_suche.csv`, `…_suche_2.csv`,
  `…_suche_<x>.csv`, gleiches Datum, gleicher Ordner); `import.py` führt sie zu einem Snapshot zusammen
  (Duplikate per UID), `stand.py` zeigt die Teile und warnt am Limit.

## Stil
Knapp, Tabellen statt Fließtext, Empfehlung zuerst. Widersprechen, wenn etwas nicht schlüssig ist.
