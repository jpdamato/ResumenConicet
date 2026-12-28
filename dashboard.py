"""
Mini dashboard of the CONICET database: area, publication type and scope.

Reads conicet.db read-only (safe while dump_database.py is still downloading) and
writes one self-contained HTML file. Filters by year range and type in the browser.

    python dashboard.py                 # -> dashboard.html
    python dashboard.py --db otra.db --out reporte.html
"""
import argparse
import collections
import json
import sqlite3
import sys
from datetime import datetime

# The six OECD (Frascati) major areas, as CONICET writes them in dc.subject.classification.
MAJOR_AREAS = {
    "CIENCIAS NATURALES Y EXACTAS": "Ciencias naturales y exactas",
    "CIENCIAS SOCIALES": "Ciencias sociales",
    "HUMANIDADES": "Humanidades",
    "INGENIERÍAS Y TECNOLOGÍAS": "Ingenierías y tecnologías",
    "CIENCIAS MÉDICAS Y DE LA SALUD": "Ciencias médicas y de la salud",
    "CIENCIAS AGRÍCOLAS": "Ciencias agrícolas",
}

# dc.type holds several values (version, eu-repo type, ar-repo type) in no fixed order.
TYPES = {
    "info:eu-repo/semantics/article": "Artículo",
    "info:eu-repo/semantics/conferenceObject": "Conferencia",
    "info:eu-repo/semantics/bookPart": "Capítulo de libro",
    "info:eu-repo/semantics/book": "Libro",
    "info:eu-repo/semantics/doctoralThesis": "Tesis doctoral",
    "dataset": "Dataset",
}

HOME_COUNTRY = "Argentina"


def values(metadata, field):
    return [v["value"].strip() for v in metadata.get(field, []) if (v.get("value") or "").strip()]


def parse_item(metadata):
    """
    Classify one item: (area, classification values below the major area, type,
    scope, collaboration). The discipline is picked later in aggregate(), because
    it needs counts over the whole database.
    """
    classification = values(metadata, "dc.subject.classification")
    majors = sorted({MAJOR_AREAS[v] for v in classification if v in MAJOR_AREAS})
    area = majors[0] if len(majors) == 1 else ("Multidisciplinaria" if majors else "Sin área")
    others = tuple(sorted({v for v in classification if v not in MAJOR_AREAS}))

    types = values(metadata, "dc.type")
    kind = next((TYPES[t] for t in types if t in TYPES), "Otro")

    countries = values(metadata, "dc.journal.pais")
    if not countries:
        scope = "Sin dato"
    else:
        scope = "Nacional" if countries[0] == HOME_COUNTRY else "Internacional"

    orgs = set(values(metadata, "dc.conicet.paisOrganizacion"))
    if not orgs:
        collab = "Sin dato"
    else:
        collab = "Internacional" if orgs - {HOME_COUNTRY} else "Solo Argentina"
    return area, others, kind, scope, collab


def discipline_rank(items):
    """
    Level 2 (discipline) vs level 3 (sub-discipline) is not marked; the broader
    discipline is the one used by more items across the whole database.
    """
    return collections.Counter(v for item in items for v in item[2])


def discipline(others, rank):
    return max(others, key=rank.__getitem__) if others else "Sin disciplina"


def aggregate(items, rank=None):
    """
    items: (year, *parse_item(...)) tuples. Returns the counts the page filters:
    [year, area, discipline, type, scope, collab, n] rows.
    """
    items = list(items)
    rank = rank if rank is not None else discipline_rank(items)
    cube = collections.Counter()
    for year, area, others, kind, scope, collab in items:
        cube[(year or 0, area, discipline(others, rank), kind, scope, collab)] += 1
    return [[*key, n] for key, n in sorted(cube.items(), key=lambda kv: str(kv[0]))]


def build_cube(db):
    items = [(year, *parse_item(json.loads(metadata)))
             for year, metadata in db.execute("SELECT year, metadata FROM items")]
    return aggregate(items), len(items)


def render_page(data=None):
    """The dashboard page: with data embedded (static file) or, without, fetching api/cube."""
    return TEMPLATE.replace("/*DATA*/null", json.dumps(data, ensure_ascii=False) if data else "null")


def main():
    parser = argparse.ArgumentParser(description=__doc__.strip().splitlines()[0])
    parser.add_argument("--db", default="conicet.db")
    parser.add_argument("--out", default="dashboard.html")
    args = parser.parse_args()

    try:
        db = sqlite3.connect(f"file:{args.db}?mode=ro", uri=True)
        cube, total = build_cube(db)
    except sqlite3.Error as exc:
        print(f"No se pudo leer {args.db}: {exc}", file=sys.stderr)
        return 1

    data = {"rows": cube, "generated": datetime.now().strftime("%Y-%m-%d %H:%M"),
            "source": args.db}
    with open(args.out, "w", encoding="utf-8") as file:
        file.write(render_page(data))
    print(f"{total:,} ítems -> {args.out}")
    return 0


