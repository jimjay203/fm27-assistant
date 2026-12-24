// Overlay (UI Toolkit): Vollbild-Abdunklung mit Panel, hängt am UIDocument mit der höchsten Sortierung.
// Seiten: Übersicht | SpielLogger | Gespräch. Alles wird bei jeder Änderung neu aufgebaut (klein genug).

using System;
using System.Collections.Generic;
using System.Linq;
using Il2CppInterop.Runtime;
using UnityEngine;
using UnityEngine.UIElements;

namespace ModHub
{
    internal static class Overlay
    {
        private const string NAME = "modhub-overlay";
        private const string SPIEL = "fm27assistant.spiellogger";
        private const string GESPRAECH = "fm27assistant.gespraech";

        private static VisualElement s_wurzel, s_inhalt, s_tabs;
        private static int s_seite;
        private static bool s_offen;
        private static float s_naechsterCheck;
        private static readonly string[] Seiten = { "Übersicht", "SpielLogger", "Gespräch" };

        private static readonly Color Panel = new Color(0.09f, 0.10f, 0.14f, 0.97f);
        private static readonly Color Akzent = new Color(0.55f, 0.20f, 0.85f, 1f);
        private static readonly Color Knopf = new Color(0.20f, 0.22f, 0.30f, 1f);
        private static readonly Color Rot = new Color(1f, 0.45f, 0.45f, 1f);
        private static readonly Color Karte = new Color(0.13f, 0.15f, 0.20f, 1f);
        private static readonly Color Grau =new Color(0.7f, 0.72f, 0.78f, 1f);

        internal static bool Offen => s_offen;

        internal static void Umschalten() { if (s_offen) Schliessen(); else Oeffnen(); }

        internal static void Oeffnen()
        {
            var doc = Dokument();
            if (doc == null) { Plugin.L.LogWarning("[ModHub] Kein UIDocument gefunden."); return; }
            Entfernen();
            Bauen(doc);
            s_offen = true;
            Neu();
        }

        internal static void Schliessen()
        {
            s_offen = false;
            Entfernen();
        }

        // Hängt das Overlay um, wenn das Spiel das UIDocument wechselt (z. B. Spielstart); sonst ruhig
        internal static void Update()
        {
            if (!s_offen || Time.unscaledTime < s_naechsterCheck) return;
            s_naechsterCheck = Time.unscaledTime + 0.5f;
            if (s_wurzel != null && s_wurzel.panel != null) return;
            var doc = Dokument();
            if (doc == null) return;
            Bauen(doc);
            Neu();
        }

        private static VisualElement Dokument()
        {
            UIDocument best = null;
            foreach (var o in UnityEngine.Object.FindObjectsOfType(Il2CppType.Of<UIDocument>()))
            {
                var d = o.TryCast<UIDocument>();
                if (d?.rootVisualElement?.panel == null) continue;
                if (best == null || d.sortingOrder >= best.sortingOrder) best = d;
            }
            return best?.rootVisualElement;
        }

        private static void Entfernen()
        {
            try { s_wurzel?.RemoveFromHierarchy(); } catch { }
            s_wurzel = null;
        }

