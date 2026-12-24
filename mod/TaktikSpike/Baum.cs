// Elementbaum-Dump: UI-Toolkit-Elemente mit Typ, Name, Klassen, Text, Lage und – für FM-Klassen – ihren Feldern.
// Nur lesend. Felder per IL2CPP-Reflection (FieldInfo.GetValue), Delegates mit Zielmethode und Zieltyp.

using System;
using System.Collections.Generic;
using System.IO;
using System.Text.Encodings.Web;
using System.Text.Json;
using Il2CppInterop.Runtime;
using UnityEngine;
using UnityEngine.InputSystem;
using UnityEngine.UIElements;
using BF = Il2CppSystem.Reflection.BindingFlags;

namespace TaktikSpike
{
    internal static class Baum
    {
        private const int MaxTiefe = 150, MaxElemente = 60000, MaxFelder = 120, MaxKette = 20;
        private static readonly JsonSerializerOptions Json = new()
        {
            WriteIndented = true, Encoder = JavaScriptEncoder.UnsafeRelaxedJsonEscaping, MaxDepth = 1024,
        };

        private static int s_elemente, s_fehler;

        // ---------- Einstiegspunkte ----------

        internal static void UnterMaus()
        {
            Zuruecksetzen();
            Schritt($"F10, Stufe {Plugin.Stufe.Value}");
            var treffer = new List<object>();
            var gesehen = new HashSet<IntPtr>();
            var maus = Mouse.current?.position.ReadValue() ?? Vector2.zero;
            foreach (var wurzel in Wurzeln())
            {
                var panel = wurzel.panel;
                if (panel == null || !gesehen.Add(panel.Pointer)) continue;
                VisualElement e;
                try
                {
                    var punkt = RuntimePanelUtils.ScreenToPanel(panel, new Vector2(maus.x, Screen.height - maus.y));
                    Schritt("Pick");
                    e = panel.Pick(punkt);
                }
                catch (Exception ex) { Fehler("Pick", ex); continue; }
                if (e == null) continue;

                var kette = new List<object>();
                VisualElement start = e;
                int ebene = 0;
                for (var v = e; v != null && ebene < MaxKette; v = v.parent, ebene++)
                {
                    Schritt($"Kette {ebene}");
                    kette.Add(Element(v, mitKindern: false, tiefe: 0, volleFelder: false));
                    if (ebene == Plugin.TeilbaumEbene.Value) start = v;
                }
                Schritt("Teilbaum");
                treffer.Add(new Dictionary<string, object>
                {
                    ["panel"] = Typ(wurzel),
                    ["kette"] = kette,
                    ["teilbaumAb"] = Plugin.TeilbaumEbene.Value,
                    ["teilbaum"] = Element(start, mitKindern: true, tiefe: 0, volleFelder: false),
                });
            }
            Schreiben("maus", new Dictionary<string, object>
            {
                ["maus"] = new[] { (int)maus.x, (int)(Screen.height - maus.y) },
                ["treffer"] = treffer,
            });
        }

        // Alle Treffer unter der Maus (je Panel einer), ohne Ausgabe – für den Schreibtest
        internal static List<VisualElement> ElementeUnterMaus()
        {
            var l = new List<VisualElement>();
            var gesehen = new HashSet<IntPtr>();
            var maus = Mouse.current?.position.ReadValue() ?? Vector2.zero;
            foreach (var wurzel in Wurzeln())
            {
                var panel = wurzel.panel;
                if (panel == null || !gesehen.Add(panel.Pointer)) continue;
                try
                {
                    var e = panel.Pick(RuntimePanelUtils.ScreenToPanel(panel, new Vector2(maus.x, Screen.height - maus.y)));
                    if (e != null) l.Add(e);
                }
                catch (Exception ex) { Fehler("Pick", ex); }
            }
            return l;
        }

        internal static void Alles()
        {
            Zuruecksetzen();
            Schritt($"Shift+F10, Stufe {Plugin.Stufe.Value}");
            var docs = new List<object>();
            foreach (var wurzel in Wurzeln())
                docs.Add(Element(wurzel, mitKindern: true, tiefe: 0, volleFelder: false));
            Schreiben("alles", new Dictionary<string, object> { ["dokumente"] = docs });
        }

        // ---------- Elemente ----------

        private static IEnumerable<VisualElement> Wurzeln()
        {
            foreach (var o in UnityEngine.Object.FindObjectsOfType(Il2CppType.Of<UIDocument>()))
            {
                VisualElement w = null;
                try { w = o.TryCast<UIDocument>()?.rootVisualElement; } catch (Exception ex) { Fehler("Wurzel", ex); }
                if (w != null) yield return w;
            }
        }

