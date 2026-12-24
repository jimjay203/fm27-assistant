"use strict";

// Taktiktafel: eigene Form gegen den Gegner, Spielszenen aus den Mitschnitten. Daten: /api/taktiktafel*
// (scripts/taktiktafel.py, scripts/taktik_quellen.py). Nutzt $, esc, api, zustand, speichern aus app.js.

const T = {
  daten: null, // /api/taktiktafel
  spiel: null, // /api/taktiktafel/spiel des gewählten Mitschnitts
  tab: "form",
  quelle: { "wir-mit": "v:4-2-3-1 DM OM Breit", "wir-ohne": "v:4-4-2", "gegner-mit": "v:4-3-3 DM Breit", "gegner-ohne": "v:4-4-2" },
  verschoben: {}, // "wir-mit:3" -> {x, y} in Tafelkoordinaten
  ball: { x: 50, y: 50 },
  szene: null,
  bild: 0,
  timer: null,
  nr: 0,
};

const SVG = "http://www.w3.org/2000/svg";
const px = (x) => x * 6.8; // Tafel 0..100 -> 68 m * 10
const py = (y) => y * 10.5;

function svgEl(name, attr = {}, text) {
  const e = document.createElementNS(SVG, name);
  for (const [k, v] of Object.entries(attr)) e.setAttribute(k, v);
  if (text != null) e.textContent = text;
  return e;
}

const kurz = (n) => (n || "").split(" ").slice(-1)[0];

// ------------------------------------------------------------------ Quellen

function quellenOptionen(seite, phase) {
  const gruppen = [];
  if (T.spiel) {
    gruppen.push(["Aus dem Mitschnitt (gemessen)", [
      [`m:${seite}:mit`, "Durchschnitt mit Ball"], [`m:${seite}:ohne`, "Durchschnitt ohne Ball"],
    ]]);
  }
  const f3 = [];
  T.daten.quellen.forEach((q) => {
    if (q.art === "taktik" && seite === "wir" && (!q.nur || q.nur === phase)) {
      const nurPositionen = phase === "ohne" && !q.nur ? " · Positionen wie mit Ball" : "";
      f3.push([`t:${q.datei}`, `${q.titel} (Editor ${q.aufgenommen})${nurPositionen}`]);
    }
    if (q.art === "spiel" && phase === "mit") {
      q.teams.forEach((t, j) => {
        if (t.wir === undefined || t.wir === (seite === "wir")) f3.push([`s:${q.datei}:${j}`, `${t.name} aus ${q.titel} (Spielansicht ${q.aufgenommen})`]);
      });
    }
  });
  if (f3.length) gruppen.push(["Aus FM (F3)", f3]);
  if (seite === "gegner") {
    T.daten.quellen.filter((q) => q.art === "bericht").slice(0, 3).forEach((q) => {
      const liste = q[phase].filter((e) => T.daten.formen[e.formation]);
      if (liste.length) {
        gruppen.push([`Gegnerbericht ${q.verein || ""} (${q.aufgenommen})`,
          liste.map((e) => [`v:${e.formation}:${q.datei}`, `${e.formation} · ${e.anteil || "–"}`])]);
      }
    });
  }
  gruppen.push(["Vorlagen", Object.keys(T.daten.formen).map((n) => [`v:${n}`, n])]);
  return gruppen;
}

function quellenFuellen() {
  document.querySelectorAll("#tafel [data-q]").forEach((sel) => {
    const [seite, phase] = sel.dataset.q.split("-");
    sel.innerHTML = quellenOptionen(seite, phase)
      .map(([name, opt]) => `<optgroup label="${esc(name)}">${opt.map(([v, l]) => `<option value="${esc(v)}">${esc(l)}</option>`).join("")}</optgroup>`)
      .join("");
    const wunsch = T.quelle[sel.dataset.q];
    if ([...sel.options].some((o) => o.value === wunsch)) sel.value = wunsch;
    else T.quelle[sel.dataset.q] = sel.value;
  });
}

const quelleDatei = (datei, art) => T.daten.quellen.find((q) => q.datei === datei && q.art === art);

