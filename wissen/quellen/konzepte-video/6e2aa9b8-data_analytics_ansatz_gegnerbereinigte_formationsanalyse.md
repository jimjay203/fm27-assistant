# Data-Analytics-Ansatz: Gegnerbereinigte Formationsanalyse in Football Manager

Basierend auf dem Video *"How I Use Data to Choose the BEST Formation | FM27"* von MustermannFM löst dieser Ansatz ein klassisches Verzerrungsproblem: Rohe Durchschnitte (z. B. $\text{xG}$ pro Spiel) täuschen, wenn eine Formation überwiegend gegen Top-Teams und eine andere gegen Abstiegskandidaten eingesetzt wird.

Die Lösung ist eine **gegnerbereinigte xG-Differenzanalyse** in einer Tabellenkalkulation (Excel / Google Sheets).

---

## 1. Das taktische Fundament (Kontrollvariable)
Damit die Daten überhaupt vergleichbar sind, müssen die übergeordneten taktischen Prinzipien über alle getesteten Formationen (z. B. 3-5-2, 4-3-3, 4-4-2 Raute) hinweg konstant gehalten werden:

* **Ballbesitz-Struktur:** Unabhängig von der Grundordnung entsteht im Aufbau dieselbe Staffelung (im Video ein 3-2-5).
* **Defensiv-Struktur:** Im Pressing bzw. tiefen Block arbeiten immer gleich viele Feldspieler gegen den Ball und verfolgen denselben Pressing-Trigger (im Video: 9 Feldspieler gegen den Ball, Gegner ins Zentrum lenken).
* **Ziel:** Du misst isoliert den Einfluss der **Grundformation und Rollenverteilung**, nicht komplett unterschiedliche Spielstile.

---

## 2. Benötigte Rohdaten pro Ligaspiel
Erfasse nach jedem Ligaspiel folgende Werte in deiner Tabelle:

* **Spiel-Metadaten:** Spieltag, Gegner, Heim/Auswärts, genutzte Hauptformation.
* **Eigene Match-Werte:** Tore, Gegentore, Punkte, **eigener xG-Wert ($\text{xG}_{\text{for}}$)**, **zugelassener xG-Wert ($\text{xG}_{\text{against}}$)**.
* **Gegner-Saisondaten (aus der Liga-Statistikübersicht):**
  * Gesamt-$\text{xG}_{\text{for}}$ des Gegners in der Liga
  * Gesamt-$\text{xG}_{\text{against}}$ des Gegners in der Liga
  * Bisher absolvierte Ligaspiele des Gegners ($N_{\text{Spiele}}$)

---

## 3. Berechnung der gegnerbereinigten Performance
Um zu vermeiden, dass euer direktes Duell die Baseline des Gegners verzerrt, wird eure eigene Partie aus den Saisonwerten des Gegners herausgerechnet:

### Schritt A: Bereinigter Erwartungswert für deine Offensive
Wie viele $\text{xG}$ lässt der Gegner im Schnitt gegen alle *anderen* Teams zu?

$$\text{Expected xG}_{\text{for}} = \frac{\text{Saison-xG}_{\text{against}}\text{ (Gegner)} - \text{Dein xG im Spiel}}{N_{\text{Spiele}}\text{ (Gegner)} - 1}$$

> **Rechenbeispiel:** Gegner Botoșani hat $23{,}84\text{ xG}$ in $21$ Spielen kassiert. Da du selbst $2{,}40\text{ xG}$ gegen sie erzeugt hast, liegt ihr bereinigter Schnitt bei:
> $$\frac{23{,}84 - 2{,}40}{20} = 1{,}07\text{ xG pro Spiel}$$

### Schritt B: Bereinigter Erwartungswert für deine Defensive
Wie viele $\text{xG}$ kreiert der Gegner im Schnitt gegen alle *anderen* Teams?

$$\text{Expected xG}_{\text{against}} = \frac{\text{Saison-xG}_{\text{for}}\text{ (Gegner)} - \text{Gegner-xG im Spiel}}{N_{\text{Spiele}}\text{ (Gegner)} - 1}$$