        private static void Bauen(VisualElement wurzel)
        {
            Entfernen();
            var voll = new VisualElement { name = NAME, pickingMode = PickingMode.Position };
            var s = voll.style;
            s.position = new StyleEnum<Position>(Position.Absolute);
            s.left = new StyleLength(0f); s.top = new StyleLength(0f);
            s.right = new StyleLength(0f); s.bottom = new StyleLength(0f);
            s.backgroundColor = new StyleColor(new Color(0f, 0f, 0f, 0.55f));
            s.alignItems = new StyleEnum<Align>(Align.Center);
            s.justifyContent = new StyleEnum<Justify>(Justify.Center);

            var panel = new VisualElement();
            var p = panel.style;
            p.width = new StyleLength(Math.Min(980f, Math.Max(640f, Screen.width * 0.5f)));
            p.height = new StyleLength(Screen.height * 0.82f);
            p.backgroundColor = new StyleColor(Panel);
            Rand(p, 8f);
            Abstand(p, 16f);
            p.flexDirection = new StyleEnum<FlexDirection>(FlexDirection.Column);

            var kopf = Zeile();
            kopf.Add(Text("MOD-ÜBERSICHT", 20, Color.white, true));
            var luecke = new VisualElement(); luecke.style.flexGrow = new StyleFloat(1f); kopf.Add(luecke);
            kopf.Add(Taste("Schließen", Schliessen, Knopf));
            panel.Add(kopf);

            s_tabs = Zeile();
            s_tabs.style.marginTop = new StyleLength(8f);
            panel.Add(s_tabs);

            var scroll = new ScrollView();
            scroll.verticalScrollerVisibility = ScrollerVisibility.Hidden;  // Mausrad scrollt weiter
            scroll.style.marginTop = new StyleLength(10f);
            scroll.style.flexShrink = new StyleFloat(1f);
            scroll.style.flexGrow = new StyleFloat(1f);
            s_inhalt = scroll;
            panel.Add(scroll);

            panel.Add(Text($"{Plugin.NAME} {Plugin.VERSION} · {Plugin.HubKey.Value} oder Esc schließt", 12, Grau, false));
            voll.Add(panel);
            wurzel.Add(voll);
            s_wurzel = voll;
        }

        // ---- Inhalt ----
        private static void Neu()
        {
            if (s_inhalt == null) return;
            try
            {
                s_tabs.Clear();
                for (int i = 0; i < Seiten.Length; i++)
                {
                    int k = i;
                    s_tabs.Add(Taste(Seiten[i], () => { s_seite = k; Neu(); }, i == s_seite ? Akzent : Knopf));
                }
                s_inhalt.Clear();
                if (s_seite == 0) Uebersicht();
                else if (s_seite == 1) SpielLogger();
                else Gespraech();
            }
            catch (Exception e) { Plugin.L.LogError($"[ModHub] Aufbau: {e}"); }
        }

        private static void Uebersicht()
        {
            var tasten = Hub.Tasten();
            var konflikte = Hub.Konflikte(tasten);
            var mods = Hub.Mods();
            var zeigen = new List<string>(mods.Select(m => m.Name));
            foreach (var b in Befehle.Fest) if (!zeigen.Contains(b.Mod)) zeigen.Add(b.Mod);
            foreach (var name in zeigen.OrderBy(n => n, StringComparer.OrdinalIgnoreCase))
            {
                var m = mods.FirstOrDefault(x => x.Name == name);
                if (m != null && m.Guid == Plugin.GUID) continue;
                var eigene = tasten.Where(b => b.Mod == name).ToList();

                var karte = new VisualElement();
                var ks = karte.style;
                ks.backgroundColor = new StyleColor(Karte);
                ks.marginBottom = new StyleLength(8f);
                ks.flexShrink = new StyleFloat(0f);
                Abstand(ks, 10f);
                Rand(ks, 6f);
                ks.borderLeftWidth = new StyleFloat(3f);
                ks.borderLeftColor = new StyleColor(eigene.Count == 0 ? Knopf : Akzent);

                var kopf = Zeile();
                kopf.Add(Text(name, 16, Color.white, true, false));
                if (m?.Version != null)
                {
                    var v = Text(m.Version, 12, Grau, false, false);
                    v.style.marginLeft = new StyleLength(8f);
                    kopf.Add(v);
                }
                var fill = new VisualElement(); fill.style.flexGrow = new StyleFloat(1f); kopf.Add(fill);
                if (eigene.Count == 0) kopf.Add(Text("keine Tasten", 12, Grau, false, false));
                karte.Add(kopf);

                if (m != null && Befehle.Beschreibung.TryGetValue(m.Guid, out var info))
                {
                    var d = Text(info, 12, Grau, false);
                    d.style.marginTop = new StyleLength(2f);
                    karte.Add(d);
                }
                foreach (var b in eigene)
                {
                    bool k = b.Einfach.HasValue && konflikte.Contains(b.Einfach.Value);
                    var z = Zeile();
                    z.style.marginTop = new StyleLength(6f);
                    var chip = Text(b.Taste, 13, Color.white, true, false);
                    var c = chip.style;
                    c.minWidth = new StyleLength(84f);
                    c.unityTextAlign = new StyleEnum<TextAnchor>(TextAnchor.MiddleCenter);
                    c.backgroundColor = new StyleColor(k ? new Color(0.55f, 0.15f, 0.15f, 1f) : Knopf);
                    c.paddingLeft = new StyleLength(8f); c.paddingRight = new StyleLength(8f);
                    c.paddingTop = new StyleLength(3f); c.paddingBottom = new StyleLength(3f);
                    c.marginRight = new StyleLength(12f);
                    Rand(c, 4f);
                    z.Add(chip);
                    var txt = Text(b.Text, 13, k ? Rot : Color.white, false);
                    txt.style.flexShrink = new StyleFloat(1f);
                    z.Add(txt);
                    if (b.Fest || k)
                    {
                        var f = Text(k ? "Konflikt" : "fest im Mod", 11, k ? Rot : Grau, false, false);
                        f.style.marginLeft = new StyleLength(10f);
                        z.Add(f);
                    }
                    karte.Add(z);
                }
                s_inhalt.Add(karte);
            }
        }