// Spielerliste einer Seite aus der gewählten Quelle, in Tafelkoordinaten (Gegner gespiegelt)
function mannschaft(seite) {
  const ballBei = $("#t_ballbei").value;
  const phase = ballBei === seite ? "mit" : "ohne";
  const zone = $("#t_zone").value;
  const key = `${seite}-${phase}`;
  const [art, a, b] = T.quelle[key].split(":");
  let liste = [];
  if (art === "v") liste = T.daten.formen[a]?.[phase][zone] || [];
  else if (art === "t") liste = quelleDatei(a, "taktik")?.formen[phase][zone] || [];
  else if (art === "s") liste = quelleDatei(a, "spiel")?.teams[+b].formen[phase][zone] || [];
  else if (art === "m") liste = T.spiel?.formen[a][b] || [];
  return liste.map((p, i) => {
    const eigen = seite === "wir" ? p : { ...p, x: 100 - p.x, y: 100 - p.y };
    return { ...eigen, ...T.verschoben[`${key}:${i}`], key: `${key}:${i}` };
  });
}

// ------------------------------------------------------------------ Feld

function feldAufbauen() {
  const svg = $("#t_feld");
  svg.textContent = "";
  svg.append(svgEl("rect", { x: 0, y: 0, width: 680, height: 1050, class: "tf-rasen" }));
  const linie = (name, attr) => svg.append(svgEl(name, { ...attr, class: "tf-linie" }));
  linie("rect", { x: 0, y: 0, width: 680, height: 1050 });
  linie("line", { x1: 0, y1: 525, x2: 680, y2: 525 });
  linie("circle", { cx: 340, cy: 525, r: 91.5 });
  for (const y of [0, 885]) linie("rect", { x: 138.5, y, width: 403, height: 165 });
  for (const y of [0, 995]) linie("rect", { x: 248.5, y, width: 183, height: 55 });
  for (const id of ["t_ebene_zonen", "t_ebene_spuren", "t_ebene_spieler"]) svg.append(svgEl("g", { id }));
}

// Kreise bleiben erhalten (je Schlüssel), damit die Position weich übergeht
function spielerZeichnen(liste, ball, ziehbar) {
  const ebene = $("#t_ebene_spieler");
  const alt = new Map([...ebene.children].map((g) => [g.dataset.id, g]));
  const setzen = (id, p, klasse, oben, unten) => {
    let g = alt.get(id);
    if (!g) {
      g = svgEl("g");
      g.dataset.id = id;
      g.append(svgEl("circle", { r: klasse.includes("tf-ball") ? 9 : 19 }), svgEl("text", { class: "tf-rolle", y: -25 }), svgEl("text", { class: "tf-name", y: 37 }));
      ebene.append(g);
    }
    alt.delete(id);
    g.setAttribute("class", klasse + (ziehbar ? " ziehbar" : ""));
    g.style.transform = `translate(${px(p.x)}px, ${py(p.y)}px)`;
    g.children[1].textContent = oben || "";
    g.children[2].textContent = unten || "";
  };
  for (const p of liste) setzen(p.id, p, p.klasse, p.rolle || p.code, kurz(p.name));
  if (ball) setzen("ball", ball, "tf-ball");
  alt.forEach((g) => g.remove());
}

function zonenZeichnen(a) {
  const ebene = $("#t_ebene_zonen");
  ebene.textContent = "";
  if (!a || !$("#t_zonen").checked) return;
  for (const z of a.zonen) {
    const d = z.wir - z.gegner;
    if (!z.wir && !z.gegner) continue;
    ebene.append(
      svgEl("rect", { x: px(z.x), y: py(z.y), width: px(z.w), height: py(z.h), class: `tf-zone ${d > 0 ? "plus" : d < 0 ? "minus" : "gleich"}` }),
      svgEl("text", { x: px(z.x + z.w / 2), y: py(z.y + z.h) - 8, class: "tf-zahl" }, `${z.wir}:${z.gegner}`),
    );
  }
}

// ------------------------------------------------------------------ Formationen

let analyseTimer = null;

function formZeichnen() {
  const ballBei = $("#t_ballbei").value;
  const wir = mannschaft("wir");
  const gegner = mannschaft("gegner");
  const liste = [
    ...wir.map((p, i) => ({ ...p, id: `w${i}`, klasse: "tf-wir" + (p.code === "GK" ? " tw" : "") })),
    ...gegner.map((p, i) => ({ ...p, id: `g${i}`, klasse: "tf-gegner" + (p.code === "GK" ? " tw" : "") })),
  ];
  $("#t_ebene_spuren").textContent = "";
  spielerZeichnen(liste, T.ball, true);
  clearTimeout(analyseTimer);
  analyseTimer = setTimeout(() => analysieren(wir, gegner, ballBei), 120);
}

