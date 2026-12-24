/* Kaderplaner V2: Seiten über den Hash (#/lage, #/befund/<id>, #/entwicklung/<uid>, #/kaderplan, #/markt/<slot>,
   #/schatten/<slot>, #/spieler/<uid>/<slot>, #/daten, #/hilfe/<anker>). Daten: /api/v2/* (scripts/lage.py) und die bestehende API. */
"use strict";
const $ = (s, w = document) => w.querySelector(s);
const esc = (t) => String(t ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
const zahl = (v, n = 0, vz = false) => (v == null ? "–" : (vz && v > 0 ? "+" : "") + v.toLocaleString("de-DE", { minimumFractionDigits: n, maximumFractionDigits: n }).replace("-", "−"));
const datum = (d) => (/^\d{4}-\d{2}-\d{2}/.test(d || "") ? `${d.slice(8, 10)}.${d.slice(5, 7)}.${d.slice(0, 4)}` : d || "–");
const geld = (v) => (v == null ? "–" : v >= 1e6 ? `${zahl(v / 1e6, 1)} Mio €` : `${zahl(v / 1e3)} Tsd. €`);
const cache = {};
let lauf = 0; // verwirft Antworten, wenn inzwischen eine andere Seite offen ist

async function api(pfad, body) {
  const r = await fetch(pfad, body === undefined ? {} : { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) })
    .catch(() => { throw Object.assign(new Error("Der Kaderplaner läuft nicht. Starte ihn über „Kaderplaner starten“ und lade die Seite neu."), { offline: true }); });
  const j = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(typeof j.detail === "string" ? j.detail : `Der Server meldet Fehler ${r.status}.`);
  return j;
}
const holen = (teil) => (cache[teil] ??= api(`/api/v2/${teil}`).catch((e) => { delete cache[teil]; throw e; }));
function meldung(text, fehler = false) {
  const m = $("#meldung"); m.hidden = !text; m.textContent = text || ""; m.classList.toggle("fehler", fehler);
}

// ---------------------------------------------------------------- Bausteine
const marke = (art, t) => `<span class="marke ${art}">${esc(t)}</span>`;
const spielerLink = (u, name, slot = "") => `<a href="#/spieler/${u}${slot ? "/" + encodeURIComponent(slot) : ""}">${esc(name)}</a>`;
const pos = (slot, art) => `<span class="pos ${esc(art || slot.split(" ")[0])}">${esc(slot)}</span>`;
const noteArt = (n, g) => (n == null ? "" : n >= g.note.gut ? "gut" : n >= g.note.mittel ? "mittel" : "schlecht");
const note = (n, g) => `<span class="note ${noteArt(n, g)}">${zahl(n, 2)}</span>`;
const scoreArt = (v) => (v == null ? "" : v >= 66 ? "gut" : v >= 40 ? "mittel" : "schlecht");
const score = (v) => `<span class="note ${scoreArt(v)}">${zahl(v)}</span>`;
const hilfe = (anker, text) => `<a class="klein" href="#/hilfe/${anker}">${text}</a>`;
function keyBalken(k, g) {
  if (!k) return "–";
  const a = k.ok / k.n;
  return `<div class="mitbalken"><div class="balken"><b class="${a >= g.eignung.passt ? "gut" : a >= g.eignung.nah ? "mittel" : "schlecht"}" style="width:${a * 100}%"></b></div><span class="fest">${k.ok} von ${k.n}</span></div>`;
}
/** spalten: [Titel, Zeile -> HTML, Klasse?]; zeile.link macht die ganze Zeile klickbar */
function tabelle(spalten, zeilen, link, gewaehlt) {
  if (!zeilen.length) return '<p class="leise">Keine Einträge.</p>';
  return `<div class="rollbar"><table><thead><tr>${spalten.map(([t, , k]) => `<th scope="col" class="${k || ""}">${t}</th>`).join("")}</tr></thead><tbody>${zeilen.map((z) =>
    `<tr${link ? ` data-link="${esc(link(z))}"` : ""}${gewaehlt?.(z) ? ' class="gewaehlt"' : ""}>${spalten.map(([, f, k]) => `<td class="${k || ""}">${f(z)}</td>`).join("")}</tr>`).join("")}</tbody></table></div>`;
}
const ART = { TW: "TW", IV: "IV", AV: "FV", FV: "FV", DM: "DM", ZM: "DM", OM: "OM", AS: "AS", FL: "FL", ST: "ST" };

// ---------------------------------------------------------------- Lage
function kennzahl(titel, wert, text) {
  return `<div class="karte kennzahl"><span class="leise klein">${titel}</span><span class="zahl">${wert}</span><span class="klein">${text}</span></div>`;
}
function feld(L) {
  const auf = new Set(L.befunde.filter((b) => b.slot).map((b) => b.slot));
  const karten = L.feld.map((s) => {
    const p = s.spieler, b = L.befunde.find((x) => x.slot === s.slot);
    const ziel = b ? `#/befund/${b.id}` : p ? `#/spieler/${p.uid}/${encodeURIComponent(s.slot)}` : "#/markt/" + encodeURIComponent(s.slot);
    return `<a class="slot ${auf.has(s.slot) ? "auffaellig" : ""}" href="${ziel}" style="left:${Math.min(88, Math.max(12, s.x))}%;top:${s.y}%">
      <div class="rolle pos ${ART[s.position] || ""}" style="border-radius:0;text-align:left"><span>${esc(s.slot)}</span><span>${p ? `${p.starts} Starts` : ""}</span></div>
      <div class="wer"><span>${p ? esc(p.name) : "keine Daten"}</span>${p ? note(p.note, L.grenzen) : ""}</div>
      <div class="was">${esc(s.mit)} / ${esc(s.ohne)}</div></a>`;
  }).join("");
  return `<div class="rollbar"><div class="feld"><i class="mitte"></i><i class="kreis"></i><i class="oben"></i><i class="unten"></i>${karten}</div></div>`;
}
async function seiteLage() {
  const L = await holen("lage"), li = L.liga, n = L.naechste, g = L.grenzen;
  const leer = (t) => `<p class="leise">${L.pflichtspiele || li.xg != null ? t : "Ohne Spieldaten ist keine Aussage möglich. Was fehlt, steht unter <a href='#/daten'>Daten</a>."}</p>`;
  const kz = [];
  if (li.platz) kz.push(kennzahl(`${esc(li.name)}, ${li.spiele} Spiele`, `Platz ${li.platz}`, `${li.punkte} Punkte, ${li.siege}-${li.remis}-${li.niederlagen}`));
  if (li.xg != null) {
    kz.push(kennzahl("Tore / xG", `${li.tore} / ${zahl(li.xg, 2)}`, `xG-Rang ${li.xg_rang} von ${li.teams}`));
    kz.push(kennzahl("Gegentore / xGA", `${li.gegentore} / ${zahl(li.xga, 2)}`, `xGA-Rang ${li.xga_rang}, ${zahl(li.gegentore - li.xga, 1, true)} Tore gegenüber Erwartung`));
    kz.push(kennzahl("Punkte / xPunkte", `${li.punkte} / ${zahl(li.xpunkte, 2)}`, `${zahl(li.punkte - li.xpunkte, 1, true)} gegenüber Erwartung`));
  }
  return `<div><h1>Wo stehen wir?</h1><p class="leise">${n.length ? `Nächstes Pflichtspiel: ${esc(n[0].gegner)} (${esc(n[0].ort)}) am ${datum(n[0].datum)}. Danach ${n.slice(1, 4).map((s) => `${esc(s.gegner)} (${esc(s.ort)})`).join(", ")}.` : "Spielplan fehlt: im Spiel den Kalender öffnen, F3 drücken, dann „Alles aktualisieren“."}</p></div>
  ${kz.length ? `<div class="raster vier">${kz.join("")}</div>` : `<div class="karte"><p>Ligawerte fehlen. Im Spiel die xG-Tabelle öffnen und F3 drücken, dann hier „Alles aktualisieren“.</p></div>`}
  <div class="raster lage"><div class="stapel"><section class="taktik"><div class="reihe zwischen"><h2>${esc(L.formation)}</h2><span class="klein leise">Stand der Rollen: ${esc(L.taktik)}</span></div>
    <p class="klein leise">${L.pflichtspiele ? `Meist gespielte Elf aus ${L.pflichtspiele} Pflichtspielen dieser Saison. Zahl: Ø Note. Rot umrandet: dazu gibt es einen Befund. Spieler anklicken für Details.` : "Noch kein Mitschnitt eines Pflichtspiels ausgewertet. Deshalb sind nur die Rollen zu sehen."}</p>
    ${feld(L)}
    <p class="klein reihe"><span class="note gut">ab ${zahl(g.note.gut, 1)}</span><span class="note mittel">ab ${zahl(g.note.mittel, 1)}</span><span class="note schlecht">darunter</span></p></section>
    <section class="karte"><h2>Offene Entscheidungen</h2>${L.entscheidungen.map((e) => `<div class="punkt"><p><b>${esc(e.bereich)}, ${datum(e.datum)}:</b> ${esc(e.entscheidung)}</p><p class="klein leise">Prüfen: ${esc(datum(e.pruefen))}</p></div>`).join("") || '<p class="leise">Keine offen.</p>'}</section></div>
  <div class="stapel">
    <section class="karte"><h2>Was funktioniert</h2>${L.staerken.map((s) => `<div class="punkt"><h3>${esc(s.titel)}</h3><p>${esc(s.text)}</p><div class="reihe">${marke("gut", s.hebel)}${s.uid ? spielerLink(s.uid, "Spieler ansehen") : ""}</div></div>`).join("") || leer("Noch keine Auffälligkeit nach oben.")}</section>
    <section class="karte"><h2>Was nicht funktioniert</h2>${L.befunde.map((b, i) => `<div class="punkt"><h3>${i + 1}. ${esc(b.titel)}</h3><p>${esc(b.text)}</p><div class="reihe">${marke(i ? "mittel" : "schlecht", b.hebel)}<a href="#/befund/${b.id}">Ursache und Möglichkeiten</a></div></div>`).join("") || leer("Kein Befund über den Schwellen.")}
      ${hilfe("befunde", "Wie Befunde entstehen")}</section>
  </div></div>`;
}

