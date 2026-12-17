"use strict";

/* Football SN Data — rendu du classement, des journées, des stats et des équipes.
   Toutes les données viennent de data.json (généré par scripts/build.py).
   Le DOM est construit avec textContent : aucune donnée CSV n'est injectée en HTML. */

const NS = "http://www.w3.org/2000/svg";
const FORM_LABEL = { W: "V", D: "N", L: "D" };
const FORM_TITLE = { W: "Victoire", D: "Nul", L: "Défaite" };

function el(tag, attrs, ...kids) {
  return build(document.createElement(tag), attrs, kids);
}
function svg(tag, attrs, ...kids) {
  return build(document.createElementNS(NS, tag), attrs, kids);
}
function build(node, attrs, kids) {
  for (const [k, v] of Object.entries(attrs || {})) {
    if (v === false || v == null) continue;
    if (k === "class") node.setAttribute("class", v);
    else if (k.startsWith("on")) node.addEventListener(k.slice(2), v);
    else node.setAttribute(k, v);
  }
  for (const kid of kids.flat()) {
    if (kid == null || kid === false) continue;
    node.append(kid.nodeType ? kid : document.createTextNode(String(kid)));
  }
  return node;
}

const fmtDate = (iso) => {
  const [y, m, d] = iso.split("-").map(Number);
  return new Intl.DateTimeFormat("fr-FR", { weekday: "short", day: "numeric", month: "short" })
    .format(new Date(y, m - 1, d));
};
const signed = (n) => (n > 0 ? `+${n}` : String(n));

let D; // données

function teamTag(id) {
  const t = D.teams[id];
  return el("span", { class: "team" }, el("span", { class: "dot", style: `background:${t.color}` }), t.name);
}

function formBadges(form) {
  return el("span", { class: "badges" }, form.map((r) =>
    el("span", { class: `badge ${r}`, title: FORM_TITLE[r], "aria-label": FORM_TITLE[r] }, FORM_LABEL[r])));
}

/* ---------- Classement ---------- */
function renderTable() {
  const root = document.getElementById("view-table");
  const rows = D.standings.map((r) => el("tr", {},
    el("td", {}, r.rank),
    el("td", {}, teamTag(r.team)),
    el("td", {}, r.p), el("td", { class: "hide-sm" }, r.w), el("td", { class: "hide-sm" }, r.d),
    el("td", { class: "hide-sm" }, r.l), el("td", { class: "hide-sm" }, r.gf), el("td", { class: "hide-sm" }, r.ga),
    el("td", {}, signed(r.gd)), el("td", { class: "pts" }, r.pts),
    el("td", { class: "hide-sm" }, formBadges(r.form))));
  const head = ["#", "Équipe", "J", "G", "N", "P", "BP", "BC", "Diff", "Pts", "Forme"];
  const hideAt = new Set([3, 4, 5, 6, 7, 10]); // masquées sur petit écran
  root.replaceChildren(
    el("div", { class: "toolbar" },
      el("h2", {}, `Classement après ${D.meta.current_matchday} journée${D.meta.current_matchday > 1 ? "s" : ""}`),
      el("button", { class: "btn", type: "button", onclick: exportTablePng }, "Exporter en image (PNG)")),
    el("div", { class: "card table-wrap" },
      el("table", {},
        el("thead", {}, el("tr", {}, head.map((h, i) => el("th", { scope: "col", class: hideAt.has(i) ? "hide-sm" : false }, h)))),
        el("tbody", {}, rows))),
    el("p", { class: "note" }, "Départage : points, différence de buts, buts marqués, puis ordre alphabétique. J = joués, G/N/P = gagnés/nuls/perdus, BP/BC = buts pour/contre."));
}

/* Exports 1080×1350 pour Instagram / TikTok / X. */
const SIGN = () => (D.meta.demo ? "DONNÉES DE DÉMONSTRATION (fictives)" : "Source : Football SN Data");

function drawFrame(title, subtitle) {
  const W = 1080, H = 1350, pad = 60;
  const c = Object.assign(document.createElement("canvas"), { width: W, height: H });
  const g = c.getContext("2d");
  g.fillStyle = "#0b1a12"; g.fillRect(0, 0, W, H);
  g.fillStyle = "#3ccb7a"; g.fillRect(0, 0, W, 14);
  g.textBaseline = "alphabetic"; g.textAlign = "left";
  g.fillStyle = "#ffffff"; g.font = "700 54px system-ui, sans-serif"; g.fillText(title, pad, 120, W - 2 * pad);
  g.fillStyle = "#9db0a3"; g.font = "32px system-ui, sans-serif"; g.fillText(subtitle, pad, 170, W - 2 * pad);
  g.fillStyle = "#9db0a3"; g.font = "26px system-ui, sans-serif"; g.fillText(SIGN(), pad, H - 50);
  return { c, g, W, H, pad };
}