async function analysieren(wir, gegner, ballBei) {
  const nr = ++T.nr;
  const nur = (l) => l.map((p) => ({ x: p.x, y: p.y, code: p.code || null, name: p.name ? kurz(p.name) : null }));
  try {
    const a = await api("/api/taktiktafel/analyse", { wir: nur(wir), gegner: nur(gegner), ball_bei: ballBei, ball: T.ball });
    if (nr !== T.nr || T.tab !== "form") return;
    zonenZeichnen(a);
    const angreifer = ballBei === "wir" ? "w" : "g";
    document.querySelectorAll("#t_ebene_spieler > g").forEach((g) => g.classList.remove("frei"));
    a.frei.forEach((f) => $(`#t_ebene_spieler > g[data-id="${angreifer}${f.index}"]`)?.classList.add("frei"));
    $("#t_analyse").innerHTML = analyseHtml(a, ballBei);
  } catch (e) {
    $("#t_analyse").innerHTML = `<p class="leer">${esc(e.message)}</p>`;
  }
}

function analyseHtml(a, ballBei) {
  const karten = a.hinweise.map((h) =>
    `<div class="tf-hinweis ${h.art}"><strong>${esc(h.titel)}</strong><p>${esc(h.text)}</p>` +
    `<details><summary>Idee (Annahme)</summary><p>${esc(h.idee)}</p></details></div>`).join("");
  const um = a.um_ball ? `<li>Um den Ball (${T.daten.schwellen.ball_radius_m} m): wir ${a.um_ball.wir}, Gegner ${a.um_ball.gegner}</li>` : "";
  const gemessen = Object.values(T.quelle).some((q) => q.startsWith("m:"))
    ? '<p class="hinweis">Gemessene Durchschnitte über das ganze Spiel liegen enger als jede Momentaufnahme: Zonen und Abstände nur grob lesen.</p>' : "";
  return gemessen + (karten || '<p class="leer">Keine Auffälligkeit nach den Regeln.</p>') +
    `<ul class="tf-werte"><li>Breite: wir ${zahl(a.breite_m.wir)} m, Gegner ${zahl(a.breite_m.gegner)} m</li>` +
    `<li>Block ${ballBei === "wir" ? "des Gegners" : "von uns"} (ohne Ball): ${zahl(a.block_laenge_m)} m lang, Linien ${a.linien.map((l) => l.spieler).join("-")}</li>` +
    `<li>${a.frei.length} Angreifer ohne Gegner im Umkreis von ${T.daten.schwellen.frei_ab_m} m</li>${um}</ul>`;
}

// ------------------------------------------------------------------ Ziehen

function tafelPunkt(ev) {
  const svg = $("#t_feld");
  const p = new DOMPoint(ev.clientX, ev.clientY).matrixTransform(svg.getScreenCTM().inverse());
  const klemme = (v) => Math.round(Math.min(100, Math.max(0, v)) * 10) / 10;
  return { x: klemme(p.x / 6.8), y: klemme(p.y / 10.5) };
}

function ziehenEinrichten() {
  const svg = $("#t_feld");
  let ziel = null;
  svg.addEventListener("pointerdown", (ev) => {
    const g = ev.target.closest("g.ziehbar");
    if (!g || T.tab !== "form") return;
    const id = g.dataset.id;
    ziel = id === "ball" ? "ball" : mannschaft(id[0] === "w" ? "wir" : "gegner")[+id.slice(1)].key;
    svg.setPointerCapture(ev.pointerId);
    svg.classList.add("zieht");
  });
  svg.addEventListener("pointermove", (ev) => {
    if (!ziel) return;
    if (ziel === "ball") T.ball = tafelPunkt(ev);
    else T.verschoben[ziel] = tafelPunkt(ev);
    formZeichnen();
  });
  const ende = () => { ziel = null; svg.classList.remove("zieht"); };
  svg.addEventListener("pointerup", ende);
  svg.addEventListener("pointercancel", ende);
}

// ------------------------------------------------------------------ Szenen

function szenenGefiltert() {
  const art = $("#t_art").value, ort = $("#t_drittel").value, schuss = $("#t_schuss").checked;
  return (T.spiel?.szenen || []).filter((s) => (!art || s.art === art) && (!ort || s.drittel === ort) && (!schuss || s.schuss));
}

