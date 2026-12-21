"""
textos.db: title, abstract and keywords of every article, with a full-text index (SQLite
FTS5), to show abstracts and to find terms that do not belong in a scientific text.

It is derived from conicet.db and rebuilt by the server as items arrive; it can be
deleted at any time (the server builds it again on the next start).

Terms (catalogo.db, table terminos) are written as:
    palabra       the whole word, accents and capitals ignored ("cabron" finds "Cabrón")
    porn*         words that start like that (pornografía, porno, pornography)
    hijo de puta  those words in that order
"""
import contextlib
import re
import sqlite3

SCHEMA = """
CREATE TABLE IF NOT EXISTS textos (
    id INTEGER PRIMARY KEY,
    uuid TEXT NOT NULL UNIQUE,
    titulo TEXT, resumen TEXT, palabras TEXT
);
CREATE VIRTUAL TABLE IF NOT EXISTS textos_fts USING fts5(
    titulo, resumen, palabras, content='textos', content_rowid='id',
    tokenize='unicode61 remove_diacritics 2'
);
CREATE TRIGGER IF NOT EXISTS textos_ai AFTER INSERT ON textos BEGIN
    INSERT INTO textos_fts(rowid, titulo, resumen, palabras)
    VALUES (new.id, new.titulo, new.resumen, new.palabras);
END;
CREATE TRIGGER IF NOT EXISTS textos_ad AFTER DELETE ON textos BEGIN
    INSERT INTO textos_fts(textos_fts, rowid, titulo, resumen, palabras)
    VALUES ('delete', old.id, old.titulo, old.resumen, old.palabras);
END;
CREATE TABLE IF NOT EXISTS meta (clave TEXT PRIMARY KEY, valor INTEGER NOT NULL);
INSERT OR IGNORE INTO meta VALUES ('ultimo_rowid', -1);
"""

TERM = re.compile(r"^[^\W_]+(?: [^\W_]+)*\*?$")
START, END = "\x01", "\x02"        # around a found term in snippets


def item_texts(metadata):
    """(abstract, keywords) of an item's metadata."""
    def joined(field, sep):
        return sep.join(v["value"].strip() for v in metadata.get(field, []) if (v.get("value") or "").strip()) or None
    return joined("dc.description.abstract", "\n\n"), joined("dc.subject", "; ")


def term_query(term):
    """The FTS5 query for a term, or ValueError if it is not one."""
    term = " ".join((term or "").lower().split())
    if not TERM.match(term) or len(term.rstrip("*")) < 2:
        raise ValueError("Un término es una o más palabras (letras o números); "
                         "con * al final busca las que empiezan así.")
    if " " in term:
        if term.endswith("*"):
            raise ValueError("El * solo vale para una palabra sola.")
        return f'"{term}"'
    return term if term.endswith("*") else f'"{term}"'


class Texts:
    def __init__(self, path):
        self.path = path
        self.version = 0            # goes up on every write, for the server's caches
        with self.transaction() as db:
            db.executescript(SCHEMA)
            self.last_rowid = db.execute("SELECT valor FROM meta WHERE clave = 'ultimo_rowid'").fetchone()[0]

    def connect(self):
        return sqlite3.connect(self.path, timeout=30)

    @contextlib.contextmanager
    def transaction(self):
        db = self.connect()
        try:
            with db:
                yield db
        finally:
            db.close()

    def reset(self):
        """conicet.db was replaced: start again."""
        with self.transaction() as db:
            db.execute("DELETE FROM textos")
            db.execute("INSERT INTO textos_fts(textos_fts) VALUES ('rebuild')")
            db.execute("UPDATE meta SET valor = -1 WHERE clave = 'ultimo_rowid'")
        self.last_rowid = -1
        self.version += 1

    def write(self, rows, removed, last_rowid):
        """rows: [(uuid, title, abstract, keywords)]; removed: uuids no longer articles."""
        with self.transaction() as db:
            for uuid in list(removed) + [row[0] for row in rows]:
                db.execute("DELETE FROM textos WHERE uuid = ?", (uuid,))
            db.executemany("INSERT INTO textos (uuid, titulo, resumen, palabras) VALUES (?, ?, ?, ?)", rows)
            db.execute("UPDATE meta SET valor = ? WHERE clave = 'ultimo_rowid'", (last_rowid,))
        self.last_rowid = last_rowid
        self.version += 1

    def search(self, query):
        """uuids of the articles where an FTS5 query matches."""
        with self.transaction() as db:
            return {row[0] for row in db.execute(
                "SELECT t.uuid FROM textos_fts f JOIN textos t ON t.id = f.rowid WHERE textos_fts MATCH ?",
                (query,))}

    def text(self, uuid):
        with self.transaction() as db:
            row = db.execute("SELECT titulo, resumen, palabras FROM textos WHERE uuid = ?", (uuid,)).fetchone()
        return {"title": row[0], "abstract": row[1], "keywords": row[2]} if row else None

    def snippets(self, uuid, query):
        """Where the query matches: [(field, text with the terms between START and END)]."""
        fields = ("Título", "Resumen", "Palabras clave")
        with self.transaction() as db:
            row = db.execute(
                "SELECT highlight(textos_fts, 0, ?, ?), snippet(textos_fts, 1, ?, ?, '…', 28), "
                "highlight(textos_fts, 2, ?, ?) FROM textos_fts "
                "WHERE textos_fts MATCH ? AND rowid = (SELECT id FROM textos WHERE uuid = ?)",
                (START, END) * 3 + (query, uuid)).fetchone()
        return [[name, text] for name, text in zip(fields, row or ()) if text and START in text]
