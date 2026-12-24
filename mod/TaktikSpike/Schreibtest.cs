// Schreibtest (ändert die Taktik!): Pfeil-Button der Teamanweisungs-Kachel unter der Maus auslösen.
//   F6        = rechter Pfeil (nächste Stufe)
//   Shift+F6  = linker Pfeil (vorige Stufe) – zum Zurückschalten   (Strg+F10 kam im Spiel ohne Strg an)
// Ausgelöst wird über SIButton.SimulateButtonClick, den Klickweg des Spiels. Nur innerhalb einer Kachel
// "TeamInstructionTile"; sonst passiert nichts. Vorher/Nachher (Wertname, Stufe, Icon-Klasse) stehen im Log,
// das Nachher wird einige Frames später gelesen, weil die Datenbindung verzögert aktualisiert.

using System;
using SI.Bindable;
using UnityEngine;
using UnityEngine.InputSystem;
using UnityEngine.UIElements;

namespace TaktikSpike
{
    internal static class Schreibtest
    {
        private const string KACHEL = "TeamInstructionTile";
        private static VisualElement s_kachel;
        private static int s_nachherFrame = -1;
        private static string s_vorher;

        internal static void Ausloesen(bool rechts)
        {
            VisualElement kachel = null;
            foreach (var e in Baum.ElementeUnterMaus())
            {
                for (var v = e; v != null; v = v.parent)
                    if (v.name == KACHEL) { kachel = v; break; }
                if (kachel != null) break;
            }
            if (kachel == null)
            {
                Plugin.L.LogWarning("Schreibtest: keine Teamanweisungs-Kachel unter der Maus, nichts ausgelöst.");
                return;
            }
            var name = rechts ? "rightarrowbutton" : "leftarrowbutton";
            var knopf = Suche(kachel, name)?.TryCast<SIButton>();
            if (knopf == null)
            {
                Plugin.L.LogWarning($"Schreibtest: '{name}' in der Kachel nicht gefunden.");
                return;
            }
            s_vorher = Zustand(kachel);
            Plugin.L.LogInfo($"Schreibtest: vorher {s_vorher} | löse {name} aus (enabled={knopf.enabledInHierarchy})");
            knopf.SimulateButtonClick();
            s_kachel = kachel;
            s_nachherFrame = Time.frameCount + 20;
        }

        // Jeden Frame aufrufen: Nachher-Zustand nach kurzer Verzögerung protokollieren
        internal static void Update()
        {
            if (s_nachherFrame < 0 || Time.frameCount < s_nachherFrame) return;
            s_nachherFrame = -1;
            var nachher = s_kachel?.panel == null ? "(Kachel nicht mehr im Baum – neu aufgebaut)" : Zustand(s_kachel);
            Plugin.L.LogInfo($"Schreibtest: nachher {nachher} | {(nachher == s_vorher ? "UNVERÄNDERT" : "geändert")}");
            s_kachel = null;
        }

        private static string Zustand(VisualElement kachel)
        {
            var titel = Suche(kachel, "title-text")?.TryCast<TextElement>()?.text;
            var wert = Suche(kachel, "name")?.TryCast<TextElement>()?.text;
            string icon = null;
            var ie = Suche(kachel, "Icon");
            if (ie?.classList != null)
                for (int i = 0; i < ie.classList.Count; i++)
                    if (ie.classList[i].StartsWith("tactic_icons-")) icon = ie.classList[i];
            int stufe = -1, stufen = 0;
            var st = Suche(kachel, "selectedoptionstepper");
            if (st != null)
            {
                stufen = st.childCount;
                for (int i = 0; i < st.childCount; i++)
                    if (st[i].ClassListContains("stepper-step--selected")) stufe = i + 1;
            }
            return $"{titel} = {wert} (Stufe {stufe}/{stufen}, {icon})";
        }

        private static VisualElement Suche(VisualElement e, string name, int tiefe = 0)
        {
            if (e == null || tiefe > 40) return null;
            if (e.name == name) return e;
            for (int i = 0; i < e.childCount; i++)
            {
                var r = Suche(e[i], name, tiefe + 1);
                if (r != null) return r;
            }
            return null;
        }
    }
}