function szenenListe() {
  const ziel = $("#t_szenen");
  if (!T.spiel) { ziel.innerHTML = '<p class="leer">Oben ein Spiel wählen.</p>'; return; }
  const liste = szenenGefiltert();
  ziel.innerHTML = `<p class="hinweis">${liste.length} Ballwechsel · Ort aus unserer Sicht · „Schuss“ = binnen 15 s durch die ballgewinnende Elf</p>` +
    liste.map((s) => `<button class="tf-szene ${s.art}${T.szene?.ts === s.ts ? " aktiv" : ""}" data-ts="${s.ts}">` +
      `${esc(s.minute)} · ${s.art === "gewinn" ? "Ballgewinn durch" : "Ballverlust an"} ${esc(kurz(s.spieler))} · ${esc(s.drittel)}${s.schuss ? " · Schuss" : ""}</button>`).join("");
}

async function szeneLaden(ts) {
  stopp();
  const nr = ++T.nr;
  const q = new URLSearchParams({ ...spielWahl(), ts });
  try {
    const s = await api(`/api/taktiktafel/szene?${q}`);
    if (nr !== T.nr) return;
    T.szene = { ...s, ts };
    T.bild = 0;
    $("#t_regler").max = Math.max(0, s.bilder.length - 1);
    szenenListe();
    bildZeigen();
    start();
  } catch (e) {
    $("#t_info").textContent = e.message;
  }
}

function bildZeigen() {
  const s = T.szene;
  if (!s || !s.bilder.length) return;
  const b = s.bilder[T.bild];
  $("#t_regler").value = T.bild;
  $("#t_uhr").textContent = `${b.s >= 0 ? "+" : ""}${zahl(b.s, 1)} s` + (s.abdeckung < 1 ? ` · Messlücken (${Math.round(s.abdeckung * 100)} %)` : "");
  $("#t_ebene_zonen").textContent = "";
  const spuren = $("#t_ebene_spuren");
  spuren.textContent = "";
  if ($("#t_spuren").checked) {
    const wege = new Map();
    for (const bild of s.bilder.slice(0, T.bild + 1)) {
      for (const p of bild.spieler) {
        if (!wege.has(p.uid)) wege.set(p.uid, { wir: p.wir, punkte: [] });
        wege.get(p.uid).punkte.push(`${px(p.x)},${py(p.y)}`);
      }
    }
    wege.forEach((w) => spuren.append(svgEl("polyline", { points: w.punkte.join(" "), class: `tf-spur ${w.wir ? "tf-wir" : "tf-gegner"}` })));
  }
  spielerZeichnen(
    b.spieler.map((p) => ({ ...p, id: `u${p.uid}`, klasse: (p.wir ? "tf-wir" : "tf-gegner") + (p.code === "GK" ? " tw" : ""), code: "" })),
    b.ball, false,
  );
}

function stopp() {
  clearInterval(T.timer);
  T.timer = null;
  $("#t_play").textContent = "Abspielen";
}

function start() {
  stopp();
  if (!T.szene) return;
  if (T.bild >= T.szene.bilder.length - 1) T.bild = 0;
  $("#t_play").textContent = "Pause";
  T.timer = setInterval(() => {
    if (T.bild >= T.szene.bilder.length - 1) return stopp();
    T.bild++;
    bildZeigen();
  }, 500 / +$("#t_tempo").value);
}

// ------------------------------------------------------------------ Ablauf

function spielWahl() {
  const [datum, gegner] = $("#t_spiel").value.split("|");
  return { datum, gegner };
}

async function spielHolen() {
  stopp();
  T.spiel = null;
  T.szene = null;
  const nr = ++T.nr;
  if ($("#t_spiel").value) {
    $("#t_info").textContent = "lädt Mitschnitt …";
    try {
      const r = await api(`/api/taktiktafel/spiel?${new URLSearchParams(spielWahl())}`);
      if (nr !== T.nr) return;
      T.spiel = r;
      $("#t_info").textContent = "";
    } catch (e) {
      $("#t_info").textContent = e.message;
    }
  }
  T.verschoben = {};
  quellenFuellen();
  tabZeigen(T.tab);
}

function tabZeigen(tab) {
  T.tab = tab;
  stopp();
  document.querySelectorAll(".tafel-tab").forEach((b) => b.classList.toggle("leise", b.dataset.tab !== tab));
  $("#t_form").hidden = tab !== "form";
  $("#t_szene").hidden = tab !== "szene";
  $("#t_feld").classList.toggle("szene", tab === "szene");
  $("#t_ebene_spuren").textContent = "";
  $("#t_ebene_spieler").textContent = "";
  if (tab === "form") formZeichnen();
  else {
    $("#t_ebene_zonen").textContent = "";
    szenenListe();
    if (T.szene) bildZeigen();
  }
}

