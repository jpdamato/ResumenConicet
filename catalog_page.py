"""The /revistas page: articles by the category of their journal, journals to check, indexes."""

CATALOG_PAGE = r"""<!DOCTYPE html>
<html lang="es">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>CONICET Digital: revistas e indexación</title>
<style>
.viz-root {
  color-scheme: light;
  --page: #f9f9f9; --surface-1: #ffffff; --text-primary: #191919; --text-secondary: #666666;
  --grid: #e7e7e7; --axis: #c2c2c2; --border: rgba(11,11,11,0.10);
  --s-int: #257de0; --s-nac: #f47230; --s-none: #c2c2c2; --critical: #dc3c3d; --good: #006c10;
}
@media (prefers-color-scheme: dark) {
  :root:where(:not([data-theme="light"])) .viz-root {
    color-scheme: dark;
    --page: #0b0b0b; --surface-1: #191919; --text-primary: #efefef; --text-secondary: #9c9c9c;
    --grid: #303030; --axis: #474747; --border: rgba(255,255,255,0.10);
    --s-int: #338ced; --s-nac: #e76624; --s-none: #5a5a5a; --good: #53c556;
  }
}
* { box-sizing: border-box; }
body { margin: 0; }
[hidden] { display: none !important; }
.viz-root { background: var(--page); color: var(--text-primary); min-height: 100vh;
  font: 14px/1.45 system-ui, -apple-system, "Segoe UI", sans-serif; padding: 24px; }
main { max-width: 1180px; margin: 0 auto; }
h1 { font-size: 22px; margin: 0 0 4px; font-weight: 600; }
h2 { font-size: 15px; margin: 0 0 2px; font-weight: 600; }
h3 { font-size: 14px; margin: 14px 0 6px; font-weight: 600; }
.sub, .note { color: var(--text-secondary); font-size: 13px; margin: 0 0 12px; }
a { color: var(--text-primary); text-decoration: underline; text-decoration-color: var(--axis); }
a:hover { text-decoration-color: var(--text-primary); }
.top { display: flex; justify-content: space-between; align-items: baseline; gap: 12px; flex-wrap: wrap; }
.card, .tile { background: var(--surface-1); border: 1px solid var(--border); border-radius: 10px; padding: 16px; }
.card { margin-bottom: 12px; }
.filters { display: flex; flex-wrap: wrap; gap: 14px; align-items: center; margin: 16px 0 12px; }
.filters label, .check { color: var(--text-secondary); font-size: 13px; }
select, input, textarea { font: inherit; padding: 5px 8px; border-radius: 6px; border: 1px solid var(--axis);
  background: var(--surface-1); color: var(--text-primary); }
input[type="search"] { min-width: 280px; flex: 1; max-width: 440px; }
textarea { width: 100%; min-height: 54px; }
.tiles { display: grid; grid-template-columns: repeat(auto-fit, minmax(200px, 1fr)); gap: 12px; margin-bottom: 12px; }
.tile .label { color: var(--text-secondary); font-size: 13px; }
.tile .value { font-size: 26px; font-weight: 600; margin-top: 2px; }
.tile .hint { color: var(--text-secondary); font-size: 12px; }
.tile.clickable { cursor: pointer; }
.tile.clickable:hover { border-color: var(--text-secondary); }
.legend { display: flex; gap: 14px; flex-wrap: wrap; font-size: 13px; color: var(--text-secondary); margin: 4px 0 10px; }
.legend i { display: inline-block; width: 10px; height: 10px; border-radius: 3px; margin-right: 6px; vertical-align: -1px; }
.tabs { display: flex; gap: 4px; border-bottom: 1px solid var(--grid); margin: 4px 0 12px; }
.tab { font: inherit; padding: 8px 14px; border: none; background: none; cursor: pointer; color: var(--text-secondary);
  border-bottom: 2px solid transparent; margin-bottom: -1px; }
.tab[aria-selected="true"] { color: var(--text-primary); border-bottom-color: var(--text-primary); font-weight: 600; }
.toolbar { display: flex; flex-wrap: wrap; gap: 10px; align-items: center; margin-bottom: 10px; }
.chips { display: flex; flex-wrap: wrap; gap: 6px; }
.chip { font: inherit; font-size: 13px; padding: 3px 10px; border-radius: 999px; cursor: pointer;
  border: 1px solid var(--axis); background: transparent; color: var(--text-secondary); }
.chip[aria-pressed="true"] { background: var(--text-primary); color: var(--surface-1); border-color: var(--text-primary); }
.button { font: inherit; font-size: 13px; padding: 5px 12px; border-radius: 6px; cursor: pointer; text-decoration: none;
  border: 1px solid var(--axis); background: var(--surface-1); color: var(--text-primary); white-space: nowrap; }
.button:hover { border-color: var(--text-secondary); }
.button.primary { background: var(--text-primary); color: var(--surface-1); border-color: var(--text-primary); }
.button.small { font-size: 12px; padding: 2px 8px; }
table { border-collapse: collapse; width: 100%; font-size: 13px; }
th, td { padding: 7px 8px; border-bottom: 1px solid var(--grid); text-align: left; vertical-align: top; }
th { color: var(--text-secondary); font-weight: 500; }
td.num, th.num { text-align: right; font-variant-numeric: tabular-nums; white-space: nowrap; }
tr.pick { cursor: pointer; }
tr.pick:hover td, tr.selected td { background: var(--grid); }
.sub2 { color: var(--text-secondary); font-size: 12px; }
.tag { display: inline-block; font-size: 12px; padding: 1px 7px; margin: 1px 4px 1px 0; border-radius: 4px;
  background: var(--grid); color: var(--text-primary); white-space: nowrap; }
.tag.listed { background: transparent; border: 1px dashed var(--axis); color: var(--text-secondary); }
.lists td { vertical-align: middle; }
mark { background: #ffe08a; color: #1a1a1a; border-radius: 2px; padding: 0 1px; }
.abstract { white-space: pre-line; font-size: 13px; line-height: 1.5; max-width: 900px; }
.snippet { font-size: 13px; margin: 4px 0; }
.snippet b { font-weight: 500; color: var(--text-secondary); }
.cat { font-weight: 600; white-space: nowrap; }
.cat.empty, .cat.unverified { font-weight: 400; color: var(--text-secondary); }
.editor { background: var(--page); border: 1px solid var(--border); border-radius: 8px; padding: 12px; margin: 6px 0; }
.editor .row { display: flex; gap: 8px; flex-wrap: wrap; align-items: center; margin-bottom: 8px; }
.index-group { margin-bottom: 8px; }
.index-group b { display: block; font-size: 12px; color: var(--text-secondary); font-weight: 500; margin-bottom: 4px; }
.index-group label { display: inline-flex; gap: 6px; align-items: center; margin: 0 14px 4px 0; cursor: pointer; }
.links a { margin-right: 12px; font-size: 13px; }
.msg { font-size: 13px; margin-left: 8px; }
.msg.error { color: var(--critical); }
.msg.ok { color: var(--good); }
.more { margin-top: 10px; }
svg { display: block; width: 100%; overflow: visible; }
svg text { fill: var(--text-secondary); font-size: 12px; }
svg .row-label { fill: var(--text-primary); }
svg .hit { fill: transparent; }
svg .row { cursor: pointer; }
svg .row:hover .row-label, svg .row.selected .row-label { text-decoration: underline; }
.tip { position: fixed; pointer-events: none; z-index: 10; background: var(--surface-1); color: var(--text-primary);
  border: 1px solid var(--border); border-radius: 8px; padding: 8px 10px; font-size: 13px;
  box-shadow: 0 4px 16px rgba(0,0,0,.15); display: none; max-width: 300px; }
.tip .k { display: inline-block; width: 8px; height: 8px; border-radius: 2px; margin-right: 6px; }
</style>
</head>
<body>
<div class="viz-root"><main>
  <div class="top">
    <div>
      <h1>Revistas e indexación</h1>
      <p class="sub">Artículos según la categoría de la revista donde se publicaron. La categoría de una revista es la del mejor índice en que está: según tu verificación o, si no la verificaste, según las listas públicas de los índices (DOAJ, MEDLINE, SciELO…).</p>
    </div>
    <div style="text-align:right"><a href="./">← Volver al dashboard</a><div class="note" id="session" style="margin:4px 0 0"></div></div>
  </div>

  <div class="filters">
    <label>Desde <select id="from"></select></label>
    <label>Hasta <select id="to"></select></label>
    <label>Área <select id="area"><option value="">Todas</option></select></label>
  </div>

  <div class="tiles" id="tiles"></div>

  <section class="card">
    <h2>Artículos por categoría de revista</h2>
    <p class="note">Según los años y el área elegidos. Clic en una categoría para ver sus artículos.</p>
    <div class="legend">
      <span><i style="background:var(--s-int)"></i>Revista del exterior</span>
      <span><i style="background:var(--s-nac)"></i>Revista argentina</span>
      <span><i style="background:var(--s-none)"></i>Sin país</span>
    </div>
    <div id="chart"></div>
  </section>

  <section class="card">
    <div class="tabs" role="tablist">
      <button class="tab" role="tab" data-tab="articles" aria-selected="true">Artículos</button>
      <button class="tab" role="tab" data-tab="journals" aria-selected="false">Revistas</button>
      <button class="tab" role="tab" data-tab="terms" aria-selected="false">Términos no científicos</button>
      <button class="tab" role="tab" data-tab="indexes" aria-selected="false">Índices</button>
    </div>

    <div id="tab-articles">
      <div class="toolbar">
        <div class="chips" id="a-chips"></div>
      </div>
      <div class="toolbar">
        <input type="search" id="a-q" placeholder="Buscar en título, autores, revista, ISSN o DOI" autocomplete="off">
        <span class="note" id="a-count" style="margin:0"></span>
        <a class="button" id="a-csv" href="#" download>Descargar CSV</a>
      </div>
      <p class="note">«Vacía»: el artículo no tiene ISSN, ni se encontró por su DOI. Con «ISSN…» lo cargás a mano.</p>
      <div id="a-list"></div>
    </div>

    <div id="tab-journals" hidden>
      <div class="toolbar">
        <div class="chips" id="j-chips"></div>
      </div>
      <div class="toolbar">
        <input type="search" id="j-q" placeholder="Buscar revista por título o ISSN" autocomplete="off">
        <span class="note" id="j-count" style="margin:0"></span>
        <a class="button" id="j-csv" href="#" download>Descargar CSV</a>
      </div>
      <p class="note">Ordenadas por artículos publicados. Clic en una revista para cargar en qué índices está; «Guardar y siguiente» pasa a la próxima de la lista.</p>
      <div id="j-list"></div>
    </div>

    <div id="tab-terms" hidden>
      <p class="note">Artículos cuyo título, resumen o palabras clave contienen alguno de los términos de la lista (malas palabras, términos sexuales…). Muchos tienen usos legítimos (un estudio sobre pornografía, una cita textual): revisá cada caso y marcalo como «Justificado» o «Inapropiado».</p>
      <div class="toolbar"><div class="chips" id="t-groups"></div></div>
      <div class="toolbar"><div class="chips" id="t-states"></div></div>
      <div class="toolbar">
        <select id="t-term"><option value="">Todos los términos</option></select>
        <input type="search" id="t-q" placeholder="Buscar en título, autores, revista o DOI" autocomplete="off">
        <span class="note" id="t-count" style="margin:0"></span>
        <a class="button" id="t-csv" href="#" download>Descargar CSV</a>
      </div>
      <div id="t-list"></div>
      <h3>Lista de términos</h3>
      <p class="note">Mayúsculas y acentos no importan. <code>palabra</code> busca la palabra entera; <code>porn*</code>, las que empiezan así; <code>hijo de puta</code>, esas palabras seguidas. Destildá «Activo» para dejar de buscar un término sin borrarlo.</p>
      <div id="t-terms"></div>
    </div>

    <div id="tab-indexes" hidden>
      <h3 style="margin-top:0">Listas públicas de los índices</h3>
      <p class="note">Precargan en qué índices está cada revista, por ISSN. Valen para las revistas que no verificaste a mano: tu verificación siempre tiene prioridad. Las que no se pueden descargar automáticamente (piden usuario o bloquean descargas automáticas) se bajan en el navegador y se cargan acá.</p>
      <div id="l-list"></div>
      <h3>Páginas web de las revistas</h3>
      <p class="note">Se toman de DOAJ y SciELO al cargar sus listas, y de OpenAlex para el resto. Lo cargado a mano en la ficha de una revista tiene prioridad.</p>
      <div id="w-list"></div>
      <h3>Índices y categorías</h3>
      <p class="note">La categoría de cada índice define la de las revistas que están en él. Si la URL contiene <code>{issn}</code>, la ficha de cada revista arma con ella el enlace de búsqueda.</p>
      <div id="i-list"></div>
    </div>
  </section>
</main></div>
<div class="tip" id="tip"></div>

<script>
const CATS = ["Alta", "Media", "Baja", "Nula", "Sin verificar", "Vacía"];
const JCATS = CATS.slice(0, 5);
const AREAS = ["Ciencias naturales y exactas", "Ciencias sociales", "Humanidades", "Ingenierías y tecnologías",
  "Ciencias médicas y de la salud", "Ciencias agrícolas", "Multidisciplinaria", "Sin área"];
const SCOPES = [["Internacional", "--s-int", "Revista del exterior"], ["Nacional", "--s-nac", "Revista argentina"], ["Sin dato", "--s-none", "Sin país"]];
const fmt = n => (n ?? 0).toLocaleString("es-AR");
const pct = (a, b) => b ? Math.round(100 * a / b) + "%" : "–";
const esc = s => String(s ?? "").replace(/[&<>"]/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"}[c]));
const $ = id => document.getElementById(id);
const listedTags = r => r.listed.map(([n, d]) => `<span class="tag listed" title="Según la lista pública${d ? ": " + esc(d) : ""}">${esc(n)}${d ? " · " + esc(d) : ""}</span>`).join("");
const catClass = c => c === "Vacía" ? "cat empty" : c === "Sin verificar" ? "cat unverified" : "cat";

const state = {from: null, to: null, area: "", tab: "articles",
  articles: {cat: "", q: "", rows: [], total: 0, open: null},
  journals: {cat: "", q: "", rows: [], total: 0, open: null},
  indexes: [],
  terms: {group: "", state: "pendiente", term: "", q: "", rows: [], total: 0, list: []},
  abstracts: {}, openAbstracts: new Set()};

async function api(path, params, body) {
  const options = body ? {method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify(body)}
                       : {cache: "no-store"};
  const response = await fetch(params ? `${path}?${params}` : path, options);
  const data = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(data.error || `HTTP ${response.status}`);
  return data;
}
function filterQuery() {
  const p = new URLSearchParams();
  if (state.from) { p.set("from", state.from); p.set("to", state.to); }
  if (state.area) p.set("area", state.area);
  return p;
}

// ------------------------------------------------------------ tooltip + bars
const tip = $("tip");
document.addEventListener("mousemove", e => {
  const el = e.target.closest("[data-tip]");
  if (!el) { tip.style.display = "none"; return; }
  tip.innerHTML = el.dataset.tip; tip.style.display = "block";
  tip.style.left = Math.min(e.clientX + 14, innerWidth - tip.offsetWidth - 8) + "px";
  tip.style.top = Math.min(e.clientY + 14, innerHeight - tip.offsetHeight - 8) + "px";
});
function tipFor(g) {
  return `<b>${esc(g.key)}</b><br>` + SCOPES.map(([s, v, label]) =>
    `<span class="k" style="background:var(${v})"></span>${label}: ${fmt(g[s])} (${pct(g[s], g.total)})`).join("<br>")
    + `<br>Total: ${fmt(g.total)}`;
}
function hbars(el, groups, selected) {
  const W = el.clientWidth || 600, rowH = 32, bar = 18, labelW = 130, valueW = 70;
  const plotW = Math.max(60, W - labelW - valueW), max = Math.max(1, ...groups.map(g => g.total));
  let svg = `<svg viewBox="0 0 ${W} ${groups.length * rowH}" height="${groups.length * rowH}" role="img">`;
  groups.forEach((g, i) => {
    const y = i * rowH + (rowH - bar) / 2;
    svg += `<g class="row${g.key === selected ? " selected" : ""}" data-cat="${esc(g.key)}">`
      + `<rect class="hit" x="0" y="${i * rowH}" width="${W}" height="${rowH}" data-tip="${esc(tipFor(g))}"></rect>`
      + `<text class="row-label" x="0" y="${y + bar / 2 + 4}" pointer-events="none">${esc(g.key)}</text>`;
    let x0 = labelW;
    const segs = SCOPES.filter(([s]) => g[s] > 0);
    segs.forEach(([s, v], j) => {
      const full = g[s] / max * plotW, w = full - (j < segs.length - 1 ? 2 : 0);
      const r = j === segs.length - 1 ? Math.min(4, w / 2, bar / 2) : 0;
      if (w > 0) svg += `<path d="M${x0},${y}H${x0 + w - r}Q${x0 + w},${y} ${x0 + w},${y + r}V${y + bar - r}Q${x0 + w},${y + bar} ${x0 + w - r},${y + bar}H${x0}Z" fill="var(${v})" data-tip="${esc(tipFor(g))}"/>`;
      x0 += full;
    });
    svg += `<text x="${x0 + 6}" y="${y + bar / 2 + 4}" pointer-events="none">${fmt(g.total)}</text></g>`;
  });
  el.innerHTML = svg + "</svg>";
  el.querySelectorAll(".row").forEach(r => r.onclick = () => { setTab("articles"); setCat("articles", r.dataset.cat); });
}

// ------------------------------------------------------------ summary
async function loadSummary() {
  const s = await api("api/catalog/summary", filterQuery());
  const byCat = Object.fromEntries(s.by_category.map(g => [g.key, g.total]));
  const jByCat = Object.fromEntries(s.journals_by_category);
  const tiles = [
    ["Artículos", fmt(s.articles), `${state.from}–${state.to}${state.area ? " · " + state.area : ""}`, null],
    ["En revistas de categoría alta", pct(byCat["Alta"], s.articles), `${fmt(byCat["Alta"])} artículos`, ["articles", "Alta"]],
    ["Revistas sin verificar", fmt(jByCat["Sin verificar"]), `de ${fmt(s.journals)} revistas · ${fmt(byCat["Sin verificar"])} artículos`, ["journals", "Sin verificar"]],
    ["Artículos sin revista", fmt(byCat["Vacía"]), "sin ISSN ni DOI con ISSN", ["articles", "Vacía"]],
  ];
  $("tiles").innerHTML = tiles.map(([l, v, h, go]) =>
    `<div class="tile${go ? " clickable" : ""}" ${go ? `data-go="${go.join("|")}"` : ""}><div class="label">${l}</div><div class="value">${v}</div><div class="hint">${h}</div></div>`).join("");
  hbars($("chart"), s.by_category, state.articles.cat);
}
$("tiles").onclick = e => {
  const t = e.target.closest("[data-go]"); if (!t) return;
  const [tab, cat] = t.dataset.go.split("|"); setTab(tab); setCat(tab, cat);
};

// ------------------------------------------------------------ tabs and chips
function setTab(tab) {
  state.tab = tab;
  document.querySelectorAll(".tab").forEach(b => b.setAttribute("aria-selected", b.dataset.tab === tab));
  for (const t of ["articles", "journals", "terms", "indexes"]) $(`tab-${t}`).hidden = t !== tab;
  if (tab === "indexes") loadIndexes();
  if (tab === "terms") { loadTerms(); loadFlagged(); }
}
document.querySelectorAll(".tab").forEach(b => b.onclick = () => setTab(b.dataset.tab));

function chips(kind) {
  const L = state[kind], cats = kind === "articles" ? CATS : JCATS;
  $(`${kind[0]}-chips`).innerHTML = ["", ...cats].map(c =>
    `<button class="chip" data-cat="${esc(c)}" aria-pressed="${L.cat === c}">${c || "Todas"}</button>`).join("");
}
function setCat(kind, cat) {
  state[kind].cat = cat; chips(kind); loadList(kind);
  if (kind === "articles") loadSummary().catch(() => {});
}
for (const kind of ["articles", "journals"]) {
  $(`${kind[0]}-chips`).onclick = e => { const c = e.target.closest(".chip"); if (c) setCat(kind, c.dataset.cat); };
  let timer;
  $(`${kind[0]}-q`).oninput = e => { clearTimeout(timer);
    timer = setTimeout(() => { state[kind].q = e.target.value.trim(); loadList(kind); }, 300); };
}

// ------------------------------------------------------------ lists
async function loadList(kind, append = false) {
  const L = state[kind], p = filterQuery();
  if (L.cat) p.set("category", L.cat);
  if (L.q) p.set("q", L.q);
  $(`${kind[0]}-csv`).href = `api/catalog/${kind}.csv?${p}`;
  p.set("offset", append ? L.rows.length : 0);
  p.set("limit", 50);
  const token = L.token = {};
  try {
    const data = await api(`api/catalog/${kind}`, p);
    if (token !== L.token) return;
    L.rows = append ? L.rows.concat(data.rows) : data.rows;
    L.total = data.total;
    if (!append) L.open = null;
    (kind === "articles" ? drawArticles : drawJournals)();
  } catch (error) {
    $(`${kind[0]}-list`).innerHTML = `<p class="note">No se pudo cargar (${esc(error.message)}).</p>`;
  }
}
const moreButton = (kind, L) => L.rows.length < L.total
  ? `<button class="button more" data-more="${kind}">Mostrar más (${fmt(L.rows.length)} de ${fmt(L.total)})</button>` : "";
document.addEventListener("click", e => { const m = e.target.closest("[data-more]"); if (m) loadList(m.dataset.more, true); });

function journalCell(r) {
  if (r.journal) return `${esc(r.journal.title)}<div class="sub2">ISSN ${esc(r.journal.issns.join(", ") || "–")}</div>`;
  return `<span class="sub2">${r.journal_as_written ? `Figura como «${esc(r.journal_as_written)}», ` : ""}sin ISSN${r.doi ? "" : " ni DOI"}</span>`;
}
function link(r) {
  const url = r.url ? (/^https?:\/\//.test(r.url) ? r.url : `https://${r.url}`) : r.doi ? `https://doi.org/${r.doi}` : null;
  return url ? `<a href="${esc(url)}" target="_blank" rel="noopener">${esc(r.title || "(sin título)")}</a>` : esc(r.title || "(sin título)");
}

function drawArticles() {
  const L = state.articles;
  $("a-count").textContent = `${fmt(L.total)} artículos`;
  if (!L.rows.length) { $("a-list").innerHTML = `<p class="note">Sin artículos con estos filtros.</p>`; return; }
  let h = `<table><thead><tr><th>Año</th><th>Artículo</th><th>Revista</th><th>Categoría</th><th></th></tr></thead><tbody>`;
  for (const r of L.rows) {
    const authors = r.authors.join("; ") + (r.author_count > r.authors.length ? ` y ${r.author_count - r.authors.length} más` : "");
    h += `<tr><td>${r.year || "–"}</td><td>${link(r)}<div class="sub2">${esc(authors)}${r.doi ? ` · DOI ${esc(r.doi)}` : ""}</div></td>`
      + `<td>${journalCell(r)}${r.manual ? `<div class="sub2">ISSN cargado a mano el ${esc(r.manual.date)}</div>` : ""}</td>`
      + `<td><span class="${catClass(r.category)}">${esc(r.category)}</span>${r.origin === "manual" ? `<div class="sub2">${r.indexes.map(esc).join(", ") || "verificada: en ningún índice"}</div>` : r.listed.length ? `<div class="sub2">${r.listed.map(([n]) => esc(n)).join(", ")} (según listas)</div>` : ""}</td>`
      + `<td style="white-space:nowrap">${abstractButton(r.uuid)} <button class="button small" data-edit-article="${esc(r.uuid)}">ISSN…</button></td></tr>`;
    if (state.openAbstracts.has(r.uuid)) h += `<tr><td></td><td colspan="4">${abstractBox(r.uuid)}</td></tr>`;
    if (L.open === r.uuid) h += `<tr><td colspan="5">${articleEditor(r)}</td></tr>`;
  }
  $("a-list").innerHTML = h + "</tbody></table>" + moreButton("articles", L);
}
function articleEditor(r) {
  const current = r.manual ? (r.manual.issn || "") : (r.journal ? r.journal.issns[0] || "" : "");
  return `<div class="editor" data-uuid="${esc(r.uuid)}">
    <div class="row"><label>ISSN de la revista <input id="ae-issn" value="${esc(current)}" placeholder="1234-567X" size="12"></label>
      <input id="ae-notes" placeholder="Notas (de dónde salió el dato)" value="${esc(r.manual?.notes || "")}" style="flex:1;min-width:220px"></div>
    <div class="row"><button class="button primary" data-ae="save">Guardar</button>
      <button class="button" data-ae="none">No se publicó en una revista</button>
      ${r.manual ? `<button class="button" data-ae="clear">Quitar la carga manual</button>` : ""}
      <button class="button" data-ae="cancel">Cancelar</button><span class="msg" id="ae-msg"></span></div>
    <div class="sub2">ISSN en los metadatos: ${esc(r.issn_metadata.join(", ") || "ninguno")}. Lo cargado a mano tiene prioridad.</div></div>`;
}
// ------------------------------------------------------------ abstracts
const abstractButton = uuid => `<button class="button small" data-abstract="${esc(uuid)}" aria-expanded="${state.openAbstracts.has(uuid)}">Resumen</button>`;
function abstractBox(uuid) {
  const t = state.abstracts[uuid];
  if (!t) return `<p class="note">Cargando…</p>`;
  if (t.error) return `<p class="note">No se pudo cargar (${esc(t.error)}).</p>`;
  return `<div class="abstract">${t.abstract ? esc(t.abstract) : `<span class="sub2">Sin resumen en el repositorio.</span>`}</div>`
    + (t.keywords ? `<div class="sub2" style="margin-top:6px">Palabras clave: ${esc(t.keywords)}</div>` : "");
}
document.addEventListener("click", async e => {
  const b = e.target.closest("[data-abstract]"); if (!b) return;
  const uuid = b.dataset.abstract, redraw = () => b.closest("#t-list") ? drawFlagged() : drawArticles();
  if (state.openAbstracts.has(uuid)) { state.openAbstracts.delete(uuid); redraw(); return; }
  state.openAbstracts.add(uuid); redraw();
  if (!state.abstracts[uuid]) {
    try { state.abstracts[uuid] = await api("api/catalog/article", new URLSearchParams({uuid})); }
    catch (error) { state.abstracts[uuid] = {error: error.message}; }
    redraw();
  }
});

$("a-list").addEventListener("click", async e => {
  const open = e.target.closest("[data-edit-article]");
  if (open) { const L = state.articles; L.open = L.open === open.dataset.editArticle ? null : open.dataset.editArticle; drawArticles(); return; }
  const action = e.target.closest("[data-ae]"); if (!action) return;
  const uuid = action.closest(".editor").dataset.uuid, kind = action.dataset.ae;
  if (kind === "cancel") { state.articles.open = null; drawArticles(); return; }
  const body = kind === "clear" ? {uuid} : {uuid, issn: kind === "none" ? "" : $("ae-issn").value, notas: $("ae-notes").value};
  $("ae-msg").className = "msg";
  $("ae-msg").textContent = "Guardando… las revistas se reagrupan, puede tardar unos segundos.";
  action.closest(".editor").querySelectorAll("button").forEach(b => b.disabled = true);
  try {
    await api(`api/catalog/${kind === "clear" ? "article/clear" : "article"}`, null, body);
    await refreshAfterChange("articles");
  } catch (error) {
    $("ae-msg").className = "msg error"; $("ae-msg").textContent = error.message;
    action.closest(".editor")?.querySelectorAll("button").forEach(b => b.disabled = false);
  }
});

function drawJournals() {
  const L = state.journals;
  $("j-count").textContent = `${fmt(L.total)} revistas`;
  if (!L.rows.length) { $("j-list").innerHTML = `<p class="note">Sin revistas con estos filtros.</p>`; return; }
  let h = `<table><thead><tr><th>Revista</th><th class="num">Artículos</th><th>Categoría</th><th>Índices</th><th>Verificada</th></tr></thead><tbody>`;
  for (const r of L.rows) {
    const meta = [r.issns.length ? "ISSN " + r.issns.join(", ") : "", r.country, r.publisher].filter(Boolean).join(" · ");
    h += `<tr class="pick${L.open === r.key ? " selected" : ""}" data-key="${esc(r.key)}"><td>${esc(r.title)}${r.web ? ` <a class="sub2" href="${esc(r.web)}" target="_blank" rel="noopener" title="Página web de la revista">web ↗</a>` : ""}<div class="sub2">${esc(meta)}</div></td>`
      + `<td class="num">${fmt(r.articles)}</td><td><span class="${catClass(r.category)}">${esc(r.category)}</span>${r.no_review ? `<div class="sub2">Sin revisión por pares</div>` : ""}</td>`
      + `<td>${r.origin === "manual" ? r.indexes.map(i => `<span class="tag">${esc(i)}</span>`).join("") || `<span class="sub2">ninguno</span>` : listedTags(r) || `<span class="sub2">–</span>`}</td>`
      + `<td class="sub2">${esc(r.verified || (r.origin === "listas" ? "no (listas)" : "–"))}</td></tr>`;
    if (L.open === r.key) h += `<tr><td colspan="5" id="j-editor"><p class="note">Cargando…</p></td></tr>`;
  }
  $("j-list").innerHTML = h + "</tbody></table>" + moreButton("journals", L);
  if (L.open) openJournal(L.open);
}
$("j-list").addEventListener("click", e => {
  if (e.target.closest(".editor") || e.target.closest("a")) return;
  const row = e.target.closest("tr.pick"); if (!row) return;
  const L = state.journals; L.open = L.open === row.dataset.key ? null : row.dataset.key; drawJournals();
});

async function openJournal(key) {
  const [d, indexes] = await Promise.all([api("api/catalog/journal", new URLSearchParams({...Object.fromEntries(filterQuery()), key})),
                                          state.indexes.length ? state.indexes : loadIndexes(false)]);
  if (state.journals.open !== key || !$("j-editor")) return;
  const issn = d.issns[0] || "";
  const searchLinks = [`<a href="https://portal.issn.org/resource/ISSN/${esc(issn)}" target="_blank" rel="noopener">Portal ISSN</a>`,
    ...state.indexes.filter(i => i.url).map(i => `<a href="${esc(issn && i.url.includes("{issn}") ? i.url.replaceAll("{issn}", issn) : i.url.replaceAll("{issn}", ""))}" target="_blank" rel="noopener">${esc(i.nombre)}</a>`)];
  const groups = ["Alta", "Media", "Baja", "Nula"].map(c => {
    const list = state.indexes.filter(i => i.categoria === c);
    return list.length ? `<div class="index-group"><b>${c}</b>${list.map(i =>
      `<label><input type="checkbox" value="${i.id}" ${(d.verified ? d.index_ids.includes(i.id) : i.id in d.listed_ids) ? "checked" : ""}> ${esc(i.nombre)}${i.id in d.listed_ids ? ` <span class="sub2" title="Figura en la lista pública">(lista${d.listed_ids[i.id] ? ": " + esc(d.listed_ids[i.id]) : ""})</span>` : ""}</label>`).join("")}</div>` : "";
  }).join("");
  const listedNote = d.listed.length
    ? `<div class="sub2" style="margin-bottom:8px">Según las listas públicas está en: ${d.listed.map(([n, x]) => esc(n) + (x ? ` (${esc(x)})` : "")).join(", ")}.${d.verified ? " Como la verificaste, cuenta solo lo que marcaste." : " Vienen marcadas; al guardar quedan como verificadas."}</div>`
    : `<div class="sub2" style="margin-bottom:8px">No figura en ninguna de las listas públicas cargadas.</div>`;
  const areas = d.by_area.map(g => `<span class="tag">${esc(g.key)} ${fmt(g.total)}</span>`).join("");
  $("j-editor").innerHTML = `<div class="editor" data-key="${esc(key)}">
    <div class="sub2">${d.spellings.length > 1 ? `También figura como: ${d.spellings.slice(1, 6).map(esc).join(" · ")}. ` : ""}
      ${fmt(d.articles)} de sus ${fmt(d.all_articles)} artículos con los filtros de arriba.</div>
    <h3>Página web</h3>
    <div class="links">${d.webs.length ? d.webs.map(([src, url]) => `<a href="${esc(url)}" target="_blank" rel="noopener">${esc(url.replace(/^https?:\/\//, "").replace(/\/$/, ""))}</a> <span class="sub2">(${esc(src)})</span>`).join("<br>") : `<span class="sub2">No se encontró en DOAJ, SciELO ni OpenAlex.</span>`}</div>
    <div class="row" style="margin-top:6px"><input id="je-web" placeholder="https://… (cargar o corregir a mano)" value="${esc(d.webs.find(([s]) => s === "Cargada a mano")?.[1] || "")}" style="flex:1;min-width:260px">
      <button class="button small" data-je="web">Guardar web</button></div>
    <h3>Buscar la revista en</h3><div class="links">${searchLinks.join("")}</div>
    <h3>Está indexada en</h3>${listedNote}${groups}
    <label class="check" style="display:block;margin:4px 0 8px"><input type="checkbox" id="je-noreview" ${d.no_review ? "checked" : ""}>
      No sigue revisión por pares (queda <b>Nula</b> aunque esté en algún índice)</label>
    <textarea id="je-notes" placeholder="Notas (cuartil, fecha de consulta, observaciones)">${esc(d.notes || "")}</textarea>
    <div class="row" style="margin-top:8px">
      <button class="button primary" data-je="next">Guardar y siguiente</button>
      <button class="button" data-je="save">Guardar</button>
      <button class="button" data-je="nula" title="Sin indexación y sin revisión por pares; pasa a la siguiente">Marcar como Nula y siguiente</button>
      ${d.verified ? `<button class="button" data-je="clear">Marcar como sin verificar</button>` : ""}
      <span class="msg" id="je-msg"></span></div>
    <div class="sub2">Sin ningún índice marcado, al guardar queda como verificada y en categoría Nula.</div>
    <h3>Áreas</h3><div>${areas || "–"}</div>
    <h3>Autores con más artículos en ella</h3><div class="sub2">${d.authors.slice(0, 12).map(([, name, n]) => `${esc(name)} (${n})`).join(" · ") || "–"}</div>
  </div>`;
}
$("j-list").addEventListener("click", async e => {
  const action = e.target.closest("[data-je]"); if (!action) return;
  const editor = action.closest(".editor"), key = editor.dataset.key, kind = action.dataset.je;
  const ids = kind === "nula" ? [] : [...editor.querySelectorAll(".index-group input[type=checkbox]:checked")].map(c => +c.value);
  const noReview = kind === "nula" || $("je-noreview").checked;
  if (kind === "web") {
    try {
      await api("api/catalog/journal/web", null, {key, url: $("je-web").value});
      await refreshAfterChange("journals"); drawJournals();
    } catch (error) { $("je-msg").className = "msg error"; $("je-msg").textContent = error.message; }
    return;
  }
  try {
    if (kind === "clear") await api("api/catalog/journal/clear", null, {key});
    else await api("api/catalog/journal", null, {key, indices: ids, notas: $("je-notes").value, sin_revision: noReview});
    const L = state.journals, index = L.rows.findIndex(r => r.key === key);
    const next = kind === "next" || kind === "nula" ? L.rows[index + 1]?.key : key;
    await refreshAfterChange("journals");
    // In a filtered list (e.g. "Sin verificar") the saved journal may leave it: open what now follows.
    L.open = kind === "next" || kind === "nula" ? (L.rows.some(r => r.key === next) ? next : L.rows[index]?.key || null) : (L.rows.some(r => r.key === key) ? key : null);
    drawJournals();
    if (L.open) document.querySelector(`tr.pick[data-key="${CSS.escape(L.open)}"]`)?.scrollIntoView({block: "nearest"});
  } catch (error) { $("je-msg").className = "msg error"; $("je-msg").textContent = error.message; }
});

async function refreshAfterChange(kind) {
  const L = state[kind], keep = L.open, shown = Math.max(L.rows.length, 50);
  const p = filterQuery();
  if (L.cat) p.set("category", L.cat);
  if (L.q) p.set("q", L.q);
  p.set("offset", 0); p.set("limit", Math.min(shown, 500));
  const data = await api(`api/catalog/${kind}`, p);
  L.rows = data.rows; L.total = data.total; L.open = kind === "articles" ? null : keep;
  if (kind === "articles") drawArticles();
  loadSummary().catch(() => {});
}

// ------------------------------------------------------------ indexes
async function loadIndexes(draw = true) {
  state.indexes = await api("api/catalog/indexes");
  if (draw) { drawIndexes(); await Promise.all([loadLists(), loadWebs()]); }
  return state.indexes;
}
function drawIndexes() {
  const select = v => `<select data-f="categoria">${["Alta", "Media", "Baja", "Nula"].map(c => `<option ${c === v ? "selected" : ""}>${c}</option>`).join("")}</select>`;
  const row = i => `<tr data-id="${i.id || ""}"><td><input data-f="nombre" value="${esc(i.nombre)}" style="width:100%"></td>
    <td>${select(i.categoria)}</td><td><input data-f="url" value="${esc(i.url)}" style="width:100%"></td>
    <td><input data-f="notas" value="${esc(i.notas)}" style="width:100%"></td><td class="num">${i.id ? fmt(i.journals) : ""}</td><td class="num">${i.id && i.list ? fmt(i.listed) : ""}</td>
    <td style="white-space:nowrap"><button class="button small" data-ie="save">${i.id ? "Guardar" : "Agregar"}</button>
    ${i.id ? `<button class="button small" data-ie="delete">Borrar</button>` : ""}<span class="msg"></span></td></tr>`;
  $("i-list").innerHTML = `<table><thead><tr><th style="width:30%">Índice</th><th>Categoría</th><th style="width:28%">URL</th><th>Notas</th><th class="num" title="Revistas que verificaste en este índice">Verificadas</th><th class="num" title="Revistas de la base que figuran en su lista pública">En su lista</th><th></th></tr></thead>
    <tbody>${state.indexes.map(row).join("")}${row({nombre: "", categoria: "Media", url: "", notas: ""})}</tbody></table>`;
}
$("i-list").addEventListener("click", async e => {
  const action = e.target.closest("[data-ie]"); if (!action) return;
  const tr = action.closest("tr"), msg = tr.querySelector(".msg"), id = +tr.dataset.id || null;
  const data = Object.fromEntries([...tr.querySelectorAll("[data-f]")].map(f => [f.dataset.f, f.value]));
  try {
    if (action.dataset.ie === "delete") {
      const index = state.indexes.find(i => i.id === id);
      if (!confirm(`¿Borrar «${index.nombre}»? ${index.journals ? `Se quita de ${index.journals} revista(s).` : ""}`)) return;
      await api("api/catalog/index/delete", null, {id});
    } else {
      await api("api/catalog/index", null, {...data, id});
    }
    await loadIndexes();
    loadSummary().catch(() => {});
  } catch (error) { msg.className = "msg error"; msg.textContent = " " + error.message; }
});

// ------------------------------------------------------------ public lists
async function loadLists() {
  try { drawLists(await api("api/catalog/lists")); }
  catch (error) { $("l-list").innerHTML = `<p class="note">No se pudo cargar (${esc(error.message)}).</p>`; }
}
function drawLists(sources) {
  const row = s => {
    const index = s.index, last = index?.list;
    const status = !index ? `<span class="msg error">No hay un índice «${esc(s.indice)}»</span>`
      : last ? `${esc(last.importado_en)} · ${fmt(last.issns)} ISSN · <b>${fmt(index.listed)}</b> revistas de la base`
      : `<span class="sub2">Sin cargar</span>`;
    const actions = !index ? "" : (s.descarga ? `<button class="button small" data-lf="download">${last ? "Actualizar" : "Descargar"}</button>` : "")
      + `<label class="button small" style="cursor:pointer">Cargar archivo…<input type="file" data-lf="upload" accept=".csv,.tsv,.txt,.xlsx,.html,.json" hidden></label>`
      + (last ? `<button class="button small" data-lf="remove">Quitar</button>` : "");
    return `<tr data-fuente="${esc(s.fuente)}" data-indice="${index?.id || ""}"><td><b>${esc(s.indice)}</b> <span class="sub2">${esc(index?.categoria || "")}</span>
      <div class="sub2">${esc(s.nombre)} · <a href="${esc(s.url)}" target="_blank" rel="noopener">${s.descarga ? "fuente" : "descargar acá"}</a></div></td>
      <td class="sub2">${s.descarga ? "Automática" : "Manual"}</td><td>${status}</td>
      <td style="white-space:nowrap">${actions}<div class="msg"></div></td></tr>`;
  };
  $("l-list").innerHTML = `<table class="lists"><thead><tr><th>Índice y fuente</th><th>Descarga</th><th>Última carga</th><th></th></tr></thead>
    <tbody>${sources.map(row).join("")}</tbody></table>
    <p class="note" style="margin-top:8px">Cualquier otra lista (CSV o Excel con una columna de ISSN) se puede cargar desde la terminal:
    <code>python index_lists.py importar archivo.csv --indice "Nombre del índice"</code>.</p>`;
}
async function listAction(tr, kind, file) {
  const msg = tr.querySelector(".msg");
  const body = {fuente: tr.dataset.fuente, indice: +tr.dataset.indice || null};
  tr.querySelectorAll("button").forEach(b => b.disabled = true);
  msg.className = "msg";
  msg.textContent = kind === "download" ? "Descargando… puede tardar un minuto." : kind === "upload" ? "Cargando el archivo…" : "Quitando…";
  try {
    if (kind === "remove") {
      if (!confirm("¿Quitar esta lista? Las revistas no verificadas dejan de tomar su categoría de ella.")) { msg.textContent = ""; return; }
    }
    if (file) {
      body.archivo = file.name;
      body.contenido = await new Promise((ok, fail) => { const r = new FileReader();
        r.onload = () => ok(r.result.slice(r.result.indexOf(",") + 1)); r.onerror = () => fail(r.error); r.readAsDataURL(file); });
    }
    const result = await api(`api/catalog/lists/${kind}`, null, body);
    await loadIndexes();
    const done = document.querySelector(`#l-list tr[data-fuente="${CSS.escape(body.fuente)}"] .msg`);
    if (done) { done.className = "msg ok"; done.textContent = result.issns ? `${fmt(result.issns)} ISSN cargados.` : "Listo."; }
    loadSummary().catch(() => {});
    loadList("articles"); loadList("journals");
  } catch (error) {
    msg.className = "msg error"; msg.textContent = error.message;
  } finally {
    tr.querySelectorAll("button").forEach(b => b.disabled = false);
  }
}
$("l-list").addEventListener("click", e => {
  const b = e.target.closest("button[data-lf]"); if (b) listAction(b.closest("tr"), b.dataset.lf);
});
$("l-list").addEventListener("change", e => {
  const f = e.target.closest("input[data-lf]"); if (f && f.files[0]) listAction(f.closest("tr"), "upload", f.files[0]);
});

// ------------------------------------------------------------ terms that do not belong in a scientific text
const STATES = [["pendiente", "Sin revisar"], ["Inapropiado", "Inapropiado"], ["Justificado", "Justificado"], ["", "Todos"]];
const marked = text => esc(text).replace(//g, "<mark>").replace(//g, "</mark>");
function termParams() {
  const T = state.terms, p = filterQuery();
  if (T.group) p.set("group", T.group);
  if (T.state) p.set("state", T.state);
  if (T.term) p.set("term", T.term);
  if (T.q) p.set("q", T.q);
  return p;
}
async function loadTerms() {
  try {
    const d = await api("api/catalog/terms", filterQuery()), T = state.terms;
    T.list = d.terms;
    const groups = [...new Set(d.terms.map(t => t.categoria))].sort();
    const perGroup = Object.fromEntries(d.by_group);
    $("t-groups").innerHTML = [["", `Todas (${fmt(d.articles)})`], ...groups.map(g => [g, `${g} (${fmt(perGroup[g] || 0)})`])]
      .map(([g, label]) => `<button class="chip" data-group="${esc(g)}" aria-pressed="${T.group === g}">${esc(label)}</button>`).join("");
    $("t-states").innerHTML = STATES.map(([s, label]) => `<button class="chip" data-state="${esc(s)}" aria-pressed="${T.state === s}">${label}${s ? ` (${fmt(d.by_state[s] || 0)})` : ""}</button>`).join("");
    $("t-term").innerHTML = `<option value="">Todos los términos</option>` + d.terms.filter(t => t.activo && t.articles)
      .sort((a, b) => b.articles - a.articles).map(t => `<option value="${t.id}" ${String(t.id) === String(T.term) ? "selected" : ""}>${esc(t.termino)} (${fmt(t.articles)})</option>`).join("");
    drawTermTable(groups);
  } catch (error) { $("t-terms").innerHTML = `<p class="note">No se pudo cargar (${esc(error.message)}).</p>`; }
}
async function loadFlagged(append = false) {
  const T = state.terms, p = termParams();
  $("t-csv").href = `api/catalog/flagged.csv?${p}`;
  p.set("offset", append ? T.rows.length : 0); p.set("limit", 50);
  const token = T.token = {};
  try {
    const d = await api("api/catalog/flagged", p);
    if (token !== T.token) return;
    T.rows = append ? T.rows.concat(d.rows) : d.rows; T.total = d.total;
    drawFlagged();
  } catch (error) { $("t-list").innerHTML = `<p class="note">No se pudo cargar (${esc(error.message)}).</p>`; }
}
function drawFlagged() {
  const T = state.terms;
  $("t-count").textContent = `${fmt(T.total)} artículos`;
  if (!T.rows.length) { $("t-list").innerHTML = `<p class="note">Ningún artículo con estos filtros.</p>`; return; }
  let h = `<table><thead><tr><th>Año</th><th>Artículo y dónde aparece</th><th>Términos</th><th>Revisión</th></tr></thead><tbody>`;
  for (const r of T.rows) {
    const authors = r.authors.join("; ") + (r.author_count > r.authors.length ? ` y ${r.author_count - r.authors.length} más` : "");
    const review = r.review;
    h += `<tr data-uuid="${esc(r.uuid)}"><td>${r.year || "–"}</td><td>${link(r)}<div class="sub2">${esc(authors)}${r.journal ? " · " + esc(r.journal.title) : ""}</div>`
      + r.snippets.map(([field, text]) => `<div class="snippet"><b>${esc(field)}:</b> ${marked(text)}</div>`).join("")
      + (state.openAbstracts.has(r.uuid) ? abstractBox(r.uuid) : "") + `<div>${abstractButton(r.uuid)}</div></td>`
      + `<td>${r.terms.map(([t, g]) => `<span class="tag" title="${esc(g)}">${esc(t)}</span>`).join("")}</td>`
      + `<td style="min-width:210px">${review ? `<span class="cat">${esc(review.state)}</span> <span class="sub2">${esc(review.date)}</span>${review.notes ? `<div class="sub2">${esc(review.notes)}</div>` : ""}` : `<span class="sub2">Sin revisar</span>`}
        <input class="t-notes" placeholder="Notas" value="${esc(review?.notes || "")}" style="width:100%;margin:4px 0">
        <button class="button small" data-review="Inapropiado">Inapropiado</button>
        <button class="button small" data-review="Justificado">Justificado</button>
        ${review ? `<button class="button small" data-review="">Quitar</button>` : ""}<span class="msg"></span></td></tr>`;
  }
  $("t-list").innerHTML = h + "</tbody></table>" + (T.rows.length < T.total
    ? `<button class="button more" id="t-more">Mostrar más (${fmt(T.rows.length)} de ${fmt(T.total)})</button>` : "");
  if ($("t-more")) $("t-more").onclick = () => loadFlagged(true);
}
$("t-list").addEventListener("click", async e => {
  const b = e.target.closest("[data-review]"); if (!b) return;
  const tr = b.closest("tr"), uuid = tr.dataset.uuid, estado = b.dataset.review;
  tr.querySelectorAll("button").forEach(x => x.disabled = true);
  try {
    if (estado) await api("api/catalog/review", null, {uuid, estado, notas: tr.querySelector(".t-notes").value});
    else await api("api/catalog/review/clear", null, {uuid});
    const T = state.terms, shown = T.rows.length;
    // Reload as many rows as were shown: a reviewed article leaves the "Sin revisar" list.
    const p = termParams(); p.set("offset", 0); p.set("limit", Math.min(Math.max(shown, 50), 500));
    const d = await api("api/catalog/flagged", p);
    T.rows = d.rows; T.total = d.total; drawFlagged(); loadTerms();
  } catch (error) {
    const msg = tr.querySelector(".msg"); msg.className = "msg error"; msg.textContent = " " + error.message;
    tr.querySelectorAll("button").forEach(x => x.disabled = false);
  }
});
$("t-groups").onclick = e => { const c = e.target.closest("[data-group]"); if (!c) return; state.terms.group = c.dataset.group; loadTerms(); loadFlagged(); };
$("t-states").onclick = e => { const c = e.target.closest("[data-state]"); if (!c) return; state.terms.state = c.dataset.state; loadTerms(); loadFlagged(); };
$("t-term").onchange = () => { state.terms.term = $("t-term").value; loadFlagged(); };
{ let timer; $("t-q").oninput = e => { clearTimeout(timer); timer = setTimeout(() => { state.terms.q = e.target.value.trim(); loadFlagged(); }, 300); }; }

function drawTermTable(groups) {
  const row = t => `<tr data-id="${t.id || ""}"><td><input data-f="termino" value="${esc(t.termino)}" style="width:100%"></td>
    <td><input data-f="categoria" value="${esc(t.categoria)}" list="t-groups-list" style="width:100%"></td>
    <td style="text-align:center"><input type="checkbox" data-f="activo" ${t.activo ? "checked" : ""}></td>
    <td class="num">${t.id ? fmt(t.articles) : ""}</td><td><input data-f="notas" value="${esc(t.notas)}" style="width:100%"></td>
    <td style="white-space:nowrap"><button class="button small" data-te="save">${t.id ? "Guardar" : "Agregar"}</button>
    ${t.id ? `<button class="button small" data-te="delete">Borrar</button>` : ""}<span class="msg"></span></td></tr>`;
  const list = [...state.terms.list].sort((a, b) => a.categoria.localeCompare(b.categoria) || b.articles - a.articles || a.termino.localeCompare(b.termino));
  $("t-terms").innerHTML = `<datalist id="t-groups-list">${groups.map(g => `<option value="${esc(g)}">`).join("")}</datalist>
    <table><thead><tr><th style="width:24%">Término</th><th style="width:18%">Categoría</th><th>Activo</th><th class="num">Artículos</th><th>Notas</th><th></th></tr></thead>
    <tbody>${row({termino: "", categoria: groups[0] || "Malas palabras", activo: 1, notas: ""})}${list.map(row).join("")}</tbody></table>`;
}
$("t-terms").addEventListener("click", async e => {
  const b = e.target.closest("[data-te]"); if (!b) return;
  const tr = b.closest("tr"), msg = tr.querySelector(".msg"), id = +tr.dataset.id || null;
  const data = Object.fromEntries([...tr.querySelectorAll("[data-f]")].map(f => [f.dataset.f, f.type === "checkbox" ? f.checked : f.value]));
  try {
    if (b.dataset.te === "delete") {
      if (!confirm(`¿Borrar «${data.termino}»?`)) return;
      await api("api/catalog/term/delete", null, {id});
    } else await api("api/catalog/term", null, {...data, id});
    await loadTerms(); loadFlagged();
  } catch (error) { msg.className = "msg error"; msg.textContent = " " + error.message; }
});

// ------------------------------------------------------------ web pages
async function loadWebs(message) {
  try {
    const w = await api("api/catalog/webs");
    $("w-list").innerHTML = `<p><b>${fmt(w.with_web)}</b> de ${fmt(w.journals)} revistas con página web (${pct(w.with_web, w.journals)}).
      ${w.sources.map(s => `${esc(s.nombre)}: ${fmt(s.journals)}`).join(" · ")}</p>
      <button class="button small" id="w-openalex">Buscar en OpenAlex</button>
      <span class="sub2">${(w.sources.find(s => s.fuente === "openalex") || {}).loaded ? "Última búsqueda: " + esc(w.sources.find(s => s.fuente === "openalex").loaded) + ". " : ""}Unas 330 consultas, unos 5 minutos.</span>
      <span class="msg${message ? " ok" : ""}" id="w-msg">${esc(message || "")}</span>`;
    $("w-openalex").onclick = async () => {
      $("w-openalex").disabled = true; $("w-msg").className = "msg"; $("w-msg").textContent = "Consultando OpenAlex…";
      try { const r = await api("api/catalog/web/download", null, {}); await loadWebs(`${fmt(r.webs)} páginas de OpenAlex.`); loadList("journals"); }
      catch (error) { $("w-msg").className = "msg error"; $("w-msg").textContent = error.message; $("w-openalex").disabled = false; }
    };
  } catch (error) { $("w-list").innerHTML = `<p class="note">No se pudo cargar (${esc(error.message)}).</p>`; }
}

// ------------------------------------------------------------ start
async function start() {
  const cube = await api("api/cube");
  const years = [...new Set(cube.rows.map(r => r[0]).filter(Boolean))].sort((a, b) => a - b);
  state.from = years[0]; state.to = years[years.length - 1];
  for (const id of ["from", "to"]) {
    $(id).innerHTML = years.map(y => `<option>${y}</option>`).join("");
    $(id).value = state[id];
    $(id).onchange = () => { state[id] = +$(id).value; if (state.from > state.to) [state.from, state.to] = [state.to, state.from];
      $("from").value = state.from; $("to").value = state.to; reloadAll(); };
  }
  $("area").innerHTML += AREAS.map(a => `<option>${esc(a)}</option>`).join("");
  $("area").onchange = () => { state.area = $("area").value; reloadAll(); };
  chips("articles"); chips("journals");
  reloadAll();
}
function reloadAll() {
  loadSummary().catch(error => $("tiles").innerHTML = `<p class="note">No se pudo cargar (${esc(error.message)}).</p>`);
  loadList("articles"); loadList("journals");
  if (state.tab === "terms") { loadTerms(); loadFlagged(); }
}
start().catch(error => $("tiles").innerHTML = `<p class="note">No se pudo cargar (${esc(error.message)}).</p>`);

// ------------------------------------------------------------ session (who may edit)
fetch("api/session", {cache: "no-store"}).then(r => r.json()).then(s => {
  const el = document.getElementById("session"); if (!el) return;
  const next = encodeURIComponent(location.pathname + location.search + location.hash);
  el.innerHTML = s.user ? `Editando como <b>${esc(s.user)}</b> · <a href="usuarios">${s.rol === "superadmin" ? "Usuarios" : "Mi cuenta"}</a> · <a href="logout">Salir</a>`
    : s.login ? `<a href="login?next=${next}">Ingresar para editar</a>`
    : s.can_edit ? "" : "Solo lectura";
}).catch(() => {});
</script>
</body>
</html>
"""
