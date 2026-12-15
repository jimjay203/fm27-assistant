# Data-Analytics-Konzept: WAR & Replacement Level in Football Manager

Basierend auf MustermannFMs FM27-Reihe (*Introducing WAR*, *The Birth of a Formula* und *What is a "Replacement" Player?*) überträgt dieser Ansatz das aus dem Baseball bekannte Konzept **Wins Above Replacement (WAR)** auf den Fußball. 

Das Ziel ist es, den tatsächlichen Mehrwert eines einzelnen Spielers in **erzielten bzw. verhinderten Toren (und damit gewonnenen Punkten)** gegenüber einem leicht verfügbaren durchschnittlichen Ersatzspieler (*Replacement Player*) zu quantifizieren.

---

## 1. Das Grundprinzip: Vom Torwert zum WAR

Im Baseball misst WAR geschaffene *Runs*. Im Fußball müssen wir **geschaffene und verhinderte Tore** messen, um daraus gewonnene Punkte abzuleiten. Da reine Tor- und Assist-Zahlen besonders zu Saisonbeginn (kleine Stichprobe) stark vom Zufall abhängen, baut Mustermann eine zugrunde liegende Erwartungswert-Formel (*Underlying Contributions*):

### Schritt A: Offensiver & Defensiver Beitrag pro 90 Minuten
Statt nur Tore zu zählen, kombiniert die Formel Abschlussqualität, Chancenvorbereitung und Ballprogression/Balleroberung:

* **Offensiver Tor-Beitrag ($\text{Off}_{\text{90}}$):**
  $$\text{Off}_{\text{90}} = \text{np-xG}_{\text{90}} + \text{xA}_{\text{90}} + \left(w_{\text{prog}} \cdot \text{Progressive Aktionen}_{\text{90}}\right)$$
  *(Dabei steht $\text{np-xG}$ für Non-Penalty Expected Goals und $w_{\text{prog}}$ für einen Gewichtungsfaktor für progressive Pässe/Dribblings ins letzte Drittel).*

* **Defensiver Beitrag ($\text{Def}_{\text{90}}$):**
  Wird positionsabhängig über Balleroberungen, abgefangene Bälle (*Interceptions*), gewonnene Kopfballduelle und geblockte Schüsse (bzw. für Torhüter: $\text{xG}_{\text{prevented}} = \text{PSxG} - \text{Gegentore}$) im Vergleich zum Liga-Durchschnitt dieser Position abgebildet.

---

## 2. Was ist ein "Replacement Player"? (Die Baseline)

Ein *Replacement Player* ist **nicht** der beste Spieler der Liga und auch nicht zwingend der exakte Liga-Durchschnitt, sondern das **Niveau eines Spielers, den du jederzeit ohne große Ablöse oder Gehaltskosten verpflichten oder aus der eigenen Reserve hochziehen kannst**.

### So berechnest du die Replacement-Baseline in deiner Tabelle:
1. **Liga-Datensatz exportieren:** Exportiere alle Spieler deiner Liga mit mindestens 300–450 absolvierten Spielminuten.
2. **Nach Positionsgruppe filtern:** Gruppiere in Torhüter (TW), Innenverteidiger (IV), Außenverteidiger (AV/WB), Zentrale Mittelfeldspieler (ZM/DM), Offensives Mittelfeld/Flügel (OM/W) und Stürmer (ST).
3. **Schwellenwert festlegen:**
   * Nimm das **35. bis 40. Perzentil** (oder den Mittelwert der unteren Hälfte der Stammspieler) deiner Liga für jede Metrik als **Replacement-Level ($\text{Base}_{\text{pos}}$)**.
   * *Warum?* Alles oberhalb dieses Niveaus stellt einen echten sportlichen Mehrwert dar, den du nicht "kostenlos" am Transfermarkt ersetzen kannst.

---

## 3. Die WAR-Berechnung in Excel / Google Sheets

Für jeden Spieler in deinem Kader berechnest du nun den Mehrwert gegenüber der Positions-Baseline, skaliert auf seine tatsächlich gespielten Minuten:

1. **Netto-Torbeitrag über Ersatz-Niveau pro 90 Min. ($\Delta G_{\text{90}}$):**
   $$\Delta G_{\text{90}} = \left(\text{Spieler-Wert}_{\text{90}} - \text{Replacement-Baseline}_{\text{pos}}\right)$$

2. **Gesamter Tor-Mehrwert über die Saison ($\text{Goals Above Replacement – GAR}$):**
   $$\text{GAR} = \Delta G_{\text{90}} \cdot \frac{\text{Gespielte Minuten}}{90}$$

3. **Umrechnung in Wins / Points Above Replacement ($\text{WAR}$):**
   In der Fußball-Statistik (Pythagorean Expectation) entsprechen je nach Liga-Torquote etwa **10 bis 12 Netto-Tore** ungefähr **3 zusätzlichen Punkten (1 Sieg)** bzw. ca. **0,25 bis 0,30 Punkten pro Tor**:
   $$\text{WAR (in Siegen)} = \frac{\text{GAR}}{11}$$
   *(Oder als **PAR – Points Above Replacement**: $\text{PAR} = \text{GAR} \cdot 0{,}27$)*

---

## 4. Praktische Anwendung im Kader-Management

| Szenario | Daten-Befund | Management-Entscheidung |
| :--- | :--- | :--- |
| **Star-Spieler mit hohem Gehalt** | $\text{WAR} \approx 0{,}0$ oder negativ | Überbezahlt – seine Leistung kann durch einen günstigen Backup/Transfer ersetzt werden. Verkaufskandidat. |
| **Unscheinbarer Rotationsspieler** | Hohes $\Delta G_{\text{90}}$, aber wenig Minuten | Sofort mehr Spielzeit geben, da sein positiver Impact pro 90 Min. auf die Saison hochgerechnet enorm ist. |
| **Transfer-Scouting** | Vergleich zweier Neuzugänge | Wähle den Spieler mit dem höheren $\Delta G_{\text{90}}$ relativ zur Baseline seiner aktuellen Liga (unter Berücksichtigung der Ligastärke). |