TEMPLATE = r"""<!DOCTYPE html>
<html lang="es">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>CONICET Digital: área, tipo y alcance</title>
<style>
.viz-root {
  color-scheme: light;
  --page: #f9f9f9; --surface-1: #ffffff; --text-primary: #191919; --text-secondary: #666666;
  --grid: #e7e7e7; --axis: #c2c2c2; --border: rgba(11,11,11,0.10);
  --s-int: #257de0; --s-nac: #f47230; --s-none: #c2c2c2;
}
@media (prefers-color-scheme: dark) {
  :root:where(:not([data-theme="light"])) .viz-root {
    color-scheme: dark;
    --page: #0b0b0b; --surface-1: #191919; --text-primary: #efefef; --text-secondary: #9c9c9c;
    --grid: #303030; --axis: #474747; --border: rgba(255,255,255,0.10);
    --s-int: #338ced; --s-nac: #e76624; --s-none: #5a5a5a;
  }
}
* { box-sizing: border-box; }
body { margin: 0; }
.viz-root { background: var(--page); color: var(--text-primary); min-height: 100vh;
  font: 14px/1.45 system-ui, -apple-system, "Segoe UI", sans-serif; padding: 24px; }
main { max-width: 1120px; margin: 0 auto; }
h1 { font-size: 22px; margin: 0 0 4px; font-weight: 600; }
h2 { font-size: 15px; margin: 0 0 2px; font-weight: 600; }
.sub, .note { color: var(--text-secondary); font-size: 13px; margin: 0 0 12px; }
.filters { display: flex; flex-wrap: wrap; gap: 16px; align-items: center; margin: 16px 0;
  padding: 12px 16px; background: var(--surface-1); border: 1px solid var(--border); border-radius: 10px; }
.filters label { color: var(--text-secondary); font-size: 13px; }
select { font: inherit; padding: 4px 6px; border-radius: 6px; border: 1px solid var(--axis);
  background: var(--surface-1); color: var(--text-primary); }
.chips { display: flex; flex-wrap: wrap; gap: 6px; }
.chip { font: inherit; font-size: 13px; padding: 3px 10px; border-radius: 999px; cursor: pointer;
  border: 1px solid var(--axis); background: transparent; color: var(--text-secondary); }
.chip[aria-pressed="true"] { background: var(--text-primary); color: var(--surface-1); border-color: var(--text-primary); }
.tiles { display: grid; grid-template-columns: repeat(auto-fit, minmax(200px, 1fr)); gap: 12px; margin-bottom: 12px; }
.tile, .card { background: var(--surface-1); border: 1px solid var(--border); border-radius: 10px; padding: 16px; }
.tile .label { color: var(--text-secondary); font-size: 13px; }
.tile .value { font-size: 28px; font-weight: 600; margin-top: 2px; }
.tile .hint { color: var(--text-secondary); font-size: 12px; }
.grid { display: grid; grid-template-columns: 1fr 1fr; gap: 12px; }
.grid .wide { grid-column: 1 / -1; }
@media (max-width: 820px) { .grid { grid-template-columns: 1fr; } }
.legend { display: flex; gap: 14px; flex-wrap: wrap; font-size: 13px; color: var(--text-secondary); margin: 6px 0 10px; }
.legend i { display: inline-block; width: 10px; height: 10px; border-radius: 3px; margin-right: 6px; vertical-align: -1px; }
svg { display: block; width: 100%; overflow: visible; }
svg text { fill: var(--text-secondary); font-size: 12px; }
svg .row-label { fill: var(--text-primary); }
svg .hit { fill: transparent; cursor: default; }
svg .row.clickable { cursor: pointer; }
svg .row.clickable:hover .row-label, svg .row.selected .row-label { text-decoration: underline; }
.tip { position: fixed; pointer-events: none; z-index: 10; background: var(--surface-1); color: var(--text-primary);
  border: 1px solid var(--border); border-radius: 8px; padding: 8px 10px; font-size: 13px;
  box-shadow: 0 4px 16px rgba(0,0,0,.15); display: none; max-width: 280px; }
.tip b { font-weight: 600; }
.tip .k { display: inline-block; width: 8px; height: 8px; border-radius: 2px; margin-right: 6px; }
table { border-collapse: collapse; width: 100%; font-size: 13px; font-variant-numeric: tabular-nums; }
th, td { padding: 6px 8px; border-bottom: 1px solid var(--grid); text-align: right; }
th:first-child, td:first-child { text-align: left; }
th { color: var(--text-secondary); font-weight: 500; }
details summary { cursor: pointer; color: var(--text-secondary); font-size: 13px; margin-top: 8px; }
.method { font-size: 13px; color: var(--text-secondary); }
.method b { color: var(--text-primary); font-weight: 600; }
[hidden] { display: none !important; }
.head-row { display: flex; justify-content: space-between; align-items: baseline; gap: 12px; }
.toolbar { display: flex; flex-wrap: wrap; gap: 12px; align-items: center; margin-bottom: 12px; }
input[type="search"] { font: inherit; padding: 6px 10px; border-radius: 6px; border: 1px solid var(--axis);
  background: var(--surface-1); color: var(--text-primary); min-width: 280px; flex: 1; max-width: 420px; }
.check { color: var(--text-secondary); font-size: 13px; display: flex; gap: 6px; align-items: center; cursor: pointer; }
.button { font: inherit; font-size: 13px; padding: 5px 12px; border-radius: 6px; cursor: pointer; text-decoration: none;
  border: 1px solid var(--axis); background: var(--surface-1); color: var(--text-primary); }
.button:hover { border-color: var(--text-secondary); }
.more { margin-top: 10px; }
table.list td, table.list th { vertical-align: top; }
table.list td.who, table.list td.areas, table.list th.left { text-align: left; }
table.list td:last-child { white-space: nowrap; }
table.list tr.pick { cursor: pointer; }
table.list tr.pick:hover td, table.list tr.pick:focus td { background: var(--grid); }
table.list tr.pick:focus { outline: none; }
.name { color: var(--text-primary); }
.sub2 { color: var(--text-secondary); font-size: 12px; max-width: 520px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.tag { display: inline-block; font-size: 12px; padding: 1px 7px; margin: 1px 4px 1px 0; border-radius: 4px;
  background: var(--grid); color: var(--text-primary); white-space: nowrap; }
.close { float: right; }
h2.big { font-size: 19px; margin-bottom: 2px; }
.detail-tiles { display: grid; grid-template-columns: repeat(auto-fit, minmax(150px, 1fr)); gap: 10px; margin: 12px 0; }
.detail-tiles .tile { padding: 12px; }
.detail-tiles .value { font-size: 22px; }
.stars { white-space: nowrap; letter-spacing: 1px; color: var(--text-primary); }
.stars .off { color: var(--axis); }
.research dl { display: grid; grid-template-columns: max-content 1fr; gap: 4px 14px; margin: 6px 0 10px; font-size: 13px; }
.research dt { color: var(--text-secondary); }
.research dd { margin: 0; }
.private-tag { font-size: 11px; font-weight: 500; color: var(--text-secondary); border: 1px dashed var(--axis);
  border-radius: 4px; padding: 0 6px; margin-left: 6px; vertical-align: 2px; }
.detail-grid { display: grid; grid-template-columns: 1fr 1fr; gap: 20px; margin-top: 8px; }
.detail-grid .wide { grid-column: 1 / -1; }
@media (max-width: 820px) { .detail-grid { grid-template-columns: 1fr; } }
.detail-grid h3 { font-size: 14px; margin: 0 0 8px; font-weight: 600; }
.links { display: flex; flex-wrap: wrap; gap: 6px; }
.link { font: inherit; font-size: 13px; padding: 3px 9px; border-radius: 6px; cursor: pointer; text-align: left;
  border: 1px solid var(--border); background: var(--page); color: var(--text-primary); }
.link:hover { border-color: var(--text-secondary); }
.link small { color: var(--text-secondary); margin-left: 4px; }
ul.affs { margin: 0; padding: 0; list-style: none; }
ul.affs li { margin-bottom: 6px; }
table.pubs td, table.pubs th { text-align: left; vertical-align: top; }
table.pubs td:first-child { white-space: nowrap; }
.bicyt-form { display: flex; gap: 8px; flex-wrap: wrap; align-items: center; margin: 6px 0 10px; }
.bicyt-form input { flex: 1; min-width: 320px; max-width: 560px; font: inherit; padding: 5px 8px; border-radius: 6px;
  border: 1px solid var(--axis); background: var(--surface-1); color: var(--text-primary); }
.bicyt-form button, .bicyt-tabs button { font: inherit; font-size: 13px; padding: 4px 10px; border-radius: 6px; cursor: pointer;
  border: 1px solid var(--axis); background: var(--surface-1); color: var(--text-primary); }
.bicyt-tabs { display: flex; gap: 6px; flex-wrap: wrap; margin: 10px 0 6px; }
.bicyt-tabs button[aria-pressed="true"] { background: var(--text-primary); color: var(--surface-1); }
.status-ok { color: var(--text-primary); font-weight: 600; white-space: nowrap; }
.status-missing { color: var(--s-nac, #f47230); font-weight: 600; white-space: nowrap; }
a { color: var(--text-primary); text-decoration: underline; text-decoration-color: var(--axis); }
a:hover { text-decoration-color: var(--text-primary); }
</style>
</head>
<body>
<div class="viz-root"><main>
  <div class="head-row"><h1>CONICET Digital: área, tipo y alcance</h1>
    <a class="live-only" href="revistas">Revistas e indexación →</a>
    <div class="live-only note" id="session" style="margin-top:4px"></div></div>
  <p class="sub" id="meta"></p>

  <div class="filters">
    <label>Desde <select id="from"></select></label>
    <label>Hasta <select id="to"></select></label>
    <span class="label" style="color:var(--text-secondary);font-size:13px">Tipo</span>
    <div class="chips" id="types"></div>
  </div>

  <div class="tiles" id="tiles"></div>

  <div class="legend">
    <span><i style="background:var(--s-int)"></i>Internacional</span>
    <span><i style="background:var(--s-nac)"></i>Nacional</span>
    <span><i style="background:var(--s-none)"></i>Sin dato</span>
  </div>

  <div class="grid">
    <section class="card">
      <h2>Por gran área</h2>
      <p class="note">Ítems por área OCDE, según el alcance de la revista o evento. Hacé clic en un área para ver sus disciplinas.</p>
      <div id="areas"></div>
    </section>
    <section class="card">
      <h2>Por tipo de publicación</h2>
      <p class="note">Ítems por tipo, según el alcance de la revista, evento o editorial.</p>
      <div id="kinds"></div>
    </section>
    <section class="card wide">
      <h2 id="disc-title">Disciplinas</h2>
      <p class="note" id="disc-note"></p>
      <div id="disciplines"></div>
    </section>
    <section class="card wide">
      <h2>Por año de publicación</h2>
      <p class="note">Ítems por año, según el alcance.</p>
      <div id="years"></div>
    </section>
    <section class="card wide">
      <h2>Tabla: área × tipo</h2>
      <p class="note">Cantidad de ítems; entre paréntesis, % de alcance internacional.</p>
      <div id="table"></div>
      <details class="method"><summary>Cómo se clasifica</summary>
        <p><b>Área:</b> la gran área OCDE de <code>dc.subject.classification</code>. Los ítems con más de una gran área cuentan como «Multidisciplinaria». La disciplina es el valor de segundo nivel de ese mismo campo.</p>
        <p><b>Tipo:</b> el valor <code>info:eu-repo</code> de <code>dc.type</code> (no la columna <code>type</code> de la base, que a veces guarda la versión).</p>
        <p><b>Alcance:</b> «Internacional» si el país de la revista, evento o editorial (<code>dc.journal.pais</code>) no es Argentina, «Nacional» si lo es. Mide dónde se publicó, no la calidad ni la indexación.</p>
        <p><b>Coautoría internacional:</b> al menos una afiliación de un país distinto de Argentina (<code>dc.conicet.paisOrganizacion</code>).</p>
        <p><b>Autores:</b> el repositorio no tiene identificadores de autor, así que se reconoce a cada uno por apellido e iniciales, sin acentos ni mayúsculas: «Poiré, Daniel G.» y «Poire, Daniel Gustavo» son la misma persona. Dos personas con el mismo apellido e iniciales quedan unidas.</p>
        <p><b>Grupos:</b> cada afiliación tal como figura en <code>dc.description.fil</code> (institución, facultad, instituto). «Solo unidades» oculta las que nombran solo la institución o una oficina regional de CONICET (CCT).</p>
      </details>
    </section>

    <section class="card wide live-only" id="detail" hidden>
      <button class="button close" id="detail-close" aria-label="Cerrar ficha">Cerrar</button>
      <div id="detail-body"></div>
    </section>

    <section class="card wide live-only">
      <div class="head-row"><h2>Autores</h2><span class="note" id="authors-count"></span></div>
      <p class="note">Respeta los años y tipos de arriba. Si elegís un área en el gráfico, se listan los autores con publicaciones en ella, pero sus números incluyen todas sus áreas. Clic en un autor para ver su ficha.</p>
      <div class="toolbar">
        <input type="search" id="authors-q" placeholder="Buscar autor, p. ej. Juan P DAmato" autocomplete="off">
        <label class="check"><input type="checkbox" id="authors-multi"> Solo autores en más de un área</label>
        <a class="button" id="authors-csv" href="#" download>Descargar CSV</a>
      </div>
      <div id="authors-list"><p class="note">Cargando…</p></div>
    </section>

    <section class="card wide live-only">
      <div class="head-row"><h2>Grupos de investigación</h2><span class="note" id="groups-count"></span></div>
      <p class="note">Afiliaciones de los autores. Clic en un grupo para ver sus autores y publicaciones.</p>
      <div class="toolbar">
        <input type="search" id="groups-q" placeholder="Buscar grupo, instituto o universidad" autocomplete="off">
        <label class="check"><input type="checkbox" id="groups-units" checked> Solo unidades de investigación</label>
        <a class="button" id="groups-csv" href="#" download>Descargar CSV</a>
      </div>
      <div id="groups-list"><p class="note">Cargando…</p></div>
    </section>
  </div>
</main></div>
<div class="tip" id="tip"></div>

<script>
const DATA = /*DATA*/null;
// row: [year, area, discipline, type, scope, collab, n]
const SCOPES = [["Internacional", "--s-int"], ["Nacional", "--s-nac"], ["Sin dato", "--s-none"]];
const fmt = n => n.toLocaleString("es-AR");
const pct = (a, b) => b ? Math.round(100 * a / b) + "%" : "–";
const esc = s => String(s).replace(/[&<>"]/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"}[c]));
const $ = id => document.getElementById(id);

let rows = [], years = [], typeOrder = [];
const state = {from: null, to: null, types: new Set(), area: null};
const knownTypes = new Set();

// Takes new data and keeps the reader's filters: a range that reached the latest
// year keeps reaching it, and newly seen types start selected.
function load(data) {
  const atLatest = state.to === years[years.length - 1];
  rows = data.rows;
  years = [...new Set(rows.map(r => r[0]).filter(y => y))].sort((a, b) => a - b);
  const typeTotals = {};
  rows.forEach(r => typeTotals[r[3]] = (typeTotals[r[3]] || 0) + r[6]);
  typeOrder = Object.keys(typeTotals).sort((a, b) => typeTotals[b] - typeTotals[a]);
  for (const t of typeOrder) if (!knownTypes.has(t)) { knownTypes.add(t); state.types.add(t); }
  if (!years.length) { $("meta").textContent = "La base todavía no tiene ítems."; return; }
  if (state.from === null || !years.includes(state.from)) state.from = years[0];
  if (state.to === null || atLatest || !years.includes(state.to)) state.to = years[years.length - 1];
  for (const id of ["from", "to"]) {
    $(id).innerHTML = years.map(y => `<option>${y}</option>`).join("");
    $(id).value = state[id];
  }
  $("types").innerHTML = typeOrder.map(t =>
    `<button class="chip" aria-pressed="${state.types.has(t)}" data-t="${esc(t)}">${esc(t)}</button>`).join("");
  let meta = `${fmt(rows.reduce((s, r) => s + r[6], 0))} ítems en ${data.source} · ${DATA ? "generado" : "actualizado"} ${data.generated}`;
  const running = (data.progress || []).filter(p => !p.finished);
  if (running.length) meta += " · descargando " + running.map(p =>
    `${p.scope === "all" ? "todo" : p.scope}: ${fmt(Math.min(p.done, p.total))} de ${fmt(p.total)}`).join(", ");
  $("meta").textContent = meta;
  render();
}

async function refresh() {
  try {
    const response = await fetch("api/cube", {cache: "no-store"});
    if (!response.ok) throw new Error(`HTTP ${response.status}`);
    load(await response.json());
  } catch (error) {
    $("meta").textContent = `No se pudo actualizar (${error.message}); se reintenta en un minuto.`;
  }
}

for (const id of ["from", "to"]) {
  $(id).onchange = () => { state[id] = +$(id).value; if (state.from > state.to) [state.from, state.to] = [state.to, state.from];
    $("from").value = state.from; $("to").value = state.to; render(); };
}
$("types").onclick = e => {
  const b = e.target.closest(".chip"); if (!b) return;
  const t = b.dataset.t;
  if (state.types.has(t) && state.types.size > 1) state.types.delete(t); else state.types.add(t);
  b.setAttribute("aria-pressed", state.types.has(t));
  render();
};

const tip = $("tip");
function showTip(e, html) { tip.innerHTML = html; tip.style.display = "block";
  const x = Math.min(e.clientX + 14, innerWidth - tip.offsetWidth - 8), y = Math.min(e.clientY + 14, innerHeight - tip.offsetHeight - 8);
  tip.style.left = x + "px"; tip.style.top = y + "px"; }
document.addEventListener("mouseover", e => { if (!e.target.closest("[data-tip]")) tip.style.display = "none"; });
document.addEventListener("mousemove", e => { const el = e.target.closest("[data-tip]"); if (el) showTip(e, el.dataset.tip); });

function filtered() {
  return rows.filter(r => (r[0] >= state.from && r[0] <= state.to) && state.types.has(r[3]));
}
function groupBy(list, keyIdx) {
  const m = new Map();
  for (const r of list) {
    const k = r[keyIdx];
    if (!m.has(k)) m.set(k, {key: k, total: 0, Internacional: 0, Nacional: 0, "Sin dato": 0});
    const g = m.get(k); g.total += r[6]; g[r[4]] += r[6];
  }
  return [...m.values()].sort((a, b) => b.total - a.total);
}
function tipFor(g, scope) {
  return `<b>${esc(g.key)}</b><br>` + SCOPES.map(([s, v]) =>
    `<span class="k" style="background:var(${v})"></span>${s}: ${fmt(g[s])} (${pct(g[s], g.total)})${s === scope ? " ◂" : ""}`).join("<br>")
    + `<br>Total: ${fmt(g.total)}`;
}

// Horizontal stacked bars, one row per group.
function hbars(el, groups, {labelW = 210, clickable = false, selected = null} = {}) {
  if (!groups.length) { el.innerHTML = `<p class="note">Sin ítems con estos filtros.</p>`; return; }
  const W = el.clientWidth || 500, rowH = 32, bar = 18, valueW = 64;
  const plotW = Math.max(60, W - labelW - valueW), max = Math.max(...groups.map(g => g.total));
  const x = v => v / max * plotW;
  let svg = `<svg viewBox="0 0 ${W} ${groups.length * rowH}" height="${groups.length * rowH}" role="img">`;
  groups.forEach((g, i) => {
    const y = i * rowH + (rowH - bar) / 2;
    svg += `<g class="row${clickable ? " clickable" : ""}${g.key === selected ? " selected" : ""}" data-key="${esc(g.key)}">`;
    svg += `<rect class="hit" x="0" y="${i * rowH}" width="${W}" height="${rowH}" data-tip="${esc(tipFor(g))}"></rect>`;
    svg += `<text class="row-label" x="0" y="${i * rowH + rowH / 2 + 4}" pointer-events="none">${esc(trunc(g.key, labelW))}</text>`;
    let x0 = labelW;
    const segs = SCOPES.filter(([s]) => g[s] > 0);
    segs.forEach(([s, v], j) => {
      const w = x(g[s]) - (j < segs.length - 1 ? 2 : 0);   // 2px surface gap between segments
      if (w > 0) svg += path(x0, y, w, bar, j === segs.length - 1, `var(${v})`, tipFor(g, s));
      x0 += x(g[s]);
    });
    svg += `<text x="${x0 + 6}" y="${y + bar / 2 + 4}" pointer-events="none">${fmt(g.total)}</text></g>`;
  });
  el.innerHTML = svg + "</svg>";
  if (clickable) el.querySelectorAll(".row").forEach(r => r.onclick = () => {
    state.area = state.area === r.dataset.key ? null : r.dataset.key; render(); });
}
// A bar segment: square at the start, 4px rounded only on the data end.
function path(x, y, w, h, roundEnd, fill, tipHtml) {
  const r = roundEnd ? Math.min(4, w / 2, h / 2) : 0;
  const d = `M${x},${y}H${x + w - r}Q${x + w},${y} ${x + w},${y + r}V${y + h - r}Q${x + w},${y + h} ${x + w - r},${y + h}H${x}Z`;
  return `<path d="${d}" fill="${fill}" data-tip="${esc(tipHtml)}"></path>`;
}
function trunc(s, px) { const max = Math.floor(px / 6.6); return s.length > max ? s.slice(0, max - 1) + "…" : s; }

// Columns per year, stacked by scope.
function columns(el, groups) {
  groups.sort((a, b) => a.key - b.key);
  if (!groups.length) { el.innerHTML = ""; return; }
  const W = el.clientWidth || 900, H = 220, left = 44, bottom = 22;
  const max = Math.max(...groups.map(g => g.total)), step = niceStep(max), top = Math.ceil(max / step) * step;
  const band = (W - left) / groups.length, colW = Math.min(24, band * 0.7);
  const y = v => (H - bottom) * (1 - v / top);
  let svg = `<svg viewBox="0 0 ${W} ${H}" height="${H}" role="img">`;
  for (let t = 0; t <= top; t += step)
    svg += `<line x1="${left}" x2="${W}" y1="${y(t)}" y2="${y(t)}" stroke="var(${t ? "--grid" : "--axis"})"/>`
         + `<text x="${left - 6}" y="${y(t) + 4}" text-anchor="end">${compact(t)}</text>`;
  const labelEvery = Math.ceil(groups.length / Math.floor((W - left) / 40));
  groups.forEach((g, i) => {
    const cx = left + band * i + band / 2, x0 = cx - colW / 2;
    svg += `<rect class="hit" x="${left + band * i}" y="0" width="${band}" height="${H - bottom}" data-tip="${esc(tipFor(g))}"></rect>`;
    let acc = 0;
    const segs = SCOPES.filter(([s]) => g[s] > 0);
    segs.forEach(([s, v], j) => {
      const y1 = y(acc), y2 = y(acc + g[s]) + (j < segs.length - 1 ? 0 : 0);
      const h = y1 - y2 - (j > 0 ? 2 : 0);
      if (h > 0) {
        const r = j === segs.length - 1 ? Math.min(4, h, colW / 2) : 0, yt = y2, yb = y1 - (j > 0 ? 2 : 0);
        svg += `<path d="M${x0},${yb}V${yt + r}Q${x0},${yt} ${x0 + r},${yt}H${x0 + colW - r}Q${x0 + colW},${yt} ${x0 + colW},${yt + r}V${yb}Z" fill="var(${v})" data-tip="${esc(tipFor(g, s))}"/>`;
      }
      acc += g[s];
    });
    if (i % labelEvery === 0) svg += `<text x="${cx}" y="${H - 4}" text-anchor="middle">${g.key}</text>`;
  });
  el.innerHTML = svg + "</svg>";
}
function niceStep(max) { const raw = max / 4, p = 10 ** Math.floor(Math.log10(raw || 1)), n = raw / p;
  return (n <= 1 ? 1 : n <= 2 ? 2 : n <= 5 ? 5 : 10) * p; }
function compact(v) { return v >= 10000 ? (v / 1000) + "K" : fmt(v); }

function tiles(list) {
  const sum = f => list.filter(f).reduce((s, r) => s + r[6], 0);
  const total = sum(() => true);
  const known = sum(r => r[4] !== "Sin dato"), intl = sum(r => r[4] === "Internacional");
  const cKnown = sum(r => r[5] !== "Sin dato"), cIntl = sum(r => r[5] === "Internacional");
  const conf = sum(r => r[3] === "Conferencia"), art = sum(r => r[3] === "Artículo");
  $("tiles").innerHTML = [
    ["Ítems", fmt(total), `${state.from}–${state.to}`],
    ["Publicados en el exterior", pct(intl, known), `${fmt(intl)} de ${fmt(known)} con país de publicación`],
    ["Con coautoría internacional", pct(cIntl, cKnown), `${fmt(cIntl)} con alguna afiliación fuera de Argentina`],
    ["Artículos / conferencias", `${fmt(art)} / ${fmt(conf)}`, `${pct(art, total)} y ${pct(conf, total)} del total`],
  ].map(([l, v, h]) => `<div class="tile"><div class="label">${l}</div><div class="value">${v}</div><div class="hint">${h}</div></div>`).join("");
}

function table(list) {
  const areas = groupBy(list, 1).map(g => g.key), kinds = typeOrder.filter(t => state.types.has(t));
  const cell = {};
  for (const r of list) { const k = r[1] + "|" + r[3]; cell[k] = cell[k] || {n: 0, i: 0, known: 0};
    cell[k].n += r[6]; if (r[4] !== "Sin dato") cell[k].known += r[6]; if (r[4] === "Internacional") cell[k].i += r[6]; }
  let h = `<table><thead><tr><th>Área</th>${kinds.map(k => `<th>${esc(k)}</th>`).join("")}</tr></thead><tbody>`;
  for (const a of areas) h += `<tr><td>${esc(a)}</td>` + kinds.map(k => { const c = cell[a + "|" + k];
    return `<td>${c ? `${fmt(c.n)} <span style="color:var(--text-secondary)">(${pct(c.i, c.known)})</span>` : "–"}</td>`; }).join("") + "</tr>";
  $("table").innerHTML = h + "</tbody></table>";
}

function render() {
  const list = filtered();
  tiles(list);
  const areas = groupBy(list, 1);
  if (state.area && !areas.some(g => g.key === state.area)) state.area = null;
  hbars($("areas"), areas, {clickable: true, selected: state.area});
  hbars($("kinds"), groupBy(list, 3), {labelW: 140});
  const sub = state.area ? list.filter(r => r[1] === state.area) : list;
  $("disc-title").textContent = state.area ? `Disciplinas de ${state.area}` : "Disciplinas (todas las áreas)";
  const discs = groupBy(sub, 2);
  $("disc-note").textContent = `Las 15 con más ítems${discs.length > 15 ? ` de ${discs.length}` : ""}.`
    + (state.area ? " Clic de nuevo en el área para volver a todas." : " Elegí un área arriba para filtrar.");
  hbars($("disciplines"), discs.slice(0, 15), {labelW: 300});
  columns($("years"), groupBy(list, 0));
  table(list);
  syncPeople();
}

// ------------------------------------------------- authors and groups (server only)
const AREA_SHORT = {"Ciencias naturales y exactas": "Naturales y exactas", "Ciencias sociales": "Sociales",
  "Humanidades": "Humanidades", "Ingenierías y tecnologías": "Ingenierías",
  "Ciencias médicas y de la salud": "Médicas y salud", "Ciencias agrícolas": "Agrícolas"};
const people = {
  authors: {q: "", multi: false, rows: [], total: 0},
  groups: {q: "", units: true, rows: [], total: 0},
  sig: null, detail: null,
};

function filterQuery() {
  const p = new URLSearchParams();
  if (years.length) { p.set("from", state.from); p.set("to", state.to); }
  if (state.types.size < typeOrder.length) p.set("types", [...state.types].join(","));
  if (state.area) p.set("area", state.area);
  return p;
}
async function api(path, params) {
  const response = await fetch(`${path}?${params}`, {cache: "no-store"});
  const data = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(data.error || `HTTP ${response.status}`);
  return data;
}
// Lists reload when the filters change, not on every data refresh, so the reader keeps their place.
function syncPeople() {
  if (DATA) return;
  const sig = filterQuery().toString();
  if (sig === people.sig) return;
  people.sig = sig;
  loadList("authors");
  loadList("groups");
  if (people.detail) openDetail(people.detail.kind, people.detail.id, false);
}

async function loadList(kind, append = false) {
  const L = people[kind], p = filterQuery();
  if (L.q) p.set("q", L.q);
  if (kind === "authors" && L.multi) p.set("multi", "1");
  if (kind === "groups" && !L.units) p.set("units", "0");
  $(`${kind}-csv`).href = `api/${kind}.csv?${p}`;
  p.set("offset", append ? L.rows.length : 0);
  p.set("limit", 50);
  const token = L.token = {};
  try {
    const data = await api(`api/${kind}`, p);
    if (token !== L.token) return;          // a newer search already answered
    L.rows = append ? L.rows.concat(data.rows) : data.rows;
    L.total = data.total;
    drawList(kind);
  } catch (error) {
    $(`${kind}-list`).innerHTML = `<p class="note">No se pudo cargar (${esc(error.message)}).</p>`;
  }
}

const span = r => r.first_year ? (r.first_year === r.last_year ? r.first_year : `${r.first_year}–${r.last_year}`) : "–";
const areaTags = areas => areas.map(([a, n]) => `<span class="tag">${esc(AREA_SHORT[a] || a)} ${fmt(n)}</span>`).join("");
function splitGroup(name) { const parts = name.split(". "); const last = parts.pop(); return [last, parts.join(". ")]; }
// "CONICET. CCT Tandil. Instituto X" -> "Instituto X · CONICET. CCT Tandil": the unit survives truncation.
function unitFirst(affiliation) {
  if (!affiliation) return "Sin afiliación";
  const [last, path] = splitGroup(affiliation);
  return path ? `${last} · ${path}` : last;
}

function drawList(kind) {
  const L = people[kind], isAuthor = kind === "authors";
  $(`${kind}-count`).textContent = `${fmt(L.total)} ${isAuthor ? "autores" : "grupos"}`;
  if (!L.rows.length) { $(`${kind}-list`).innerHTML = `<p class="note">Sin resultados con estos filtros.</p>`; return; }
  const withStars = isAuthor && L.rows.some(r => "stars" in r);
  let h = `<table class="list"><thead><tr><th>${isAuthor ? "Autor" : "Grupo"}</th>${isAuthor ? "" : "<th>Autores</th>"}`
    + (withStars ? `<th title="Perfil de investigación: visible solo con usuario">Investigación</th><th title="Transferencia tecnológica e industria, según el resumen de su ficha BICyT: visible solo con usuario">Transferencia</th>` : "")
    + `<th>Ítems</th><th class="left">Áreas</th><th>En el exterior</th><th>Coautoría int.</th><th>Años</th></tr></thead><tbody>`;
  for (const r of L.rows) {
    const [title, sub] = isAuthor ? [r.name, unitFirst(r.affiliation)] : splitGroup(r.name);
    h += `<tr class="pick" tabindex="0" data-kind="${isAuthor ? "author" : "group"}" data-id="${esc(r.key)}">`
      + `<td class="who"><div class="name">${esc(title)}</div><div class="sub2" title="${esc(sub)}">${esc(sub)}</div></td>`
      + (isAuthor ? "" : `<td>${fmt(r.authors)}</td>`)
      + (withStars ? `<td>${starsHtml(r.stars)}</td><td>${starsHtml(r.transfer, NO_TRANSFER)}</td>` : "")
      + `<td>${fmt(r.items)}</td><td class="areas">${areaTags(r.areas)}</td>`
      + `<td>${pct(r.international, r.international + r.national)}</td><td>${pct(r.intl_collab, r.collab_known)}</td>`
      + `<td>${span(r)}</td></tr>`;
  }
  h += "</tbody></table>";
  if (L.rows.length < L.total)
    h += `<button class="button more" data-more="${kind}">Mostrar más (${fmt(L.rows.length)} de ${fmt(L.total)})</button>`;
  $(`${kind}-list`).innerHTML = h;
}

async function openDetail(kind, id, scroll = true) {
  people.detail = {kind, id};
  history.replaceState(null, "", `#${kind}=${encodeURIComponent(id)}`);
  const p = filterQuery();
  p.set("key", id);
  $("detail").hidden = false;
  if (scroll) $("detail").scrollIntoView({behavior: "smooth", block: "start"});
  $("detail-body").innerHTML = `<p class="note">Cargando…</p>`;
  try {
    const data = await api(`api/${kind}`, p);
    if (people.detail.id !== id) return;
    drawDetail(kind, data);
  } catch (error) {
    $("detail-body").innerHTML = `<p class="note">No se pudo cargar (${esc(error.message)}).</p>`;
  }
}

function pubLink(p) {
  const url = p.url && /^https?:\/\//.test(p.url) ? p.url
    : p.url ? `https://${p.url}` : p.doi ? `https://doi.org/${p.doi}` : null;
  return url ? `<a href="${esc(url)}" target="_blank" rel="noopener">${esc(p.title || "(sin título)")}</a>` : esc(p.title || "(sin título)");
}
const linkButton = (kind, id, label, n) =>
  `<button class="link" data-kind="${kind}" data-id="${esc(id)}">${esc(label)}${n ? `<small>${fmt(n)}</small>` : ""}</button>`;

const NO_TRANSFER = "Sin calificar: falta cargar su ficha de BICyT, o no tiene resumen";
function starsHtml(n, none = "Sin calificar: sin afiliación CONICET o sin ítems en la ventana") {
  if (!n) return `<span class="note" title="${none}">—</span>`;
  return `<span class="stars" role="img" aria-label="${n} de 5 estrellas" title="${n} de 5">${"★".repeat(n)}<span class="off">${"★".repeat(5 - n)}</span></span>`;
}

const PEER_KIND = {"disciplina": "su disciplina", "área": "su gran área", "todos": "todos los autores CONICET"};
function researchHtml(r) {
  const m = r.method;
  const note = `<p class="note">Artículos en revistas extranjeras de ${m.window[0]} a ${m.window[1]}, ponderados por la categoría de la revista
    (${Object.entries(m.weights).map(([k, w]) => `${esc(k)} ${String(w).replace(".", ",")}`).join(", ")}), por año activo
    (mínimo ${m.min_years}), comparados por percentil con ${fmt(m.rated)} autores CONICET.
    Solo cuenta lo depositado en el repositorio: si faltan trabajos (ver la comparación con BICyT), el perfil sale más bajo.</p>`;
  const p = r.profile;
  if (!p) return `<p>Sin calificar: no figura con afiliación CONICET o no tiene ítems entre ${m.window[0]} y ${m.window[1]}.</p>${note}`;
  const cats = Object.entries(p.by_category).sort((a, b) => b[1] - a[1]).map(([c, n]) => `${esc(c)} ${fmt(n)}`).join(" · ") || "ninguno";
  const num = x => String(x).replace(".", ",");
  return `<div class="research"><div style="font-size:22px">${starsHtml(p.stars)}</div>
    <dl>
      <dt>Percentil</dt><dd>${p.percentile} en ${esc(PEER_KIND[p.peer_kind])} (${esc(p.peer_name)}, ${fmt(p.peers)} autores)</dd>
      <dt>Artículos internacionales</dt><dd>${fmt(p.international)} (${cats})</dd>
      <dt>Puntaje ponderado</dt><dd>${num(p.score)} en ${p.years} año${p.years === 1 ? "" : "s"} activo${p.years === 1 ? "" : "s"}: ${num(p.rate)} por año (mediana del grupo: ${num(p.peer_median)})</dd>
    </dl>${note}</div>`;
}

const TRANSFER_MISSING = {
  ficha: "Sin calificar: su ficha de BICyT todavía no se cargó. Podés cargarla en «Comparación con BICyT», más abajo.",
  actualizar: "Sin calificar: la ficha se cargó antes de guardar el resumen. Tocá «Actualizar» en «Comparación con BICyT», más abajo.",
  vacio: "Sin calificar: su ficha de BICyT no tiene resumen.",
};
function transferHtml(t) {
  const m = t.method, p = t.profile;
  const points = n => `${n} punto${n === 1 ? "" : "s"}`;
  const note = `<p class="note">Aportes fuera de la investigación (empresas, Estado, productores) que el autor menciona en el resumen de su ficha de BICyT.
    Cada tipo suma una sola vez: ${m.evidence.map(([l, n]) => `${esc(l.toLowerCase())} ${n}`).join("; ")}.
    Estrellas: sin menciones 1; desde ${m.bands.map((b, i) => `${points(b)}, ${i + 2}`).join("; desde ")}.
    Es una escala absoluta (no compara con otros autores) y mide lo que el autor declara, no lo verifica.</p>`;
  if (!p) return `<p>${TRANSFER_MISSING[t.missing]}</p>${note}`;
  const rows = p.evidence.map(e => `<dt>${esc(e.label)} (+${e.points})</dt><dd>${e.quotes.map(([a, found, b]) =>
    `<div>${esc(a)}<mark>${esc(found)}</mark>${esc(b)}</div>`).join("")}</dd>`).join("");
  return `<div class="research"><div style="font-size:22px">${starsHtml(p.stars)}</div>
    ${rows ? `<dl>${rows}</dl>` : `<p>El resumen no menciona actividades de transferencia.</p>`}${note}</div>`;
}
function drawTransfer(t) {
  if (!t || !$("d-transfer")) return;
  $("d-transfer-body").innerHTML = transferHtml(t);
  $("d-transfer-stars").innerHTML = starsHtml(t.profile && t.profile.stars, NO_TRANSFER);
}

function drawDetail(kind, d) {
  const isAuthor = kind === "author";
  let title, intro = [];
  if (isAuthor) {
    title = d.name;
    if (d.spellings.length > 1) intro.push(`También figura como: ${d.spellings.slice(1).map(esc).join(" · ")}.`);
  } else {
    const [last, path] = splitGroup(d.name);
    title = last;
    if (path) intro.push(esc(path) + ".");
    intro.push(`${fmt(d.member_count)} autores con esta afiliación.`);
  }
  if (d.items < d.all_items) intro.push(`${fmt(d.items)} de ${fmt(d.all_items)} ítems cumplen los filtros de arriba.`);
  if (d.real_areas > 1) intro.push(`Publica en ${d.real_areas} grandes áreas.`);

  const tilesHtml = [
    ["Ítems", fmt(d.items)],
    ["En el exterior", pct(d.international, d.international + d.national)],
    ["Coautoría internacional", pct(d.intl_collab, d.collab_known)],
    ["Años", span(d)],
  ].map(([l, v]) => `<div class="tile"><div class="label">${l}</div><div class="value">${v}</div></div>`).join("")
    + (d.research ? `<div class="tile" id="d-research-tile" style="cursor:pointer" title="Ver el detalle"><div class="label">Perfil de investigación</div><div class="value">${starsHtml(d.research.profile && d.research.profile.stars)}</div></div>` : "")
    + (d.transfer ? `<div class="tile" id="d-transfer-tile" style="cursor:pointer" title="Ver el detalle"><div class="label">Perfil de transferencia</div><div class="value" id="d-transfer-stars"></div></div>` : "")
    + (isAuthor ? `<div class="tile" id="d-bicyt-tile" style="cursor:pointer" title="Ver la comparación con BICyT"><div class="label">Producción en BICyT</div><div class="value">…</div></div>` : "");

  let side;
  if (isAuthor) {
    side = `<div><h3>Afiliaciones</h3><ul class="affs">${d.affiliations.map(([g, name, n]) =>
        `<li>${linkButton("group", g, name, n)}</li>`).join("") || `<li class="note">Sin afiliación</li>`}</ul></div>
      <div><h3>Coautores frecuentes</h3><div class="links">${d.coauthors.map(([k, name, n]) =>
        linkButton("author", k, name, n)).join("") || `<span class="note">Sin coautores</span>`}</div></div>`;
  } else {
    side = `<div class="wide"><h3>Autores del grupo${d.member_count > d.members.length ? ` (los ${d.members.length} con más ítems)` : ""}</h3>
      <div class="links">${d.members.map(([k, name, n]) => linkButton("author", k, name, n)).join("")}</div></div>`;
  }

  const pubs = d.publications.map(p => `<tr><td>${p.year || "–"}</td><td>${pubLink(p)}<div class="sub2">${esc(p.journal || "")}</div></td>`
    + `<td>${esc(p.type)}</td><td>${esc(AREA_SHORT[p.area] || p.area)}<div class="sub2">${esc(p.discipline)}</div></td>`
    + `<td>${esc(p.scope)}${p.category ? `<div class="sub2">Revista: ${esc(p.category)}</div>` : ""}</td></tr>`).join("");

  $("detail-body").innerHTML = `
    <h2 class="big">${esc(title)}</h2>
    <p class="note">${intro.join(" ")}</p>
    <div class="detail-tiles">${tilesHtml}</div>
    <div class="detail-grid">
      <div><h3>Por gran área</h3><div id="d-area"></div></div>
      <div><h3>Por disciplina</h3><div id="d-disc"></div></div>
      <div class="wide"><h3>Por año</h3><div id="d-year"></div></div>
      ${side}
      ${d.research ? `<div class="wide" id="d-research"><h3>Perfil de investigación<span class="private-tag">visible solo con usuario</span></h3>${researchHtml(d.research)}</div>` : ""}
      ${d.transfer ? `<div class="wide" id="d-transfer"><h3>Transferencia tecnológica e industria<span class="private-tag">visible solo con usuario</span></h3><div id="d-transfer-body"></div></div>` : ""}
      ${isAuthor ? `<div class="wide"><h3>Comparación con BICyT (producción declarada en SIGEVA)</h3><div id="d-bicyt"><p class="note">Cargando…</p></div></div>` : ""}
      <div class="wide"><h3>Publicaciones${d.publications.length < d.items ? ` (las ${d.publications.length} más recientes)` : ""}</h3>
        <table class="pubs"><thead><tr><th>Año</th><th>Título y revista o evento</th><th>Tipo</th><th>Área y disciplina</th><th>Alcance</th></tr></thead>
        <tbody>${pubs}</tbody></table></div>
    </div>`;
  hbars($("d-area"), d.by_area, {labelW: 200});
  hbars($("d-disc"), d.by_discipline, {labelW: 240});
  columns($("d-year"), d.by_year.filter(g => g.key));
  if (isAuthor) {
    loadBicyt(d.key);
    $("d-bicyt-tile").onclick = () => $("d-bicyt").scrollIntoView({behavior: "smooth", block: "start"});
    drawTransfer(d.transfer);
    if (d.transfer) $("d-transfer-tile").onclick = () => $("d-transfer").scrollIntoView({behavior: "smooth", block: "start"});
    if (d.research) $("d-research-tile").onclick = () => $("d-research").scrollIntoView({behavior: "smooth", block: "start"});
  }
}

// ------------------------------------------------------------ BICyT
const bicytView = {filter: "missing"};
async function loadBicyt(key) {
  try { drawBicyt(key, await api("api/author/bicyt", new URLSearchParams({key}))); }
  catch (error) { $("d-bicyt").innerHTML = `<p class="note">No se pudo cargar (${esc(error.message)}).</p>`; }
}
function drawBicyt(key, b) {
  const el = $("d-bicyt");
  if (!el || people.detail?.id !== key) return;
  const form = (url, label) => `<div class="bicyt-form"><input id="bicyt-url" placeholder="https://bicyt.conicet.gov.ar/fichas/p/nombre-apellido" value="${esc(url || "")}">
    <button id="bicyt-go">${label}</button>${url ? `<button id="bicyt-forget">Quitar</button>` : ""}<span class="note" id="bicyt-msg"></span></div>`;
  const tile = $("d-bicyt-tile");
  if (tile) tile.innerHTML = b.profile
    ? `<div class="label">Producción en BICyT</div><div class="value">${fmt(b.works.length)}</div><div class="note">${fmt(b.works.filter(w => w.match).length)} en el repositorio (${pct(b.works.filter(w => w.match).length, b.works.length)})</div>`
    : `<div class="label">Producción en BICyT</div><div class="value">–</div><div class="note">Pegá la ficha más abajo ↓</div>`;
  if (!b.profile) {
    el.innerHTML = `<p class="note">El repositorio tiene solo lo que se depositó. Pegá la ficha pública de BICyT del autor para ver qué parte de su producción falta en el repositorio.</p>` + form("", "Comparar");
  } else {
    const total = b.works.length, inRepo = b.works.filter(w => w.match).length;
    const shown = b.works.filter(w => bicytView.filter === "all" || (bicytView.filter === "missing" ? !w.match : !!w.match));
    const rows = shown.map(w => `<tr><td>${w.year || "–"}</td><td><a href="${esc(w.url)}" target="_blank" rel="noopener">${esc(w.title)}</a>
        <div class="sub2">${esc(w.authors)}${w.publisher ? " · " + esc(w.publisher) : ""}</div>
        ${w.match ? `<div class="sub2">En el repositorio: ${pubLink(w.match)}${w.match.own ? "" : ` <em>(figura con otra grafía del nombre)</em>`}</div>` : ""}</td>
        <td>${esc(w.type)}</td><td>${w.match ? `<span class="status-ok">✓ Depositado</span>` : `<span class="status-missing">Falta</span>`}</td></tr>`).join("");
    el.innerHTML = `<p class="note">Ficha <a href="${esc(b.profile.url)}" target="_blank" rel="noopener">${esc(b.profile.name)}</a>, consultada el ${esc(b.profile.date)}.
        <b>${fmt(inRepo)} de ${fmt(total)}</b> trabajos (${pct(inRepo, total)}) están en el repositorio. Se cruzan por título y año, así que conviene revisar los casos dudosos.</p>
      <table class="pubs"><thead><tr><th>Tipo</th><th class="num">En BICyT</th><th class="num">En el repositorio</th><th class="num">Faltan</th></tr></thead>
        <tbody>${b.by_type.map(([t, n, r]) => `<tr><td>${esc(t)}</td><td class="num">${fmt(n)}</td><td class="num">${fmt(r)}</td><td class="num">${fmt(n - r)}</td></tr>`).join("")}</tbody></table>
      <div class="bicyt-tabs">${[["missing", `Faltan (${fmt(total - inRepo)})`], ["found", `Depositados (${fmt(inRepo)})`], ["all", `Todos (${fmt(total)})`]]
        .map(([f, l]) => `<button data-bicyt-filter="${f}" aria-pressed="${bicytView.filter === f}">${l}</button>`).join("")}</div>
      <table class="pubs"><thead><tr><th>Año</th><th>Trabajo según BICyT</th><th>Tipo</th><th>Repositorio</th></tr></thead><tbody>${rows || `<tr><td colspan="4" class="note">Ninguno.</td></tr>`}</tbody></table>
      ${b.only_repository.length ? `<p class="note">${fmt(b.only_repository.length)} ítems del repositorio no se encontraron en BICyT: ${b.only_repository.slice(0, 10).map(p => pubLink(p)).join(" · ")}${b.only_repository.length > 10 ? "…" : ""}</p>` : ""}
      ` + form(b.profile.url, "Actualizar");
    el.querySelectorAll("[data-bicyt-filter]").forEach(x => x.onclick = () => { bicytView.filter = x.dataset.bicytFilter; drawBicyt(key, b); });
  }
  const send = async url => {
    $("bicyt-msg").textContent = url ? "Consultando BICyT…" : "Quitando…";
    el.querySelectorAll(".bicyt-form button").forEach(x => x.disabled = true);
    try {
      const response = await fetch("api/catalog/bicyt", {method: "POST", headers: {"Content-Type": "application/json"},
                                                          body: JSON.stringify({key, url})});
      const data = await response.json().catch(() => ({}));
      if (!response.ok) throw new Error(data.error || `HTTP ${response.status}`);
      if (people.detail?.id === key) drawTransfer(data.transfer);
      await loadBicyt(key);
    } catch (error) {
      $("bicyt-msg").textContent = error.message;
      el.querySelectorAll(".bicyt-form button").forEach(x => x.disabled = false);
    }
  };
  $("bicyt-go").onclick = () => send($("bicyt-url").value.trim());
  $("bicyt-url").onkeydown = e => { if (e.key === "Enter") send($("bicyt-url").value.trim()); };
  if ($("bicyt-forget")) $("bicyt-forget").onclick = () => send("");
}

if (!DATA) {
  for (const kind of ["authors", "groups"]) {
    let timer;
    $(`${kind}-q`).addEventListener("input", e => {
      clearTimeout(timer);
      timer = setTimeout(() => { people[kind].q = e.target.value.trim(); loadList(kind); }, 300);
    });
  }
  $("authors-multi").onchange = e => { people.authors.multi = e.target.checked; loadList("authors"); };
  $("groups-units").onchange = e => { people.groups.units = e.target.checked; loadList("groups"); };
  $("detail-close").onclick = () => {
    $("detail").hidden = true; people.detail = null; history.replaceState(null, "", location.pathname); };
  // A link such as /#author=damato|jp opens that card once the data is in.
  const linked = location.hash.match(/^#(author|group)=(.+)$/);
  if (linked) people.detail = {kind: linked[1], id: decodeURIComponent(linked[2])};
  document.addEventListener("click", e => {
    const more = e.target.closest("[data-more]");
    if (more) return loadList(more.dataset.more, true);
    const pick = e.target.closest("[data-kind][data-id]");
    if (pick && !e.target.closest("a")) openDetail(pick.dataset.kind, pick.dataset.id);
  });
  document.addEventListener("keydown", e => {
    const pick = e.target.closest && e.target.closest("tr.pick");
    if (pick && e.key === "Enter") openDetail(pick.dataset.kind, pick.dataset.id);
  });
} else {
  document.querySelectorAll(".live-only").forEach(el => el.hidden = true);
}
if (DATA) load(DATA);
else {
  $("meta").textContent = "Cargando…";
  refresh();
  setInterval(() => { if (!document.hidden) refresh(); }, 60000);
  document.addEventListener("visibilitychange", () => { if (!document.hidden) refresh(); });
}
let resizeTimer; addEventListener("resize", () => { clearTimeout(resizeTimer); resizeTimer = setTimeout(() => years.length && render(), 150); });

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

if __name__ == "__main__":
    sys.exit(main())
