"""
Journals the articles were published in, and where those journals are indexed.

Journals are recognised by ISSN. Authors sometimes type another journal's ISSN, so
each ISSN belongs to the title it is most often written with, and two ISSNs are one
journal only when an article gives both under that same title. A wrong ISSN then
cannot chain two journals together.

What you catalogue (indexes, which journal is in which index) lives in catalogo.db,
apart from conicet.db, so that a new download never touches it. catalogo.db also
holds a copy of the journal list for SQL:

    revistas             one row per journal (rebuilt from conicet.db; do not edit)
    revistas_alias       every ISSN of a journal -> its key
    articulos_revista    article uuid -> journal key (join with items in conicet.db)
    indices              the indexes and their category: Alta, Media, Baja, Nula
    revistas_indices     journal -> index, as you verified it
    revistas_verificacion  journals already checked, indexed or not
    articulos_manual     ISSN typed by hand for an article (wins over the metadata)
    articulos_clasificacion  theoretical or with a practical use, by its abstract (classify.py)
    doi_issn             ISSN found through Crossref for articles that only have a DOI
                         (python journals.py doi)
    revistas_categoria   view: each journal with its indexes and category

An article with no ISSN (in its metadata, typed by hand, or from its DOI) has no journal.

    sqlite3 catalogo.db "ATTACH 'conicet.db' AS c; SELECT ... FROM c.items JOIN articulos_revista USING (uuid) ..."
"""
import collections
import contextlib
import re
import sqlite3
import unicodedata
from datetime import datetime

from dashboard import values

CATEGORIES = ("Alta", "Media", "Baja", "Nula")
UNVERIFIED = "Sin verificar"
LEVEL = {"Alta": 3, "Media": 2, "Baja": 1, "Nula": 0}

# Suggested starting point; the categories are yours to change on the page.
DEFAULT_INDEXES = [
    ("Web of Science (SCIE / SSCI / A&HCI)", "Alta", "https://mjl.clarivate.com/"),
    ("Scopus", "Alta", "https://www.scopus.com/sources"),
    ("Scimago Journal Rank (SJR)", "Alta", "https://www.scimagojr.com/journalsearch.php?q={issn}"),
    ("MEDLINE / PubMed", "Alta", "https://www.ncbi.nlm.nih.gov/nlmcatalog/?term={issn}"),
    ("SciELO", "Media", "https://scielo.org/"),
    ("Núcleo Básico de Revistas Científicas Argentinas (CAICYT)", "Media", "https://www.caicyt-conicet.gov.ar/sitio/comunicacion-cientifica/nucleo-basico/"),
    ("Latindex Catálogo 2.0", "Media", "https://www.latindex.org/"),
    ("DOAJ", "Media", "https://doaj.org/"),
    ("Redalyc", "Media", "https://www.redalyc.org/"),
    ("ERIH PLUS", "Media", "https://kanalregister.hkdir.no/publiseringskanaler/erihplus/"),
    ("Latindex Directorio", "Baja", "https://www.latindex.org/"),
    ("Dialnet", "Baja", "https://dialnet.unirioja.es/"),
    ("Google Scholar", "Baja", "https://scholar.google.com/"),
]

# Indexes filled in from the journal's publisher (its most frequent one in the metadata),
# like a public list: they count for journals not checked by hand. Created once; change
# their category, or delete them, on the Índices tab.
PUBLISHER_RULES = [
    ("Editorial Elsevier", "Alta", r"elsevier|^cell press\b|^pergamon\b",
     "https://www.elsevier.com/products/journals",
     "Automático: revistas cuya editorial en los metadatos es Elsevier (incluye Cell Press y Pergamon)."),
    ("Editorial Taylor & Francis", "Alta",
     r"taylor\s*(&|and)?\s*francis|^taylor$|routledge|informa healthcare|lawrence erlbaum",
     "https://www.tandfonline.com/",
     "Automático: revistas de Taylor & Francis (incluye Routledge, Informa Healthcare y Lawrence Erlbaum); "
     "en general indexadas en Web of Science (SCIE, SSCI, AHCI o ESCI)."),
]

# Terms that do not belong in a scientific text, loaded once into catalogo.db (edit them on
# the page). Left out on purpose, as they have scientific uses: concha (shells), paja (straw),
# pajero (Leopardus pajeros), polla, huevo(s), verga, coger, forro, bastard (wing, cedar),
# vagina, pene, sexo, sexual, desnudo, fetichismo (de la mercancía), xxx (numbers),
# bitch(es) (veterinary: female dogs), wtf (water table fluctuation), fuck* (Fuckel, a mycologist).
DEFAULT_TERMS = {
    "Malas palabras": [
        "puta", "puto", "putas", "putos", "putita", "hijo de puta", "hijos de puta", "la puta madre",
        "concha de tu madre", "mierda", "mierdas", "carajo", "boludo", "boluda", "boludos", "boludez",
        "pelotudo", "pelotuda", "pelotudos", "pelotudez", "cagar", "cagada", "cagadas", "cagón",
        "garcha", "choto", "culiado", "culiao", "chupala", "chupame", "joder", "jodido", "gilipollas",
        "cabrón", "cabrona", "conchudo", "conchuda", "trolo", "trola", "mogólico", "pendejo",
        "fuck", "fucking", "fucked", "fucker", "fucks", "motherfuck*", "shit", "shitty", "bullshit",
        "asshole*", "cunt", "cunts", "dickhead", "goddamn",
    ],
    "Sexual": [
        "porn*", "masturba*", "orgasm*", "coito", "sexo oral", "sexo anal", "oral sex", "anal sex",
        "felación", "fellatio", "cunnilingus", "erot*", "garchar", "tetas", "culo", "pija", "hentai",
        "nudes", "gangbang", "milf", "sexting",
    ],
}
REVIEW_STATES = ("Justificado", "Inapropiado")

