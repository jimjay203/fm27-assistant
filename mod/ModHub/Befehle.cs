// Befehle und Beschreibungen der Mods. Tasten aus Configs (Typ Key) werden zusätzlich live gelesen (Hub.cs);
// hier stehen Funktionstexte und fest verdrahtete Tasten, die sich nicht aus einer Config ergeben.
// Stand: DLL-Analyse 06.12.2026.

using System.Collections.Generic;
using UnityEngine.InputSystem;

namespace ModHub
{
    internal sealed class Befehl
    {
        public string Mod;      // Anzeigename
        public string Taste;    // Text, z. B. "F7" oder "Strg+M"
        public string Text;     // Funktion
        public Key? Einfach;    // gesetzt bei einfacher Taste (für Konfliktprüfung)
        public bool Fest;       // fest im Mod verdrahtet
    }

    internal static class Befehle
    {
        // GUID -> Kurzbeschreibung des Mods
        internal static readonly Dictionary<string, string> Beschreibung = new Dictionary<string, string>
        {
            ["colourblind.fm27.dugoutquiet"] = "Versteckt das Dugout-Popup während Highlights.",
            ["com.mustermannfm.mustermannexporter"] = "Exportiert Spieler-/Shortlist-Tabellen als CSV.",
            ["de.spielerbilder.facedrop"] = "Eigene Spielerbilder per Drop/Zwischenablage, automatisch freigestellt.",
            ["fm27.fanchantsmod"] = "Fangesänge, Einlaufhymne und Torlieder je Verein.",
            ["fm27assistant.gespraech"] = "Lob/Kritik-Knöpfe je Spielerzeile in der Kadertabelle.",
            ["fm27assistant.spiellogger"] = "Schreibt Spiele für die Analyse mit (BepInEx\\SpielLogger).",
            ["no.fm27.ambientcommentary"] = "Gesprochener Kommentar aus audio.dat.",
        };

        // Beschreibung je Config-Taste: "guid:Eintragsname" -> Funktion
        internal static readonly Dictionary<string, string> Taste = new Dictionary<string, string>
        {
            ["colourblind.fm27.dugoutquiet:ToggleKey"] = "Mod an/aus",
            ["colourblind.fm27.dugoutquiet:DumpKey"] = "UI-Elemente ins Log schreiben (Diagnose)",
            ["fm27assistant.gespraech:SpalteKey"] = "Gesprächs-Spalte ein/aus",
            ["fm27assistant.gespraech:StellungKey"] = "Stellung der Spalte wechseln",
            ["fm27assistant.spiellogger:StufeKey"] = "Stufe weiterschalten (0–4)",
            ["fm27assistant.spiellogger:RueckblickKey"] = "Stand bis jetzt schreiben (Halbzeit, Abpfiff)",
            ["fm27assistant.spiellogger:BildschirmKey"] = "Sichtbare Bildschirmtexte exportieren",
            ["fm27assistant.modhub:HubKey"] = "Diese Übersicht",
        };

        // Fest verdrahtet (keine Config)
        internal static readonly List<Befehl> Fest = new List<Befehl>
        {
            new Befehl { Mod = "MustermannExporter", Taste = "Strg+M", Text = "Tabelle als CSV exportieren (Documents\\…\\data exports)", Fest = true },
            new Befehl { Mod = "FaceDrop", Taste = "Strg+V", Text = "Bild aus Zwischenablage einfügen (Spieler unter der Maus)", Fest = true },
            new Befehl { Mod = "FaceDrop", Taste = "Strg+Entf", Text = "Eigenes Bild entfernen", Fest = true },
            new Befehl { Mod = "FaceDrop", Taste = "Strg+G", Text = "Google-Bildersuche zum Spieler", Fest = true },
            new Befehl { Mod = "FM27 Ambient Commentary", Taste = "F9", Text = "Lautstärke-/Kommentar-Menü öffnen (Esc schließt)", Einfach = Key.F9, Fest = true },
        };

        internal static readonly string[] StufenText =
        {
            "0  aus",
            "1  nur Zähler",
            "2  + Ereignisse, Spielerliste",
            "3  + Positionen",
            "4  + Ballspur (nach F2, im Stillstand)",
        };
    }
}