        private static Dictionary<string, object> Element(VisualElement e, bool mitKindern, int tiefe, bool volleFelder)
        {
            var d = new Dictionary<string, object>();
            if (e == null || tiefe > MaxTiefe || s_elemente >= MaxElemente) return d;
            s_elemente++;
            try
            {
                d["typ"] = Typ(e);
                if (!string.IsNullOrEmpty(e.name)) d["name"] = e.name;
                var klassen = Klassen(e);
                if (klassen.Count > 0) d["klassen"] = klassen;
                var text = e.TryCast<TextElement>()?.text;
                if (!string.IsNullOrEmpty(text)) d["text"] = text;
                var r = e.worldBound;
                if (float.IsFinite(r.x)) d["rect"] = new[] { (int)r.x, (int)r.y, (int)r.width, (int)r.height };
                var stil = e.resolvedStyle;
                if (stil.display == DisplayStyle.None) d["display"] = "none";
                if (stil.visibility == Visibility.Hidden) d["visibility"] = "hidden";
                if (!e.enabledSelf) d["enabled"] = false;
                if (e.pickingMode == PickingMode.Ignore) d["picking"] = "ignore";
                try { if (e.userData != null) d["userData"] = Plugin.Stufe.Value >= 2 ? Wert(e.userData, 1, new HashSet<IntPtr>()) : Typ(e.userData); }
                catch (Exception ex) { Fehler("userData", ex); }
                if (Plugin.Stufe.Value >= 2)
                {
                    var ds = Eigenschaft(e, "dataSource");
                    if (ds != null) d["dataSource"] = ds;
                }

                // Felder nur ab Stufe 2 und nur aus FM/SI-Klassen. v0.1 las in der Vorfahrenkette auch alle Felder der
                // Unity-Basisklassen (Zeiger, Structs) – FM27 stürzte dabei ohne Exception ab (27.11.2026).
                if (Plugin.Stufe.Value >= 2)
                {
                    var felder = Felder(e, Plugin.FeldTiefe.Value, new HashSet<IntPtr>(), false);
                    if (felder.Count > 0) d["felder"] = felder;
                }

                if (mitKindern && e.childCount > 0)
                {
                    var kinder = new List<object>();
                    for (int i = 0; i < e.childCount; i++)
                        kinder.Add(Element(e[i], true, tiefe + 1, false));
                    d["kinder"] = kinder;
                }
            }
            catch (Exception ex) { Fehler("Element", ex); d["fehler"] = ex.Message; }
            return d;
        }

        private static List<string> Klassen(VisualElement e)
        {
            var l = new List<string>();
            try
            {
                var cl = e.classList;
                if (cl != null) for (int i = 0; i < cl.Count; i++) l.Add(cl[i]);
            }
            catch (Exception ex) { Fehler("Klassen", ex); }
            return l;
        }

        // ---------- Reflection ----------

        private static bool IstFm(string typ) =>
            typ != null && !typ.StartsWith("System.") && !typ.StartsWith("UnityEngine.") && !typ.StartsWith("Unity.")
            && !typ.StartsWith("Il2Cpp") && typ != "System.Object";

        private static Dictionary<string, object> Felder(Il2CppSystem.Object o, int tiefe, HashSet<IntPtr> gesehen, bool alle)
        {
            var d = new Dictionary<string, object>();
            if (o == null || tiefe <= 0 || !gesehen.Add(o.Pointer)) return d;
            Il2CppSystem.Type t;
            try { t = o.GetIl2CppType(); } catch { return d; }
            for (; t != null && d.Count < MaxFelder; t = t.BaseType)
            {
                var tn = t.FullName ?? "";
                if (tn == "System.Object" || tn == "UnityEngine.Object") break;
                if (!alle && !IstFm(tn)) continue;
                Il2CppReferenceArrayWrapper felder;
                try { felder = new(t.GetFields(BF.Instance | BF.Public | BF.NonPublic | BF.DeclaredOnly)); }
                catch (Exception ex) { Fehler("GetFields", ex); continue; }
                foreach (var f in felder.Items)
                {
                    if (d.Count >= MaxFelder) break;
                    var key = IstFm(tn) || alle ? $"{Kurz(tn)}.{f.Name}" : f.Name;
                    if (!Lesbar(f, out var grund)) { d[key] = grund; continue; }
                    try
                    {
                        var v = f.GetValue(o);
                        d[key] = Wert(v, tiefe - 1, gesehen, f.FieldType?.FullName);
                    }
                    catch (Exception ex) { d[key] = $"!{ex.GetType().Name}"; }
                }
            }
            return d;
        }

