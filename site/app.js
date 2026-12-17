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
  for (const kid of kids.flat(Infinity)) { // tableaux imbriqués acceptés
    if (kid == null || kid === false) continue;
    node.append(kid.nodeType ? kid : document.createTextNode(String(kid)));
  }
  return node;
}

/* Remplace le contenu d'un nœud. À utiliser à la place de node.replaceChildren(), qui écrit « false »/« null »
   et « [object HTMLDivElement] » quand on lui passe false, null ou un tableau. */
function fill(node, ...kids) {
  node.replaceChildren();
  return build(node, {}, kids);
}

const fmtDate = (iso) => {
  const [y, m, d] = iso.split("-").map(Number);
  return new Intl.DateTimeFormat("fr-FR", { weekday: "short", day: "numeric", month: "short" })
    .format(new Date(y, m - 1, d));
};
const signed = (n) => (n > 0 ? `+${n}` : String(n));

let D; // données

function teamMark(id, big) {
  const t = D.teams[id];
  const dot = el("span", { class: big ? "dot big" : "dot", style: `background:${t.color}` });
  if (!t.logo) return dot;
  const img = el("img", { class: big ? "logo big" : "logo", src: t.logo, alt: "", loading: "lazy" });
  img.addEventListener("error", () => img.replaceWith(dot));
  return img;
}

