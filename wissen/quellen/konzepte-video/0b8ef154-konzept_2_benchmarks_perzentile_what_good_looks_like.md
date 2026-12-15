# Data-Analytics-Konzept: Benchmarks & Perzentil-Ränge ("What Good Looks Like")

Basierend auf MustermannFMs Video *"What Good Looks Like in FM27"* (inspiriert von FMStags Analysen) löst dieser Ansatz das größte Problem beim Scouting und der Kaderbewertung mit Zahlen: **Eine isolierte Statistik ist wertlos, wenn du nicht weißt, was in der Match-Engine von FM als "durchschnittlich", "gut" oder "Weltklasse" gilt.**

---

## 1. Warum absolute Rohwerte täuschen

Ein Innenverteidiger mit $88\,\%$ Passquote klingt auf den ersten Blick stark – in der Match-Engine von FM27 liegt der Durchschnitt für Innenverteidiger jedoch oft schon bei rund $90\,\%$. Umgekehrt sind $2{,}5$ erfolgreiche Dribblings pro 90 Minuten bei einem Flügelspieler bereits Spitzenklasse.

Mustermann nutzt deshalb **positionsabhängige Perzentil-Verteilungen** über einen großen Spielerpool (mehrere Top- und Sub-Ligen kombiniert), um feste Schwellenwerte zu definieren.

---

## 2. Aufbau deines eigenen Referenz-Systems (Perzentil-Tabellen)

Du kannst dir für deine eigene Spielwelt (oder spezifisch für deine aktuelle Liga) in wenigen Minuten eine eigene Benchmark-Matrix bauen:

### Schritt 1: Stichprobe ziehen
* Exportiere über die Spielersuche (mit aktiviertem Haken bei *Spieler im Scouting-Bereich* oder via Datenbank-Ansicht) alle Spieler einer Liga oder Ligen-Gruppe mit **mindestens 450–600 Spielminuten**.
* Trenne die Daten strikt nach **Hauptpositionen** (TW, IV, AV, DM/ZM, OM/Flügel, ST).

### Schritt 2: Die 5 Benchmark-Stufen berechnen
Nutze in Excel oder Google Sheets die Funktion `QUANTIL.INKL(Bereich; k)` (engl. `PERCENTILE.INC`), um für jede relevante Metrik pro Position fünf Schwellenwerte zu berechnen:

| Stufe | Perzentil ($k$) | Excel-Formel | Bedeutung für deine Bewertung |
| :--- | :--- | :--- | :--- |
| **Schwach** | 20. Perzentil (`0,20`) | `=QUANTIL.INKL(D$2:D$500; 0,20)` | Gehört zu den schwächsten $20\,\%$ auf dieser Position. |
| **Unterdurchschnittlich** | 35. Perzentil (`0,35`) | `=QUANTIL.INKL(D$2:D$500; 0,35)` | Solider Backup, aber unter Liga-Schnitt. |
| **Durchschnitt (Median)** | 50. Perzentil (`0,50`) | `=QUANTIL.INKL(D$2:D$500; 0,50)` | Exakter Liga-Durchschnitt. |
| **Gut (Stammspieler-Niveau)** | 75. Perzentil (`0,75`) | `=QUANTIL.INKL(D$2:D$500; 0,75)` | Besser als 3 von 4 Spielern auf dieser Position. |
| **Elite / herausragend** | 90. Perzentil (`0,90`) | `=QUANTIL.INKL(D$2:D$500; 0,90)` | Top-$10\,\%$-Wert – klarer Unterschiedsspieler. |

---

## 3. Die wichtigsten Kern-Metriken pro Positionsgruppe (alle pro 90 Min.)

Damit deine Tabelle übersichtlich bleibt, empfiehlt es sich, pro Position nur **4 bis 5 aussagekräftige Kern-Metriken** zu tracken:

* **Torhüter:**
  * Verhinderte Tore pro 90 Min. ($\text{xG}_{\text{prevented}} / 90$)
  * Gehaltene Schüsse in % ($\text{Save \%}$)
  * Angekommene Pässe pro 90 Min. (für mitspielende Torhüter)
* **Innenverteidiger:**
  * Gewonnene Kopfballduelle pro 90 Min. & Kopfballquote in %
  * Balleroberungen + abgefangene Bälle pro 90 Min. ($\text{Tackles} + \text{Interceptions} / 90$)
  * Progressive Pässe pro 90 Min. & Passquote in %
* **Außenverteidiger / Schienenspieler:**
  * Progressive Pässe + Dribblings pro 90 Min.
  * Schlüsselpässe (*Key Passes*) + $\text{xA}$ pro 90 Min.
  * Tackles + Interceptions pro 90 Min.
* **Zentrales & Defensives Mittelfeld:**
  * Progressive Pässe pro 90 Min. & Passquote in %
  * Balleroberungen (Gewonnene Zweikämpfe + Interceptions) pro 90 Min.
  * Ballverluste (*Possession Lost*) pro 90 Min. *(Niedriger ist besser!)*
* **Offensives Mittelfeld & Flügel:**
  * $\text{np-xG} + \text{xA}$ pro 90 Min.
  * Schlüsselpässe (*Open Play Key Passes*) pro 90 Min.
  * Erfolgreiche Dribblings pro 90 Min. & Ballkontakte im gegnerischen Strafraum
* **Stürmer:**
  * $\text{np-xG}$ pro 90 Min. & $\text{np-xG}$ pro Schuss ($\text{xG}/\text{Shot}$ als Maß für Chancenqualität)
  * Schüsse aufs Tor in %
  * $\text{xA}$ pro 90 Min. (für mitspielende Stürmer)

---

## 4. Praxis-Workflow: Die "Ampel-Scouting-Ansicht"

1. Lege dir die berechneten Perzentil-Werte (z. B. das 75. und 90. Perzentil deiner Liga) als Referenz-Zeile ganz oben in deine Scouting-Tabelle.
2. Nutze **Bedingte Formatierung** (*Conditional Formatting*) in Excel/Sheets:
   * **Dunkelgrün:** Wert $\ge$ 90. Perzentil
   * **Hellgrün:** Wert $\ge$ 75. Perzentil
   * **Gelb/Neutral:** 40. bis 74. Perzentil
   * **Rot:** Wert $<$ 35. Perzentil
3. **Der Vorteil:** Wenn du einen 19-jährigen Nachwuchsspieler aus einer schwächeren Liga scoutest und seine Werte bereits im **75.+ Perzentil** deiner aktuellen Liga liegen, hast du einen sofortigen, datengestützten Transfertreffer gefunden – völlig unabhängig davon, wie viele Sterne dein Scout ihm gibt.