        private static void SpielLogger()
        {
            if (Hub.Mod(SPIEL) == null) { s_inhalt.Add(Text("SpielLogger ist nicht geladen.", 14, Rot, false)); return; }
            int stufe = Convert.ToInt32(Hub.Wert(SPIEL, "Allgemein", "Stufe") ?? 0);

            var k = NeueKarte("Mitschnitt-Stufe", "Jede Stufe enthält die vorigen. Höhere Stufen erzeugen größere Dateien.");
            for (int i = 0; i < Befehle.StufenText.Length; i++)
            {
                int w = i;
                bool aktiv = i == stufe;
                var z = Zeile();
                z.style.marginTop = new StyleLength(6f);
                z.style.backgroundColor = new StyleColor(aktiv ? Akzent : Knopf);
                Abstand(z.style, 8f);
                Rand(z.style, 4f);
                var nr = Text(i.ToString(), 15, Color.white, true, false);
                nr.style.width = new StyleLength(28f);
                z.Add(nr);
                z.Add(Text(Befehle.StufenText[i].Substring(1).Trim(), 13, Color.white, false));
                z.RegisterCallback<ClickEvent>(new Action<ClickEvent>(_ => { Hub.Setze(SPIEL, "Allgemein", "Stufe", w); Neu(); }));
                k.Add(z);
            }

            var t = NeueKarte("Tasten", null);
            foreach (var b in Hub.Tasten().Where(x => x.Mod == "SpielLogger")) TastenZeile(t, b);
        }

        private static readonly string[] Stellungen = { "nach Spieler", "ganz vorne", "ganz hinten" };