function teamTag(id) {
  return el("span", { class: "team" }, teamMark(id), D.teams[id].name);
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
  fill(root, 
    el("div", { class: "toolbar" },
      el("h2", {}, D.stats.played === 0 ? "Classement" : `Classement après ${D.meta.current_matchday} journée${D.meta.current_matchday > 1 ? "s" : ""}`),
      D.stats.played > 0 && el("button", { class: "btn", type: "button", onclick: exportTablePng }, "Exporter en image (PNG)")),
    D.stats.played === 0 && el("p", { class: "empty" }, "Aucun match joué pour l'instant : les équipes sont classées par ordre alphabétique."),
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

/* Charge les logos des équipes données (Map id -> Image ; absent si pas de logo ou échec de chargement). */
function loadLogos(ids) {
  const out = new Map();
  return Promise.all([...new Set(ids)].map((id) => new Promise((resolve) => {
    const src = D.teams[id] && D.teams[id].logo;
    if (!src) return resolve();
    const img = new Image();
    img.onload = () => { out.set(id, img); resolve(); };
    img.onerror = () => resolve();
    img.src = src;
  }))).then(() => out);
}

/* rows : [{ rank, label, sub, color, logo?, cols: [texte, ...] }], colHeads : [{ text, x }] */
function drawRows({ g, W, H, pad }, rows, colHeads, opts = {}) {
  const lx = rows.some((r) => r.logo) ? 76 : 0; // place réservée aux logos
  const top = 230, rowH = Math.min(opts.maxRow || 120, (H - top - 150) / rows.length);
  g.font = "600 24px system-ui, sans-serif"; g.fillStyle = "#9db0a3"; g.textAlign = "right";
  colHeads.forEach((h) => g.fillText(h.text, h.x, top - 14));
  rows.forEach((r, i) => {
    const y = top + i * rowH, mid = y + rowH / 2 + (r.sub ? 2 : 12);
    g.fillStyle = i % 2 ? "#10241a" : "#0e2016"; g.fillRect(pad - 20, y, W - 2 * pad + 40, rowH);
    g.fillStyle = r.color; g.fillRect(pad - 20, y, 8, rowH);
    g.textAlign = "left"; g.fillStyle = "#9db0a3"; g.font = "600 34px system-ui, sans-serif"; g.fillText(String(r.rank), pad, mid);
    if (lx && !r.logo) { g.fillStyle = r.color; g.beginPath(); g.arc(pad + 94, y + rowH / 2, 13, 0, Math.PI * 2); g.fill(); }  // pas de logo : pastille
    if (r.logo) {
      const box = Math.min(64, rowH - 14), k = Math.min(box / r.logo.naturalWidth, box / r.logo.naturalHeight);
      const w = r.logo.naturalWidth * k, h = r.logo.naturalHeight * k;
      g.drawImage(r.logo, pad + 62 + (box - w) / 2, y + (rowH - h) / 2, w, h);
    }
    g.fillStyle = "#ffffff"; g.font = "600 38px system-ui, sans-serif"; g.fillText(r.label, pad + 70 + lx, mid, 470 - lx);
    if (r.sub) { g.fillStyle = "#9db0a3"; g.font = "26px system-ui, sans-serif"; g.fillText(r.sub, pad + 70 + lx, mid + 34, 470 - lx); }
    g.textAlign = "right";
    r.cols.forEach((t, k) => {
      g.fillStyle = k === r.cols.length - 1 ? "#3ccb7a" : "#c9d6cd";
      g.font = k === r.cols.length - 1 ? "700 42px system-ui, sans-serif" : "34px system-ui, sans-serif";
      g.fillText(t, colHeads[k].x, y + rowH / 2 + 12);
    });
  });
}

async function exportTablePng() {
  const logos = await loadLogos(D.standings.map((r) => r.team));
  const f = drawFrame(D.meta.competition, `${D.meta.season} · après la J${D.meta.current_matchday}`);
  drawRows(f, D.standings.map((r) => ({
    rank: r.rank, label: D.teams[r.team].name, color: D.teams[r.team].color, logo: logos.get(r.team), cols: [String(r.p), signed(r.gd), String(r.pts)],
  })), [{ text: "J", x: 700 }, { text: "Diff", x: 800 }, { text: "Pts", x: 960 }]);
  savePng(f.c, `classement-J${D.meta.current_matchday}.png`);
}

async function exportScorersPng(list, teamName) {
  const logos = await loadLogos(list.slice(0, 10).map((p) => p.team));
  const partial = D.stats.goals_recorded < D.stats.goals; // buts pas tous détaillés : le dire sur l'image partagée
  const f = drawFrame(partial ? "Buteurs · classement partiel" : "Meilleurs buteurs",
    `${D.meta.competition} · ${teamName || "toutes les équipes"} · ${partial ? `${D.stats.goals_recorded} buts sur ${D.stats.goals} détaillés` : `après la J${D.meta.current_matchday}`}`);
  drawRows(f, list.slice(0, 10).map((p) => ({
    rank: p.rank, label: p.player, sub: D.teams[p.team].name, color: D.teams[p.team].color, logo: logos.get(p.team),
    cols: [String(p.assists), String(p.goals)],
  })), [{ text: "Passes", x: 800 }, { text: "Buts", x: 960 }], { maxRow: 110 });
  savePng(f.c, `buteurs-J${D.meta.current_matchday}.png`);
}

/* ---------- Journées ---------- */
let PLAYER_ID = new Map(); // "équipe|nom" -> id du profil

function playerLink(team, name, text) {
  const id = PLAYER_ID.get(`${team}|${name}`);
  return id ? el("a", { class: "plink", href: `#joueur=${id}` }, text ?? name) : (text ?? name);
}

function goalLine(g, m) {
  const min = g.minute ? `${g.minute}' ` : "";
  // pour un csc, le joueur appartient à l'équipe adverse de celle qui reçoit le but
  const team = g.type === "og" ? (g.team === m.home ? m.away : m.home) : g.team;
  return el("span", {}, min, playerLink(team, g.player), g.type === "pen" ? " (pen.)" : g.type === "og" ? " (csc)" : "");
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
      el("div", { class: "h" }, m.goals.filter((g) => g.team === m.home).map((g) => goalLine(g, m))),
      el("div", { class: "a" }, m.goals.filter((g) => g.team === m.away).map((g) => goalLine(g, m)))));
}

function renderMatchday() {
  const root = document.getElementById("view-matchday");
  const mds = D.meta.matchdays;
  if (mds.length === 0) {
    fill(root, el("h2", {}, "Résultats et calendrier"),
      el("p", { class: "empty" }, "Aucun match au calendrier. Importez-le avec scripts/saisie.py (voir le README)."));
    return;
  }
  const select = el("select", { id: "md-select", "aria-label": "Journée" },
    mds.map((md) => el("option", { value: md }, `Journée ${md}`)));
  select.value = String(D.meta.current_matchday);
  const list = el("ul", { class: "matches" });
  const draw = () => fill(list, ...D.matches.filter((m) => m.matchday === Number(select.value)).map((m) => matchItem(m)));
  select.addEventListener("change", draw);
  fill(root, el("div", { class: "toolbar" }, el("h2", {}, "Résultats et calendrier"), select), el("div", { class: "card" }, list));
  draw();
}

