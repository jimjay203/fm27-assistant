# Data-Analytics-Konzept: Taktik- vs. Personal-Diagnostik

Basierend auf MustermannFMs Videos *"How to Use Data to Improve Performance in FM27"* und *"The DATA Episode: Using Stats to Improve Your Team"* löst dieses Framework ein klassisches Dilemma: **Wenn eine Position oder ein Mannschaftsteil schlecht performt, liegt es an der taktischen Rolle/Anweisung oder ist schlicht der Spieler zu schwach?**

---

## 1. Das 2-Stufen-Diagnose-Prinzip

Anstatt nach drei Niederlagen sofort die komplette Taktik umzuwerfen oder wahllos neue Spieler zu kaufen, trennt Mustermann systematisch zwischen **System-Problem (Taktik)** und **Ausführungs-Problem (Personal)**:

### Stufe 1: Mannschafts- und Rollen-Erwartung definieren (Soll-Zustand)
Bevor du Spielerzahlen ansiehst, legst du fest, was jede Rolle in deiner Taktik *eigentlich* tun soll:
* *Beispiel 1:* Ein **Ballspielender Verteidiger** soll nicht nur zweikampfstark sein, sondern überdurchschnittlich viele progressive Pässe spielen.
* *Beispiel 2:* Ein **Inverser Außenverteidiger (IWB)** muss im Aufbauspiel viele Ballkontakte im Zentrum und eine hohe Passsicherheit aufweisen, während ein klassischer **Flügelverteidiger (WB)** hohe Flanken- und $\text{xA}$-Werte liefern muss.

### Stufe 2: Die Entscheidungs-Matrix anwenden
Vergleiche nun die Ist-Werte deiner Spieler mit den Erwartungen der Rolle und den Liga-Benchmarks:

| Beobachtung in den Daten | Diagnose | Richtige Maßnahme |
| :--- | :--- | :--- |
| **Alle Spieler auf dieser Position** (Stammspieler *und* Backup) liefern schwache Werte in den Kernmetriken. | **Taktisches Systemproblem** | **Taktik anpassen:** Rolle ändern (z. B. von *Zurückgezogener Spielmacher* auf *Box-to-Box*), Mentalität anpassen oder Anweisungen (z. B. *Mehr Risiko bei Pässen*) justieren. |
| **Ein Spieler** fällt deutlich ab, während sein Ersatzmann in derselben Rolle starke Werte liefert. | **Personelles Problem** | **Personal wechseln:** Backup starten lassen, Training individuell anpassen oder gezielt einen Spezialisten für genau diese Rolle scouten. |
| Das Team erzeugt hohen $\text{xG}$, aber alle Stürmer bleiben deutlich unter ihrem $\text{xG}$-Wert ($\text{Tore} \ll \text{xG}$). | **Chancenqualität / Abschluss-Problem** | Prüfe $\text{xG pro Schuss}$: Liegt der Wert unter $0{,}10$, schießt dein Team zu oft aus schlechten Positionen $\rightarrow$ Anweisung *Ball in den Strafraum tragen* aktivieren. |
| Das Team kassiert viele Gegentore, obwohl der zugelassene $\text{xG}$ niedrig ist. | **Torwart-Form oder Varianz** | Prüfe $\text{xG}_{\text{prevented}}$ des Torwarts. Ist der Wert stark negativ, hat der Torwart ein Formtief; ist er neutral, handelt es sich meist um kurzfristiges Pech (Regression zur Mitte abwarten). |

---

## 2. Der 4-Schritte-Audit für dein Team (alle 10 Spieltage)

1. **Team-Radar (Data Hub) prüfen:**
   * Vergleiche dein Team im Daten-Hub (*Team-Vergleich*) mit dem Liga-Durchschnitt in vier Quadranten: **Chancenkreation** ($\text{np-xG}$), **Chancenverhinderung** ($\text{xG}_{\text{against}}$), **Ballbesitz/Progression** (Passquote, Pässe im letzten Drittel) und **Pressing-Intensität** (PPDA / Balleroberungen im Angriffsdrittel).
2. **Passnetzwerk & Durchschnittspositionen checken:**
   * Stehen zwei Rollen auf dem Feld im selben Raum (z. B. ein *Mezzala* und ein *Inverser Flügelstürmer* auf derselben Seite)? Wenn die Passlinien zwischen ihnen fehlen oder sie sich auf der Heatmap überlappen, behindern sie sich gegenseitig.
3. **Rollen-Fit der Einzelspieler prüfen:**
   * Exportiere deine Kader-Statistiken und markiere für jeden Stammspieler die **2 wichtigsten Metriken seiner spezifischen Rolle**.
4. **Gezielte Intervention:**
   * Nimm pro Audit maximal **1 bis 2 kleine Änderungen** vor (entweder eine Rollenanpassung ODER einen Personalwechsel) und beobachte die Auswirkung über die nächsten 5 Spiele, um Ursache und Wirkung sauber zu trennen.