        private static void Gespraech()
        {
            if (Hub.Mod(GESPRAECH) == null) { s_inhalt.Add(Text("Gespräch-Mod ist nicht geladen.", 14, Rot, false)); return; }
            var a = NeueKarte("Gesprächs-Spalte", "Lob- und Kritik-Knöpfe in der Kadertabelle.");
            if (Hub.Eigenschaft(GESPRAECH, "GespraechMod.ZeilenMenue", "Bereit") == false)
            {
                var h = Text("Noch nicht gestartet: Die Knöpfe erscheinen erst, nachdem du einmal einen Spieler in der Kadertabelle rechtsgeklickt hast.", 12, Rot, false);
                h.style.marginTop = new StyleLength(6f);
                a.Add(h);
            }
            bool an = (bool)(Hub.Wert(GESPRAECH, "Allgemein", "Knoepfe") ?? false);
            Reihe(a, "Spalte", r => Segmente(r, new[] { "an", "aus" }, an ? 0 : 1, i =>
            {
                if ((i == 0) != an) Hub.Aufruf(GESPRAECH, "GespraechMod.ZeilenKnoepfe", "Umschalten");
            }));
            int st = Math.Abs(Convert.ToInt32(Hub.Wert(GESPRAECH, "Darstellung", "SpaltenStellung") ?? 0)) % 3;
            Reihe(a, "Stellung", r => Segmente(r, Stellungen, st, i =>
            {
                for (int n = 0; n < 3 && Math.Abs(Convert.ToInt32(Hub.Wert(GESPRAECH, "Darstellung", "SpaltenStellung") ?? 0)) % 3 != i; n++)
                    Hub.Aufruf(GESPRAECH, "GespraechMod.ZeilenKnoepfe", "StellungWechseln");
            }));

            var v = NeueKarte("Verhalten", null);
            Schalter(v, "Nicht angebotene Gespräche grau", "Allgemein", "VerfuegbarkeitPruefen");
            Schalter(v, "Im Spiel ausblenden", "Allgemein", "ImSpielAusblenden");

            var d = NeueKarte("Größe", "Gilt für neu aufgebaute Tabellen (Seite im Spiel wechseln).");
            Zahl(d, "Spaltenbreite (px)", "Darstellung", "SpaltenBreite", 10f, 60f, 400f);
            Zahl(d, "Knopfgröße (px)", "Darstellung", "KnopfGroesse", 2f, 10f, 40f);

            var t = NeueKarte("Tasten", null);
            foreach (var b in Hub.Tasten().Where(x => x.Mod == "Gespraech")) TastenZeile(t, b);
        }

        private static void Schalter(VisualElement karte, string name, string abschnitt, string key)
        {
            bool v = (bool)(Hub.Wert(GESPRAECH, abschnitt, key) ?? false);
            Reihe(karte, name, r => Segmente(r, new[] { "an", "aus" }, v ? 0 : 1, i => Hub.Setze(GESPRAECH, abschnitt, key, i == 0)));
        }

        private static void Zahl(VisualElement karte, string name, string abschnitt, string key, float schritt, float min, float max)
        {
            float v = Convert.ToSingle(Hub.Wert(GESPRAECH, abschnitt, key) ?? min);
            Reihe(karte, name, r =>
            {
                r.Add(Taste("−", () => { Hub.Setze(GESPRAECH, abschnitt, key, Math.Max(min, v - schritt)); Neu(); }, Knopf));
                var w = Text(v.ToString("0"), 14, Color.white, true, false);
                w.style.minWidth = new StyleLength(48f);
                w.style.unityTextAlign = new StyleEnum<TextAnchor>(TextAnchor.MiddleCenter);
                r.Add(w);
                r.Add(Taste("+", () => { Hub.Setze(GESPRAECH, abschnitt, key, Math.Min(max, v + schritt)); Neu(); }, Knopf));
            });
        }

        // ---- Karten-Bausteine ----
        private static VisualElement NeueKarte(string titel, string info)
        {
            var karte = new VisualElement();
            var ks = karte.style;
            ks.backgroundColor = new StyleColor(Karte);
            ks.marginBottom = new StyleLength(8f);
            ks.flexShrink = new StyleFloat(0f);
            Abstand(ks, 10f);
            Rand(ks, 6f);
            ks.borderLeftWidth = new StyleFloat(3f);
            ks.borderLeftColor = new StyleColor(Akzent);
            karte.Add(Text(titel, 16, Color.white, true, false));
            if (info != null)
            {
                var d = Text(info, 12, Grau, false);
                d.style.marginTop = new StyleLength(2f);
                karte.Add(d);
            }
            s_inhalt.Add(karte);
            return karte;
        }

        // Zeile: Name links, Bedienelemente rechts
        private static void Reihe(VisualElement karte, string name, Action<VisualElement> bedienung)
        {
            var z = Zeile();
            z.style.marginTop = new StyleLength(8f);
            var n = Text(name, 14, Color.white, false);
            n.style.flexGrow = new StyleFloat(1f);
            z.Add(n);
            var r = Zeile();
            z.Add(r);
            bedienung(r);
            karte.Add(z);
        }