function savePng(canvas, filename) {
  canvas.toBlob((blob) => {
    const a = el("a", { href: URL.createObjectURL(blob), download: filename });
    document.body.append(a); a.click(); a.remove();
    setTimeout(() => URL.revokeObjectURL(a.href), 1000);
  }, "image/png");
}

/* rows : [{ rank, label, sub, color, cols: [texte, ...] }], colHeads : [{ text, x }] */
function drawRows({ g, W, H, pad }, rows, colHeads, opts = {}) {
  const top = 230, rowH = Math.min(opts.maxRow || 120, (H - top - 150) / rows.length);
  g.font = "600 24px system-ui, sans-serif"; g.fillStyle = "#9db0a3"; g.textAlign = "right";
  colHeads.forEach((h) => g.fillText(h.text, h.x, top - 14));
  rows.forEach((r, i) => {
    const y = top + i * rowH, mid = y + rowH / 2 + (r.sub ? 2 : 12);
    g.fillStyle = i % 2 ? "#10241a" : "#0e2016"; g.fillRect(pad - 20, y, W - 2 * pad + 40, rowH);
    g.fillStyle = r.color; g.fillRect(pad - 20, y, 8, rowH);
    g.textAlign = "left"; g.fillStyle = "#9db0a3"; g.font = "600 34px system-ui, sans-serif"; g.fillText(String(r.rank), pad, mid);
    g.fillStyle = "#ffffff"; g.font = "600 38px system-ui, sans-serif"; g.fillText(r.label, pad + 70, mid, 470);
    if (r.sub) { g.fillStyle = "#9db0a3"; g.font = "26px system-ui, sans-serif"; g.fillText(r.sub, pad + 70, mid + 34, 470); }
    g.textAlign = "right";
    r.cols.forEach((t, k) => {
      g.fillStyle = k === r.cols.length - 1 ? "#3ccb7a" : "#c9d6cd";
      g.font = k === r.cols.length - 1 ? "700 42px system-ui, sans-serif" : "34px system-ui, sans-serif";
      g.fillText(t, colHeads[k].x, y + rowH / 2 + 12);
    });
  });
}

function exportTablePng() {
  const f = drawFrame(D.meta.competition, `${D.meta.season} · après la J${D.meta.current_matchday}`);
  drawRows(f, D.standings.map((r) => ({
    rank: r.rank, label: D.teams[r.team].name, color: D.teams[r.team].color, cols: [String(r.p), signed(r.gd), String(r.pts)],
  })), [{ text: "J", x: 700 }, { text: "Diff", x: 800 }, { text: "Pts", x: 960 }]);
  savePng(f.c, `classement-J${D.meta.current_matchday}.png`);
}

function exportScorersPng(list, teamName) {
  const f = drawFrame("Meilleurs buteurs", `${D.meta.competition} · ${teamName || "toutes les équipes"} · après la J${D.meta.current_matchday}`);
  drawRows(f, list.slice(0, 10).map((p) => ({
    rank: p.rank, label: p.player, sub: D.teams[p.team].name, color: D.teams[p.team].color,
    cols: [String(p.assists), String(p.goals)],
  })), [{ text: "Passes", x: 800 }, { text: "Buts", x: 960 }], { maxRow: 110 });
  savePng(f.c, `buteurs-J${D.meta.current_matchday}.png`);
}

/* ---------- Journées ---------- */
function goalLabel(g) {
  const min = g.minute ? `${g.minute}' ` : "";
  return `${min}${g.player}${g.type === "pen" ? " (pen.)" : g.type === "og" ? " (csc)" : ""}`;
}

function matchItem(m, highlight) {
  const score = m.played
    ? el("span", { class: "score" }, `${m.hg} – ${m.ag}`)
    : el("span", { class: "score todo" }, "à jouer");
  return el("li", {},
    el("span", { class: "date" }, fmtDate(m.date)),
    el("span", { class: "home" }, highlight === m.home ? el("strong", {}, D.teams[m.home].name) : D.teams[m.home].name),
    score,
    el("span", { class: "away" }, highlight === m.away ? el("strong", {}, D.teams[m.away].name) : D.teams[m.away].name),
    m.goals && m.goals.length > 0 && el("div", { class: "events" },
      el("div", { class: "h" }, m.goals.filter((g) => g.team === m.home).map((g) => el("span", {}, goalLabel(g)))),
      el("div", { class: "a" }, m.goals.filter((g) => g.team === m.away).map((g) => el("span", {}, goalLabel(g))))));
}

