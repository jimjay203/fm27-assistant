// TaktikSpike – liest den Elementbaum von FM27-Ansichten (Ziel: Taktik › Teamanweisungen), BepInEx 6, IL2CPP.
//
// Nur lesend, KEINE Harmony-Haken, keine Methodenaufrufe auf Spielobjekten außer UI-Toolkit-Lesezugriffen.
// Stufe 1 (Standard): keine Reflection. Ab Stufe 2 Felder von FM/SI-Klassen per IL2CPP-Reflection (keine Zeiger/Structs).
// v0.1 las alle Felder der Unity-Basisklassen und brachte FM27 zum Absturz – nie wieder ungefiltert lesen.
//
// F10        = Element unter der Maus: Vorfahrenkette + Teilbaum eines Vorfahren (Config "TeilbaumEbene")
// Shift+F10  = ganzer Baum aller UIDocuments
// F6         = Schreibtest: Teamanweisung unter der Maus eine Stufe weiter (Shift+F6 zurück), Schreibtest.cs
// Ausgabe:     BepInEx\TaktikSpike\<zeit>_{maus|alles}.json   Config: BepInEx\config\fm27assistant.taktikspike.cfg
// Bauen:       dotnet build -c Release -p:Installieren=true

using System;
using System.IO;
using BepInEx;
using BepInEx.Configuration;
using BepInEx.Logging;
using BepInEx.Unity.IL2CPP;
using UnityEngine;
using UnityEngine.InputSystem;

namespace TaktikSpike
{
    [BepInPlugin(GUID, NAME, VERSION)]
    public class Plugin : BasePlugin
    {
        public const string GUID = "fm27assistant.taktikspike";
        public const string NAME = "TaktikSpike";
        public const string VERSION = "0.3.1";

        internal static ManualLogSource L;
        internal static ConfigEntry<string> Ordner;
        internal static ConfigEntry<Key> DumpKey;
        internal static ConfigEntry<int> TeilbaumEbene;
        internal static ConfigEntry<int> FeldTiefe;
        internal static ConfigEntry<int> Stufe;
        internal static ConfigEntry<bool> Schreibtest;
        internal static ConfigEntry<Key> SchreibKey;

        public override void Load()
        {
            L = Log;
            Ordner = Config.Bind("Allgemein", "Ordner", Path.Combine(Paths.BepInExRootPath, "TaktikSpike"), "Ausgabeordner.");
            DumpKey = Config.Bind("Allgemein", "DumpKey", Key.F10, "Taste: Baum unter der Maus (mit Shift: ganzer Baum).");
            TeilbaumEbene = Config.Bind("Allgemein", "TeilbaumEbene", 4,
                "Teilbaum ab dem n-ten Vorfahren des Elements unter der Maus ausgeben (0 = Element selbst).");
            FeldTiefe = Config.Bind("Allgemein", "FeldTiefe", 2,
                "Wie tief Felder von FM-Objekten verfolgt werden (0 = keine Felder).");
            Stufe = Config.Bind("Allgemein", "Stufe", 1,
                "1 = nur Baum (Typ, Name, Klassen, Text, Lage), keine Reflection. 2 = + Felder von FM/SI-Klassen " +
                "(nur Referenzen, Zahlen, Enums, Texte). 3 = + Delegates (Klick-Handler).");
            Schreibtest = Config.Bind("Allgemein", "Schreibtest", true,
                "SchreibKey / Shift+SchreibKey schalten die Teamanweisung unter der Maus eine Stufe weiter/zurück (ändert die Taktik).");
            SchreibKey = Config.Bind("Allgemein", "SchreibKey", Key.F6,
                "Taste für den Schreibtest (Strg wurde im Spiel nicht erkannt, daher eigene Taste).");
            AddComponent<Tick>();
            L.LogInfo($"{NAME} {VERSION} geladen, Stufe {Stufe.Value}. {DumpKey.Value} = Baum unter der Maus, Shift+{DumpKey.Value} = ganzer Baum, {SchreibKey.Value}/Shift+{SchreibKey.Value} = Schreibtest.");
        }
    }

    public class Tick : MonoBehaviour
    {
        public Tick(IntPtr ptr) : base(ptr) { }

        private void Update()
        {
            try
            {
                Schreibtest.Update();
                var kb = Keyboard.current;
                if (kb == null) return;
                bool shift = kb.leftShiftKey.isPressed || kb.rightShiftKey.isPressed;
                var s = kb[Plugin.SchreibKey.Value];
                if (s != null && s.wasPressedThisFrame)
                {
                    if (Plugin.Schreibtest.Value) Schreibtest.Ausloesen(rechts: !shift);
                    else Plugin.L.LogInfo("Schreibtest ist in der Config aus.");
                }
                var t = kb[Plugin.DumpKey.Value];
                if (t == null || !t.wasPressedThisFrame) return;
                if (shift) Baum.Alles(); else Baum.UnterMaus();
            }
            catch (Exception e) { Plugin.L.LogError($"Dump: {e}"); }
        }
    }
}
