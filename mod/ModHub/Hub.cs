// Zugriff auf die anderen Plugins: Metadaten, Tasten-Configs, Einstellungen, Aktionen.

using System;
using System.Collections.Generic;
using System.Linq;
using System.Reflection;
using BepInEx;
using BepInEx.Configuration;
using BepInEx.Unity.IL2CPP;
using UnityEngine.InputSystem;

namespace ModHub
{
    internal sealed class ModInfo
    {
        public string Guid, Name, Version;
        public ConfigFile Config;
        public object Instanz;
    }

    internal static class Hub
    {
        internal static List<ModInfo> Mods()
        {
            var liste = new List<ModInfo>();
            foreach (var kv in IL2CPPChainloader.Instance.Plugins)
            {
                var p = kv.Value;
                var inst = p.Instance;
                ConfigFile cfg = null;
                try { cfg = (inst as BasePlugin)?.Config; } catch { }
                liste.Add(new ModInfo
                {
                    Guid = p.Metadata.GUID, Name = p.Metadata.Name,
                    Version = p.Metadata.Version?.ToString(), Config = cfg, Instanz = inst,
                });
            }
            return liste.OrderBy(m => m.Name, StringComparer.OrdinalIgnoreCase).ToList();
        }

        internal static ModInfo Mod(string guid) => Mods().FirstOrDefault(m => m.Guid == guid);

        // Alle Tasten-Einträge (Typ Key) aller Mods + fest verdrahtete
        internal static List<Befehl> Tasten()
        {
            var r = new List<Befehl>();
            foreach (var m in Mods())
            {
                if (m.Config == null) continue;
                foreach (var def in m.Config.Keys)
                {
                    ConfigEntryBase e;
                    try { e = m.Config[def]; } catch { continue; }
                    if (e.SettingType != typeof(Key)) continue;
                    var k = (Key)e.BoxedValue;
                    Befehle.Taste.TryGetValue(m.Guid + ":" + def.Key, out var text);
                    r.Add(new Befehl { Mod = m.Name, Taste = k.ToString(), Einfach = k, Text = text ?? def.Key });
                }
            }
            r.AddRange(Befehle.Fest);
            return r;
        }

        internal static HashSet<Key> Konflikte(List<Befehl> tasten) =>
            new HashSet<Key>(tasten.Where(b => b.Einfach.HasValue)
                .GroupBy(b => b.Einfach.Value)
                .Where(g => g.Select(b => b.Mod).Distinct().Count() > 1)
                .Select(g => g.Key));

        internal static ConfigEntryBase Eintrag(string guid, string abschnitt, string name)
        {
            var m = Mod(guid);
            if (m?.Config == null) return null;
            try { return m.Config[abschnitt, name]; } catch { return null; }
        }

        internal static object Wert(string guid, string abschnitt, string name) =>
            Eintrag(guid, abschnitt, name)?.BoxedValue;

        internal static bool Setze(string guid, string abschnitt, string name, object wert)
        {
            var e = Eintrag(guid, abschnitt, name);
            if (e == null) return false;
            try { e.BoxedValue = Convert.ChangeType(wert, e.SettingType); return true; }
            catch (Exception ex) { Plugin.L.LogWarning($"[ModHub] {guid}/{name}: {ex.Message}"); return false; }
        }

        // Statische bool-Eigenschaft eines Mods lesen (null = nicht lesbar)
        internal static bool? Eigenschaft(string guid, string typ, string name)
        {
            try
            {
                var t = Mod(guid)?.Instanz?.GetType().Assembly.GetType(typ);
                var f = BindingFlags.Static | BindingFlags.Public | BindingFlags.NonPublic;
                var p = t?.GetProperty(name, f);
                return p != null ? (bool?)p.GetValue(null) : null;
            }
            catch { return null; }
        }

        // Eigene (interne) statische Methode eines Mods aufrufen, z. B. GespraechMod.ZeilenKnoepfe.Umschalten
        internal static bool Aufruf(string guid, string typ, string methode)
        {
            try
            {
                var m = Mod(guid);
                var t = m?.Instanz?.GetType().Assembly.GetType(typ);
                var mi = t?.GetMethod(methode, BindingFlags.Static | BindingFlags.Public | BindingFlags.NonPublic);
                if (mi == null) { Plugin.L.LogWarning($"[ModHub] {typ}.{methode} nicht gefunden"); return false; }
                mi.Invoke(null, null);
                return true;
            }
            catch (Exception ex) { Plugin.L.LogWarning($"[ModHub] {typ}.{methode}: {ex.InnerException?.Message ?? ex.Message}"); return false; }
        }
    }
}