function renderMatchday() {
  const root = document.getElementById("view-matchday");
  const mds = D.meta.matchdays;
  const select = el("select", { id: "md-select", "aria-label": "Journée" },
    mds.map((md) => el("option", { value: md }, `Journée ${md}`)));
  select.value = String(D.meta.current_matchday);
  const list = el("ul", { class: "matches" });
  const draw = () => list.replaceChildren(...D.matches.filter((m) => m.matchday === Number(select.value)).map((m) => matchItem(m)));
  select.addEventListener("change", draw);
  root.replaceChildren(el("div", { class: "toolbar" }, el("h2", {}, "Résultats et calendrier"), select), el("div", { class: "card" }, list));
  draw();
}

/* ---------- Graphiques ---------- */
function barChart(data) {
  const W = 640, H = 220, m = { l: 30, r: 10, t: 14, b: 28 };
  const max = Math.max(1, ...data.map((d) => d.goals));
  const bw = (W - m.l - m.r) / data.length;
  const s = svg("svg", { class: "chart", viewBox: `0 0 ${W} ${H}`, role: "img", "aria-label": "Buts par journée" });
  for (let i = 0; i <= 4; i++) {
    const y = H - m.b - ((H - m.t - m.b) * i) / 4;
    s.append(svg("line", { class: "grid", x1: m.l, x2: W - m.r, y1: y, y2: y }),
      svg("text", { x: m.l - 6, y: y + 4, "text-anchor": "end" }, Math.round((max * i) / 4)));
  }
  data.forEach((d, i) => {
    const h = ((H - m.t - m.b) * d.goals) / max, x = m.l + i * bw + bw * 0.15, y = H - m.b - h;
    s.append(svg("rect", { x, y, width: bw * 0.7, height: h, rx: 3, fill: "var(--accent)" }),
      svg("text", { x: x + bw * 0.35, y: y - 4, "text-anchor": "middle" }, d.goals),
      svg("text", { x: x + bw * 0.35, y: H - 10, "text-anchor": "middle" }, `J${d.matchday}`));
  });
  return s;
}

function rankChart() {
  const { matchdays, ranks } = D.rank_history;
  const n = D.standings.length;
  if (matchdays.length < 2) return el("p", { class: "note" }, "L'évolution du classement apparaît à partir de 2 journées jouées.");
  const W = 640, H = 340, m = { l: 28, r: 56, t: 14, b: 26 };
  const x = (i) => m.l + ((W - m.l - m.r) * i) / (matchdays.length - 1);
  const y = (rank) => m.t + ((H - m.t - m.b) * (rank - 1)) / Math.max(1, n - 1);
  const s = svg("svg", { class: "chart", viewBox: `0 0 ${W} ${H}`, role: "img", "aria-label": "Évolution du classement par journée" });
  for (let r = 1; r <= n; r++) {
    s.append(svg("line", { class: "grid", x1: m.l, x2: W - m.r, y1: y(r), y2: y(r) }),
      svg("text", { x: m.l - 8, y: y(r) + 4, "text-anchor": "end" }, r));
  }
  matchdays.forEach((md, i) => s.append(svg("text", { x: x(i), y: H - 8, "text-anchor": "middle" }, `J${md}`)));
  Object.entries(ranks).forEach(([id, rs]) => {
    const pts = rs.map((r, i) => `${x(i)},${y(r)}`).join(" ");
    s.append(svg("polyline", { points: pts, fill: "none", stroke: D.teams[id].color, "stroke-width": 2.5, "stroke-linejoin": "round" }),
      svg("circle", { cx: x(rs.length - 1), cy: y(rs.at(-1)), r: 4, fill: D.teams[id].color }),
      svg("text", { x: x(rs.length - 1) + 8, y: y(rs.at(-1)) + 4, style: "fill:var(--ink)" }, D.teams[id].short));
  });
  return s;
}