/* ---------- Graphiques ---------- */
function barChart(data, label = "Buts par journée") {
  const W = 640, H = 220, m = { l: 30, r: 10, t: 14, b: 28 };
  const max = Math.max(1, ...data.map((d) => d.goals));
  const bw = (W - m.l - m.r) / data.length;
  const step = Math.ceil(data.length / 15); // une étiquette de journée sur `step` si la saison est longue
  const ticks = Math.min(4, max);
  const s = svg("svg", { class: "chart", viewBox: `0 0 ${W} ${H}`, role: "img", "aria-label": label });
  for (let i = 0; i <= ticks; i++) {
    const y = H - m.b - ((H - m.t - m.b) * i) / ticks;
    s.append(svg("line", { class: "grid", x1: m.l, x2: W - m.r, y1: y, y2: y }),
      svg("text", { x: m.l - 6, y: y + 4, "text-anchor": "end" }, Math.round((max * i) / ticks)));
  }
  data.forEach((d, i) => {
    const h = ((H - m.t - m.b) * d.goals) / max, x = m.l + i * bw + bw * 0.15, y = H - m.b - h;
    s.append(svg("rect", { x, y, width: bw * 0.7, height: h, rx: 3, fill: "var(--accent)" }));
    if (d.goals > 0) s.append(svg("text", { x: x + bw * 0.35, y: y - 4, "text-anchor": "middle" }, d.goals));
    if (i % step === 0) s.append(svg("text", { x: x + bw * 0.35, y: H - 10, "text-anchor": "middle" }, `J${d.matchday}`));
  });
  return s;
}

