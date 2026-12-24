# ModHub

F1-Übersicht im Spiel: alle geladenen Mods mit Version, Tasten und Funktion; Einstellungen für SpielLogger und Gespräch.

| Taste | Wirkung |
|---|---|
| F1 (Config `HubKey`) | Übersicht öffnen/schließen |
| Esc | schließen |

Seiten: **Übersicht** (Tasten, Konflikte rot) · **SpielLogger** (Stufe 0–4 setzen) · **Gespräch** (Spalte, Stellung, Verfügbarkeit, Im Spiel ausblenden, Breite, Knopfgröße).

- Tasten mit Config-Eintrag werden live aus den Configs aller Mods gelesen. Fest verdrahtete Tasten (Strg+M, FaceDrop, F9) stehen in `Befehle.cs` und müssen bei Mod-Änderungen dort nachgezogen werden.
- Die anderen Mods bleiben unverändert: Werte per `ConfigEntry`, Spalte/Stellung per Reflection auf `GespraechMod.ZeilenKnoepfe`.
- Breite/Knopfgröße der Gespräch-Spalte gelten erst für neu aufgebaute Tabellen.
- Keine Harmony-Haken.

Bauen: `dotnet build -c Release -p:Installieren=true` (wirkt nach Neustart von FM27). Config: `BepInEx\config\fm27assistant.modhub.cfg`.