SCHEMA = """
CREATE TABLE IF NOT EXISTS indices (
    id INTEGER PRIMARY KEY,
    nombre TEXT NOT NULL UNIQUE COLLATE NOCASE,
    categoria TEXT NOT NULL CHECK (categoria IN ('Alta', 'Media', 'Baja', 'Nula')),
    url TEXT,
    notas TEXT
);
CREATE TABLE IF NOT EXISTS revistas_indices (
    revista TEXT NOT NULL,            -- journal key, or any of its ISSNs
    indice_id INTEGER NOT NULL REFERENCES indices(id) ON DELETE CASCADE,
    PRIMARY KEY (revista, indice_id)
);
CREATE TABLE IF NOT EXISTS revistas_verificacion (
    revista TEXT PRIMARY KEY,
    verificada_en TEXT NOT NULL,
    notas TEXT,
    sin_revision INTEGER NOT NULL DEFAULT 0   -- 1: no peer review, so Nula whatever its indexes
);
CREATE TABLE IF NOT EXISTS articulos_manual (   -- ISSN typed by hand for one article
    uuid TEXT PRIMARY KEY,
    issn TEXT,                        -- NULL: the article has no journal
    notas TEXT,
    cargado_en TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS doi_issn (           -- ISSN found from the DOI (Crossref)
    doi TEXT PRIMARY KEY,
    issn TEXT,                        -- NULL: looked up, not found
    consultado_en TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS indices_listas (     -- ISSNs in an index's public list
    issn TEXT NOT NULL,
    indice_id INTEGER NOT NULL REFERENCES indices(id) ON DELETE CASCADE,
    detalle TEXT,                     -- e.g. Scimago's best quartile
    PRIMARY KEY (issn, indice_id)
) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS indices_importaciones (  -- last list loaded for each index
    indice_id INTEGER PRIMARY KEY REFERENCES indices(id) ON DELETE CASCADE,
    fuente TEXT, archivo TEXT, importado_en TEXT NOT NULL, issns INTEGER
);
CREATE TABLE IF NOT EXISTS revistas_web (       -- a journal's web page, by where it came from
    issn TEXT NOT NULL,               -- an ISSN of the journal (for 'manual', its key)
    fuente TEXT NOT NULL,             -- manual, doaj, openalex, scielo
    url TEXT NOT NULL,
    cargado_en TEXT,
    PRIMARY KEY (issn, fuente)
) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS terminos (           -- words that do not belong in a scientific text
    id INTEGER PRIMARY KEY,
    termino TEXT NOT NULL UNIQUE COLLATE NOCASE,   -- see texts.py: palabra, prefijo*, frase
    categoria TEXT NOT NULL,
    activo INTEGER NOT NULL DEFAULT 1,
    notas TEXT
);
CREATE TABLE IF NOT EXISTS terminos_revision (  -- an article with such terms, looked at by hand
    uuid TEXT PRIMARY KEY,
    estado TEXT NOT NULL CHECK (estado IN ('Justificado', 'Inapropiado')),
    notas TEXT,
    revisado_en TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS autores_bicyt (      -- an author's BICyT profile and its production
    autor TEXT PRIMARY KEY,           -- author key (apellido|iniciales)
    url TEXT NOT NULL, nombre TEXT, persona TEXT,
    produccion TEXT NOT NULL,         -- JSON: [{id, title, type, authors, publisher, year, url}]
    consultado_en TEXT NOT NULL,
    resumen TEXT                      -- what they wrote of themselves; NULL: loaded before it was kept
);
CREATE TABLE IF NOT EXISTS bicyt_personas (     -- everybody in BICyT (see bicyt_masivo.py)
    ficha TEXT PRIMARY KEY,           -- the last part of the profile's address
    nombre TEXT NOT NULL,
    autor TEXT,                       -- author key; NULL: not matched, see motivo
    items INTEGER NOT NULL, motivo TEXT,
    resumen TEXT, error TEXT,
    consultado_en TEXT                -- NULL: profile not downloaded yet
);
CREATE INDEX IF NOT EXISTS bicyt_personas_autor ON bicyt_personas(autor);
CREATE TABLE IF NOT EXISTS articulos_clasificacion (  -- what a model says of an abstract (classify.py)
    uuid TEXT NOT NULL,
    tarea TEXT NOT NULL,              -- 'uso': con uso, sin uso; 'categorias': teorico ... aplicable
    clase TEXT NOT NULL,
    probabilidad REAL NOT NULL,       -- the model's, of that class: nearly always > 0.98, even when wrong
    modelo TEXT NOT NULL,
    PRIMARY KEY (tarea, uuid)
) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS meta (clave TEXT PRIMARY KEY, valor INTEGER NOT NULL);
INSERT OR IGNORE INTO meta VALUES ('revision', 0);
CREATE TABLE IF NOT EXISTS revistas (
    clave TEXT PRIMARY KEY, titulo TEXT, issn TEXT, editorial TEXT, pais TEXT,
    articulos INTEGER, primer_anio INTEGER, ultimo_anio INTEGER
);
CREATE TABLE IF NOT EXISTS revistas_alias (alias TEXT PRIMARY KEY, clave TEXT NOT NULL) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS articulos_revista (uuid TEXT PRIMARY KEY, clave TEXT NOT NULL) WITHOUT ROWID;
CREATE INDEX IF NOT EXISTS articulos_revista_clave ON articulos_revista(clave);
DROP VIEW IF EXISTS revistas_categoria;
CREATE VIEW revistas_categoria AS
WITH verificadas AS (    -- checked by hand: only that check counts
    SELECT a.clave, MAX(v.sin_revision) AS sin_revision
    FROM revistas_verificacion v JOIN revistas_alias a ON a.alias = v.revista GROUP BY a.clave
),
manuales AS (
    SELECT a.clave, ri.indice_id FROM revistas_indices ri JOIN revistas_alias a ON a.alias = ri.revista
),
automaticos AS (         -- from the public lists, for journals not checked by hand
    SELECT DISTINCT a.clave, l.indice_id FROM indices_listas l JOIN revistas_alias a ON a.alias = l.issn
    WHERE a.clave NOT IN (SELECT clave FROM verificadas)
),
asignados AS (
    SELECT t.clave, MAX(CASE i.categoria WHEN 'Alta' THEN 3 WHEN 'Media' THEN 2
                                         WHEN 'Baja' THEN 1 ELSE 0 END) AS nivel,
           GROUP_CONCAT(DISTINCT i.nombre) AS indices
    FROM (SELECT * FROM manuales UNION SELECT * FROM automaticos) t
    JOIN indices i ON i.id = t.indice_id
    GROUP BY t.clave
)
SELECT r.*, asignados.indices,
       (SELECT w.url FROM revistas_web w JOIN revistas_alias a ON a.alias = w.issn
        WHERE a.clave = r.clave
        ORDER BY CASE w.fuente WHEN 'manual' THEN 0 WHEN 'doaj' THEN 1 WHEN 'openalex' THEN 2
                 ELSE 3 END LIMIT 1) AS web,
       CASE WHEN verificadas.clave IS NOT NULL THEN 'manual'
            WHEN asignados.clave IS NOT NULL THEN 'listas' END AS origen,
       verificadas.sin_revision,
       CASE WHEN verificadas.sin_revision THEN 'Nula'
            WHEN asignados.nivel IS NOT NULL
                 THEN CASE asignados.nivel WHEN 3 THEN 'Alta' WHEN 2 THEN 'Media'
                                           WHEN 1 THEN 'Baja' ELSE 'Nula' END
            WHEN verificadas.clave IS NOT NULL THEN 'Nula'
            ELSE 'Sin verificar' END AS categoria
FROM revistas r
LEFT JOIN asignados ON asignados.clave = r.clave
LEFT JOIN verificadas ON verificadas.clave = r.clave;
"""