// ---------------------------------------------------------------- Befund
function matrix(m, g) {
  const lo = 0.3, x = (e) => Math.max(1, Math.min(97, ((e - lo) / (1.04 - lo)) * 100)), tx = x(g.eignung.passt);
  // Beschriftung ohne Überdeckung: rechts, links, dann in Schritten nach oben oder unten versetzt (Maße in px bei 640 × 350)
  const boxen = [[0, 0, 190, 44], [450, 0, 640, 44], [0, 306, 190, 350], [450, 306, 640, 350]];
  const punkte = m.map((p) => ({ p, px: x(p.eignung), py: Math.max(5, Math.min(93, p.score)) }));
  punkte.forEach((q) => { const cx = q.px * 6.4, cy = 350 - q.py * 3.5; boxen.push([cx - 7, cy - 7, cx + 7, cy + 7]); });
  const wert = punkte.map(({ p, px, py }, i) => {
    const cx = px * 6.4, cy = 350 - py * 3.5, b = p.name.length * 7.4;
    let wahl = null;
    for (const dy of [0, -16, 16, -32, 32, -48, 48]) for (const links of [false, true]) {
      const x0 = links ? cx - 12 - b : cx + 12, box = [x0, cy - 8 + dy, x0 + b, cy + 8 + dy];
      if (!wahl && x0 > 2 && x0 + b < 638 && !boxen.some((k) => box[0] < k[2] && box[2] > k[0] && box[1] < k[3] && box[3] > k[1])) wahl = { links, dy, box };
    }
    wahl ??= { links: px > 60, dy: 0, box: [0, 0, 0, 0] };
    boxen.push(wahl.box);
    return `<div class="wert ${i ? "" : "erster"}" style="left:${px}%;bottom:${py}%"><i></i><span style="${wahl.links ? "right" : "left"}:.8rem;margin-top:${wahl.dy}px">${esc(p.name)}</span></div>`;
  }).join("");
  return `<div class="matrix"><em style="left:0;right:0;bottom:${g.leistung_score}%;border-top-width:1px"></em><em style="top:0;bottom:0;left:${tx}%;border-left-width:1px"></em>
    <div class="ecke" style="left:.7rem;top:.5rem"><b>liefert, Attribute dünn</b><br><span class="leise">beobachten, Ersatz planen</span></div><div class="ecke rechts" style="right:.7rem;top:.5rem"><b>passt und liefert</b><br><span class="leise">behalten</span></div>
    <div class="ecke" style="left:.7rem;bottom:.5rem"><b>passt nicht</b><br><span class="leise">ersetzen</span></div><div class="ecke rechts" style="right:.7rem;bottom:.5rem"><b>passt, liefert nicht</b><br><span class="leise">Form, Taktik oder Pech</span></div>${wert}</div>
  <p class="klein leise">Nach rechts: mehr Key-Attribute über der Schwelle (Eignung). Nach oben: besserer Rollen-Score (Leistung). Rot: der aktuelle Stammspieler.</p>`;
}
function befundSpieler(b, g) {
  const tw = b.id === "gegentore";
  return tabelle([
    ["Spieler", (z) => `${spielerLink(z.uid, z.name, b.slot)} <span class="leise">${zahl(z.alter)}</span>`],
    ["Starts hier", (z) => zahl(z.starts), "rechts"], ["Minuten", (z) => zahl(z.minuten), "rechts"], ["Ø Note", (z) => note(z.note, g)],
    ...(tw ? [["xGP je Saison", (z) => z.xgp_verlauf.map((x) => `<div class="fest"><b>${zahl(x.xgp, 2, true)}</b> <span class="leise klein">in ${zahl(x.minuten)} Min. (${esc(x.saison)})</span></div>`).join("") || "–"]]
      : [["Tore", (z) => zahl(z.tore), "rechts"], ["Vorlagen", (z) => zahl(z.vorlagen), "rechts"], ["xG", (z) => zahl(z.xg, 2), "rechts"]]),
    ["Score", (z) => score(z.score)], ["Key-Attribute", (z) => keyBalken(z.key, g)]], b.spieler);
}
const STATUS = { vorschlag: ["gut", "Vorschlag"], kombinieren: ["gut", "zusätzlich"], "möglich": ["mittel", "möglich"], danach: ["mittel", "danach"], zuletzt: ["leise", "zuletzt"] };
async function seiteBefund(id) {
  const L = await holen("lage"), b = L.befunde.find((x) => x.id === id), g = L.grenzen;
  if (!b) return `<h1>Befund nicht mehr aktuell</h1><p><a href="#/lage">Zurück zur Lage</a></p>`;
  const schritt = (n, h, inhalt) => `<section class="karte"><div class="reihe"><span class="schritt">${n}</span><h2>${h}</h2></div>${inhalt}</section>`;
  const gt = b.gegentore, l = b.log;
  const sehen = (b.spieler.length ? befundSpieler(b, g) : "") + (gt ? `<p><b>Entstehung der ${gt.tore.length} Gegentore</b> in ${gt.spiele} Pflichtspielen: ${Object.entries(gt.arten).map(([k, v]) => `${v} ${esc(k)}`).join(", ")}. „Standard“ umfasst auch Einwürfe. ${hilfe("gegentore", "Wie gezählt wird")}</p>
    <details><summary>Alle Gegentore</summary>${tabelle([["Datum", (z) => datum(z.datum), "fest"], ["Gegner", (z) => esc(z.gegner)], ["Minute", (z) => esc(z.minute)], ["Art", (z) => esc(z.art)], ["Auslöser", (z) => esc(z.ausloeser)]], gt.tore)}</details>` : "");
  setTimeout(() => $("#logform")?.addEventListener("submit", logSenden));
  return `<div><p><a href="#/lage">Zurück zur Lage</a></p><h1>${esc(b.titel)}</h1><p>${esc(b.text)}</p></div>
  ${schritt(1, "Was ist zu sehen?", sehen)}
  <div class="raster zwei">${schritt(2, "Woran liegt es?", `<p>${esc(b.ursache)}</p>${b.matrix.length ? matrix(b.matrix, g) : ""}`)}
  ${schritt(3, "Was spricht dagegen?", `<ul>${b.gegen.map((x) => `<li>${esc(x)}</li>`).join("")}</ul>`)}</div>
  ${schritt(4, "Was können wir tun?", tabelle([["Möglichkeit", (o) => `<b>${esc(o.titel)}</b>`], ["Dafür", (o) => esc(o.dafuer) || "–"], ["Dagegen", (o) => esc(o.dagegen)], ["", (o) => marke(...STATUS[o.status])]], b.optionen))}
  ${schritt(5, "Entscheiden und messen", `<p class="leise">Der Eintrag ist ein Vorschlag. Ändere ihn, bevor du ihn ins Log übernimmst.</p><form id="logform" class="formular" data-heute="${esc(L.heute)}">
    <input type="hidden" name="bereich" value="${esc(l.bereich)}"><label>Entscheidung<textarea name="entscheidung" rows="2" required>${esc(l.entscheidung)}</textarea></label>
    <label>Woran messen wir es?<textarea name="kriterium" rows="2" required>${esc(l.kriterium)}</textarea></label><label>Prüfen am<input name="pruefen" value="${esc(l.pruefen)}" required></label>
    <div><button class="primaer">Ins Log übernehmen</button></div></form>`)}`;
}
async function logSenden(e) {
  e.preventDefault();
  const f = e.target, knopf = $("button", f); knopf.disabled = true;
  try {
    await api("/api/v2/log", { datum: f.dataset.heute, ...Object.fromEntries(new FormData(f)) });
    delete cache.lage; knopf.textContent = "Im Log eingetragen"; meldung("Die Entscheidung steht jetzt in log.md und auf der Seite Lage.");
  } catch (err) { knopf.disabled = false; meldung(err.message, true); }
}