/* ---------- Buteurs ---------- */
function playerTable(list, cols) {
  return el("div", { class: "card table-wrap" }, el("table", {},
    el("thead", {}, el("tr", {}, el("th", { scope: "col" }, "#"), el("th", { scope: "col" }, "Joueur"),
      cols.map((c) => el("th", { scope: "col", class: "num" }, c.label)))),
    el("tbody", {}, list.map((p) => el("tr", {},
      el("td", {}, p.rank),
      el("td", { class: "player" },
        el("span", { class: "team" }, el("span", { class: "dot", style: `background:${D.teams[p.team].color}` }), p.player),
        el("div", { class: "small" }, D.teams[p.team].name)),
      cols.map((c) => el("td", { class: c.main ? "num pts" : "num" }, c.get(p))))))));
}

/* Rangs recalculés dans une sélection (filtre par équipe). Même règle que build.py : ex æquo = même rang. */
function rerank(list, keyOf) {
  let prev = null, rank = 0;
  return list.map((p, i) => {
    const k = keyOf(p).join("|");
    if (k !== prev) { rank = i + 1; prev = k; }
    return { ...p, rank };
  });
}

function renderScorers() {
  const root = document.getElementById("view-scorers");
  const st = D.stats;
  if (D.scorers.length === 0) {
    root.replaceChildren(el("h2", {}, "Buteurs"),
      el("p", { class: "empty" }, "Aucun but détaillé pour l'instant. Ajoutez vos lignes dans data/goals.csv (voir le README), puis relancez scripts/build.py."));
    return;
  }
  const select = el("select", { "aria-label": "Filtrer par équipe" }, el("option", { value: "" }, "Toutes les équipes"),
    D.standings.map((r) => el("option", { value: r.team }, D.teams[r.team].name)));
  const out = el("div");
  const pct = st.goals ? Math.round((100 * st.goals_recorded) / st.goals) : 0;
  const draw = () => {
    const team = select.value;
    const keep = (p) => !team || p.team === team;
    const scorers = rerank(D.scorers.filter(keep), (p) => [p.goals, p.pens, p.assists]);
    const assisters = rerank(D.assisters.filter(keep), (p) => [p.assists, p.goals]);
    const name = team ? D.teams[team].name : "";
    out.replaceChildren(
      el("div", { class: "toolbar" }, el("h2", {}, "Classement des buteurs"),
        el("button", { class: "btn", type: "button", onclick: () => exportScorersPng(scorers, name) }, "Exporter le top 10 (PNG)")),
      playerTable(scorers.slice(0, 20), [
        { label: "Buts", main: true, get: (p) => p.goals },
        { label: "Pen.", get: (p) => p.pens },
        { label: "Passes", get: (p) => p.assists }]),
      el("h2", {}, "Classement des passeurs"),
      assisters.length ? playerTable(assisters.slice(0, 10), [
        { label: "Passes", main: true, get: (p) => p.assists },
        { label: "Buts", get: (p) => p.goals }]) : el("p", { class: "empty" }, "Aucune passe décisive renseignée."));
  };
  select.addEventListener("change", draw);
  root.replaceChildren(
    el("div", { class: "toolbar" }, el("h2", {}, "Buteurs"), select),
    el("p", { class: "note coverage" }, `Buts détaillés : ${st.goals_recorded} sur ${st.goals} (${pct} %). Les contre son camp sont comptés pour l'équipe, pas pour le joueur.`),
    out);
  draw();
}

/* ---------- Stats ---------- */
function rankList(items, unit) {
  return el("ol", { class: "rank" }, items.map((i) =>
    el("li", {}, teamTag(i.team), el("span", { class: "v" }, `${i.value} ${unit}`))));
}

function renderStats() {
  const s = D.stats, root = document.getElementById("view-stats");
  const kpi = (v, label) => el("div", { class: "kpi" }, el("b", {}, v), el("span", {}, label));
  const bw = s.biggest_win;
  root.replaceChildren(
    el("h2", {}, "Chiffres clés"),
    el("div", { class: "kpis" },
      kpi(s.played, "matchs joués"), kpi(s.goals, "buts"), kpi(s.goals_per_match, "buts par match"),
      kpi(`${s.home_wins_pct}%`, "victoires à domicile"), kpi(`${s.draws_pct}%`, "matchs nuls"), kpi(`${s.away_wins_pct}%`, "victoires à l'extérieur")),
    bw && el("p", { class: "note" }, `Plus large score : ${D.teams[bw.home].name} ${bw.hg} – ${bw.ag} ${D.teams[bw.away].name} (J${bw.matchday}).`),
    el("div", { class: "two" },
      el("div", {}, el("h2", {}, "Meilleures attaques"), el("div", { class: "card" }, rankList(s.best_attack, "buts"))),
      el("div", {}, el("h2", {}, "Meilleures défenses"), el("div", { class: "card" }, rankList(s.best_defense, "encaissés")))),
    el("h2", {}, "Buts par journée"), el("div", { class: "card" }, barChart(s.goals_per_matchday)),
    el("h2", {}, "Évolution du classement"), el("div", { class: "card" }, rankChart()));
}