# Where a journal's web page can come from, best first.
WEB_SOURCES = {"manual": "Cargada a mano", "doaj": "DOAJ", "openalex": "OpenAlex",
               "scielo": "Página en SciELO"}


def clean_url(text):
    url = (text or "").strip()
    if url and not re.match(r"https?://", url, re.I):
        url = "https://" + url.lstrip("/")
    if url and (len(url) > 500 or not re.match(r"https?://[^\s/]+\.[^\s]+$", url, re.I)):
        return None
    return url


def normalize_issn(text):
    """'2362 - 2539', '0328–5766', '1553-740x' -> '2362-2539', '0328-5766', '1553-740X'."""
    digits = re.sub(r"[^0-9Xx]", "", text or "").upper()
    if len(digits) == 8 and digits[:7].isdigit():
        return f"{digits[:4]}-{digits[4:]}"
    return None


def title_key(title):
    """Journal titles that differ only in case, accents or punctuation are the same."""
    text = unicodedata.normalize("NFKD", title or "").encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]", "", text.lower())


def item_journal(metadata):
    """(title, ISSNs, publisher, country) of an article, or None without title and ISSN."""
    titles = values(metadata, "dc.journal.title")
    issns = sorted({i for field in ("dc.identifier.issn", "dc.identifier.eissn")
                    for i in map(normalize_issn, values(metadata, field)) if i})
    if not titles and not issns:
        return None
    first = lambda field: next(iter(values(metadata, field)), None)
    return (titles[0] if titles else "", tuple(issns), first("dc.publisher"),
            first("dc.journal.pais"))