// ---------------------------------------------------------------- Entwicklung
const TREND = { "wächst": "gut", knapp: "mittel", stagniert: "schlecht", neu: "leise" };
function linie(v) {
  if (v.length < 2) return '<p class="leise">Für eine Kurve fehlen mindestens zwei Stände.</p>';
  const t = v.map((p) => +new Date(p.datum)), w = v.map((p) => p.index), lo = Math.min(...w), sp = Math.max(0.4, Math.max(...w) - lo);
  const x = (i) => 40 + ((t[i] - t[0]) / (t[t.length - 1] - t[0])) * 390, y = (i) => 120 - ((w[i] - lo) / sp) * 85;
  let letzte = -99; // Beschriftung nur, wo Platz ist; der jüngste Stand immer
  const zeigen = v.map((_, i) => i).reverse().filter((i) => { if (i === v.length - 1 || letzte - x(i) >= 58) { letzte = x(i); return true; } return false; });
  return `<svg class="diagramm" viewBox="0 0 470 160" role="img" aria-label="Ability-Index von ${zahl(w[0], 2)} am ${datum(v[0].datum)} bis ${zahl(w[w.length - 1], 2)} am ${datum(v[v.length - 1].datum)}">
    <polyline points="${v.map((_, i) => `${x(i)},${y(i)}`).join(" ")}" fill="none" stroke="var(--taktik-rand)" stroke-width="3"/>${v.map((p, i) => `<circle cx="${x(i)}" cy="${y(i)}" r="4" fill="var(--taktik-rand)"/>${zeigen.includes(i)
      ? `<text x="${x(i)}" y="${y(i) - 11}" text-anchor="middle">${zahl(p.index, 2)}</text><text class="achse" x="${x(i)}" y="150" text-anchor="middle">${datum(p.datum).slice(0, 6)}${p.datum.slice(2, 4)}</text>` : ""}`).join("")}</svg>`;
}
function luecken(k, schwelle) {
  if (!k?.fehlt.length) return k ? "<p>Alle Key-Attribute liegen über der Schwelle.</p>" : "";
  return [...k.fehlt].sort((a, b) => a.wert - b.wert).map((a) => `<div class="mitbalken"><span style="width:10.5rem">${esc(a.attribut)}</span><div class="balken"><b class="${a.wert >= schwelle - 3 ? "mittel" : "schlecht"}" style="width:${a.wert * 5}%"></b><s style="left:${schwelle * 5}%"></s></div><span class="fest"><b>${zahl(a.wert)}</b> / ${schwelle}</span></div>`).join("");
}
let entwFilter = "alle";
async function seiteEntwicklung(uid) {
  const [E, L] = await Promise.all([holen("entwicklung"), holen("lage")]), g = L.grenzen;
  const stufen = ["bereit", "nah dran", "Entwicklung"];
  const liste = E.spieler.filter((s) => entwFilter === "alle" || s.stufe === entwFilter);
  const s = E.spieler.find((x) => x.uid === uid) || liste[0];
  const bereit = E.spieler.filter((x) => x.stufe === "bereit"), nah = E.spieler.filter((x) => x.stufe === "nah dran");
  const satz = (l) => l.map((x) => esc(x.name)).join(", ");
  setTimeout(() => $("#stufe")?.addEventListener("change", (e) => { entwFilter = e.target.value; zeigen(); }));
  const regel = E.regel, letzte = s && s.verlauf.length > 1 ? s.verlauf.slice(-2) : null;
  return `<div class="reihe zwischen"><div><h1>Wer wächst in die erste Elf hinein?</h1><p>${bereit.length ? `Nach Attributen bereit: ${satz(bereit)}.` : "Noch ist kein Talent nach Attributen bereit."} ${nah.length ? `Nah dran: ${satz(nah)}.` : ""}</p></div>
    <label>Zeigen<select id="stufe">${["alle", ...stufen].map((x) => `<option ${x === entwFilter ? "selected" : ""}>${x}</option>`).join("")}</select></label></div>
  <div class="raster breit"><section class="karte">${tabelle([
    ["Spieler", (z) => `<b>${esc(z.name)}</b> <span class="leise">${zahl(z.alter)}</span>`], ["Zielrolle", (z) => (z.slot ? pos(z.slot, ART[L.feld.find((f) => f.slot === z.slot)?.position]) : '<span class="leise">keine</span>')],
    ["Key-Attribute", (z) => keyBalken(z.key, g)], ["Index", (z) => zahl(z.verlauf.at(-1)?.index, 2), "rechts"],
    ["Zuwachs", (z) => `<b>${zahl(z.trend.delta, 2, true)}</b> <span class="leise klein">in ${zahl(z.trend.monate, 1)} Mon.</span>`, "fest"], ["Regel", (z) => marke(TREND[z.trend.urteil], z.trend.urteil)], ["Vorschlag", (z) => esc(z.vorschlag)]],
    liste, (z) => `#/entwicklung/${z.uid}`, (z) => s && z.uid === s.uid)}
    <p class="klein leise">Eigene Spieler bis ${regel.max_alter} Jahre, auch verliehene. Zeitraum ab ${datum(E.von)}, bei Neuzugängen ab dem ersten Stand. ${hilfe("entwicklung", "So wird bewertet")}</p></section>
  ${s ? `<div class="stapel"><section class="karte"><div><h2>${esc(s.name)}</h2><p class="leise">${zahl(s.alter)} Jahre, ${esc(s.position)}, Vertrag bis ${datum(s.vertrag)}</p></div>${linie(s.verlauf)}
    ${letzte ? `<p>Zuletzt ${zahl(letzte[1].index - letzte[0].index, 2, true)} zwischen ${datum(letzte[0].datum)} und ${datum(letzte[1].datum)}.</p>` : ""}
    <p><b>Vorschlag:</b> ${esc(s.vorschlag)}.</p>${spielerLink(s.uid, "Alle Werte des Spielers", s.slot || "")}</section>
    ${s.slot ? `<section class="karte"><h3>Was zur Rolle ${esc(s.slot)} fehlt</h3>${luecken(s.key, L.schwelle)}${s.vor_ihm ? `<p class="klein leise">Vor ihm: ${esc(s.vor_ihm.name)} (${zahl(s.vor_ihm.alter)})${s.vor_ihm.key ? ` mit ${s.vor_ihm.key.ok} von ${s.vor_ihm.key.n}` : ""}. Strich: Schwelle ${L.schwelle}.</p>` : ""}</section>`
      : '<section class="karte"><p>Für seine Position gibt es in der aktuellen Formation keinen Platz.</p></section>'}
    <section class="karte"><h3>So entscheidet die Regel</h3><p>Keine Leihe, solange das Training wirkt. Stagnation heißt: weniger als ${zahl(regel.stagnation_je_3_monate, 2)} Zuwachs in 3 Monaten.${s.trend.grenze ? ` Für ${zahl(s.trend.monate, 1)} Monate sind das ${zahl(s.trend.grenze, 2)}.` : ""}</p></section></div>` : ""}</div>`;
}

// ---------------------------------------------------------------- Vermerke: Kaufoption und „voll gescoutet“
const OPTION = { unbekannt: "nicht eingetragen", keine: "keine Kaufoption", option: "Kaufoption", pflicht: "Kaufpflicht" };
const TENDENZ = { offen: "offen", ziehen: "ziehen", nicht_ziehen: "nicht ziehen" };
const optionText = (v) => (!v || v.option === "unbekannt" ? "" : v.option === "keine" ? OPTION.keine
  : `${OPTION[v.option]}${v.betrag_mio == null ? "" : ` ${zahl(v.betrag_mio, 1)} Mio €`}${v.option === "option" ? `, Tendenz: ${TENDENZ[v.tendenz]}` : ""}`);
const auswahl = (name, werte, w, titel) => `<label>${titel}<select name="${name}">${Object.entries(werte).map(([k, t]) => `<option value="${k}" ${k === w ? "selected" : ""}>${t}</option>`).join("")}</select></label>`;
function leihForm(s) {
  const v = s.vermerk || { option: "unbekannt", tendenz: "offen" };
  return `<form class="reihe leihform" data-uid="${esc(s.uid)}" data-option="${esc(v.option)}">${auswahl("option", OPTION, v.option, "Vereinbarung")}
    <label class="betrag">Betrag (Mio €)<input name="betrag" inputmode="decimal" size="6" placeholder="unbekannt" value="${v.betrag_mio == null ? "" : esc(String(v.betrag_mio).replace(".", ","))}"></label>
    <span class="tendenz">${auswahl("tendenz", TENDENZ, v.tendenz, "Tendenz")}</span><button>Speichern</button></form>`;
}
async function leiheSpeichern(f) {
  const d = Object.fromEntries(new FormData(f)), roh = d.betrag.trim(), betrag = roh ? Number(roh.replace(",", ".")) : null;
  if (roh && !(betrag >= 0)) return meldung("Der Betrag muss eine Zahl in Mio € sein, zum Beispiel 4,5.", true);
  const knopf = $("button", f); knopf.disabled = true;
  try {
    const e = await api("/api/v2/leihe", { uid: f.dataset.uid, option: d.option, betrag_mio: betrag, tendenz: d.tendenz });
    delete cache.kaderplan; await zeigen(); meldung(`Gespeichert für ${e.name}: ${optionText(e) || OPTION.unbekannt}.`);
  } catch (err) { knopf.disabled = false; meldung(err.message, true); }
}
const scoutFeld = (uid, name, an) => `<label class="haken"><input type="checkbox" class="gescoutet" data-uid="${esc(uid)}" data-name="${esc(name)}" ${an ? "checked" : ""}><span>voll gescoutet</span></label>`;
async function scoutSetzen(k) {
  const an = k.checked, name = k.dataset.name; k.disabled = true;
  if (an) meldung(`Attribute von ${name} werden aus dem Spiel gelesen …`);
  try {
    const r = await api("/api/v2/gescoutet", { uid: k.dataset.uid, an });
    await zeigen();
    meldung(!an ? `Markierung bei ${name} entfernt. Es gelten wieder die Stufen.` : r.werte ? `${name} ist als voll gescoutet markiert, die Attribute sind jetzt genau.`
      : `${name} ist markiert. Die genauen Attribute folgen beim nächsten „Alles aktualisieren“ mit laufendem FM27.${r.hinweis ? ` (${r.hinweis})` : ""}`, an && !r.werte);
  } catch (err) { k.checked = !an; k.disabled = false; meldung(err.message, true); }
}
document.addEventListener("submit", (e) => { if (e.target.matches(".leihform")) { e.preventDefault(); leiheSpeichern(e.target); } });
document.addEventListener("change", (e) => {
  if (e.target.matches(".gescoutet")) scoutSetzen(e.target);
  else if (e.target.matches(".leihform [name=option]")) e.target.form.dataset.option = e.target.value;
});

// ---------------------------------------------------------------- Kaderplan
/** Gruppen mit zu wenigen Spielern, früheste Lücke zuerst */
const luecke = (K) => { const ab = (g) => g.fehlt.findIndex((x) => x > 0); return K.gruppen.filter((g) => ab(g) >= 0).sort((a, b) => ab(a) - ab(b)); };
async function seiteKaderplan() {
  const K = await holen("kaderplan");
  const wer = (s, k = "", i = 0) => `<div class="fest ${k}">${k === "neu" ? "+ " : ""}<a href="#/spieler/${s.uid}" style="color:inherit">${esc(s.name)}</a> <span class="leise">${zahl(s.alter == null ? null : s.alter + i)}${s.eigen === "leihe_ein" ? (s.bleibt && i ? ", Kauf" : ", Leihe") : ""}</span></div>`;
  const zelle = (i) => (g) => { const s = g.saisons[i]; return s.da.map((x) => wer(x, "", i)).join("") + s.neu.map((x) => wer(x, "neu", i)).join("") + s.weg.map((x) => wer(x, "weg", i)).join("") || '<span class="leise">niemand</span>'; };
  const lage = (g) => { const i = g.fehlt.findIndex((x) => x > 0); return i < 0 ? marke("gut", "gedeckt") : marke(i < 2 ? "schlecht" : "mittel", `${Math.max(...g.fehlt)} fehlt ab ${K.saisons[i]}`); };
  const offen = luecke(K);
  return `<div><h1>${offen.length ? `Lücken in den nächsten Saisons: ${esc(offen.map((g) => g.gruppe).join(", "))}` : "Alle Positionen sind über drei Saisons gedeckt"}</h1>
    <p>So sieht der Kader aus, wenn niemand verlängert, verkauft oder verpflichtet wird. Je Platz in der Elf sollen ${K.je_platz} Spieler da sein.</p></div>
  <section class="karte">${tabelle([["Position", (g) => `<b>${esc(g.gruppe)}</b><div class="leise klein">${g.slots.length} ${g.slots.length > 1 ? "Plätze" : "Platz"}, Soll ${g.soll}</div>`, "oben"], ...K.saisons.map((s, i) => [`${s}${i ? "" : " (heute)"}`, zelle(i), "oben"]),
    ["Lage", lage, "oben"], ["Wer könnte helfen", (g) => g.hilfe.map((h) => `<div class="fest">${spielerLink(h.uid, h.name, g.slots[0])} <span class="leise klein">${zahl(h.alter)}, ${zahl(h.eignung * 100)} % Key-Attribute</span></div>`).join("") || "–", "oben"]], K.gruppen)}
    <p class="klein leise">Durchgestrichen: geht vor dieser Saison. Grün mit Plus: kommt von einer Leihe zurück. Zahl: Alter in der jeweiligen Saison. „Kauf“: bleibt nach der Leihe, weil ihr die Option ziehen wollt oder kaufen müsst. ${hilfe("kaderplan", "So wird gezählt")}</p></section>
  ${K.leihen.length ? `<section class="karte"><h2>Leihspieler und Kaufoptionen</h2><p>Trage ein, was im Leihvertrag steht und wozu du neigst. Bei „ziehen“ und bei einer Kaufpflicht rechnet der Plan mit dem Spieler weiter.</p>${tabelle([
    ["Spieler", (s) => `${spielerLink(s.uid, s.name)} <span class="leise">${zahl(s.alter)}</span><div class="leise klein">Leihe bis ${datum(s.leihe_bis)}</div>`],
    ["Starts", (s) => zahl(s.starts), "rechts"], ["Minuten", (s) => zahl(s.minuten), "rechts"], ["Ø Note", (s) => zahl(s.note, 2), "rechts"], ["Marktwert", (s) => geld(s.wert), "rechts fest"], ["Vereinbarung und Tendenz", leihForm]], K.leihen)}
    ${K.leihen.some((s) => s.bleibt) ? `<p><b>Geplante Käufe:</b> ${zahl(K.kaufsumme_mio, 1)} Mio €${K.kauf_ohne_betrag ? `, dazu ${K.kauf_ohne_betrag} ohne eingetragenen Betrag` : ""}.</p>` : ""}</section>` : ""}
  <div class="raster zwei"><section class="karte"><h2>Fristen bis Sommer</h2>${tabelle([["Datum", (f) => datum(f.datum), "fest oben"], ["Wer", (f) => f.spieler.map((s) => `<div>${spielerLink(s.uid, s.name)}: ${esc(s.was)}${optionText(s.vermerk) ? ` (${esc(optionText(s.vermerk))})` : ""}</div>`).join(""), "oben"]], K.fristen)}</section>
  <section class="karte"><h2>Erst eigene Spieler, dann Markt</h2>${offen.length ? `<p>Diese Positionen haben auf Dauer zu wenige Spieler. Prüfe zuerst die Spalte „Wer könnte helfen“.</p><div class="reihe">${offen.map((g) => `<a href="#/markt/${encodeURIComponent(g.slots[0])}">Markt für ${esc(g.gruppe)}</a>`).join("")}</div>` : "<p>Zurzeit besteht kein Bedarf am Markt.</p>"}
</section></div>`;
}

// ---------------------------------------------------------------- Markt
const markt = { max_alter: 26, max_wert_mio: "", min_minuten: 900, key_max_fehlt: 2 };
async function seiteMarkt(slot) {
  const [L, K, V] = await Promise.all([holen("lage"), holen("kaderplan"), api("/api/v2/vermerke")]);
  const bedarf = luecke(K)[0];
  const s = L.feld.find((f) => f.slot === slot) || L.feld.find((f) => f.slot === bedarf?.slots[0]) || L.feld[0];
  const wert = (v) => (v === "" || v == null ? null : +v);
  const r = await api("/api/suche", { mit: s.mit, ohne: s.ohne, seite: s.seite, eigene: false, limit: 60, min_minuten: +markt.min_minuten || 0, max_alter: wert(markt.max_alter), max_wert_mio: wert(markt.max_wert_mio), key_max_fehlt: wert(markt.key_max_fehlt) });
  setTimeout(() => $("#suche")?.addEventListener("submit", (e) => { e.preventDefault(); const d = Object.fromEntries(new FormData(e.target)); const ziel = `#/markt/${encodeURIComponent(d.slot)}`; delete d.slot; Object.assign(markt, d); if (location.hash === ziel) zeigen(); else location.hash = ziel; }));
  const eigener = s.spieler;
  const gruppe = K.gruppen.find((g) => g.slots.includes(s.slot));
  return `<div><h1>Markt: ${esc(s.slot)}</h1><p>${esc(s.mit)} mit Ball, ${esc(s.ohne)} ohne Ball. ${eigener ? `Stamm ist ${spielerLink(eigener.uid, eigener.name, s.slot)} mit Score ${zahl(eigener.score)}.` : ""}</p></div>
  ${gruppe && !gruppe.fehlt.some((x) => x > 0) ? `<div class="karte"><p>${esc(gruppe.gruppe)} ist laut <a href="#/kaderplan">Kaderplan</a> über alle Saisons gedeckt. Ein Zugang wäre hier eine Verbesserung, kein Muss.</p></div>` : ""}
  <form id="suche" class="karte reihe" style="flex-direction:row;align-items:end"><label>Position<select name="slot">${L.feld.map((f) => `<option ${f.slot === s.slot ? "selected" : ""}>${esc(f.slot)}</option>`).join("")}</select></label>
    <label>Höchstalter<input name="max_alter" type="number" min="15" max="45" value="${esc(markt.max_alter)}"></label><label>Marktwert bis (Mio €)<input name="max_wert_mio" type="number" min="0" step="0.5" placeholder="egal" value="${esc(markt.max_wert_mio)}"></label>
    <label>Mindestminuten<input name="min_minuten" type="number" min="0" step="90" value="${esc(markt.min_minuten)}"></label><label>Key-Attribute unter Schwelle, höchstens<input name="key_max_fehlt" type="number" min="0" placeholder="egal" value="${esc(markt.key_max_fehlt)}"></label><button class="primaer">Suchen</button></form>
  <section class="karte"><p class="klein leise">${zahl(r.n_treffer)} Treffer, die besten ${r.treffer.length}. Attribute fremder Spieler sind nur als Stufen bekannt, bis du sie als voll gescoutet markierst. Ablöse und Interesse stehen nicht in den Daten. ${hilfe("score", "Was der Score sagt")}</p>${tabelle([
    ["Spieler", (z) => `${spielerLink(z.uid, z.name, s.slot)}<div class="leise klein">${esc(z.club)}, ${esc(z.league)}</div>`], ["Alter", (z) => zahl(z.age), "rechts"], ["Score", (z) => score(z.paar_gew)],
    ["Zum Stamm", (z) => (eigener?.score == null ? "–" : zahl(z.paar_gew - eigener.score, 0, true)), "rechts"],
    ["Key-Attribute", (z) => (z.key?.key_n ? `${z.key.key_unsicher ? "etwa " : ""}${z.key.key_n - z.key.key_fehlt} von ${z.key.key_n}${z.key.key_unsicher ? `<div class="leise klein">${z.key.key_unsicher} unsicher</div>` : ""}` : "–")],
    ["Marktwert", (z) => geld(z.value), "rechts fest"], ["Gehalt je Jahr", (z) => geld(z.wage), "rechts fest"], ["Vertrag", (z) => datum(z.contract_end), "fest"], ["Minuten", (z) => esc(z.minuten_text), "klein"], ["Im Spiel", (z) => scoutFeld(z.uid, z.name, V.gescoutet[z.uid])], ["Schattenkader", (z) => merkKnopf(z.uid, s.slot, V.schattenkader[z.uid])]], r.treffer)}</section>`;
}