function rankChart(only = null) {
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
  Object.entries(ranks).filter(([id]) => !only || only.includes(id)).forEach(([id, rs]) => {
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
        el("span", { class: "team" }, teamMark(p.team), playerLink(p.team, p.player)),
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
    fill(root, el("h2", {}, "Buteurs"),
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
    fill(out, 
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
  fill(root, 
    el("div", { class: "toolbar" }, el("h2", {}, "Buteurs"), select),
    el("p", { class: "note coverage" }, `Buts détaillés : ${st.goals_recorded} sur ${st.goals} (${pct} %).${st.goals_recorded < st.goals ? " Classement partiel : seuls les buts détaillés sont comptés." : ""} Les contre son camp sont comptés pour l'équipe, pas pour le joueur.`),
    out);
  draw();
}

/* ---------- Joueurs ---------- */
const plain = (t) => t.normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase();
const playerFilters = { q: "", team: "" }; // conservés quand on revient de la page d'un joueur

function renderPlayersView(id) {
  const root = document.getElementById("view-players");
  if (id) renderPlayerDetail(root, id);
  else renderPlayerList(root);
}

function renderPlayerList(root) {
  document.title = `Joueurs — ${D.meta.competition}`;
  if (D.players.length === 0) {
    fill(root, el("h2", {}, "Joueurs"),
      el("p", { class: "empty" }, "Aucun joueur pour l'instant : ils apparaissent dès que data/goals.csv contient des buts (voir le README)."));
    return;
  }
  const search = el("input", { type: "search", class: "search", placeholder: "Rechercher un joueur…", "aria-label": "Rechercher un joueur", value: playerFilters.q });
  const select = el("select", { "aria-label": "Filtrer par équipe" }, el("option", { value: "" }, "Toutes les équipes"),
    D.standings.map((r) => el("option", { value: r.team }, D.teams[r.team].name)));
  select.value = playerFilters.team;
  const out = el("div");
  const LIMIT = 100;
  const draw = () => {
    const q = plain(playerFilters.q.trim());
    const list = D.players.filter((p) => (!playerFilters.team || p.team === playerFilters.team) && (!q || plain(p.player).includes(q)));
    fill(out, 
      el("p", { class: "note", role: "status" }, `${list.length} joueur${list.length > 1 ? "s" : ""}${list.length > LIMIT ? ` · les ${LIMIT} premiers sont affichés, affinez la recherche` : ""}`),
      list.length === 0 ? el("p", { class: "empty" }, "Aucun joueur ne correspond.") : el("div", { class: "card table-wrap" }, el("table", {},
        el("thead", {}, el("tr", {}, el("th", { scope: "col" }, "Joueur"),
          el("th", { scope: "col", class: "num" }, "Buts"), el("th", { scope: "col", class: "num" }, "Passes"))),
        el("tbody", {}, list.slice(0, LIMIT).map((p) => el("tr", {},
          el("td", { class: "player" },
            el("span", { class: "team" }, teamMark(p.team), playerLink(p.team, p.player)),
            el("div", { class: "small" }, D.teams[p.team].name)),
          el("td", { class: "num pts" }, p.goals), el("td", { class: "num" }, p.assists)))))));
  };
  search.addEventListener("input", () => { playerFilters.q = search.value; draw(); });
  select.addEventListener("change", () => { playerFilters.team = select.value; draw(); });
  fill(root, el("div", { class: "toolbar" }, el("h2", {}, "Joueurs"), select), el("div", { class: "toolbar" }, search), out);
  draw();
}

function renderPlayerDetail(root, id) {
  const back = el("a", { class: "back", href: "#players" }, "← Tous les joueurs");
  const p = D.players.find((x) => x.id === id);
  if (!p) {
    document.title = `Joueur introuvable — ${D.meta.competition}`;
    fill(root, back, el("p", { class: "empty" }, "Joueur introuvable. Le lien est peut-être périmé : les données ont été mises à jour."));
    return;
  }
  document.title = `${p.player} — ${D.meta.competition}`;
  const t = D.teams[p.team];
  const kpi = (v, l) => el("div", { class: "kpi" }, el("b", {}, v), el("span", {}, l));
  const ord = (n) => (n === 1 ? "1er" : `${n}e`);
  const ok = rankReliable();
  const ranks = [ok && p.scorer_rank && `${ord(p.scorer_rank)} au classement des buteurs`, ok && p.assist_rank && `${ord(p.assist_rank)} au classement des passeurs`].filter(Boolean);
  // buts par match de l'équipe (les matchs sans but comptent pour 0)
  const perMatch = D.matches.filter((m) => m.played && (m.home === p.team || m.away === p.team))
    .map((m) => ({ matchday: m.matchday, goals: p.log.filter((e) => e.kind === "goal" && e.matchday === m.matchday).length }));
  const venue = (e) => `${e.venue === "home" ? "vs" : "à"} ${D.teams[e.opponent].name}`;
  const eventCell = (e) => e.kind === "goal"
    ? [e.pen ? "But (penalty)" : "But", e.assist ? [" · passe de ", playerLink(p.team, e.assist)] : null]
    : e.kind === "assist" ? ["Passe pour ", playerLink(p.team, e.scorer)] : "But contre son camp";
  const h = el("h2", { tabindex: "-1" }, p.player);
  fill(root, 
    back,
    el("div", { class: "toolbar" }, h,
      el("button", { class: "btn", type: "button", onclick: () => exportPlayerPng(p) }, "Exporter la fiche (PNG)")),
    el("p", { class: "note" }, teamTag(p.team), t.city ? ` · ${t.city}` : "", ranks.length ? ` · ${ranks.join(" · ")}` : ""),
    el("div", { class: "kpis" },
      kpi(p.goals, "buts"), kpi(p.assists, "passes décisives"), kpi(p.contributions, "buts + passes"),
      kpi(p.pens, "penalties marqués"), kpi(p.matches_scored, "matchs avec un but"), kpi(p.best_streak, "meilleure série (matchs d'affilée)"),
      p.own_goals > 0 && kpi(p.own_goals, "contre son camp")),
    p.goals > 0 && el("div", {}, el("h2", {}, "Buts par match"), el("div", { class: "card" }, barChart(perMatch, `Buts de ${p.player} par journée`))),
    el("h2", {}, "Journal"),
    el("div", { class: "card table-wrap" }, el("table", {},
      el("thead", {}, el("tr", {}, el("th", { scope: "col" }, "J"), el("th", { scope: "col" }, "Match"), el("th", { scope: "col" }, "Événement"))),
      el("tbody", {}, p.log.map((e) => el("tr", {},
        el("td", {}, `J${e.matchday}`),
        el("td", { class: "player wrap" }, venue(e), el("div", { class: "small" }, `${e.score.replace("-", " – ")} · ${fmtDate(e.date)}`)),
        el("td", { class: "player wrap" }, e.minute ? el("strong", {}, `${e.minute}' `) : null, eventCell(e))))))),
    el("p", { class: "note coverage" }, `Statistiques établies sur les buts détaillés (${D.stats.goals_recorded} sur ${D.stats.goals}). Séries : matchs consécutifs de l'équipe avec au moins un but.`));
  window.scrollTo(0, 0);
  h.focus({ preventScroll: true });
}

function exportPlayerPng(p) {
  const t = D.teams[p.team];
  const f = drawFrame(p.player, `${t.name} · ${D.meta.competition}`);
  const { g, pad } = f;
  g.fillStyle = t.color; g.fillRect(pad, 200, 960, 8);
  const tile = (x, y, w, h, value, label, main) => {
    g.fillStyle = "#10241a"; g.fillRect(x, y, w, h);
    g.textAlign = "center";
    g.fillStyle = main ? "#3ccb7a" : "#ffffff"; g.font = `700 ${main ? 170 : 120}px system-ui, sans-serif`;
    g.fillText(String(value), x + w / 2, y + h / 2 + (main ? 40 : 30));
    g.fillStyle = "#9db0a3"; g.font = "30px system-ui, sans-serif"; g.fillText(label, x + w / 2, y + h - 34, w - 20);
  };
  tile(pad, 250, 300, 340, p.goals, "Buts", true);
  tile(pad + 330, 250, 300, 340, p.assists, "Passes", true);
  tile(pad + 660, 250, 300, 340, p.contributions, "Buts + passes", true);
  tile(pad, 620, 300, 260, p.matches_scored, "Matchs avec but");
  tile(pad + 330, 620, 300, 260, p.best_streak, "Meilleure série");
  tile(pad + 660, 620, 300, 260, p.pens, "Penalties");
  g.textAlign = "left"; g.fillStyle = "#3ccb7a"; g.font = "600 40px system-ui, sans-serif";
  if (p.scorer_rank && rankReliable()) g.fillText(`${p.scorer_rank === 1 ? "1er" : p.scorer_rank + "e"} au classement des buteurs`, pad, 970, 960);
  if (p.assist_rank && rankReliable()) g.fillText(`${p.assist_rank === 1 ? "1er" : p.assist_rank + "e"} au classement des passeurs`, pad, 1030, 960);
  savePng(f.c, `joueur-${p.id}.png`);
}

/* ---------- Comparer deux équipes ---------- */
const dec = (v) => (Number.isInteger(v) ? String(v) : v.toFixed(2).replace(".", ","));
/* Les moyennes par match ont toujours 2 décimales (« 2,00 » et non « 2 ») pour rester comparables. */
const fmtMetric = (m, v) => (m.avg ? v.toFixed(2).replace(".", ",") : dec(v));
const METRICS = [
  { label: "Classement", get: (s) => s.rank, better: "low", bar: false },
  { label: "Points", get: (s) => s.pts, better: "high" },
  { label: "Points par match", get: (s) => s.ppm, better: "high", avg: true },
  { label: "Victoires", get: (s) => s.w, better: "high" },
  { label: "Défaites", get: (s) => s.l, better: "low" },
  { label: "Buts marqués", get: (s) => s.gf, better: "high" },
  { label: "Buts encaissés", get: (s) => s.ga, better: "low" },
  { label: "Buts marqués par match", get: (s) => s.gf_pm, better: "high", avg: true },
  { label: "Buts encaissés par match", get: (s) => s.ga_pm, better: "low", avg: true },
  { label: "Matchs sans encaisser", get: (s) => s.clean_sheets, better: "high" },
  { label: "Matchs sans marquer", get: (s) => s.failed_to_score, better: "low" },
  { label: "Points à domicile", get: (s) => s.home.pts, better: "high" },
  { label: "Points à l'extérieur", get: (s) => s.away.pts, better: "high" },
  { label: "Meilleure série sans défaite", get: (s) => s.unbeaten_streak, better: "high" },
  { label: "Meilleure série de victoires", get: (s) => s.win_streak, better: "high" },
];

/* "a", "b" ou null (égalité) : l'équipe qui a la meilleure valeur pour cet indicateur */
function winner(metric, va, vb) {
  if (va === vb) return null;
  return (metric.better === "high") === (va > vb) ? "a" : "b";
}

/* Résume les confrontations directes jouées entre a et b (du point de vue de a). */
function headToHead(a, b) {
  const all = D.matches.filter((m) => (m.home === a && m.away === b) || (m.home === b && m.away === a));
  const sum = { all, played: 0, winsA: 0, draws: 0, winsB: 0, goalsA: 0, goalsB: 0 };
  for (const m of all.filter((x) => x.played)) {
    const [fa, fb] = m.home === a ? [m.hg, m.ag] : [m.ag, m.hg];
    sum.played++; sum.goalsA += fa; sum.goalsB += fb;
    if (fa > fb) sum.winsA++; else if (fa < fb) sum.winsB++; else sum.draws++;
  }
  return sum;
}

/* Choisit deux équipes distinctes valides : le paramètre d'URL d'abord, sinon les deux premières du classement. */
function pickTeams(arg) {
  const [x, y] = (arg || "").split("~");
  const ids = D.standings.map((r) => r.team);
  const a = D.teams[x] ? x : ids[0];
  const b = D.teams[y] && y !== a ? y : ids.find((id) => id !== a);
  return [a, b];
}

function compareRow(metric, sa, sb, ca, cb) {
  const va = metric.get(sa), vb = metric.get(sb), w = winner(metric, va, vb);
  const max = Math.max(va, vb), pct = (v) => (max > 0 ? (100 * v) / max : 0);
  return el("div", { class: "cmp-row" },
    el("span", { class: `cmp-val a${w === "a" ? " win" : ""}` }, fmtMetric(metric, va)),
    el("div", { class: "cmp-mid" },
      el("div", { class: "cmp-label" }, metric.label),
      metric.bar !== false && el("div", { class: "cmp-bars", "aria-hidden": "true" },
        el("div", { class: "half l" }, el("i", { style: `width:${pct(va)}%;background:${ca}` })),
        el("div", { class: "half r" }, el("i", { style: `width:${pct(vb)}%;background:${cb}` })))),
    el("span", { class: `cmp-val b${w === "b" ? " win" : ""}` }, fmtMetric(metric, vb)));
}

function renderCompareView(arg) {
  const root = document.getElementById("view-compare");
  let [a, b] = pickTeams(arg);
  const opts = () => D.standings.map((r) => el("option", { value: r.team }, D.teams[r.team].name));
  const selA = el("select", { "aria-label": "Première équipe" }, opts());
  const selB = el("select", { "aria-label": "Deuxième équipe" }, opts());
  selA.value = a; selB.value = b;
  const out = el("div");
  const sync = () => {
    document.title = `${D.teams[a].name} vs ${D.teams[b].name} — ${D.meta.competition}`;
    history.replaceState(null, "", `#compare=${a}~${b}`); // lien partageable, sans relancer le routage
  };
  selA.addEventListener("change", () => { if (selA.value === b) b = a; a = selA.value; selB.value = b; sync(); draw(); });
  selB.addEventListener("change", () => { if (selB.value === a) a = b; b = selB.value; selA.value = a; sync(); draw(); });

  const draw = () => {
    const A = D.teams[a], B = D.teams[b], sa = D.team_stats[a], sb = D.team_stats[b], h = headToHead(a, b);
    const head = (tid, t, s, side) => el("div", { class: `cmp-team ${side}` },
      teamMark(tid, true), el("b", {}, t.name),
      el("span", { class: "small" }, s.p > 0 ? `${s.rank}${s.rank === 1 ? "er" : "e"} · ${s.pts} pts` : "aucun match joué"));
    const scorer = (s, tid) => s.top_scorer ? [playerLink(tid, s.top_scorer.player), ` (${s.top_scorer.goals})`] : "–";
    const bw = (s) => s.biggest_win ? `${s.biggest_win.score.replace("-", " – ")} ${s.biggest_win.venue === "home" ? "vs" : "à"} ${D.teams[s.biggest_win.opponent].name}` : "–";
    fill(out, 
      el("div", { class: "cmp-head" }, head(a, A, sa, "a"), el("span", { class: "vs" }, "vs"), head(b, B, sb, "b")),
      el("div", { class: "toolbar" }, el("h2", {}, "Face à face"),
        sa.p + sb.p > 0 && el("button", { class: "btn", type: "button", onclick: () => exportComparePng(a, b) }, "Exporter en image (PNG)")),
      sa.p + sb.p === 0 && el("p", { class: "empty" }, "Ces équipes n'ont pas encore joué : la comparaison se remplira avec les résultats."),
      el("div", { class: "card cmp" }, METRICS.map((m) => compareRow(m, sa, sb, A.color, B.color))),
      el("div", { class: "card cmp-extra" },
        el("div", { class: "cmp-row3" }, el("span", {}, formBadges(sa.form)), el("span", { class: "cmp-label" }, "Forme récente"), el("span", {}, formBadges(sb.form))),
        el("div", { class: "cmp-row3" }, el("span", {}, scorer(sa, a)), el("span", { class: "cmp-label" }, "Meilleur buteur"), el("span", {}, scorer(sb, b))),
        el("div", { class: "cmp-row3" }, el("span", {}, bw(sa)), el("span", { class: "cmp-label" }, "Plus large victoire"), el("span", {}, bw(sb)))),
      el("h2", {}, "Confrontations directes"),
      h.all.length === 0 ? el("p", { class: "empty" }, "Ces deux équipes ne se rencontrent pas dans les données.") : [
        h.played > 0 && el("div", { class: "kpis" },
          el("div", { class: "kpi" }, el("b", {}, h.winsA), el("span", {}, `victoire${h.winsA > 1 ? "s" : ""} ${A.short}`)),
          el("div", { class: "kpi" }, el("b", {}, h.draws), el("span", {}, `nul${h.draws > 1 ? "s" : ""}`)),
          el("div", { class: "kpi" }, el("b", {}, h.winsB), el("span", {}, `victoire${h.winsB > 1 ? "s" : ""} ${B.short}`)),
          el("div", { class: "kpi" }, el("b", {}, `${h.goalsA} – ${h.goalsB}`), el("span", {}, "buts (" + A.short + " – " + B.short + ")"))),
        el("div", { class: "card" }, el("ul", { class: "matches" }, h.all.map((m) => matchItem(m))))],
      el("h2", {}, "Évolution du classement"), el("div", { class: "card" }, rankChart([a, b])));
  };

  fill(root, el("h2", {}, "Comparer deux équipes"),
    el("div", { class: "cmp-pick" }, selA, el("span", { class: "vs" }, "vs"), selB), out);
  sync();
  draw();
}

async function exportComparePng(a, b) {
  const logos = await loadLogos([a, b]);
  const A = D.teams[a], B = D.teams[b], sa = D.team_stats[a], sb = D.team_stats[b];
  const f = drawFrame(`${A.name} vs ${B.name}`, `${D.meta.competition} · après la J${D.meta.current_matchday}`);
  const { g, W, H, pad } = f;
  g.fillStyle = A.color; g.fillRect(pad, 200, 470, 8);
  g.fillStyle = B.color; g.fillRect(W - pad - 470, 200, 470, 8);
  const keys = ["Classement", "Points", "Points par match", "Victoires", "Buts marqués", "Buts encaissés",
    "Buts marqués par match", "Buts encaissés par match", "Matchs sans encaisser", "Points à domicile", "Points à l'extérieur"];
  const rows = keys.map((k) => METRICS.find((m) => m.label === k));
  const top = logos.size ? 330 : 250, rowH = Math.min(92, (H - top - 120) / rows.length);
  const drawLogo = (img, x, right) => {  // logo 84 px max, aligné sur le bord de la colonne de son équipe
    const k = Math.min(84 / img.naturalWidth, 84 / img.naturalHeight), w = img.naturalWidth * k, h = img.naturalHeight * k;
    g.drawImage(img, right ? x - w : x, 224 + (84 - h) / 2, w, h);
  };
  if (logos.get(a)) drawLogo(logos.get(a), pad, false);
  if (logos.get(b)) drawLogo(logos.get(b), W - pad, true);
  rows.forEach((m, i) => {
    const y = top + i * rowH, mid = y + rowH / 2 + 12, va = m.get(sa), vb = m.get(sb), w = winner(m, va, vb);
    g.fillStyle = i % 2 ? "#10241a" : "#0e2016"; g.fillRect(pad - 20, y, W - 2 * pad + 40, rowH);
    g.textAlign = "center"; g.fillStyle = "#9db0a3"; g.font = "28px system-ui, sans-serif"; g.fillText(m.label, W / 2, mid, 400);
    g.font = "700 44px system-ui, sans-serif";
    g.textAlign = "left"; g.fillStyle = w === "a" ? "#3ccb7a" : "#c9d6cd"; g.fillText(fmtMetric(m, va), pad, mid);
    g.textAlign = "right"; g.fillStyle = w === "b" ? "#3ccb7a" : "#c9d6cd"; g.fillText(fmtMetric(m, vb), W - pad, mid);
  });
  savePng(f.c, `${a}-vs-${b}.png`);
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
  if (s.played === 0) {
    fill(root, el("h2", {}, "Chiffres clés"),
      el("p", { class: "empty" }, "Les statistiques apparaîtront dès le premier match joué."));
    return;
  }
  fill(root, 
    el("h2", {}, "Chiffres clés"),
    el("div", { class: "kpis" },
      kpi(s.played, "matchs joués"), kpi(s.goals, "buts"), kpi(dec(s.goals_per_match), "buts par match"),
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
      el("tbody", {}, list.map((p) => el("tr", {}, el("td", { class: "player" }, playerLink(p.team, p.player)), el("td", { class: "num pts" }, p.goals), el("td", { class: "num" }, p.assists)))))),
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
    fill(body, 
      el("p", { class: "note" }, [t.city, r.p > 0 && `${r.rank}${r.rank === 1 ? "er" : "e"} au classement`].filter(Boolean).join(" · "),
        (t.city || r.p > 0) && " · ",
        el("a", { class: "plink", href: `#compare=${id}` }, "Comparer avec une autre équipe")),
      el("div", { class: "kpis" }, kpi(r.pts, "points"), kpi(`${r.w}-${r.d}-${r.l}`, "G-N-P"),
        kpi(`${r.gf}:${r.ga}`, "buts pour : contre"), kpi(signed(r.gd), "différence de buts")),
      el("p", {}, "Forme récente : ", formBadges(r.form)),
      squadCard(id),
      ms.length === 0 ? el("p", { class: "empty" }, "Aucun match au calendrier pour cette équipe.")
        : el("div", { class: "card" }, el("ul", { class: "matches" }, ms.map((m) => matchItem(m, id)))));
  };
  select.addEventListener("change", draw);
  fill(root, el("div", { class: "toolbar" }, el("h2", {}, "Fiche équipe"), select), body);
  draw();
}

/* ---------- Onglets + démarrage ---------- */
/* Routage par hash : #classement... pour les onglets, #joueur=<id> pour la page d'un joueur (lien partageable). */
function route() {
  let hash = location.hash.slice(1);
  try { hash = decodeURIComponent(hash); } catch { /* hash mal formé : onglet par défaut */ }
  const eq = hash.indexOf("=");
  const head = eq < 0 ? hash : hash.slice(0, eq), arg = eq < 0 ? "" : hash.slice(eq + 1);
  const name = head === "joueur" ? "players" : head;
  const tabs = [...document.querySelectorAll('[role="tab"]')];
  const current = tabs.find((t) => t.id === `tab-${name}`) || tabs[0];
  tabs.forEach((t) => {
    const on = t === current;
    t.setAttribute("aria-selected", String(on));
    document.getElementById(t.getAttribute("aria-controls")).hidden = !on;
  });
  current.scrollIntoView({ inline: "nearest", block: "nearest" }); // l'onglet actif reste visible dans la barre défilante
  if (current.id === "tab-players") renderPlayersView(head === "joueur" ? arg : null);
  else if (current.id === "tab-compare") renderCompareView(arg);
  else document.title = `${D.meta.competition} — Football SN Data`;
}

function setupTabs() {
  document.querySelectorAll('[role="tab"]').forEach((t) =>
    t.addEventListener("click", () => { location.hash = t.id.replace("tab-", ""); }));
  window.addEventListener("hashchange", route);
  route();
}

// Un rang de buteur n'a de sens que si (presque) tous les buts sont détaillés ; sinon on ne l'affiche pas (ni à l'écran, ni dans le PNG).
function rankReliable() {
  const st = D.stats;
  return st.goals > 0 && st.goals_recorded / st.goals >= 0.8;
}

// Attribution de la source (exigée par la licence RSSSF) : texte + lien cliquable uniquement pour une URL http(s).
function renderSource(meta) {
  const box = document.getElementById("source");
  if (!meta.source || meta.demo) return;
  const kids = [`Source des données : ${meta.source}`];
  if (/^https?:\/\//.test(meta.source_url || "")) {
    const a = document.createElement("a");
    a.href = meta.source_url; a.textContent = meta.source_url; a.rel = "noopener noreferrer";
    kids.push(" (", a, ")");
  }
  if (meta.source_updated) kids.push(` — document mis à jour le ${meta.source_updated}`);
  kids.push(".");
  for (const x of meta.extra_sources || []) {
    kids.push(document.createElement("br"), `${x.label}`);
    if (/^https?:\/\//.test(x.url)) {
      const a = document.createElement("a");
      a.href = x.url; a.textContent = " [lien]"; a.rel = "noopener noreferrer";
      kids.push(a);
    }
  }
  box.replaceChildren(...kids);
  box.hidden = false;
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
    renderSource(D.meta);
    document.title = `${D.meta.competition} — Football SN Data`;
    PLAYER_ID = new Map(D.players.map((p) => [`${p.team}|${p.player}`, p.id]));
    renderTable(); renderMatchday(); renderScorers(); renderStats(); renderTeam(); setupTabs();
  } catch (e) {
    const box = document.getElementById("error");
    box.textContent = `Impossible de charger les données : ${e.message}. Lancez « python3 scripts/build.py » puis servez le dossier site/ (ex. python3 -m http.server -d site).`;
    box.hidden = false;
  }
}
main();