/* ---------- Équipes ---------- */
function squadCard(id) {
  const byName = new Map();
  for (const p of [...D.scorers, ...D.assisters].filter((x) => x.team === id)) byName.set(p.player, p);
  const list = [...byName.values()].sort((a, b) => b.goals - a.goals || b.assists - a.assists || a.player.localeCompare(b.player, "fr"));
  if (list.length === 0) return null;
  return el("div", {}, el("h2", {}, "Buteurs et passeurs"),
    el("div", { class: "card table-wrap" }, el("table", {},
      el("thead", {}, el("tr", {}, el("th", { scope: "col" }, "Joueur"), el("th", { scope: "col", class: "num" }, "Buts"), el("th", { scope: "col", class: "num" }, "Passes"))),
      el("tbody", {}, list.map((p) => el("tr", {}, el("td", { class: "player" }, p.player), el("td", { class: "num pts" }, p.goals), el("td", { class: "num" }, p.assists)))))),
    el("h2", {}, "Matchs"));
}

function renderTeam() {
  const root = document.getElementById("view-team");
  const select = el("select", { "aria-label": "Équipe" },
    D.standings.map((r) => el("option", { value: r.team }, D.teams[r.team].name)));
  const body = el("div");
  const draw = () => {
    const id = select.value, r = D.standings.find((x) => x.team === id), t = D.teams[id];
    const ms = D.matches.filter((m) => m.home === id || m.away === id);
    const kpi = (v, l) => el("div", { class: "kpi" }, el("b", {}, v), el("span", {}, l));
    body.replaceChildren(
      el("p", { class: "note" }, `${t.city} · ${r.rank}${r.rank === 1 ? "er" : "e"} au classement`),
      el("div", { class: "kpis" }, kpi(r.pts, "points"), kpi(`${r.w}-${r.d}-${r.l}`, "G-N-P"),
        kpi(`${r.gf}:${r.ga}`, "buts pour : contre"), kpi(signed(r.gd), "différence de buts")),
      el("p", {}, "Forme récente : ", formBadges(r.form)),
      squadCard(id),
      el("div", { class: "card" }, el("ul", { class: "matches" }, ms.map((m) => matchItem(m, id)))));
  };
  select.addEventListener("change", draw);
  root.replaceChildren(el("div", { class: "toolbar" }, el("h2", {}, "Fiche équipe"), select), body);
  draw();
}

/* ---------- Onglets + démarrage ---------- */
function setupTabs() {
  const tabs = [...document.querySelectorAll('[role="tab"]')];
  const show = (tab) => {
    tabs.forEach((t) => {
      const on = t === tab;
      t.setAttribute("aria-selected", String(on));
      document.getElementById(t.getAttribute("aria-controls")).hidden = !on;
    });
    history.replaceState(null, "", `#${tab.id.replace("tab-", "")}`);
  };
  tabs.forEach((t) => t.addEventListener("click", () => show(t)));
  const wanted = document.getElementById(`tab-${location.hash.slice(1)}`);
  if (wanted) show(wanted);
}

async function main() {
  try {
    const res = await fetch("data.json", { cache: "no-cache" });
    if (!res.ok) throw new Error(`data.json introuvable (HTTP ${res.status})`);
    D = await res.json();
    document.getElementById("competition").textContent = D.meta.competition;
    document.getElementById("season").textContent = D.meta.season;
    document.getElementById("demo-banner").hidden = !D.meta.demo;
    document.getElementById("generated").textContent = `Mis à jour le ${D.meta.generated}.`;
    document.title = `${D.meta.competition} — Football SN Data`;
    renderTable(); renderMatchday(); renderScorers(); renderStats(); renderTeam(); setupTabs();
  } catch (e) {
    const box = document.getElementById("error");
    box.textContent = `Impossible de charger les données : ${e.message}. Lancez « python3 scripts/build.py » puis servez le dossier site/ (ex. python3 -m http.server -d site).`;
    box.hidden = false;
  }
}
main();