class Journals:
    """Articles grouped into journals. records: uuid -> item_journal(...)."""

    def __init__(self, records):
        titles_of = collections.defaultdict(collections.Counter)
        for title, issns, _, _ in records.values():
            for issn in issns:
                titles_of[issn][title_key(title)] += 1
        owner = {issn: counts.most_common(1)[0][0] for issn, counts in titles_of.items()}

        parent = {issn: issn for issn in owner}

        def find(issn):
            while parent[issn] != issn:
                parent[issn] = parent[parent[issn]]
                issn = parent[issn]
            return issn

        for title, issns, _, _ in records.values():
            agreeing = [i for i in issns if owner[i] == title_key(title)]
            for other in agreeing[1:]:
                parent[find(other)] = find(agreeing[0])

        members = collections.defaultdict(list)
        for issn in owner:
            members[find(issn)].append(issn)
        key_of = {}                                   # ISSN -> journal key (its lowest ISSN)
        for group in members.values():
            for issn in group:
                key_of[issn] = min(group)
        by_title = collections.defaultdict(set)       # owner title -> journal keys
        for issn, title in owner.items():
            by_title[title].add(key_of[issn])

        self.journal_of = {}                          # uuid -> key
        self.info = {}                                # key -> facts, see _new()
        for uuid, (title, issns, publisher, country) in records.items():
            if not issns:              # no ISSN (nor one from its DOI or typed by hand): no journal
                continue
            t = title_key(title)
            agreeing = [key_of[i] for i in issns if owner[i] == t]
            if agreeing:
                key = agreeing[0]
            elif t and len(by_title.get(t, ())) == 1:     # wrong ISSN, known title
                key = next(iter(by_title[t]))
            else:                                         # title spelled differently
                key = key_of[issns[0]]
            self.journal_of[uuid] = key
            info = self.info.get(key) or self.info.setdefault(key, self._new(key, members, key_of))
            info["uuids"].add(uuid)
            info["titles"][title] += 1
            if publisher:
                info["publishers"][publisher] += 1
            if country:
                info["countries"][country] += 1

        self.alias = {key: key for key in self.info}  # any ISSN or key -> current key
        self.alias.update((issn, key) for issn, key in key_of.items() if key in self.info)
        for info in self.info.values():
            info["title"] = info["titles"].most_common(1)[0][0] or info["key"]
            info["tokens"] = {w for t in info["titles"] for w in title_key_words(t)}

    @staticmethod
    def _new(key, members, key_of):
        issns = sorted(members.get(key, []))
        return {"key": key, "issns": issns, "uuids": set(), "titles": collections.Counter(),
                "publishers": collections.Counter(), "countries": collections.Counter()}

    def aliases(self, key):
        return [alias for alias, k in self.alias.items() if k == key]

    def find(self, query):
        query = (query or "").strip()
        if not query:
            return list(self.info)
        issn = normalize_issn(query)
        if issn or re.fullmatch(r"[0-9Xx -]{4,9}", query):
            prefix = issn or query.upper().replace(" ", "")
            return [k for k, info in self.info.items()
                    if any(i.startswith(prefix) or i.replace("-", "").startswith(prefix)
                           for i in info["issns"])]
        words = title_key_words(query)
        return [k for k, info in self.info.items()
                if all(any(t.startswith(w) for t in info["tokens"]) for w in words)]


def title_key_words(text):
    """Searchable words: "D'Amato, Juan" -> {"damato", "juan"}."""
    text = unicodedata.normalize("NFKD", text or "").encode("ascii", "ignore").decode().lower()
    text = re.sub(r"['`´]", "", text)
    return set(re.findall(r"[a-z0-9]+", text))


def category(index_ids, verified, index_categories, listed=(), no_review=False):
    """
    A journal's category: its best index. If it was checked by hand only that check
    counts (Nula when in none, or when it does not follow peer review); otherwise the
    indexes whose public lists include it.
    """
    if verified and no_review:
        return "Nula"
    chosen = index_ids if verified else listed
    levels = [LEVEL[index_categories[i]] for i in chosen if i in index_categories]
    if levels:
        return CATEGORIES[3 - max(levels)]
    return "Nula" if verified else UNVERIFIED


class CatalogError(ValueError):
    pass