### Schritt C: Over-/Underperformance (Deltas) pro Spiel
* **Offensiv-Delta ($\Delta \text{xG}_{\text{for}}$):**
  $$\Delta \text{xG}_{\text{for}} = \text{Dein xG im Spiel} - \text{Expected xG}_{\text{for}}$$
  *(Positiver Wert = Du kreierst mehr Chancen als der Liga-Schnitt gegen diesen Gegner)*

* **Defensiv-Delta ($\Delta \text{xG}_{\text{against}}$):**
  $$\Delta \text{xG}_{\text{against}} = \text{Expected xG}_{\text{against}} - \text{Gegner-xG im Spiel}$$
  *(Positiver Wert = Du lässt weniger Chancen zu, als der Gegner sonst kreiert)*

* **Netto-Performance ($\Delta \text{xG}_{\text{net}}$):**
  $$\Delta \text{xG}_{\text{net}} = \Delta \text{xG}_{\text{for}} + \Delta \text{xG}_{\text{against}}$$

---

## 4. Tabellen-Vorlage für Excel / Google Sheets

Du kannst diese Spaltenstruktur direkt in deine Tabelle übernehmen (angenommen, die Daten stehen in Zeile 2):

| Spalte | Bezeichnung | Inhalt / Excel-Formel |
| :--- | :--- | :--- |
| **A** | Spieltag | `1` |
| **B** | Gegner | `FC Botoșani` |
| **C** | Formation | `4-4-2 Raute` |
| **D** | Eigener xG | `2,40` |
| **E** | Gegner xG | `0,85` |
| **F** | Gegner Saison-xG For | `28,50` |
| **G** | Gegner Saison-xG Against | `23,84` |
| **H** | Gegner Spiele | `21` |
| **I** | Expected xG For | `=(G2-D2)/(H2-1)` |
| **J** | Expected xG Against | `=(F2-E2)/(H2-1)` |
| **K** | Offensiv-Delta | `=D2-I2` |
| **L** | Defensiv-Delta | `=J2-E2` |
| **M** | Netto-Delta | `=K2+L2` |

---

## 5. Auswertung & Entscheidungslogik

Nach einer ausreichenden Stichprobe (ca. 20 Ligaspiele insgesamt bzw. mindestens 5 Spiele pro Formation) berechnest du die Durchschnittswerte der Spalten **K**, **L** und **M** gruppiert nach Formation (z. B. mit `MITTELWERTWENN` oder einer Pivot-Tabelle).

### Interpretation der Ergebnisse
1. **Streichkandidat eliminieren:** Die Formation mit dem schlechtesten bereinigten Netto-Delta ($\Delta \text{xG}_{\text{net}}$) wird aus den Taktik-Slots entfernt.
2. **Situative Spezialisierung:**
   * Eine Formation mit neutralem oder leicht negativem Delta, die hauptsächlich gegen Top-Gegner und auswärts getestet wurde (im Video das 3-5-2), behältst du gezielt für schwierige Auswärtsspiele und Favoriten.
   * Die Formation mit dem höchsten positiven Netto-Delta (im Video die 4-4-2 Raute) wird deine Standard-Formation für Heimspiele und Partien auf Augenhöhe oder als Favorit.
3. **Validierungs-Loop:** Aktualisiere nach weiteren 9–10 Spieltagen die Saisonwerte der Gegner (Spalten F, G, H), da sich deren Saison-Durchschnitt über mehr Spiele stabilisiert, und überprüfe, ob deine taktische Aufgabenteilung weiterhin aufgeht.

---

## 6. Tipp für den schnellen Daten-Export aus FM
Um die Werte nicht manuell abtippen zu müssen:
1. Erstelle in Football Manager unter *Liga $\rightarrow$ Statistiken $\rightarrow$ Team-Übersicht* eine benutzerdefinierte Ansicht, die neben den gespielten Partien die Spalten **xG** und **xG gegen** anzeigt.
2. Drücke `Strg + P` (bzw. `Cmd + P` auf Mac) und wähle **Webseite (HTML)** als Exportformat.
3. Öffne die HTML-Datei direkt in Excel oder importiere sie über *Daten $\rightarrow$ Aus dem Web/HTML*, um die Gegnerwerte per `SVERWEIS` / `XVERWEIS` automatisch in deine Spieltags-Tabelle zu ziehen.