async function tafelOeffnen() {
  $("#tafel").hidden = false;
  try {
    T.daten = await api("/api/taktiktafel"); // jedes Öffnen: neue F3-Exporte sofort sichtbar
  } catch (e) {
    $("#t_info").textContent = e.message;
    return;
  }
  const sel = $("#t_spiel");
  const vorher = sel.value;
  sel.innerHTML = '<option value="">– keins –</option>' + T.daten.spiele.map((s) =>
    `<option value="${esc(`${s.datum}|${s.gegner}`)}">${esc(datumDE(s.datum))} ${esc(s.gegner)}</option>`).join("");
  sel.value = vorher;
  $("#t_bericht").hidden = !T.daten.quellen.some((q) => q.art === "bericht");
  T.verschoben = {};
  quellenFuellen();
  tabZeigen(T.tab);
}

function tafelSchliessen() {
  stopp();
  T.nr++;
  $("#tafel").hidden = true;
}

(function tafelEinrichten() {
  feldAufbauen();
  ziehenEinrichten();
  Object.assign(T.quelle, zustand.tafel || {});
  $("#tafel_auf").addEventListener("click", tafelOeffnen);
  $("#tafel_zu").addEventListener("click", tafelSchliessen);
  $("#tafel").addEventListener("click", (e) => { if (e.target.id === "tafel") tafelSchliessen(); });
  document.querySelectorAll(".tafel-tab").forEach((b) => b.addEventListener("click", () => tabZeigen(b.dataset.tab)));
  document.querySelectorAll("#tafel [data-q]").forEach((sel) => sel.addEventListener("change", () => {
    T.quelle[sel.dataset.q] = sel.value;
    Object.keys(T.verschoben).filter((k) => k.startsWith(`${sel.dataset.q}:`)).forEach((k) => delete T.verschoben[k]);
    zustand.tafel = T.quelle;
    speichern();
    formZeichnen();
  }));
  for (const id of ["#t_ballbei", "#t_zone", "#t_zonen"]) $(id).addEventListener("change", formZeichnen);
  $("#t_reset").addEventListener("click", () => { T.verschoben = {}; T.ball = { x: 50, y: 50 }; formZeichnen(); });
  $("#t_bericht").addEventListener("click", () => {
    const bericht = T.daten.quellen.find((q) => q.art === "bericht");
    for (const phase of ["mit", "ohne"]) {
      const top = bericht[phase].find((e) => T.daten.formen[e.formation]);
      if (top) T.quelle[`gegner-${phase}`] = `v:${top.formation}:${bericht.datei}`;
    }
    const fehlt = ["mit", "ohne"].flatMap((p) => bericht[p].slice(0, 1)).filter((e) => !T.daten.formen[e.formation]);
    $("#t_info").textContent = `Bericht ${bericht.verein || "ohne Vereinsname"}, aufgenommen ${bericht.aufgenommen}` +
      (fehlt.length ? ` · keine Vorlage für: ${fehlt.map((e) => e.formation).join(", ")} (config/taktiktafel.yaml)` : "");
    quellenFuellen();
    formZeichnen();
  });
  $("#t_spiel").addEventListener("change", spielHolen);
  for (const id of ["#t_art", "#t_drittel", "#t_schuss"]) $(id).addEventListener("change", szenenListe);
  $("#t_szenen").addEventListener("click", (e) => { const b = e.target.closest("[data-ts]"); if (b) szeneLaden(+b.dataset.ts); });
  $("#t_play").addEventListener("click", () => (T.timer ? stopp() : start()));
  $("#t_regler").addEventListener("input", (e) => { stopp(); T.bild = +e.target.value; bildZeigen(); });
  $("#t_tempo").addEventListener("change", () => { if (T.timer) start(); });
  $("#t_spuren").addEventListener("change", bildZeigen);
  document.addEventListener("keydown", (e) => {
    const tippt = /^(INPUT|SELECT|TEXTAREA)$/.test(e.target.tagName);
    if (e.key === "Escape" && !$("#tafel").hidden) tafelSchliessen();
    else if (e.key === "t" && !tippt && ["#tafel", "#gespraeche", "#entwicklung", "#suche", "#profil"].every((s) => $(s).hidden)) tafelOeffnen();
  });
})();