        private static object Wert(Il2CppSystem.Object v, int tiefe, HashSet<IntPtr> gesehen, string feldTyp = null)
        {
            if (v == null) return null;
            Il2CppSystem.Type vt;
            try { vt = v.GetIl2CppType(); } catch { return "?"; }
            var tn = vt.FullName ?? "?";
            try
            {
                if (vt.IsPrimitive || vt.IsEnum || tn == "System.String")
                    return vt.IsEnum ? $"{tn}.{v.ToString()}" : v.ToString();
                var del = Plugin.Stufe.Value >= 3 ? v.TryCast<Il2CppSystem.Delegate>() : null;
                if (del == null && (tn.Contains("Action") || tn.Contains("Func`") || tn.Contains("Delegate") || tn.Contains("EventHandler")))
                    return $"{tn} (Delegate, ab Stufe 3)";
                if (del != null)
                {
                    var ziel = del.Target;
                    return new Dictionary<string, object>
                    {
                        ["delegate"] = tn,
                        ["methode"] = $"{del.Method?.DeclaringType?.FullName}.{del.Method?.Name}",
                        ["ziel"] = ziel == null ? null : Typ(ziel),
                        ["zielFelder"] = ziel != null && tiefe > 0 ? Felder(ziel, tiefe, gesehen, true) : null,
                    };
                }
                if (IstFm(tn) && tiefe > 0)
                    return new Dictionary<string, object> { ["typ"] = tn, ["felder"] = Felder(v, tiefe, gesehen, false) };
                if (vt.IsValueType) return $"{tn}: {v.ToString()}";
            }
            catch (Exception ex) { return $"{tn} !{ex.GetType().Name}"; }
            return tn;
        }

        // Nur Felder lesen, deren Wert sicher geboxt werden kann: Referenztypen, Primitive, Enums, Strings.
        // Keine Zeiger, ByRef, Spans und keine Structs (können native Handles enthalten).
        private static bool Lesbar(Il2CppSystem.Reflection.FieldInfo f, out string grund)
        {
            grund = null;
            try
            {
                if (f.IsStatic) { grund = "(statisch)"; return false; }
                var ft = f.FieldType;
                if (ft == null) { grund = "(Typ ?)"; return false; }
                var n = ft.FullName ?? ft.Name ?? "?";
                if (ft.IsPointer || ft.IsByRef || n.Contains('*') || n.Contains("Span`") || n == "System.IntPtr" || n == "System.UIntPtr")
                { grund = $"({n}, nicht gelesen)"; return false; }
                if (ft.IsValueType && !ft.IsPrimitive && !ft.IsEnum) { grund = $"({n}, Struct nicht gelesen)"; return false; }
                if (ft.IsGenericParameter || ft.ContainsGenericParameters) { grund = $"({n}, generisch)"; return false; }
                return true;
            }
            catch (Exception ex) { grund = $"!{ex.GetType().Name}"; return false; }
        }

        private static object Eigenschaft(Il2CppSystem.Object o, string name)
        {
            try
            {
                var p = o.GetIl2CppType().GetProperty(name, BF.Instance | BF.Public | BF.NonPublic);
                if (p == null) return null;
                var v = p.GetValue(o);
                return v == null ? null : Wert(v, Plugin.FeldTiefe.Value, new HashSet<IntPtr>());
            }
            catch (Exception ex) { Fehler(name, ex); return null; }
        }

        // ---------- Hilfen ----------

        private static string Typ(Il2CppSystem.Object o)
        {
            if (o == null) return "null";
            try { return o.GetIl2CppType().FullName; } catch { return "?"; }
        }

        private static string Kurz(string tn)
        {
            int i = tn.LastIndexOf('.');
            return i < 0 ? tn : tn[(i + 1)..];
        }

        // Fortschritt ins Log, damit ein harter Absturz eingegrenzt werden kann (BepInEx schreibt sofort auf Platte)
        private static void Schritt(string s) => Plugin.L.LogInfo($"Schritt: {s}");

        private static void Zuruecksetzen() { s_elemente = 0; s_fehler = 0; }

        private static void Fehler(string wo, Exception ex)
        {
            s_fehler++;
            if (s_fehler <= 5) Plugin.L.LogWarning($"{wo}: {ex.GetType().Name}: {ex.Message}");
        }

        private static void Schreiben(string art, Dictionary<string, object> inhalt)
        {
            var ordner = Plugin.Ordner.Value;
            Directory.CreateDirectory(ordner);
            var jetzt = DateTime.Now;
            var name = $"{jetzt:yyyyMMdd_HHmmss}_{art}.json";
            inhalt["version"] = Plugin.VERSION;
            inhalt["zeit"] = jetzt.ToString("s");
            inhalt["elemente"] = s_elemente;
            inhalt["fehler"] = s_fehler;
            File.WriteAllText(Path.Combine(ordner, name), JsonSerializer.Serialize(inhalt, Json));
            Plugin.L.LogInfo($"{art}: {s_elemente} Elemente -> {name} (Fehler {s_fehler})");
        }

        // GetFields liefert ein Il2CppReferenceArray<FieldInfo>; als einfache Aufzählung kapseln
        private readonly struct Il2CppReferenceArrayWrapper
        {
            private readonly Il2CppInterop.Runtime.InteropTypes.Arrays.Il2CppReferenceArray<Il2CppSystem.Reflection.FieldInfo> _a;
            internal Il2CppReferenceArrayWrapper(Il2CppInterop.Runtime.InteropTypes.Arrays.Il2CppReferenceArray<Il2CppSystem.Reflection.FieldInfo> a) => _a = a;
            internal IEnumerable<Il2CppSystem.Reflection.FieldInfo> Items
            {
                get { if (_a != null) for (int i = 0; i < _a.Length; i++) yield return _a[i]; }
            }
        }
    }
}
