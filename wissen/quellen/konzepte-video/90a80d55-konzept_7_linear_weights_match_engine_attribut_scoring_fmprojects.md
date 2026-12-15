# Data-Analytics-Konzept: Linear Weights & Match-Engine-Attribut-Scoring

Basierend auf dem Video *"How To Evaluate Players In Football Manager"* von **FMProjects** (auf Grundlage der empirischen Match-Engine-Tests von *FM-Arena* und *Evidence Based Football Manager*) überträgt dieses Konzept das Prinzip der **Linear Weights** aus den Baseball-Sabermetrics auf die Spielerattribute in Football Manager.

Das Ziel: **Die unzuverlässigen In-Game-Sterne (Current Ability / Scout-Empfehlung) durch einen mathematisch gewichteten Tauglichkeits-Score ersetzen, der die tatsächliche Sieg-Wahrscheinlichkeit in der Match Engine widerspiegelt.**

---

## 1. Das Problem mit den In-Game-Sternen

Die interne *Current Ability (CA)* von Football Manager gewichtet Attribute nach traditionellen Positions-Vorstellungen. Umfangreiche A/B-Tests der Match Engine zeigen jedoch, dass **nicht alle Attribute denselben Einfluss auf Tore, Gegentore und Punkte haben**:
* Einige Attribute (insbesondere physische und bestimmte mentale Werte) sind massive Leistungstreiber für *jede* Position.
* Andere Attribute (z. B. *Flanken*, *Weitschüsse* oder *Freistöße*) kosten zwar CA-Punkte und erhöhen die Sterne-Bewertung, haben aber nur einen geringen statistischen Effekt auf die Tordifferenz über eine Saison.

---

## 2. Die Attribut-Gewichtungsstufen (Meta-Hierarchie)

Für ein Linear-Weights-Modell werden die Attribute in **vier Wirkungs-Tiers** eingeteilt:

| Tier | Gewichtungs-Multiplikator | Attribute | Empirischer Effekt in der Match Engine |
| :--- | :---: | :--- | :--- |
| **Tier 1: Game-Changer** | $\times 3{,}0$ | **Schnelligkeit (*Pace*), Antritt (*Acceleration*)** | Höchster messbarer Einfluss auf Tordifferenz, Konterstärke und Defensiv-Absicherung. |
| **Tier 2: Kern-Treiber** | $\times 2{,}0$ | **Sprungkraft (*Jumping Reach*), Dribbeln (*Dribbling*), Antizipation (*Anticipation*), Konzentration (*Concentration*), Einsatzfreude (*Work Rate*), Ausdauer (*Stamina*)** | Entscheidend für Zweikampfführung, Luftduelle, Pressing-Konstanz und Fehlervermeidung. |
| **Tier 3: Rollen-Basis** | $\times 1{,}0$ | **Passen, Ballannahme, Entscheidung, Stellungsspiel, Ohne Ball, Deckung, Zweikampf, Abschluss, Beweglichkeit, Balance** | Wichtige Basiswerte je nach spezifischer taktischer Aufgabe. |
| **Tier 4: Nischen-Werte** | $\times 0{,}5$ | **Flanken, Weitschüsse, Einwürfe, Elfmeter, Freistöße, Ecken, Aggressivität** | Geringer Einfluss auf den offenen Spielverlauf; sollten keinen Kauf allein rechtfertigen. |

---

## 3. Aufbau deiner Linear-Weights-Formel in Excel / Sheets

Um einen objektiven **Match-Engine-Score (Skala 1 bis 20)** für jeden Spieler zu berechnen, gehst du in drei Schritten vor:

### Schritt 1: Positions-Gewichte festlegen
Definiere für jede Position eine Gewichtungszeile (z. B. für Innenverteidiger erhält *Sprungkraft* Faktor $3{,}0$, für Flügelspieler *Dribbeln* Faktor $2{,}5$).

### Schritt 2: Gewichteten Durchschnitt berechnen
Multipliziere jedes Attribut ($A_i$) des Spielers mit dem zugehörigen Gewicht ($w_i$) und teile durch die Summe aller Gewichte:

$$
\text{ME-Score} = \frac{\sum_{i=1}^{k} \left(A_i \cdot w_i\right)}{\sum_{i=1}^{k} w_i}
$$

### Schritt 3: Vergleich gegen Kader- und Liga-Schnitt
* Berechne den **ME-Score** für deinen gesamten Kader.
* **Moneyball-Vorteil:** Du findest gezielt Spieler, die in der Spiel-UI nur **2,5 oder 3 Sterne** haben (weil ihre Nischen-Attribute schwach sind), aber einen **ME-Score von 14,5+** aufweisen – und deshalb deutlich günstiger im Einkauf und Gehalt sind als überbewertete 4-Sterne-Spieler.

---

## 4. Kombination mit Leistungsdaten (Hybrid-Ansatz)

Um das Beste aus beiden Welten zu nutzen, empfiehlt sich eine **2-Filter-Strategie**:
1. **Scouting-Filter (Statistik):** Identifiziere Spieler über ihre realen Per-90-Metriken (xG, xA, Tackles, Progressive Passes).
2. **Final-Check (Linear-Weights ME-Score):** Prüfe bei den Finalisten den **ME-Score**, um sicherzustellen, dass ihre starken Leistungsdaten nicht nur ein Produkt einer überlegenen Mannschaft waren, sondern durch physische und mentale Kern-Attribute nachhaltig abgesichert sind.