// ---------------------------------------------------------------- Schattenkader
const STUFE = { wunsch: "Wunschspieler", alternative: "Alternative", beobachten: "Beobachten" };
const merkKnopf = (uid, slot, gemerkt) => (gemerkt ? `<a class="fest" href="#/schatten/${encodeURIComponent(gemerkt.slot)}">gemerkt für ${esc(gemerkt.slot)}</a>`
  : `<button type="button" class="merken fest" data-uid="${esc(uid)}" data-slot="${esc(slot)}">Für ${esc(slot)} merken</button>`);
async function merkenSenden(knopf, body, text) {
  knopf.disabled = true;
  try { const e = await api("/api/v2/schatten", body); await zeigen(); meldung(text(e)); } catch (err) { knopf.disabled = false; meldung(err.message, true); }
}
document.addEventListener("click", (e) => {
  const k = e.target.closest(".merken, .vergessen"); if (!k) return;
  const { uid, slot } = k.dataset;
  if (k.matches(".merken")) merkenSenden(k, { uid, slot }, (x) => `${x.name} ist für ${x.slot} gemerkt.`);
  else merkenSenden(k, { uid, an: false }, (x) => `${x.name} ist nicht mehr im Schattenkader.`);
});
const FILTER_ORT = "kaderplaner-schatten";
let schattenFilter = null;
async function seiteSchatten(slot) {
  const [L, K, S] = await Promise.all([holen("lage"), holen("kaderplan"), api("/api/v2/schatten")]), g = L.grenzen.schattenkader;
  if (!schattenFilter) {
    schattenFilter = { max_alter: g.max_alter, max_wert_mio: "", min_minuten: g.min_minuten, auslaufend: "" };
    try { Object.assign(schattenFilter, JSON.parse(localStorage.getItem(FILTER_ORT) || "{}")); } catch { /* Vorgaben gelten */ }
  }
  const F = schattenFilter, alle = Object.values(S.slots).flat(), fehlt = (sn) => K.gruppen.find((x) => x.slots.includes(sn));
  const s = L.feld.find((f) => f.slot === slot) || L.feld.find((f) => f.slot === luecke(K)[0]?.slots[0]) || L.feld[0], stamm = s.spieler;
  const q = new URLSearchParams({ slot: s.slot, min_minuten: +F.min_minuten || 0, auslaufend: !!F.auslaufend });
  for (const k of ["max_alter", "max_wert_mio"]) if (F[k] !== "" && F[k] != null) q.set(k, F[k]);
  const R = await api(`/api/v2/schatten/vorschlaege?${q}`);
  setTimeout(() => $("#schattenfilter")?.addEventListener("submit", (e) => {
    e.preventDefault(); schattenFilter = { auslaufend: "", ...Object.fromEntries(new FormData(e.target)) };
    try { localStorage.setItem(FILTER_ORT, JSON.stringify(schattenFilter)); } catch { /* gilt dann bis zum Neuladen */ }
    zeigen();
  }));
  const karten = L.feld.map((f) => {
    const l = S.slots[f.slot] || [], p = l.find((x) => !x.hinweis) || l[0];
    return `<a class="slot ${f.slot === s.slot ? "aktiv" : ""}" ${f.slot === s.slot ? 'aria-current="true"' : ""} href="#/schatten/${encodeURIComponent(f.slot)}" style="left:${Math.min(88, Math.max(12, f.x))}%;top:${f.y}%">
      <div class="rolle pos ${ART[f.position] || ""}" style="border-radius:0;text-align:left"><span>${esc(f.slot)}</span><span>${l.length ? `${l.length} gemerkt` : ""}</span></div>
      <div class="wer"><span>${p ? esc(p.name) : "niemand gemerkt"}</span>${p?.paar_gew != null ? score(p.paar_gew) : ""}</div>
      <div class="was">${f.spieler ? `Stamm: ${esc(f.spieler.name)}${f.spieler.score == null ? "" : `, ${zahl(f.spieler.score)}`}` : "kein Stamm bekannt"}</div></a>`;
  }).join("");
  const stat = (x, art) => `<tr><td>${marke(art, art === "gut" ? "stark" : "schwach")}</td><td>${esc(x.label)}</td><td class="rechts">${zahl(x.wert, 2)}</td><td class="rechts">${zahl(x.perzentil)}</td>${stamm ? `<td class="rechts">${zahl(x.stamm_wert, 2)}</td><td class="rechts">${zahl(x.stamm_perzentil)}</td>` : ""}</tr>`;
  const statistik = (z) => (z.staerken?.length || z.schwaeche ? `<div class="rollbar"><table class="klein"><thead><tr><th></th><th>Statistik</th><th class="rechts">Wert</th><th class="rechts">besser als %</th>${stamm ? '<th class="rechts">Stamm</th><th class="rechts">besser als %</th>' : ""}</tr></thead><tbody>${z.staerken.map((x) => stat(x, "gut")).join("")}${z.schwaeche ? stat(z.schwaeche, "schlecht") : ""}</tbody></table></div>` : "");
  const zeile = (z, unten) => `<article class="punkt"><div class="reihe zwischen"><div><h3>${spielerLink(z.uid, z.name, s.slot)}</h3><p class="klein leise">${[z.club, z.league, z.age == null ? null : `${zahl(z.age)} Jahre`, z.position].filter(Boolean).map(esc).join(", ")}</p></div>
      ${z.paar_gew == null ? "" : `<div class="fest">Score ${score(z.paar_gew)}${stamm?.score == null ? "" : ` <span class="klein leise">${zahl(z.paar_gew - stamm.score, 0, true)} zum Stamm</span>`}</div>`}</div>
    ${z.hinweis ? `<p>${marke("mittel", z.hinweis)}</p>` : ""}
    ${z.club ? `<p class="klein">Marktwert ${geld(z.value)}, Gehalt ${geld(z.wage)} im Jahr, Vertrag bis ${datum(z.contract_end)}, Minuten: ${esc(z.minuten_text || "–")}${z.key?.key_n ? `, Key-Attribute: ${z.key.key_unsicher ? "etwa " : ""}${z.key.key_n - z.key.key_fehlt} von ${z.key.key_n}` : ""}</p>` : ""}
    ${statistik(z)}${unten}</article>`;
  const form = (z) => `<form class="reihe schattenform" data-uid="${esc(z.uid)}">${auswahl("stufe", STUFE, z.stufe, "Einordnung")}${auswahl("slot", { ...(L.feld.some((f) => f.slot === z.slot) ? {} : { "": "bitte wählen" }), ...Object.fromEntries(L.feld.map((f) => [f.slot, f.slot])) }, z.slot, "Platz")}
    <label class="notiz">Notiz<input name="notiz" maxlength="300" value="${esc(z.notiz)}"></label><button>Speichern</button><button type="button" class="vergessen" data-uid="${esc(z.uid)}">Entfernen</button></form>`;
  const hier = S.slots[s.slot] || [], gr = fehlt(s.slot), ab = gr ? gr.fehlt.findIndex((x) => x > 0) : -1;
  return `<div><h1>Schattenkader</h1><p>${alle.length ? `${alle.length === 1 ? "1 gemerkter Spieler" : `${alle.length} gemerkte Spieler`} für ${Object.values(S.slots).filter((l) => l.length).length} von ${L.feld.length} Plätzen.` : "Noch niemand gemerkt. Wähle einen Platz und merke dir Spieler aus den Vorschlägen, vom Markt oder von einer Spielerseite."}</p></div>
  ${S.ohne_platz.length ? `<section class="karte"><h2>Ohne Platz in der Formation</h2><p>Diese Plätze gibt es nicht mehr. Wähle einen neuen.</p>${S.ohne_platz.map((z) => zeile(z, form(z))).join("")}</section>` : ""}
  <div class="raster lage"><section class="taktik haftend"><h2>${esc(L.formation)}</h2><p class="klein leise">Je Platz der wichtigste gemerkte Spieler mit Rollen-Score. Platz anklicken für Gemerkte und Vorschläge.</p>
    <div class="rollbar"><div class="feld"><i class="mitte"></i><i class="kreis"></i><i class="oben"></i><i class="unten"></i>${karten}</div></div></section>
  <div class="stapel"><section class="karte"><h2>${esc(s.slot)}: gemerkt</h2><p class="klein leise">${esc(s.mit)} / ${esc(s.ohne)}. ${stamm ? `Stamm: ${esc(stamm.name)}, Score ${zahl(stamm.score)}.` : ""} ${gr ? (ab < 0 ? `${esc(gr.gruppe)} ist laut Kaderplan gedeckt.` : `${esc(gr.gruppe)}: laut Kaderplan fehlt ab ${esc(K.saisons[ab])} jemand.`) : ""}</p>
      ${hier.map((z) => zeile(z, form(z))).join("") || '<p class="leise">Für diesen Platz ist niemand gemerkt.</p>'}</section>
    <section class="karte"><h2>${esc(s.slot)}: Vorschläge nach Statistik</h2>
      <form id="schattenfilter" class="reihe"><label>Höchstalter<input name="max_alter" type="number" min="15" max="45" placeholder="egal" value="${esc(F.max_alter)}"></label><label>Marktwert bis (Mio €)<input name="max_wert_mio" type="number" min="0" step="0.1" placeholder="egal" value="${esc(F.max_wert_mio)}"></label>
        <label>Mindestminuten<input name="min_minuten" type="number" min="0" step="90" value="${esc(F.min_minuten)}"></label><label class="haken"><input name="auslaufend" type="checkbox" value="1" ${F.auslaufend ? "checked" : ""}><span>Vertrag endet spätestens im Sommer</span></label><button class="primaer">Anwenden</button></form>
      <p class="klein leise">${zahl(R.n_treffer)} Treffer, die besten ${R.spieler.length} nach Rollen-Score. Filter gelten für alle Plätze. Ablöse und Interesse stehen nicht in den Daten. ${hilfe("schatten", "So entstehen Vorschläge")}</p>
      ${R.spieler.map((z) => zeile(z, `<div>${merkKnopf(z.uid, s.slot)}</div>`)).join("") || '<p class="leise">Kein Treffer. Lockere die Filter.</p>'}</section></div></div>`;
}
document.addEventListener("submit", (e) => {
  if (!e.target.matches(".schattenform")) return;
  e.preventDefault(); const d = Object.fromEntries(new FormData(e.target));
  if (!d.slot) return meldung("Wähle zuerst einen Platz.", true);
  merkenSenden($("button", e.target), { uid: e.target.dataset.uid, ...d }, (x) => `Gespeichert: ${x.name}, ${STUFE[x.stufe]} für ${x.slot}.`);
});

