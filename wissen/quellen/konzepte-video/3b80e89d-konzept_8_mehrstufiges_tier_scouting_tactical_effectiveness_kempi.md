# Data-Analytics-Konzept: Mehrstufiges Tier-Scouting & Tactical Effectiveness

Basierend auf dem Video *"The Ultimate Moneyball Guide for Football Manager 27"* von **Kempi** strukturiert dieses Konzept das Datenscouting nach **Ligen-Stufen (Tiers)** und integriert eine der wichtigsten Neuerungen der modernen FM-Analyse: den Abgleich zwischen **rohen Leistungsdaten** und der **taktischen Systempassung (*Tactical Effectiveness*)**.

---

## 1. Das 3-Tier-Scouting-System (Ligen-Segmentierung)

Ein häufiger Fehler beim Datenscouting ist es, alle Ligen der Welt in einen einzigen Topf zu werfen. Kempi unterteilt die Scouting-Datenbank in **drei klar getrennte Stufen**, die jeweils eigene Mindest-Einsatzzeiten und Erwartungswerte besitzen:

| Scouting-Tier | Ziel-Ligen | Mindest-Minuten (Saison / Winter) | Fokus der Datenanalyse |
| :--- | :--- | :---: | :--- |
| **Tier 1: Semi-Pro / Untere Ligen** | 3./4. Ligen, kleine Nationen | $\ge 1.500\text{ Min.}$<br>*(Winter: $\ge 800\text{ Min.}$)* | Physische Dominanz, hohe Zweikampfquoten, konstante Einsatzzeiten ohne Verletzungsausfälle. |
| **Tier 2: Etablierte Profi-Ligen** | 2. Ligen, mittelgroße 1. Ligen (z. B. Skandinavien, Osteuropa, Südamerika) | $\ge 1.800\text{ Min.}$<br>*(Winter: $\ge 900\text{ Min.}$)* | Überdurchschnittliche Per-90-Werte in Spezialmetriken (Progressive Passes, $\text{np-xG}$, Interceptions) bei niedrigem Gehalt. |
| **Tier 3: Elite-Niveau** | Top-5-Ligen & internationale Wettbewerbe | $\ge 2.000\text{ Min.}$<br>*(Winter: $\ge 1.000\text{ Min.}$)* | Sofortige Weltklasse-Produktion in hochintensiven Pressingsystemen und geringste Fehlerquoten. |

---

## 2. Der "Tactical Effectiveness"-Filter (Vermeidung von System-Fehleinkäufen)

Ein Spieler kann in einer Statistik-Tabelle fantastische Zahlen aufweisen, bei dir im Verein aber komplett floppen, weil seine Werte in einem **völlig anderen taktischen Kontext** entstanden sind.

### Die 3 Kontext-Fragen vor jedem Transfer:

1. **Ballbesitz-Kontext (Dominanz vs. Umschaltspiel):**
   * *Falle:* Ein Stürmer erzielt $0{,}65\text{ np-xG/90}$ bei einem Abstiegskandidaten, der ausschließlich lange Bälle hinter die hochstehende Abwehrlinie schlägt. Spielst du selbst Ballbesitzfußball gegen tiefstehende Gegner, fehlen ihm die Räume für seine Läufe.
   * *Lösung:* Prüfe die **Passquote des abgebenden Teams** und dessen durchschnittlichen **Ballbesitzanteil** im Vergleich zu deinem eigenen Team.

2. **Rollen-Kongruenz (Tactical Effectiveness):**
   * *Falle:* Ein zentraler Mittelfeldspieler liefert starke Offensiv- und Dribbling-Zahlen als freier *Mezzala* in einem 4-3-3, soll bei dir aber den disziplinierten *Sechser* in einer Doppelsechs geben.
   * *Lösung:* Nutze die In-Game-Ansichten zur **Tactical Effectiveness / Rollen-Eignung** sowie die Heatmap/Pass-Statistiken, um zu prüfen, ob der Spieler exakt die Räume besetzt, die deine Taktik vorsieht.

3. **Pressing-Intensität (PPDA-Abgleich):**
   * *Falle:* Ein Verteidiger hat überragende Tackling-Werte, weil sein bisheriges Team tief im eigenen Strafraum verteidigt und ständig unter Druck steht. In einer hohen Abwehrlinie mit viel Raum im Rücken wird seine fehlende Endgeschwindigkeit zum Risiko.
   * *Lösung:* Achte auf das Verhältnis von **Abgefangenen Bällen (*Interceptions*)** und **Balleroberungen im mittleren/angreifenden Drittel** gegenüber reinen Strafraum-Klärungen (*Clearances*).

---

## 3. Rollenspezifische Custom Views (Die 4 Säulen)

Statt einer riesigen Tabelle mit 50 Spalten empfiehlt Kempi **vier schlanke, rollenspezifische Ansichten**, die du per Klick durchschaltest:

1. **View 1 – Torhüter:** $\text{xG}_{\text{prevented}}/90$, Gehaltene Schüsse %, Passquote %, Abgefangene Flanken.
2. **View 2 – Verteidiger (IV & AV):** Kopfballquote %, Tackles Won/90, Interceptions/90, Progressive Pässe/90, $\text{xA}/90$ (für AV).
3. **View 3 – Mittelfeld (DM, ZM, OM):** Progressive Pässe/90, Passquote %, Schlüsselpässe/90, Tackles + Interceptions/90, Ballverluste/90.
4. **View 4 – Angreifer (Flügel & ST):** $\text{np-xG}/90$, $\text{xA}/90$, Chancenqualität ($\text{np-xG}/\text{Schuss}$), Erfolgreiche Dribblings/90, Strafraumkontakte/90.

---

## 4. Der Winter- vs. Sommer-Transfer-Workflow

* **Sommerfenster (Große Stichprobe):** Nutze volle Saison-Datensätze ($\ge 1.800\text{ Min.}$) aus dem Vorjahr, um strukturelle Kaderlücken mit geringem Risiko zu schließen.
* **Winterfenster (Form- & Marktwert-Chancen):** Senke den Minutenfilter auf $\ge 800\text{ Min.}$ und suche gezielt nach Spielern in Ligen mit laufendem Saisonrhythmus (z. B. Skandinavien, Südamerika, MLS, J-League), deren Verträge auslaufen oder deren Statistiken in der aktuellen Hinrunde explodiert sind, bevor ihr Marktwert angepasst wird.