        // Auswahl-Schalter: aktive Option in Akzentfarbe
        private static void Segmente(VisualElement ziel, string[] namen, int aktiv, Action<int> gewaehlt)
        {
            for (int i = 0; i < namen.Length; i++)
            {
                int w = i;
                ziel.Add(Taste(namen[i], () => { if (w != aktiv) gewaehlt(w); Neu(); }, i == aktiv ? Akzent : Knopf));
            }
        }

        private static void TastenZeile(VisualElement karte, Befehl b)
        {
            var z = Zeile();
            z.style.marginTop = new StyleLength(6f);
            var chip = Text(b.Taste, 13, Color.white, true, false);
            var c = chip.style;
            c.minWidth = new StyleLength(84f);
            c.unityTextAlign = new StyleEnum<TextAnchor>(TextAnchor.MiddleCenter);
            c.backgroundColor = new StyleColor(Knopf);
            c.paddingLeft = new StyleLength(8f); c.paddingRight = new StyleLength(8f);
            c.paddingTop = new StyleLength(3f); c.paddingBottom = new StyleLength(3f);
            c.marginRight = new StyleLength(12f);
            Rand(c, 4f);
            z.Add(chip);
            var t = Text(b.Text, 13, Color.white, false);
            t.style.flexShrink = new StyleFloat(1f);
            z.Add(t);
            karte.Add(z);
        }

        // ---- Bausteine ----
        private static void Style(this VisualElement e, float marginTop) => e.style.marginTop = new StyleLength(marginTop);

        private static VisualElement Zeile()
        {
            var e = new VisualElement();
            e.style.flexDirection = new StyleEnum<FlexDirection>(FlexDirection.Row);
            e.style.alignItems = new StyleEnum<Align>(Align.Center);
            e.style.flexShrink = new StyleFloat(0f);
            return e;
        }

        // umbrechen=false: Kurztexte (Namen, Tasten) bleiben einzeilig und schrumpfen nicht
        private static Label Text(string t, float groesse, Color farbe, bool fett, bool umbrechen = true)
        {
            var l = new Label { text = t };
            l.style.fontSize = new StyleLength(groesse);
            l.style.color = new StyleColor(farbe);
            l.style.whiteSpace = new StyleEnum<WhiteSpace>(umbrechen ? WhiteSpace.Normal : WhiteSpace.NoWrap);
            if (!umbrechen) l.style.flexShrink = new StyleFloat(0f);
            if (fett) l.style.unityFontStyleAndWeight = new StyleEnum<FontStyle>(FontStyle.Bold);
            return l;
        }

        private static Button Taste(string t, Action klick, Color farbe)
        {
            var b = new Button { text = t };
            var s = b.style;
            s.color = new StyleColor(Color.white);
            s.backgroundColor = new StyleColor(farbe);
            s.fontSize = new StyleLength(13f);
            s.marginLeft = new StyleLength(2f); s.marginRight = new StyleLength(2f);
            s.paddingLeft = new StyleLength(10f); s.paddingRight = new StyleLength(10f);
            s.paddingTop = new StyleLength(4f); s.paddingBottom = new StyleLength(4f);
            Rand(s, 4f);
            Action a = () => { try { klick(); } catch (Exception e) { Plugin.L.LogError($"[ModHub] Klick: {e}"); } };
            b.add_clicked(a);
            return b;
        }

        private static void Rand(IStyle s, float r)
        {
            s.borderTopLeftRadius = new StyleLength(r); s.borderTopRightRadius = new StyleLength(r);
            s.borderBottomLeftRadius = new StyleLength(r); s.borderBottomRightRadius = new StyleLength(r);
        }

        private static void Abstand(IStyle s, float a)
        {
            s.paddingLeft = new StyleLength(a); s.paddingRight = new StyleLength(a);
            s.paddingTop = new StyleLength(a); s.paddingBottom = new StyleLength(a);
        }
    }
}