class Catalog:
    """catalogo.db: the indexes, your verification of each journal, and the journal list."""

    def __init__(self, path):
        self.path = path
        with self.transaction() as db:
            columns = {row[1] for row in db.execute("PRAGMA table_info(revistas_verificacion)")}
            if columns and "sin_revision" not in columns:      # catalogue from an older version
                db.execute("ALTER TABLE revistas_verificacion ADD COLUMN sin_revision INTEGER NOT NULL DEFAULT 0")
            columns = {row[1] for row in db.execute("PRAGMA table_info(autores_bicyt)")}
            if columns and "resumen" not in columns:
                db.execute("ALTER TABLE autores_bicyt ADD COLUMN resumen TEXT")
            db.executescript(SCHEMA)
            if not db.execute("SELECT 1 FROM indices LIMIT 1").fetchone():
                db.executemany("INSERT INTO indices (nombre, categoria, url) VALUES (?, ?, ?)",
                               DEFAULT_INDEXES)
            for name, level, _, url, notes in PUBLISHER_RULES:
                if db.execute("INSERT OR IGNORE INTO meta VALUES (?, 1)", (f"regla:{name}",)).rowcount:
                    db.execute("INSERT OR IGNORE INTO indices (nombre, categoria, url, notas) "
                               "VALUES (?, ?, ?, ?)", (name, level, url, notes))
            if db.execute("INSERT OR IGNORE INTO meta VALUES ('terminos_iniciales', 1)").rowcount:
                db.executemany("INSERT OR IGNORE INTO terminos (termino, categoria) VALUES (?, ?)",
                               [(t, c) for c, terms in DEFAULT_TERMS.items() for t in terms])
        self.version = 0          # goes up on every change, for the server's caches
        self.sources_version = 0  # goes up when an article's ISSN changes (journals regroup)
        self.revision = self._read_revision()
        self._fingerprint = self._sources_fingerprint()

    def connect(self):
        db = sqlite3.connect(self.path, timeout=30)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys = ON")
        return db

    @contextlib.contextmanager
    def transaction(self):
        db = self.connect()
        try:
            with db:
                yield db
        finally:
            db.close()

    def _read_revision(self):
        with self.transaction() as db:
            return db.execute("SELECT valor FROM meta WHERE clave = 'revision'").fetchone()[0]

    def _changed(self):
        """Count a change, here and in the file, so other processes see it (see sync)."""
        with self.transaction() as db:
            db.execute("UPDATE meta SET valor = valor + 1 WHERE clave = 'revision'")
        self.revision = self._read_revision()
        self._fingerprint = self._sources_fingerprint()
        self.version += 1

    def _sources_fingerprint(self):
        with self.transaction() as db:
            return (tuple(db.execute("SELECT COUNT(*), MAX(cargado_en) FROM articulos_manual").fetchone()),
                    tuple(db.execute("SELECT COUNT(*), MAX(consultado_en) FROM doi_issn").fetchone()))

    def sync(self):
        """Notice changes made by another process (python index_lists.py importar ...)."""
        revision = self._read_revision()
        if revision != self.revision:
            self.revision = revision
            self.version += 1
            fingerprint = self._sources_fingerprint()
            if fingerprint != self._fingerprint:
                self._fingerprint = fingerprint
                self.sources_version += 1      # articles' ISSNs changed: journals regroup

    # -- indexes

    def indexes(self):
        with self.transaction() as db:
            return [dict(row) for row in db.execute(
                "SELECT id, nombre, categoria, url, notas FROM indices "
                "ORDER BY CASE categoria WHEN 'Alta' THEN 0 WHEN 'Media' THEN 1 "
                "WHEN 'Baja' THEN 2 ELSE 3 END, nombre")]

    def save_index(self, data):
        name = " ".join(str(data.get("nombre") or "").split())
        level = data.get("categoria")
        if not name:
            raise CatalogError("El índice necesita un nombre.")
        if level not in CATEGORIES:
            raise CatalogError(f"La categoría debe ser una de: {', '.join(CATEGORIES)}.")
        fields = (name, level, (data.get("url") or "").strip() or None,
                  (data.get("notas") or "").strip() or None)
        try:
            with self.transaction() as db:
                if data.get("id"):
                    cursor = db.execute("UPDATE indices SET nombre = ?, categoria = ?, url = ?, "
                                        "notas = ? WHERE id = ?", (*fields, int(data["id"])))
                    if not cursor.rowcount:
                        raise CatalogError("Ese índice ya no existe.")
                else:
                    db.execute("INSERT INTO indices (nombre, categoria, url, notas) "
                               "VALUES (?, ?, ?, ?)", fields)
        except sqlite3.IntegrityError:
            raise CatalogError(f"Ya hay un índice llamado «{name}».") from None
        self._changed()

    def delete_index(self, index_id):
        with self.transaction() as db:
            db.execute("DELETE FROM indices WHERE id = ?", (int(index_id),))
        self._changed()

    # -- verification of journals

    def curation(self, alias):
        """key -> {"indices": set of index ids, "verified": date, "notes": text}."""
        result = collections.defaultdict(lambda: {"indices": set(), "verified": None, "notes": None,
                                                  "listed": {}, "no_review": False})
        with self.transaction() as db:
            for row in db.execute("SELECT revista, verificada_en, notas, sin_revision FROM revistas_verificacion"):
                key = alias.get(row["revista"])
                if key:
                    entry = result[key]
                    entry["no_review"] = entry["no_review"] or bool(row["sin_revision"])
                    entry["verified"] = max(entry["verified"] or "", row["verificada_en"])
                    entry["notes"] = entry["notes"] or row["notas"]
            for row in db.execute("SELECT revista, indice_id FROM revistas_indices"):
                key = alias.get(row["revista"])
                if key:
                    result[key]["indices"].add(row["indice_id"])
            for issn, index_id, detail in db.execute("SELECT issn, indice_id, detalle FROM indices_listas"):
                key = alias.get(issn)
                if key:
                    listed = result[key]["listed"]
                    listed[index_id] = listed.get(index_id) or detail
        return dict(result)

    # -- public lists of indexes (index_lists.py)

    def index_id(self, name):
        with self.transaction() as db:
            row = db.execute("SELECT id FROM indices WHERE nombre = ? COLLATE NOCASE", (name,)).fetchone()
            if row:
                return row[0]
            names = ", ".join(r[0] for r in db.execute("SELECT nombre FROM indices ORDER BY nombre"))
        raise CatalogError(f"No hay un índice llamado «{name}». Los índices son: {names}.")

    def replace_list(self, index_id, entries, source, filename):
        """entries: {ISSN: detail}. Replaces the index's previous list."""
        with self.transaction() as db:
            db.execute("DELETE FROM indices_listas WHERE indice_id = ?", (index_id,))
            db.executemany("INSERT INTO indices_listas VALUES (?, ?, ?)",
                           [(issn, index_id, detail) for issn, detail in entries.items()])
            db.execute("INSERT OR REPLACE INTO indices_importaciones VALUES (?, ?, ?, ?, ?)",
                       (index_id, source, filename, datetime.now().strftime("%Y-%m-%d %H:%M"),
                        len(entries)))
        self._changed()

    def remove_list(self, index_id):
        with self.transaction() as db:
            db.execute("DELETE FROM indices_listas WHERE indice_id = ?", (index_id,))
            db.execute("DELETE FROM indices_importaciones WHERE indice_id = ?", (index_id,))
        self._changed()

    def apply_publisher_rules(self, journals):
        """Refill the PUBLISHER_RULES indexes from the journals' publishers, if that changed."""
        for name, _, pattern, _, _ in PUBLISHER_RULES:
            with self.transaction() as db:
                row = db.execute("SELECT id FROM indices WHERE nombre = ?", (name,)).fetchone()
                if not row:
                    continue                    # deleted on purpose
                index_id = row[0]
                current = dict(db.execute("SELECT issn, detalle FROM indices_listas WHERE indice_id = ?",
                                          (index_id,)).fetchall())
            matched = {}
            for key, info in journals.info.items():
                publisher = info["publishers"].most_common(1)[0][0] if info["publishers"] else ""
                if re.search(pattern, publisher, re.I):
                    matched[key] = publisher
            entries = {alias: matched[key] for alias, key in journals.alias.items() if key in matched}
            if entries != current:
                self.replace_list(index_id, entries, f"Regla por editorial ({pattern})", "metadatos")

    def imports(self):
        """index id -> its last list: source, file, date, ISSNs."""
        with self.transaction() as db:
            return {row["indice_id"]: dict(row) for row in db.execute("SELECT * FROM indices_importaciones")}

    # -- web pages of journals

    def webs(self, alias):
        """key -> {source: url}, sources best first (see WEB_SOURCES)."""
        found = collections.defaultdict(dict)
        with self.transaction() as db:
            for issn, source, url in db.execute("SELECT issn, fuente, url FROM revistas_web"):
                key = alias.get(issn)
                if key:
                    found[key].setdefault(source, url)
        order = list(WEB_SOURCES)
        return {key: dict(sorted(urls.items(), key=lambda kv: order.index(kv[0]) if kv[0] in order else 99))
                for key, urls in found.items()}

    def replace_web(self, source, urls):
        """urls: {ISSN: url}, everything one source knows; replaces what it gave before."""
        now = datetime.now().strftime("%Y-%m-%d %H:%M")
        rows = [(issn, source, clean, now) for issn, raw in urls.items() if (clean := clean_url(raw))]
        with self.transaction() as db:
            db.execute("DELETE FROM revistas_web WHERE fuente = ?", (source,))
            db.executemany("INSERT INTO revistas_web VALUES (?, ?, ?, ?)", rows)
        self._changed()
        return len(rows)

    def set_web(self, key, aliases, url):
        """The journal's page typed by hand ("" removes it)."""
        cleaned = clean_url(url)
        if url and not cleaned:
            raise CatalogError("Esa dirección no parece una página web (https://...).")
        marks = ",".join("?" * len(aliases))
        with self.transaction() as db:
            db.execute(f"DELETE FROM revistas_web WHERE fuente = 'manual' AND issn IN ({marks})", aliases)
            if cleaned:
                db.execute("INSERT INTO revistas_web VALUES (?, 'manual', ?, ?)",
                           (key, cleaned, datetime.now().strftime("%Y-%m-%d %H:%M")))
        self._changed()

    def web_sources(self):
        """source -> (pages, last loaded)."""
        with self.transaction() as db:
            return {row[0]: (row[1], row[2]) for row in db.execute(
                "SELECT fuente, COUNT(*), MAX(cargado_en) FROM revistas_web GROUP BY fuente")}

    # -- BICyT profiles (not counted as a change: nothing else depends on them)

    def bicyt(self, author):
        with self.transaction() as db:
            row = db.execute("SELECT * FROM autores_bicyt WHERE autor = ?", (author,)).fetchone()
        if not row:
            return None
        import json
        return {"url": row["url"], "name": row["nombre"], "persona": row["persona"],
                "works": json.loads(row["produccion"]), "date": row["consultado_en"]}

    def bicyt_summaries(self, authors):
        """author -> summary (None: not kept yet), for those with a BICyT profile loaded:
        by hand, which goes first, or in bulk (bicyt_masivo.py)."""
        authors = list(authors)
        marks = ",".join("?" * len(authors))
        with self.transaction() as db:
            found = dict(tuple(row) for row in db.execute(
                "SELECT autor, resumen FROM bicyt_personas "
                f"WHERE resumen IS NOT NULL AND autor IN ({marks})", authors))
            for author, summary in db.execute(
                    f"SELECT autor, resumen FROM autores_bicyt WHERE autor IN ({marks})", authors):
                if summary is not None or author not in found:
                    found[author] = summary
            return found

    def save_bicyt_people(self, rows):
        """rows: (ficha, nombre, autor, items, motivo). Summaries already downloaded stay."""
        with self.transaction() as db:
            db.executemany(
                "INSERT INTO bicyt_personas (ficha, nombre, autor, items, motivo) VALUES (?, ?, ?, ?, ?) "
                "ON CONFLICT(ficha) DO UPDATE SET nombre = excluded.nombre, autor = excluded.autor, "
                "items = excluded.items, motivo = excluded.motivo", rows)

    def bicyt_pending(self, limit):
        with self.transaction() as db:
            return [row[0] for row in db.execute(
                "SELECT ficha FROM bicyt_personas WHERE autor IS NOT NULL AND consultado_en IS NULL "
                "ORDER BY items DESC, ficha LIMIT ?", (limit,))]

    def save_bicyt_summary(self, ficha, summary, error=None):
        with self.transaction() as db:
            db.execute("UPDATE bicyt_personas SET resumen = ?, error = ?, consultado_en = ? WHERE ficha = ?",
                       (summary, error, datetime.now().strftime("%Y-%m-%d %H:%M"), ficha))

    def bicyt_downloaded(self):
        with self.transaction() as db:
            return [list(row) for row in db.execute(
                "SELECT ficha, nombre, autor, items, resumen, consultado_en FROM bicyt_personas "
                "WHERE autor IS NOT NULL AND resumen IS NOT NULL ORDER BY ficha")]

    def import_bicyt_downloaded(self, rows):
        """Rows of bicyt_downloaded() from another catalogue. All or none; the rest is not touched."""
        with self.transaction() as db:
            db.executemany(
                "INSERT INTO bicyt_personas (ficha, nombre, autor, items, resumen, consultado_en) "
                "VALUES (?, ?, ?, ?, ?, ?) ON CONFLICT(ficha) DO UPDATE SET nombre = excluded.nombre, "
                "autor = excluded.autor, items = excluded.items, motivo = NULL, error = NULL, "
                "resumen = excluded.resumen, consultado_en = excluded.consultado_en", rows)

    # -- articles classified by their abstract (classify.py)

    def classified(self, task):
        """[(uuid, class, probability, model)]"""
        with self.transaction() as db:
            return [tuple(row) for row in db.execute(
                "SELECT uuid, clase, probabilidad, modelo FROM articulos_clasificacion WHERE tarea = ? ORDER BY uuid",
                (task,))]

    def save_classified(self, task, rows):
        """Rows as classified() gives them. All or none; other tables are not touched."""
        with self.transaction() as db:
            db.executemany("INSERT OR REPLACE INTO articulos_clasificacion (tarea, uuid, clase, probabilidad, modelo) "
                           "VALUES (?, ?, ?, ?, ?)", [(task, *row) for row in rows])

    def announce(self):
        """Let a running server know that something was loaded from the terminal (see sync)."""
        self._changed()

    def bicyt_doubtful(self):
        with self.transaction() as db:
            return [tuple(row) for row in db.execute(
                "SELECT ficha, nombre, items, motivo FROM bicyt_personas "
                "WHERE autor IS NULL AND motivo <> 'sin autor' ORDER BY items DESC, nombre")]

    def bicyt_people_status(self):
        with self.transaction() as db:
            return [tuple(row) for row in db.execute(
                "SELECT CASE WHEN autor IS NULL THEN 'sin asignar: ' || motivo "
                "WHEN consultado_en IS NULL THEN 'pendientes de descargar' "
                "WHEN error IS NOT NULL THEN 'con error: ' || error "
                "WHEN resumen = '' THEN 'descargadas, sin resumen' ELSE 'descargadas' END AS estado, "
                "COUNT(*) FROM bicyt_personas GROUP BY estado ORDER BY 2 DESC")]

    def save_bicyt(self, author, profile):
        import json
        with self.transaction() as db:
            db.execute("INSERT OR REPLACE INTO autores_bicyt (autor, url, nombre, persona, produccion, "
                       "consultado_en, resumen) VALUES (?, ?, ?, ?, ?, ?, ?)",
                       (author, profile["url"], profile["name"], profile["persona"],
                        json.dumps(profile["works"], ensure_ascii=False),
                        datetime.now().strftime("%Y-%m-%d %H:%M"), profile["summary"]))

    def forget_bicyt(self, author):
        with self.transaction() as db:
            db.execute("DELETE FROM autores_bicyt WHERE autor = ?", (author,))

    # -- terms that do not belong in a scientific text

    def terms(self):
        with self.transaction() as db:
            return [dict(row) for row in db.execute(
                "SELECT id, termino, categoria, activo, notas FROM terminos ORDER BY categoria, termino")]

    def save_term(self, data, check):
        """check(term) raises ValueError if the term cannot be searched."""
        term = " ".join(str(data.get("termino") or "").split())
        group = " ".join(str(data.get("categoria") or "").split())
        if not group:
            raise CatalogError("El término necesita una categoría.")
        try:
            check(term)
        except ValueError as exc:
            raise CatalogError(str(exc)) from None
        fields = (term, group, 1 if data.get("activo", True) else 0, (data.get("notas") or "").strip() or None)
        try:
            with self.transaction() as db:
                if data.get("id"):
                    if not db.execute("UPDATE terminos SET termino = ?, categoria = ?, activo = ?, notas = ? "
                                      "WHERE id = ?", (*fields, int(data["id"]))).rowcount:
                        raise CatalogError("Ese término ya no existe.")
                else:
                    db.execute("INSERT INTO terminos (termino, categoria, activo, notas) VALUES (?, ?, ?, ?)",
                               fields)
        except sqlite3.IntegrityError:
            raise CatalogError(f"«{term}» ya está en la lista.") from None
        self._changed()

    def delete_term(self, term_id):
        with self.transaction() as db:
            db.execute("DELETE FROM terminos WHERE id = ?", (int(term_id),))
        self._changed()

    def reviews(self):
        """uuid -> {"state", "notes", "date"}."""
        with self.transaction() as db:
            return {row["uuid"]: {"state": row["estado"], "notes": row["notas"], "date": row["revisado_en"]}
                    for row in db.execute("SELECT * FROM terminos_revision")}

    def set_review(self, uuid, state, notes):
        if state not in REVIEW_STATES:
            raise CatalogError(f"El estado debe ser uno de: {', '.join(REVIEW_STATES)}.")
        with self.transaction() as db:
            db.execute("INSERT OR REPLACE INTO terminos_revision VALUES (?, ?, ?, ?)",
                       (uuid, state, (notes or "").strip() or None, datetime.now().strftime("%Y-%m-%d %H:%M")))
        self._changed()

    def clear_review(self, uuid):
        with self.transaction() as db:
            db.execute("DELETE FROM terminos_revision WHERE uuid = ?", (uuid,))
        self._changed()

    def set_journal(self, key, aliases, index_ids, notes, no_review=False):
        """Record a check of one journal: these indexes (none: not indexed); no_review: it
        does not follow peer review, so it is Nula even if some index lists it."""
        with self.transaction() as db:
            known = {row[0] for row in db.execute("SELECT id FROM indices")}
            unknown = set(index_ids) - known
            if unknown:
                raise CatalogError("Hay índices que ya no existen; recargá la página.")
            self._forget(db, aliases)
            db.execute("INSERT INTO revistas_verificacion VALUES (?, ?, ?, ?)",
                       (key, datetime.now().strftime("%Y-%m-%d %H:%M"), (notes or "").strip() or None,
                        1 if no_review else 0))
            db.executemany("INSERT INTO revistas_indices VALUES (?, ?)",
                           [(key, i) for i in sorted(set(index_ids))])
        self._changed()

    def clear_journal(self, aliases):
        with self.transaction() as db:
            self._forget(db, aliases)
        self._changed()

    @staticmethod
    def _forget(db, aliases):
        marks = ",".join("?" * len(aliases))
        db.execute(f"DELETE FROM revistas_indices WHERE revista IN ({marks})", aliases)
        db.execute(f"DELETE FROM revistas_verificacion WHERE revista IN ({marks})", aliases)

    # -- ISSNs of articles: typed by hand, or found from the DOI

    def manual_issns(self):
        """uuid -> {"issn": ISSN or None (no journal), "notes": ..., "date": ...}."""
        with self.transaction() as db:
            return {row["uuid"]: {"issn": row["issn"], "notes": row["notas"], "date": row["cargado_en"]}
                    for row in db.execute("SELECT * FROM articulos_manual")}

    def set_article(self, uuid, issn, notes):
        """issn: an ISSN, or "" for an article published in no journal."""
        if issn:
            issn = normalize_issn(issn)
            if not issn:
                raise CatalogError("El ISSN debe tener 8 caracteres, como 1234-567X.")
        with self.transaction() as db:
            db.execute("INSERT OR REPLACE INTO articulos_manual VALUES (?, ?, ?, ?)",
                       (uuid, issn or None, (notes or "").strip() or None,
                        datetime.now().strftime("%Y-%m-%d %H:%M")))
        self.sources_version += 1
        self._changed()

    def clear_article(self, uuid):
        with self.transaction() as db:
            db.execute("DELETE FROM articulos_manual WHERE uuid = ?", (uuid,))
        self.sources_version += 1
        self._changed()

    def doi_issns(self):
        """doi (lower case) -> ISSN found through Crossref, or None if it had none."""
        with self.transaction() as db:
            return {row["doi"]: row["issn"] for row in db.execute("SELECT doi, issn FROM doi_issn")}

    def save_doi_issn(self, doi, issn):
        with self.transaction() as db:
            db.execute("INSERT OR REPLACE INTO doi_issn VALUES (?, ?, ?)",
                       (doi.lower(), issn, datetime.now().strftime("%Y-%m-%d %H:%M")))
        self.sources_version += 1
        self._changed()

    # -- the journal list, for SQL

    def write_journals(self, journals, years):
        """Replace revistas, revistas_alias and articulos_revista. years: uuid -> year."""
        rows = []
        for key, info in journals.info.items():
            got = [years.get(u) for u in info["uuids"] if years.get(u)]
            rows.append((key, info["title"], ", ".join(info["issns"]) or None,
                         info["publishers"].most_common(1)[0][0] if info["publishers"] else None,
                         info["countries"].most_common(1)[0][0] if info["countries"] else None,
                         len(info["uuids"]), min(got, default=None), max(got, default=None)))
        with self.transaction() as db:
            db.execute("DELETE FROM revistas")
            db.execute("DELETE FROM revistas_alias")
            db.execute("DELETE FROM articulos_revista")
            db.executemany("INSERT INTO revistas VALUES (?, ?, ?, ?, ?, ?, ?, ?)", rows)
            db.executemany("INSERT INTO revistas_alias VALUES (?, ?)", journals.alias.items())
            db.executemany("INSERT INTO articulos_revista VALUES (?, ?)", journals.journal_of.items())