// ---------------------------------------------------------------- Spieler
// Spalten, Blöcke und Reihenfolge wie im Attribut-Bildschirm von FM27; was hier fehlt, landet unter „Weitere“
const ATTRIBUT_SPALTEN = [
  [["Technisch", ["Abschluss", "Ballannahme", "Deckung", "Dribbling", "Flanken", "Kopfballtechnik", "Passen", "Tackling", "Technik", "Weitschüsse"]],
    ["Standards", ["Ecken", "Elfmeter", "Freistöße", "Weite Einwürfe"]]],
  [["Mental", ["Aggressivität", "Antizipation", "Einsatzfreude", "Entscheidungen", "Führungsqualitäten", "Konzentration", "Kreativität", "Mut", "Nervenstärke", "Ohne Ball", "Stellungsspiel", "Teamwork", "Übersicht", "Zielstrebigkeit"]]],
  [["Athletik", ["Antritt", "Ausdauer", "Balance", "Beweglichkeit", "Grundfitness", "Kraft", "Schnelligkeit", "Sprunghöhe"]],
    ["Torhüter", ["Abschlag", "Abwurf", "Eins gegen Eins", "Exzentrizität", "Fausten", "Halten", "Herauslaufen (Tendenz)", "Hohe Bälle", "Kommunikation", "Reflexe", "Strafraumkontrolle"]]],
];
const vergleichWahl = {}; // je Slot gewählter Vergleichsspieler ("keiner" = ohne); ohne Wahl der Stamm
async function seiteSpieler(uid, slot) {
  const [L, E, V] = await Promise.all([holen("lage"), holen("entwicklung"), api("/api/v2/vermerke")]);
  const talent = E.spieler.find((x) => x.uid === uid);
  const s = L.feld.find((f) => f.slot === slot) || L.feld.find((f) => f.spieler?.uid === uid || f.andere.some((a) => a.uid === uid)) || L.feld.find((f) => f.slot === talent?.slot) || L.feld[0];
  const stamm = s.spieler && s.spieler.uid !== uid ? s.spieler.uid : null, wahl = vergleichWahl[s.slot];
  const gegen = wahl === "keiner" ? null : wahl && wahl !== uid ? wahl : stamm;
  const q = new URLSearchParams({ mit: s.mit, ohne: s.ohne, ...(gegen ? { vergleich: gegen } : {}) });
  const p = await api(`/api/spieler/${encodeURIComponent(uid)}?${q}`), a = p.spieler, v = p.vergleich, ka = p.key_attribute;
  const keys = new Set([...(ka?.mit?.key || []), ...(ka?.ohne?.key || [])]), nuetzlich = new Set([...(ka?.mit?.preferred || []), ...(ka?.ohne?.preferred || [])]);
  setTimeout(() => {
    $("#rolle")?.addEventListener("change", (e) => { location.hash = `#/spieler/${uid}/${encodeURIComponent(e.target.value)}`; });
    $("#gegen")?.addEventListener("change", (e) => { vergleichWahl[s.slot] = e.target.value; zeigen(); });
    const b = $(".gesicht"); if (b) b.onerror = () => { b.hidden = true; };
  });
  const wertText = (x) => (x?.wert != null ? zahl(x.wert) : x?.lo != null ? `${zahl(x.lo)}–${zahl(x.hi)}` : "–");
  // Farben und Grenzen wie in Jimmys Attributeinstellung im Spiel; bei Stufen und Spannen zählt wie dort der untere Wert
  const farbe = (x) => { const m = x?.wert ?? x?.lo; return m == null ? "" : m >= 20 ? "a16 a20" : m >= 16 ? "a16" : m >= 13 ? "a13" : m >= 11 ? "a11" : m >= 7 ? "a7" : "a1"; };
  const andere = new Map((p.vergleich_attribute?.gruppen || []).flatMap((g) => g.attribute.map((x) => [x.name, x])));
  const attr = (x) => `<div class="attribut ${keys.has(x.name) ? "key" : nuetzlich.has(x.name) ? "nuetzlich" : ""}"><span>${esc(x.name)}</span><b class="${farbe(x)}">${wertText(x)}</b>${v ? `<b class="${farbe(andere.get(x.name))}">${wertText(andere.get(x.name))}</b>` : ""}</div>`;
  const block = (titel, zeilen) => (zeilen.length ? `<section class="attrblock"><h3>${titel}</h3>${zeilen.join("")}</section>` : "");
  const werte = new Map((p.attribute?.gruppen || []).flatMap((g) => g.attribute.map((x) => [x.name, x]))), bekannt = new Set(ATTRIBUT_SPALTEN.flat().flatMap(([, n]) => n));
  const fuesse = ["fuss_links", "fuss_rechts"].map((f) => (p.attribute?.info || []).find((x) => x.feld === f)).filter(Boolean).map((x) => `<div class="attribut"><span>${esc(x.label)}</span><em>${esc(x.text)}</em></div>`);
  const rest = [...werte.values()].filter((x) => !bekannt.has(x.name));
  const attrSpalten = ATTRIBUT_SPALTEN.map((sp, i) => `<div>${sp.map(([t, n]) => block(t, n.filter((x) => werte.has(x)).map((x) => attr(werte.get(x))))).join("")}${i === 2 ? block("Füße", fuesse) + block("Weitere", rest.map(attr)) : ""}</div>`).join("");
  const attrKarte = `<section class="karte"><div class="reihe zwischen"><h2>Attribute</h2>${a.eigen ? "" : scoutFeld(uid, a.name, V.gescoutet[uid])}</div>
    <div class="reihe klein leise"><span class="legende key">Wichtigste</span><span class="legende nuetzlich">Nützliche</span><span>für ${esc(s.mit)} / ${esc(s.ohne)}. Stand ${datum(p.attribute?.quelle?.datum)}.${p.attribute?.n_spanne ? " Stufen und Spannen, weil du den Spieler nicht als voll gescoutet markiert hast." : ""}${v ? ` Erste Zahl: ${esc(a.name)}, zweite Zahl: ${esc(v.name)}.` : ""}</span></div>
    ${werte.size ? `<div class="attribute">${attrSpalten}</div>` : '<p class="leise">Keine Attribute in den Daten.</p>'}</section>`;
  const perz = (c, i) => { const w = c.perzentil?.[i]; return w == null ? "–" : `<div class="mitbalken"><div class="balken"><b class="${w >= 66 ? "gut" : w >= 40 ? "mittel" : "schlecht"}" style="width:${w}%"></b></div><span>${zahl(w)}</span></div>`; };
  const ks = ka?.spieler;
  const opt = (x) => `<option value="${esc(x.uid)}" ${x.uid === gegen ? "selected" : ""}>${esc(x.name)}${x.uid === stamm ? " (Stamm)" : ""}</option>`;
  const gruppe = (titel, l) => (l.length ? `<optgroup label="${titel}">${l.map(opt).join("")}</optgroup>` : "");
  const eigene = L.kader.filter((x) => x.uid !== uid), scouts = Object.entries(V.gescoutet).map(([u, x]) => ({ uid: u, name: x.name })).filter((x) => x.uid !== uid && !L.kader.some((k) => k.uid === x.uid));
  const gegenFeld = `<label>Vergleichen mit<select id="gegen"><option value="keiner">niemandem</option>${gruppe(`Eigene für ${esc(s.slot)}`, eigene.filter((x) => x.slots.includes(s.slot)))}${gruppe("Voll gescoutete Kandidaten", scouts)}${gruppe("Übriger Kader", eigene.filter((x) => !x.slots.includes(s.slot)))}</select></label>`;
  return `<div class="reihe zwischen"><div class="reihe"><img class="gesicht" src="/api/face/${esc(uid)}" alt=""><div><h1>${esc(a.name)}</h1><p class="leise">${esc(a.club)}, ${zahl(a.age)} Jahre, ${esc(a.position)}, Vertrag bis ${datum(a.contract_end)}${a.loan_end ? `, Leihe bis ${datum(a.loan_end)}` : ""}</p></div></div>
    <div class="reihe"><label>Bewerten als<select id="rolle">${L.feld.map((f) => `<option ${f.slot === s.slot ? "selected" : ""}>${esc(f.slot)}</option>`).join("")}</select></label>${gegenFeld}${a.eigen ? "" : merkKnopf(uid, s.slot, V.schattenkader[uid])}</div></div>
  <div class="raster vier">${kennzahl(`Score als ${esc(s.slot)}`, zahl(a.paar_gew), v ? `${esc(v.name)}: ${zahl(v.paar_gew)}` : stamm ? "ohne Vergleich" : "Stamm auf dieser Position")}${kennzahl("Key-Attribute", ks?.key_n ? `${ks.key_unsicher && !ks.exakt ? "etwa " : ""}${ks.key_n - ks.key_fehlt} von ${ks.key_n}` : "–", ks?.key_unsicher && !ks.exakt ? `${ks.key_unsicher} unsicher (nur Stufe bekannt)` : `Schwelle ${zahl(ka?.schwelle)}`)}
    ${kennzahl("Marktwert", geld(a.value), "live bis etwa ±35 % neben der Anzeige im Spiel")}${kennzahl("Gehalt je Jahr", geld(a.wage), `Minuten: ${esc(a.minuten_text || "–")}${v ? `<br>${esc(v.name)}: ${esc(v.minuten_text || "–")}` : ""}`)}</div>
  ${attrKarte}
  <div class="raster zwei"><section class="karte"><h2>Leistung in der Rolle</h2><p class="klein leise">Anteil der ${zahl(p.pool?.n)} Vergleichsspieler, die er übertrifft. ${esc(s.mit)} / ${esc(s.ohne)}.</p>${tabelle([["Statistik", (c) => `${esc(c.label)}<div class="leise klein">${esc(c.baustein)}</div>`], ["Wert", (c) => `${zahl(c.wert?.[0], 2)}${v ? `<div class="leise klein">${zahl(c.wert?.[1], 2)}</div>` : ""}`, "rechts"], [esc(a.name), (c) => perz(c, 0)], ...(v ? [[esc(v.name), (c) => perz(c, 1)]] : [])], p.chart || [])}</section>
  <div class="stapel">${a.eigen === "leihe_ein" ? `<section class="karte"><h2>Leihe bis ${datum(a.loan_end)}</h2>${leihForm({ uid, vermerk: V.leihen[uid] })}</section>` : ""}${talent ? `<section class="karte"><h2>Entwicklung</h2>${linie(talent.verlauf)}<p>${marke(TREND[talent.trend.urteil], talent.trend.urteil)} ${esc(talent.vorschlag)}</p><a href="#/entwicklung/${uid}">Zur Entwicklung</a></section>` : ""}</div></div>`;
}

