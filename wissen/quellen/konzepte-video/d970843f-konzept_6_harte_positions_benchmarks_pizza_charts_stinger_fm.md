# Data-Analytics-Konzept: Harte Positions-Benchmarks & Visuelles Scouting

Basierend auf dem Video *"This Totally Changes The Way You Play FM27"* von **Stinger FM** löst dieser Ansatz die Frage: **Welche konkreten Schwellenwerte muss ein Spieler pro 90 Minuten erreichen, um in der Match Engine als echte Verstärkung zu gelten?**

Stinger kombiniert feste **Minimum-Benchmarks** mit visuellen Vergleichswerkzeugen (**Pizza-Charts** und **Scatter-Plots**) direkt im Scouting-Workflow.

---

## 1. Feste Positions-Benchmarks (Zielwerte pro 90 Minuten)

Statt vager Einschätzungen nutzt du feste Zielmarken als Filterkriterien in deiner Spielersuche oder Excel-Tabelle (mindestens 500–900 gespielte Minuten als Voraussetzung):

| Position | Primäre Ziel-Benchmarks (pro 90 Min.) | Sekundäre Kontroll-Metriken |
| :--- | :--- | :--- |
| **Torhüter (TW)** | $\text{xG}_{\text{prevented}} > +0{,}05$ / 90<br>Gehaltene Schüsse $\ge 72\,\%$ | Passquote $\ge 80\,\%$ (für mitspielende TW) |
| **Innenverteidiger (IV)** | Balleroberungen (Tackles + Interceptions) $\ge 10{,}0$<br>Abgefangene Bälle (*Interceptions*) $\ge 4{,}0$<br>Gewonnene Kopfballduelle $\ge 70\,\%$ | Passquote $\ge 88\,\%$<br>Progressive Pässe $\ge 4{,}0$ |
| **Außenverteidiger (AV/WB)** | $\text{xA} + \text{Assists}$ (oder $\text{xA}$ allein) $\ge 0{,}20$<br>Schlüsselpässe $\ge 1{,}5$ | Tackles + Interceptions $\ge 6{,}5$<br>Progressive Läufe/Dribblings $\ge 2{,}5$ |
| **Defensives / Zentr. Mittelfeld** | Progressive Pässe $\ge 6{,}0$<br>Balleroberungen $\ge 8{,}0$ | Passquote $\ge 87\,\%$<br>Ballverluste (*Possession Lost*) $< 9{,}0$ |
| **Flügelspieler / Off. Mittelfeld** | $\text{np-xG} + \text{xA} \ge 0{,}55$<br>Erfolgreiche Dribblings $\ge 2{,}5$ | Schlüsselpässe $\ge 2{,}0$<br>Ballkontakte im Strafraum $\ge 4{,}5$ |
| **Stürmer (ST)** | $\text{np-xG} \ge 0{,}50$<br>Schüsse aufs Tor $\ge 45\,\%$ | Chancenqualität ($\text{np-xG} / \text{Schuss}$) $\ge 0{,}14$<br>$\text{xA} \ge 0{,}15$ |

*(Hinweis: In schwächeren Ligen liegen die Offensivwerte ca. $10\text{--}15\,\%$ niedriger, während Zweikampf- und Kopfballzahlen oft etwas höher ausfallen.)*

---

## 2. Der 2-Achsen-Filter (Scatter-Plot-Logik)

Um aus einer Shortlist von 30 Kandidaten die Top-3-Ziele zu isolieren, stellt Stinger jeweils **zwei komplementäre Metriken** in einem Streudiagramm (*Scatter-Plot*) gegenüber:

* **Innenverteidiger:** *Defensiv-Volumen (Tackles + Interceptions / 90)* auf der X-Achse vs. *Aufbau-Beitrag (Progressive Pässe / 90)* auf der Y-Achse.
* **Außenverteidiger:** *Defensiv-Stabilität (Tackles + Interceptions / 90)* vs. *Offensiv-Gefahr ($\text{xA}$ + Schlüsselpässe / 90)*.
* **Mittelfeldspieler:** *Ballprogression (Progressive Pässe + Läufe / 90)* vs. *Ballsicherheit / Balleroberung*.
* **Stürmer:** *Abschlussvolumen ($\text{np-xG}$ / 90)* vs. *Chancenqualität ($\text{np-xG}$ pro Schuss)*.

**Auswertungsregel:** Interessant sind ausschließlich Spieler im **oberen rechten Quadranten** (überdurchschnittlich in *beiden* Dimensionen). Spieler im oberen linken oder unteren rechten Quadranten sind reine Spezialisten, die taktisch abgesichert werden müssen.

---

## 3. Pizza-Charts (Netzdiagramme) für den Final-Vergleich

Sobald du 2 bis 3 Finalisten auf deiner Shortlist hast, erstellst du in Excel/Google Sheets (oder via Data-Skin im Spiel) ein **8- bis 10-teiliges Pizza-/Netzdiagramm** auf Basis von Perzentil-Rängen ($0\text{--}100$):

1. **Kategorie A – Abschluss & Torgefahr** (z. B. $\text{np-xG}/90$, Schüsse aufs Tor)
2. **Kategorie B – Kreation & Passspiel** (z. B. $\text{xA}/90$, Progressive Pässe, Schlüsselpässe)
3. **Kategorie C – Ballbesitz & Dribbling** (z. B. Erfolgreiche Dribblings, Strafraumkontakte)
4. **Kategorie D – Defensivarbeit** (z. B. Tackles won, Interceptions, Kopfballquote)

**Nutzen:** Du erkennst sofort auf einen Blick, ob ein Spieler ein ausgewogener Allrounder ist (gleichmäßig gefüllter Kreis) oder ein extremer Spezialist mit klaren Schwächen in einzelnen Segmenten.