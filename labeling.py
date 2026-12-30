"""
Hand labels for articles, from theoretical to applicable: the sample and a local page to label it.

    python labeling.py muestra              # draws the 150 articles (only once)
    python labeling.py                      # http://127.0.0.1:8140
    python labeling.py estado
    python labeling.py exportar etiquetas.csv

The labels train and test the classifiers, so the page shows only what a classifier reads (title,
abstract and keywords) and never why an article was drawn:

    azar        drawn at random: the only ones that say how a classifier does on the whole database
    candidato   drawn among those with words of applied work, evenly by area, because at random
                there would be too few applicable ones to learn from

Each article can have an explanation in plain words, and the category Claude gave it on its own.
The page shows the first when asked, and never the second: it would steer the answers. An article
outside the person's field is skipped, which is not the same as an abstract that does not say enough.

Once all are labelled, REPEATS of the random ones are asked again: how often the same person
agrees with themselves is the most that can be asked of a classifier.

etiquetas.db is handmade work: unlike textos.db it cannot be rebuilt. It only listens on this
computer and has no users.
"""
import argparse
import collections
import contextlib
import csv
import json
import os
import random
import sqlite3
import sys
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from dashboard import parse_item
from site_style import STYLE

HERE = os.path.dirname(os.path.abspath(__file__))
CATEGORIES = (            # key, name, what it means
    ("teorico", "Teórico", "Modelos, demostraciones, ensayo o discusión conceptual."),
    ("basico", "Básico empírico", "Mide, describe o interpreta datos o casos, sin un uso concreto a la vista."),
    ("potencial", "Potencial práctico", "Sugiere un uso concreto, pero no lo desarrolla ni lo prueba."),
    ("aplicable", "Aplicable", "Desarrolla o prueba algo para usar: dispositivo, tratamiento, proceso, herramienta, política."),
    ("indeciso", "No se puede decidir", "El resumen no alcanza para saberlo."),
)
SKIPPED = "salteado"      # outside the person's field: not a label
KEYS = {key for key, _, _ in CATEGORIES} | {SKIPPED}
MIN_ABSTRACT = 200        # characters
REPEATS = 20
APPLIED = ('patent* OR prototype OR prototipo OR "pilot scale" OR "escala piloto" OR "industrial scale" '
           'OR "escala industrial" OR "field trial" OR "field trials" OR "clinical trial" OR "ensayo clinico" '
           'OR "technology transfer" OR "transferencia tecnologica" OR "low cost" OR "bajo costo" '
           'OR "was implemented" OR "fue implementado" OR "decision support" OR "public policies" '
           'OR "software tool" OR vaccine OR vacuna OR biofertilizer OR "formulation"')

SCHEMA = """
CREATE TABLE IF NOT EXISTS muestra (
    orden INTEGER PRIMARY KEY, uuid TEXT NOT NULL UNIQUE,
    origen TEXT NOT NULL CHECK (origen IN ('azar', 'candidato')),
    area TEXT, titulo TEXT, resumen TEXT NOT NULL, palabras TEXT
);
CREATE TABLE IF NOT EXISTS etiquetas (
    uuid TEXT NOT NULL REFERENCES muestra(uuid),
    vuelta INTEGER NOT NULL CHECK (vuelta IN (1, 2)),   -- 2: asked again
    categoria TEXT NOT NULL, nota TEXT, etiquetado_en TEXT NOT NULL,
    PRIMARY KEY (uuid, vuelta)
);
CREATE TABLE IF NOT EXISTS asistente (                  -- by Claude, without seeing the labels
    uuid TEXT PRIMARY KEY REFERENCES muestra(uuid),
    que_hicieron TEXT NOT NULL, uso TEXT,               -- uso NULL: the abstract names none
    categoria TEXT NOT NULL, dudosa INTEGER NOT NULL, motivo TEXT NOT NULL
);
"""


@contextlib.contextmanager
def opened(path):
    db = sqlite3.connect(path, timeout=30)
    try:
        with db:
            db.executescript(SCHEMA)
            yield db
    finally:
        db.close()


def read_only(path):
    if not os.path.exists(path):
        sys.exit(f"No existe {path}")
    return sqlite3.connect("file:" + path.replace("\\", "/") + "?mode=ro", uri=True)