// ---------------------------------------------------------------- Rahmen
const SEITEN = { lage: seiteLage, befund: seiteBefund, entwicklung: seiteEntwicklung, kaderplan: seiteKaderplan, markt: seiteMarkt, schatten: seiteSchatten, spieler: seiteSpieler, daten: seiteDaten, hilfe: seiteHilfe };
let letzteSeite = null;
async function zeigen() {
  const [name = "lage", ...teile] = location.hash.replace(/^#\/?/, "").split("/").filter(Boolean).map(decodeURIComponent), nr = ++lauf;
  const f = SEITEN[name] || seiteLage, ziel = $("#seite");
  document.querySelectorAll(".reiter a").forEach((a) => a.getAttribute("href") === `#/${name === "befund" ? "lage" : name}` ? a.setAttribute("aria-current", "page") : a.removeAttribute("aria-current"));
  const warten = setTimeout(() => { if (nr === lauf) ziel.innerHTML = '<p class="laden">Daten werden berechnet …</p>'; }, 250);
  try {
    const html = await f(...teile);
    if (nr !== lauf) return;
    ziel.innerHTML = html;
    $("h1", ziel) && (document.title = `${$("h1", ziel).textContent} · Kaderplaner`);
    if (name === "hilfe" && teile[0]) document.getElementById(`h-${teile[0]}`)?.scrollIntoView();
    else if (letzteSeite !== null && letzteSeite !== name) { scrollTo(0, 0); ziel.focus({ preventScroll: true }); }
    letzteSeite = name;
  } catch (e) {
    if (nr === lauf) ziel.innerHTML = `<div class="karte"><h2>Diese Seite konnte nicht geladen werden</h2><p>${esc(e.message)}</p></div>`;
  } finally { clearTimeout(warten); }
}
async function kopf() {
  const L = await holen("lage");
  $("#verein").textContent = L.verein || "Kaderplaner"; $("#untertitel").textContent = `Stand im Spiel: ${datum(L.heute)}`;
  $("#stand").textContent = `Kader ${datum(L.stand.kader)} · Tabelle ${datum(L.stand.tabelle)} · Spiele ${datum(L.stand.mitschnitte)}`;
  if (L.farbe) {
    const [r, g, b] = [1, 3, 5].map((i) => parseInt(L.farbe.slice(i, i + 2), 16));
    document.documentElement.style.setProperty("--verein", L.farbe);
    document.documentElement.style.setProperty("--auf-verein", 0.299 * r + 0.587 * g + 0.114 * b > 140 ? "#15171b" : "#ffffff");
  }
}
async function aktualisieren() {
  const k = $("#aktualisieren"); k.disabled = true; const teile = []; let fehler = false;
  try {
    const L = await holen("lage").catch(() => ({}));
    if (L.holen_moeglich) {
      meldung("Kader und Spielerpool werden aus dem Spiel gelesen. Das kann einige Minuten dauern …");
      try { await api("/api/stand_holen", {}); teile.push("Kader aus dem Spiel geholt."); } catch (e) { if (e.offline) throw e; fehler = true; teile.push(`Kader nicht aktualisiert: ${e.message.replace(/[.\s]+$/, "")}.`); }
    }
    meldung("F3-Aufnahmen und Mitschnitte werden ausgewertet …");
    const r = await api("/api/v2/spielstand", {});
    teile.push(`${r.f3.tabellen} Tabellen und ${r.f3.spiele} Spielplan-Zeilen übernommen, ${r.spiele?.neu ?? 0} Spiele ausgewertet.`);
    if (r.f3.zurueckgestellt) teile.push(`${r.f3.zurueckgestellt} F3-Aufnahmen zurückgestellt: Erst nach 3 importierten Spielen lässt sich prüfen, ob ein Spielplan zu diesem Spielstand gehört.`);
    if (r.spiele?.fehlend.length) teile.push(`Mitschnitt-Datei fehlt für: ${r.spiele.fehlend.join(", ")}.`);
  } catch (e) {
    if (e.offline) { meldung(e.message, true); k.disabled = false; return; } // Seite stehen lassen, sie lässt sich nicht neu laden
    fehler = true; teile.push(e.message);
  }
  Object.keys(cache).forEach((x) => delete cache[x]); meldung(teile.join(" "), fehler); k.disabled = false;
  await zeigen(); kopf().catch(() => {});
}
document.addEventListener("click", (e) => { const z = e.target.closest("tr[data-link]"); if (z && !e.target.closest("a")) location.hash = z.dataset.link; });
$("#aktualisieren").addEventListener("click", aktualisieren);
addEventListener("hashchange", () => { meldung(""); zeigen(); });
document.addEventListener("DOMContentLoaded", () => { zeigen(); kopf().catch(() => {}); });
