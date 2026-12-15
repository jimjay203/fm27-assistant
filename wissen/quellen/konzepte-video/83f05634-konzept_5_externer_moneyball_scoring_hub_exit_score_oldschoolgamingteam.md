# Data-Analytics-Konzept: Externer Moneyball Scoring-Hub & Exit-Score

Basierend auf dem Video *"Mein FM27 Moneyball Data Hub: Datenscouting & Kaderanalyse"* von **OldSchoolGamingTeam** überträgt dieser Ansatz professionelle Kaderplanung in ein externes Scoring-Modell. Statt Spielern nach starren Attributen oder subjektiven Scout-Sternen zu vertrauen, werden **reale Leistungsdaten pro 90 Minuten**, **Taktik-Gewichtungen**, **Liganiveau-Faktoren** und ein **Exit-Score (Verkaufsindikator)** miteinander verrechnet.

---

## 1. Daten-Pipeline (FM27 Exporter)

1. **Export aus FM27:** Nutze den *FM27 Exporter*-Mod (Auslösen per `F8` in benutzerdefinierten Spieler- und Kaderansichten), um HTML-Tabellen deiner eigenen Mannschaft sowie relevanter Scouting-Ligen zu erzeugen.
2. **Import in Excel / Google Sheets / Web-App:** Lade die exportierten Tabellen in ein zentrales Dashboard, das zwischen **Kaderanalyse (Ist-Bestand)** und **Kaufberater (Transfermarkt)** trennt.
3. **Mindest-Stichprobe:** Filtere konsequent alle Spieler heraus, die weniger als **450–600 Spielminuten** absolviert haben, um Verzerrungen durch Kurzeinsätze zu vermeiden.

---

## 2. Taktik-gewichteter Leistungs-Score (Rollen-Fit)

Ein Innenverteidiger in einem tiefen Abwehrblock benötigt andere statistische Stärken als ein Innenverteidiger in einem hohen Gegenpressing-System. Deshalb wird jede Metrik pro 90 Minuten erst normalisiert (z. B. auf eine Skala von $0$ bis $100$) und anschließend mit einem **Taktik-Gewichtungsfaktor ($w_i$)** multipliziert:

$$
\text{Leistungs-Score} = \frac{\sum_{i=1}^{n} \left( \text{Norm-Metrik}_i \cdot w_i \right)}{\sum_{i=1}^{n} w_i}
$$

### Beispiel: Gewichtung für Innenverteidiger nach Spielstil

| Metrik (pro 90 Min.) | Gewicht: Gegenpressing / Ballbesitz | Gewicht: Tiefer Block / Konter |
| :--- | :---: | :---: |
| **Progressive Pässe & Dribblings** | $30\,\%$ | $10\,\%$ |
| **Passquote (%)** | $25\,\%$ | $15\,\%$ |
| **Abgefangene Bälle & Pressing-Aktionen** | $25\,\%$ | $20\,\%$ |
| **Kopfballquote (%) & geblockte Schüsse** | $20\,\%$ | $55\,\%$ |

---

## 3. Der Liga-Tier-Faktor (Vergleichbarkeit über Ligen hinweg)

Ein Stürmer mit $0{,}75\text{ np-xG/90}$ in der 3. Liga ist nicht automatisch genauso stark wie ein Stürmer mit $0{,}55\text{ np-xG/90}$ in der Bundesliga. Um Transfers aus unterklassigen oder ausländischen Ligen fair einzustufen, wird der roh berechnete Leistungs-Score mit einem **Liga-Multiplikator ($F_{\text{Liga}}$)** skaliert:

$$
\text{Bereinigter Score} = \text{Leistungs-Score} \cdot F_{\text{Liga}}
$$

* **Tier 1 (Top-5-Ligen / Champions League):** $F_{\text{Liga}} = 1{,}00$
* **Tier 2 (2. Bundesliga, Eredivisie, Portugal, Belgien):** $F_{\text{Liga}} = 0{,}85$
* **Tier 3 (3. Liga, kleinere europäische 1. Ligen):** $F_{\text{Liga}} = 0{,}70$
* **Tier 4 (Regionalliga / Semi-Pro):** $F_{\text{Liga}} = 0{,}55$

*(Tipp: Orientiert euch bei der Abstufung an den UEFA-Klubkoeffizienten oder der Reputations-Rangliste der Ligen im Spiel.)*

---

## 4. Der Exit-Score (Kader-Bereinigung & Verkaufslogik)

Ein zentrales Element des Moneyball-Hubs ist die datengestützte Entscheidung, **wann ein eigener Spieler verkauft werden muss**, bevor sein Marktwert verfällt oder sein Gehalt das Budget blockiert.

Der **Exit-Score** (Skala $0$ bis $100$ – je höher, desto dringender ein Verkauf) kombiniert vier Faktoren:

1. **Preis-Leistungs-Verhältnis (Gehalt vs. Output):** Liegt das Gehalt im oberen Drittel des Kaders, der Leistungs-Score aber unter dem Positions-Median?
2. **Alterskurve:** Überschreitet der Spieler die physische Peak-Grenze (z. B. $\ge 29$ Jahre bei Feldspielern, $\ge 32$ bei Torhütern), während ein günstigeres Talent mit ähnlichem Score bereitsteht?
3. **Vertragslaufzeit:** Weniger als 18 Monate Restvertrag ohne geplante Verlängerung (letztes Fenster für eine hohe Ablöse).
4. **Marktwert-Peak:** Hat der Spieler nach einer statistischen Ausreißer-Saison (z. B. $18$ Tore bei nur $10{,}5\text{ xG}$) seinen maximalen Marktwert erreicht? $\rightarrow$ *Sell High!*

---

## 5. Der Kaufberater (Budget- & Gehalts-Effizienz)

Für Neuzugänge berechnet das Tool den **Value-for-Money-Index**:

$$
\text{Transfer-Effizienz} = \frac{\text{Bereinigter Score}}{\text{Geschätzte Ablöse (in Mio.)} + \left(\text{Jahresgehalt (in Mio.)} \cdot \text{Vertragsjahre}\right)}
$$

So filterst du auf einen Blick die Spieler heraus, die dir den **höchsten statistischen Output pro investiertem Euro Gesamtbelastung** liefern.