# ------------------------------------------------------------------ command line

def resolve_dois(conicet_path, catalog, delay=1.0):
    """
    For articles with no ISSN but a DOI, ask Crossref for the journal's ISSN. Each DOI
    is asked once; the answer (or that there was none) is kept in doi_issn.
    """
    import json
    import time
    import requests

    done = catalog.doi_issns()
    pending = []
    db = sqlite3.connect(f"file:{conicet_path}?mode=ro", uri=True)
    try:
        for doi, metadata in db.execute("SELECT doi, metadata FROM items WHERE doi IS NOT NULL"):
            metadata = json.loads(metadata)
            if "info:eu-repo/semantics/article" not in values(metadata, "dc.type"):
                continue
            journal = item_journal(metadata)
            if (not journal or not journal[1]) and doi.lower() not in done:
                pending.append(doi)
    finally:
        db.close()
    print(f"{len(pending)} DOI(s) of articles without ISSN to look up in Crossref.")
    session = requests.Session()
    session.headers["User-Agent"] = "conicet-metadata-downloader/1.0 (python-requests)"
    found = 0
    for number, doi in enumerate(sorted(set(pending)), 1):
        try:
            response = session.get(f"https://api.crossref.org/works/{doi}", timeout=30)
        except requests.RequestException as exc:
            print(f"  {doi}: {type(exc).__name__}, will be asked again next time")
            continue
        if response.status_code == 404:
            issn = None
        elif response.ok:
            issns = [i for i in map(normalize_issn, response.json()["message"].get("ISSN", [])) if i]
            issn = issns[0] if issns else None
        else:
            print(f"  {doi}: HTTP {response.status_code}, will be asked again next time")
            continue
        catalog.save_doi_issn(doi, issn)
        found += bool(issn)
        print(f"  [{number}/{len(set(pending))}] {doi} -> {issn or 'sin ISSN'}")
        time.sleep(delay)
    print(f"ISSN found for {found} of {len(set(pending))}.")


if __name__ == "__main__":
    import argparse
    import sys
    parser = argparse.ArgumentParser(description="Journals catalogue (catalogo.db).")
    parser.add_argument("--db", default="conicet.db")
    parser.add_argument("--catalog", default="catalogo.db")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("doi", help="find through Crossref the ISSN of articles that only have a DOI")
    args = parser.parse_args()
    if args.command == "doi":
        resolve_dois(args.db, Catalog(args.catalog))
    sys.exit(0)