def draw(texts, items, n, candidates, seed):
    """[(uuid, origin, area, title, abstract, keywords)] in random order."""
    rng = random.Random(seed)
    chosen = {}

    def article(rowid):
        row = texts.execute("SELECT uuid, titulo, resumen, palabras FROM textos WHERE id = ?", (rowid,)).fetchone()
        if not row or len(row[2] or "") < MIN_ABSTRACT or row[0] in chosen:
            return None
        found = items.execute("SELECT metadata FROM items WHERE uuid = ?", (row[0],)).fetchone()
        return (row, parse_item(json.loads(found[0]))[0]) if found else None

    ids = [r[0] for r in texts.execute("SELECT id FROM textos")]
    rng.shuffle(ids)
    for rowid in ids:
        if len(chosen) == n - candidates:
            break
        if found := article(rowid):
            row, area = found
            chosen[row[0]] = (row[0], "azar", area, *row[1:])

    ids = [r[0] for r in texts.execute("SELECT rowid FROM textos_fts WHERE textos_fts MATCH ? ORDER BY rowid", (APPLIED,))]
    rng.shuffle(ids)
    areas = ("Ciencias naturales y exactas", "Ciencias sociales", "Humanidades", "Ingenierías y tecnologías",
             "Ciencias médicas y de la salud", "Ciencias agrícolas")
    quota = {area: candidates // len(areas) + (i < candidates % len(areas)) for i, area in enumerate(areas)}
    for rowid in ids:
        if not any(quota.values()):
            break
        found = article(rowid)
        if found and quota.get(found[1]):
            row, area = found
            quota[area] -= 1
            chosen[row[0]] = (row[0], "candidato", area, *row[1:])
    rows = list(chosen.values())
    rng.shuffle(rows)
    return rows


def repeated(db):
    """The uuids asked a second time: always the same ones, in another order, without the skipped."""
    uuids = [r[0] for r in db.execute("SELECT uuid FROM muestra WHERE origen = 'azar' ORDER BY orden")]
    random.Random(2).shuffle(uuids)
    skipped = {r[0] for r in db.execute("SELECT uuid FROM etiquetas WHERE vuelta = 1 AND categoria = ?", (SKIPPED,))}
    return [uuid for uuid in uuids if uuid not in skipped][:REPEATS]


def state(path):
    with opened(path) as db:
        texts = {r[0]: r for r in db.execute("SELECT uuid, titulo, resumen, palabras FROM muestra")}
        order = [(r[0], 1) for r in db.execute("SELECT uuid FROM muestra ORDER BY orden")]
        order += [(uuid, 2) for uuid in repeated(db)]
        help_ = {r[0]: r[1:] for r in db.execute("SELECT uuid, que_hicieron, uso FROM asistente")}
        labels = {(r[0], r[1]): r[2:] for r in db.execute("SELECT uuid, vuelta, categoria, nota FROM etiquetas")}
    return {"categories": CATEGORIES, "items": [
        {"uuid": uuid, "round": turn, "title": texts[uuid][1], "abstract": texts[uuid][2], "keywords": texts[uuid][3],
         "help": help_.get(uuid),
         "label": labels.get((uuid, turn), (None, None))[0], "note": labels.get((uuid, turn), (None, None))[1]}
        for uuid, turn in order]}


def save(path, uuid, turn, category, note):
    if category not in KEYS or type(turn) is not int or turn not in (1, 2):
        raise ValueError("Etiqueta no válida.")
    note = (note or "").strip()[:2000] if isinstance(note, (str, type(None))) else ""
    with opened(path) as db:
        known = {r[0] for r in db.execute("SELECT uuid FROM muestra")} if turn == 1 else set(repeated(db))
        if uuid not in known:
            raise ValueError("Ese artículo no está en la muestra.")
        db.execute("INSERT OR REPLACE INTO etiquetas VALUES (?, ?, ?, ?, ?)",
                   (uuid, turn, category, note or None, datetime.now().isoformat(timespec="seconds")))


PAGE = r"""<!doctype html><html lang="es"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1"><title>Clasificación de artículos</title>
""" + STYLE + r"""<style>
main { max-width: 900px; padding-bottom: 260px; }
.count { margin-left: auto; font-variant-numeric: tabular-nums; }
.track { height: 4px; background: rgba(255,255,255,.18); } .track i { display: block; height: 100%; background: #5cc6c8; }
.item h1 { font-size: clamp(22px, 3vw, 28px); line-height: 1.25; }
.item p { font-size: 17px; line-height: 1.65; white-space: pre-line; overflow-wrap: anywhere; }
.panel { position: fixed; inset: auto 0 0; background: var(--surface-1); border-top: 1px solid var(--border); box-shadow: var(--shadow-up); }
.panel-in { max-width: 1240px; margin: 0 auto; padding: 14px 24px; }
.options { display: grid; grid-template-columns: repeat(5, 1fr); gap: 10px; }
.option { font: inherit; text-align: left; padding: 10px 12px; border: 1px solid var(--axis); border-radius: 10px; cursor: pointer;
  background: var(--surface-1); color: var(--text-primary); }
.option b { display: block; } .option span { display: block; font-size: 13px; line-height: 1.35; color: var(--text-secondary); }
.option:hover { border-color: var(--accent); }
.option[aria-pressed="true"] { border-color: var(--accent); background: var(--accent-soft); box-shadow: inset 0 0 0 1px var(--accent); }
kbd { font: 600 12px/1 "Segoe UI", sans-serif; border: 1px solid var(--axis); border-radius: 4px; padding: 2px 5px; margin-right: 6px; }
.help { margin: 18px 0 4px; padding: 14px 18px; border-radius: 10px; background: var(--accent-soft); }
.item .help p { margin: 0; font-size: 16px; } .item .help p + p { margin-top: 6px; }
.row { display: flex; gap: 10px; align-items: center; margin-top: 10px; } .row input { flex: 1; min-width: 0; }
@media (max-width: 760px) { main { padding-bottom: 330px; } .options { grid-template-columns: 1fr 1fr; gap: 6px; }
  .option span, kbd { display: none; } .panel-in { padding: 10px 16px; } .row { flex-wrap: wrap; } .row input { flex: 1 0 100%; order: 3; } }
</style></head><body><div class="viz-root">
<header class="topbar"><div class="topbar-in"><span class="brand">Clasificación de artículos</span><span class="count" id="count"></span></div>
<div class="track"><i id="bar"></i></div></header>
<main id="main" aria-live="polite"></main>
<div class="panel" id="panel" hidden><div class="panel-in"><div class="options" id="options"></div>
<div class="row"><button class="button" id="back">← Anterior</button><input id="note" maxlength="2000" aria-label="Nota" placeholder="Nota opcional: escribila antes de elegir">
<button class="button" id="skip"><kbd>S</kbd>Saltear: no es mi tema</button>
<button class="button" id="next">Siguiente →</button><button class="button" id="pending">Ir al pendiente</button></div>
<div class="msg error" id="error" role="alert"></div></div></div>
<script>
const $ = id => document.getElementById(id);
const esc = s => String(s ?? "").replace(/[&<>"']/g, c => "&#" + c.charCodeAt(0) + ";");
let data, at = 0, busy = false, helping = false;
const first = () => data.items.filter(i => i.round === 1);
const firstDone = () => first().every(i => i.label);
const last = () => (firstDone() ? data.items.length : first().length) - 1;
const nextPending = () => data.items.findIndex((i, n) => n <= last() && !i.label);

function draw() {
  const second = firstDone(), set = data.items.filter(i => i.round === (second ? 2 : 1)), done = set.filter(i => i.label).length;
  $("count").textContent = (second ? "Segunda vuelta: " : "") + `${done} de ${set.length}`;
  $("bar").style.width = 100 * done / set.length + "%";
  $("error").textContent = "";
  $("panel").hidden = at < 0;
  if (at < 0) {
    $("main").innerHTML = `<div class="card"><h1>Listo: terminaste</h1><p>Las etiquetas ya están guardadas. Podés cerrar esta página.</p>
      <button class="button" id="review">Revisar mis respuestas</button></div>`;
    $("review").onclick = () => { at = 0; draw(); };
    return;
  }
  const i = data.items[at];
  $("main").innerHTML = `<article class="card item"><p class="sub2">${i.round === 2
      ? "Segunda vuelta: ya lo viste, clasificalo de nuevo sin buscar tu respuesta anterior" : `Artículo ${at + 1} de ${first().length}`}</p>
    <h1>${esc(i.title)}</h1>${i.help ? `<button class="button" id="explain" aria-expanded="${helping}"><kbd>E</kbd>${helping ? "Ocultar explicación" : "Explicámelo"}</button>
    <div class="help" ${helping ? "" : "hidden"}><p><b>Qué hicieron:</b> ${esc(i.help[0])}</p><p><b>Uso que menciona:</b> ${esc(i.help[1] || "ninguno concreto.")}</p></div>` : ""}<p>${esc(i.abstract)}</p>${i.keywords ? `<p class="sub2">Palabras clave: ${esc(i.keywords)}</p>` : ""}</article>`;
  $("options").innerHTML = data.categories.map(([key, name, what], n) => `<button class="option" data-key="${key}" aria-pressed="${i.label === key}">
    <b><kbd>${n + 1}</kbd>${esc(name)}</b><span>${esc(what)}</span></button>`).join("");
  $("note").value = i.note || "";
  $("skip").setAttribute("aria-pressed", i.label === "salteado");
  if ($("explain")) $("explain").onclick = explain;
  $("back").disabled = at === 0; $("next").disabled = at >= last();
  scrollTo(0, 0);
}
function explain() {
  if (at < 0 || !data.items[at].help) return;
  const note = $("note").value;
  helping = !helping; draw(); $("note").value = note;
}
const load = () => fetch("api/state", {cache: "no-store"}).then(r => r.json());
async function choose(key) {
  if (busy || at < 0) return;
  busy = true;
  const i = data.items[at], note = $("note").value;
  try {
    const r = await fetch("api/label", {method: "POST", headers: {"Content-Type": "application/json"},
      body: JSON.stringify({uuid: i.uuid, round: i.round, category: key, note})});
    if (!r.ok) throw new Error((await r.json()).error);
    const had = i.label; i.label = key; i.note = note; helping = false;
    if (i.round === 1 && firstDone()) data = await load();     // the second round leaves out the skipped
    at = had && at < last() ? at + 1 : nextPending();
    $("note").blur(); draw();
  } catch (e) { $("error").textContent = "No se guardó: " + (e.message || "sin conexión con el programa") + ". Volvé a elegir."; }
  finally { busy = false; }
}
const move = d => { if (at >= 0 && at + d >= 0 && at + d <= last()) { at += d; helping = false; draw(); } };
$("options").onclick = e => { const b = e.target.closest("[data-key]"); if (b) choose(b.dataset.key); };
$("back").onclick = () => move(-1); $("next").onclick = () => move(1);
$("pending").onclick = () => { at = nextPending(); helping = false; draw(); };
$("skip").onclick = () => choose("salteado");
document.addEventListener("keydown", e => {
  if (!data || e.ctrlKey || e.altKey || e.metaKey || e.repeat || e.target.id === "note") return;
  if (/^[1-5]$/.test(e.key)) choose(data.categories[e.key - 1][0]);
  else if (/^s$/i.test(e.key)) choose("salteado"); else if (/^e$/i.test(e.key)) explain();
  else if (e.key === "ArrowLeft") move(-1); else if (e.key === "ArrowRight") move(1);
});
load().then(d => { data = d; at = nextPending(); draw(); })
  .catch(() => { $("main").textContent = "No se pudo cargar la muestra."; });
</script></div></body></html>"""


def handler(path, port):
    hosts = {f"127.0.0.1:{port}", f"localhost:{port}"}

    class Handler(BaseHTTPRequestHandler):
        def reply(self, status, body, kind="application/json"):
            body = (body if isinstance(body, str) else json.dumps(body, ensure_ascii=False)).encode()
            self.send_response(status)
            self.send_header("Content-Type", kind + "; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def allowed(self):           # other web pages open in the browser must not get in
            origin = self.headers.get("Origin")
            if self.headers.get("Host") in hosts and (not origin or origin.removeprefix("http://") in hosts):
                return True
            self.reply(403, {"error": "Solo desde esta computadora."})

        def do_GET(self):
            if not self.allowed():
                return
            if self.path == "/":
                self.reply(200, PAGE, "text/html")
            elif self.path == "/api/state":
                self.reply(200, state(path))
            else:
                self.reply(404, {"error": "No existe."})

        def do_POST(self):
            if not self.allowed():
                return
            if self.path != "/api/label" or self.headers.get("Content-Type") != "application/json":
                return self.reply(404, {"error": "No existe."})
            try:
                size = int(self.headers.get("Content-Length") or 0)
                if not 0 < size < 20000:
                    raise ValueError("Pedido no válido.")
                sent = json.loads(self.rfile.read(size))
                if not isinstance(sent, dict) or not isinstance(sent.get("uuid"), str):
                    raise ValueError("Pedido no válido.")
                save(path, sent["uuid"], sent.get("round"), sent.get("category"), sent.get("note"))
            except (ValueError, TypeError) as error:
                return self.reply(400, {"error": str(error)})
            self.reply(200, {"ok": True})

        def log_message(self, *args):
            pass
    return Handler


def main():
    parser = argparse.ArgumentParser(description="Etiquetado a mano de artículos.")
    parser.add_argument("--etiquetas", default=os.path.join(HERE, "etiquetas.db"))
    sub = parser.add_subparsers(dest="command")
    sample = sub.add_parser("muestra", help="elige los artículos")
    sample.add_argument("--n", type=int, default=150)
    sample.add_argument("--candidatos", type=int, default=50, help="cuántos con términos de trabajo aplicado")
    sample.add_argument("--semilla", type=int, default=1)
    sample.add_argument("--textos", default=os.path.join(HERE, "textos.db"))
    sample.add_argument("--db", default=os.path.join(HERE, "conicet_slim.db"))
    serve = sub.add_parser("servir", help="abre la página (es lo que hace sin comando)")
    serve.add_argument("--port", type=int, default=8140)
    sub.add_parser("estado")
    sub.add_parser("exportar").add_argument("csv")
    sub.add_parser("asistente", help="carga explicaciones y categorías: orden|categoria[?]|qué hicieron|uso o -|motivo"
                   ).add_argument("txt")
    args = parser.parse_args()

    with opened(args.etiquetas) as db:
        total = db.execute("SELECT COUNT(*) FROM muestra").fetchone()[0]
    if args.command == "muestra":
        if total:
            sys.exit(f"Ya hay una muestra de {total} artículos en {args.etiquetas}; no se cambia.")
        if not 0 <= args.candidatos <= args.n:
            sys.exit("--candidatos tiene que estar entre 0 y --n.")
        rows = draw(read_only(args.textos), read_only(args.db), args.n, args.candidatos, args.semilla)
        with opened(args.etiquetas) as db:
            db.executemany("INSERT INTO muestra (uuid, origen, area, titulo, resumen, palabras) VALUES (?, ?, ?, ?, ?, ?)", rows)
        print(f"{len(rows)} artículos en {args.etiquetas}")
        for (origin, area), count in sorted(collections.Counter((r[1], r[2]) for r in rows).items()):
            print(f"  {origin:10} {area:34} {count}")
        return
    if not total:
        sys.exit("Todavía no hay muestra: python labeling.py muestra")
    if args.command == "estado":
        with opened(args.etiquetas) as db:
            for turn, count in db.execute("SELECT vuelta, COUNT(*) FROM etiquetas GROUP BY vuelta"):
                print(f"Vuelta {turn}: {count} de {total if turn == 1 else len(repeated(db))}")
            for name, count in db.execute("SELECT categoria, COUNT(*) FROM etiquetas WHERE vuelta = 1 GROUP BY 1 ORDER BY 2 DESC"):
                print(f"  {name:10} {count}")
    elif args.command == "asistente":
        rows = []
        with opened(args.etiquetas) as db, open(args.txt, encoding="utf-8") as lines:
            uuids = dict(db.execute("SELECT orden, uuid FROM muestra"))
            for line in lines:
                order, category, done, use, why = line.strip().split("|")
                if category.rstrip("?") not in KEYS - {SKIPPED}:
                    sys.exit(f"Categoría no válida en el artículo {order}: {category}")
                rows.append((uuids[int(order)], done, None if use == "-" else use,
                             category.rstrip("?"), category.endswith("?"), why))
            db.executemany("INSERT OR REPLACE INTO asistente VALUES (?, ?, ?, ?, ?, ?)", rows)
        print(f"{len(rows)} de {total} artículos")
    elif args.command == "exportar":
        with opened(args.etiquetas) as db, open(args.csv, "w", newline="", encoding="utf-8-sig") as out:
            writer = csv.writer(out)
            writer.writerow(["uuid", "origen", "area", "titulo", "resumen", "palabras", "categoria", "nota", "categoria_vuelta_2",
                             "claude", "claude_dudosa", "claude_motivo"])
            writer.writerows(db.execute(
                "SELECT m.uuid, origen, area, titulo, resumen, palabras, a.categoria, a.nota, b.categoria, "
                "c.categoria, c.dudosa, c.motivo FROM muestra m LEFT JOIN asistente c ON c.uuid = m.uuid "
                "LEFT JOIN etiquetas a ON a.uuid = m.uuid AND a.vuelta = 1 "
                "LEFT JOIN etiquetas b ON b.uuid = m.uuid AND b.vuelta = 2 ORDER BY orden"))
        print(args.csv)
    else:
        port = getattr(args, "port", 8140)
        server = ThreadingHTTPServer(("127.0.0.1", port), handler(args.etiquetas, port))
        print(f"http://127.0.0.1:{port}   (Ctrl+C para cerrar; cada respuesta se guarda al elegirla)", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
