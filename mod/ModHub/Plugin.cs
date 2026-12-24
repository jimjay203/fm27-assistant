// ModHub – F1-Übersicht aller Mods mit Befehlen und Einstellungen (BepInEx 6, IL2CPP).
//
// Zeigt je Mod Version, Tasten und Funktion; Tasten aus den Configs der anderen Mods werden live gelesen,
// fest verdrahtete Tasten stehen in Befehle.cs. Einstellbar: SpielLogger-Stufe, Gespräch-Optionen.
// Die anderen Mods bleiben unverändert: Werte werden über deren ConfigEntry gesetzt, Aktionen (Spalte ein/aus,
// Stellung) per Reflection auf deren eigene Methoden. Keine Harmony-Haken, kein Zugriff auf Spielzustand.
//
// Bedienung: F1 öffnet/schließt (Config HubKey), Esc schließt.
// Config:    BepInEx\config\fm27assistant.modhub.cfg
// Bauen:     dotnet build -c Release -p:Installieren=true

using System;
using BepInEx;
using BepInEx.Configuration;
using BepInEx.Logging;
using BepInEx.Unity.IL2CPP;
using UnityEngine;
using UnityEngine.InputSystem;

namespace ModHub
{
    [BepInPlugin(GUID, NAME, VERSION)]
    public class Plugin : BasePlugin
    {
        public const string GUID = "fm27assistant.modhub";
        public const string NAME = "ModHub";
        public const string VERSION = "0.1.0";

        internal static ManualLogSource L;
        internal static ConfigEntry<Key> HubKey;

        public override void Load()
        {
            L = Log;
            HubKey = Config.Bind("Allgemein", "HubKey", Key.F1, "Übersicht öffnen/schließen.");
            AddComponent<Tick>();
            L.LogInfo($"{NAME} {VERSION} geladen. {HubKey.Value} öffnet die Mod-Übersicht.");
        }
    }

    public class Tick : MonoBehaviour
    {
        public Tick(IntPtr ptr) : base(ptr) { }

        private void Update()
        {
            try
            {
                var kb = Keyboard.current;
                if (kb == null) return;
                var t = kb[Plugin.HubKey.Value];
                if (t != null && t.wasPressedThisFrame) Overlay.Umschalten();
                else if (Overlay.Offen && kb.escapeKey.wasPressedThisFrame) Overlay.Schliessen();
                Overlay.Update();
            }
            catch (Exception e) { Plugin.L.LogError($"[ModHub] Update: {e}"); }
        }
    }
}
